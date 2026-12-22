"""Fetching and text extraction. Everything returned here is untrusted data."""
import io
import ipaddress
import re
import socket
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

import httpx

MAX_BYTES = 10 * 1024 * 1024
MAX_SOURCES = 5
MAX_TOTAL_CHARS = 120_000  # hard cap on what is sent to any model call
MIN_CHARS = 200


class SourceError(ValueError):
    pass


def check_url(url: str) -> None:
    """Refuse anything that is not a public web address (SSRF guard)."""
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise SourceError("Only http(s) links are accepted.")
    if p.username or p.password:
        raise SourceError("Links with embedded credentials are refused.")
    if p.port not in (None, 80, 443):
        raise SourceError("Only ports 80 and 443 are accepted.")
    try:
        infos = socket.getaddrinfo(p.hostname, p.port or 443, proto=socket.IPPROTO_TCP)
    except OSError as exc:
        raise SourceError(f"Could not resolve {p.hostname}.") from exc
    for info in infos:
        if not ipaddress.ip_address(info[4][0]).is_global:
            raise SourceError("That link points to a private or local address.")


def fetch(url: str, client: httpx.Client | None = None) -> tuple[bytes, str, str, str]:
    """Return (body, content_type, final_url, last_modified)."""
    own = client is None
    client = client or httpx.Client(timeout=20, headers={"User-Agent": "StudyMode/1.0"})
    try:
        for _ in range(6):
            check_url(url)  # re-checked on every redirect hop
            with client.stream("GET", url, follow_redirects=False) as r:
                if r.is_redirect:
                    url = urljoin(url, r.headers["location"])
                    continue
                if r.status_code != 200:
                    raise SourceError(f"HTTP {r.status_code} from {urlparse(url).hostname}.")
                body = bytearray()
                for chunk in r.iter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        raise SourceError("Source is larger than 10 MB.")
                return (bytes(body), r.headers.get("content-type", ""), url,
                        r.headers.get("last-modified", ""))
        raise SourceError("Too many redirects.")
    except httpx.HTTPError as exc:
        raise SourceError(f"Fetch failed: {type(exc).__name__}") from exc
    finally:
        if own:
            client.close()


class _Text(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "aside", "template"}
    BLOCK = {"p", "div", "li", "h1", "h2", "h3", "h4", "tr", "br", "section", "article", "pre"}

    def __init__(self):
        super().__init__()
        self.out, self.depth, self.date, self.title, self._in_title = [], 0, "", "", False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in self.SKIP:
            self.depth += 1
        if tag == "title":
            self._in_title = True
        if tag == "meta" and (a.get("property") or a.get("name") or "").lower() in (
                "article:published_time", "article:modified_time", "date", "last-modified"):
            self.date = self.date or (a.get("content") or "")[:40]
        if tag == "time" and a.get("datetime"):
            self.date = self.date or a["datetime"][:40]
        if tag in self.BLOCK:
            self.out.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.depth:
            self.depth -= 1
        if tag == "title":
            self._in_title = False

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self.depth:
            self.out.append(data)


def _clean(text: str) -> str:
    text = re.sub(r"[ \t\r\f\v]+", " ", text.replace("\x00", ""))
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def extract(data: bytes, content_type: str, name: str) -> tuple[str, str, str]:
    """Return (text, title, date)."""
    ct = content_type.split(";")[0].strip().lower()
    ext = Path(urlparse(name).path).suffix.lower()
    title, date = "", ""
    try:
        if ct == "application/pdf" or ext == ".pdf" or data[:5] == b"%PDF-":
            from pypdf import PdfReader
            text = "\n".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(data)).pages)
        elif ext == ".docx" or "wordprocessingml" in ct:
            from docx import Document
            doc = Document(io.BytesIO(data))
            parts = [p.text for p in doc.paragraphs]
            parts += [" | ".join(c.text for c in row.cells) for t in doc.tables for row in t.rows]
            text = "\n".join(parts)
        elif ct == "text/html" or ext in (".html", ".htm"):
            parser = _Text()
            parser.feed(data.decode("utf-8", "replace"))
            text, title, date = "".join(parser.out), parser.title.strip()[:200], parser.date
        elif (ct.startswith("text/") or ct in ("application/json", "application/xml")
              or ext in (".txt", ".md", ".csv", ".json", ".py", ".js", ".rst")
              or ct in ("", "application/octet-stream")):
            text = data.decode("utf-8")
        else:
            raise SourceError(f"Unsupported file type: {ct or ext}")
    except SourceError:
        raise
    except Exception as exc:
        raise SourceError(f"Could not read {name!r}: {type(exc).__name__}") from exc
    text = _clean(text)
    if len(text) < MIN_CHARS:
        raise SourceError(f"Almost no readable text in {name!r} (scanned or script-only page?).")
    return text, title, date


def _source(name, origin, text, title="", date="", note=""):
    return {"name": name, "origin": origin, "title": title, "date": date, "note": note,
            "text": text}


def load(args: dict, files_dir: str | None = None) -> list[dict]:
    """Turn tool arguments into a list of sources with ids, capped in size."""
    out, failed = [], []
    urls = list(dict.fromkeys(args.get("urls") or []))
    f = args.get("file")
    total = len(urls) + bool(f) + bool(args.get("text")) + bool(args.get("path"))
    if total == 0:
        raise SourceError("Give a link, a file, text, or (for 'find me') the URLs you found.")
    if total > MAX_SOURCES:
        raise SourceError(f"At most {MAX_SOURCES} sources per study.")
    for url in urls:
        try:
            body, ct, final, modified = fetch(url)
            text, title, date = extract(body, ct, final)
            out.append(_source(final, "link", text, title,
                               date or (f"server last-modified: {modified}" if modified else "")))
        except SourceError as exc:
            failed.append(f"{url}: {exc}")
    if f:
        body, ct, _, _ = fetch(f["download_url"])
        name = f.get("file_name") or "uploaded file"
        text, title, date = extract(body, f.get("mime_type") or ct, name)
        out.append(_source(name, "uploaded file", text, title, date))
    if args.get("text"):
        text = _clean(args["text"])
        if len(text) < MIN_CHARS:
            raise SourceError("The text is too short to study.")
        out.append(_source(args.get("text_name") or "pasted text", "text from chat", text,
                           note="Passed on by the chat model; not checked against the original file."))
    if args.get("path"):
        if not files_dir:
            raise SourceError("Local paths are only allowed when the server runs locally with "
                              "STUDY_MODE_FILES_DIR set.")
        root, path = Path(files_dir).resolve(), Path(args["path"]).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise SourceError("That file is not inside the allowed folder.")
        if path.stat().st_size > MAX_BYTES:
            raise SourceError("File is larger than 10 MB.")
        text, title, date = extract(path.read_bytes(), "", path.name)
        out.append(_source(path.name, "local file", text, title, date))
    if args.get("find_query") and len(out) < 2:
        raise SourceError("A 'find me' study needs at least 2 readable pages. Failed: "
                          + ("; ".join(failed) or "none given"))
    if not out:
        raise SourceError("No source could be read. " + "; ".join(failed))
    share = MAX_TOTAL_CHARS // len(out)
    for i, s in enumerate(out, 1):
        s["id"] = f"S{i}"
        s["truncated"] = len(s["text"]) > share
        s["text"] = s["text"][:share]
    out[0]["failed_urls"] = failed
    return out

#!/usr/bin/env python3
"""Build the plugin ZIPs for the Luna and Sol versions.

Usage: python package.py --url https://host/mcp/TOKEN
(--single builds one plugin for a server run without STUDY_MODE_VARIANTS.)"""
import argparse
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).parent
DESC = "Studies your sources, then has a separate examiner test what it learned."

README = """# Study Mode

Studies a link, a file or a "find me" topic, then has a separate examiner test what it learned:
up to 3 rounds, pass mark 90%. Needs your own Study Mode MCP server, which makes paid model API
calls and stores study notes. The ZIP contains your private server address, so do not share it.
"""


def dump(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2) + "\n")


def common(dest: Path) -> None:
    dest.mkdir(parents=True)
    (dest / "README.md").write_text(README)
    shutil.copytree(ROOT / "plugin" / "skills", dest / "skills")
    (dest / "assets").mkdir()
    shutil.copy(ROOT / "plugin" / "assets" / "logo.png", dest / "assets" / "logo.png")


def plugins(url: str, single: bool) -> list[tuple[str, str, str]]:
    """(plugin id, display name, server address) for each plugin to build."""
    if single:
        return [("study-mode", "Study Mode", url)]
    return [(f"study-mode-{v}", f"Study Mode {v.title()}", f"{url.rstrip('/')}/{v}")
            for v in ("luna", "sol")]


def build(url: str, out: Path, single: bool = False) -> list[Path]:
    if not url.startswith(("https://", "http://127.0.0.1", "http://localhost")):
        raise SystemExit("URL must be https:// (http is allowed for localhost only).")
    shutil.rmtree(out, ignore_errors=True)
    claude, openai = out / "claude", out / "openai"
    claude_list, openai_list, zips = [], [], []

    for pid, title, address in plugins(url, single):
        plug = claude / "plugins" / pid
        common(plug)
        dump(plug / ".claude-plugin" / "plugin.json", {
            "name": pid, "displayName": title, "version": "1.0.0", "description": DESC,
            "author": {"name": "Study Mode"}, "license": "UNLICENSED", "icon": "./assets/logo.png"})
        dump(plug / ".mcp.json", {"mcpServers": {pid: {"type": "http", "url": address}}})
        claude_list.append({"name": pid, "source": f"./plugins/{pid}", "description": DESC})

        plug2 = openai / "plugins" / pid
        common(plug2)
        dump(plug2 / "plugin.json", {
            "$schema": "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
            "name": pid, "version": "1.0.0", "description": DESC,
            "author": {"name": "Study Mode"},
            "extensions": {"com.openai": {"interface": {
                "displayName": title, "shortDescription": "Study, then prove it",
                "longDescription": DESC, "developerName": "Study Mode", "category": "Productivity",
                "composerIcon": "./assets/logo.png", "logo": "./assets/logo.png"}}}})
        # No com.openai auth block: Codex CLI 0.179.0 silently drops the server if it is present.
        dump(plug2 / "mcp.json", {
            "$schema": "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json",
            "mcpServers": {pid: {"type": "streamable-http", "url": address}}})
        openai_list.append({"name": pid,
                            "source": {"source": "local", "path": f"./plugins/{pid}"},
                            "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
                            "category": "Productivity"})
        # claude.ai takes one plugin per upload
        zips.append(shutil.make_archive(str(out / f"{pid}-claude-upload"), "zip", plug))

    dump(claude / ".claude-plugin" / "marketplace.json", {
        "name": "study-mode-local", "owner": {"name": "Study Mode"},
        "description": "Private Study Mode plugins", "plugins": claude_list})
    dump(openai / ".agents" / "plugins" / "marketplace.json", {
        "name": "study-mode-local", "interface": {"displayName": "Study Mode (local)"},
        "plugins": openai_list})
    zips.append(shutil.make_archive(str(out / "study-mode-claude-code"), "zip", claude))
    zips.append(shutil.make_archive(str(out / "study-mode-chatgpt-codex"), "zip", openai))
    return [Path(z) for z in zips]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--out", default=str(ROOT / "dist"))
    ap.add_argument("--single", action="store_true")
    a = ap.parse_args()
    for z in build(a.url, Path(a.out), a.single):
        print(z)

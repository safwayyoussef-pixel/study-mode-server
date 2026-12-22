import asyncio, json, os, subprocess, sys, tempfile, time
from pathlib import Path
from mcp.client import Client
from mcp.client.stdio import StdioServerParameters

ROOT = Path(__file__).parent.parent
RAW = "https://raw.githubusercontent.com/"
SPEC = RAW + "modelcontextprotocol/modelcontextprotocol/main/docs/specification/2026-07-28/"
TOKEN = "e2e-test-token-000000000000000000"
PORT = "8799"
URL = f"http://127.0.0.1:{PORT}/mcp/{TOKEN}"


async def study(client, label, args):
    r = await client.call_tool("start_study", args)
    assert not r.is_error, r.content[0].text
    sid = r.structured_content["session_id"]
    while r.structured_content["status"] == "running":
        r = await client.call_tool("get_study", {"session_id": sid})
    d, text = r.structured_content, r.content[0].text
    (ROOT / "examples" / f"{label}-report-SCRIPTED-MODEL.md").write_text(text)
    scores = [l for l in text.splitlines() if l.startswith("- Round")]
    links = [l for l in text.splitlines() if l.startswith("- S")]
    print(f"\n== {label}: {d['status']} / {d['verdict']}", *scores, *links, sep="\n")


async def main():
    env = dict(os.environ, STUDY_MODE_DATA=tempfile.mkdtemp(), STUDY_MODE_TOKEN=TOKEN, PORT=PORT,
               STUDY_MODE_FILES_DIR=str(ROOT / "files"))
    server = str(ROOT / "tests" / "fake_server.py")
    proc = subprocess.Popen([sys.executable, server, "--http"], env=env)
    try:
        time.sleep(1.5)
        for mode in ("auto", "legacy"):
            async with Client(URL, mode=mode) as c:
                tools = (await c.list_tools()).tools
                print(f"HTTP mode={mode}: protocol {c.protocol_version}, tools {[t.name for t in tools]}")
                assert tools[0].meta == {"openai/fileParams": ["file"]}
        async with Client(URL) as c:
            await study(c, "link", {"urls": [RAW + "git/git/master/Documentation/gittutorial.adoc"]})
            await study(c, "find-me", {
                "find_query": "what happened to MCP sampling in the 2026-07-28 spec",
                "urls": [SPEC + "changelog.mdx", SPEC + "deprecated.mdx", SPEC + "client/sampling.mdx"]})
            await study(c, "chatgpt-fileparam", {"file": {
                "download_url": RAW + "git/git/master/Documentation/gitcore-tutorial.adoc",
                "file_id": "file_test", "file_name": "core-tutorial.txt", "mime_type": "text/plain"}})
            bad = await c.call_tool("start_study", {"urls": ["http://169.254.169.254/"]})
            print("\nprivate address refused:", bad.is_error, bad.content[0].text)
        import httpx
        for label, url, h in (("wrong token", URL[:-1] + "x", {}), ("foreign Host", URL, {"Host": "evil.test"}),
                              ("foreign Origin", URL, {"Origin": "https://evil.test"})):
            print(label, "->", httpx.post(url, json={}, headers=h).status_code)
    finally:
        proc.terminate()
    async with Client(StdioServerParameters(command=sys.executable, args=[server], env=env)) as c:
        await study(c, "file", {"path": str(ROOT / "files" / "handout.docx")})

asyncio.run(main())

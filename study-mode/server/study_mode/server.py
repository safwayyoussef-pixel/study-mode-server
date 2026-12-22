"""Study Mode MCP server: one server for ChatGPT, Codex and Claude."""
import argparse
import asyncio
import contextlib
import os
import sys

import mcp_types as types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette

from . import __version__, sources
from .engine import Engine
from .llm import LLM, ModelError

INSTRUCTIONS = (
    "Study Mode studies sources and tests itself with a separate examiner. For a link or file call "
    "start_study. For 'find me X', first search the web, choose 3-5 reliable recent pages, then call "
    "start_study with those URLs and find_query. Then call get_study until status is not running. "
    "Show the report's verdict, scores, failures, uncertainties, source links and cost as written. "
    "Never describe a run as passed unless the verdict is PASSED."
)

STR = {"type": "string"}
TOOLS = [
    types.Tool(
        name="start_study", title="Start a study",
        description=("Use when the user wants Study Mode to study a link, file or 'find me' topic "
                     "and test itself. Starts a background run that makes paid model calls."),
        input_schema={"type": "object", "additionalProperties": False, "properties": {
            "urls": {"type": "array", "items": STR, "maxItems": 5,
                     "description": "Public web links to study."},
            "find_query": {**STR, "description": "For 'find me X': what was asked. Needs 2+ urls."},
            "goal": {**STR, "description": "The user's question or focus, if any."},
            "file": {"type": "object", "additionalProperties": False,
                     "description": "An uploaded file (filled in by ChatGPT).",
                     "properties": {"download_url": STR, "file_id": STR, "mime_type": STR,
                                    "file_name": STR},
                     "required": ["download_url", "file_id"]},
            "text": {**STR, "description": "Full text of an uploaded file, copied exactly, when the "
                                           "file itself cannot be passed."},
            "text_name": {**STR, "description": "File name belonging to text."},
            "path": {**STR, "description": "Local file path (local server only)."},
        }},
        annotations=types.ToolAnnotations(read_only_hint=False, destructive_hint=False,
                                          open_world_hint=True),
        _meta={"openai/fileParams": ["file"]},
    ),
    types.Tool(
        name="get_study", title="Check a study",
        description="Get progress or the final report. Waits up to 25 seconds for the run to finish.",
        input_schema={"type": "object", "additionalProperties": False, "required": ["session_id"],
                      "properties": {"session_id": STR,
                                     "wait_seconds": {"type": "integer", "minimum": 0, "maximum": 25}}},
        annotations=types.ToolAnnotations(read_only_hint=True, destructive_hint=False,
                                          open_world_hint=False),
    ),
    types.Tool(
        name="cancel_study", title="Stop a study",
        description="Stop a running study after its current model call. It will not count as a pass.",
        input_schema={"type": "object", "additionalProperties": False, "required": ["session_id"],
                      "properties": {"session_id": STR}},
        annotations=types.ToolAnnotations(read_only_hint=False, destructive_hint=False,
                                          open_world_hint=False),
    ),
]


def result(engine: Engine, s: dict, note: str = "") -> types.CallToolResult:
    data = {"session_id": s["id"], "status": s["status"], "phase": s["phase"],
            "verdict": s["verdict"], "rounds_used": len(s["rounds"])}
    text = (note + "\n\n" if note else "") + engine.report(s)
    return types.CallToolResult(content=[types.TextContent(type="text", text=text)],
                                structured_content=data)


def dispatch(engine: Engine, name: str, args: dict, files_dir: str | None) -> types.CallToolResult:
    if name == "start_study":
        for llm in (engine.studier, engine.examiner):
            if hasattr(llm, "ready") and not llm.ready():
                raise ModelError(f"{llm.key_name} is not set on the server.")
        loaded = sources.load(args, files_dir)
        s, reused = engine.start(loaded, args.get("goal", ""), args.get("find_query", ""))
        note = ("These sources already have a session, so its rounds are reused. No new rounds "
                "are granted." if reused else
                "Started. Call get_study with this session_id until it finishes.")
        return result(engine, s, note)
    if name == "get_study":
        return result(engine, engine.wait(args["session_id"], args.get("wait_seconds", 20)))
    if name == "cancel_study":
        return result(engine, engine.stop(args["session_id"]), "Cancel requested.")
    raise ValueError("Unknown tool.")


def build(engine: Engine, files_dir: str | None = None) -> Server:
    async def list_tools(ctx, params):
        return types.ListToolsResult(tools=TOOLS)

    async def call_tool(ctx, params):
        try:
            return await asyncio.to_thread(dispatch, engine, params.name,
                                           dict(params.arguments or {}), files_dir)
        except (ValueError, KeyError, ModelError) as exc:
            msg = str(exc).strip("'\"")
        except Exception as exc:
            msg = f"Internal error: {type(exc).__name__}"
        return types.CallToolResult(content=[types.TextContent(type="text", text=msg)], is_error=True)

    return Server("study-mode", version=__version__, title="Study Mode", instructions=INSTRUCTIONS,
                  on_list_tools=list_tools, on_call_tool=call_tool)


# Both use OPENAI_API_KEY only. Each has its own sessions and its own limits.
VARIANTS = {"sol": "gpt-6.2-sol", "luna": "gpt-6-luna"}


def data_dir() -> str:
    return os.environ.get("STUDY_MODE_DATA", os.path.expanduser("~/.study-mode"))


def variant_engine(name: str) -> Engine:
    model = VARIANTS[name]
    return Engine(os.path.join(data_dir(), name), LLM("openai", model), LLM("openai", model),
                  int(os.environ.get("STUDY_MODE_DAILY_LIMIT", "20")))


def variants_app(engines: dict, token: str, public_host: str, port: int) -> Starlette:
    """One process serving /mcp/TOKEN/<name> for each engine."""
    apps = [http_app(build(e), token, public_host, port, f"/{name}") for name, e in engines.items()]

    @contextlib.asynccontextmanager
    async def lifespan(_):
        async with contextlib.AsyncExitStack() as stack:
            for app in apps:
                await stack.enter_async_context(app.router.lifespan_context(app))
            yield

    return Starlette(routes=[r for app in apps for r in app.routes], lifespan=lifespan)


def engine_from_env() -> Engine:
    provider = os.environ.get("STUDY_MODE_PROVIDER", "anthropic")
    exam_provider = os.environ.get("STUDY_MODE_EXAM_PROVIDER", provider)
    return Engine(
        data_dir(),
        LLM(provider, os.environ.get("STUDY_MODE_STUDY_MODEL")),
        LLM(exam_provider, os.environ.get("STUDY_MODE_EXAM_MODEL")),
        int(os.environ.get("STUDY_MODE_DAILY_LIMIT", "20")))


def http_app(server: Server, token: str, public_host: str, port: int, suffix: str = ""):
    if len(token) < 24 or not token.replace("-", "").replace("_", "").isalnum():
        sys.exit("STUDY_MODE_TOKEN must be 24+ letters/digits. Generate one with: "
                 "python -c \"import secrets;print(secrets.token_urlsafe(24))\"")
    hosts = [f"127.0.0.1:{port}", f"localhost:{port}"]
    if public_host:
        hosts += [public_host, f"{public_host}:443"]
    return server.streamable_http_app(
        streamable_http_path=f"/mcp/{token}{suffix}", stateless_http=True, json_response=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True, allowed_hosts=hosts,
            allowed_origins=["https://chatgpt.com", "https://claude.ai"]))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--http", action="store_true", help="serve Streamable HTTP instead of stdio")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8787")))
    ap.add_argument("--variant", choices=VARIANTS, help="local (stdio) use of one fixed model")
    a = ap.parse_args()
    if a.http:
        import uvicorn
        token = os.environ.get("STUDY_MODE_TOKEN", "")
        host = os.environ.get("STUDY_MODE_PUBLIC_HOST", "")
        names = [n.strip() for n in os.environ.get("STUDY_MODE_VARIANTS", "").split(",") if n.strip()]
        if set(names) - set(VARIANTS):
            sys.exit(f"STUDY_MODE_VARIANTS may only list: {', '.join(VARIANTS)}")
        if names:
            app = variants_app({n: variant_engine(n) for n in names}, token, host, a.port)
        else:
            app = http_app(build(engine_from_env()), token, host, a.port)
        # access_log off: the secret is part of the path
        uvicorn.run(app, host=a.host, port=a.port, access_log=False)
    else:
        engine = variant_engine(a.variant) if a.variant else engine_from_env()

        async def run():
            server = build(engine, os.environ.get("STUDY_MODE_FILES_DIR"))
            async with stdio_server() as (r, w):
                await server.run(r, w, server.create_initialization_options())
        asyncio.run(run())


if __name__ == "__main__":
    main()

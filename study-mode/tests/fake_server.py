"""The real server and MCP transport with the scripted model. For tests only."""
import asyncio
import os
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent / "server")]
from fake import Fake  # noqa: E402
from mcp.server.stdio import stdio_server  # noqa: E402
from study_mode import server as srv  # noqa: E402
from study_mode.engine import Engine  # noqa: E402

fake = Fake()
engine = Engine(os.environ["STUDY_MODE_DATA"], fake, fake)
if "--http" in sys.argv:
    import uvicorn
    port = int(os.environ["PORT"])
    uvicorn.run(srv.http_app(srv.build(engine), os.environ["STUDY_MODE_TOKEN"], "", port),
                host="127.0.0.1", port=port, access_log=False, log_level="error")
else:
    async def main():
        server = srv.build(engine, os.environ.get("STUDY_MODE_FILES_DIR"))
        async with stdio_server() as (r, w):
            await server.run(r, w, server.create_initialization_options())
    asyncio.run(main())

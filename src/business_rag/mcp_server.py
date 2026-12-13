"""Run Business RAG MCP over stdio or loopback Streamable HTTP."""

import argparse
import asyncio
import json
import logging
import os
import signal
import socket
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Annotated

import anyio
from mcp import types
from mcp.server import Server
from mcp.server.stdio import stdio_server
from pydantic import Field, TypeAdapter, ValidationError

from business_rag.access import require_access
from business_rag.config import ConfigError, ConfigSection, LogConfig, ProjectConfig, load_config
from business_rag.document_sync import SyncReport, sync_project
from business_rag.index_storage import PIPELINE_SYNC_REQUIRED, IndexStorage
from business_rag.model_runtime import ModelRuntime
from business_rag.retrieval import DocumentRetrieval, Freshness, RetrievalResult
from business_rag.storage import StorageError, open_storage
from business_rag.sync_state import SyncError

logger = logging.getLogger(__name__)
FieldText = Annotated[str, Field(strict=True, max_length=256, pattern=r"\S")]
Query = Annotated[str, Field(strict=True, max_length=4096, pattern=r"\S")]


class ProjectArgs(ConfigSection):
    project_id: FieldText


class RulesArgs(ProjectArgs):
    query: Query
    module: FieldText | None = None


class DocumentFilters(ConfigSection):
    module: FieldText | None = None


class SearchArgs(ProjectArgs):
    query: Query
    filters: DocumentFilters | None = None


class SectionArgs(ConfigSection):
    document_id: FieldText
    section_id: FieldText


@dataclass(frozen=True)
class Tool:
    description: str
    arguments: type[ConfigSection]


TOOLS = {
    "sync_documents": Tool("Check Drive and update the configured project index on demand.", ProjectArgs),
    "get_sync_status": Tool("Read the recorded sync status and check for pending recovery.", ProjectArgs),
    "search_business_rules": Tool("Find business rules in the configured source and return citations.", RulesArgs),
    "search_documentation": Tool("Find documentation in the configured source, optionally filtered by module.", SearchArgs),
    "get_document_section": Tool("Read a cited document section using IDs from a search result.", SectionArgs),
}
SYNC_RESULT = TypeAdapter(SyncReport)
RETRIEVAL_RESULT = TypeAdapter(RetrievalResult)


class JsonLogFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps({
            "time": self.formatTime(record),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        })


def _configure_logging(config: LogConfig) -> None:
    if config.path is None:
        handler = logging.StreamHandler()
    else:
        config.path.parent.mkdir(parents=True, exist_ok=True)
        handler = logging.FileHandler(config.path, encoding="utf-8")
    handler.setFormatter(JsonLogFormatter())
    # The SDK and dependencies can log entire protocol messages or source data.
    handler.addFilter(lambda record: record.name == logger.name)
    logging.basicConfig(level=config.level, handlers=[handler], force=True)
    logging.captureWarnings(True)


@contextmanager
def _protocol_output():
    sys.stdout.flush()
    fd = sys.stdout.fileno()
    with os.fdopen(os.dup(fd), "w", encoding="utf-8", newline="\n") as protocol:
        with open(os.devnull, "wb") as sink:
            try:
                _replace_stdout(fd, sink.fileno())
                yield anyio.wrap_file(protocol)
            finally:
                sys.stdout.flush()
                _replace_stdout(fd, protocol.fileno())


def _replace_stdout(fd: int, source: int) -> None:
    os.dup2(source, fd)
    if sys.platform == "win32":
        # Native code and subprocesses may obtain stdout through Win32 instead of the CRT.
        from ctypes import WinDLL, WinError, wintypes
        from msvcrt import get_osfhandle

        set_std_handle = WinDLL("kernel32", use_last_error=True).SetStdHandle
        set_std_handle.argtypes = (wintypes.DWORD, wintypes.HANDLE)
        set_std_handle.restype = wintypes.BOOL
        if not set_std_handle(-11, get_osfhandle(fd)):  # STD_OUTPUT_HANDLE
            raise WinError()


def _tool_result(payload: dict, *, error: bool = False) -> types.CallToolResult:
    return types.CallToolResult(
        content=[types.TextContent(type="text", text=json.dumps(payload, ensure_ascii=False))],
        structuredContent=payload,
        isError=error,
    )


def _sync_status(store: IndexStorage, project_id: str) -> dict:
    state = store.read_status(project_id)
    freshness = Freshness.from_state(state).model_dump(mode="json")
    status = "recovery_required" if state.pending_operations else freshness["sync_status"]
    if not state.pending_operations and store.stale_documents(state):
        status = PIPELINE_SYNC_REQUIRED
    return {"project_id": project_id, "status": status, **freshness}


@contextmanager
def _open_tools(config: ProjectConfig):
    runtime = ModelRuntime(config)
    with open_storage(config.storage) as client:
        store = IndexStorage(config, client)
        retrieval = DocumentRetrieval(store, runtime=runtime)
        yield {
            "sync_documents": partial(sync_project, config, client, runtime=runtime),
            "get_sync_status": partial(_sync_status, store),
            "search_business_rules": retrieval.search_business_rules,
            "search_documentation": retrieval.search_documentation,
            "get_document_section": retrieval.get_document_section,
        }


def _run_tool(operation, name: str, arguments: dict) -> dict:
    try:
        result = operation(**arguments)
        if name == "sync_documents":
            return SYNC_RESULT.dump_python(result, mode="json")
        if name == "get_sync_status":
            return result
        return RETRIEVAL_RESULT.dump_python(result, mode="json")
    except SyncError as exc:
        return {"status": exc.code}
    except Exception:
        logger.error("MCP tool failed: %s", name)
        return {"status": "internal_error"}


def _build_server(config: ProjectConfig, worker: ThreadPoolExecutor, operations: dict) -> Server:
    server = Server("business-rag")
    running = None

    @server.list_tools()
    async def list_tools():
        return [
            types.Tool(name=name, description=tool.description, inputSchema=tool.arguments.model_json_schema())
            for name, tool in TOOLS.items()
        ]

    @server.call_tool(validate_input=False)
    async def call_tool(name, arguments):
        nonlocal running
        tool = TOOLS.get(name)
        if tool is None:
            return _tool_result({"status": "unknown_tool"}, error=True)
        try:
            inputs = tool.arguments.model_validate(arguments).model_dump()
            permission = "sync" if name == "sync_documents" else "read"
            require_access(config, permission, inputs.get("project_id", config.project_id))
        except ValidationError:
            return _tool_result({"status": "invalid_input"}, error=True)
        except SyncError as exc:
            return _tool_result({"status": exc.code}, error=True)
        if running is not None and not running.done():
            return _tool_result({"status": "in_progress"})

        running = asyncio.get_running_loop().run_in_executor(worker, _run_tool, operations[name], name, inputs)
        # Cancellation affects the reply. Cleanup is queued on the same worker as the operation.
        payload = await asyncio.shield(running)
        return _tool_result(payload)

    return server


async def _serve_stdio(server: Server, stdout) -> None:
    async with stdio_server(stdout=stdout) as (reader, writer):
        await server.run(reader, writer, server.create_initialization_options())


def _http_app(server: Server, port: int):
    from mcp.server.fastmcp.server import StreamableHTTPASGIApp
    from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
    from mcp.server.transport_security import TransportSecuritySettings
    from starlette.applications import Starlette
    from starlette.routing import Route

    sessions = StreamableHTTPSessionManager(
        app=server,
        json_response=True,
        security_settings=TransportSecuritySettings(
            allowed_hosts=["127.0.0.1", f"127.0.0.1:{port}", "localhost", f"localhost:{port}"],
        ),
    )
    return Starlette(
        routes=[Route("/mcp", StreamableHTTPASGIApp(sessions))],
        lifespan=lambda app: sessions.run(),
    )


def _serve_http(server: Server, port: int) -> None:
    import uvicorn

    http = uvicorn.Server(uvicorn.Config(
        _http_app(server, port),
        lifespan="on",
        ws="none",
        proxy_headers=False,
        access_log=False,
        log_config=None,
        timeout_graceful_shutdown=5,
    ))
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        if sys.platform == "win32":
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        listener.bind(("127.0.0.1", port))
        logger.info("Business RAG MCP listening at http://127.0.0.1:%s/mcp", port)
        # Uvicorn replays shutdown signals after draining HTTP. Let main's
        # finally block close Qdrant before a replay can terminate the process.
        shutdown_signals = [signal.SIGTERM]
        if sys.platform == "win32":
            shutdown_signals.append(signal.SIGBREAK)
        previous = {sig: signal.signal(sig, signal.default_int_handler) for sig in shutdown_signals}
        try:
            http.run(sockets=[listener])
        finally:
            for sig, handler in previous.items():
                signal.signal(sig, handler)
    if not http.started:
        raise OSError("MCP HTTP server could not start")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--transport", choices=("stdio", "streamable-http"), default="stdio")
    parser.add_argument("--port", type=int, default=8765, help="Loopback port for Streamable HTTP")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    _configure_logging(LogConfig(level="INFO"))
    try:
        config = load_config(args.config)
        _configure_logging(config.logging)
        output = _protocol_output() if args.transport == "stdio" else nullcontext()
        with output as stdout, ThreadPoolExecutor(max_workers=1) as worker:
            if sys.platform == "win32":
                # Initialize SciPy's native BLAS before the worker imports inference or Docling.
                import scipy.linalg
            services = _open_tools(config)
            operations = worker.submit(services.__enter__).result()
            try:
                server = _build_server(config, worker, operations)
                if args.transport == "streamable-http":
                    _serve_http(server, args.port)
                else:
                    logger.info("Business RAG MCP stdio starting for project %s", config.project_id)
                    asyncio.run(_serve_stdio(server, stdout))
            finally:
                worker.submit(services.__exit__, None, None, None).result()
    except KeyboardInterrupt:
        return 0
    except (ConfigError, StorageError, OSError) as exc:
        logger.error("%s", exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

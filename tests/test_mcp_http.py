import asyncio
import socket
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from threading import Event

import httpx
import pytest
import uvicorn
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

from business_rag.config import load_config
from business_rag.index_storage import initialize_index
from business_rag.mcp_server import TOOLS, _build_server, _http_app, _open_tools
from business_rag.storage import StorageError, open_storage


@asynccontextmanager
async def connect(url):
    async with streamable_http_client(url) as (read, write, get_session_id):
        async with ClientSession(read, write) as session:
            initialized = await session.initialize()
            assert initialized.serverInfo.name == "business-rag"
            yield session, get_session_id()


def test_shared_http_server(config_path):
    config = load_config(config_path)
    initialize_index(config)
    entered = Event()
    release = Event()

    async def exercise(worker, operations):
        report_status = operations["get_sync_status"]

        def blocked_status(**arguments):
            entered.set()
            assert release.wait(10)
            return report_status(**arguments)

        operations["get_sync_status"] = blocked_status
        server = _build_server(config, worker, operations)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            port = listener.getsockname()[1]
            http = uvicorn.Server(uvicorn.Config(_http_app(server, port), lifespan="on", log_config=None))
            serving = asyncio.create_task(http.serve(sockets=[listener]))
            try:
                async with asyncio.timeout(15):
                    while not http.started:
                        if serving.done():
                            await serving
                            pytest.fail("HTTP server stopped during startup")
                        await asyncio.sleep(0.01)
                    url = f"http://127.0.0.1:{port}/mcp"
                    arguments = {"project_id": config.project_id}
                    async with connect(url) as (first, first_id):
                        async with connect(url) as (second, second_id):
                            assert first_id and second_id and first_id != second_id
                            for client in (first, second):
                                assert {tool.name for tool in (await client.list_tools()).tools} == set(TOOLS)
                            pending = asyncio.create_task(first.call_tool("get_sync_status", arguments))
                            try:
                                assert await asyncio.to_thread(entered.wait, 5)
                                busy = await second.call_tool("get_sync_status", arguments)
                                assert busy.structuredContent == {"status": "in_progress"}
                            finally:
                                release.set()
                                result = await pending
                            assert result.structuredContent["project_id"] == config.project_id
                            result = await second.call_tool("get_sync_status", arguments)
                            assert result.structuredContent["project_id"] == config.project_id
                        after_disconnect = await first.call_tool("get_sync_status", arguments)
                        assert after_disconnect.structuredContent == result.structuredContent
                        rejected = await first.call_tool("get_sync_status", {"project_id": "other"})
                        assert rejected.isError
                    async with httpx.AsyncClient() as client:
                        rejected_headers = [
                            ({"Host": "example.test"}, 421),
                            ({"Origin": "https://example.test"}, 403),
                        ]
                        for header, expected in rejected_headers:
                            response = await client.post(url, headers=header, json={})
                            assert response.status_code == expected
            finally:
                http.should_exit = True
                await asyncio.wait_for(serving, 10)

    with ThreadPoolExecutor(max_workers=1) as worker:
        services = _open_tools(config)
        operations = worker.submit(services.__enter__).result()
        try:
            with pytest.raises(StorageError, match="storage is already in use"):
                with open_storage(config.storage):
                    pytest.fail("a second client unexpectedly acquired the storage")
            asyncio.run(exercise(worker, operations))
        finally:
            worker.submit(services.__exit__, None, None, None).result()
    with open_storage(config.storage):
        pass

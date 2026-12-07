import asyncio
import json
import os
import subprocess
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from time import monotonic
from uuid import UUID

import pytest
import yaml
from mcp.types import LATEST_PROTOCOL_VERSION

from business_rag.config import load_config
from business_rag.index_storage import initialize_index
from mcp_fixture import FILE_ID, RULE_TEXT, SECRET_MARKER, SOURCE_URL

LAUNCHER = Path(__file__).with_name("mcp_fixture.py")
NAMES = {"sync_documents", "get_sync_status", "search_business_rules",
         "search_documentation", "get_document_section"}


@pytest.fixture
def fixture_config(config_path):
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    raw["logging"]["level"] = "DEBUG"
    config_path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    initialize_index(load_config(config_path))
    return config_path


class Client:
    def __init__(self, process, config):
        self.process = process
        self.project = config.project_id
        self.next_id = 0

    async def send(self, method, params=None, *, request=True):
        message = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        if request:
            self.next_id += 1
            message["id"] = self.next_id
        self.process.stdin.write(json.dumps(message).encode() + b"\n")
        await self.process.stdin.drain()
        return message.get("id")

    async def receive(self, request_id):
        line = await asyncio.wait_for(self.process.stdout.readline(), 90)
        message = json.loads(line)
        assert message["id"] == request_id
        return message

    async def request(self, method, params=None):
        return await self.receive(await self.send(method, params))

    async def call(self, name, *, error=False, **arguments):
        result = (await self.request("tools/call", {"name": name, "arguments": arguments}))["result"]
        assert result.get("isError", False) == error
        assert json.loads(result["content"][0]["text"]) == result["structuredContent"]
        return result["structuredContent"]

    async def sync(self):
        return await self.call("sync_documents", project_id=self.project)

    async def status(self):
        return await self.call("get_sync_status", project_id=self.project)


@asynccontextmanager
async def connect(config_path, *, exit_code=0):
    process = await asyncio.create_subprocess_exec(
        sys.executable, str(LAUNCHER), "--config", str(config_path), cwd=config_path.parent,
        env={**os.environ, "OMP_NUM_THREADS": "2", "MKL_NUM_THREADS": "2"},
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    try:
        client = Client(process, load_config(config_path))
        result = await client.request("initialize", {"protocolVersion": LATEST_PROTOCOL_VERSION,
            "clientInfo": {"name": "fixture", "version": "1"}, "capabilities": {}})
        assert result["result"]["serverInfo"]["name"] == "business-rag"
        await client.send("notifications/initialized", request=False)
        yield client
        process.stdin.close()
        stdout, stderr = await asyncio.wait_for(process.communicate(), 30)
        assert process.returncode == exit_code
        assert stdout == b"" and SECRET_MARKER.encode() not in stderr
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()


def control(config_path, **options):
    state = load_config(config_path).storage.sync_state_path
    state.with_name("fixture-control.json").write_text(json.dumps(options), encoding="utf-8")
    return state


@pytest.mark.parametrize("rerank", [True, False])
def test_schema_scope_status_and_evidence(fixture_config, rerank):
    raw = yaml.safe_load(fixture_config.read_text(encoding="utf-8"))
    if rerank:
        raw["retrieval"].pop("rerank", None)
    else:
        raw["retrieval"]["rerank"] = False
    fixture_config.write_text(yaml.safe_dump(raw), encoding="utf-8")

    async def check():
        state = control(fixture_config, noisy=True)
        empty = state.read_bytes()
        async with connect(fixture_config) as client:
            tools = {tool["name"]: tool["inputSchema"] for tool in (await client.request("tools/list"))["result"]["tools"]}
            assert tools.keys() == NAMES
            project = client.project
            for inputs in ({"query": " "}, {"query": 5}, {}, {"query": "a" * 4097},
                           {"query": "FIX-01", "filters": {"module": "a" * 257}},
                           {"query": "FIX-01", "filters": {"acl": True}}):
                assert (await client.call("search_documentation", project_id=project, error=True,
                                          **inputs))["status"] == "invalid_input"
            assert (await client.call("sync_documents", project_id="wrong", error=True))["status"] == "project_mismatch"
            assert (await client.call("sync_documents", project_id=project, path="elsewhere", error=True))["status"] == "invalid_input"
            assert (await client.call("search_documentation", project_id=project, query="a" * 4096,
                                      filters={"module": "a" * 256}))["status"] == "insufficient_evidence"
            assert (await client.status())["status"] is None
            assert state.read_bytes() == empty
            first = await client.sync()
            assert first["status"] == "updated" and first["added"] == 1 and first["embedded_chunks"] > 0
            assert (await client.status())["last_success_at"] == first["last_success_at"]
            clean = state.read_bytes()
            for name, options in (("search_business_rules", {}), ("search_documentation", {})):
                result = await client.call(name, query="FIX-01", project_id=project, **options)
                assert result["status"] == "ok" and result["freshness"]["sync_status"] == "updated"
                evidence, = result["evidence"]
                assert RULE_TEXT in evidence["content"] and evidence["source_url"] == SOURCE_URL
                assert evidence["rule_id"] is None and evidence["version"] == "1"
                assert evidence["score"] == (1.0 if rerank else None)
                assert evidence["locations"][0]["location"]["block"] >= 1
                assert UUID(evidence["chunk_id"])
                section = await client.call("get_document_section", document_id=FILE_ID,
                                            section_id=evidence["section_id"])
                assert section["evidence"][0]["source_url"] == SOURCE_URL
            failed = await client.call("search_business_rules", query="fail-model", project_id=project)
            assert failed["status"] == "embedding_failed"
            control(fixture_config, fail_drive=True)
            unavailable = await client.call("search_business_rules", query="FIX-01", project_id=project)
            assert unavailable["evidence"] == [] and unavailable["issue"] == "drive_verification_incomplete"
            assert state.read_bytes() == clean
            failed_sync = await client.sync()
            assert failed_sync["status"] == "failed" and failed_sync["issues"][0]["code"] == "network_error"
            control(fixture_config)
            noop = await client.sync()
            assert noop["status"] == "up_to_date" and noop["embedded_chunks"] == 0
            state.write_text("invalid manifest", encoding="utf-8")
            assert (await client.status())["status"] == "manifest_invalid_restore_or_rebuild"

    asyncio.run(check())


def test_markdown_through_mcp(fixture_config):
    async def check():
        control(fixture_config, markdown=True)
        async with connect(fixture_config) as client:
            assert (await client.sync())["status"] == "updated"
            noop = await client.sync()
            assert noop["status"] == "up_to_date" and noop["embedded_chunks"] == 0
            result = await client.call("search_documentation", query="FIX-01", project_id=client.project)
            evidence, = result["evidence"]
            assert result["status"] == "ok" and RULE_TEXT in evidence["content"]
            assert evidence["source_url"] == SOURCE_URL and evidence["source_version"] == "1"
            assert "Điều kiện mẫu" in evidence["content"]
            section = await client.call("get_document_section", document_id=FILE_ID,
                                        section_id=evidence["section_id"])
            assert section["evidence"][0]["locations"][0]["location"]["block"] >= 1
            for mode in ("revoked", "moved"):
                control(fixture_config, markdown=True, mode=mode)
                denied = await client.call("search_documentation", query="FIX-01", project_id=client.project)
                assert denied["evidence"] == []
                section = await client.call("get_document_section", document_id=FILE_ID,
                                            section_id=evidence["section_id"])
                assert section["evidence"] == []
    asyncio.run(check())


@pytest.mark.parametrize("denied", ["read", "sync"])
def test_permissions(fixture_config, denied):
    raw = yaml.safe_load(fixture_config.read_text(encoding="utf-8"))
    raw["acl"][f"can_{denied}"] = False
    fixture_config.write_text(yaml.safe_dump(raw), encoding="utf-8")

    async def check():
        async with connect(fixture_config) as client:
            if denied == "sync":
                assert (await client.call("sync_documents", project_id=client.project,
                                          error=True))["status"] == "permission_denied"
                assert (await client.status())["status"] is None
            else:
                for name, args in (("get_sync_status", {"project_id": client.project}),
                                   ("get_document_section", {"document_id": FILE_ID, "section_id": "rule"}),
                                   ("search_documentation", {"project_id": client.project, "query": "rule"})):
                    assert (await client.call(name, error=True, **args))["status"] == "permission_denied"
                assert (await client.sync())["status"] == "updated"

    asyncio.run(check())


def test_cancellation_retry_and_exclusive_process(fixture_config):
    async def check():
        state = control(fixture_config, delay=2)
        async with connect(fixture_config) as client:
            blocked = await asyncio.create_subprocess_exec(
                sys.executable, "-m", "business_rag.mcp_server", "--config", str(fixture_config),
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await asyncio.wait_for(blocked.communicate(), 30)
            assert blocked.returncode == 1 and stdout == b"" and b"already in use" in stderr

            request = await client.send("tools/call", {"name": "sync_documents", "arguments": {"project_id": client.project}})
            deadline = monotonic() + 90
            while not state.with_name("fixture-started").exists():
                assert monotonic() < deadline
                await asyncio.sleep(0.01)
            with pytest.raises(TimeoutError):
                await asyncio.wait_for(client.receive(request), 0.05)
            await client.send("notifications/cancelled", {"requestId": request}, request=False)
            assert "cancelled" in (await client.receive(request))["error"]["message"].lower()
            assert len((await client.request("tools/list"))["result"]["tools"]) == 5
            assert (await client.status())["status"] == "in_progress"
            assert (await client.sync())["status"] == "in_progress"
            control(fixture_config)
            while (status := await client.status())["status"] == "in_progress":
                assert monotonic() < deadline
                await asyncio.sleep(0.05)
            assert status["status"] == "updated"
            assert (await client.sync())["status"] == "up_to_date"
        async with connect(fixture_config) as client:
            assert (await client.status())["status"] == "up_to_date"

    asyncio.run(check())


def test_stdio_recovery_after_process_stops_mid_write(fixture_config):
    async def check():
        control(fixture_config, crash=True)
        async with connect(fixture_config, exit_code=42) as client:
            await client.send("tools/call", {"name": "sync_documents", "arguments": {"project_id": client.project}})
            assert await asyncio.wait_for(client.process.stdout.readline(), 90) == b""
        control(fixture_config)
        async with connect(fixture_config) as client:
            status = await client.status()
            assert status["status"] == "recovery_required" and status["last_checked_at"]
            blocked = await client.call("search_business_rules", query="FIX-01", project_id=client.project)
            assert blocked["status"] == "recovery_required" and blocked["evidence"] == []
            assert (await client.sync())["status"] == "updated"
            assert (await client.sync())["embedded_chunks"] == 0

    asyncio.run(check())


def test_source_changes_and_revocation_through_mcp(fixture_config):
    async def check():
        async with connect(fixture_config) as client:
            assert (await client.sync())["added"] == 1
            control(fixture_config, version="2", text="Nội dung thay đổi FIX-01")
            assert (await client.sync())["updated"] == 1
            control(fixture_config, version="3", text="Nội dung thay đổi FIX-01", name="renamed.docx")
            renamed = await client.sync()
            assert renamed["metadata_updated"] == 1 and renamed["embedded_chunks"] == 0
            result = await client.call("search_business_rules", query="FIX-01", project_id=client.project)
            section = result["evidence"][0]["section_id"]
            control(fixture_config, mode="revoked")
            assert (await client.call("search_business_rules", query="FIX-01", project_id=client.project))["evidence"] == []
            assert (await client.call("get_document_section", document_id=FILE_ID, section_id=section))["evidence"] == []
            control(fixture_config, mode="moved")
            assert (await client.sync())["removed"] == 1
            control(fixture_config)
            assert (await client.sync())["added"] == 1
            control(fixture_config, mode="deleted")
            assert (await client.sync())["removed"] == 1

    asyncio.run(check())


def test_startup_does_not_create_store(config_path):
    result = subprocess.run([sys.executable, "-m", "business_rag.mcp_server", "--config", str(config_path)],
                            capture_output=True, timeout=30)
    assert result.returncode == 1 and result.stdout == b""
    assert b"needs initialization" in result.stderr
    assert not load_config(config_path).storage.qdrant_path.exists()

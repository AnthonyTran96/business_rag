import asyncio
import json
import os
import subprocess
import sys

import pytest
import yaml
from mcp.types import LATEST_PROTOCOL_VERSION

from business_rag.config import load_config
from business_rag.storage import open_storage


def command(config_path):
    return [sys.executable, "-m", "business_rag.mcp_server", "--config", str(config_path)]


def test_invalid_config_logs_only_to_stderr(config_path):
    config_path.write_text("project_id: example\n", encoding="utf-8")
    result = subprocess.run(command(config_path), capture_output=True, text=True, timeout=30)
    assert result.returncode == 1
    assert result.stdout == ""
    record = json.loads(result.stderr)
    assert record["level"] == "ERROR"
    assert "source" in record["message"]
    assert not (config_path.parent / "data").exists()


@pytest.mark.parametrize("file_log", [False, True])
def test_mcp_stdio(config_path, tmp_path, file_log):
    if file_log:
        document = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        document["logging"]["path"] = "./data/logs/startup.jsonl"
        config_path.write_text(yaml.safe_dump(document), encoding="utf-8")
    config = load_config(config_path)
    initialized = subprocess.run(
        [sys.executable, "-m", "business_rag.init_storage", "--config", str(config_path)],
        cwd=tmp_path, capture_output=True, text=True, timeout=30,
    )
    assert initialized.returncode == 0, initialized.stderr
    assert config.storage.sync_state_path.is_file()

    async def run_client():
        process = await asyncio.create_subprocess_exec(
            *command(config_path),
            cwd=tmp_path,
            env={**os.environ, "HF_HOME": str(tmp_path / "empty-model-cache"),
                 "HF_HUB_CACHE": str(tmp_path / "empty-model-cache" / "hub"), "HF_HUB_OFFLINE": "1"},
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        try:
            async def send(message):
                data = json.dumps({"jsonrpc": "2.0", **message}).encode()
                process.stdin.write(data + b"\n")
                await process.stdin.drain()

            await send({
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": LATEST_PROTOCOL_VERSION,
                    "clientInfo": {"name": "fixture", "version": "1"},
                    "capabilities": {},
                },
            })
            initial = json.loads(await asyncio.wait_for(process.stdout.readline(), 30))
            assert initial["id"] == 1
            assert initial["result"]["serverInfo"]["name"] == "business-rag"
            await send({"method": "notifications/initialized"})
            await send({"id": 2, "method": "tools/list"})
            response = json.loads(await asyncio.wait_for(process.stdout.readline(), 30))
            assert response["id"] == 2
            assert isinstance(response["result"]["tools"], list)
            process.stdin.close()
            stdout, stderr = await asyncio.wait_for(process.communicate(), 30)
            assert process.returncode == 0, stderr.decode()
            assert stdout == b""
            return stderr.decode()
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()

    stderr = asyncio.run(run_client())
    if file_log:
        assert not stderr
        records = config.logging.path.read_text(encoding="utf-8")
    else:
        records = stderr
    assert any(
        "MCP stdio starting" in json.loads(line)["message"]
        for line in records.splitlines()
    )
    assert not (tmp_path / "empty-model-cache").exists()
    with open_storage(config.storage):
        pass

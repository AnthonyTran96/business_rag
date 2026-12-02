"""Run the local Business RAG MCP transport over stdio."""

import argparse
import asyncio
import json
import logging
from pathlib import Path

from mcp.server import Server
from mcp.server.stdio import stdio_server

from business_rag.config import ConfigError, LogConfig, load_config
from business_rag.storage import StorageError, open_storage

logger = logging.getLogger(__name__)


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
    logging.basicConfig(level=config.level, handlers=[handler], force=True)


async def _serve() -> None:
    server = Server("business-rag")

    @server.list_tools()
    async def list_tools():
        return []

    async with stdio_server() as (reader, writer):
        await server.run(reader, writer, server.create_initialization_options())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    args = parser.parse_args()
    _configure_logging(LogConfig(level="INFO"))
    try:
        config = load_config(args.config)
        _configure_logging(config.logging)
        with open_storage(config.storage):
            logger.info("Business RAG MCP stdio starting for project %s", config.project_id)
            asyncio.run(_serve())
    except (ConfigError, StorageError, OSError) as exc:
        logger.error("%s", exc)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

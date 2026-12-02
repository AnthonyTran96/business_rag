"""Create the configured local collection before starting the MCP server."""

import argparse
import sys
from pathlib import Path

from business_rag.config import ConfigError, load_config
from business_rag.index_storage import initialize_index
from business_rag.storage import StorageError
from business_rag.sync_state import SyncError


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    try:
        config = load_config(args.config)
        initialize_index(config)
    except (ConfigError, StorageError, SyncError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"Qdrant collection ready: {config.storage.collection}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

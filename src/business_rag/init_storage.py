"""Create the configured local collection before starting the MCP server."""

import argparse
import sys
from pathlib import Path

from business_rag.config import ConfigError, load_config
from business_rag.storage import StorageError, initialize_storage


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    try:
        config = load_config(args.config)
        initialize_storage(config.storage)
    except (ConfigError, StorageError) as exc:
        print(exc, file=sys.stderr)
        return 1
    print(f"Qdrant collection ready: {config.storage.collection}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

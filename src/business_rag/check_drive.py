"""Run read-only ingestion checks and print aggregate results."""

import argparse
import json
import logging
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from business_rag.config import ConfigError, ProjectConfig, load_config
from business_rag.drive_auth import DriveAuthError, load_credentials
from business_rag.drive_http import GoogleDriveTransport
from business_rag.drive_source import BINARY_FORMATS, DriveError, DriveSource
from business_rag.ingestion import Ingestion
from business_rag.normalization import NormalizationError


@dataclass
class CheckSummary:
    scan_complete: bool
    branches: int
    files: int
    scanned: Counter = field(default_factory=Counter)
    downloaded: Counter = field(default_factory=Counter)
    normalized: Counter = field(default_factory=Counter)
    chunks: Counter = field(default_factory=Counter)
    errors: Counter = field(default_factory=Counter)

    def as_dict(self):
        return {
            "scan_complete": self.scan_complete,
            "branches": self.branches,
            "files": self.files,
            "scanned": dict(self.scanned),
            "downloaded": dict(self.downloaded),
            "normalized": dict(self.normalized),
            "chunks": dict(self.chunks),
            "errors": dict(self.errors),
        }


def check(config: ProjectConfig, source: DriveSource, ingestion: Ingestion) -> CheckSummary:
    scan = source.scan()
    summary = CheckSummary(scan.complete, len(scan.branches), len(scan.files))
    summary.errors.update(code for _, code in scan.issues)
    for file_id, metadata in sorted(scan.files.items()):
        mime_type = config.source.export_mime_types.get(metadata.mime_type, metadata.mime_type)
        extension = BINARY_FORMATS.get(mime_type, "unsupported")
        summary.scanned[extension] += 1
        try:
            document = source.download(file_id, scan)
            summary.downloaded[extension] += 1
            prepared = ingestion.prepare(document)
            if not prepared.chunks:
                raise NormalizationError("empty_document")
            summary.normalized[extension] += 1
            summary.chunks[extension] += len(prepared.chunks)
        except (DriveError, NormalizationError) as exc:
            summary.errors[f"{extension}:{exc.code}"] += 1
    return summary


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Check local Drive ingestion")
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args(argv)
    logging.disable(logging.CRITICAL)
    try:
        config = load_config(args.config)
        with GoogleDriveTransport(load_credentials(config), config.timeout_seconds) as transport:
            result = check(config, DriveSource(config.source, transport), Ingestion(config))
    except (ConfigError, DriveAuthError) as exc:
        parser.exit(1, f"{exc}\n")
    except Exception:
        parser.exit(1, "Drive check could not complete. Check runtime and model setup.\n")
    print(json.dumps(result.as_dict(), ensure_ascii=True, sort_keys=True))
    return int(bool(result.errors))


if __name__ == "__main__":
    raise SystemExit(main())

"""Local MCP fixture launcher for Pytest and the Codex client."""

import argparse
import json
import logging
import os
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from time import sleep

from docx import Document

from business_rag import document_sync, ingestion, mcp_server, retrieval
from business_rag.config import load_config
from business_rag.drive_source import DriveError
from business_rag.index_storage import IndexStorage, initialize_index
from business_rag.storage import DENSE_SIZE
from test_document_sync import FixtureDrive
from test_normalization import office_bytes

FILE_ID = "fixture-rule"
SOURCE_URL = f"https://example.test/{FILE_ID}"
RULE_TEXT = "Quy tắc FIX-01 cho giao dịch mẫu."
SECRET_MARKER = "fixture-private-output-marker"


class FixtureModel:
    def __init__(self, _config):
        self.embedding_tokenizer = self
        self.vector = [1.0] + [0.0] * (DENSE_SIZE - 1)

    def encode(self, text, **kwargs):
        return text.split()

    def embed(self, query):
        if query == "fail-model":
            raise RuntimeError(SECRET_MARKER)
        return {"dense_vecs": self.vector, "lexical_weights": {42: 1.0}}

    def embed_batch(self, texts):
        return {"dense_vecs": [self.vector for _ in texts], "lexical_weights": [{42: 1.0} for _ in texts]}

    def rerank(self, query, text):
        return 1.0


def install_fixture(config):
    control_path = config.storage.sync_state_path.with_name("fixture-control.json")
    started_path = control_path.with_name("fixture-started")

    def control():
        return json.loads(control_path.read_text(encoding="utf-8")) if control_path.exists() else {}

    class Transport(FixtureDrive):
        def __init__(self, *args, **kwargs):
            super().__init__(config.source)
            options = control()
            self.options = options
            mode = options.get("mode", "readable")
            self.put(FILE_ID, "", name=options.get("name", "fixture.docx"),
                     version=options.get("version", "1"), can_download=mode != "revoked")
            self.files[FILE_ID] = replace(self.files[FILE_ID], parents=(self.root,))
            document = Document()
            document.add_heading("Điều kiện mẫu", level=1)
            document.add_paragraph(options.get("text", RULE_TEXT))
            self.content[FILE_ID] = office_bytes(document)
            if options.get("markdown"):
                self.files[FILE_ID] = replace(self.files[FILE_ID], name="knowledge.md", mime_type="text/markdown")
                self.content[FILE_ID] = ("# Điều kiện mẫu\n\n" + options.get("text", RULE_TEXT)).encode()
            if mode == "moved":
                self.files[FILE_ID] = replace(self.files[FILE_ID], parents=("other",))
            elif mode == "deleted":
                self.files[FILE_ID] = replace(self.files[FILE_ID], trashed=True)

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def get(self, file_id, *, shared):
            if file_id == self.root and self.options.get("fail_drive"):
                raise DriveError("network_error")
            return super().get(file_id, shared=shared)

        def list_page(self, parent, token, drive_id):
            if parent == self.root:
                if self.options.get("noisy"):
                    print(SECRET_MARKER, flush=True)
                    os.write(1, SECRET_MARKER.encode())
                    subprocess.run([sys.executable, "-c", f"print({SECRET_MARKER!r})"],
                                   stdin=subprocess.DEVNULL, check=True, timeout=10)
                    logging.getLogger("fixture.dependency").error(SECRET_MARKER)
                if delay := self.options.get("delay"):
                    started_path.touch()
                    sleep(delay)
            return super().list_page(parent, token, drive_id)

    apply = IndexStorage.apply

    def apply_fixture(store, *args, **kwargs):
        apply(store, *args, **kwargs)
        if control().get("crash"):
            os._exit(42)

    for module in (document_sync, retrieval):
        module.load_credentials = lambda *args, **kwargs: None
        module.GoogleDriveTransport = Transport
    mcp_server.ModelRuntime = ingestion.ModelRuntime = FixtureModel
    IndexStorage.apply = apply_fixture


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", required=True, type=Path)
    parser.add_argument("--init", action="store_true")
    args = parser.parse_args()
    config = load_config(args.config)
    if args.init:
        initialize_index(config)
        return 0
    install_fixture(config)
    return mcp_server.main()


if __name__ == "__main__":
    raise SystemExit(main())

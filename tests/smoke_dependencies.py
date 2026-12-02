"""Exercise the locked runtime and development dependencies without remote services."""

from importlib.metadata import version
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
import torch
from docling.datamodel.base_models import DocumentStream
from docling.document_converter import DocumentConverter
from filelock import FileLock
from FlagEmbedding import BGEM3FlagModel, FlagReranker
from google.auth.credentials import AnonymousCredentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from mcp.server import Server
from qdrant_client import QdrantClient
from ranx import Qrels, Run, evaluate


def main():
    assert torch.version.cuda is None
    assert torch.tensor([1, 2]).sum().item() == 3
    assert callable(BGEM3FlagModel.encode)
    assert callable(FlagReranker.compute_score)
    assert callable(InstalledAppFlow.run_local_server)
    assert callable(pytest.main)
    assert Server("fixture").name == "fixture"
    with TemporaryDirectory() as directory:
        with FileLock(Path(directory) / "fixture.lock"):
            document = DocumentConverter().convert(
                DocumentStream(name="fixture.md", stream=BytesIO(b"# Fixture\n\nSample text."))
            ).document
    assert "Sample text." in document.export_to_markdown()
    for api, api_version in [("drive", "v3"), ("docs", "v1")]:
        with build(api, api_version, credentials=AnonymousCredentials()) as client:
            assert client is not None
    client = QdrantClient(location=":memory:")
    try:
        assert not client.get_collections().collections
    finally:
        client.close()
    assert evaluate(Qrels({"q": {"d": 1}}), Run({"q": {"d": 1.0}}), "recall@1") == 1
    for package in (
        "docling", "torch", "FlagEmbedding", "qdrant-client", "google-api-python-client",
        "google-auth-oauthlib", "mcp", "filelock", "pytest", "ranx",
    ):
        print(f"{package}=={version(package)}")


if __name__ == "__main__":
    main()

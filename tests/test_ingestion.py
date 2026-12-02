from dataclasses import replace
import logging
import os

import pytest

from business_rag.check_drive import check
from business_rag.config import load_config
from business_rag.drive_source import DownloadedDocument, DriveFile, ScanResult
from business_rag.ingestion import Chunker, Ingestion, resolve_metadata
from business_rag.normalization import Block, Location


def test_business_mapping_precedence_and_conflict():
    file = DriveFile("source", "Rules", "mime", version="10")
    block = Block("example", Location(1), ("Rates",), "section-1")
    rules = {
        "Rules": {"approval_status": "approved", "version_status": "active"},
        "Rates": {"approval_status": "draft"},
        "source": {"module": "deposit"},
        "source#section-1": {"rule_id": "VRB-001", "business_version": "2.0"},
    }
    metadata = resolve_metadata(file, block, rules)
    assert metadata.module == "deposit" and metadata.rule_id == "VRB-001"
    assert metadata.approval_status == "unknown" and not metadata.eligible
    assert metadata.business_version == "2.0" and file.version == "10"
    missing_version = {"source": {"approval_status": "approved", "version_status": "active"}}
    assert not resolve_metadata(file, block, missing_version).eligible
    assert resolve_metadata(file, block, {
        "source": missing_version["source"] | {"business_version": "2.0"},
    }).eligible


def test_chunk_token_limit_and_provenance():
    file = DriveFile("sample", "Document", "application/pdf")
    blocks = (
        Block("row one", Location(1, table=1, row=1, pages=(1,)), ("Heading",), "sec", "Header"),
        Block("row two", Location(1, table=1, row=2, pages=(3,)), ("Heading",), "sec", "Header"),
        Block("x " * 70, Location(2, pages=(4,)), ("Heading",), "sec"),
    )
    chunks = Chunker(lambda text: len(text.split()), max_tokens=8).build("p", file, blocks, {})
    assert chunks[0].pages == (1, 3)
    assert "Header" in chunks[0].text
    assert all(chunk.token_count <= 8 for chunk in chunks)
    assert any(pos.characters[0] > 0 for chunk in chunks for pos in chunk.positions)
    assert chunks[1].pages == (4,)


def test_identity_hashes_and_pipeline(config_path, monkeypatch):
    config = load_config(config_path)
    ingestion = Ingestion(config, count_tokens=lambda text: len(text.split()))
    blocks = (
        Block("same text", Location(1), section_id="a"),
        Block("same text", Location(2), section_id="b"),
    )
    monkeypatch.setattr(ingestion.normalizer, "normalize", lambda src: blocks)
    document = DownloadedDocument(DriveFile("id", "private", "mime", version="1"), ".docx", b"secret")
    first = ingestion.prepare(document)
    assert first == ingestion.prepare(document)
    assert first.chunks[0].point_id != first.chunks[1].point_id
    changed = ingestion.prepare(replace(document, source=replace(document.source, version="2")))
    assert changed.metadata_fingerprint != first.metadata_fingerprint
    assert changed.chunks == first.chunks and changed.content_hash == first.content_hash
    ingestion.chunker.max_tokens = 801
    assert ingestion.prepare(document).pipeline_fingerprint != first.pipeline_fingerprint


@pytest.mark.skipif(not os.environ.get("BUSINESS_RAG_TEST_TOKENIZER"), reason="Requires pinned model tokenizer")
def test_pinned_bge_tokenizer(config_path):
    ingestion = Ingestion(load_config(config_path))
    source = DriveFile("id", "sample", "application/pdf")
    chunks = ingestion.chunker.build("p", source, (Block("Nghiệp vụ tiền gửi", Location(1, pages=(1,))),), {})
    assert 0 < chunks[0].token_count < 15
    assert chunks[0].pages == (1,)


def test_fixture_check_prints_aggregates(config_path, monkeypatch):
    config = load_config(config_path)
    item = DriveFile("private-id", "Private filename", "application/pdf")
    ingestion = Ingestion(config, count_tokens=len)
    monkeypatch.setattr(ingestion.normalizer, "normalize", lambda src: (Block("Private corpus", Location(1)),))
    monkeypatch.setattr(ingestion, "_pdf_models", lambda: ["fixture"])

    class Source:
        def scan(self):
            return ScanResult({item.id: item}, {"ISD": "private-branch"})

        def download(self, file_id, result):
            return DownloadedDocument(item, ".pdf", b"private-bytes")

    report = check(config, Source(), ingestion).as_dict()
    assert report["scanned"] == {".pdf": 1} and report["normalized"] == {".pdf": 1}
    assert "private" not in str(report).lower()


def test_check_cli_has_actionable_failure_and_no_sensitive_fields(config_path, monkeypatch, capsys):
    from contextlib import nullcontext

    import business_rag.check_drive as cli
    from business_rag.drive_source import DriveError

    config = load_config(config_path)
    item = DriveFile("internal-id", "Internal filename", "application/pdf")

    class Source:
        def scan(self):
            return ScanResult({item.id: item}, {"ISD": "internal-branch"})

        def download(self, file_id, result):
            raise DriveError("permission_denied", file_id)

    monkeypatch.setattr(cli, "load_credentials", lambda config: object())
    monkeypatch.setattr(cli, "GoogleDriveTransport", lambda creds, timeout: nullcontext())
    monkeypatch.setattr(cli, "DriveSource", lambda cfg, transport: Source())
    previous = logging.root.manager.disable
    try:
        assert cli.main(["--config", str(config_path)]) == 1
    finally:
        logging.disable(previous)
    out, err = capsys.readouterr()
    assert '".pdf:permission_denied": 1' in out
    assert "internal" not in out.lower() and not err

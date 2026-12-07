from dataclasses import replace

import pytest

from business_rag.normalization import Normalizer
from business_rag.check_drive import check
from business_rag.drive_source import DriveSource
from business_rag.ingestion import Ingestion
from business_rag.retrieval import DocumentRetrieval
from test_document_sync import config, h
from test_retrieval import FakeModel


def test_markdown_real_parser_sync_retrieval_and_reopen(h, monkeypatch):
    # Write and close an existing Office-only store before adding Markdown support.
    h.drive.put("office", "Old document", can_download=True)
    with h.service() as (sync, store):
        assert sync.sync().status == "updated"
    with h.service() as (sync, store):
        assert sync.sync().status == "up_to_date"
        assert not sync.sync().embedded_chunks
        normalizer = Normalizer(h.config.normalization)
        fixture_normalize = sync.ingestion.normalizer.normalize
        monkeypatch.setattr(sync.ingestion.normalizer, "normalize",
                            lambda doc: normalizer.normalize(doc) if doc.extension == ".md" else fixture_normalize(doc))
        raw = "# Quy tắc\n\nMã MD-42\n\n| Mã | Giá trị |\n| --- | --- |\n| MD-42 | Có dấu |\n\n## Phụ\n\nBỏ khi rút ngắn"
        h.drive.put("md", raw, mime="text/plain", name="KNOWLEDGE.MD", can_download=True)
        assert sync.sync().status == "updated"
        count = len(store.state.load().documents["md"].points)
        noop = sync.sync()
        assert noop.status == "up_to_date" and noop.embedded_chunks == 0
        model = FakeModel()
        retrieval = DocumentRetrieval(store, runtime=model, verify_access=sync.source.verify_read_access)
        result = retrieval.search_documentation("MD-42", h.config.project_id)
        evidence = [item for item in result.evidence if item.document_id == "md"]
        assert evidence and any("MD-42" in item.content for item in evidence)
        assert all(item.source_version == "1" and item.source_url.endswith("/md") for item in evidence)
        assert any(pos.location.row == 2 for item in evidence for pos in item.locations)
        section_id = evidence[0].section_id
        assert retrieval.get_document_section("md", section_id).evidence
        # Metadata-only revision must reuse vectors.
        h.drive.files["md"] = replace(h.drive.files["md"], name="renamed.md", version="2")
        assert sync.sync().embedded_chunks == 0
        assert store.state.load().documents["md"].version == "2"
        h.drive.put("md", "# Quy tắc\n\nMã MD-43", mime="text/markdown", version="3", can_download=True)
        changed = sync.sync()
        assert changed.status == "updated" and changed.embedded_chunks > 0
        assert len(store.state.load().documents["md"].points) < count
        assert "Bỏ khi rút ngắn" not in " ".join(item.content for item in retrieval.get_document_section("md", section_id).evidence)
        for change in ({"can_download": False}, {"parents": ("other",)}, {"can_download": None}):
            before = h.drive.files["md"]
            h.drive.files["md"] = replace(before, **change)
            model.reranked.clear()
            assert not retrieval.get_document_section("md", section_id).evidence
            assert all(item.document_id != "md" for item in retrieval.search_documentation("MD-43", h.config.project_id).evidence)
            assert all("MD-43" not in text for _, text in model.reranked)
            h.drive.files["md"] = before
    with h.service() as (sync, store):
        assert sync.sync().status == "up_to_date"
        assert sync.sync().embedded_chunks == 0
        assert store.state.load().documents["md"].extension == ".md"


@pytest.mark.parametrize("raw,code", [(b"private-data\xff", "invalid_markdown_encoding"),
                                      (b" \r\n\t", "empty_document")])
def test_markdown_sync_errors_are_safe(h, monkeypatch, caplog, raw, code):
    h.drive.put("md", "placeholder", mime="text/markdown", can_download=True)
    h.drive.content["md"] = raw
    with h.service() as (sync, store):
        monkeypatch.setattr(sync.ingestion.normalizer, "normalize", Normalizer(h.config.normalization).normalize)
        report = sync.sync()
        assert report.status == "failed"
        assert any(issue.code == code and issue.file_id == "md" for issue in report.issues)
        assert "md" not in store.state.load().documents
        assert "private-data" not in str(report) and "private-data" not in caplog.text


def test_check_drive_reports_markdown_fallback_as_markdown(h):
    h.drive.put("md", "# Mẫu\n\nMD-42", mime="text/plain", name="knowledge.md", can_download=True)
    report = check(h.config, DriveSource(h.config.source, h.drive), Ingestion(h.config, count_tokens=len))
    assert report.scanned == {".md": 1} and report.normalized == {".md": 1}
    assert report.chunks[".md"] > 0 and not report.errors

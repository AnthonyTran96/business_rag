from dataclasses import replace
from importlib.metadata import version

import pytest

from business_rag.config import load_config
from business_rag.drive_source import DownloadedDocument, DriveFile
from business_rag.ingestion import Ingestion, MAX_TOKENS, PIPELINE_VERSION, _digest
from business_rag.normalization import NormalizationConfig, NormalizationError, Normalizer


SAMPLE = """# Kiến thức mẫu

Giữ mã VRB-01 và [API](https://example.test/api).

Điều kiện
---------

| Mã | Nội dung |
| --- | --- |
| A\\|B | `code` có dấu |

- Mục đầu
  - Mục lồng

> Trích dẫn [nội bộ](../guide.md)

```mermaid
flowchart LR
  A --> B
# không phải heading
| không | phải bảng |
```

    # indented code
    print('không chạy')

![Ảnh](https://example.test/picture.png)

<script>throw Error('không chạy')</script>

## Điều kiện

Nội dung cuối.
"""


def document(raw=SAMPLE.encode()):
    return DownloadedDocument(DriveFile("md", "knowledge.md", "text/markdown", version="1"), ".md", raw)


def test_markdown_structure_and_passive_source(monkeypatch):
    import socket
    import subprocess

    monkeypatch.setattr(socket, "create_connection", lambda *a, **kw: pytest.fail("network"))
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **kw: pytest.fail("execution"))
    blocks = Normalizer(NormalizationConfig()).normalize(document())
    text = "\n".join(block.text for block in blocks)
    assert "VRB-01" in text and "https://example.test/api" in text
    assert "- Mục đầu" in text and "- Mục lồng" in text and "> Trích dẫn" in text
    assert "../guide.md" in text and "https://example.test/picture.png" in text
    assert "<script>" in text
    rows = [block for block in blocks if block.location.table]
    assert len(rows) == 2 and [block.location.row for block in rows] == [1, 2]
    assert rows[1].table_header == "Mã | Nội dung" and "A|B" in rows[1].text
    assert rows[1].headings == ("Kiến thức mẫu", "Điều kiện")
    code = next(block for block in blocks if "flowchart LR" in block.text)
    assert code.text.startswith("```mermaid") and code.text.endswith("```")
    assert code.headings == rows[1].headings and code.section_id == rows[1].section_id
    indented = next(block for block in blocks if "indented code" in block.text)
    assert indented.headings == code.headings
    assert blocks[-1].section_id != code.section_id and blocks[-1].headings == code.headings


def test_markdown_encoding_and_whitespace(caplog):
    normalizer = Normalizer(NormalizationConfig())
    with pytest.raises(NormalizationError) as error:
        normalizer.normalize(document(b"private-content\xff"))
    assert error.value.code == "invalid_markdown_encoding" and error.value.file_id == "md"
    assert "private-content" not in caplog.text and "private-content" not in str(error.value)
    assert normalizer.normalize(document(b" \r\n\t\n")) == ()


def test_reference_links_keep_destination():
    raw = "[Tài liệu][doc]\n\n[doc]: https://example.test/spec\n"
    blocks = Normalizer(NormalizationConfig()).normalize(document(raw.encode()))
    assert "https://example.test/spec" in blocks[0].text


@pytest.mark.parametrize("separator", ["\u2028", "\u2029", "\u0085"])
def test_unicode_separators_do_not_shift_source_maps(config_path, separator):
    raw = f"# Title\n\nAlpha{separator}Beta\n\n## Section\n\nLast text\n\n"
    raw += "| Mã | Điều kiện |\n| --- | --- |\n| A | Hợp lệ |\n\n```python\nsend()\n```\n"
    prepared = Ingestion(load_config(config_path), count_tokens=len).prepare(document(raw.encode()))
    blocks = prepared.blocks
    assert blocks[1].text == f"Alpha{separator}Beta"
    assert blocks[2].text == "## Section" and blocks[3].text == "Last text"
    assert blocks[3].headings == ("Title", "Section")
    assert [(b.location.block, b.location.row) for b in blocks if b.location.table] == [(5, 1), (5, 2)]
    assert blocks[-1].text == "```python\nsend()\n```"
    rendered = "\n".join(chunk.text for chunk in prepared.chunks)
    assert f"Alpha{separator}Beta" in rendered and "Last text" in rendered and "send()" in rendered


@pytest.mark.parametrize("fenced", [False, True])
def test_code_indentation_survives_normalization_and_chunking(config_path, fenced):
    code = "    if ready:\n        send()"
    source = f"```python\n{code}\n```" if fenced else code
    prepared = Ingestion(load_config(config_path), count_tokens=len).prepare(document(("# Code\n\n" + source + "\n").encode()))
    block = prepared.blocks[-1]
    assert block.text == source
    assert prepared.chunks[0].text.endswith(source)


def test_split_code_keeps_indentation_and_character_locations(config_path):
    source = "    if ready:\n" + "        send()\n" * 100
    ingestion = Ingestion(load_config(config_path), count_tokens=len)
    ingestion.chunker.max_tokens = 100
    prepared = ingestion.prepare(document(source.encode()))
    block, = prepared.blocks
    assert block.text == source.rstrip("\n")
    assert len(prepared.chunks) > 1 and all(c.token_count <= 100 for c in prepared.chunks)
    pieces = []
    for chunk in prepared.chunks:
        position, = chunk.positions
        assert position.location == block.location
        start, end = position.characters
        assert chunk.text == block.text[start:end]
        pieces.append(chunk.text)
    assert "".join(pieces) == block.text


def test_markdown_chunk_identity_fingerprint_and_old_formats(config_path, monkeypatch):
    config = load_config(config_path)
    ingestion = Ingestion(config, count_tokens=lambda text: len(text.split()))
    first = ingestion.prepare(document())
    assert first == ingestion.prepare(document())
    windows = b"\xef\xbb\xbf" + SAMPLE.replace("\n", "\r\n").encode()
    assert first == ingestion.prepare(document(windows))
    long = "# Mục\n\n```python\n" + "nội_dung " * 2000 + "\n```\n\n"
    long += "| Mã | Điều kiện |\n| --- | --- |\n| A | " + "dài " * 1700 + " |\n"
    long += "\n# Mục\n\nGiống nhau\n\n# Mục\n\nGiống nhau\n"
    prepared = ingestion.prepare(document(long.encode()))
    assert all(chunk.token_count <= MAX_TOKENS for chunk in prepared.chunks)
    repeated = [block for block in prepared.blocks if block.text == "Giống nhau"]
    assert len({block.section_id for block in repeated}) == 2
    assert len({chunk.point_id for chunk in prepared.chunks}) == len(prepared.chunks)
    assert any(pos.location.row == 2 for chunk in prepared.chunks for pos in chunk.positions)

    # Reconstruct the previous pipeline contract independently of the new branch.
    for ext in (".docx", ".xlsx", ".pdf", ".doc"):
        options = {"revision": PIPELINE_VERSION, "format": ext, "docling": version("docling"),
                   "max_tokens": MAX_TOKENS, "tokenizer": config.models.embedding_revision}
        if ext == ".xlsx":
            options.update(sheets=sorted(config.normalization.exclude_sheets),
                           ranges={key: sorted(value) for key, value in config.normalization.exclude_ranges.items()})
        if ext == ".pdf":
            monkeypatch.setattr(ingestion, "_pdf_models", lambda: [])
            options.update(pdf_models=[], ocr=False)
        if ext == ".doc":
            monkeypatch.setattr("business_rag.word_conversion.word_version", lambda: "fixture")
            options["word_version"] = "fixture"
        assert ingestion.pipeline_fingerprint(ext) == _digest(options)
    old_word = ingestion.pipeline_fingerprint(".docx")
    monkeypatch.setattr("business_rag.markdown_normalization.MARKDOWN_REVISION", 999)
    assert ingestion.pipeline_fingerprint(".md") != first.pipeline_fingerprint
    assert ingestion.pipeline_fingerprint(".docx") == old_word
    changed = ingestion.prepare(replace(document(), source=replace(document().source, version="2")))
    assert changed.content_hash == first.content_hash and changed.chunks == first.chunks

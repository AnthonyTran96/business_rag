import os
import subprocess
from io import BytesIO
from pathlib import Path

import pytest
from docx import Document
from openpyxl import Workbook

from business_rag.config import NormalizationConfig, PdfConfig
from business_rag.drive_source import DownloadedDocument, DriveFile
from business_rag.normalization import NormalizationError, Normalizer


def source(extension, data):
    return DownloadedDocument(DriveFile("sample", f"sample{extension}", "fixture"), extension, data)


def office_bytes(document):
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def word_fixture():
    document = Document()
    document.add_heading("Tiền gửi", level=1)
    document.add_paragraph("Khách hàng được kiểm tra mã VRB-01.")
    document.add_heading("Điều kiện", level=2)
    table = document.add_table(rows=80, cols=2)
    for row in range(80):
        table.cell(row, 0).text = f"Quy tắc {row + 1}"
        table.cell(row, 1).text = f"Mã ABC-{row + 1}"
    return document


def test_word_preserves_heading_and_long_table():
    blocks = Normalizer(NormalizationConfig()).normalize(source(".docx", office_bytes(word_fixture())))
    assert blocks[1].headings == ("Tiền gửi",)
    rows = [block for block in blocks if block.location.row is not None]
    assert len(rows) == 80
    assert rows[-1].headings == ("Tiền gửi", "Điều kiện")
    assert rows[-1].location.row == 80
    assert "ABC-80" in rows[-1].text


def test_sheet_uses_absolute_coordinates_and_excludes_merged_anchors():
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Quy tắc"
    sheet["C4"] = "Định danh"
    sheet.merge_cells("C4:D4")
    sheet["E4"] = "Điều kiện"
    sheet.append([None, None, "ABC-1", "Hợp lệ", "Có dấu"])
    sheet.append([None, None, "ABC-2", "Loại bỏ", "Có dấu"])
    workbook.create_sheet("Loại trừ")["A1"] = "Ẩn cả trang"
    config = NormalizationConfig(exclude_sheets=("Loại trừ",), exclude_ranges={"Quy tắc": ("D4:D6",)})
    blocks = Normalizer(config).normalize(source(".xlsx", office_bytes(workbook)))
    rendered = " ".join(block.text + block.table_header for block in blocks)
    assert "Định danh" not in rendered and "Loại bỏ" not in rendered and "Ẩn cả trang" not in rendered
    assert "C5=ABC-1" in rendered and "E5=Có dấu" in rendered
    assert any(block.location.cells == "C5:E5" and block.location.sheet == "Quy tắc" for block in blocks)


@pytest.mark.parametrize("extension,code", [
    (".pptx", "unsupported_format"), (".docx", "parse_failed"),
    (".doc", "word_converter_unavailable"), (".pdf", "parse_failed"),
])
def test_bad_input_has_a_stable_code(extension, code):
    with pytest.raises(NormalizationError, match=code) as error:
        Normalizer(NormalizationConfig()).normalize(source(extension, b"invalid"))
    assert error.value.file_id == "sample"


def test_legacy_worker_timeout_and_cleanup(monkeypatch):
    from business_rag import word_conversion

    observed = []

    def timeout(command, **kwargs):
        observed.append(Path(command[-1]))
        assert (observed[0] / "input.doc").read_bytes() == b"sample"
        raise subprocess.TimeoutExpired(command, 1)

    monkeypatch.setattr(word_conversion.subprocess, "run", timeout)
    monkeypatch.setattr(word_conversion, "_stop_owned_word", lambda work: None)
    with pytest.raises(NormalizationError, match="word_conversion_timeout"):
        word_conversion.convert_legacy_word(b"sample", NormalizationConfig(word_conversion=True))
    assert not observed[0].exists()


def test_legacy_worker_sets_options_before_open(monkeypatch, tmp_path):
    from types import SimpleNamespace

    import win32api
    import win32com.client
    import win32process

    from business_rag.word_conversion import _convert

    probe = SimpleNamespace(Windows=lambda i: SimpleNamespace(Hwnd=99), Close=lambda **kw: None)
    word = SimpleNamespace(Options=SimpleNamespace(UpdateLinksAtOpen=True), Quit=lambda **kw: None)
    original = tmp_path / "input.doc"
    original.write_bytes(b"original")

    def open_word(path, **kwargs):
        assert Path(path) == original and kwargs["ReadOnly"]
        assert word.AutomationSecurity == 3
        assert not word.Options.UpdateLinksAtOpen
        return SimpleNamespace(
            SaveAs2=lambda output, **kw: Path(output).write_bytes(b"converted"), Close=lambda **kw: None,
        )

    word.Documents = SimpleNamespace(Add=lambda **kw: probe, Open=open_word)
    monkeypatch.setattr(win32com.client, "DispatchEx", lambda name: word)
    monkeypatch.setattr(win32process, "EnumProcesses", lambda: [])
    monkeypatch.setattr(win32process, "GetWindowThreadProcessId", lambda handle: (1, 2))
    monkeypatch.setattr(win32api, "OpenProcess", lambda *args: SimpleNamespace(Close=lambda: None))
    monkeypatch.setattr(win32process, "GetProcessTimes", lambda proc: {
        "CreationTime": SimpleNamespace(isoformat=lambda: "test"),
    })
    assert _convert(tmp_path) == 0
    assert word.Options.UpdateLinksAtOpen
    assert original.read_bytes() == b"original"

    def fail(*args, **kwargs):
        raise AttributeError("failed")

    monkeypatch.setattr(word.Documents, "Open", fail)
    assert _convert(tmp_path) == 2


@pytest.mark.skipif(not os.environ.get("BUSINESS_RAG_TEST_WORD"), reason="Requires local Microsoft Word")
def test_legacy_word_on_desktop(tmp_path):
    from win32com.client import DispatchEx

    fixture = tmp_path / "original.doc"
    docx = tmp_path / "source.docx"
    word_fixture().save(docx)
    word = DispatchEx("Word.Application")
    word.DisplayAlerts = 0
    try:
        document = word.Documents.Open(str(docx), ReadOnly=True, AddToRecentFiles=False)
        document.SaveAs2(str(fixture), FileFormat=0, AddToRecentFiles=False)
    finally:
        word.Quit(False)
    raw = fixture.read_bytes()
    blocks = Normalizer(NormalizationConfig(word_conversion=True)).normalize(source(".doc", raw))
    assert any("ABC-80" in block.text for block in blocks)
    assert fixture.read_bytes() == raw


@pytest.fixture
def pdf_factory():
    from PIL import Image, ImageDraw, ImageFont
    from reportlab.lib.pdfencrypt import StandardEncryption
    from reportlab.lib.utils import ImageReader
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas

    font = Path(os.environ["WINDIR"]) / "Fonts" / "arial.ttf"
    pdfmetrics.registerFont(TTFont("FixtureVietnamese", font))

    def make(*, scan=False, password=False):
        output = BytesIO()
        encryption = StandardEncryption("test-password") if password else None
        page = canvas.Canvas(output, pagesize=(450, 350), encrypt=encryption)
        page.setFont("FixtureVietnamese", 15)
        page.drawString(36, 305, "Điều kiện tiền gửi VRB-01")
        for x in (36, 216, 396):
            page.line(x, 260, x, 178)
        for y in (260, 233, 206, 178):
            page.line(36, y, 396, y)
        for y, pair in zip((242, 214, 187), (("Mã", "Điều kiện"), ("ABC-1", "Đã duyệt"), ("ABC-2", "Chờ duyệt"))):
            page.drawString(45, y, pair[0])
            page.drawString(225, y, pair[1])
        page.showPage()
        if scan:
            image = Image.new("RGB", (900, 700), "white")
            draw = ImageDraw.Draw(image)
            draw.text((70, 120), "Tài liệu tiếng Việt VRB-02", fill="black",
                      font=ImageFont.truetype(str(font), 45))
            page.drawImage(ImageReader(image), 0, 0, width=450, height=350)
        else:
            page.setFont("FixtureVietnamese", 15)
            page.drawString(36, 305, "Hướng dẫn nghiệp vụ VRB-02")
        page.showPage()
        page.save()
        return output.getvalue()

    return make


def test_pdf_limits_and_disabled_ocr(pdf_factory):
    cases = [
        (pdf_factory(password=True), PdfConfig(), "pdf_password_required"),
        (pdf_factory(), PdfConfig(max_pages=1), "pdf_page_limit"),
        (pdf_factory(scan=True), PdfConfig(), "ocr_required"),
        (pdf_factory(scan=True), PdfConfig(ocr_enabled=True, tesseract_command=Path("missing-tesseract.exe")),
         "ocr_engine_missing"),
    ]
    for raw, config, code in cases:
        with pytest.raises(NormalizationError, match=code) as error:
            Normalizer(NormalizationConfig(pdf=config)).normalize(source(".pdf", raw))
        if code.startswith("ocr_"):
            assert error.value.pages == (2,)


def test_pdf_ocr_language_preflight_is_explicit(pdf_factory, monkeypatch):
    from business_rag import pdf_normalization

    monkeypatch.setattr(pdf_normalization.shutil, "which", lambda path: "mock-tesseract")
    monkeypatch.setattr(pdf_normalization.subprocess, "run", lambda *args, **kwargs:
                        subprocess.CompletedProcess([], 0, stdout="eng\nosd\n"))
    config = NormalizationConfig(pdf=PdfConfig(ocr_enabled=True))
    with pytest.raises(NormalizationError, match="ocr_language_missing") as error:
        Normalizer(config).normalize(source(".pdf", pdf_factory(scan=True)))
    assert error.value.pages == (2,)


@pytest.mark.parametrize("message,code", [
    ("OCR engine terminated", "ocr_failed"),
    ("document timeout exceeded", "pdf_parse_timeout"),
])
def test_incomplete_pdf_never_reports_success(pdf_factory, monkeypatch, message, code):
    from types import SimpleNamespace

    from docling.datamodel.base_models import ConversionStatus

    from business_rag.pdf_normalization import PdfNormalizer

    result = SimpleNamespace(status=ConversionStatus.PARTIAL_SUCCESS, errors=[
        SimpleNamespace(error_message=message),
    ])
    monkeypatch.setattr(PdfNormalizer, "_converter", lambda *args:
                        SimpleNamespace(convert=lambda *args, **kwargs: result))
    config = NormalizationConfig(pdf=PdfConfig(ocr_enabled=True))
    with pytest.raises(NormalizationError, match=code):
        Normalizer(config).normalize(source(".pdf", pdf_factory(scan=True)))


@pytest.mark.skipif(not os.environ.get("BUSINESS_RAG_TEST_PDF"), reason="Requires cached Docling PDF models")
def test_pdf_real_model_keeps_page_and_table(pdf_factory):
    blocks = Normalizer(NormalizationConfig()).normalize(source(".pdf", pdf_factory()))
    assert any("VRB-01" in block.text and block.location.pages == (1,) for block in blocks)
    assert any("VRB-02" in block.text and block.location.pages == (2,) for block in blocks)
    assert any("ABC-1" in block.text and "Đã duyệt" in block.text and block.location.table
               for block in blocks)


@pytest.mark.skipif(not os.environ.get("BUSINESS_RAG_TEST_OCR"), reason="Requires local Tesseract with vie")
def test_mixed_pdf_with_local_vietnamese_ocr(pdf_factory):
    tessdata = os.environ.get("BUSINESS_RAG_TEST_TESSDATA")
    config = NormalizationConfig(pdf=PdfConfig(
        ocr_enabled=True, tesseract_command=Path(os.environ["BUSINESS_RAG_TEST_OCR"]),
        tessdata_path=Path(tessdata) if tessdata else None,
    ))
    blocks = Normalizer(config).normalize(source(".pdf", pdf_factory(scan=True)))
    assert any("VRB-01" in block.text and block.location.pages == (1,) for block in blocks)
    assert any("tiếng Việt" in block.text and block.location.pages == (2,) for block in blocks)

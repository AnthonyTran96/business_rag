"""Local PDF conversion, page limits and optional Vietnamese OCR."""

from contextlib import contextmanager, nullcontext
from hashlib import file_digest
import os
from pathlib import Path
import shutil
import subprocess
from threading import Lock

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_raw

from business_rag.config import PdfConfig
from business_rag.normalization import NormalizationError

_OCR_ENV_LOCK = Lock()


@contextmanager
def _ocr_environment(data_path: Path | None):
    # Docling probes languages and orientation without adding --tessdata-dir.
    with _OCR_ENV_LOCK:
        previous = os.environ.get("TESSDATA_PREFIX")
        try:
            if data_path is not None:
                os.environ["TESSDATA_PREFIX"] = str(data_path)
            yield
        finally:
            if previous is None:
                os.environ.pop("TESSDATA_PREFIX", None)
            else:
                os.environ["TESSDATA_PREFIX"] = previous


def pdf_artifacts(config: PdfConfig) -> Path:
    local_data = Path(os.environ.get("LOCALAPPDATA", Path.home() / ".cache"))
    return config.artifacts_path or local_data / "business-rag" / "docling"


def ocr_revision(config: PdfConfig) -> tuple[str, str]:
    command = shutil.which(str(config.tesseract_command or "tesseract"))
    if command is None:
        return "missing", "missing"
    path = config.tessdata_path or Path(os.environ.get("TESSDATA_PREFIX", Path(command).parent / "tessdata"))
    hashes = []
    for asset in (Path(command), path / "vie.traineddata"):
        try:
            with asset.open("rb") as stream:
                hashes.append(file_digest(stream, "sha256").hexdigest())
        except OSError:
            hashes.append("unknown")
    return tuple(hashes)


def _inspect_pdf(raw: bytes, page_limit: int) -> tuple[int, ...]:
    try:
        with pdfium.PdfDocument(raw) as doc:
            if len(doc) > page_limit:
                raise NormalizationError("pdf_page_limit")
            image_pages = []
            for index in range(len(doc)):
                page = doc[index]
                try:
                    text_page = page.get_textpage()
                    try:
                        text = text_page.get_text_bounded().strip()
                    finally:
                        text_page.close()
                    width, height = page.get_size()
                    for image in page.get_objects(filter=[pdfium_raw.FPDF_PAGEOBJ_IMAGE]):
                        left, bottom, right, top = image.get_bounds()
                        covers_page = (right - left) * (top - bottom) >= width * height * 0.45
                        if not text or (covers_page and len(text) < 40):
                            image_pages.append(index + 1)
                            break
                finally:
                    page.close()
            return tuple(image_pages)
    except pdfium.PdfiumError as exc:
        code = "pdf_password_required" if exc.err_code == pdfium_raw.FPDF_ERR_PASSWORD else "parse_failed"
        raise NormalizationError(code) from None


class PdfNormalizer:
    def __init__(self, config: PdfConfig):
        self.config = config
        self.converters = {}

    def _ocr_options(self, pages):
        from docling.datamodel.pipeline_options import TesseractCliOcrOptions

        command = shutil.which(str(self.config.tesseract_command or "tesseract"))
        if command is None:
            raise NormalizationError("ocr_engine_missing", pages)
        data_path = self.config.tessdata_path
        params = [command, "--list-langs"]
        if data_path is not None:
            params += ["--tessdata-dir", str(data_path)]
        try:
            result = subprocess.run(
                params, check=True, capture_output=True, text=True,
                timeout=min(self.config.timeout_seconds, 15),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except (OSError, subprocess.SubprocessError):
            raise NormalizationError("ocr_engine_unavailable", pages) from None
        if "vie" not in {line.strip() for line in result.stdout.splitlines()}:
            raise NormalizationError("ocr_language_missing", pages)
        if data_path is not None and not (data_path / "configs" / "tsv").is_file():
            raise NormalizationError("ocr_configuration_missing", pages)
        return TesseractCliOcrOptions(
            lang=["vie"], tesseract_cmd=command, path=str(data_path) if data_path else None,
        )

    def _converter(self, pages):
        from docling.datamodel.accelerator_options import AcceleratorOptions
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import PdfPipelineOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption

        do_ocr = bool(pages)
        if do_ocr not in self.converters:
            artifacts = pdf_artifacts(self.config)
            if not artifacts.is_dir():
                raise NormalizationError("pdf_models_missing")
            options = PdfPipelineOptions(
                artifacts_path=artifacts, document_timeout=self.config.timeout_seconds,
                accelerator_options=AcceleratorOptions(device="cpu", num_threads=4),
                do_ocr=do_ocr, do_table_structure=True,
            )
            if do_ocr:
                options.ocr_options = self._ocr_options(pages)
            self.converters[do_ocr] = DocumentConverter(
                allowed_formats=[InputFormat.PDF],
                format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)},
            )
        return self.converters[do_ocr]

    def convert(self, raw, stream):
        from docling.datamodel.base_models import ConversionStatus
        from docling_core.types.doc import TableItem, TextItem

        pages = _inspect_pdf(raw, self.config.max_pages)
        if pages and not self.config.ocr_enabled:
            raise NormalizationError("ocr_required", pages)
        try:
            environment = _ocr_environment(self.config.tessdata_path) if pages else nullcontext()
            with environment:
                result = self._converter(pages).convert(
                    stream, raises_on_error=False, max_num_pages=self.config.max_pages
                )
        except NormalizationError:
            raise
        except Exception:
            raise NormalizationError("ocr_failed" if pages else "parse_failed", pages) from None
        if result.status != ConversionStatus.SUCCESS:
            if any("timeout" in error.error_message.lower() for error in result.errors):
                raise NormalizationError("pdf_parse_timeout")
            raise NormalizationError("ocr_failed" if pages else "parse_failed", pages)
        text_pages = {
            prov.page_no
            for item, _ in result.document.iterate_items()
            if (isinstance(item, TextItem) and item.text.strip())
            or (isinstance(item, TableItem) and any(cell.text.strip() for cell in item.data.table_cells))
            for prov in item.prov
        }
        missing = tuple(page for page in pages if page not in text_pages)
        if missing:
            raise NormalizationError("ocr_failed", missing)
        return result.document

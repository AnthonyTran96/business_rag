"""Convert content into ordered blocks with document-native source locations."""

from dataclasses import dataclass, field
from io import BytesIO

from business_rag.config import NormalizationConfig
from business_rag.drive_source import DownloadedDocument


class NormalizationError(RuntimeError):
    def __init__(self, code: str, pages: tuple[int, ...] = (), file_id: str | None = None):
        self.code = code
        self.pages = pages
        self.file_id = file_id
        super().__init__(code)


@dataclass(frozen=True)
class Location:
    block: int
    table: int | None = None
    row: int | None = None
    sheet: str | None = None
    cells: str | None = None
    pages: tuple[int, ...] = ()
    boxes: tuple[tuple[int, float, float, float, float], ...] = ()


@dataclass(frozen=True)
class Block:
    text: str = field(repr=False)
    location: Location
    headings: tuple[str, ...] = field(default=(), repr=False)
    section_id: str = "root"
    table_header: str = field(default="", repr=False)


def _cell_range(left, top, right, bottom):
    from openpyxl.utils.cell import get_column_letter

    start = f"{get_column_letter(left + 1)}{top + 1}"
    end = f"{get_column_letter(right)}{bottom}"
    return start if start == end else f"{start}:{end}"


def _intersects(left, top, right, bottom, excluded):
    return any(
        left < xmax and xmin - 1 < right and top < ymax and ymin - 1 < bottom
        for xmin, ymin, xmax, ymax in excluded
    )


def _plain_blocks(document, *, pdf=False):
    from docling_core.types.doc import DocItemLabel, SectionHeaderItem, TableItem, TextItem

    headings = []
    section_id = "root"
    table_id = 0
    for ordinal, (item, _) in enumerate(document.iterate_items(), 1):
        pages = tuple(sorted({prov.page_no for prov in getattr(item, "prov", ()) if prov.page_no > 0}))
        boxes = tuple(
            (prov.page_no, prov.bbox.l, prov.bbox.t, prov.bbox.r, prov.bbox.b)
            for prov in getattr(item, "prov", ()) if pdf
        )
        if isinstance(item, SectionHeaderItem):
            while headings and headings[-1][0] >= item.level:
                headings.pop()
            headings.append((item.level, item.text))
            section_id = f"section-{ordinal}"
        path = tuple(label for _, label in headings)
        if isinstance(item, TableItem):
            if pdf and not pages:
                raise NormalizationError("missing_source_location")
            table_id += 1
            yield from _table_rows(item, ordinal, path, section_id, table_id, pages=pages, boxes=boxes)
        elif isinstance(item, TextItem) and item.text.strip():
            if pdf and not pages:
                raise NormalizationError("missing_source_location")
            if item.label == DocItemLabel.TITLE and not headings:
                path = (item.text,)
            yield Block(item.text, Location(ordinal, pages=pages, boxes=boxes), path, section_id)


def _table_rows(item, ordinal, path, section_id, table_id, *, sheet=None, origin=(0, 0), excluded=(),
                pages=(), boxes=()):
    left, top = origin
    headers = []
    rows = [[] for _ in range(item.data.num_rows)]
    for cell in sorted(item.data.table_cells, key=lambda cell: (cell.start_row_offset_idx, cell.start_col_offset_idx)):
        x1, x2 = left + cell.start_col_offset_idx, left + cell.end_col_offset_idx
        y1, y2 = top + cell.start_row_offset_idx, top + cell.end_row_offset_idx
        if _intersects(x1, y1, x2, y2, excluded) or not cell.text.strip():
            continue
        label = _cell_range(x1, y1, x2, y2)
        value = f"{label}={cell.text}" if sheet is not None else cell.text
        if cell.column_header:
            headers.append(value)
        row = cell.start_row_offset_idx
        if 0 <= row < len(rows):
            rows[row].append((x1, x2, value))
    header = " | ".join(headers)
    for row, cells in enumerate(rows):
        if not cells:
            continue
        span = (
            _cell_range(min(x1 for x1, _, _ in cells), top + row, max(x2 for _, x2, _ in cells), top + row + 1)
            if sheet is not None else None
        )
        text = " | ".join(value for _, _, value in cells)
        yield Block(
            text, Location(ordinal, table_id, top + row + 1, sheet, span, pages, boxes),
            path, section_id, header if header != text else "",
        )


def _sheet_blocks(document, config):
    from docling_core.types.doc import GroupItem, GroupLabel, TableItem, TextItem
    from openpyxl.utils.cell import range_boundaries

    sheet = None
    section_id = None
    excluded = ()
    for ordinal, (item, _) in enumerate(document.iterate_items(with_groups=True), 1):
        if isinstance(item, GroupItem) and item.label == GroupLabel.SHEET:
            sheet = item.name
            section_id = f"sheet-{ordinal}"
            try:
                excluded = tuple(range_boundaries(ref) for ref in config.exclude_ranges.get(sheet, ()))
                if any(any(value is None for value in bounds) for bounds in excluded):
                    raise ValueError("Incomplete range")
            except ValueError:
                raise NormalizationError("invalid_sheet_range") from None
        elif sheet is not None and sheet not in config.exclude_sheets and isinstance(item, (TableItem, TextItem)):
            if not item.prov:
                raise NormalizationError("missing_source_location")
            box = item.prov[0].bbox
            left, top, right, bottom = map(int, (box.l, box.t, box.r, box.b))
            if left < 0 or top < 0 or right <= left or bottom <= top:
                raise NormalizationError("missing_source_location")
            if isinstance(item, TableItem):
                if item.data.num_rows != bottom - top or item.data.num_cols != right - left:
                    raise NormalizationError("invalid_source_location")
                yield from _table_rows(item, ordinal, (sheet,), section_id, ordinal,
                                       sheet=sheet, origin=(left, top), excluded=excluded)
            elif item.text.strip() and not _intersects(left, top, right, bottom, excluded):
                yield Block(item.text, Location(ordinal, sheet=sheet, cells=_cell_range(left, top, right, bottom)),
                            (sheet,), section_id)


class Normalizer:
    def __init__(self, config: NormalizationConfig):
        self.config = config
        self._office_converter = None
        self._pdf_converter = None

    def normalize(self, source: DownloadedDocument) -> tuple[Block, ...]:
        try:
            return self._normalize(source)
        except NormalizationError as exc:
            raise NormalizationError(exc.code, exc.pages, source.source.id) from None
        except Exception:
            raise NormalizationError("parse_failed", file_id=source.source.id) from None

    def _normalize(self, source: DownloadedDocument) -> tuple[Block, ...]:
        if source.extension == ".md":
            from business_rag.markdown_normalization import markdown_blocks

            return markdown_blocks(source.content)

        from docling.datamodel.base_models import ConversionStatus, InputFormat
        from docling.document_converter import DocumentConverter
        from docling_core.types.io import DocumentStream

        extension = source.extension
        if extension not in (".doc", ".docx", ".xlsx", ".pdf"):
            raise NormalizationError("unsupported_format")
        raw = source.content
        if extension == ".doc":
            from business_rag.word_conversion import convert_legacy_word

            raw = convert_legacy_word(raw, self.config)
            extension = ".docx"
        stream = DocumentStream(name=f"source{extension}", stream=BytesIO(raw))
        if extension == ".pdf":
            from business_rag.pdf_normalization import PdfNormalizer

            if self._pdf_converter is None:
                self._pdf_converter = PdfNormalizer(self.config.pdf)
            return tuple(_plain_blocks(self._pdf_converter.convert(raw, stream), pdf=True))
        if self._office_converter is None:
            self._office_converter = DocumentConverter(allowed_formats=[InputFormat.DOCX, InputFormat.XLSX])
        result = self._office_converter.convert(stream, raises_on_error=False)
        if result.status != ConversionStatus.SUCCESS:
            raise NormalizationError("parse_failed")
        blocks = _sheet_blocks(result.document, self.config) if extension == ".xlsx" else _plain_blocks(result.document)
        return tuple(blocks)

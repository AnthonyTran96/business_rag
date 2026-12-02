"""Deterministic chunk preparation for the synchronization stage."""

import json
import re
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from hashlib import file_digest, sha256
from importlib.metadata import version
from uuid import NAMESPACE_URL, UUID, uuid5

from business_rag.config import ProjectConfig
from business_rag.drive_source import DownloadedDocument, DriveFile
from business_rag.model_runtime import ModelRuntime
from business_rag.normalization import Block, Location, NormalizationError, Normalizer

PIPELINE_VERSION = 1
MAX_TOKENS = 800


def _digest(value) -> str:
    data = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return "sha256:" + sha256(data.encode("utf-8")).hexdigest()


def _normalized(text: str) -> str:
    return unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n")).strip()


@dataclass(frozen=True)
class BusinessMetadata:
    module: str = "unknown"
    rule_id: str | None = None
    approval_status: str = "unknown"
    business_version: str = "unknown"
    version_status: str = "unknown"

    @property
    def eligible(self) -> bool:
        return (
            self.approval_status == "approved"
            and self.version_status == "active"
            and self.business_version != "unknown"
        )


@dataclass(frozen=True)
class SourcePosition:
    location: Location
    characters: tuple[int, int]


@dataclass(frozen=True)
class Chunk:
    point_id: UUID
    section_id: str
    headings: tuple[str, ...] = field(repr=False)
    text: str = field(repr=False)
    positions: tuple[SourcePosition, ...]
    pages: tuple[int, ...]
    metadata: BusinessMetadata
    content_hash: str
    token_count: int


@dataclass(frozen=True)
class PreparedDocument:
    project_id: str
    source: DriveFile
    blocks: tuple[Block, ...] = field(repr=False)
    chunks: tuple[Chunk, ...] = field(repr=False)
    content_hash: str
    metadata_fingerprint: str
    pipeline_fingerprint: str


def resolve_metadata(source: DriveFile, block: Block, mapping: dict[str, dict[str, str]]) -> BusinessMetadata:
    identity = f"{source.id}#{block.section_id}"
    explicit = [mapping.get(identity, {}), mapping.get(source.id, {})]
    labels = [mapping.get(key, {}) for key in (source.mime_type, source.name, *block.headings)]

    def choose(key, default):
        for fields in explicit:
            value = fields.get(key, "").strip()
            if value:
                return value
        values = {fields.get(key, "").strip() for fields in labels} - {""}
        return values.pop() if len(values) == 1 else default

    status = choose("approval_status", "unknown")
    version_status = choose("version_status", "unknown")
    return BusinessMetadata(
        module=choose("module", "unknown"), rule_id=choose("rule_id", None),
        approval_status=status if status in ("approved", "draft", "rejected") else "unknown",
        business_version=choose("business_version", "unknown"),
        version_status=version_status if version_status in ("active", "obsolete") else "unknown",
    )


@dataclass(frozen=True)
class _Fragment:
    text: str = field(repr=False)
    block: Block
    start: int
    end: int


def _context(block: Block) -> str:
    return "\n".join(value for value in (" > ".join(block.headings), block.table_header) if value)


def _render(context: str, fragments: Iterable[_Fragment]) -> str:
    return "\n".join(value for value in (context, *(part.text for part in fragments)) if value)


class Chunker:
    def __init__(self, count_tokens: Callable[[str], int], max_tokens=MAX_TOKENS):
        if max_tokens < 2:
            raise ValueError("Token budget must be at least two")
        self.count_tokens = count_tokens
        self.max_tokens = max_tokens

    def _prefix_end(self, text, fits):
        low, high = 0, len(text)
        while low < high:
            candidate = (low + high + 1) // 2
            if fits(text[:candidate]):
                low = candidate
            else:
                high = candidate - 1
        return low

    def _fragments(self, block, context):
        text = _normalized(block.text)
        start = 0
        while start < len(text):
            rest = text[start:]

            def fits(value):
                return self.count_tokens(f"{context}\n{value}" if context else value) <= self.max_tokens

            end = len(rest) if fits(rest) else self._prefix_end(rest, fits)
            if end == 0:
                raise NormalizationError("chunk_token_limit")
            if end < len(rest):
                boundaries = [match.end() for match in re.finditer(r"\s+", rest[:end])]
                if boundaries and boundaries[-1] >= end // 2:
                    end = boundaries[-1]
            yield _Fragment(rest[:end], block, start, start + end)
            start += end

    def build(self, project_id, source, blocks, mapping) -> tuple[Chunk, ...]:
        prepared = []
        group = None
        fragments: list[_Fragment] = []

        def flush():
            if not fragments:
                return
            section, _, headings, metadata, context = group
            positions = tuple(SourcePosition(part.block.location, (part.start, part.end)) for part in fragments)
            pages = tuple(sorted({page for pos in positions for page in pos.location.pages}))
            identity = [
                [pos.location.block, pos.location.table, pos.location.row, pos.location.sheet,
                 pos.location.cells, pos.characters]
                for pos in positions
            ]
            text = _render(context, fragments)
            point_id = uuid5(NAMESPACE_URL, _digest((project_id, source.id, section, identity)))
            prepared.append(Chunk(
                point_id, section, headings, text, positions, pages, metadata,
                _digest(text), self.count_tokens(text),
            ))
            fragments.clear()

        for block in blocks:
            context = _normalized(_context(block))
            if self.count_tokens(context) > self.max_tokens // 2:
                context = context[:self._prefix_end(context, lambda value: self.count_tokens(value) <= self.max_tokens // 2)]
            key = (block.section_id, block.location.table, block.headings, resolve_metadata(source, block, mapping), context)
            if key != group:
                flush()
                group = key
            for part in self._fragments(block, context):
                if fragments and self.count_tokens(_render(context, [*fragments, part])) > self.max_tokens:
                    flush()
                fragments.append(part)
        flush()
        return tuple(prepared)


class Ingestion:
    def __init__(self, config: ProjectConfig, *, count_tokens: Callable[[str], int] | None = None):
        self.config = config
        self.normalizer = Normalizer(config.normalization)
        self.runtime = None if count_tokens else ModelRuntime(config)
        self.chunker = Chunker(count_tokens or self._count_tokens)

    def _count_tokens(self, text):
        return len(self.runtime.embedding_tokenizer.encode(text, add_special_tokens=False, verbose=False))

    def _pdf_models(self):
        from business_rag.pdf_normalization import pdf_artifacts

        root = pdf_artifacts(self.config.normalization.pdf)
        assets = []
        for path in sorted(root.glob("**/*")):
            if not path.is_file() or path.suffix not in {".json", ".safetensors", ".onnx", ".bin", ".pt"}:
                continue
            with path.open("rb") as stream:
                assets.append((path.relative_to(root).as_posix(), file_digest(stream, "sha256").hexdigest()))
        return assets

    def prepare(self, source: DownloadedDocument, *, pipeline_fingerprint: str | None = None) -> PreparedDocument:
        blocks = self.normalizer.normalize(source)
        chunks = self.chunker.build(self.config.project_id, source.source, blocks,
                                    self.config.normalization.business_mapping)
        return PreparedDocument(
            self.config.project_id, source.source, blocks, chunks,
            _digest([chunk.text for chunk in chunks]),
            _digest((asdict(source.source), [asdict(chunk.metadata) for chunk in chunks])),
            pipeline_fingerprint or self.pipeline_fingerprint(source.extension),
        )

    def pipeline_fingerprint(self, extension: str) -> str:
        normalization = self.config.normalization
        options = {
            "revision": PIPELINE_VERSION, "format": extension, "docling": version("docling"),
            "max_tokens": self.chunker.max_tokens, "tokenizer": self.config.models.embedding_revision,
        }
        if extension == ".xlsx":
            options.update(
                sheets=sorted(normalization.exclude_sheets),
                ranges={key: sorted(value) for key, value in normalization.exclude_ranges.items()},
            )
        if extension == ".doc":
            from business_rag.word_conversion import word_version

            options["word_version"] = word_version()
        if extension == ".pdf":
            pdf = normalization.pdf
            options.update(pdf_models=self._pdf_models(), ocr=pdf.ocr_enabled)
            if pdf.ocr_enabled:
                from business_rag.pdf_normalization import ocr_revision

                options["ocr_revision"] = ocr_revision(pdf)
        return _digest(options)

"""Scoped Google Drive inventory and bounded content acquisition."""

from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from hashlib import md5
from time import monotonic
from typing import Literal, Protocol

from business_rag.config import SourceConfig

FOLDER = "application/vnd.google-apps.folder"
SHORTCUT = "application/vnd.google-apps.shortcut"
MissingFile = Literal["outside", "deleted", "access_revoked", "unknown"]
ReadAccess = Literal["allowed", "denied", "outside", "unknown"]
BINARY_FORMATS = {
    "application/msword": ".doc",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
    "application/pdf": ".pdf",
}


class DriveError(RuntimeError):
    def __init__(self, code: str, file_id: str | None = None):
        self.code = code
        self.file_id = file_id
        super().__init__(code)


@dataclass(frozen=True)
class DriveFile:
    id: str
    name: str
    mime_type: str
    parents: tuple[str, ...] | None = None
    version: str | None = None
    modified_time: str | None = None
    url: str | None = None
    drive_id: str | None = None
    trashed: bool | None = None
    can_list_children: bool | None = None
    can_download: bool | None = None
    size: int | None = None
    md5_checksum: str | None = None
    permissions: tuple[tuple[str, str, str], ...] | None = None

    @classmethod
    def from_api(cls, value: dict):
        capabilities = value.get("capabilities", {})
        permissions = value.get("permissions")
        return cls(
            id=value["id"], name=value["name"], mime_type=value["mimeType"],
            parents=tuple(value["parents"]) if "parents" in value else None,
            version=value.get("version"), modified_time=value.get("modifiedTime"),
            url=value.get("webViewLink"), drive_id=value.get("driveId"),
            trashed=value.get("trashed"), can_list_children=capabilities.get("canListChildren"),
            can_download=capabilities.get("canDownload"),
            size=int(value["size"]) if "size" in value else None,
            md5_checksum=value.get("md5Checksum"),
            permissions=(
                tuple(sorted((p.get("id", ""), p.get("type", ""), p.get("role", "")) for p in permissions))
                if permissions is not None else None
            ),
        )


@dataclass
class ScanResult:
    files: dict[str, DriveFile] = field(default_factory=dict)
    branches: dict[str, str] = field(default_factory=dict)
    issues: list[tuple[str, str]] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        return not self.issues


@dataclass(frozen=True)
class DownloadedDocument:
    source: DriveFile
    extension: str
    content: bytes = field(repr=False)


class DriveTransport(Protocol):
    def get(self, file_id: str, *, shared: bool) -> DriveFile: ...

    def list_page(self, parent: str, token: str | None, drive_id: str | None) -> dict: ...

    def media(
        self, file_id: str, *, shared: bool, export_mime: str | None, max_bytes: int
    ) -> bytes: ...


class DriveSource:
    def __init__(self, config: SourceConfig, transport: DriveTransport):
        config.require_scope()
        self.config = config
        self.transport = transport

    def _root(self) -> DriveFile:
        root = self.transport.get(self.config.folder_id, shared=True)
        if (root.id != self.config.folder_id or root.mime_type != FOLDER
                or root.trashed or root.can_list_children is False):
            raise DriveError("root_unavailable", root.id)
        if self.config.shared_drive and not root.drive_id:
            raise DriveError("shared_drive_missing", root.id)
        return root

    def _children(self, parent: str, drive_id: str | None, result: ScanResult):
        token = None
        seen_tokens = set()
        while True:
            try:
                page = self.transport.list_page(parent, token, drive_id)
            except DriveError as exc:
                result.issues.append((parent, exc.code))
                return
            if page.get("incompleteSearch"):
                result.issues.append((parent, "incomplete_search"))
            for entry in page.get("files", []):
                try:
                    child = DriveFile.from_api(entry)
                except (KeyError, TypeError, ValueError, AttributeError):
                    result.issues.append((parent, "invalid_metadata"))
                    continue
                if child.mime_type != SHORTCUT and not child.trashed:
                    yield child
            token = page.get("nextPageToken")
            if not token:
                return
            if token in seen_tokens:
                result.issues.append((parent, "repeated_page_token"))
                return
            seen_tokens.add(token)

    def _branch_matches(self, root: DriveFile, result: ScanResult) -> dict[str, dict[str, DriveFile]]:
        matches: dict[str, dict[str, DriveFile]] = {name: {} for name in self.config.allowed_branches}
        for child in self._children(root.id, root.drive_id, result):
            if child.mime_type == FOLDER and child.name in matches:
                matches[child.name][child.id] = child
        return matches

    def scan(self) -> ScanResult:
        result = ScanResult()
        try:
            root = self._root()
        except DriveError as exc:
            result.issues.append((self.config.folder_id, exc.code))
            return result

        pending = deque()
        for name, folders in self._branch_matches(root, result).items():
            if len(folders) == 1:
                folder = next(iter(folders.values()))
                result.branches[name] = folder.id
                pending.append(folder)
            else:
                result.issues.append((root.id, "branch_missing" if not folders else "branch_ambiguous"))

        visited = {root.id}
        while pending:
            folder = pending.popleft()
            if folder.id in visited:
                continue
            visited.add(folder.id)
            if folder.can_list_children is False:
                result.issues.append((folder.id, "permission_denied"))
                continue
            for child in self._children(folder.id, root.drive_id, result):
                if child.mime_type == FOLDER:
                    pending.append(child)
                else:
                    result.files[child.id] = child
        return result

    def _scope(
        self, entry: DriveFile, branches: dict[str, str], *, get_parent: Callable[[str], DriveFile] | None = None,
    ) -> Literal["inside", "outside", "unknown"]:
        if entry.trashed or entry.mime_type == SHORTCUT:
            return "outside"
        if entry.mime_type == FOLDER:
            return "unknown"
        file_id = entry.id
        visited = {file_id}
        while entry.parents is not None and len(entry.parents) == 1:
            parent = entry.parents[0]
            if parent in visited:
                return "unknown"
            visited.add(parent)
            if parent == self.config.folder_id:
                return "outside"
            entry = self.transport.get(parent, shared=True) if get_parent is None else get_parent(parent)
            if entry.id != parent or entry.mime_type != FOLDER:
                return "unknown"
            if entry.trashed:
                return "outside"
            if entry.parents == (self.config.folder_id,):
                if entry.name in self.config.allowed_branches:
                    return "inside" if branches.get(entry.name) == entry.id else "unknown"
                return "outside"
            if not entry.parents and entry.id == entry.drive_id:
                return "outside"
        return "unknown"

    def verify_read_access(self, file_ids: Iterable[str]) -> dict[str, ReadAccess]:
        """Verify access using metadata fetched for this call only."""
        ids = dict.fromkeys(file_ids)
        if not ids:
            return {}
        listing = ScanResult()
        try:
            root = self._root()
            if root.trashed is not False:
                return dict.fromkeys(ids, "unknown")
            matches = self._branch_matches(root, listing)
        except DriveError:
            return dict.fromkeys(ids, "unknown")
        if not listing.complete:
            return dict.fromkeys(ids, "unknown")
        branches = {name: next(iter(folders)) for name, folders in matches.items() if len(folders) == 1}
        parents: dict[str, DriveFile | DriveError] = {}

        def get_parent(parent_id: str) -> DriveFile:
            if parent_id not in parents:
                try:
                    parents[parent_id] = self.transport.get(parent_id, shared=True)
                except DriveError as exc:
                    parents[parent_id] = exc
            result = parents[parent_id]
            if isinstance(result, DriveError):
                raise result
            if result.trashed is None or (result.can_list_children is False and not result.trashed):
                raise DriveError("scope_unknown")
            return result

        return {file_id: self._verify_file(file_id, branches, get_parent) for file_id in ids}

    def _verify_file(
        self, file_id: str, branches: dict[str, str], get_parent: Callable[[str], DriveFile],
    ) -> ReadAccess:
        try:
            entry = self.transport.get(file_id, shared=True)
        except DriveError as exc:
            return "denied" if exc.code == "permission_denied" else "unknown"
        if entry.id != file_id:
            return "unknown"
        if entry.trashed or entry.mime_type == SHORTCUT:
            return "outside"
        if entry.trashed is not False:
            return "unknown"
        if self.config.export_mime_types.get(entry.mime_type, entry.mime_type) not in BINARY_FORMATS:
            return "outside"
        if entry.can_download is False:
            return "denied"
        try:
            scope = self._scope(entry, branches, get_parent=get_parent)
        except DriveError:
            return "unknown"
        if scope == "outside":
            return "outside"
        return "allowed" if scope == "inside" and entry.can_download is True else "unknown"

    def classify_missing(self, file_id: str, result: ScanResult) -> MissingFile:
        if result.complete and file_id not in result.files:
            try:
                self._root()
                entry = self.transport.get(file_id, shared=True)
                if self._scope(entry, result.branches) == "outside":
                    return "outside"
            except DriveError:
                pass
        return "unknown"

    def download(self, file_id: str, result: ScanResult) -> DownloadedDocument:
        if file_id not in result.files:
            raise DriveError("not_scanned", file_id)
        self._root()
        entry = self.transport.get(file_id, shared=True)
        scope = self._scope(entry, result.branches)
        if scope != "inside":
            raise DriveError("out_of_scope" if scope == "outside" else "scope_unknown", file_id)
        previous = result.files[file_id]
        if (previous.version, previous.modified_time) != (entry.version, entry.modified_time):
            raise DriveError("revision_changed", file_id)
        if entry.can_download is False:
            raise DriveError("permission_denied", file_id)
        export_mime = self.config.export_mime_types.get(entry.mime_type)
        extension = BINARY_FORMATS.get(export_mime or entry.mime_type)
        if extension is None:
            raise DriveError("unsupported_format", file_id)
        max_bytes = self.config.max_download_bytes
        if not export_mime and entry.size is not None and entry.size > max_bytes:
            raise DriveError("size_limit", file_id)
        content = self.transport.media(
            file_id, shared=bool(entry.drive_id), export_mime=export_mime, max_bytes=max_bytes
        )
        if not content:
            raise DriveError("empty_download", file_id)
        if len(content) > max_bytes:
            raise DriveError("size_limit", file_id)
        if not export_mime and entry.size is not None and len(content) != entry.size:
            raise DriveError("size_mismatch", file_id)
        if not export_mime and entry.md5_checksum:
            if md5(content, usedforsecurity=False).hexdigest() != entry.md5_checksum.lower():
                raise DriveError("checksum_mismatch", file_id)
        latest = self.transport.get(file_id, shared=True)
        if (
            (entry.version, entry.modified_time, entry.parents) != (latest.version, latest.modified_time, latest.parents)
            or (entry.mime_type, entry.md5_checksum) != (latest.mime_type, latest.md5_checksum)
            or latest.can_download is False
            or self._scope(latest, result.branches) != "inside"
        ):
            raise DriveError("revision_or_scope_changed", file_id)
        return DownloadedDocument(latest, extension, content)

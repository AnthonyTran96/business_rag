from hashlib import md5

import pytest
from google.oauth2.credentials import Credentials
from requests import ConnectionError

from business_rag.config import load_config
from business_rag.drive_http import GoogleDriveTransport
from business_rag.drive_source import FOLDER, SHORTCUT, DriveError, DriveFile, DriveSource


def entry(id, name=None, mime="application/pdf", **fields):
    return {"id": id, "name": name or id, "mimeType": mime, "trashed": False, **fields}


class MockDrive:
    def __init__(self):
        self.root = entry("root", mime=FOLDER, driveId="shared")
        self.isd = entry("isd", "ISD", FOLDER, parents=["root"])
        self.nested = entry("nested", mime=FOLDER, parents=["isd"])
        self.other = entry("other", "ISD", FOLDER, parents=["root"])
        self.outside = entry("outside", mime=FOLDER, driveId="outside")
        self.pdf = entry("f", "f.pdf", parents=["nested"], version="8")
        self.direct = entry("direct", parents=["root"], capabilities={"canDownload": True})
        self.other_pdf = entry("other-pdf", parents=["other"])
        self.pages = {
            ("root", None): {"files": [self.isd, self.other, self.direct]},
            ("isd", None): {"files": [self.nested, entry("shortcut", mime=SHORTCUT)]},
            ("other", None): {"files": [self.other_pdf, entry("trashed") | {"trashed": True}]},
            ("nested", None): {"files": [], "nextPageToken": "a"},
            ("nested", "a"): {"files": [self.pdf]},
        }
        self.objects = {value["id"]: value for value in (
            self.root, self.isd, self.nested, self.other, self.outside,
            self.pdf, self.direct, self.other_pdf,
        )}
        self.payload = b"sample"
        self.after = None

    def get(self, file_id, *, shared):
        if file_id not in self.objects:
            raise DriveError("not_found", file_id)
        return DriveFile.from_api(self.objects[file_id])

    def list_page(self, parent, token, drive_id):
        assert drive_id == "shared"
        value = self.pages[parent, token]
        if isinstance(value, Exception):
            raise value
        return value

    def media(self, file_id, *, shared, export_mime, max_bytes):
        assert file_id in {"f", "direct"}
        assert export_mime == self.expected_export
        if self.after:
            self.objects[file_id] = self.after
        return self.payload


@pytest.fixture
def drive(config_path):
    config = load_config(config_path).source.model_copy(update={
        "folder_id": "root", "shared_drive": True,
    })
    transport = MockDrive()
    transport.expected_export = None
    return DriveSource(config, transport), transport


def test_scan_nested_and_empty_page(drive):
    source, transport = drive
    result = source.scan()
    assert result.complete
    assert result.folders == {"root", "isd", "nested", "other"}
    assert set(result.files) == {"f", "direct", "other-pdf"}
    assert result.files["f"].parents == ("nested",)
    assert result.files["f"].can_download is None
    assert source.download("direct", result).content == b"sample"
    transport.pages["root", None] = {"files": []}
    empty = source.scan()
    assert empty.complete and not empty.files


@pytest.mark.parametrize("later_page,code", [
    (DriveError("permission_denied"), "permission_denied"),
    ({"incompleteSearch": True}, "incomplete_search"),
    ({"nextPageToken": "a"}, "repeated_page_token"),
])
def test_partial_scan_preserves_evidence(drive, later_page, code):
    source, transport = drive
    transport.pages["nested", None]["files"] = [transport.pdf]
    transport.pages["nested", "a"] = later_page
    result = source.scan()
    assert not result.complete
    assert set(result.files) == {"f", "direct", "other-pdf"}
    assert result.issues == [("nested", code)]
    assert source.classify_missing("old", result) == "unknown"


def test_removed_and_unknown_are_distinct(drive):
    source, transport = drive
    result = source.scan()
    transport.objects["moved"] = entry("moved", parents=["outside"])
    transport.objects["trashed"] = entry("trashed", trashed=True)
    assert source.classify_missing("moved", result) == "outside"
    assert source.classify_missing("trashed", result) == "outside"
    assert source.classify_missing("missing", result) == "unknown"
    transport.root["capabilities"] = {"canListChildren": False}
    assert not source.scan().complete
    assert source.classify_missing("moved", result) == "unknown"


def test_verify_file_moved_outside_configured_folder_in_my_drive(drive):
    source, transport = drive
    source = DriveSource(source.config.model_copy(update={
        "folder_id": "isd", "shared_drive": False,
    }), transport)
    my_drive = entry("my-drive", mime=FOLDER)
    transport.objects.update({"root": my_drive, "my-drive": my_drive})
    transport.objects["f"] = transport.pdf | {
        "parents": ["my-drive"], "capabilities": {"canDownload": True},
    }

    assert source.verify_read_access(["f"]) == {"f": "outside"}


def test_download_pdf_then_detect_revision_and_scope_change(drive):
    source, transport = drive
    result = source.scan()
    doc = source.download("f", result)
    assert doc.extension == ".pdf" and doc.content == b"sample"
    transport.after = transport.pdf | {"version": "9"}
    with pytest.raises(DriveError, match="revision_or_scope_changed"):
        source.download("f", result)
    transport.objects["f"] = transport.pdf | {"parents": ["outside"]}
    with pytest.raises(DriveError, match="out_of_scope"):
        source.download("f", result)


@pytest.mark.parametrize("fields,error", [
    ({"capabilities": {"canDownload": False}}, "permission_denied"),
    ({"size": "999999999"}, "size_limit"),
    ({"size": "1"}, "size_mismatch"),
    ({"md5Checksum": "0" * 32}, "checksum_mismatch"),
    ({"mimeType": "application/vnd.google-apps.document"}, "unsupported_format"),
])
def test_invalid_download_is_classified(drive, fields, error):
    source, transport = drive
    transport.objects["f"].update(fields)
    with pytest.raises(DriveError, match=error):
        source.download("f", source.scan())


def test_matching_checksum_and_native_export(drive):
    source, transport = drive
    transport.pdf["md5Checksum"] = md5(transport.payload, usedforsecurity=False).hexdigest()
    assert source.download("f", source.scan()).content == transport.payload
    mime = "application/vnd.google-apps.document"
    transport.pdf["mimeType"] = mime
    transport.expected_export = "application/pdf"
    source = DriveSource(source.config.model_copy(update={
        "export_mime_types": {mime: "application/pdf"},
    }), transport)
    assert source.download("f", source.scan()).extension == ".pdf"


def test_empty_payload_is_not_treated_as_downloaded(drive):
    source, transport = drive
    transport.payload = b""
    with pytest.raises(DriveError, match="empty_download"):
        source.download("f", source.scan())


@pytest.mark.parametrize("mime,name,supported", [
    ("text/markdown", "knowledge.md", True),
    ("text/x-markdown", "notes", True),
    ("text/plain", "KNOWLEDGE.MD", True),
    ("application/octet-stream", "rules.Markdown", True),
    ("text/plain", "notes.txt", False),
    ("application/zip", "notes.md", False),
    ("application/vnd.google-apps.document", "notes.md", False),
])
def test_markdown_download_and_verification_share_format_rules(drive, mime, name, supported):
    source, transport = drive
    transport.pdf.update(mimeType=mime, name=name, capabilities={"canDownload": True},
                         size=str(len(transport.payload)),
                         md5Checksum=md5(transport.payload, usedforsecurity=False).hexdigest())
    scan = source.scan()
    if not supported:
        with pytest.raises(DriveError, match="unsupported_format"):
            source.download("f", scan)
        assert source.verify_read_access(["f"]) == {"f": "outside"}
        return
    assert source.download("f", scan).extension == ".md"
    assert source.verify_read_access(["f"]) == {"f": "allowed"}
    transport.pdf["md5Checksum"] = "0" * 32
    with pytest.raises(DriveError, match="checksum_mismatch"):
        source.download("f", source.scan())
    transport.pdf["size"] = "999999999"
    with pytest.raises(DriveError, match="size_limit"):
        source.download("f", source.scan())
    transport.pdf["size"] = "1"
    with pytest.raises(DriveError, match="size_mismatch"):
        source.download("f", source.scan())
    transport.pdf["capabilities"]["canDownload"] = False
    assert source.verify_read_access(["f"]) == {"f": "denied"}
    transport.pdf["capabilities"]["canDownload"] = True
    transport.pdf["parents"] = ["outside"]
    assert source.verify_read_access(["f"]) == {"f": "outside"}
    with pytest.raises(DriveError, match="out_of_scope"):
        source.download("f", scan)


def test_markdown_download_rejects_revision_or_name_change(drive):
    source, transport = drive
    transport.pdf.update(mimeType="text/plain", name="notes.md")
    scan = source.scan()
    transport.after = transport.pdf | {"version": "9"}
    with pytest.raises(DriveError, match="revision_or_scope_changed"):
        source.download("f", scan)
    transport.objects["f"] = transport.pdf
    transport.after = transport.pdf | {"name": "notes.txt"}
    with pytest.raises(DriveError, match="revision_or_scope_changed"):
        source.download("f", scan)


class Response:
    def __init__(self, status=200, headers=None, chunks=()):
        self.status_code = status
        self.headers = headers or {}
        self.chunks = chunks

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def iter_content(self, **kwargs):
        return iter(self.chunks)

    @property
    def content(self):
        return b"".join(self.chunks)


@pytest.mark.parametrize("responses,expected,backoff", [
    ([ConnectionError(), Response(429), Response(chunks=(b"ok",))], b"ok", [0.25, 0.5]),
    ([Response(503), Response(403, chunks=(b'{"error":{"errors":[{"reason":"rateLimitExceeded"}]}}',)),
      Response(chunks=(b"ok",))], b"ok", [0.25, 0.5]),
    ([Response(403)], "permission_denied", []),
    ([Response(416)], "range_rejected", []),
    ([Response(headers={"Content-Length": "10"})], "size_limit", []),
    ([Response(chunks=(b"a", b"bc"))], "size_limit", []),
])
def test_http_download_budget_and_errors(monkeypatch, responses, expected, backoff):
    elapsed = []
    with GoogleDriveTransport(Credentials("fake"), 1.0, clock=lambda: sum(elapsed), delay=elapsed.append) as transport:
        queue = iter(responses)

        def get(url, **kwargs):
            assert kwargs["stream"]
            assert kwargs["timeout"] <= 1.0
            assert kwargs["params"]["alt"] == "media" and "headers" not in kwargs
            response = next(queue)
            if isinstance(response, Exception):
                raise response
            return response

        monkeypatch.setattr(transport.session, "get", get)
        if isinstance(expected, bytes):
            assert transport.media("f", shared=True, export_mime=None, max_bytes=2) == expected
        else:
            with pytest.raises(DriveError, match=expected):
                transport.media("f", shared=True, export_mime=None, max_bytes=2)
    assert elapsed == backoff


def test_http_retry_stops_when_backoff_exceeds_budget(monkeypatch):
    with GoogleDriveTransport(Credentials("fake"), 0.1, clock=lambda: 0, delay=pytest.fail) as transport:
        monkeypatch.setattr(transport.session, "get", lambda *args, **kwargs: Response(429))
        with pytest.raises(DriveError, match="timeout"):
            transport.media("f", shared=False, export_mime=None, max_bytes=2)


def test_verify_current_access_with_root_files_and_shared_ancestors(drive, monkeypatch):
    source, transport = drive
    transport.pdf["capabilities"] = {"canDownload": True}
    transport.objects["g"] = entry("g", parents=["nested"], capabilities={"canDownload": True})
    get = transport.get
    calls = []

    def tracked_get(file_id, *, shared):
        assert shared
        calls.append(file_id)
        return get(file_id, shared=shared)

    monkeypatch.setattr(transport, "get", tracked_get)
    monkeypatch.setattr(transport, "media", lambda *a, **kw: pytest.fail("verifier downloaded content"))
    monkeypatch.setattr(transport, "list_page", lambda *a, **kw: pytest.fail("verifier scanned Drive"))
    assert source.verify_read_access(["direct", "f", "g", "f"]) == {
        "direct": "allowed", "f": "allowed", "g": "allowed",
    }
    assert calls.count("f") == calls.count("nested") == calls.count("isd") == 1
    transport.pdf["capabilities"]["canDownload"] = False
    assert source.verify_read_access(["f", "g"]) == {"f": "denied", "g": "allowed"}
    transport.nested["parents"] = ["outside"]
    assert source.verify_read_access(["g"]) == {"g": "outside"}


@pytest.mark.parametrize("change, expected", [
    ("cyclic_parent", "unknown"), ("denied_root", "unknown"),
    ("unknown_parent", "unknown"), ("missing_capability", "unknown"), ("unknown_trash_state", "unknown"),
    ("shortcut", "outside"), ("trashed_parent", "outside"),
    ("trashed_file", "outside"), ("wrong_id", "unknown"), ("unsupported", "outside"),
    ("moved_file", "outside"), ("authorization_error", "unknown"),
])
def test_verify_access_requires_positive_drive_evidence(drive, change, expected, monkeypatch):
    source, transport = drive
    transport.pdf["capabilities"] = {"canDownload": True}
    if change == "cyclic_parent":
        transport.nested["parents"] = ["nested"]
    elif change == "denied_root":
        transport.root["capabilities"] = {"canListChildren": False}
    elif change == "unknown_parent":
        transport.pdf.pop("parents")
    elif change == "missing_capability":
        transport.pdf.pop("capabilities")
    elif change == "unknown_trash_state":
        transport.nested.pop("trashed")
    elif change == "shortcut":
        transport.pdf["mimeType"] = SHORTCUT
    elif change == "trashed_parent":
        transport.nested["trashed"] = True
    elif change == "trashed_file":
        transport.pdf["trashed"] = True
    elif change == "wrong_id":
        transport.pdf["id"] = "unrelated"
    elif change == "unsupported":
        transport.pdf["mimeType"] = "text/plain"
    elif change == "moved_file":
        transport.pdf["parents"] = ["outside"]
    elif change == "authorization_error":
        def fail(*args, **kwargs):
            raise DriveError("authorization_required")
        monkeypatch.setattr(transport, "get", fail)
    assert source.verify_read_access(["f"]) == {"f": expected}


def test_metadata_calls_share_budget_including_retry(monkeypatch):
    elapsed = [0.0]
    with GoogleDriveTransport(
        Credentials("fake"), 10.0, deadline=0.5, clock=lambda: sum(elapsed), delay=elapsed.append,
    ) as transport:
        def first(remaining, deadline):
            assert remaining == deadline == 0.5
            elapsed.append(0.4)
            return "first"

        def temporary(remaining, deadline):
            assert 0 < remaining < 0.11 and deadline == 0.5
            raise DriveError("temporary_failure")

        assert transport._run("first", first) == "first"
        with pytest.raises(DriveError, match="timeout"):
            transport._run("next", temporary)
        assert elapsed == [0.0, 0.4]
        elapsed.append(0.2)
        with pytest.raises(DriveError, match="timeout"):
            transport._run("expired", lambda *_: pytest.fail("expired request attempted"))


def test_verification_metadata_reuses_session_with_one_deadline(monkeypatch):
    elapsed = []
    calls = []
    root = b'{"id":"root","name":"root","mimeType":"application/vnd.google-apps.folder","trashed":false}'
    responses = iter([
        Response(chunks=(root,)),
        Response(429),
        Response(chunks=(b'{"files":[]}',)),
        Response(403),
    ])
    with GoogleDriveTransport(
        Credentials("fake"), 10.0, deadline=2.0, clock=lambda: sum(elapsed), delay=elapsed.append,
    ) as transport:
        def get(url, **kwargs):
            calls.append((url, kwargs["timeout"]))
            assert kwargs["timeout"] == kwargs["max_allowed_time"]
            elapsed.append(0.1)
            return next(responses)

        monkeypatch.setattr(transport.session, "get", get)
        assert transport.get("root", shared=True).id == "root"
        assert transport.list_page("root", None, None) == {"files": []}
        with pytest.raises(DriveError, match="permission_denied"):
            transport.get("blocked", shared=True)
    assert [budget for _, budget in calls] == pytest.approx([2.0, 1.9, 1.55, 1.45])
    assert "/files/root?" in calls[0][0] and calls[1][0] == calls[2][0]


@pytest.mark.parametrize("data", [b"invalid", b"[]"])
def test_verification_metadata_rejects_invalid_response(monkeypatch, data):
    with GoogleDriveTransport(Credentials("fake"), 10.0, deadline=2.0, clock=lambda: 0.0) as transport:
        monkeypatch.setattr(transport.session, "get", lambda *args, **kwargs: Response(chunks=(data,)))
        with pytest.raises(DriveError, match="invalid_metadata"):
            transport.get("f", shared=True)

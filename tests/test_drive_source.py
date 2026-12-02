from hashlib import md5

import pytest
from google.oauth2.credentials import Credentials
from requests import ConnectionError

from business_rag.config import load_config
from business_rag.drive_http import GoogleDriveTransport
from business_rag.drive_source import FOLDER, SHORTCUT, DriveError, DriveFile, DriveSource


def entry(id, name=None, mime="application/pdf", **fields):
    return {"id": id, "name": name or id, "mimeType": mime, **fields}


class MockDrive:
    def __init__(self):
        self.root = entry("root", mime=FOLDER, driveId="shared")
        self.isd = entry("isd", "ISD", FOLDER, parents=["root"])
        self.nested = entry("nested", mime=FOLDER, parents=["isd"])
        self.other = entry("other", mime=FOLDER, parents=["root"])
        self.pdf = entry("f", "f.pdf", parents=["nested"], version="8")
        self.pages = {
            ("root", None): {"files": [self.isd, self.other]},
            ("isd", None): {"files": [self.nested, entry("shortcut", mime=SHORTCUT)]},
            ("nested", None): {"files": [], "nextPageToken": "a"},
            ("nested", "a"): {"files": [self.pdf]},
        }
        self.objects = {value["id"]: value for value in (
            self.root, self.isd, self.nested, self.other, self.pdf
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
        assert file_id == "f"
        assert export_mime == self.expected_export
        if self.after:
            self.objects[file_id] = self.after
        return self.payload


@pytest.fixture
def drive(config_path):
    config = load_config(config_path).source.model_copy(update={
        "folder_id": "root", "allowed_branches": ("ISD",), "shared_drive": True,
    })
    transport = MockDrive()
    transport.expected_export = None
    return DriveSource(config, transport), transport


def test_scan_nested_and_empty_page(drive):
    source, transport = drive
    result = source.scan()
    assert result.complete
    assert result.branches == {"ISD": "isd"}
    assert set(result.files) == {"f"}
    assert result.files["f"].parents == ("nested",)
    assert result.files["f"].can_download is None
    transport.pages["root", None]["files"].append(entry("dupe", "ISD", FOLDER))
    assert source.scan().issues == [("root", "branch_ambiguous")]
    transport.pages["root", None] = {"files": []}
    assert source.scan().issues == [("root", "branch_missing")]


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
    assert set(result.files) == {"f"}
    assert result.issues == [("nested", code)]
    assert source.classify_missing("old", result) == "unknown"


def test_removed_and_unknown_are_distinct(drive):
    source, transport = drive
    result = source.scan()
    transport.objects["moved"] = entry("moved", parents=["other"])
    transport.objects["trashed"] = entry("trashed", trashed=True)
    assert source.classify_missing("moved", result) == "outside"
    assert source.classify_missing("trashed", result) == "outside"
    assert source.classify_missing("missing", result) == "unknown"
    transport.root["capabilities"] = {"canListChildren": False}
    assert not source.scan().complete
    assert source.classify_missing("moved", result) == "unknown"


def test_download_pdf_then_detect_revision_and_scope_change(drive):
    source, transport = drive
    result = source.scan()
    doc = source.download("f", result)
    assert doc.extension == ".pdf" and doc.content == b"sample"
    transport.after = transport.pdf | {"version": "9"}
    with pytest.raises(DriveError, match="revision_or_scope_changed"):
        source.download("f", result)
    transport.objects["f"] = transport.pdf | {"parents": ["other"]}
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

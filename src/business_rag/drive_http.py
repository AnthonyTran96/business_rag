"""Google Drive requests with sanitized errors and a bounded retry budget."""

import json
from time import monotonic, sleep
from urllib.parse import quote

import httplib2
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import AuthorizedSession
from google.oauth2.credentials import Credentials
from google_auth_httplib2 import AuthorizedHttp
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from requests import RequestException

from business_rag.drive_source import DriveError, DriveFile

METADATA_FIELDS = (
    "id,name,mimeType,parents,version,modifiedTime,webViewLink,driveId,trashed,size,"
    "md5Checksum,capabilities(canListChildren,canDownload),permissions(id,type,role)"
)
DRIVE_URL = "https://www.googleapis.com/drive/v3/files"
RATE_LIMIT_REASONS = {"rateLimitExceeded", "userRateLimitExceeded"}


def _http_failure(status: int, reasons: set[str], file_id: str) -> DriveError:
    if status == 429 or status in range(500, 600) or (status == 403 and reasons & RATE_LIMIT_REASONS):
        return DriveError("temporary_failure", file_id)
    code = {
        401: "authorization_required", 403: "permission_denied",
        404: "not_found", 416: "range_rejected",
    }.get(status, "request_failed")
    return DriveError(code, file_id)


def _reasons(data: bytes) -> set[str]:
    try:
        return {item["reason"] for item in json.loads(data)["error"]["errors"]}
    except (ValueError, UnicodeError, TypeError, KeyError):
        return set()


class GoogleDriveTransport:
    def __init__(self, credentials: Credentials, timeout: float, *, deadline=None, clock=monotonic, delay=sleep):
        # Refresh is handled under the token-store lock before constructing this transport.
        self.credentials = Credentials(credentials.token)
        self.timeout = timeout
        self.deadline = deadline
        self.clock = clock
        self.delay = delay
        self.session = AuthorizedSession(self.credentials, max_refresh_attempts=0)
        self.files = build(
            "drive", "v3", credentials=self.credentials, cache_discovery=False, static_discovery=True
        ).files()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.session.close()
        self.files.close()

    def _run(self, file_id, action):
        deadline = self.clock() + self.timeout
        if self.deadline is not None:
            deadline = min(deadline, self.deadline)
        for attempt in range(3):
            remaining = deadline - self.clock()
            if remaining <= 0:
                raise DriveError("timeout", file_id)
            try:
                result = action(remaining, deadline)
                if self.clock() >= deadline:
                    raise DriveError("timeout", file_id)
                return result
            except HttpError as exc:
                error = _http_failure(exc.resp.status, _reasons(exc.content), file_id)
            except (RequestException, httplib2.HttpLib2Error, GoogleAuthError, OSError):
                error = DriveError("temporary_failure", file_id)
            except DriveError as exc:
                error = exc
            if self.clock() >= deadline:
                raise DriveError("timeout", file_id) from None
            if error.code != "temporary_failure" or attempt == 2:
                raise error from None
            backoff = 0.25 * (2 ** attempt)
            if self.clock() + backoff >= deadline:
                raise DriveError("timeout", file_id) from None
            self.delay(backoff)
        raise AssertionError("unreachable retry state")

    def _execute(self, request, file_id):
        if self.deadline is not None:
            return self._execute_verification(request, file_id)

        def action(remaining, deadline):
            http = AuthorizedHttp(
                self.credentials, http=httplib2.Http(timeout=remaining), max_refresh_attempts=0
            )
            try:
                return request.execute(http=http, num_retries=0)
            finally:
                http.close()

        return self._run(file_id, action)

    def _execute_verification(self, request, file_id):
        # A retrieval call owns this session. Reuse its connection for checks under the shared deadline.
        def action(remaining, deadline):
            with self.session.get(
                request.uri, headers=request.headers, timeout=remaining, max_allowed_time=remaining,
            ) as response:
                data = response.content
                if response.status_code != 200:
                    raise _http_failure(response.status_code, _reasons(data), file_id)
                try:
                    metadata = json.loads(data)
                except (ValueError, UnicodeError):
                    raise DriveError("invalid_metadata", file_id) from None
                if not isinstance(metadata, dict):
                    raise DriveError("invalid_metadata", file_id)
                return metadata

        return self._run(file_id, action)

    def get(self, file_id, *, shared):
        request = self.files.get(fileId=file_id, supportsAllDrives=shared, fields=METADATA_FIELDS)
        metadata = self._execute(request, file_id)
        try:
            return DriveFile.from_api(metadata)
        except (KeyError, TypeError, ValueError, AttributeError):
            raise DriveError("invalid_metadata", file_id) from None

    def list_page(self, parent, token, drive_id):
        escaped_parent = parent.replace("\\", "\\\\").replace("'", "\\'")
        options = {"corpora": "drive", "driveId": drive_id} if drive_id else {}
        request = self.files.list(
            q=f"'{escaped_parent}' in parents and trashed = false",
            pageToken=token, pageSize=1000, supportsAllDrives=True,
            includeItemsFromAllDrives=bool(drive_id), **options,
            fields=f"nextPageToken,incompleteSearch,files({METADATA_FIELDS})",
        )
        return self._execute(request, parent)

    def media(self, file_id, *, shared, export_mime, max_bytes):
        url = f"{DRIVE_URL}/{quote(file_id, safe='')}"
        if export_mime:
            url += "/export"
            params = {"mimeType": export_mime}
        else:
            params = {"alt": "media", "supportsAllDrives": str(shared).lower()}

        def action(remaining, deadline):
            with self.session.get(
                url, params=params, timeout=remaining, max_allowed_time=remaining, stream=True
            ) as response:
                if response.status_code != 200:
                    reasons = set()
                    if response.status_code == 403:
                        first_chunk = next(response.iter_content(chunk_size=8192), b"")
                        reasons = _reasons(first_chunk)
                    raise _http_failure(response.status_code, reasons, file_id)
                length = response.headers.get("Content-Length", "")
                if length.isdecimal() and int(length) > max_bytes:
                    raise DriveError("size_limit", file_id)
                content = bytearray()
                for block in response.iter_content(chunk_size=64 * 1024):
                    if self.clock() >= deadline:
                        raise DriveError("timeout", file_id)
                    if len(content) + len(block) > max_bytes:
                        raise DriveError("size_limit", file_id)
                    content.extend(block)
                return bytes(content)

        return self._run(file_id, action)

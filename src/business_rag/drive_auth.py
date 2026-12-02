"""Interactive Drive consent and non-interactive loading of saved credentials."""

import argparse
import json
import logging
from time import monotonic
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from filelock import FileLock, Timeout
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow, WSGITimeoutError
from oauthlib.oauth2 import OAuth2Error
from requests import RequestException

from business_rag.config import ConfigError, ProjectConfig, load_config

DRIVE_SCOPES = ("https://www.googleapis.com/auth/drive.readonly",)
TOKEN_URI = "https://oauth2.googleapis.com/token"
CONSENT_URI = "https://accounts.google.com/o/oauth2/auth"


class DriveAuthError(RuntimeError):
    """A sanitized user-actionable authentication failure."""


def _desktop_client(path: Path) -> dict:
    try:
        client = json.loads(path.read_text(encoding="utf-8-sig"))["installed"]
        if (
            client["auth_uri"] == CONSENT_URI
            and client["token_uri"] == TOKEN_URI
            and all(isinstance(client[key], str) and client[key] for key in ("client_id", "client_secret"))
        ):
            return client
    except (OSError, ValueError, KeyError, TypeError):
        pass
    raise DriveAuthError("Cannot load Google OAuth Desktop credentials from source.credentials_path")


def _token_path(config: ProjectConfig) -> Path:
    config.source.require_scope()
    path = config.source.token_path or config.source.credentials_path.with_name("token.json")
    if path.resolve() == config.source.credentials_path.resolve():
        raise DriveAuthError("OAuth token path must differ from the credentials path")
    return path


def _write_token(path: Path, credentials: Credentials) -> None:
    temp = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False
        ) as stream:
            temp = Path(stream.name)
            stream.write(credentials.to_json())
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def authorize(config: ProjectConfig, *, flow_factory=InstalledAppFlow.from_client_config) -> None:
    path = _token_path(config)
    client = _desktop_client(config.source.credentials_path)
    try:
        flow = flow_factory({"installed": client}, scopes=DRIVE_SCOPES, autogenerate_code_verifier=True)
        credentials = flow.run_local_server(
            host="localhost", bind_addr="127.0.0.1", port=0, timeout_seconds=180,
            authorization_prompt_message="Complete Google consent in the browser.",
            success_message="Authorization received. You can close this tab.",
            prompt="consent", include_granted_scopes="false",
        )
        if not credentials.refresh_token or set(credentials.granted_scopes or credentials.scopes or ()) != set(DRIVE_SCOPES):
            raise DriveAuthError("Google did not grant the required read-only Drive scope and refresh token")
        path.parent.mkdir(parents=True, exist_ok=True)
        with FileLock(str(path) + ".lock", timeout=config.timeout_seconds):
            _write_token(path, credentials)
    except (OSError, ValueError, OAuth2Error, RequestException, GoogleAuthError, Timeout, WSGITimeoutError):
        raise DriveAuthError("Google consent or local token storage failed. Run the Drive login command again") from None


def load_credentials(config: ProjectConfig, *, request_factory=Request, deadline: float | None = None) -> Credentials:
    path = _token_path(config)
    client = _desktop_client(config.source.credentials_path)
    if not path.is_file():
        raise DriveAuthError("Drive token is missing. Run python -m business_rag.drive_auth --config <path>")
    def remaining() -> float:
        timeout = config.timeout_seconds if deadline is None else min(config.timeout_seconds, deadline - monotonic())
        if timeout <= 0:
            raise DriveAuthError("Drive token verification timed out")
        return timeout

    try:
        with FileLock(str(path) + ".lock", timeout=remaining()):
            token = json.loads(path.read_text(encoding="utf-8-sig"))
            if (
                set(token.get("scopes") or ()) != set(DRIVE_SCOPES)
                or token.get("client_id") != client["client_id"]
                or not token.get("refresh_token")
            ):
                raise ValueError("Token does not match client or scopes")
            token.update(client_secret=client["client_secret"], token_uri=TOKEN_URI)
            credentials = Credentials.from_authorized_user_info(token, scopes=DRIVE_SCOPES)
            if not credentials.valid:
                request = request_factory()

                def bounded_request(*args, **kwargs):
                    kwargs["timeout"] = remaining()
                    return request(*args, **kwargs)

                credentials.refresh(bounded_request)
                _write_token(path, credentials)
            return credentials
    except Timeout:
        raise DriveAuthError("Drive token is in use by another process. Try again") from None
    except (OSError, ValueError, TypeError, AttributeError, GoogleAuthError, RequestException):
        raise DriveAuthError("Cannot use the saved Drive token. Run python -m business_rag.drive_auth --config <path>") from None


def main() -> int:
    parser = argparse.ArgumentParser(description="Authorize read-only Google Drive access")
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args()
    logging.disable(logging.CRITICAL)
    try:
        authorize(load_config(args.config))
    except (ConfigError, DriveAuthError) as exc:
        parser.exit(1, f"{exc}\n")
    print("Drive authorization saved locally.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

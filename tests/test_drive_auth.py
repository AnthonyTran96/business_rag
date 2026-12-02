import json
from datetime import datetime, timedelta, timezone

import pytest
from filelock import FileLock
from google.auth.exceptions import RefreshError
from google.oauth2.credentials import Credentials

from business_rag.config import load_config
from business_rag.drive_auth import DRIVE_SCOPES, DriveAuthError, authorize, load_credentials


@pytest.fixture
def drive_config(config_path):
    config = load_config(config_path).model_copy(update={"timeout_seconds": 0.01})
    path = config.source.credentials_path
    path.parent.mkdir()
    path.write_text(json.dumps({"installed": {
        "client_id": "example",
        "client_secret": "private-client-secret",
        "auth_uri": "https://accounts.google.com/o/oauth2/auth",
        "token_uri": "https://oauth2.googleapis.com/token",
    }}), encoding="utf-8")
    return config


def credentials(expires_in):
    return Credentials(
        "private-access", refresh_token="private-refresh",
        token_uri="https://oauth2.googleapis.com/token", client_id="example",
        client_secret="private-client-secret", scopes=DRIVE_SCOPES,
        expiry=datetime.now(timezone.utc).replace(tzinfo=None) + timedelta(minutes=expires_in),
    )


def test_login_and_token_lock(drive_config):
    class Flow:
        def run_local_server(self, **settings):
            assert settings["bind_addr"] == "127.0.0.1"
            assert settings["port"] == 0
            return credentials(60)

    def flow_factory(config, *, scopes, autogenerate_code_verifier):
        assert scopes == DRIVE_SCOPES
        assert autogenerate_code_verifier
        return Flow()

    authorize(drive_config, flow_factory=flow_factory)
    path = drive_config.source.token_path
    with FileLock(str(path) + ".lock"):
        with pytest.raises(DriveAuthError, match="in use"):
            load_credentials(drive_config)
    assert load_credentials(drive_config).token == "private-access"
    assert not list(path.parent.glob("*.tmp"))


def test_missing_expired_and_revoked_tokens(drive_config, monkeypatch):
    with pytest.raises(DriveAuthError, match="token is missing"):
        load_credentials(drive_config)
    path = drive_config.source.token_path
    path.write_text(credentials(-1).to_json(), encoding="utf-8")

    def refresh(self, request):
        self.token = "refreshed-access"
        self.expiry = credentials(60).expiry

    monkeypatch.setattr(Credentials, "refresh", refresh)
    assert load_credentials(drive_config).token == "refreshed-access"
    assert json.loads(path.read_text(encoding="utf-8"))["token"] == "refreshed-access"

    def revoked(self, request):
        raise RefreshError("private-refresh")

    path.write_text(credentials(-1).to_json(), encoding="utf-8")
    monkeypatch.setattr(Credentials, "refresh", revoked)
    with pytest.raises(DriveAuthError, match="Cannot use the saved Drive token") as error:
        load_credentials(drive_config)
    assert "private-" not in str(error.value)

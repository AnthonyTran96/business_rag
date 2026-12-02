from uuid import uuid4

import pytest
from pydantic import ValidationError

from business_rag import document_sync
from business_rag.access import require_access
from business_rag.config import AccessConfig, load_config
from business_rag.index_storage import IndexStorage, binding_for
from business_rag.sync_state import SyncError


def test_access_defaults_and_binding_compatibility(config_path):
    config = load_config(config_path)
    legacy = AccessConfig(policy="single-user")
    assert legacy.can_read and legacy.can_sync
    read_only = config.model_copy(update={"acl": AccessConfig(policy="single-user", can_sync=False)})
    index_id = uuid4()
    assert binding_for(config, index_id) == binding_for(read_only, index_id)
    assert read_only.acl.can_read and not read_only.acl.can_sync
    with pytest.raises(ValidationError):
        AccessConfig(policy="single-user", can_read="true")


def test_read_only_denies_sync_before_loading_credentials(config_path, monkeypatch):
    config = load_config(config_path)
    config = config.model_copy(update={"acl": AccessConfig(policy="single-user", can_sync=False)})
    require_access(config, "read", config.project_id)
    monkeypatch.setattr(document_sync, "load_credentials", lambda *_: pytest.fail("Drive accessed"))
    assert document_sync.sync_project(config, None).issues[0].code == "permission_denied"
    assert document_sync.sync_project(config, None, "other").issues[0].code == "project_mismatch"


def test_status_checks_scope_and_read_permission_before_lock(config_path):
    config = load_config(config_path)
    config = config.model_copy(update={"acl": AccessConfig(policy="single-user", can_read=False)})
    store = IndexStorage(config, None)
    with pytest.raises(SyncError, match="permission_denied"):
        store.read_status()
    with pytest.raises(SyncError, match="project_mismatch"):
        store.read_status("other")

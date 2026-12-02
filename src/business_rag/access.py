"""Authorize operations against the trusted local process configuration."""

from typing import Literal

from business_rag.config import ProjectConfig
from business_rag.sync_state import SyncError


def require_access(config: ProjectConfig, operation: Literal["read", "sync"], project_id: str) -> None:
    if project_id != config.project_id:
        raise SyncError("project_mismatch")
    allowed = config.acl.can_read if operation == "read" else config.acl.can_sync
    if not allowed:
        raise SyncError("permission_denied")

"""Stable local API key from RAGGER_API_KEY — idempotent, no rotate on restart."""

from __future__ import annotations

from pathlib import Path

from ragger.auth.bootstrap import LOCAL_APP, ensure_env_api_key
from ragger.auth.keys import ApiKeyService, hash_key

PEPPER = "bootstrap-pepper-0123456789abcdef01234567"
SAMPLE_KEY = "rgr_aaaaaaaaaaaaaaaa.localStableSecretValueForTestsOnly1"


def test_ensure_env_api_key_idempotent(tmp_path: Path) -> None:
    db = tmp_path / "ragger.db"
    service = ApiKeyService(db, PEPPER)
    try:
        assert ensure_env_api_key(service, SAMPLE_KEY) == "created"
        assert ensure_env_api_key(service, SAMPLE_KEY) == "exists"
        assert ensure_env_api_key(service, SAMPLE_KEY) == "exists"
        active = [k for k in service.list_keys() if k.revoked_at is None]
        assert len(active) == 1
        assert active[0].app_name == LOCAL_APP
        assert active[0].key_id == "aaaaaaaaaaaaaaaa"
        assert set(active[0].scopes) == {"read", "write"}
        principal = service.authenticate(SAMPLE_KEY, "read")
        assert principal.id == "aaaaaaaaaaaaaaaa"
        assert LOCAL_APP in principal.group_ids or "local" in principal.group_ids
    finally:
        service.close()


def test_ensure_env_api_key_empty_skipped(tmp_path: Path) -> None:
    service = ApiKeyService(tmp_path / "ragger.db", PEPPER)
    try:
        assert ensure_env_api_key(service, "") == "skipped"
        assert ensure_env_api_key(service, "   ") == "skipped"
        assert service.list_keys() == []
    finally:
        service.close()


def test_ensure_env_api_key_reactivates_revoked(tmp_path: Path) -> None:
    service = ApiKeyService(tmp_path / "ragger.db", PEPPER)
    try:
        assert ensure_env_api_key(service, SAMPLE_KEY) == "created"
        assert service.revoke_key("aaaaaaaaaaaaaaaa")
        assert ensure_env_api_key(service, SAMPLE_KEY) == "reactivated"
        assert service.authenticate(SAMPLE_KEY, "write").id == "aaaaaaaaaaaaaaaa"
        active = [k for k in service.list_keys() if k.revoked_at is None]
        assert len(active) == 1
        assert hash_key(SAMPLE_KEY, PEPPER)
    finally:
        service.close()

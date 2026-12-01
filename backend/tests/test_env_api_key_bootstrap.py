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


def test_extra_groups_grant_search_group_idempotently(tmp_path: Path) -> None:
    service = ApiKeyService(tmp_path / "ragger.db", PEPPER)
    try:
        for expected in ("created", "exists", "exists"):
            assert (
                ensure_env_api_key(service, SAMPLE_KEY, extra_groups=["simplybot", " "])
                == expected
            )
        principal = service.authenticate(SAMPLE_KEY, "read")
        assert principal.group_ids == {"local", "simplybot"}
        assert len([k for k in service.list_keys() if k.revoked_at is None]) == 1
    finally:
        service.close()


def test_extra_groups_added_to_existing_key_without_rotation(tmp_path: Path) -> None:
    service = ApiKeyService(tmp_path / "ragger.db", PEPPER)
    try:
        assert ensure_env_api_key(service, SAMPLE_KEY) == "created"
        assert service.authenticate(SAMPLE_KEY, "read").group_ids == {"local"}
        assert (
            ensure_env_api_key(service, SAMPLE_KEY, extra_groups=["simplybot"])
            == "exists"
        )
        assert service.authenticate(SAMPLE_KEY, "read").group_ids == {
            "local",
            "simplybot",
        }
    finally:
        service.close()


def test_extra_groups_keep_key_in_foreign_app(tmp_path: Path) -> None:
    service = ApiKeyService(tmp_path / "ragger.db", PEPPER)
    try:
        gid = service.create_group("simplybot", slug="simplybot")
        issued = service.create_key(
            app_name="simplybot", group_ids=[gid], scopes=["read"]
        )
        assert (
            ensure_env_api_key(service, issued.key, extra_groups=["simplybot", "docs"])
            == "exists"
        )
        info = service.get_key(issued.key.split(".")[0][4:])
        assert info is not None and info.app_name == "simplybot"
        assert set(info.group_ids) == {"simplybot", "docs"}
    finally:
        service.close()


def test_invalid_extra_group_slug_does_not_break_startup(tmp_path: Path) -> None:
    service = ApiKeyService(tmp_path / "ragger.db", PEPPER)
    try:
        assert (
            ensure_env_api_key(service, SAMPLE_KEY, extra_groups=["Bad Slug!"])
            == "created"
        )
        assert service.authenticate(SAMPLE_KEY, "read").group_ids == {"local"}
    finally:
        service.close()

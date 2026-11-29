"""Admin CLI: groups and API keys (AUTH-06). UI comes in R4.

    ragger-admin group create NAME | list
    ragger-admin key create --app APP --group NAME... [--scope read|write]...
        [--rate-limit N]
    ragger-admin key list | rotate KEY_ID | revoke KEY_ID

A new key is printed once on stdout; only its keyed hash is stored.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys

from ragger.auth.keys import DEFAULT_RATE_LIMIT, SCOPES, ApiKeyService, ConfigError
from ragger.config import Settings, ensure_data_dirs


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ragger-admin", description=__doc__)
    top = p.add_subparsers(dest="area", required=True)
    group = top.add_parser("group").add_subparsers(dest="cmd", required=True)
    group.add_parser("create").add_argument("name")
    group.add_parser("list")
    key = top.add_parser("key").add_subparsers(dest="cmd", required=True)
    create = key.add_parser("create")
    create.add_argument("--app", required=True)
    create.add_argument("--group", action="append", required=True, dest="groups")
    create.add_argument("--scope", action="append", choices=SCOPES, dest="scopes")
    create.add_argument("--rate-limit", type=int, default=DEFAULT_RATE_LIMIT)
    key.add_parser("list")
    key.add_parser("rotate").add_argument("key_id")
    key.add_parser("revoke").add_argument("key_id")
    return p


def run(args: argparse.Namespace, service: ApiKeyService) -> int:
    if args.area == "group":
        if args.cmd == "create":
            print(service.create_group(args.name))
        else:
            for gid, gname in service.list_groups():
                print(f"{gid}\t{gname}")
        return 0
    if args.cmd == "create":
        ids = []
        for name in args.groups:
            group_id = service.group_id_by_name(name)
            if group_id is None:
                print(f"unknown group: {name}", file=sys.stderr)
                return 2
            ids.append(group_id)
        if args.rate_limit < 1:
            print("--rate-limit must be >= 1", file=sys.stderr)
            return 2
        issued = service.create_key(
            app_name=args.app,
            group_ids=ids,
            scopes=args.scopes or ["read"],
            rate_limit_per_minute=args.rate_limit,
        )
        print(f"key_id: {issued.key_id}")
        print(f"key: {issued.key}")
        print("Store this key now; it cannot be shown again.", file=sys.stderr)
        return 0
    if args.cmd == "list":
        for k in service.list_keys():
            state = f"revoked {k.revoked_at}" if k.revoked_at else "active"
            print(f"{k.key_id}\t{k.app_name}\t{','.join(k.scopes)}\t{state}")
        return 0
    if args.cmd == "rotate":
        rotated = service.rotate_key(args.key_id)
        if rotated is None:
            print("unknown or already revoked key", file=sys.stderr)
            return 1
        print(f"key_id: {rotated.key_id}")
        print(f"key: {rotated.key}")
        print(
            f"Old key {args.key_id} is revoked. Store the new key now.", file=sys.stderr
        )
        return 0
    if not service.revoke_key(args.key_id):
        print("unknown or already revoked key", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    settings = Settings()
    ensure_data_dirs(settings)
    try:
        service = ApiKeyService(
            settings.sqlite_path(), settings.ragger_api_key_pepper.get_secret_value()
        )
    except ConfigError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    try:
        return run(args, service)
    except sqlite3.IntegrityError as exc:
        print(f"rejected: {exc.__class__.__name__}", file=sys.stderr)
        return 1
    finally:
        service.close()


if __name__ == "__main__":
    raise SystemExit(main())

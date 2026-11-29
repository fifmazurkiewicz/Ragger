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
    group_create = group.add_parser("create")
    group_create.add_argument("name")
    group_create.add_argument("--slug")
    group.add_parser("list")
    app = top.add_parser("app").add_subparsers(dest="cmd", required=True)
    for action in ("create", "set-groups"):
        command = app.add_parser(action)
        command.add_argument("name")
        command.add_argument("--group", action="append", required=True, dest="groups")
    app.add_parser("list")
    key = top.add_parser("key").add_subparsers(dest="cmd", required=True)
    create = key.add_parser("create")
    create.add_argument("--app", required=True)
    create.add_argument("--group", action="append", dest="groups")
    create.add_argument("--scope", action="append", choices=SCOPES, dest="scopes")
    create.add_argument("--rate-limit", type=int, default=DEFAULT_RATE_LIMIT)
    key.add_parser("list")
    rotate = key.add_parser("rotate")
    rotate.add_argument("key_id")
    rotate.add_argument(
        "--grace",
        type=int,
        default=None,
        help="seconds the old key stays valid (default: env grace setting)",
    )
    key.add_parser("revoke").add_argument("key_id")
    return p


def _groups(service: ApiKeyService, names: list[str]) -> list[str] | None:
    known = dict(service.list_groups())
    ids = []
    for name in names:
        group_id = name if name in known else service.group_id_by_name(name)
        if group_id is None:
            print(f"unknown group: {name}", file=sys.stderr)
            return None
        ids.append(group_id)
    return ids


def run(
    args: argparse.Namespace, service: ApiKeyService, default_grace: int = 0
) -> int:
    if args.area == "group":
        if args.cmd == "create":
            print(service.create_group(args.name, slug=args.slug))
        else:
            for gid, gname in service.list_groups():
                print(f"{gid}\t{gname}")
        return 0
    if args.area == "app":
        if args.cmd == "list":
            for name, groups in service.list_applications():
                print(f"{name}\t{','.join(groups)}")
            return 0
        ids = _groups(service, args.groups)
        if ids is None:
            return 2
        if args.cmd == "create":
            service.create_application(args.name, ids)
        else:
            service.set_application_groups(args.name, ids)
        return 0
    if args.cmd == "create":
        if args.groups:
            ids = _groups(service, args.groups)
        else:
            ids = list(dict(service.list_applications()).get(args.app, ()))
        if not ids:
            print("application/groups not found; create app first", file=sys.stderr)
            return 2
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
        grace = args.grace if args.grace is not None else default_grace
        if grace < 0:
            print("--grace must be >= 0", file=sys.stderr)
            return 2
        rotated = service.rotate_key(args.key_id, grace)
        if rotated is None:
            print("unknown or already revoked key", file=sys.stderr)
            return 1
        print(f"key_id: {rotated.key_id}")
        print(f"key: {rotated.key}")
        print(
            f"Old key {args.key_id} stops working in {grace}s. Store the new key now.",
            file=sys.stderr,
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
        return run(args, service, settings.ragger_api_key_rotation_grace_seconds)
    except (sqlite3.IntegrityError, ValueError) as exc:
        print(f"rejected: {exc.__class__.__name__}", file=sys.stderr)
        return 1
    finally:
        service.close()


if __name__ == "__main__":
    raise SystemExit(main())

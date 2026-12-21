"""Admin CLI: groups and API keys (AUTH-06). UI comes in R4.

    ragger-admin group create NAME | list
    ragger-admin key create --app APP --group NAME... [--scope read|write]...
        [--rate-limit N]
    ragger-admin key list | rotate KEY_ID | revoke KEY_ID

    ragger-admin user create LOGIN [--role admin|user] [--password-stdin]
    ragger-admin user set-password LOGIN [--password-stdin] | list

    ragger-admin seed simplybot            (idempotent: group + app + first key)
    ragger-admin corpus grant --group NAME [--doc DOC_ID]...
    ragger-admin corpus set-metadata --doc DOC_ID... [--product SLUG] [--doc-type SLUG]
    ragger-admin corpus import-manifest --manifest PATH [--products FILE] [--dry-run]
    ragger-admin corpus purge --doc ID [--doc ID ...] [--dry-run]
    ragger-admin corpus refetch-manifest --manifest PATH [--file PATH ...] [--dry-run]
    ragger-admin corpus backfill-titles [--dry-run]

A new key is printed once on stdout; only its keyed hash is stored.
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import sqlite3
import sys
from pathlib import Path
from uuid import UUID

from ragger.auth.keys import DEFAULT_RATE_LIMIT, SCOPES, ApiKeyService, ConfigError
from ragger.config import Settings, ensure_data_dirs
from ragger.db.users import ROLES, LoginTaken, UserStore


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
    seed = top.add_parser("seed").add_subparsers(dest="cmd", required=True)
    seed.add_parser("simplybot")
    user = top.add_parser("user").add_subparsers(dest="cmd", required=True)
    user_create = user.add_parser("create")
    user_create.add_argument("login")
    user_create.add_argument("--role", choices=ROLES, default="user")
    user_set = user.add_parser("set-password")
    user_set.add_argument("login")
    for command in (user_create, user_set):
        command.add_argument(
            "--password-stdin",
            action="store_true",
            help="read the password from stdin (default: prompt; never an argument)",
        )
    user.add_parser("list")
    corpus = top.add_parser("corpus").add_subparsers(dest="cmd", required=True)
    grant = corpus.add_parser("grant")
    grant.add_argument("--group", action="append", required=True, dest="groups")
    grant.add_argument("--doc", action="append", dest="docs", type=UUID)
    set_meta = corpus.add_parser("set-metadata")
    set_meta.add_argument("--product")
    set_meta.add_argument("--doc-type", dest="doc_type")
    set_meta.add_argument(
        "--doc", action="append", dest="docs", type=UUID, required=True
    )
    manifest = corpus.add_parser("import-manifest")
    manifest.add_argument("--manifest", type=Path, required=True)
    manifest.add_argument("--dry-run", action="store_true")
    manifest.add_argument("--products", type=Path, help="slug: Polish product name")
    purge = corpus.add_parser("purge")
    purge.add_argument("--doc", action="append", dest="docs", type=UUID, required=True)
    purge.add_argument("--dry-run", action="store_true")
    refetch = corpus.add_parser("refetch-manifest")
    refetch.add_argument("--manifest", type=Path, required=True)
    refetch.add_argument("--file", action="append", dest="files", default=[])
    refetch.add_argument("--products", type=Path)
    refetch.add_argument("--dry-run", action="store_true")
    backfill = corpus.add_parser("backfill-titles")
    backfill.add_argument("--dry-run", action="store_true")
    return p


SIMPLYBOT = "simplybot"


def _seed_simplybot(service: ApiKeyService) -> int:
    """Group + app + one read key for SimplyBot; never mints a second key."""
    if SIMPLYBOT in dict(service.list_groups()):
        group = SIMPLYBOT
    else:
        group = service.create_group(SIMPLYBOT, slug=SIMPLYBOT)
    if SIMPLYBOT not in dict(service.list_applications()):
        service.create_application(SIMPLYBOT, [group])
    if any(k.app_name == SIMPLYBOT and not k.revoked_at for k in service.list_keys()):
        print("simplybot already seeded; key exists (rotate to get a new one)")
        return 0
    issued = service.create_key(app_name=SIMPLYBOT, group_ids=[group], scopes=["read"])
    print(f"key_id: {issued.key_id}")
    print(f"key: {issued.key}")
    print("Store this key now; it cannot be shown again.", file=sys.stderr)
    return 0


async def _grant_corpus(
    settings: Settings, doc_ids: list[UUID], groups: list[str]
) -> int:
    from qdrant_client import AsyncQdrantClient

    from ragger.contracts.index import IndexingError
    from ragger.db.store import IngestStore
    from ragger.qdrant import QdrantIndex

    store = IngestStore(settings.sqlite_path())
    store.init_schema()
    client = AsyncQdrantClient(url=str(settings.qdrant_url), check_compatibility=False)
    index = QdrantIndex(client)
    if settings.qdrant_collection_alias:
        index.collection_name = settings.qdrant_collection_alias
    try:
        known = store.document_ids()
        targets = doc_ids or known
        if not set(targets) <= set(known):
            print("unknown document id", file=sys.stderr)
            return 2
        for doc_id in targets:
            await index.set_document_groups(doc_id, groups)
            store.set_document_groups(doc_id, groups)
            print(f"granted {doc_id}")
        return 0
    except IndexingError:
        print("index unavailable; nothing further changed", file=sys.stderr)
        return 1
    finally:
        await client.close()


async def _set_metadata(
    settings: Settings, doc_ids: list[UUID], metadata: dict[str, str]
) -> int:
    from qdrant_client import AsyncQdrantClient

    from ragger.contracts.index import IndexingError
    from ragger.db.store import IngestStore
    from ragger.qdrant import QdrantIndex

    store = IngestStore(settings.sqlite_path())
    store.init_schema()
    client = AsyncQdrantClient(url=str(settings.qdrant_url), check_compatibility=False)
    index = QdrantIndex(client)
    if settings.qdrant_collection_alias:
        index.collection_name = settings.qdrant_collection_alias
    try:
        if not set(doc_ids) <= set(store.document_ids()):
            print("unknown document id", file=sys.stderr)
            return 2
        for doc_id in doc_ids:
            merged = {**store.document_metadata(doc_id), **metadata}
            await index.set_document_metadata(doc_id, merged)
            store.set_document_metadata(doc_id, merged)
            print(f"metadata set {doc_id}")
        return 0
    except IndexingError:
        print("index unavailable; nothing further changed", file=sys.stderr)
        return 1
    finally:
        await client.close()


async def _backfill_titles(settings: Settings, dry_run: bool) -> int:
    from qdrant_client import AsyncQdrantClient

    from ragger.contracts.index import IndexingError
    from ragger.db.store import IngestStore
    from ragger.qdrant import QdrantIndex
    from ragger.title_backfill import plan_title_backfill

    store = IngestStore(settings.sqlite_path())
    store.init_schema()
    client = AsyncQdrantClient(url=str(settings.qdrant_url), check_compatibility=False)
    index = QdrantIndex(client)
    if settings.qdrant_collection_alias:
        index.collection_name = settings.qdrant_collection_alias
    index.ready = True  # read/payload-only; never provisions the collection
    done = 0
    changes: list[tuple[UUID, str, str]] = []
    try:
        changes = plan_title_backfill(store, settings.ragger_data_dir)
        if dry_run:
            for doc_id, old, new in changes:
                print(f"{doc_id}\t{old}\t->\t{new}")
            print(f"{len(changes)} title(s) would change (dry run)", file=sys.stderr)
            return 0
        for doc_id, _old, new in changes:
            # Index first: a failure leaves the slug title, so a rerun retries it.
            await index.set_document_title(doc_id, new)
            store.update_document_title(doc_id, new)
            done += 1
            print(f"title set {doc_id}")
        return 0
    except IndexingError:
        print("index unavailable; remaining titles unchanged", file=sys.stderr)
        return 1
    finally:
        if not dry_run:
            print(f"{done} of {len(changes)} title(s) updated", file=sys.stderr)
        await client.close()


async def _import_manifest(
    settings: Settings, path: Path, dry_run: bool, products: Path | None = None
) -> int:
    from qdrant_client import AsyncQdrantClient

    from ragger.contracts.index import IndexingError
    from ragger.corpus_ops import load_products
    from ragger.db.store import IngestStore
    from ragger.manifest import ManifestError, load_manifest
    from ragger.qdrant import QdrantIndex

    try:
        entries = load_manifest(path, products=load_products(products))
    except (ManifestError, OSError, ValueError) as exc:
        print(f"rejected: {exc}", file=sys.stderr)
        return 2
    store = IngestStore(settings.sqlite_path())
    store.init_schema()
    by_hash = store.documents_by_content_hash()
    matched = [(h, d) for h, docs in by_hash.items() if h in entries for d in docs]
    unlisted = [
        (d, f) for h, docs in by_hash.items() if h not in entries for d, f in docs
    ]
    absent = [e for h, e in entries.items() if h not in by_hash]
    client = AsyncQdrantClient(url=str(settings.qdrant_url), check_compatibility=False)
    index = QdrantIndex(client)
    if settings.qdrant_collection_alias:
        index.collection_name = settings.qdrant_collection_alias
    index.ready = True  # payload-only; never provisions the collection
    updated = unchanged = 0
    try:
        for sha, (doc_id, _filename) in matched:
            entry = entries[sha]
            merged = {**store.document_metadata(doc_id), **entry.metadata()}
            title_ok = store.document_title(doc_id) == entry.title
            meta_ok = store.document_metadata(doc_id) == merged
            if title_ok and meta_ok:
                unchanged += 1
                continue
            updated += 1
            if dry_run:
                print(f"{doc_id}\t->\t{entry.title}")
                continue
            # Index first: a failure leaves SQLite untouched, so a rerun retries.
            if not title_ok:
                await index.set_document_title(doc_id, entry.title)
                store.update_document_title(doc_id, entry.title)
            if not meta_ok:
                await index.set_document_metadata(doc_id, merged)
                store.set_document_metadata(doc_id, merged)
            print(f"manifest applied {doc_id}")
        return 0
    except IndexingError:
        print("index unavailable; remaining documents unchanged", file=sys.stderr)
        return 1
    finally:
        suffix = " (dry run)" if dry_run else ""
        print(
            f"matched {len(matched)} (updated {updated}, already current {unchanged}); "
            f"{len(absent)} manifest entries without a document; "
            f"{len(unlisted)} documents without a manifest entry{suffix}",
            file=sys.stderr,
        )
        for doc_id, filename in unlisted:
            print(f"no manifest entry: {doc_id}\t{filename}")
        await client.close()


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
    if args.area == "seed":
        return _seed_simplybot(service)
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


def _read_password(from_stdin: bool) -> str:
    if from_stdin:
        return sys.stdin.readline().rstrip("\r\n")
    first = getpass.getpass("Password: ")
    if getpass.getpass("Repeat password: ") != first:
        raise ValueError("passwords differ")
    return first


def run_user(args: argparse.Namespace, store: UserStore) -> int:
    if args.cmd == "list":
        for u in store.list_users():
            print(f"{u.id}\t{u.login}\t{u.role}")
        return 0
    try:
        password = _read_password(args.password_stdin)
        if args.cmd == "create":
            created = store.create_user(args.login, password, args.role)
            print(f"created {created.login} ({created.role})")
            return 0
        if not store.set_password(args.login, password):
            print("unknown user", file=sys.stderr)
            return 1
    except LoginTaken:
        print("login already exists", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"rejected: {exc}", file=sys.stderr)
        return 2
    print("password updated; all sessions revoked")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    settings = Settings()
    ensure_data_dirs(settings)
    if args.area == "user":
        users = UserStore(settings.sqlite_path())
        try:
            return run_user(args, users)
        finally:
            users.close()
    if args.area == "corpus" and args.cmd == "import-manifest":
        return asyncio.run(
            _import_manifest(settings, args.manifest, args.dry_run, args.products)
        )
    if args.area == "corpus" and args.cmd == "purge":
        from ragger.corpus_ops import purge

        return asyncio.run(purge(settings, args.docs, args.dry_run))
    if args.area == "corpus" and args.cmd == "refetch-manifest":
        from ragger.corpus_ops import load_products, refetch_manifest

        try:
            products = load_products(args.products)
        except (OSError, ValueError) as exc:
            print(f"rejected: {exc}", file=sys.stderr)
            return 2
        return asyncio.run(
            refetch_manifest(
                settings, args.manifest, args.files, args.dry_run, products
            )
        )
    if args.area == "corpus" and args.cmd == "backfill-titles":
        return asyncio.run(_backfill_titles(settings, args.dry_run))
    try:
        service = ApiKeyService(
            settings.sqlite_path(), settings.ragger_api_key_pepper.get_secret_value()
        )
    except ConfigError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    try:
        if args.area == "corpus" and args.cmd == "set-metadata":
            from ragger.doc_metadata import MetadataError, validate_metadata

            raw = {
                k: v
                for k, v in (("product", args.product), ("doc_type", args.doc_type))
                if v is not None
            }
            try:
                metadata = validate_metadata(raw)
            except MetadataError as exc:
                print(f"rejected: {exc}", file=sys.stderr)
                return 2
            if not metadata:
                print(
                    "nothing to set: give --product and/or --doc-type", file=sys.stderr
                )
                return 2
            return asyncio.run(_set_metadata(settings, args.docs, metadata))
        if args.area == "corpus":
            ids = _groups(service, args.groups)
            if ids is None:
                return 2
            return asyncio.run(_grant_corpus(settings, args.docs or [], ids))
        return run(args, service, settings.ragger_api_key_rotation_grace_seconds)
    except (sqlite3.IntegrityError, ValueError) as exc:
        print(f"rejected: {exc.__class__.__name__}", file=sys.stderr)
        return 1
    finally:
        service.close()


if __name__ == "__main__":
    raise SystemExit(main())

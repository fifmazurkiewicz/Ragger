"""Single-node Qdrant backup, restore to a fresh collection and atomic cutover."""

import argparse
import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile
from uuid import uuid4

import httpx


def name(value: str) -> str:
    if not re.fullmatch(r"[a-zA-Z0-9_-]+", value):
        raise ValueError("invalid collection or alias name")
    return value


def backup(client: httpx.Client, collection: str, directory: Path) -> Path:
    base = f"/collections/{name(collection)}/snapshots"
    snapshot = (
        client.post(base, params={"wait": "true"})
        .raise_for_status()
        .json()["result"]["name"]
    )
    if (
        not isinstance(snapshot, str)
        or Path(snapshot).name != snapshot
        or not snapshot.endswith(".snapshot")
    ):
        raise ValueError("unexpected snapshot name")
    with NamedTemporaryFile(dir=directory) as tmp:
        with client.stream("GET", f"{base}/{snapshot}") as response:
            response.raise_for_status()
            for chunk in response.iter_bytes():
                tmp.write(chunk)
        tmp.flush()
        target = directory / snapshot
        os.link(tmp.name, target)
    return target


def restore(client: httpx.Client, source: Path, prefix: str) -> str:
    target = f"{name(prefix)}_{uuid4().hex}"
    with source.open("rb") as stream:
        client.post(
            f"/collections/{target}/snapshots/upload",
            params={"priority": "snapshot", "wait": "true"},
            files={"snapshot": (source.name, stream)},
        ).raise_for_status()
    return target


def switch(client: httpx.Client, alias: str, target: str) -> None:
    alias, target = name(alias), name(target)
    aliases = client.get("/aliases").raise_for_status().json()["result"]["aliases"]
    current = {row["alias_name"]: row["collection_name"] for row in aliases}
    if target in current or alias == target:
        raise ValueError("target must be a physical collection")
    info = client.get(f"/collections/{target}").raise_for_status().json()["result"]
    if info["status"] != "green":
        raise ValueError("collection is not green")
    if alias in current and current[alias] != target:
        previous = (
            client.get(f"/collections/{alias}").raise_for_status().json()["result"]
        )
        for key in ("vectors", "sparse_vectors"):
            if previous["config"]["params"].get(key) != info["config"]["params"].get(
                key
            ):
                raise ValueError("incompatible vector schema")
        if {k: v["data_type"] for k, v in previous["payload_schema"].items()} != {
            k: v["data_type"] for k, v in info["payload_schema"].items()
        }:
            raise ValueError("incompatible payload indexes")
        from .qdrant import DICTIONARY_POINT

        def marker(collection: str) -> object:
            rows = (
                client.post(
                    f"/collections/{collection}/points",
                    json={"ids": [DICTIONARY_POINT], "with_payload": True},
                )
                .raise_for_status()
                .json()["result"]
            )
            return rows[0]["payload"] if rows else None

        if marker(alias) != marker(target):
            raise ValueError("incompatible BM25 dictionary")
    if current.get(alias) == target:
        return
    actions = [{"delete_alias": {"alias_name": alias}}] if alias in current else []
    actions.append({"create_alias": {"collection_name": target, "alias_name": alias}})
    client.post("/collections/aliases", json={"actions": actions}).raise_for_status()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    snapshot = sub.add_parser("backup")
    snapshot.add_argument("collection")
    snapshot.add_argument("directory", type=Path)
    recovery = sub.add_parser("restore")
    recovery.add_argument("file", type=Path)
    recovery.add_argument("prefix")
    alias = sub.add_parser("switch")
    alias.add_argument("alias")
    alias.add_argument("target")
    args = parser.parse_args()
    with httpx.Client(base_url=args.url, timeout=300) as client:
        if args.command == "backup":
            print(backup(client, args.collection, args.directory))
        elif args.command == "restore":
            print(restore(client, args.file, args.prefix))
        else:
            switch(client, args.alias, args.target)


if __name__ == "__main__":
    main()

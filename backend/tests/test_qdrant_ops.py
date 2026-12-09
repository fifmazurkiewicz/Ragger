import os
from uuid import uuid4

import httpx
import pytest

from ragger.qdrant_ops import backup, restore, switch


def test_restore_and_switch_on_disposable_collections(tmp_path):
    url = os.getenv("QDRANT_TEST_URL")
    if not url:
        pytest.skip("requires isolated Qdrant")
    original = "ops_test_" + uuid4().hex
    alias = original + "_live"
    with httpx.Client(base_url=url, timeout=60) as client:
        client.put(
            f"/collections/{original}", json={"vectors": {"size": 1, "distance": "Dot"}}
        ).raise_for_status()
        path = f"/collections/{original}/points"
        client.put(
            path,
            params={"wait": "true"},
            json={"points": [{"id": 1, "vector": [1], "payload": {"revision": 1}}]},
        ).raise_for_status()
        switch(client, alias, original)
        target = restore(client, backup(client, original, tmp_path), original)
        assert target != original
        client.put(
            path,
            params={"wait": "true"},
            json={"points": [{"id": 1, "vector": [1], "payload": {"revision": 2}}]},
        ).raise_for_status()

        def revision():
            return (
                client.get(f"/collections/{alias}/points/1")
                .raise_for_status()
                .json()["result"]["payload"]["revision"]
            )

        assert revision() == 2
        with pytest.raises(httpx.HTTPStatusError):
            switch(client, alias, original + "_missing")
        assert revision() == 2
        switch(client, alias, target)
        assert revision() == 1
        switch(client, alias, original)
        assert revision() == 2
        for collection in (original, target):
            client.delete(f"/collections/{collection}").raise_for_status()

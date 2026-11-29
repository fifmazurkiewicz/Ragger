"""SSE subscribers for job status."""

from __future__ import annotations

import asyncio
from uuid import UUID

from ragger.contracts.ingest import JobStatus


class JobEventHub:
    def __init__(self) -> None:
        self._subs: dict[UUID, list[asyncio.Queue[JobStatus]]] = {}
        self._lock = asyncio.Lock()

    async def publish(self, status: JobStatus) -> None:
        async with self._lock:
            queues = list(self._subs.get(status.job_id, []))
        for q in queues:
            await q.put(status)

    async def subscribe(self, job_id: UUID) -> asyncio.Queue[JobStatus]:
        q: asyncio.Queue[JobStatus] = asyncio.Queue()
        async with self._lock:
            self._subs.setdefault(job_id, []).append(q)
        return q

    async def unsubscribe(self, job_id: UUID, q: asyncio.Queue[JobStatus]) -> None:
        async with self._lock:
            peers = self._subs.get(job_id, [])
            if q in peers:
                peers.remove(q)
            if not peers:
                self._subs.pop(job_id, None)

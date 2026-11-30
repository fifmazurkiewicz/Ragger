"""Enrich JobStatus with in-process queue metrics (ING-11)."""

from __future__ import annotations

from ragger.app_state import AppState
from ragger.contracts.ingest import JobStatus


def job_status_for_api(state: AppState, job: JobStatus) -> JobStatus:
    position = (
        state.worker.queue_position(job.job_id) if job.status == "queued" else None
    )
    return job.model_copy(update={"queue_position": position})

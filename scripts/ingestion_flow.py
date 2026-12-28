"""Run only in the Prefect container. No access to user libraries."""

import os
import time

import httpx
from prefect import flow, task


@task(retries=3, retry_delay_seconds=5, persist_result=False)
def advance():
    response = httpx.post(
        "http://files:8030/internal/ingestion",
        headers={"X-Service-Key": os.environ["SMARTFILES_INGEST_KEY"]},
        timeout=190,
        trust_env=False,
    )
    response.raise_for_status()
    return response.json()["state"]


@flow(name="SmartFiles ingestion", persist_result=False)
def ingest():
    # Batch polls in one run, including the wait for the durable Files job.
    for _ in range(12):
        state = advance()
        if state in {"failed", "interrupted", "catalog_error", "unavailable", "missing"}:
            raise RuntimeError(f"Ingestion: {state}")
        if state == "completed":
            return state
        time.sleep(5)
    return state


if __name__ == "__main__":
    while True:
        try:
            ingest()
        except (RuntimeError, httpx.HTTPError):
            time.sleep(15)

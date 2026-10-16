"""Authorized v6 real E2E pilot; ingestion reuses the exact product baseline path."""

import hashlib
import shutil

import httpx
from evaluation_e4bc_pilot import PRICE_URL, price_identity
from real_e2e_environment import RUN, write
from real_retrieval_baseline import main as ingest

from citeweave.settings import ROOT, settings


def execute(*args):
    # Loaded after ingestion; all execution sources are frozen again before dispatch.
    from real_e2e_execution import campaign

    campaign(*args)


def recover(*args):
    from real_e2e_execution import recover_ingestion

    return recover_ingestion(*args)


def main():
    with httpx.Client(trust_env=False, timeout=20) as client:
        response = client.get(PRICE_URL)
        response.raise_for_status()
        health = client.get(settings().model_url + "/health")
        health.raise_for_status()
        if health.json().get("status") != "ready":
            raise ValueError("pilot_models_must_be_ready_before_ingestion")
    price = price_identity(response.content)
    (RUN / "official-price.html").write_bytes(response.content)
    write(RUN / "price-verification.json", price)
    source = ROOT / ".runtime/evaluation/retrieval-20261016/sources.json"
    shutil.copyfile(source, RUN / "sources.json")
    request = ROOT / ".runtime/evaluation/real-e2e-20261016/owner-request.txt"
    write(
        RUN / "authorization-receipt.json",
        dict(
            request_sha256=hashlib.sha256(request.read_bytes()).hexdigest(),
            authority="Owner supplied prompt in this chat, 2026-10-16",
            maximum_logical_tasks=44,
            maximum_generation_requests=180,
            maximum_judge_requests=44,
            maximum_cny=50,
            maximum_hours_after_first_dispatch=8,
            historical_authorizations_reused=False,
            human_labels=0,
        ),
    )
    ingest(root_override=RUN / "run-01", callback=execute, prepare_callback=recover)
    write(RUN / "database-context-finished.json", dict(owned_database_removed=True))


if __name__ == "__main__":
    main()

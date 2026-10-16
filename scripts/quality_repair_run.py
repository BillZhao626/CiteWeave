"""Owner-authorized fresh recovery; original corpus, inputs and old journals immutable."""

import hashlib
import shutil

import httpx
from evaluation_e4bc_pilot import PRICE_URL, price_identity
from real_e2e_environment import RUN, write
from real_e2e_execution import campaign, recover_ingestion
from real_retrieval_baseline import main as ingest

from citeweave.settings import ROOT


def execute(*args):
    campaign(*args, recovery=True)


def main():
    assert RUN.name == "quality-repair-20261016"
    with httpx.Client(trust_env=False, timeout=30) as client:
        response = client.get(PRICE_URL)
        response.raise_for_status()
    price = price_identity(response.content)
    (RUN / "official-price.html").write_bytes(response.content)
    write(RUN / "price-verification.json", price)
    shutil.copyfile(ROOT / ".runtime/evaluation/retrieval-20261016/sources.json", RUN / "sources.json")
    write(
        RUN / "authorization-receipt.json",
        dict(
            request_sha256=hashlib.sha256((RUN / "owner-request.txt").read_bytes()).hexdigest(),
            authority="Owner request supplied 2026-10-16; execution continues 2026-10-17 Asia/Shanghai",
            maximum_logical_tasks=120,
            maximum_generation_requests=300,
            maximum_judge_requests=60,
            maximum_cny=50,
            maximum_hours_after_first_dispatch=24,
            narrower_execution=dict(logical=43, generation=180, judge=30),
            historical_authorizations_reused=False,
            human_labels=0,
        ),
    )
    ingest(
        root_override=RUN / "run-01",
        callback=execute,
        prepare_callback=recover_ingestion,
        authorized_root=RUN,
    )
    write(RUN / "database-context-finished.json", dict(owned_database_removed=True))


if __name__ == "__main__":
    main()

"""Two exact USGS local probes, separating checkout/SQL from binding CPU work."""

import cProfile
import hashlib
import time
from unittest.mock import patch
from uuid import UUID

from evaluation_e4bc import load
from evaluation_e5_restore import run as restore
from evaluation_e5b import Store, configure
from rc_readiness import RUN
from sqlalchemy import event

from citeweave.agent_closure import ClosureTools
from citeweave.conversation_contract import Scope
from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
from citeweave.db import engine
from citeweave.evaluation.foundation.live_observation import (
    LocalStageObservation,
    RecordingBranches,
    RecordingGateway,
)
from citeweave.structural_repository import StructuralRepository
from citeweave.trace import current_trace, stage


def run():
    proposals = [
        e["proposal"]
        for e in load(RUN / "actual-two-source/agent-two-source.json")["view"]["trace"]
        if e["kind"] == "tool_result"
    ]

    def work(dataset, bindings, store, owner, external):
        configure("group60")
        by = {b.source.id: b for b in bindings}
        workspace = UUID(bindings[0].workspace_id)
        scope = Scope(
            kb_id=UUID(bindings[0].kb_id),
            version_ids=tuple(UUID(by[s].document_version_id) for s in ("nist800145", "usgs-c1301")),
        )
        target, atoms = engine(), StructuralRepository.atoms
        connect = target.connect

        def observed_connect(*args, **kwargs):
            with stage("pg_checkout_including_pre_ping"):
                return connect(*args, **kwargs)

        def observed_atoms(self, identities):
            with stage("atom_fetch_decode_validate", input_count=len(identities)):
                return atoms(self, identities)

        def before(conn, cursor, statement, parameters, context, many):
            context.rc_started = time.perf_counter()

        def after(conn, cursor, statement, parameters, context, many):
            if observer := current_trace.get():
                observer.call(
                    dict(
                        kind="SQL_CURSOR_EXECUTION",
                        statement_sha256=hashlib.sha256(statement.encode()).hexdigest(),
                        latency_ms=(time.perf_counter() - context.rc_started) * 1000,
                        operation=statement.split()[0],
                        values="NOT_CAPTURED",
                    )
                )

        event.listen(target, "before_cursor_execute", before)
        event.listen(target, "after_cursor_execute", after)
        rows = []
        try:
            with (
                patch.object(target, "connect", observed_connect),
                patch.object(StructuralRepository, "atoms", observed_atoms),
            ):
                for i in range(2):
                    observer, model, branches = (
                        LocalStageObservation(),
                        RecordingGateway(),
                        RecordingBranches(),
                    )
                    tools = ClosureTools(
                        workspace,
                        scope,
                        StructuralEvidenceRetriever(model=model, branch_query=branches),
                        timeout=8,
                    )
                    profile = cProfile.Profile()
                    token = current_trace.set(observer)
                    started = time.perf_counter()
                    try:
                        profile.enable()
                        result = tools.execute(proposals[1])
                    finally:
                        profile.disable()
                        current_trace.reset(token)
                    functions = []
                    import pstats

                    for (filename, line, function), (
                        primitive,
                        calls,
                        own,
                        cumulative,
                        callers,
                    ) in pstats.Stats(profile).stats.items():
                        functions.append(
                            dict(
                                file=filename.replace("\\", "/")
                                .split("/site-packages/")[-1]
                                .split("/src/")[-1],
                                line=line,
                                function=function,
                                calls=calls,
                                own_seconds=own,
                                cumulative_seconds=cumulative,
                            )
                        )
                    row = dict(
                        proposal=proposals[1],
                        result=result.model_dump(mode="json"),
                        elapsed_ms=(time.perf_counter() - started) * 1000,
                        stages=observer.stages,
                        calls=observer.calls,
                        model_observations=model.observations,
                        branches=branches.observations,
                        profile_top60=sorted(functions, key=lambda r: -r["cumulative_seconds"])[:60],
                        provider_calls=0,
                        limits="cProfile adds overhead; SQL cursor execution excludes all result decode/fetch work; checkout includes pre-ping",
                    )
                    store.write("probe-" + str(i), row)
                    rows.append(dict(status=result.status, elapsed_ms=row["elapsed_ms"]))
        finally:
            event.remove(target, "before_cursor_execute", before)
            event.remove(target, "after_cursor_execute", after)
        store.write(
            "diagnostic",
            dict(
                rows=rows,
                provider_calls=0,
                performance_parameters_changed=False,
                original_paid_root_cause="UNDETERMINED; original per-stage evidence absent",
            ),
        )
        print("RC_BINDING_PROFILE", rows, flush=True)

    restore(
        RUN / "tool-binding-profile",
        work=work,
        store_factory=Store,
        environment=RUN / "environment-01",
        restore_timeout=30,
    )


if __name__ == "__main__":
    run()

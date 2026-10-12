"""Finite provider-free replay of B2's two actual proposals and local stage timings."""

import time
from uuid import UUID

from evaluation_a11 import TracedRetriever
from evaluation_e4bc import load
from evaluation_e5_restore import run as restore
from evaluation_e5b import Store, configure
from rc_readiness import RUN

from citeweave.agent_closure import ClosureTools
from citeweave.conversation_contract import Scope


class DiagnosticRetriever(TracedRetriever):
    def retrieve(self, *args):
        try:
            return super().retrieve(*args)
        except Exception as exc:
            self.store.write(
                "local-failure-" + self.identity,
                dict(
                    error_class=type(exc).__name__,
                    model_observations=self.gateway.observations,
                    branch_observations=self.branches.observations,
                    provider_calls=0,
                ),
            )
            raise


def run():
    view = load(RUN / "actual-two-source/agent-two-source.json")["view"]
    proposals = [e["proposal"] for e in view["trace"] if e["kind"] == "tool_result"]

    def work(dataset, bindings, store, owner, external):
        configure("group60")
        by = {b.source.id: b for b in bindings}
        workspace = UUID(bindings[0].workspace_id)
        scope = Scope(
            kb_id=UUID(bindings[0].kb_id),
            version_ids=tuple(UUID(by[s].document_version_id) for s in ("nist800145", "usgs-c1301")),
        )
        rows = []
        for seconds in (8, 16):
            retriever = DiagnosticRetriever(store, str(seconds))
            tools = ClosureTools(workspace, scope, retriever, timeout=seconds)
            for i, proposal in enumerate(proposals):
                started = time.perf_counter()
                result = tools.execute(proposal)
                row = dict(
                    timeout_seconds=seconds,
                    proposal=proposal,
                    result=result.model_dump(mode="json"),
                    elapsed_ms=(time.perf_counter() - started) * 1000,
                    provider_calls=0,
                )
                store.write(f"probe-{seconds}-{i}", row)
                rows.append(
                    {k: row[k] for k in ("timeout_seconds", "elapsed_ms")}
                    | dict(status=result.status, tool=result.tool)
                )
        store.write(
            "diagnostic",
            dict(
                rows=rows,
                provider_calls=0,
                ranking_changes=0,
                limits="Two fixed local probes; no Provider task/retry and no default modification",
            ),
        )

    restore(
        RUN / "tool-diagnostic",
        work=work,
        store_factory=Store,
        environment=RUN / "environment-01",
        restore_timeout=30,
    )


if __name__ == "__main__":
    run()

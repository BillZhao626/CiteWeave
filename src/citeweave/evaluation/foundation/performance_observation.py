"""Opt-in local measurements on existing Trace; no durable schema or ledger."""

import hashlib
import time
from contextlib import contextmanager
from contextvars import ContextVar

from sqlalchemy import event

from citeweave.trace import current_trace, stage

enabled = ContextVar("local_performance_observation", default=False)


@contextmanager
def measured(name, **fields):
    if enabled.get():
        with stage(name, **fields) as value:
            yield value
    else:
        yield fields


@contextmanager
def observe(target):
    """Evaluation-only exclusive attachment; preserves an active product trace."""
    if current_trace.get() is not None:
        raise ValueError("performance_observer_existing_trace_preserved")
    from citeweave.evaluation.foundation.live_observation import LocalStageObservation

    observer = LocalStageObservation()
    token, flag = current_trace.set(observer), enabled.set(True)
    connect = target.connect

    def checkout(*args, **kwargs):
        with stage("db_checkout_pre_ping"):
            return connect(*args, **kwargs)

    def before(conn, cursor, statement, parameters, context, many):
        context.cw_perf_start = time.perf_counter()

    def after(conn, cursor, statement, parameters, context, many):
        if sink := current_trace.get():
            sink.call(
                dict(
                    kind="sql_cursor_execution",
                    statement_sha256=hashlib.sha256(statement.encode()).hexdigest(),
                    elapsed_ms=(time.perf_counter() - context.cw_perf_start) * 1000,
                    operation=statement.split()[0],
                    parameters="NOT_CAPTURED",
                )
            )

    target.connect = checkout
    event.listen(target, "before_cursor_execute", before)
    event.listen(target, "after_cursor_execute", after)
    try:
        yield observer
    finally:
        event.remove(target, "before_cursor_execute", before)
        event.remove(target, "after_cursor_execute", after)
        target.connect = connect
        enabled.reset(flag)
        current_trace.reset(token)

"""Accepted selector with explicit local-test or admitted-runtime authority.

Runtime reads bind owner/fence/head/scope/deadline, an explicit per-Conversation
corpus ceiling and a bounded PG statement timeout. No default production limits.
The existing isolated L1 permit and its test-only envelope remain unchanged.
"""

import json
from contextlib import contextmanager
from typing import Literal

from pydantic import Field
from sqlalchemy import event, text
from sqlalchemy.exc import DBAPIError

from citeweave import conversations as core
from citeweave.conversation_contract import (
    Admission,
    CoreConflict,
    DurableDTO,
    RunView,
    WorkingState,
    require_head,
    require_owner,
)
from citeweave.conversation_history import (
    MAX_BYTES,
    MAX_ROWS,
    MAX_TRIPS,
    HistoryQuery,
    HistorySelection,
    HistorySource,
    project_state,
    select_history,
)
from citeweave.db import transaction


class LocalHistoryRead(DurableDTO):
    """Explicit opt-in to the separately authorized synthetic L1 test envelope."""

    purpose: Literal["isolated_l1"] = "isolated_l1"


class RuntimeHistoryRead(DurableDTO):
    """Internal runtime authority; no public input or default production capacity."""

    purpose: Literal["runtime"] = "runtime"
    run: RunView
    scan_limit: int = Field(gt=0, le=2147483646)
    statement_ms: int = Field(gt=0, le=2147483647)


# Metadata filtering examines the bounded test corpus in PG, not a recent Python
# transcript. JSONB lookup metadata lives in immutable acceptance bundles. Each
# branch limits complete connected groups (not arbitrary correction members).
_HISTORY_CTES = r"""
WITH RECURSIVE corpus AS MATERIALIZED (
 SELECT a.id, r.fence, t.request->'scope' AS scope,
        coalesce(a.state->'delta'->'signals', '{}'::jsonb) AS signals,
        coalesce(a.state->'delta'->'relations', '[]'::jsonb) AS relations,
        CASE WHEN a.id=:head THEN coalesce(a.state->'entries','[]'::jsonb)
             ELSE '[]'::jsonb END AS entries
 FROM cw5_acceptances a JOIN cw5_turns t ON t.id=a.turn_id
 JOIN cw5_runs r ON r.id=a.run_id
 WHERE a.conversation_id=:conversation AND r.status='ACCEPTED'
), edges AS (
 SELECT c.id AS source, (edge->'target'->>'acceptance_id')::uuid AS target,
        edge->>'kind' AS kind
 FROM corpus c CROSS JOIN LATERAL jsonb_array_elements(
     c.relations) edge
), links AS (
 SELECT source, target FROM edges UNION SELECT target, source FROM edges
), connected(root, member) AS (
 SELECT id, id FROM corpus
 UNION
 SELECT c.root, l.target FROM connected c JOIN links l ON l.source=c.member
), group_map AS (
 SELECT root, min(member::text) AS gid FROM connected GROUP BY root
), recent AS (
 SELECT id FROM corpus ORDER BY fence DESC, id LIMIT 2
), active AS (
 SELECT c.* FROM corpus c WHERE NOT EXISTS (
    SELECT 1 FROM edges e WHERE e.target=c.id AND e.kind='correction')
), matches AS (
 SELECT id, 'A' AS origin FROM recent
 UNION ALL SELECT id, 'explicit' FROM corpus WHERE id::text IN (
    SELECT jsonb_array_elements_text(CAST(:explicit AS jsonb)))
 UNION ALL SELECT id, 'entity_constraints' FROM active
 WHERE signals->>'task'=:task AND :task IS NOT NULL
   AND coalesce(signals->'entities','[]'::jsonb) ?| ARRAY(
       SELECT jsonb_array_elements_text(CAST(:entities AS jsonb)))
   AND CAST(:constraints AS jsonb) <@ coalesce(signals->'constraints','[]'::jsonb)
 UNION ALL SELECT id, 'task' FROM active WHERE signals->>'task'=:task AND :task IS NOT NULL
 UNION ALL SELECT id, 'topic' FROM active WHERE signals->>'topic'=:topic AND :topic IS NOT NULL
   AND (:task IS NULL OR signals->>'task'=:task)
 UNION ALL SELECT id, 'state' FROM corpus WHERE id=:head
 UNION ALL SELECT c.id, 'state_provenance' FROM corpus c WHERE c.id::text IN (
    SELECT item->'introduced_by'->>'acceptance_id' FROM corpus h
    CROSS JOIN LATERAL jsonb_array_elements(h.entries) item
    WHERE h.id=:head AND (item->>'active')::boolean
      AND item->'scope'->>'kb_id'=:kb
      AND item->'scope'->'version_ids' <@ CAST(:versions AS jsonb))
), scoped_matches AS (
 SELECT m.* FROM matches m JOIN corpus c ON c.id=m.id
 WHERE (c.scope->>'kb_id'=:kb
    AND c.scope->'version_ids' <@ CAST(:versions AS jsonb))
    OR m.origin IN ('state', 'explicit', 'state_provenance')
), branch_groups AS (
 SELECT DISTINCT origin, gid FROM scoped_matches m JOIN group_map g ON g.root=m.id
), ranked AS (
 SELECT *, row_number() OVER (PARTITION BY origin ORDER BY gid) AS position FROM branch_groups
), seeds AS (
 SELECT m.* FROM scoped_matches m JOIN group_map g ON g.root=m.id
 JOIN ranked r ON r.gid=g.gid AND r.origin=m.origin WHERE r.position<=8
)
"""

_HISTORY_PAYLOAD = r"""
, wanted AS (
 SELECT DISTINCT c.member AS id FROM connected c JOIN chosen_seeds s ON s.id=c.root
), originals AS MATERIALIZED (
 SELECT a.id, a.conversation_id, a.turn_id, a.run_id, a.state, a.created_at, t.request
 FROM cw5_acceptances a JOIN wanted w ON w.id=a.id
 JOIN cw5_turns t ON t.id=a.turn_id
 WHERE (SELECT count(*) FROM wanted)<=:row_cap
), payload AS (
 SELECT coalesce(jsonb_agg(jsonb_build_object(
  'acceptance', jsonb_build_object('id',c.id,'conversation_id',c.conversation_id,
    'turn_id',c.turn_id,'run_id',c.run_id,'state',c.state,'created_at',c.created_at),
  'request',c.request,
  'origins',coalesce((SELECT jsonb_agg(origin ORDER BY origin) FROM chosen_seeds s WHERE s.id=c.id), '[]'::jsonb)
 ) ORDER BY c.id), '[]'::jsonb)::text AS body,
 (SELECT count(*) FROM wanted) AS rows
 FROM originals c
)
SELECT rows, octet_length(body) AS bytes,
 CASE WHEN rows<=:row_cap AND octet_length(body)<=:byte_cap THEN body ELSE NULL END AS body,
 EXISTS(SELECT 1 FROM ranked WHERE position>8 AND origin NOT IN ('A','state')) AS branch_cutoff
FROM payload
"""

HISTORY_SQL = _HISTORY_CTES + ", chosen_seeds AS (SELECT id, origin FROM seeds)" + _HISTORY_PAYLOAD

# One optional lookup over the same admitted corpus. A hit is a user-question
# match, and only a complete, scoped group can become an Interpreter candidate.
_LEXICAL_MATCHES = (
    r"""
, query_terms AS (SELECT tsvector_to_array(to_tsvector('english', :question)) AS terms),
occupied AS (SELECT DISTINCT g.gid FROM seeds s JOIN group_map g ON g.root=s.id),
eligible AS (
 SELECT g.gid FROM group_map g JOIN corpus c ON c.id=g.root
 WHERE NOT EXISTS (SELECT 1 FROM occupied o WHERE o.gid=g.gid)
 GROUP BY g.gid
 HAVING count(*)<=:member_cap AND bool_and(
   c.scope->>'kb_id'=:kb AND c.scope->'version_ids' <@ CAST(:versions AS jsonb))
), hits AS (
 SELECT DISTINCT ON (g.gid) c.id, c.fence, g.gid, count(*) AS overlap
 FROM active c JOIN group_map g ON g.root=c.id JOIN eligible e ON e.gid=g.gid
 JOIN cw5_acceptances a ON a.id=c.id JOIN cw5_turns t ON t.id=a.turn_id
 CROSS JOIN query_terms q
 CROSS JOIN LATERAL unnest(tsvector_to_array(to_tsvector('english', t.request->>'question'))) AS token(term)
 WHERE length(token.term)>=3 AND token.term=ANY(q.terms)
 GROUP BY c.id,c.fence,g.gid
 HAVING count(*)>=2
 ORDER BY g.gid, overlap DESC, c.fence DESC, c.id
), chosen_seeds AS (
 SELECT id, 'lexical' AS origin FROM hits ORDER BY overlap DESC, fence DESC, id LIMIT 2
)
"""
    + _HISTORY_PAYLOAD
)


LEXICAL_SQL = _HISTORY_CTES + _LEXICAL_MATCHES

# A topic shift is represented by an item-specific correction edge. Its
# original group may still contain a restorable binding. Never reopen an
# explicitly corrected item, substitute a different owner, or weaken group
# closure, scope, result count, lexical overlap or source checks.
_RETIRED_GROUPS = r"""
, last_items AS (
 SELECT DISTINCT ON (s->'item'->>'kind', s->'item'->>'key') s
 FROM corpus c CROSS JOIN LATERAL jsonb_array_elements(c.entries) WITH ORDINALITY AS item(s,n)
 WHERE c.id=:head AND s->'item'->>'kind' IN ('entity','constraint')
 ORDER BY s->'item'->>'kind', s->'item'->>'key', n DESC
), retired AS (
 SELECT DISTINCT c.id FROM last_items i
 JOIN corpus c ON c.id::text=i.s->'introduced_by'->>'acceptance_id'
 JOIN corpus d ON d.id::text=i.s->'changed_by'->>'acceptance_id'
 JOIN cw5_acceptances a ON a.id=d.id
 WHERE i.s->>'change'='deactivated' AND NOT (i.s->>'active')::boolean
   AND a.state->'delta'->>'topic_relation' IN ('shift','return')
   AND i.s->'scope'->>'kb_id'=:kb AND i.s->'scope'->'version_ids' <@ CAST(:versions AS jsonb)
   AND NOT EXISTS (SELECT 1 FROM edges e WHERE e.target=c.id AND e.kind='correction' AND e.source<>d.id)
   AND EXISTS (
     SELECT 1 FROM jsonb_array_elements(d.relations) rel
     WHERE rel->>'kind'='correction' AND rel->'target'=i.s->'introduced_by'
       AND rel->'state_item_ids' @> jsonb_build_array(i.s->'item'->>'id'))
   AND NOT EXISTS (
     SELECT 1 FROM jsonb_array_elements(a.state->'delta'->'put') v
     WHERE jsonb_array_length(v->'replaces')>0)
), discoverable AS (
 SELECT id, fence FROM active UNION SELECT c.id,c.fence FROM corpus c JOIN retired r ON r.id=c.id
)
"""
RETURN_LEXICAL_SQL = (
    _HISTORY_CTES
    + _RETIRED_GROUPS
    + _LEXICAL_MATCHES.replace("FROM active c JOIN group_map", "FROM discoverable c JOIN group_map")
)


def read_history(
    workspace,
    conversation_id,
    query: HistoryQuery,
    *,
    permit: LocalHistoryRead | RuntimeHistoryRead | None = None,
    candidate_mode: bool = False,
    lexical_recall: bool = False,
):
    if not isinstance(permit, (LocalHistoryRead, RuntimeHistoryRead)):
        return HistorySelection(head=query.expected_head, failure="history_query_disabled")
    counter = [0]
    try:
        return _read_local_history(
            workspace, conversation_id, query, counter, permit, candidate_mode, lexical_recall
        )
    except CoreConflict as exc:
        if str(exc) != "round_trip_cap":
            raise
        return HistorySelection(
            head=query.expected_head,
            failure="search_incomplete",
            search_incomplete=True,
            cutoff=("round_trip_cap",),
            round_trips=counter[0],
        )
    except DBAPIError as exc:
        if getattr(exc.orig, "sqlstate", None) != "57014":
            raise
        return HistorySelection(
            head=query.expected_head,
            failure="search_incomplete",
            search_incomplete=True,
            cutoff=("statement_timeout",),
            round_trips=counter[0],
        )


@contextmanager
def _bounded_transaction(counter):
    with transaction() as db:
        connection = db.connection()

        def count(connection, cursor, statement, parameters, context, executemany):
            if counter[0] >= MAX_TRIPS:
                raise CoreConflict("round_trip_cap")
            counter[0] += 1

        event.listen(connection, "before_cursor_execute", count)
        try:
            yield db
        finally:
            event.remove(connection, "before_cursor_execute", count)


def _read_local_history(workspace, conversation_id, query, counter, permit, candidate_mode, lexical_recall):
    with _bounded_transaction(counter) as db:
        # Timeout applies to locks as well as subsequent reads, and resets at commit.
        production = isinstance(permit, RuntimeHistoryRead)
        if production:
            run = permit.run
            if run.conversation_id != conversation_id or run.expected_head != query.expected_head:
                raise CoreConflict("history_run_identity_conflict")
            db.execute(
                text("""SELECT set_config('statement_timeout',
                greatest(1, least(:ms, floor(extract(epoch FROM (:deadline - clock_timestamp()))*1000)::bigint))::text, true),
                set_config('enable_seqscan','off',true)"""),
                {"ms": permit.statement_ms, "deadline": run.deadline},
            )
        else:
            db.execute(text("SELECT set_config('statement_timeout', '1000', true)"))
        if not production:
            guard = db.execute(
                text("""
            SELECT current_database() ~ '^cw_conversation_test_[0-9a-f]{32}$',
              (SELECT count(*) FROM (SELECT 1 FROM cw5_acceptances LIMIT 513) a),
              (SELECT count(*) FROM (SELECT 1 FROM cw5_turns LIMIT 513) t),
              (SELECT count(*) FROM (SELECT 1 FROM cw5_runs LIMIT 1025) r)
        """)
            ).one()
            if not guard[0] or guard[1] > 512 or guard[2] > 512 or guard[3] > 1024:
                return HistorySelection(head=query.expected_head, failure="local_scan_envelope_exceeded")
        conversation = core._conversation(db, workspace, conversation_id)
        require_head(conversation.head_id, query.expected_head)
        core._scope(db, workspace, query.scope, current=True)
        if production:
            row = (
                db.execute(
                    text("""SELECT r.*, t.request, t.expected_head, clock_timestamp() AS now,
                (SELECT count(*) FROM (SELECT 1 FROM cw5_acceptances
                  WHERE conversation_id=:conversation LIMIT :sentinel) c) AS corpus_count
                FROM cw5_runs r JOIN cw5_turns t ON t.id=r.turn_id
                WHERE r.id=:run AND r.conversation_id=:conversation"""),
                    {"conversation": conversation_id, "run": run.id, "sentinel": permit.scan_limit + 1},
                )
                .mappings()
                .one()
            )
            require_owner(
                row["status"],
                row["owner"],
                row["fence"],
                run.owner,
                run.fence,
                conversation.fence,
                row["deadline"],
                row["now"],
            )
            request = Admission.model_validate(row["request"])
            if (
                row["turn_id"] != run.turn_id
                or row["deadline"] != run.deadline
                or row["expected_head"] != query.expected_head
                or request.scope != query.scope
            ):
                raise CoreConflict("history_run_identity_conflict")
            if row["corpus_count"] > permit.scan_limit:
                return HistorySelection(head=query.expected_head, failure="history_scan_envelope_exceeded")
        # 1 deadline + 1 finite-scan guard + 1 conversation + 2 authorization + 1 history = 6 trips.
        params = dict(
            conversation=conversation_id,
            head=query.expected_head,
            kb=str(query.scope.kb_id),
            versions=json.dumps([str(v) for v in query.scope.version_ids]),
            explicit=json.dumps([str(r.acceptance_id) for r in query.explicit + query.mandatory]),
            task=query.signals.task,
            topic=query.signals.topic,
            entities=json.dumps(query.signals.entities),
            constraints=json.dumps(query.signals.constraints),
            row_cap=MAX_ROWS,
            byte_cap=MAX_BYTES,
        )
        result = db.execute(text(HISTORY_SQL), params).one()
        limits = []
        if result.rows > MAX_ROWS:
            limits.append("row_cap")
        if result.bytes > MAX_BYTES:
            limits.append("payload_cap")
        if result.branch_cutoff:
            limits.append("branch_cap")
        source_rows = json.loads(result.body or "[]")
        payload_bytes = result.bytes if result.body else 0
        optional_cutoff = False
        if production and candidate_mode and lexical_recall and query.expected_head and not limits:
            from citeweave.settings import settings

            cfg = settings()
            reopen = (
                cfg.turn_memory == "lifecycle-v4"
                and cfg.interpretation_state_use_profile == "exclusive-return-v2"
            )
            additional = db.execute(
                text(RETURN_LEXICAL_SQL if reopen else LEXICAL_SQL),
                params
                | dict(
                    question=request.question,
                    member_cap=query.group_member_cap,
                    row_cap=MAX_ROWS - result.rows,
                    byte_cap=MAX_BYTES - payload_bytes,
                ),
            ).one()
            if additional.body is not None and additional.rows:
                source_rows.extend(json.loads(additional.body))
                payload_bytes += additional.bytes
            elif additional.rows:
                optional_cutoff = True
        sources = tuple(HistorySource.model_validate(v) for v in source_rows)
        sources = tuple(
            s.model_copy(update={"origins": tuple(sorted(set(s.origins) | {"B"}))})
            if set(s.origins) & {"explicit", "entity_constraints", "task", "topic"}
            else s
            for s in sources
        )
        projection = ()
        for source in sources:
            if source.acceptance.id == query.expected_head:
                state = source.acceptance.state
                if isinstance(state, WorkingState):
                    try:
                        projection = project_state(state, query.scope)
                    except CoreConflict as exc:
                        limits.append(str(exc))
        selected = select_history(
            sources,
            query,
            projection,
            incomplete=tuple(limits),
            rows=len(sources),
            payload_bytes=payload_bytes,
            trips=counter[0],
            candidate_mode=candidate_mode,
        )
        # Head is returned inside the same bounded payload; no second state read.
        if (
            query.expected_head
            and not limits
            and not any(s.acceptance.id == query.expected_head for s in sources)
        ):
            raise CoreConflict("head_source_unavailable")
        if optional_cutoff:
            return selected.model_copy(update={"cutoff": (*selected.cutoff, "lexical_payload_cap")})
        return selected

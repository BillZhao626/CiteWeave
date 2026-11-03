"""Real owned SQL and authored HTTP: shared native capability, not model quality."""

import json
from uuid import UUID, uuid4

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import insert
from structure_fixtures import FixtureTokenizer
from test_conversation_postgres import isolated_pg as isolated_pg
from test_conversation_postgres import metadata
from test_conversation_postgres import pytestmark as pytestmark
from test_e5b_a0 import call, response
from test_grounded_agent_review_postgres import SyntheticSeparateReviewBudget
from test_office_parsing import archive, docx_parts, xlsx_parts

from citeweave.agent_contract import AgentRequest
from citeweave.agent_service import AgentService, DeepSeekFunctions
from citeweave.agent_source_acquisition import SourceAcquisitionTools
from citeweave.answer_candidates import read_native_candidate
from citeweave.conversation_evidence_pg import StructuralEvidenceRetriever
from citeweave.db import transaction
from citeweave.document_profiles import content_hash, document_profile
from citeweave.domain import (
    ChildSpanRow,
    ChunkRow,
    IndexRow,
    RetrievalChildRow,
    StructureArtifactRow,
    StructureNodeRow,
    VersionRow,
)
from citeweave.embeddings import E5
from citeweave.evidence import Scope as EvidenceScope
from citeweave.navigation_catalogue import load_navigation_catalogue
from citeweave.office_parsing import parse_office
from citeweave.office_structure import parse_office_structure
from citeweave.retrieval import BM25Encoder
from citeweave.settings import settings
from citeweave.source_windows import read_published_location
from citeweave.structure import build_children, seal


def persist_native(tmp_path, kind="DOCX", *, nested=False, frontmatter=False):
    workspace, scope = metadata()
    body = (
        '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Original rule</w:t></w:r></w:p>'
        "<w:p><w:r><w:t>The original receiver retains the blue packet.</w:t></w:r></w:p>"
        "<w:p><w:r><w:t>Only if confirmation is absent.</w:t></w:r></w:p>"
    )
    if nested:
        body += (
            '<w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr><w:r><w:t>Child rule</w:t></w:r></w:p>'
            "<w:p><w:r><w:t>The child contains a separate exception.</w:t></w:r></w:p>"
        )
    if frontmatter:
        body = (
            "<w:p><w:r><w:t>Source: Original Author</w:t></w:r></w:p>"
            "<w:p><w:r><w:t>Title: Draft Original Report v0.8</w:t></w:r></w:p>"
            "<w:p><w:r><w:t>For comments</w:t></w:r></w:p>"
        ) + body
    path = tmp_path / ("original.docx" if kind == "DOCX" else "original.xlsx")
    path.write_bytes(archive(docx_parts(body) if kind == "DOCX" else xlsx_parts()))
    result = parse_office(
        path, EvidenceScope(workspace_id=workspace, kb_id=scope.kb_id, revision_id=scope.version_ids[0]), kind
    )
    profile = document_profile("docx-structure-v1" if kind == "DOCX" else "xlsx-structure-v1")
    draft = build_children(parse_office_structure(result, profile), FixtureTokenizer())
    for i, n in enumerate(draft["nodes"]):
        n["details"]["artifact_order"] = i
    for i, c in enumerate(draft["children"]):
        c["details"]["artifact_order"] = i
    seal(draft)
    bm25 = vars(BM25Encoder.fit([c["retrieval_text"] for c in draft["children"]]))
    name = "synthetic-native-" + uuid4().hex
    with transaction() as db:
        version = db.get(VersionRow, scope.version_ids[0])
        version.profile, version.filename = profile, path.name
        version.source_sha256, version.index_collection = result.blocks[0].source_sha256, name
        version.chunk_count = len(draft["chunks"])
        db.add(StructureArtifactRow(**draft["artifact"]))
        db.flush()
        db.execute(insert(ChunkRow), [{**c, "version_id": version.id} for c in draft["chunks"]])
        db.execute(insert(StructureNodeRow), draft["nodes"])
        for c in draft["children"]:
            db.execute(insert(RetrievalChildRow), [{k: v for k, v in c.items() if k != "span_ids"}])
            db.execute(
                insert(ChildSpanRow),
                [
                    dict(child_id=c["id"], evidence_id=e, version_id=version.id, position=i)
                    for i, e in enumerate(c["span_ids"])
                ],
            )
        db.add(
            IndexRow(
                name=name,
                workspace_id=workspace,
                version_id=version.id,
                state="PUBLISHED",
                unit_kind="structural_child",
                artifact_id=draft["artifact"]["id"],
                index_profile_hash=content_hash(profile),
                embedding_identity=E5,
                bm25=bm25,
                bm25_hash=content_hash(bm25),
            )
        )
        db.flush()
        db.get(StructureArtifactRow, UUID(draft["artifact"]["id"])).state = "PUBLISHED"
    return workspace, scope, draft


@pytest.mark.parametrize("kind", ["DOCX", "XLSX"])
def test_actual_native_location_and_adjacent_read_are_identical_across_adapters(tmp_path, kind):
    workspace, scope, draft = persist_native(tmp_path, kind)
    catalogue = load_navigation_catalogue(workspace, scope)
    assert catalogue.nodes and all(n.kind.startswith("native_") for n in catalogue.nodes)
    retriever = StructuralEvidenceRetriever(model=None)
    with transaction() as db:
        normal, receipt = retriever.read_location(db, workspace, scope, catalogue, catalogue.nodes[0].alias)
        shared, same = read_published_location(db, workspace, scope, catalogue, catalogue.nodes[0].alias)
        assert [a.id for a in normal] == [a.id for a in shared] and receipt == same
        version = db.get(VersionRow, scope.version_ids[0])
        window, proof = retriever.read(db, workspace, scope, version, normal[0], adjacent_children=8)
        assert normal[0].id in {a.id for a in window}
        assert proof["page_semantics"] == "NOT_APPLICABLE"
    assert receipt["physical_membership"] == "COMPLETE_PUBLISHED_SUBTREE"
    assert all(not a.evidence["boxes"] for a in normal)


def test_actual_own_node_read_excludes_descendants_and_keeps_unchanged_whole_read(tmp_path):
    workspace, scope, _ = persist_native(tmp_path, nested=True)
    catalogue = load_navigation_catalogue(workspace, scope)
    locator = next(n for n in catalogue.nodes if n.title == "Original rule")
    retriever = StructuralEvidenceRetriever(model=None)
    with transaction() as db:
        whole, old_receipt = retriever.read_location(db, workspace, scope, catalogue, locator.alias)
        own, receipt = retriever.read_location(
            db, workspace, scope, catalogue, locator.alias, read_scope="node"
        )
        shared, same = read_published_location(
            db, workspace, scope, catalogue, locator.alias, read_scope="node"
        )
    assert [a.id for a in own] == [a.id for a in shared] and receipt == same
    assert any("separate exception" in a.text for a in whole)
    assert not any("separate exception" in a.text for a in own)
    assert [a.text for a in own] == [
        "Original rule",
        "The original receiver retains the blue packet.",
        "Only if confirmation is absent.",
    ]
    assert old_receipt["revision"] == "complete-published-location-v1"
    assert old_receipt["physical_membership"] == "COMPLETE_PUBLISHED_SUBTREE"
    assert receipt["physical_membership"] == "COMPLETE_PUBLISHED_NODE_EXCLUDES_DESCENDANTS"
    assert receipt["node_ids"] == [str(locator.node_id)] and not receipt["window_limited"]


def test_actual_local_loop_reads_native_source_without_any_external_provider(tmp_path):
    workspace, scope, _ = persist_native(tmp_path)
    request = AgentRequest(goal="Explain the receiver rule and its condition.", scope=scope)
    raw_final = json.dumps(
        dict(
            answer="The original receiver retains the blue packet. [E2]",
            quotes=[
                dict(
                    labels=["E2"],
                    text="The original receiver retains the blue packet.",
                    complete_sentence=True,
                    page_kind="native_source",
                )
            ],
        )
    )
    values = [
        response(call(identity="list", name="list_source_locations", arguments={})),
        response(
            call(
                identity="read",
                name="read_source_location",
                arguments=dict(location_ref="N1", need=dict(id="N1", user_excerpt="receiver rule")),
            )
        ),
        response(content=raw_final),
        response(content=raw_final),
    ]
    from citeweave.agent_contract import ToolResult
    from citeweave.agent_runtime import run_loop
    from citeweave.evaluation.foundation.required_observation import RequiredObservation

    requests, trace = [], []

    def decide(body, step):
        requests.append(body)
        return values[step]

    tools = SourceAcquisitionTools(workspace, scope, StructuralEvidenceRetriever(model=None))
    outcome = run_loop(request, tools, decide, trace.append, context_profile="a13-3072")
    assert outcome.status == "COMPLETED", (outcome.error, trace[-2:])
    assert len(requests) == 4 and outcome.answer == json.loads(raw_final)["answer"]
    assert not outcome.citations[0].span.boxes
    assert any(e["kind"] == "final_quote_validation" for e in trace)
    replay = RequiredObservation(
        workspace,
        request,
        SourceAcquisitionTools(workspace, scope, None).inventory,
        tools_factory=SourceAcquisitionTools,
    )
    for receipt in tools.receipts:
        replay.observe(receipt["proposal"], ToolResult.model_validate(receipt["result"]))
    assert replay.coverage(tools.visible_labels) == tools.coverage()
    assert all(len(json.dumps(body, ensure_ascii=False).encode("utf8")) + 2048 <= 32000 for body in requests)


def test_native_local_only_policy_rejects_external_agent_before_any_dispatch(tmp_path, monkeypatch):
    workspace, scope, _ = persist_native(tmp_path)
    request = AgentRequest(goal="Explain the original rule", scope=scope)
    calls = []

    def never_send(http_request):
        calls.append(http_request)
        raise AssertionError("local_only_source_was_sent")

    monkeypatch.setattr(settings(), "deepseek_api_key", SecretStr("synthetic-never-real"))
    budget = SyntheticSeparateReviewBudget(tmp_path, uuid4()).native
    service = AgentService(
        retriever=StructuralEvidenceRetriever(model=None),
        budget=budget,
        source_identity="authored-native-source-denial",
        max_tasks=10,
        tools_factory=SourceAcquisitionTools,
        context_profile="a13-3072",
        answer_validation="bounded-source-validation-v1",
        provider=DeepSeekFunctions(httpx.MockTransport(never_send)),
    )
    view, _ = service.submit(workspace, request, uuid4().hex)
    service.execute(workspace, view.id)
    final = service.read(workspace, view.id)
    assert final.status == "FAILED" and final.error_code == "source_external_model_not_authorized"
    assert not calls and not final.provider
    assert read_native_candidate(workspace, "agent", final.id).candidate is None


def test_native_original_query_reaches_generation_and_durable_acceptance(tmp_path, monkeypatch):
    """Actual Normal orchestration/PG; authored models, not answer-quality evidence."""
    from types import SimpleNamespace

    from conversation_evidence_fixtures import FakeGenerator, FakeModel
    from test_conversation_postgres import execution, finish_args

    from citeweave import conversations as core
    from citeweave.catalog import fingerprint
    from citeweave.conversation_contract import Admission, CoreConflict, StateSnapshot
    from citeweave.conversation_evidence import produce
    from citeweave.conversation_history import HistorySelection
    from citeweave.conversation_interpretation import (
        IntentFact,
        InterpretationInput,
        NavigationInterpretationDraft,
        TextSpan,
    )
    from citeweave.index import child_payload
    from citeweave.navigation_contract import NavigationRoute, NavigationSelection

    monkeypatch.setattr(settings(), "structural_native_source_identity", True)
    monkeypatch.setattr(settings(), "structural_native_parent_completion", True)
    workspace, scope, draft = persist_native(tmp_path, frontmatter=True)
    catalogue = load_navigation_catalogue(workspace, scope)
    conversation = core.create(workspace, "native-normal-source")
    body = Admission(
        question="Explain the original receiver rule and condition.", scope=scope, expected_head=None
    )
    run = core.admit(workspace, conversation.id, "native-original-recall", body, execution())
    context = InterpretationInput(
        conversation_id=conversation.id,
        turn_id=run.turn_id,
        request=body,
        history=HistorySelection(head=None),
    )
    planned = NavigationInterpretationDraft(
        topic_relation="shift",
        dependency="none",
        turn_task=IntentFact(
            kind="task", value=body.question, span=TextSpan(start=0, end=len(body.question))
        ),
        lexical_hint="receiver rule",
        navigation=NavigationSelection(
            catalogue=catalogue,
            routes=(NavigationRoute(alias=catalogue.nodes[0].alias, query="wrong advisory route"),),
        ),
    )
    searches = []
    original_ranked_ids = set()

    def branch(binding, snapshot, name, query, cancelled, *, member_ids=None):
        assert member_ids is None  # The predeclared native policy uses the full admitted scope.
        searches.append(name)
        part_ids = {n["id"] for n in draft["nodes"] if n["kind"] == "native_part"}
        ranked = [c for c in draft["children"] if c["parent_node_id"] not in part_ids]
        original_ranked_ids.update(c["id"] for c in ranked)
        return [
            SimpleNamespace(
                id=c["id"],
                score=1.0,
                payload=child_payload(
                    c,
                    {
                        k: getattr(binding, k)
                        for k in (
                            "unit_kind",
                            "artifact_id",
                            "index_profile_hash",
                            "embedding_identity",
                            "bm25_hash",
                        )
                    },
                    dict(
                        workspace_id=snapshot.workspace_id,
                        kb_id=snapshot.kb_id,
                        version_id=binding.version_id,
                    ),
                ),
            )
            for c in ranked
        ]

    generator = FakeGenerator()

    class AuthoredNativeModel(FakeModel):
        def structural_rerank(self, question, texts):
            value = super().structural_rerank(question, texts)
            counts = {c["retrieval_text"]: c["token_counts"]["bge"] for c in draft["children"]}
            return value | {"body_tokens": [counts[t] for t in texts]}

    result, decision = produce(
        workspace,
        run.id,
        context,
        draft=planned,
        retriever=StructuralEvidenceRetriever(
            model=AuthoredNativeModel(), branch_query=branch, navigation_policy="native-recall-first-v1"
        ),
        generator=generator,
        max_input_bytes=131072,
    )
    assert len(generator.inputs) == 1 and searches
    assert generator.inputs[0].retrieval_query == body.question
    assert any(d.get("reason") == "native_original_query_recall_v1" for d in result.evidence_pack.decisions)
    header = next(
        d for d in result.evidence_pack.decisions if d.get("reason") == "native_frontmatter_read_v1"
    )
    assert header["anchor_child_id"] not in original_ranked_ids
    assert "Draft Original Report" in generator.inputs[0].evidence.pack.prompt_json
    altered = result.model_copy(deep=True)
    receipt = next(
        d for d in altered.evidence_pack.decisions if d.get("reason") == "native_frontmatter_read_v1"
    )
    receipt["original_member_ids"] = receipt["original_member_ids"][:1]
    altered = altered.model_copy(
        update={
            "trace": altered.trace.model_copy(
                update={"evidence_identity": fingerprint(altered.evidence_pack.model_dump(mode="json"))}
            )
        }
    )
    with pytest.raises(CoreConflict, match="documentary_native_frontmatter_identity"):
        core.accept(
            *finish_args((workspace, conversation.id, body), run),
            altered,
            StateSnapshot(source_turn_id=run.turn_id, previous_snapshot_id=None),
            delta=decision.delta,
            interpretation=(context, planned),
        )
    accepted = core.accept(
        *finish_args((workspace, conversation.id, body), run),
        result,
        StateSnapshot(source_turn_id=run.turn_id, previous_snapshot_id=None),
        delta=decision.delta,
        interpretation=(context, planned),
    )
    truth = core.read_run(workspace, conversation.id, "native-original-recall")
    assert truth.run.status == "ACCEPTED" and truth.accepted == accepted
    assert truth.accepted.result.trace.selected_query == body.question

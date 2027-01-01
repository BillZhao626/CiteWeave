"""Release smoke must preserve colliding resources and report cleanup failures honestly."""

import importlib.util
import json
from pathlib import Path
from subprocess import CompletedProcess
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]


def smoke_fixture(monkeypatch, tmp_path, *, collision=None, startup_failure=False, leftover=False):
    spec = importlib.util.spec_from_file_location("release_smoke", ROOT / "scripts/smoke_release.py")
    smoke = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(smoke)
    monkeypatch.setattr(smoke, "ROOT", tmp_path)
    monkeypatch.setattr(smoke, "release_identity", lambda: ("0015", "0.2.0"))
    monkeypatch.setattr(smoke, "uuid4", lambda: SimpleNamespace(hex="a" * 32))
    web = tmp_path / "apps/web/dist"
    web.mkdir(parents=True)
    (web / "index.html").write_text("synthetic frontend", encoding="utf-8")
    project = "cw-release-" + "a" * 12
    config = {
        "networks": {"default": {"internal": True, "name": project + "_default"}},
        "volumes": {"pgdata": {"name": project + "_pgdata"}},
        "services": {
            name: {"environment": {"DEEPSEEK_API_KEY": ""}, "volumes": [{"type": "volume"}]}
            for name in ("postgres", "broker", "qdrant", "api", "m1-worker")
        },
    }
    calls = []

    def run(args, **kwargs):
        calls.append(args)
        code, output = 0, ""
        if args[:3] == ["docker", "compose", "version"]:
            output = "2.40.3"
        elif "config" in args:
            output = json.dumps(config)
        elif "ps" in args and "json" in args:
            output = '[{"Name":"existing"}]' if collision == "container" else "[]"
        elif args[:3] == ["docker", collision, "ls"]:
            output = "existing-resource"
        elif (
            args[:3] == ["docker", "volume", "ls"]
            and collision == "unlabelled_volume"
            and "--filter" not in args
        ):
            output = project + "_pgdata"
        elif "up" in args and startup_failure:
            code = 1
        elif args[:3] == ["docker", "volume", "ls"] and leftover and any("down" in a for a in calls):
            output = project + "_pgdata"
        return CompletedProcess(args, code, output, "")

    monkeypatch.setattr(smoke.subprocess, "run", run)
    return smoke, calls, tmp_path / ".runtime/release/v0.2/service-smoke.json"


@pytest.mark.parametrize("collision", ["container", "volume", "network", "unlabelled_volume"])
def test_resource_collision_never_tears_down_existing_project(monkeypatch, tmp_path, collision):
    smoke, calls, receipt = smoke_fixture(monkeypatch, tmp_path, collision=collision)
    with pytest.raises(SystemExit):
        smoke.main([])
    assert not any("build" in args or "up" in args or "down" in args for args in calls)
    assert json.loads(receipt.read_text(encoding="utf-8"))["status"] == "FAIL"


def test_partial_startup_failure_cleans_only_owned_project(monkeypatch, tmp_path):
    smoke, calls, receipt = smoke_fixture(monkeypatch, tmp_path, startup_failure=True)
    with pytest.raises(SystemExit):
        smoke.main([])
    teardown = [args for args in calls if "down" in args]
    assert len(teardown) == 1
    assert teardown[0][teardown[0].index("-p") + 1] == "cw-release-" + "a" * 12
    assert "--volumes" in teardown[0] and "--timeout" in teardown[0]
    report = json.loads(receipt.read_text(encoding="utf-8"))
    assert report["status"] == "FAIL" and report["failed_stage"] == "service startup"
    assert report["provider_model_judge_calls"] == report["spend_cny"] == 0


def test_remaining_volume_never_records_cleanup_as_pass(monkeypatch, tmp_path):
    smoke, calls, receipt = smoke_fixture(monkeypatch, tmp_path, startup_failure=True, leftover=True)
    with pytest.raises(SystemExit):
        smoke.main([])
    report = json.loads(receipt.read_text(encoding="utf-8"))
    assert any("down" in args for args in calls)
    assert report["status"] == "FAIL" and "cleanup_failure_class" in report
    assert not any(c["name"] == "bounded clean shutdown" and c["status"] == "PASS" for c in report["checks"])


def test_reader_mode_does_not_change_service_ownership(monkeypatch, tmp_path):
    smoke, _, _ = smoke_fixture(monkeypatch, tmp_path)
    original = {
        "services": {name: {"environment": {"DEEPSEEK_API_KEY": ""}} for name in ("api", "m1-worker")}
    }
    profile = json.loads(json.dumps(original))
    for service in profile["services"].values():
        service["environment"]["CW_READER_ONLY"] = "true"
    profile["services"]["api"]["environment"].update(
        CW_READING_PROCEEDINGS_ENABLED="true",
        CW_READING_PROPOSALS_ENABLED="true",
        CW_READING_PROPOSAL_HEADINGS_ENABLED="false",
        CW_READING_PROPOSAL_SCOPE_ENABLED="false",
    )
    smoke.ensure_reader_profile(original, profile)
    with pytest.raises(RuntimeError, match="unexpected reader"):
        smoke.ensure_reader_profile(original, profile, linked=True)
    linked = json.loads(json.dumps(profile))
    flag = "CW_READING_LINKED_FOLLOWUPS_ENABLED"
    linked["services"]["api"]["environment"][flag] = "true"
    smoke.ensure_reader_profile(original, linked, linked=True)
    with pytest.raises(RuntimeError, match="unexpected reader"):
        smoke.ensure_reader_profile(original, linked)
    replies = json.loads(json.dumps(linked))
    replies["services"]["api"]["environment"]["CW_READING_EXPLICIT_REPLIES_ENABLED"] = "true"
    smoke.ensure_reader_profile(original, replies, linked=True, replies=True)
    with pytest.raises(RuntimeError, match="require linked"):
        smoke.ensure_reader_profile(original, replies, replies=True)
    with pytest.raises(RuntimeError, match="unexpected reader"):
        smoke.ensure_reader_profile(original, replies, linked=True)
    for original_linked, reply in ((linked, False), (replies, True)):
        checked = json.loads(json.dumps(original_linked))
        checked["services"]["api"]["environment"]["CW_READING_CONDITION_CHECKS_ENABLED"] = "true"
        smoke.ensure_reader_profile(original, checked, linked=True, replies=reply, conditions=True)
        with pytest.raises(RuntimeError, match="require linked"):
            smoke.ensure_reader_profile(original, checked, conditions=True)
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, checked, linked=True, replies=reply)
    review = json.loads(json.dumps(checked))
    review["services"]["api"]["environment"]["CW_READING_EVIDENCE_ROLES_ENABLED"] = "true"
    smoke.ensure_reader_profile(original, review, linked=True, replies=True, conditions=True, roles=True)
    with pytest.raises(RuntimeError, match="requires explicit"):
        smoke.ensure_reader_profile(original, review, linked=True, conditions=True, roles=True)
    with pytest.raises(RuntimeError, match="unexpected reader"):
        smoke.ensure_reader_profile(original, review, linked=True, replies=True, conditions=True)
    for current, evidence in ((linked, False), (review, True)):
        author = json.loads(json.dumps(current))
        author["services"]["api"]["environment"]["CW_READING_PROPOSAL_SCOPE_ENABLED"] = "true"
        options = {"replies": evidence, "conditions": evidence, "roles": evidence}
        smoke.ensure_reader_profile(original, author, linked=True, authors=True, **options)
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, author, linked=True, **options)
        with pytest.raises(RuntimeError, match="requires linked"):
            smoke.ensure_reader_profile(original, author, authors=True, **options)
        explained = json.loads(json.dumps(author))
        env = explained["services"]["api"]["environment"]
        env["CW_READING_PROPOSAL_REASONS_ENABLED"] = "true"
        env["CW_READING_EXPLICIT_REPLIES_ENABLED"] = "true"
        flags = dict(linked=True, replies=True, conditions=evidence, roles=evidence)
        smoke.ensure_reader_profile(original, explained, reasons=True, authors=True, **flags)
        scoped = json.loads(json.dumps(explained))
        scoped["services"]["api"]["environment"]["CW_READING_REASON_CLAUSES_ENABLED"] = "true"
        smoke.ensure_reader_profile(original, scoped, scope=True, reasons=True, authors=True, **flags)
        annotated = json.loads(json.dumps(scoped))
        annotated["services"]["api"]["environment"]["CW_READING_SECTION_GUIDES_ENABLED"] = "true"
        smoke.ensure_reader_profile(
            original, annotated, sections=True, scope=True, reasons=True, authors=True, **flags
        )
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, annotated, scope=True, reasons=True, authors=True, **flags)
        with pytest.raises(RuntimeError, match="requires linked"):
            smoke.ensure_reader_profile(original, annotated, sections=True)
        questions = json.loads(json.dumps(annotated))
        questions["services"]["api"]["environment"]["CW_READING_QUESTION_GUIDES_ENABLED"] = "true"
        complete = dict(sections=True, scope=True, reasons=True, authors=True, **flags)
        smoke.ensure_reader_profile(original, questions, questions=True, **complete)
        with pytest.raises(RuntimeError, match="requires section reading"):
            smoke.ensure_reader_profile(original, questions, linked=True, questions=True)
        with pytest.raises(RuntimeError, match="requires question reading"):
            smoke.ensure_reader_profile(original, annotated, scoped=True, **complete)
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, questions, questions=True, scoped=True, **complete)
        questions["services"]["api"]["environment"]["CW_READING_SCOPED_GUIDES_ENABLED"] = "true"
        smoke.ensure_reader_profile(original, questions, questions=True, scoped=True, **complete)
        with pytest.raises(RuntimeError, match="require scoped"):
            smoke.ensure_reader_profile(original, questions, sources=True, questions=True, **complete)
        sourced = json.loads(json.dumps(questions))
        sourced["services"]["api"]["environment"]["CW_READING_SOURCE_ROLES_ENABLED"] = "true"
        smoke.ensure_reader_profile(original, sourced, sources=True, questions=True, scoped=True, **complete)
        trace = json.loads(json.dumps(sourced))
        trace["services"]["api"]["environment"]["CW_READING_CONTRIBUTION_TRACE_ENABLED"] = "true"
        smoke.ensure_reader_profile(
            original, trace, sources=True, contributions=True, questions=True, scoped=True, **complete
        )
        desk = json.loads(json.dumps(trace))
        options = dict(sources=True, contributions=True, questions=True, scoped=True, **complete)
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, trace, research=True, **options)
        desk["services"]["api"]["environment"].update(
            CW_READING_RESEARCH_ENABLED="true",
            CW_READING_SAME_FILE_ENABLED="false",
            CW_READING_AUTHORED_COMPARISONS_ENABLED="false",
            CW_READING_TABLE_DISCUSSION_ENABLED="false",
            CW_READING_TABLE_READOUT_ENABLED="false",
            CW_READING_PDF_AREAS_ENABLED="false",
            CW_READING_PDF_PAIRS_ENABLED="false",
            CW_READING_PDF_SPREADS_ENABLED="false",
            CW_READING_PDF_ARITHMETIC_ENABLED="false",
            CW_READING_FIGURE_NOTES_ENABLED="false",
            CW_READING_PDF_CHECK_ENABLED="false",
            CW_READING_PDF_LEADS_ENABLED="false",
            CW_READING_PDF_SESSION_ENABLED="false",
            CW_READING_TOPIC_EVOLUTION_ENABLED="true",
            CW_READING_RESEARCH_BRIEFS_ENABLED="true",
            CW_READING_SOURCE_CHECKS_ENABLED="true",
            CW_READING_SOURCE_CAPTURE_ENABLED="false",
            CW_READING_SECTION_BROWSE_ENABLED="false",
            CW_READING_CONDITION_PASSAGES_ENABLED="false",
            CW_READING_DECISION_SCOPE_ENABLED="false",
            CW_READING_REVISION_LINKS_ENABLED="true",
            CW_READING_STUDY_COMPARISONS_ENABLED="true",
            CW_READING_STUDY_BASIS_ENABLED="true",
            CW_READING_MATCHED_DIFFERENCES_ENABLED="true",
        )
        smoke.ensure_reader_profile(original, desk, research=True, **options)
        compared = json.loads(json.dumps(desk))
        settings = compared["services"]["api"]["environment"]
        settings["CW_READING_SAME_FILE_ENABLED"] = "true"
        smoke.ensure_reader_profile(original, compared, research=True, same_file=True, **options)
        settings["CW_READING_AUTHORED_COMPARISONS_ENABLED"] = "true"
        smoke.ensure_reader_profile(
            original, compared, research=True, same_file=True, authored=True, **options
        )
        with pytest.raises(RuntimeError, match="require same-file"):
            smoke.ensure_reader_profile(original, compared, research=True, authored=True, **options)
        with pytest.raises(RuntimeError, match="requires research"):
            smoke.ensure_reader_profile(original, compared, same_file=True, **options)
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, compared, research=True, **options)
        tables = json.loads(json.dumps(desk))
        tables["services"]["api"]["environment"]["CW_READING_TABLE_DISCUSSION_ENABLED"] = "true"
        smoke.ensure_reader_profile(original, tables, research=True, discussion=True, **options)
        with pytest.raises(RuntimeError, match="requires research"):
            smoke.ensure_reader_profile(original, tables, discussion=True, **options)
        tables["services"]["api"]["environment"]["CW_READING_TABLE_READOUT_ENABLED"] = "true"
        smoke.ensure_reader_profile(original, tables, research=True, discussion=True, readout=True, **options)
        with pytest.raises(RuntimeError, match="requires original table discussion"):
            smoke.ensure_reader_profile(original, tables, research=True, readout=True, **options)
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, tables, research=True, discussion=True, **options)
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(
                original, desk, research=True, discussion=True, readout=True, **options
            )
        pages = json.loads(json.dumps(desk))
        flag = "CW_READING_PDF_AREAS_ENABLED"
        pages["services"]["api"]["environment"][flag] = "true"
        smoke.ensure_reader_profile(original, pages, research=True, pages=True, **options)
        with pytest.raises(RuntimeError, match="requires research"):
            smoke.ensure_reader_profile(original, pages, pages=True, **options)
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, pages, research=True, **options)
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, desk, research=True, pages=True, **options)
        pair = json.loads(json.dumps(pages))
        pair["services"]["api"]["environment"]["CW_READING_PDF_PAIRS_ENABLED"] = "true"
        smoke.ensure_reader_profile(original, pair, pages=True, pdf_pairs=True, research=True, **options)
        with pytest.raises(RuntimeError, match="require page review"):
            smoke.ensure_reader_profile(original, pair, pdf_pairs=True, research=True, **options)
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, pair, pages=True, research=True, **options)
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, pages, pages=True, pdf_pairs=True, research=True, **options)
        arithmetic = json.loads(json.dumps(pages))
        arithmetic["services"]["api"]["environment"]["CW_READING_PDF_ARITHMETIC_ENABLED"] = "true"
        smoke.ensure_reader_profile(
            original, arithmetic, pages=True, pdf_arithmetic=True, research=True, **options
        )
        with pytest.raises(RuntimeError, match="requires page review"):
            smoke.ensure_reader_profile(original, arithmetic, pdf_arithmetic=True, research=True, **options)
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, arithmetic, pages=True, research=True, **options)
        spread = json.loads(json.dumps(pair))
        spread["services"]["api"]["environment"]["CW_READING_PDF_SPREADS_ENABLED"] = "true"
        smoke.ensure_reader_profile(
            original, spread, pages=True, pdf_pairs=True, pdf_spreads=True, research=True, **options
        )
        with pytest.raises(RuntimeError, match="require paired originals"):
            smoke.ensure_reader_profile(
                original, spread, pages=True, pdf_spreads=True, research=True, **options
            )
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(
                original, spread, pages=True, pdf_pairs=True, research=True, **options
            )
        figures = json.loads(json.dumps(pages))
        figures["services"]["api"]["environment"]["CW_READING_FIGURE_NOTES_ENABLED"] = "true"
        smoke.ensure_reader_profile(original, figures, pages=True, research=True, figures=True, **options)
        with pytest.raises(RuntimeError, match="require page review"):
            smoke.ensure_reader_profile(original, figures, figures=True, research=True, **options)
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, figures, pages=True, research=True, **options)
        positions = json.loads(json.dumps(pages))
        positions["services"]["api"]["environment"]["CW_READING_PDF_CHECK_ENABLED"] = "true"
        smoke.ensure_reader_profile(original, positions, pages=True, positions=True, research=True, **options)
        with pytest.raises(RuntimeError, match="require page review"):
            smoke.ensure_reader_profile(original, positions, positions=True, research=True, **options)
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, positions, pages=True, research=True, **options)
        hints = json.loads(json.dumps(pages))
        hints["services"]["api"]["environment"]["CW_READING_PDF_LEADS_ENABLED"] = "true"
        smoke.ensure_reader_profile(original, hints, pages=True, leads=True, research=True, **options)
        with pytest.raises(RuntimeError, match="require page review"):
            smoke.ensure_reader_profile(original, hints, leads=True, research=True, **options)
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, hints, pages=True, research=True, **options)
        active = json.loads(json.dumps(pages))
        active["services"]["api"]["environment"]["CW_READING_PDF_SESSION_ENABLED"] = "true"
        smoke.ensure_reader_profile(original, active, pages=True, session=True, research=True, **options)
        with pytest.raises(RuntimeError, match="requires page review"):
            smoke.ensure_reader_profile(original, active, session=True, research=True, **options)
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, active, pages=True, research=True, **options)
        pages["services"]["m1-worker"]["environment"][flag] = "true"
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, pages, research=True, pages=True, **options)
        passages = json.loads(json.dumps(desk))
        passages["services"]["api"]["environment"]["CW_READING_CONDITION_PASSAGES_ENABLED"] = "true"
        smoke.ensure_reader_profile(original, passages, research=True, passages=True, **options)
        with pytest.raises(RuntimeError, match="require research"):
            smoke.ensure_reader_profile(original, passages, passages=True, **options)
        pending = json.loads(json.dumps(passages))
        pending["services"]["api"]["environment"]["CW_READING_DECISION_SCOPE_ENABLED"] = "true"
        smoke.ensure_reader_profile(original, pending, research=True, passages=True, pending=True, **options)
        with pytest.raises(RuntimeError, match="requires condition passages"):
            smoke.ensure_reader_profile(original, pending, research=True, pending=True, **options)
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, pending, research=True, passages=True, **options)
        pending["services"]["m1-worker"]["environment"]["CW_READING_DECISION_SCOPE_ENABLED"] = "true"
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(
                original, pending, research=True, passages=True, pending=True, **options
            )
        flagged = json.loads(json.dumps(desk))
        capture = "CW_READING_SOURCE_CAPTURE_ENABLED"
        flagged["services"]["api"]["environment"][capture] = "true"
        smoke.ensure_reader_profile(original, flagged, research=True, capture=True, **options)
        with pytest.raises(RuntimeError, match="requires research"):
            smoke.ensure_reader_profile(original, flagged, capture=True, **options)
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, flagged, research=True, **options)
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, desk, research=True, capture=True, **options)
        browse = json.loads(json.dumps(flagged))
        browse["services"]["api"]["environment"]["CW_READING_SECTION_BROWSE_ENABLED"] = "true"
        smoke.ensure_reader_profile(original, browse, research=True, capture=True, browse=True, **options)
        with pytest.raises(RuntimeError, match="requires source capture"):
            smoke.ensure_reader_profile(original, browse, research=True, browse=True, **options)
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(
                original, flagged, research=True, capture=True, browse=True, **options
            )
        flagged["services"]["m1-worker"]["environment"][capture] = "true"
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, flagged, research=True, capture=True, **options)
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, desk, **options)
        with pytest.raises(RuntimeError, match="requires contribution"):
            smoke.ensure_reader_profile(
                original, desk, sources=True, questions=True, scoped=True, research=True, **complete
            )
        with pytest.raises(RuntimeError, match="requires source roles"):
            smoke.ensure_reader_profile(
                original, trace, contributions=True, questions=True, scoped=True, **complete
            )
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(
                original, trace, sources=True, questions=True, scoped=True, **complete
            )
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, sourced, questions=True, scoped=True, **complete)
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, questions, questions=True, **complete)

        with pytest.raises(RuntimeError, match="requires proposal explanations"):
            smoke.ensure_reader_profile(original, scoped, scope=True, authors=True, **flags)
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, scoped, authors=True, reasons=True, **flags)
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, explained, scope=True, reasons=True, authors=True, **flags)
        with pytest.raises(RuntimeError, match="explicit replies"):
            smoke.ensure_reader_profile(original, explained, reasons=True, authors=True, linked=True)
        with pytest.raises(RuntimeError, match="author comparison"):
            smoke.ensure_reader_profile(original, explained, reasons=True, **flags)
        with pytest.raises(RuntimeError, match="unexpected reader"):
            smoke.ensure_reader_profile(original, explained, authors=True, **flags)
    linked["services"]["m1-worker"]["environment"][flag] = "true"
    with pytest.raises(RuntimeError, match="unexpected reader"):
        smoke.ensure_reader_profile(original, linked, linked=True)
    assert "CW_READER_ONLY" not in original["services"]["api"]["environment"]
    profile["services"]["api"]["ports"] = [{"published": 8000}]
    with pytest.raises(RuntimeError, match="unexpected reader"):
        smoke.ensure_reader_profile(original, profile)
    for code in (smoke.READER_PREVIEW, smoke.READER_WORKER):
        compile(code, "release_check", "exec")

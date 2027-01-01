"""Bounded provider-free smoke of existing release wiring with disposable resources."""

import argparse
import json
import os
import re
import secrets
import subprocess
import tempfile
import time
from copy import deepcopy
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]


def release_identity():
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    head = ScriptDirectory.from_config(Config(str(ROOT / "alembic.ini"))).get_current_head()
    from citeweave.release import DISPLAY_VERSION

    version = DISPLAY_VERSION
    return head, version


def ensure_reader_profile(
    default,
    reader,
    *,
    linked=False,
    replies=False,
    conditions=False,
    roles=False,
    authors=False,
    reasons=False,
    scope=False,
    sections=False,
    questions=False,
    scoped=False,
    sources=False,
    contributions=False,
    research=False,
    same_file=False,
    authored=False,
    discussion=False,
    readout=False,
    pages=False,
    figures=False,
    pdf_pairs=False,
    pdf_spreads=False,
    pdf_arithmetic=False,
    session=False,
    leads=False,
    positions=False,
    capture=False,
    browse=False,
    passages=False,
    pending=False,
):
    """Only the documented environment switches may differ inside this namespace."""
    expected = deepcopy(default)
    for service in ("api", "m1-worker"):
        expected["services"][service]["environment"]["CW_READER_ONLY"] = "true"
    expected["services"]["api"]["environment"].update(
        CW_READING_PROCEEDINGS_ENABLED="true",
        CW_READING_PROPOSALS_ENABLED="true",
        CW_READING_PROPOSAL_HEADINGS_ENABLED="false",
        CW_READING_PROPOSAL_SCOPE_ENABLED="false",
    )
    if linked:
        expected["services"]["api"]["environment"]["CW_READING_LINKED_FOLLOWUPS_ENABLED"] = "true"
    if authors:
        if not linked:
            raise RuntimeError("author comparison requires linked sources")
        expected["services"]["api"]["environment"]["CW_READING_PROPOSAL_SCOPE_ENABLED"] = "true"
    if replies:
        if not linked:
            raise RuntimeError("explicit replies require linked sources")
        expected["services"]["api"]["environment"]["CW_READING_EXPLICIT_REPLIES_ENABLED"] = "true"
    if conditions:
        if not linked:
            raise RuntimeError("condition checks require linked sources")
        expected["services"]["api"]["environment"]["CW_READING_CONDITION_CHECKS_ENABLED"] = "true"
    if roles:
        if not (replies and conditions):
            raise RuntimeError("evidence review requires explicit replies and condition checks")
        expected["services"]["api"]["environment"]["CW_READING_EVIDENCE_ROLES_ENABLED"] = "true"
    if reasons:
        if not (authors and replies):
            raise RuntimeError("proposal explanations require author comparison and explicit replies")
        expected["services"]["api"]["environment"]["CW_READING_PROPOSAL_REASONS_ENABLED"] = "true"
    if scope:
        if not reasons:
            raise RuntimeError("reason scope requires proposal explanations")
        expected["services"]["api"]["environment"]["CW_READING_REASON_CLAUSES_ENABLED"] = "true"
    if sections:
        if not linked:
            raise RuntimeError("section reading requires linked sources")
        expected["services"]["api"]["environment"]["CW_READING_SECTION_GUIDES_ENABLED"] = "true"
    if questions:
        if not sections:
            raise RuntimeError("question reading requires section reading")
        expected["services"]["api"]["environment"]["CW_READING_QUESTION_GUIDES_ENABLED"] = "true"
    if scoped:
        if not questions:
            raise RuntimeError("scoped reading requires question reading")
        expected["services"]["api"]["environment"]["CW_READING_SCOPED_GUIDES_ENABLED"] = "true"
    if sources:
        if not scoped:
            raise RuntimeError("source roles require scoped reading")
        expected["services"]["api"]["environment"]["CW_READING_SOURCE_ROLES_ENABLED"] = "true"
    if contributions:
        if not sources:
            raise RuntimeError("contribution comparison requires source roles")
        expected["services"]["api"]["environment"]["CW_READING_CONTRIBUTION_TRACE_ENABLED"] = "true"
    if authored and not same_file:
        raise RuntimeError("author comparisons require same-file reading")
    if same_file and not research:
        raise RuntimeError("same-file reading requires research")
    if readout and not discussion:
        raise RuntimeError("table readout requires original table discussion")
    if discussion and not research:
        raise RuntimeError("table discussion requires research")
    if pending and not passages:
        raise RuntimeError("pending review requires condition passages")
    if passages and not (research and linked):
        raise RuntimeError("condition passages in the desk require research and linked sources")
    if browse and not capture:
        raise RuntimeError("section browsing requires source capture")
    if figures and not pages:
        raise RuntimeError("figure notes require page review")
    if pdf_pairs and not pages:
        raise RuntimeError("PDF pairs require page review")
    if pdf_arithmetic and not pages:
        raise RuntimeError("PDF arithmetic requires page review")
    if pdf_spreads and not pdf_pairs:
        raise RuntimeError("PDF spreads require paired originals")
    if positions and not pages:
        raise RuntimeError("PDF lookup positions require page review")
    if leads and not pages:
        raise RuntimeError("PDF page hints require page review")
    if session and not pages:
        raise RuntimeError("an open PDF requires page review")
    if pages and not research:
        raise RuntimeError("PDF page review requires research")
    if capture and not research:
        raise RuntimeError("source capture requires research")
    if research:
        if not contributions:
            raise RuntimeError("research requires contribution comparison")
        expected["services"]["api"]["environment"].update(
            CW_READING_RESEARCH_ENABLED="true",
            CW_READING_SAME_FILE_ENABLED="true" if same_file else "false",
            CW_READING_AUTHORED_COMPARISONS_ENABLED="true" if authored else "false",
            CW_READING_TABLE_DISCUSSION_ENABLED="true" if discussion else "false",
            CW_READING_TABLE_READOUT_ENABLED="true" if readout else "false",
            CW_READING_PDF_AREAS_ENABLED="true" if pages else "false",
            CW_READING_PDF_PAIRS_ENABLED="true" if pdf_pairs else "false",
            CW_READING_PDF_SPREADS_ENABLED="true" if pdf_spreads else "false",
            CW_READING_PDF_ARITHMETIC_ENABLED="true" if pdf_arithmetic else "false",
            CW_READING_FIGURE_NOTES_ENABLED="true" if figures else "false",
            CW_READING_PDF_CHECK_ENABLED="true" if positions else "false",
            CW_READING_PDF_LEADS_ENABLED="true" if leads else "false",
            CW_READING_PDF_SESSION_ENABLED="true" if session else "false",
            CW_READING_TOPIC_EVOLUTION_ENABLED="true",
            CW_READING_RESEARCH_BRIEFS_ENABLED="true",
            CW_READING_SOURCE_CHECKS_ENABLED="true",
            CW_READING_SOURCE_CAPTURE_ENABLED="true" if capture else "false",
            CW_READING_SECTION_BROWSE_ENABLED="true" if browse else "false",
            CW_READING_CONDITION_PASSAGES_ENABLED="true" if passages else "false",
            CW_READING_DECISION_SCOPE_ENABLED="true" if pending else "false",
            CW_READING_REVISION_LINKS_ENABLED="true",
            CW_READING_STUDY_COMPARISONS_ENABLED="true",
            CW_READING_STUDY_BASIS_ENABLED="true",
            CW_READING_MATCHED_DIFFERENCES_ENABLED="true",
        )
    if reader != expected:
        raise RuntimeError("unexpected reader service configuration")


# Executed inside the isolated API container. No credential travels in argv or a report.
READER_PREVIEW = """
import base64, hashlib, json, os, urllib.request, urllib.error
http = urllib.request.build_opener(urllib.request.ProxyHandler({}))
base = 'http://localhost:8000/v1/'
def get(path):
    request = urllib.request.Request(base + path)
    request.add_header('Authorization', 'Bearer ' + os.environ['CW_ADMIN_TOKEN'])
    with http.open(request, timeout=5) as reply:
        return json.load(reply)
try:
    http.open(base+'reading-examples', timeout=5)
except urllib.error.HTTPError as error:
    assert error.code == 401
else:
    raise AssertionError('unauthenticated example access')
caps = get('runtime-capabilities')
assert caps['reader_only'] is True and caps['reading_headers'] is True
assert caps['agent'] == caps['conversation'] == 'UNAVAILABLE'
assert get('knowledge-bases') == []
for suffix, count in [('', 2), ('?collection=project', 4), ('?collection=forum', 3),
                      ('?collection=reports', 2), ('?collection=positions', 2),
                      ('?collection=briefing', 4), ('?collection=field', 2)]:
    originals = get('reading-examples'+suffix)
    assert len(originals) == len({item['filename'] for item in originals}) == count
    for item in originals:
        content = base64.b64decode(item['content_base64'], validate=True)
        assert hashlib.sha256(content).hexdigest() == item['source_sha256']
assert get('knowledge-bases') == []
"""

READER_WORKER = """
from citeweave.celery_app import app
queues = app.control.inspect(timeout=3).active_queues()
assert queues and len(queues) == 1
assert [q['name'] for q in next(iter(queues.values()))] == ['cw-ingestion']
"""


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    if not (ROOT / "apps/web/dist/index.html").is_file():
        raise SystemExit("Build the frontend first; see docs/QUICKSTART.md")
    # Never inherit operator configuration or a live authorization.
    env = {k: v for k, v in os.environ.items() if not k.startswith("CW_")}
    env["DEEPSEEK_API_KEY"] = ""
    project = "cw-release-" + uuid4().hex[:12]
    password, token = secrets.token_hex(24), secrets.token_hex(32)
    checks = []
    stage = [None]

    def run(
        label,
        args,
        timeout=90,
        *,
        same_file=False,
        authored=False,
        discussion=False,
        readout=False,
        pages=False,
        figures=False,
        pdf_pairs=False,
        pdf_spreads=False,
        pdf_arithmetic=False,
        session=False,
        leads=False,
        positions=False,
        capture=False,
        browse=False,
        passages=False,
        pending=False,
    ):
        stage[0] = label
        result = subprocess.run(
            args,
            cwd=ROOT,
            env={
                **env,
                **({"CW_READING_SAME_FILE_ENABLED": "true"} if same_file else {}),
                **({"CW_READING_AUTHORED_COMPARISONS_ENABLED": "true"} if authored else {}),
                **({"CW_READING_TABLE_DISCUSSION_ENABLED": "true"} if discussion else {}),
                **({"CW_READING_TABLE_READOUT_ENABLED": "true"} if readout else {}),
                **({"CW_READING_PDF_AREAS_ENABLED": "true"} if pages else {}),
                **({"CW_READING_PDF_PAIRS_ENABLED": "true"} if pdf_pairs else {}),
                **({"CW_READING_PDF_SPREADS_ENABLED": "true"} if pdf_spreads else {}),
                **({"CW_READING_PDF_ARITHMETIC_ENABLED": "true"} if pdf_arithmetic else {}),
                **({"CW_READING_FIGURE_NOTES_ENABLED": "true"} if figures else {}),
                **({"CW_READING_PDF_CHECK_ENABLED": "true"} if positions else {}),
                **({"CW_READING_PDF_LEADS_ENABLED": "true"} if leads else {}),
                **({"CW_READING_PDF_SESSION_ENABLED": "true"} if session else {}),
                **({"CW_READING_SOURCE_CAPTURE_ENABLED": "true"} if capture else {}),
                **({"CW_READING_SECTION_BROWSE_ENABLED": "true"} if browse else {}),
                **({"CW_READING_CONDITION_PASSAGES_ENABLED": "true"} if passages else {}),
                **({"CW_READING_DECISION_SCOPE_ENABLED": "true"} if pending else {}),
            },
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        if result.returncode:
            # Do not emit Compose config, credentials, database URLs or service error bodies.
            raise RuntimeError(f"{label}: exit {result.returncode}")
        return result.stdout.strip()

    receipts = args.output.resolve() if args.output else ROOT / ".runtime/release/v0.2"
    if not receipts.resolve().is_relative_to((ROOT / ".runtime").resolve()) or (
        args.output and receipts.exists()
    ):
        raise SystemExit("Fresh ignored release-smoke output required")
    receipts.mkdir(parents=True, exist_ok=True)
    migration_head, package_version = release_identity()
    report = {"project": project, "checks": checks, "provider_model_judge_calls": 0, "spend_cny": 0}
    with tempfile.TemporaryDirectory(prefix="smoke-", dir=receipts) as folder:
        local = Path(folder)
        credentials = local / "credentials.env"
        credentials.write_text(f"CW_DB_PASSWORD={password}\nCW_ADMIN_TOKEN={token}\n", encoding="utf-8")
        override = local / "isolation.yml"
        # Existing service commands, images, healthchecks and depends_on remain authoritative.
        override.write_text(
            f"""services:
  postgres:
    ports: !reset []
  broker:
    ports: !reset []
  qdrant:
    ports: !reset []
  api:
    image: {project}:local
    ports: !reset []
    volumes: !override [release_blobs:/app/blobs]
    environment:
      CW_MODEL_URL: http://127.0.0.1:9
      DEEPSEEK_API_KEY: ''
  m1-worker:
    image: {project}:local
    restart: 'no'
    volumes: !override [release_blobs:/app/blobs, release_faults:/app/faults]
    environment:
      CW_MODEL_URL: http://127.0.0.1:9
      DEEPSEEK_API_KEY: ''
      CW_ENABLE_FAULTS: 'false'
volumes:
  release_blobs:
  release_faults:
networks:
  default:
    internal: true
""",
            encoding="utf-8",
        )
        compose = [
            "docker",
            "compose",
            "-p",
            project,
            "--env-file",
            str(credentials),
            "-f",
            str(ROOT / "deploy/compose.m0.yml"),
            "-f",
            str(ROOT / "deploy/compose.m1.yml"),
            "-f",
            str(override),
        ]

        def check(label, args, timeout=90):
            run(label, args, timeout)
            checks.append({"name": label, "status": "PASS"})
            print(f"PASS {label}", flush=True)

        def api_check(label, code):
            check(label, compose + ["exec", "-T", "api", "python", "-c", code])

        failure = None
        cleanup_owned = False
        try:
            version = run("compose version", ["docker", "compose", "version", "--short"])
            parts = re.match(r"v?(\d+)\.(\d+)\.(\d+)", version)
            if not parts or tuple(map(int, parts.groups())) < (2, 24, 4):
                raise RuntimeError("Docker Compose 2.24.4+ required for isolation tags")
            report["compose_version"] = version
            config = json.loads(run("compose config", compose + ["config", "--format", "json"]))
            if config["networks"]["default"].get("internal") is not True:
                raise RuntimeError("smoke network must be internal")
            for volume in config.get("volumes", {}).values():
                if volume.get("external") or not volume.get("name", "").startswith(project + "_"):
                    raise RuntimeError("volume is outside the disposable project")
            network = config["networks"]["default"]
            if network.get("external") or network.get("name") != project + "_default":
                raise RuntimeError("network is outside the disposable project")
            for service in ("postgres", "broker", "qdrant", "api", "m1-worker"):
                spec = config["services"][service]
                if spec.get("ports") or any(v["type"] != "volume" for v in spec.get("volumes", [])):
                    raise RuntimeError("smoke requires no host ports or bind mounts")
            for service in ("api", "m1-worker"):
                if config["services"][service]["environment"]["DEEPSEEK_API_KEY"] != "":
                    raise RuntimeError("smoke provider key must be empty")
            if json.loads(run("resource collision", compose + ["ps", "-a", "--format", "json"]) or "[]"):
                raise RuntimeError("existing container collision")
            volume_names = {v["name"] for v in config.get("volumes", {}).values()}
            if volume_names.intersection(
                run("volume name collision", ["docker", "volume", "ls", "-q"]).splitlines()
            ):
                raise RuntimeError("existing named volume collision")
            if (
                network["name"]
                in run(
                    "network name collision", ["docker", "network", "ls", "--format", "{{.Name}}"]
                ).splitlines()
            ):
                raise RuntimeError("existing named network collision")
            for resource in ("volume", "network"):
                if run(
                    f"{resource} collision",
                    [
                        "docker",
                        resource,
                        "ls",
                        "-q",
                        "--filter",
                        f"label=com.docker.compose.project={project}",
                    ],
                ):
                    raise RuntimeError(f"existing {resource} collision")
            # Arm cleanup only after proving this namespace has no existing resources.
            cleanup_owned = True
            checks.append({"name": "isolated real Compose config", "status": "PASS"})
            check("release image build", compose + ["build", "api"], timeout=900)
            check(
                "service startup",
                compose
                + [
                    "up",
                    "-d",
                    "--wait",
                    "--wait-timeout",
                    "120",
                    "postgres",
                    "broker",
                    "qdrant",
                    "api",
                    "m1-worker",
                ],
                180,
            )
            check(
                "PostgreSQL readiness", compose + ["exec", "-T", "postgres", "pg_isready", "-U", "citeweave"]
            )
            assert run("Redis readiness", compose + ["exec", "-T", "broker", "redis-cli", "ping"]) == "PONG"
            checks.append({"name": "Redis readiness", "status": "PASS"})
            api_check(
                "Qdrant readiness",
                "import urllib.request; urllib.request.urlopen('http://qdrant:6333/readyz', timeout=5)",
            )
            api_check(
                "API durable readiness",
                "import json,urllib.request; "
                "r=json.load(urllib.request.urlopen('http://localhost:8000/health/ready',timeout=5)); "
                "assert r['status']=='ready' and r['capability']=='durable_api'",
            )
            api_check(
                "API version",
                "import json,urllib.request; "
                "r=json.load(urllib.request.urlopen('http://localhost:8000/openapi.json',timeout=5)); "
                f"assert r['info']['version']=={package_version!r}",
            )
            api_check(
                "repeat migration and empty durable tables",
                "from citeweave.db import migrate,transaction; "
                "from sqlalchemy import text; migrate(); "
                'exec("with transaction() as db:\\n'
                f" assert db.execute(text('SELECT version_num FROM alembic_version')).scalar_one() == {migration_head!r}\\n"
                " for name in ('cw5_runs','cw4_provider_phases','cw1_ingestion_jobs','cw1_query_runs','cw1_documents'):\\n"
                "  assert db.execute(text('SELECT count(*) FROM '+name)).scalar_one()==0\")",
            )
            api_check(
                "static frontend and module asset",
                "import re,urllib.request; "
                "s=urllib.request.urlopen('http://localhost:8000/',timeout=5).read().decode(); "
                'a=re.search(r\'src="(/assets/[^"]+\\.js)"\',s); assert a; '
                "r=urllib.request.urlopen('http://localhost:8000'+a[1],timeout=5); "
                "assert 'javascript' in r.headers['content-type'] and len(r.read())>0",
            )
            api_check(
                "PDF.js assets and original fixture",
                "import urllib.request; from pathlib import Path; "
                "assert urllib.request.urlopen('http://localhost:8000/original-handbook.pdf',timeout=5).read().startswith(b'%PDF'); "
                "assert urllib.request.urlopen('http://localhost:8000/pdfjs/LICENSE',timeout=5).read(); "
                "assert Path('/app/apps/web/dist/THIRD_PARTY_NOTICES.txt').read_bytes().startswith(b'CiteWeave frontend third-party notices')",
            )
            # Celery imports are lazy; no task is sent to the empty queue.
            deadline = time.monotonic() + 30
            while True:
                try:
                    api_check(
                        "empty-queue Celery worker ping",
                        "from citeweave.celery_app import app; "
                        "r=app.control.ping(timeout=3); assert len(r)==1 and list(r[0].values())==[{'ok':'pong'}]",
                    )
                    break
                except RuntimeError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(1)

            # Reuse the exact isolated services and image. Only the API and worker
            # change modes. Validate the entire overlay before switching them.
            def overlay(command, *names):
                # Keep the isolated port/volume override last for every profile.
                files = [v for name in names for v in ("-f", str(ROOT / f"deploy/compose.{name}.yml"))]
                return [*command[:-2], *files, *command[-2:]]

            def verify_profile(label, command, **flags):
                actual = json.loads(
                    run(
                        label,
                        command + ["config", "--format", "json"],
                        same_file=flags.get("same_file", False),
                        authored=flags.get("authored", False),
                        discussion=flags.get("discussion", False),
                        readout=flags.get("readout", False),
                        pages=flags.get("pages", False),
                        pdf_pairs=flags.get("pdf_pairs", False),
                        pdf_spreads=flags.get("pdf_spreads", False),
                        pdf_arithmetic=flags.get("pdf_arithmetic", False),
                        figures=flags.get("figures", False),
                        positions=flags.get("positions", False),
                        leads=flags.get("leads", False),
                        session=flags.get("session", False),
                        capture=flags.get("capture", False),
                        browse=flags.get("browse", False),
                        passages=flags.get("passages", False),
                        pending=flags.get("pending", False),
                    )
                )
                ensure_reader_profile(config, actual, **flags)
                checks.append({"name": label, "status": "PASS"})
                print(f"PASS {label}", flush=True)

            reader = overlay(compose, "reader", "meetings")
            linked = overlay(reader, "linked-sources")
            authors = overlay(linked, "reading-authors")
            replies = overlay(linked, "reading-replies")
            review = ("reading-replies", "reading-conditions", "reading-roles")
            check_all = dict(linked=True, replies=True, conditions=True, roles=True)
            verify_profile("reader profile", reader)
            verify_profile("linked profile", linked, linked=True)
            verify_profile("proposal comparison", authors, linked=True, authors=True)
            explanations = overlay(linked, "reading-reasons", "reading-authors", "reading-replies")
            verify_profile(
                "proposal explanations", explanations, linked=True, replies=True, authors=True, reasons=True
            )
            verify_profile(
                "proposal explanations with evidence review",
                overlay(linked, "reading-reasons", "reading-authors", *review),
                authors=True,
                reasons=True,
                **check_all,
            )
            verify_profile(
                "reason scope",
                overlay(explanations, "reading-reason-scope"),
                linked=True,
                replies=True,
                authors=True,
                reasons=True,
                scope=True,
            )
            verify_profile(
                "reason scope with evidence review",
                overlay(linked, "reading-reasons", "reading-reason-scope", "reading-authors", *review),
                authors=True,
                reasons=True,
                scope=True,
                **check_all,
            )
            verify_profile("section reading", overlay(linked, "reading-sections"), linked=True, sections=True)
            verify_profile(
                "section reading with publisher checks",
                overlay(
                    linked,
                    "reading-sections",
                    "reading-reasons",
                    "reading-reason-scope",
                    "reading-authors",
                    *review,
                ),
                authors=True,
                reasons=True,
                scope=True,
                sections=True,
                **check_all,
            )
            questions = overlay(linked, "reading-sections", "reading-questions")
            verify_profile("question reading", questions, linked=True, sections=True, questions=True)
            guided = overlay(
                linked,
                "reading-reasons",
                "reading-sections",
                "reading-questions",
                "reading-scopes",
                "reading-reason-scope",
                "reading-authors",
                *review,
            )
            complete = dict(
                authors=True,
                reasons=True,
                scope=True,
                sections=True,
                questions=True,
                scoped=True,
                **check_all,
            )
            verify_profile("guided review", guided, **complete)
            roles_profile = overlay(guided, "reading-source-roles")
            verify_profile(
                "source roles",
                roles_profile,
                sources=True,
                **complete,
            )
            verify_profile(
                "contribution comparison",
                overlay(roles_profile, "reading-contributions"),
                sources=True,
                contributions=True,
                **complete,
            )
            desk = overlay(roles_profile, "reading-contributions", "research-desk")
            research = dict(sources=True, contributions=True, research=True, **complete)
            verify_profile("research workspace", desk, **research)
            verify_profile("original tables", desk, discussion=True, **research)
            verify_profile("within one file", desk, same_file=True, **research)
            verify_profile("author comparisons", desk, same_file=True, authored=True, **research)
            verify_profile(
                "link study with original figures and tables",
                desk,
                figures=True,
                pages=True,
                positions=True,
                session=True,
                discussion=True,
                readout=True,
                same_file=True,
                authored=True,
                **research,
            )
            verify_profile("research workspace with local PDF page review", desk, pages=True, **research)
            verify_profile("paired PDF originals", desk, pages=True, pdf_pairs=True, **research)
            verify_profile(
                "two positions in one PDF", desk, pages=True, pdf_pairs=True, pdf_spreads=True, **research
            )
            verify_profile("local PDF arithmetic", desk, pages=True, pdf_arithmetic=True, **research)
            verify_profile("desk with PDF lookup positions", desk, pages=True, positions=True, **research)
            verify_profile("desk with PDF page hints", desk, pages=True, leads=True, **research)
            verify_profile("research workspace with active PDF", desk, pages=True, session=True, **research)
            verify_profile("research workspace with source capture", desk, capture=True, **research)
            verify_profile(
                "research workspace with section browsing", desk, capture=True, browse=True, **research
            )
            verify_profile("desk with condition passages", desk, passages=True, **research)
            verify_profile(
                "desk with pending condition review", desk, passages=True, pending=True, **research
            )
            verify_profile("explicit reply profile", replies, linked=True, replies=True)
            verify_profile("evidence profile", overlay(linked, *review), **check_all)
            verify_profile("proposal evidence review", overlay(authors, *review), authors=True, **check_all)
            check(
                "reader startup",
                reader + ["up", "-d", "--no-build", "--wait", "--wait-timeout", "120", "api", "m1-worker"],
                180,
            )
            check(
                "authenticated reader samples", reader + ["exec", "-T", "api", "python", "-c", READER_PREVIEW]
            )
            deadline = time.monotonic() + 30
            while True:
                try:
                    check(
                        "ingestion-only queue", reader + ["exec", "-T", "api", "python", "-c", READER_WORKER]
                    )
                    break
                except RuntimeError:
                    if time.monotonic() >= deadline:
                        raise
                    time.sleep(1)
            report["status"] = "PASS"
        except Exception as exc:
            failure = type(exc).__name__
            report.update(status="FAIL", failure_class=failure, failed_stage=stage[0])
            # Emit only the fixed stage name and class. Never dump rendered config.
            print(f"FAIL {stage[0]} ({failure})", flush=True)
        finally:
            # Only this UUID project's containers/network/new named volumes; never existing project volumes.
            try:
                if cleanup_owned:
                    run("bounded clean shutdown", compose + ["down", "--volumes", "--timeout", "20"], 90)
                    if run("shutdown verification", compose + ["ps", "-a", "-q"]):
                        raise RuntimeError("containers remain after shutdown")
                    for resource in ("volume", "network"):
                        if run(
                            f"{resource} cleanup verification",
                            [
                                "docker",
                                resource,
                                "ls",
                                "-q",
                                "--filter",
                                f"label=com.docker.compose.project={project}",
                            ],
                        ):
                            raise RuntimeError(f"{resource} remains after shutdown")
                    checks.append({"name": "bounded clean shutdown", "status": "PASS"})
                    print("PASS bounded clean shutdown", flush=True)
                else:
                    report["cleanup"] = "NOT_ARMED_NO_RESOURCE_OWNERSHIP"
            except Exception as exc:
                failure = type(exc).__name__
                report.update(status="FAIL", cleanup_failure_class=failure)
            (receipts / "service-smoke.json").write_text(
                json.dumps(report, indent=2) + "\n", encoding="utf-8"
            )
        if failure:
            raise SystemExit("Service smoke FAIL (safe summary in .runtime/release/v0.2/service-smoke.json)")
    print("Provider-free service smoke PASS; no ingestion, model inference or generation tested.")


if __name__ == "__main__":
    main()

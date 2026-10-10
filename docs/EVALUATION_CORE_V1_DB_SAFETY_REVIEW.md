# Evaluation Core v1.0 — E3-Final database safety review

Date: 2026-10-10. This is a new audit, not a restatement of E3 restoration claims.
Identity and final checks: [acceptance](EVALUATION_CORE_V1_FINAL_ACCEPTANCE.md).
Ignored evidence root: `.runtime/evaluation/e3/final-audit-20261010/`.

**DB_RECOVERY_EVIDENCE_STATUS = PARTIALLY_VERIFIED.**
**DATABASE_ISOLATION_GATE = VERIFIED** for the repaired E3 launcher, shared UUID
fixture, evaluation-root FastAPI startup and tested PG/browser paths. This does not
authorize launching the ordinary business application or archival paid campaigns.

## What was independently checked

Before any application/test startup, traced Settings (`CW_` environment over `.env`,
explicit database URL over generated local defaults), cached engine, Alembic env,
the unconditional ordinary app startup migration, shared fixture, CLI and workspace
launcher. No credential or full DSN was printed. Core run/compare/import CLI operate
on files; they do not connect to PG, Qdrant or a provider. Offline gates deselect
integration. Existing archival E1/E2 component/campaign scripts have their own owned
resource paths; they were read as entry-point evidence and not executed or granted
new campaign authority. CI's provider-free service smoke is a separate disposable
service path, not the E3 business-DSN fixture.

After Docker became ready, started only `citeweave-m0-postgres-1` and
`citeweave-m0-qdrant-1`. Before isolated tests, used a transaction explicitly marked
READ ONLY to enumerate and hash all original tables, list databases and inspect
columns/types/defaults/nullability, PK/FK/unique/check constraints, indexes, triggers,
functions, relations/ownership/ACL, public schema ACL and sequences. Qdrant requests
read collection configuration and point counts only, with no point contents.

| Object | Independent evidence and limit |
| --- | --- |
| Original data / revision | Current 19 table server-side content hashes and row counts match the preincident E3 record; Alembic is `0005`. This is data equality evidence, not a complete schema certificate |
| Backup | Existing affected-database custom dump is 18,791,241 bytes, starts with `PGDMP`, SHA256 `890c0cddeaa6e84ceddf610f8640e33be0bac9edd21f4cba41265395cdba09e9`; independently read `pg_restore --list` (18,250 bytes of TOC). No restore into the business database and no full data restore test |
| Backup timing | It was created after the accidental `0014` migration and three fixture rows, before correction. It is not an accident-preceding schema backup |
| Restoration script | Independently read, not rerun. It required the original revision hash, exactly 13 empty added tables, precise fixture ownership, transaction locks and all 19 original hashes before commit. It removed added functions/columns/tables and restored the version row |
| Current project schema | Created one owned reference database, migrated only it to `0005`, and compared each table's columns, constraints and indexes plus public functions/triggers. No differences. Reference database removed |
| Historical schema equivalence | Preincident snapshots contain table row hashes, database names and Qdrant metadata, not a complete catalogue of schema objects. Exact preincident defaults/indexes/triggers/functions/permissions/ownership/sequence state cannot be independently certified. A regenerated project migration baseline cannot substitute for missing historical observations |
| Historical resources | Original 44 database names, 264 collection config hashes/counts, 33 containers and 19 volumes match; final details are in the receipt linked by acceptance. No old RAGFlow content was read |

The evidence supports restored original row contents and a current schema conforming
to the project's `0005` definition. It cannot prove every database object was exactly
as it had been before the incident. No new business write, schema alteration or
restoration was performed by this audit.

## Original safety defect and repaired admission

The original launcher/fixture derived an admin connection from configured business
settings. Browser guards validated only `cw_conversation_test_<uuid>`, not ownership.
An evaluation-root `create_app` still inherited unconditional startup migration.
These were insufficient safeguards despite the previous passing browser run.

The repaired entry points require explicit `CW_TEST_POSTGRES_ADMIN_URL`, local host,
the `postgres` administrative database, supported driver and no URL query overrides.
Missing, protected, remote or overridden targets fail before connection. Each context
generates its own name and random comment, records its OID, validates configured and
actual database identity before migration/startup, and rejects configuration changes
before SQL statements. UUID spelling alone grants nothing. Cleanup checks the exact
name/OID/comment and preserves mismatched resources with an error; no terminate-all,
force drop, global prune or historical experiment cleanup is used.

The evaluation-root lifespan refuses missing ownership before opening a business
connection or running migrations. The normal product lifecycle is unchanged and
remains outside this test workflow. Use the bounded launcher, not a generic uvicorn
business-app command. Shared PG tests now fail rather than falling back when the
explicit test administration variable is absent.

## Actual negative verification

- Offline controls reject missing test DSN, business/protected target, UUID-named
  preexisting target, remote host and URL connection override before engine creation.
- An evaluation-root lifespan without owned context rejects before migration.
- Real owned PG rejects configuration drift and attempted CREATE TABLE before DDL;
  the sentinel table remains absent. Injected test failure restores settings and
  removes only that context's database.
- Removing the marker on an owned UUID makes live admission and cleanup fail;
  the database is retained. The test separately verifies its recorded OID, restores
  its own marker and deletes only that test resource.
- Shared PG/browser fixture migration and real Chromium operations execute only
  after these ownership checks. Missing-fixture startup cannot migrate the app DB.

The first new PG run had 2 passes and 6 setup errors: the new guard SELECT opened
an implicit transaction and caused Alembic's DDL to roll back. No business write
occurred. The fix ends the guard read transaction before Alembic owns the migration
transaction. Its complete first-run JUnit error record was saved as
`integration-first-result-preserved.xml`; the initial plain text log was overwritten
by the local diagnostic harness before its output naming was corrected. Later runs
use distinct files; this limitation is disclosed rather than reconstructing raw logs.

## Remaining conditions

E4 may use the repaired Core with owned local databases and explicit read projections.
This evidence does not approve a production data/schema migration. Before a future
business database migration, obtain a complete prechange catalogue and restorable
backup, and authorize/test the migration separately. Historical objects absent from
the original snapshot remain unproved; Owner must review that evidence limit.

The ownership context is single-process/single-owner; hard process death may leave
its owned database for explicit identity-checked recovery. It does not promise
crash-proof cleanup or distributed ownership. No automatic retry or destructive
recovery is authorized. See [ADR0038](adr/0038-evaluation-final-audit-safety-and-scoring.md).

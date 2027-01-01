import { checkConditionLines } from "./condition-identity";
import { researchParagraphs, verifyParagraphs } from "./find-window";
import { checkStudy, studyIdentity } from "./study-data";
import { checkRevision, revisionIdentity } from "./revision-data";
import { resolveCondition } from "./condition";
import { hashKey, queryOptions } from "@tanstack/react-query";
import { api, unwrap } from "../api";
import type { components } from "../generated/api";
import {
  checkedKind,
  displayInfo,
  headerChecks,
  headerIdentity,
  type ReadingTag,
} from "./reading-headings";
type Schemas = components["schemas"];
export type Brief = Schemas["Reading"];
export type Result = Schemas["ReadResult"];
export type Source = Schemas["SourceBrief"];
export type ReadRequest = Schemas["ReadRequest"];
export type Ref = Schemas["Reference"];
export type Point = Schemas["ReadPoint"];
export const primary = (point: Point) =>
  point.rationale?.endsWith("_before")
    ? point.labels.at(-1)!
    : point.rationale || point.marker
      ? point.labels[point.labels.length - 1 - point.continuation.length]
      : (point.continuation[0] ?? point.labels[point.labels.length - 1]);
// An earlier clause can qualify the quotation while also being the main
// evidence for another claim. Keep the whole group, open this claim's text.
export function leadReference(
  claim: Pick<Brief["claims"][number], "labels" | "quotes">,
  direct: readonly string[],
) {
  return (
    claim.quotes.find((label) => claim.labels.includes(label)) ??
    direct[0] ??
    claim.labels[0]
  );
}
export type Category = Point["category"];
export type Version = Schemas["Version"] & { readingTag?: ReadingTag };
export type History = Schemas["ReadHistory"];

// A committed response is newer than the previous head observed by this tab.
// Do not regress a newer head if a delayed idempotent reply arrives.
export function withReceipt(
  data: History[] | undefined,
  b: Brief,
  onlyThread: boolean,
): History[] {
  const rows = data ?? [];
  const last = rows.find((x) => x.thread_id === b.thread_id);
  if (last && last.id !== b.request.expected_head && last.id !== b.id)
    return rows;
  const entry: History = {
    thread_id: b.thread_id,
    id: b.id,
    question: b.request.question,
    title: b.title,
    parent_id: b.request.expected_head ?? null,
    created_at: b.created_at,
    source_count: b.documents.length,
    version_ids: onlyThread ? (b.request.version_ids ?? null) : null,
  };
  return [
    entry,
    ...rows.filter((x) =>
      onlyThread ? x.id !== b.id : x.thread_id !== b.thread_id,
    ),
  ].slice(0, onlyThread ? 100 : 20);
}

const path = "/v1/knowledge-bases/{kb_id}/readings" as const;
const turnPath = "/v1/knowledge-bases/{kb_id}/readings/{turn_id}" as const;
const refPath =
  "/v1/knowledge-bases/{kb_id}/readings/{turn_id}/references/{label}" as const;

export const recentKey = (kb: string) => ["reader", kb, "history"] as const;
export const threadKey = (kb: string, id: string | undefined) =>
  [...recentKey(kb), id] as const;
export const turnKey = (kb: string, id: string) =>
  ["reader", kb, "turn", id] as const;

export async function latestReading(signal: AbortSignal) {
  return unwrap(await api.GET("/v1/reading-resume", { signal }));
}

export async function recentInLibrary(kb_id: string, signal: AbortSignal) {
  const entries = unwrap(
    await api.GET(path, {
      params: { path: { kb_id }, query: { limit: 1 } },
      signal,
    }),
  );
  return entries[0] ?? null;
}

export type PastPage = Schemas["PastPage"];

// Technical identifiers and punctuation stay literal. Match the server's
// translation table, including the set of ignored spaces.
const ignored = /[ \t\n\r\u00a0\u3000]/;
function fold(c: string) {
  return /[A-Z]/.test(c) ? c.toLowerCase() : c;
}
export function literalRange(value: string, needle: string) {
  const offsets: number[] = [];
  let haystack = "";
  for (let i = 0; i < value.length; i++) {
    if (ignored.test(value[i])) continue;
    haystack += fold(value[i]);
    offsets.push(i);
  }
  const wanted = needle
    .split("")
    .filter((c) => !ignored.test(c))
    .map(fold)
    .join("");
  const index = wanted ? haystack.indexOf(wanted) : -1;
  return index < 0
    ? null
    : ([offsets[index], offsets[index + wanted.length - 1] + 1] as const);
}

export async function pastQuestions(
  kb_id: string,
  text: string,
  before: string | null,
  signal: AbortSignal,
  evidenceVersion?: string,
) {
  if (!text.trim() && !(evidenceVersion && !text))
    throw new Error("question_fragment_required");
  const data = unwrap(
    await api.POST("/v1/knowledge-bases/{kb_id}/readings/search", {
      params: { path: { kb_id } },
      body: evidenceVersion
        ? { text, before, evidence_version: evidenceVersion }
        : { text, before },
      signal,
    }),
  );
  if (
    data.kb_id !== kb_id ||
    data.before !== before ||
    (data.evidence_version ?? undefined) !== evidenceVersion ||
    (data.more && !data.items.length) ||
    new Set(data.items.map((x) => x.id)).size !== data.items.length ||
    data.items.some(
      (x) =>
        x.id === before ||
        (text && !literalRange(x.question, text)) ||
        (evidenceVersion
          ? !["outline", "passage", "scope", "table"].includes(
              x.evidence_kind ?? "",
            ) || x.sources?.length === 0
          : x.evidence_kind || x.reply_to_question),
    )
  ) {
    throw new Error("reading_identity_invalid");
  }
  return data;
}

export async function recents(kb_id: string, thread_id?: string) {
  return unwrap(
    await api.GET(path, {
      params: {
        path: { kb_id },
        query: thread_id ? { thread_id, limit: 100 } : { limit: 20 },
      },
    }),
  );
}
// A successfully acknowledged POST may still fail client-side validation.
// Only a receipt bound to the entire submitted request can be reopened.
export class UnverifiedReceipt extends Error {
  constructor(
    readonly kb: string,
    readonly turn: string,
    readonly request: ReadRequest,
  ) {
    super("reading_received_unverified");
  }
}

type Wire = Awaited<ReturnType<typeof readWire>>;
export async function verifiedReceipt(
  kb: string,
  wire: Wire,
  expected?: ReadRequest,
  turn?: string,
  signal?: AbortSignal,
): Promise<Result> {
  const r = wire?.reading;
  if (
    !r ||
    !/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(r.id) ||
    r.kb_id !== kb ||
    (turn !== undefined && r.id !== turn) ||
    r.thread_id !== (r.request?.thread_id ?? r.id) ||
    (r.request?.reply_to != null &&
      (!r.request.thread_id ||
        !r.request.expected_head ||
        r.request.reply_to === r.request.expected_head ||
        r.request.reply_to === r.id ||
        !/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(
          r.request.reply_to,
        ))) ||
    (expected &&
      (expected.question !== r.request?.question ||
        (expected.thread_id ?? null) !== (r.request.thread_id ?? null) ||
        (expected.expected_head ?? null) !==
          (r.request.expected_head ?? null) ||
        (expected.reply_to ?? null) !== (r.request.reply_to ?? null) ||
        studyIdentity(expected) !== studyIdentity(r.request) ||
        revisionIdentity(expected) !== revisionIdentity(r.request) ||
        headerIdentity(expected) !== headerIdentity(r.request) ||
        r.request.version_ids?.length !== expected.version_ids.length ||
        expected.version_ids.some((id, i) => r.request.version_ids[i] !== id)))
  )
    throw new Error("reading_identity_invalid");
  try {
    const result = decodeResult(wire, await contributionParent(kb, r, signal));
    checkRevision(result);
    checkStudy(result);
    await checkConditionLines(result, originalHash);
    if (
      r.references.length !== wire.excerpts.length ||
      new Set(r.references.map((ref) => ref.label)).size !==
        r.references.length ||
      !(
        await Promise.all(
          r.references.map(async (ref, i) => {
            const original = wire.excerpts[i];
            return (
              original.label === ref.label &&
              typeof original.text === "string" &&
              (await originalHash(original.text)) === ref.text_sha256
            );
          }),
        )
      ).every(Boolean)
    )
      throw new Error("reading_identity_invalid");
    return result;
  } catch (error) {
    if (expected) throw new UnverifiedReceipt(kb, r.id, expected);
    throw error;
  }
}
export async function reopenReceipt(kb: string, receipt: UnverifiedReceipt) {
  if (kb !== receipt.kb) throw new Error("reading_identity_invalid");
  return verifiedReceipt(
    kb,
    await readWire(kb, receipt.turn),
    receipt.request,
    receipt.turn,
  );
}
export async function submit(kb_id: string, body: ReadRequest, key: string) {
  return verifiedReceipt(
    kb_id,
    unwrap(
      await api.POST(path, {
        params: { path: { kb_id }, header: { "idempotency-key": key } },
        body,
      }),
    ),
    body,
  );
}
async function readWire(kb_id: string, turn_id: string, signal?: AbortSignal) {
  return unwrap(
    await api.GET(turnPath, { params: { path: { kb_id, turn_id } }, signal }),
  );
}
// A source can supply more than one separately quoted position. Keep the
// source order, point order, and the complete lead + condition relation.
// Titles and bylines may be shared; a body cannot be spent twice.
function validateGuide({ reading: b, excerpts }: Wire) {
  const guide = b.focus?.target === "section-guide-v1";
  if (
    b.guide_revision != null &&
    (!guide ||
      ![
        "relations-v2",
        "questions-v3",
        "scopes-v4",
        "scopes-v5",
        "sources-v6",
        "cover-list-v1",
        "option-check-v1",
        "topic-return-v1",
        "within-document-v1",
        "author-comparison-v1",
        "comparison-context-v1",
        "contributions-v1",
        "contributions-v2",
        "contributions-reply-v1",
      ].includes(b.guide_revision))
  )
    throw new Error("reading_identity_invalid");
  if (
    guide &&
    (b.guide_revision === "topic-return-v1") !== (b.focus.origin === "returned")
  )
    throw new Error("reading_identity_invalid");
  if (
    b.guide_revision === "comparison-context-v1" &&
    (!b.request.expected_head ||
      b.focus.origin !== "continued" ||
      b.focus.turn_id !== b.request.expected_head ||
      b.focus.purpose !== "find" ||
      b.focus.terms.length !== 2 ||
      new Set(b.focus.terms).size !== 2 ||
      b.documents[0]?.points?.[0]?.category !== "summary" ||
      b.documents[0]?.points?.some(
        (point) => point.category !== "summary" && point.category !== "mention",
      ) ||
      b.focus.topic !== b.focus.terms.join("、") ||
      b.request.reply_to ||
      b.request.header_checks?.length ||
      b.choice ||
      b.request.version_ids.length !== 1 ||
      b.documents.length !== 1 ||
      b.documents[0].source.version_id !== b.request.version_ids[0])
  )
    throw new Error("reading_identity_invalid");
  if (
    (b.guide_revision === "within-document-v1" ||
      b.guide_revision === "author-comparison-v1") &&
    (b.request.version_ids.length !== 1 ||
      b.documents.length !== 1 ||
      b.documents[0].source.version_id !== b.request.version_ids[0] ||
      b.request.reply_to ||
      b.request.header_checks?.length ||
      b.choice ||
      b.focus.purpose !== "compare" ||
      b.documents[0].points.some((p) => p.display_range))
  )
    throw new Error("reading_identity_invalid");
  if (
    b.guide_revision === "contributions-reply-v1" &&
    (b.request.reply_to ||
      !b.request.expected_head ||
      b.request.header_checks?.length ||
      b.choice ||
      !["status", "clarify"].includes(b.focus.purpose) ||
      (b.focus.purpose === "status" &&
        (b.focus.origin !== "continued" ||
          b.focus.turn_id !== b.request.expected_head)))
  )
    throw new Error("reading_identity_invalid");
  if (
    b.guide_revision === "option-check-v1" &&
    (b.request.reply_to ||
      b.request.header_checks?.length ||
      b.choice ||
      b.focus.purpose !== "status" ||
      b.focus.origin !== "explicit" ||
      b.focus.turn_id !== b.id ||
      b.focus.terms.length !== 1 ||
      b.documents.length !== 1 ||
      ![3, 4].includes(b.documents[0].points.length) ||
      b.documents[0].points[0].category !== "decision" ||
      b.documents[0].points[0].labels.length < 5 ||
      b.documents[0].points.some(
        (p, i) => p.display_range || (i > 0 && p.category !== "identity"),
      ))
  )
    throw new Error("reading_identity_invalid");
  if (
    b.guide_revision === "cover-list-v1" &&
    (b.request.reply_to ||
      b.request.header_checks?.length ||
      b.choice ||
      b.focus.purpose !== "find" ||
      b.focus.origin !== "none" ||
      ![3, 4].includes(b.documents.length) ||
      b.documents.some(
        (d) =>
          d.points.length !== 3 ||
          d.points.some(
            (p) =>
              p.category !== "identity" ||
              p.labels.length !== 1 ||
              p.display_range,
          ),
      ))
  )
    throw new Error("reading_identity_invalid");
  const direct = b.trace_answer;
  if (
    direct != null &&
    ((b.guide_revision !== "contributions-v2" &&
      b.guide_revision !== "contributions-reply-v1") ||
      b.focus.origin !== "continued" ||
      b.focus.purpose !== "status" ||
      !/^E[1-9][0-9]*$/.test(direct.label) ||
      typeof direct.text !== "string" ||
      !direct.text.trim() ||
      Array.from(direct.text).length > 720 ||
      b.documents
        .flatMap((d) => d.points)
        .filter(
          (p) =>
            p.labels.includes(direct.label) &&
            !p.display_range &&
            ["observation", "proposal", "decision", "open"].includes(
              p.category,
            ),
        ).length !== 1)
  )
    throw new Error("reading_identity_invalid");
  if (!guide && b.documents.some((d) => d.points?.some((p) => p.display_range)))
    throw new Error("reading_identity_invalid");
  if (!guide && b.draft_titles == null) return;
  const refs = new Map(b.references.map((r) => [r.label, r]));
  const body = new Map(excerpts.map((e) => [e.label, e.text]));
  if (b.draft_titles != null) {
    const expected = b.documents.flatMap((d) => {
      const k = d.source.identity;
      return k &&
        d.source.kind === "MEETING_RECORD" &&
        d.source.label.endsWith("报告草案") &&
        refs.get(k)?.version_id === d.source.version_id &&
        /\bdraft\b|草案|初稿/i.test(body.get(k) ?? "")
        ? [k]
        : [];
    });
    if (
      b.focus.target !== "proceedings" ||
      !b.record_digest ||
      !expected.length ||
      expected.length !== b.draft_titles.length ||
      expected.some((k, i) => k !== b.draft_titles?.[i])
    )
      throw new Error("reading_identity_invalid");
  }
  if (!guide) return;
  const used = new Set<string>();
  let index = 0;
  if (!b.documents.length || b.choice)
    throw new Error("reading_identity_invalid");
  for (const d of b.documents) {
    if (
      !d.points.length ||
      d.source.kind !== "UNCLASSIFIED" ||
      d.source.format !== "DOCX" ||
      d.grid ||
      d.chapters.length ||
      d.agenda_examples?.length ||
      d.source.identity
    )
      throw new Error("reading_identity_invalid");
    for (const p of d.points) {
      const c = b.claims[index++];
      const range = p.display_range;
      if (
        !c ||
        !p.labels.length ||
        c.text !== p.summary ||
        p.note ||
        p.marker ||
        c.labels.length !== p.labels.length ||
        c.quotes.length !== p.labels.length ||
        p.continuation.length !== p.labels.length - 1 ||
        p.labels.some((k, i) => {
          const ref = refs.get(k);
          used.add(k);
          return (
            !ref ||
            ref.version_id !== d.source.version_id ||
            !body.get(k)?.trim() ||
            c.labels[i] !== k ||
            c.quotes[i] !== k ||
            (i > 0 &&
              (k !== p.continuation[i - 1] ||
                refs.get(p.labels[i - 1])?.ordinal !== ref.ordinal - 1)) ||
            (range && refs.get(p.labels[0])?.location !== ref.location)
          );
        })
      )
        throw new Error("reading_identity_invalid");
      if (
        range &&
        (!Number.isSafeInteger(range.start) ||
          !Number.isSafeInteger(range.end) ||
          range.start < 0 ||
          range.start >= range.end ||
          range.end >
            Array.from(p.labels.map((k) => body.get(k)).join("")).length)
      )
        throw new Error("reading_identity_invalid");
    }
  }
  if (index !== b.claims.length || used.size !== refs.size)
    throw new Error("reading_identity_invalid");
}

// A two-file review may contain a proposal, a candidate, and its
// qualifications. Old multi-proposal receipts keep their narrower contract.
// An unclassified review must have the same ordered, complete set of
// original points as a separately verified, accessible parent guide.
async function contributionParent(
  kb: string,
  r: Wire["reading"],
  signal?: AbortSignal,
) {
  const id = r.request.reply_to ?? r.request.expected_head;
  if (
    r.focus?.target !== "originals" ||
    !r.documents?.some((d) => d.points?.length > 1) ||
    !r.documents.every((d) => d.source.kind === "UNCLASSIFIED")
  )
    return;
  if (
    !id ||
    id === r.id ||
    !/^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i.test(id) ||
    r.focus.turn_id !== id ||
    r.focus.origin !== "continued" ||
    r.focus.purpose !== "find" ||
    r.choice ||
    r.request.header_checks?.length ||
    ![2, 3].includes(r.documents.length)
  )
    throw new Error("reading_identity_invalid");
  const base = await readWire(kb, id, signal);
  const p = base.reading;
  // Require an actual guide before verifying it: never follow a review of
  // another review. Unknown and changed guide revisions fail closed.
  if (
    (p.guide_revision !== "contributions-v1" &&
      p.guide_revision !== "contributions-v2" &&
      p.guide_revision !== "contributions-reply-v1") ||
    p.focus.target !== "section-guide-v1" ||
    p.focus.purpose !== "status" ||
    p.thread_id !== r.thread_id ||
    p.choice ||
    p.request.header_checks?.length
  )
    throw new Error("reading_identity_invalid");
  return (await verifiedReceipt(kb, base, undefined, id, signal)).reading;
}

function verifyContributionCopy(r: Wire["reading"], parent: Brief) {
  if (
    r.revision !== parent.revision ||
    r.focus.topic !== parent.focus.topic ||
    JSON.stringify(r.focus.terms) !== JSON.stringify(parent.focus.terms) ||
    r.references.length !== parent.references.length ||
    r.references.some(
      (ref, i) =>
        ref.label !== parent.references[i].label ||
        !samePosition(ref, parent.references[i]),
    ) ||
    r.documents.length !== parent.documents.length ||
    r.documents.some((d, i) => {
      const original = parent.documents[i];
      return (
        // Canonical JSON comparison ignores object property order. Array order is significant.
        hashKey([d.source]) !== hashKey([original.source]) ||
        d.found.length ||
        d.chapters.length ||
        d.grid ||
        d.agenda_examples.length ||
        d.agenda_sections.length ||
        d.points.length !== original.points.length ||
        d.points.some((point, j) => {
          const full = { ...original.points[j] };
          // Review shows the full paragraph, including the text surrounding
          // an optional excerpt selected in the parent guide.
          delete full.display_range;
          return hashKey([full]) !== hashKey([point]);
        })
      );
    })
  )
    throw new Error("reading_identity_invalid");
}

function validateOriginals(wire: Wire, comparison?: Brief) {
  const { reading: r } = wire;
  if (comparison) verifyContributionCopy(r, comparison);
  const many = r.documents.some((d) => d.points.length > 1);
  const reasons =
    r.focus.target === "rationale" ||
    r.documents.some((d) => d.points.some((p) => !!p.rationale));
  if (
    !r.request.expected_head ||
    r.focus.turn_id !== (r.request.reply_to ?? r.request.expected_head) ||
    !r.documents.length ||
    (many && !reasons && r.documents.length < 2) ||
    (reasons &&
      (r.focus.origin !== "continued" ||
        r.focus.purpose !== "find" ||
        r.documents.some((d) => !d.points.length) ||
        r.references.length !== wire.excerpts.length ||
        r.references.some(
          (ref, i) =>
            ref.label !== wire.excerpts[i].label ||
            !wire.excerpts[i].text?.trim(),
        )))
  )
    throw new Error("reading_identity_invalid");
  let index = 0;
  const bodies = new Set<string>();
  const used = new Set<string>();
  for (const d of r.documents) {
    const { identity, kind, version_id } = d.source;
    if (!d.points.length) {
      // A selected sibling has no body in this answer. It cannot supply a
      // claim. Keep its version and account for its own title, if present.
      if (
        many ||
        r.documents.length < 2 ||
        r.claims.length !== 1 ||
        r.focus.origin !== "continued" ||
        r.focus.purpose !== "find" ||
        r.documents.length !== r.request.version_ids.length ||
        r.excluded.length ||
        d.found.length ||
        d.chapters.length ||
        d.grid ||
        d.agenda_examples.length ||
        d.agenda_sections.length ||
        (identity &&
          !r.references.some(
            (ref) => ref.label === identity && ref.version_id === version_id,
          )) ||
        r.references.some(
          (ref) => ref.version_id === version_id && ref.label !== identity,
        )
      )
        throw new Error("reading_identity_invalid");
      if (identity) used.add(identity);
      continue;
    }
    if (
      ((many && !comparison) || reasons) &&
      (!identity ||
        kind !== "VENDOR_CONTRIBUTION" ||
        d.points.length > 3 ||
        d.points.some((p) => p.category !== "proposal" || p.proposal_heading))
    )
      throw new Error("reading_identity_invalid");
    for (const p of d.points) {
      const claim = r.claims[index++];
      const group = [
        ...new Set([...(identity ? [identity] : []), ...p.labels]),
      ];
      const expected = p.labels.slice(-1 - p.continuation.length);
      if (comparison && claim?.text !== d.source.label)
        throw new Error("reading_identity_invalid");
      if (reasons) {
        const kind = p.rationale;
        const head = r.references.find((ref) => ref.label === expected[0]);
        const lengthOk =
          kind === "criteria_before" || kind === "reasons_before"
            ? expected.length >= 3
            : kind === "benefits_after" || kind === "reasons_after"
              ? expected.length >= 2
              : (kind === "purpose" ||
                  kind === "cause" ||
                  kind === "unlinked") &&
                expected.length === 1;
        if (
          !head ||
          !lengthOk ||
          !d.source.publisher ||
          p.labels[0] !== identity ||
          p.marker ||
          p.local_heading ||
          p.chapter ||
          p.record_role ||
          (r.focus.target === "originals" && p.note) ||
          expected.some(
            (k, i) =>
              r.references.find((ref) => ref.label === k)?.ordinal !==
              head.ordinal + i,
          )
        )
          throw new Error("reading_identity_invalid");
      }
      if (
        !claim ||
        !p.labels.length ||
        expected.length !== 1 + p.continuation.length ||
        p.continuation.some((k, j) => k !== expected[j + 1]) ||
        group.length !== claim.labels.length ||
        new Set(p.labels).size !== p.labels.length ||
        group.some(
          (k, j) =>
            k !== claim.labels[j] ||
            !r.references.some(
              (ref) => ref.label === k && ref.version_id === version_id,
            ),
        ) ||
        claim.quotes.length !== expected.length ||
        expected.some(
          (k, j) => k !== claim.quotes[j] || bodies.has(k) || k === identity,
        )
      )
        throw new Error("reading_identity_invalid");
      group.forEach((k) => used.add(k));
      expected.forEach((k) => bodies.add(k));
    }
  }
  if (
    index !== r.claims.length ||
    used.size !== r.references.length ||
    r.references.some((ref) => !used.has(ref.label))
  )
    throw new Error("reading_identity_invalid");
}

function validateReasonClauses({ reading: r, excerpts }: Wire) {
  const review = r.rationale_review;
  if (review == null) return;
  if (
    r.focus.target !== "rationale" ||
    review.revision !== "bounded-clause-v1" ||
    !Array.isArray(review.causes)
  ) {
    throw new Error("reading_identity_invalid");
  }
  const causes = r.documents.flatMap((d) =>
    d.points.filter((p) => p.rationale === "cause"),
  );
  if (causes.length !== review.causes.length)
    throw new Error("reading_identity_invalid");
  for (const [i, p] of causes.entries()) {
    const span = review.causes[i];
    const key = p.labels.at(-1);
    const chars = Array.from(excerpts.find((e) => e.label === key)?.text ?? "");
    // The server checked attribution. Here verify the indicated portion of
    // this exact quotation, in Unicode code points, before showing emphasis.
    if (
      !key ||
      !span ||
      span.label !== key ||
      !Number.isSafeInteger(span.start) ||
      span.start <= 0 ||
      span.start >= span.end ||
      span.end !== chars.length ||
      !/^(?:since\b|because\b|due to\b|因为|原因在于|理由是)/iu.test(
        chars.slice(span.start).join(""),
      ) ||
      (/[a-z0-9_]$/iu.test(chars[span.start - 1]!) &&
        /^[a-z]/iu.test(chars[span.start]!))
    ) {
      throw new Error("reading_identity_invalid");
    }
  }
}

// openapi-fetch widens tuples to arrays. Check the pair before using it as a count.
export function readResult(wire: Wire): Result {
  return decodeResult(wire);
}
function decodeResult(wire: Wire, comparison?: Brief): Result {
  const { reading } = wire;
  const documents = reading.documents.map((d) => ({
    ...d,
    found: d.found.map((items): Source["found"][number] => {
      const [kind, count] = items;
      if (
        items.length !== 2 ||
        typeof kind !== "string" ||
        typeof count !== "number" ||
        !Number.isSafeInteger(count) ||
        count < 0
      )
        throw new Error("reading_identity_invalid");
      return [kind, count];
    }),
  }));
  if (documents.some((d) => d.source.review_pages != null)) {
    const d = documents[0],
      s = d.source;
    if (
      documents.length !== 1 ||
      s.format !== "PDF" ||
      !s.review_pages ||
      !Number.isSafeInteger(s.review_pages) ||
      s.review_pages < 1 ||
      s.review_pages > 600 ||
      !/^[a-f0-9]{64}$/.test(s.source_sha256) ||
      reading.request.version_ids.length !== 1 ||
      reading.request.version_ids[0] !== s.version_id ||
      reading.focus.purpose !== "clarify" ||
      reading.claims.length ||
      reading.references.length ||
      reading.choice ||
      d.points.length ||
      reading.suggestions.length
    )
      throw new Error("reading_identity_invalid");
  }
  const { choice, request } = reading;
  const subset = choice?.group ?? [];
  const scope = subset.length
    ? subset
    : choice?.version_id
      ? [choice.version_id]
      : choice?.state === "unclear" || choice?.state === "missing_reference"
        ? []
        : request.version_ids;
  if (
    (choice?.state === "missing_reference" &&
      (request.version_ids.length !== 1 ||
        reading.focus.purpose !== "clarify" ||
        reading.claims.length > 0 ||
        choice.turn_id !== reading.id)) ||
    (subset.length > 0 &&
      (subset.length < 2 ||
        !!choice?.version_id ||
        !!choice?.repeated ||
        !!choice?.record_number ||
        documents.some((d) => d.source.kind !== "VENDOR_CONTRIBUTION"))) ||
    new Set(scope).size !== scope.length ||
    scope.some(
      (id, i) =>
        !request.version_ids.includes(id) ||
        (i > 0 &&
          request.version_ids.indexOf(scope[i - 1]) >=
            request.version_ids.indexOf(id)),
    ) ||
    scope.length !== documents.length ||
    documents.some((d, i) => d.source.version_id !== scope[i]) ||
    reading.references.some((r) => !scope.includes(r.version_id)) ||
    !!(choice?.version_id || subset.length) !==
      ["continued", "named"].includes(choice?.state ?? "")
  )
    throw new Error("reading_identity_invalid");
  for (const d of documents) {
    if (d.declaration != null) {
      // Verify the response shape and the local reference identity. Only
      // the server can re-read the complete signed list from this version.
      const p = d.points?.[0];
      const who = d.source.identity;
      const body = p?.labels.at(-1);
      if (
        d.declaration !== "authored-list-1" ||
        reading.focus.target !== "submissions" ||
        reading.focus.origin !== "explicit" ||
        reading.focus.purpose !== "compare" ||
        !reading.focus.facets?.length ||
        documents.length < 2 ||
        d.source.kind !== "VENDOR_CONTRIBUTION" ||
        !who ||
        !d.source.publisher ||
        d.source.matched !== 1 ||
        d.points?.length !== 1 ||
        p?.category !== "proposal" ||
        p.proposal_heading ||
        p.marker ||
        p.continuation.length ||
        !body ||
        body === who ||
        [who, ...p.labels].some(
          (k) =>
            reading.references.find((r) => r.label === k)?.version_id !==
            d.source.version_id,
        ) ||
        !reading.claims.some(
          (c) =>
            c.quotes.length === 1 &&
            c.quotes[0] === body &&
            c.labels.includes(who),
        )
      )
        throw new Error("reading_identity_invalid");
    }
    for (const p of d.points ?? []) {
      const h = p.proposal_heading;
      if (!h) continue;
      const opening = h.revision === "word-opening-v1";
      const identity = d.source.identity;
      const labels = [identity, ...p.labels];
      const refs = labels.map((k) =>
        reading.references.find((r) => r.label === k),
      );
      const claim = reading.claims.find((c) => c.labels.includes(h.label));
      const body = p.labels.slice(1);
      if (
        !identity ||
        d.source.kind !== "VENDOR_CONTRIBUTION" ||
        d.source.format !== "DOCX" ||
        (!opening &&
          (h.revision !== "word-outline-v1" ||
            d.source.matched !== 0 ||
            d.points.length !== 1)) ||
        (opening &&
          (d.points.at(-1) !== p ||
            d.points.filter((x) => x.proposal_heading).length !== 1 ||
            !reading.focus.topic ||
            wire.excerpts
              .find((x) => x.label === h.label)
              ?.text.trim()
              .toLowerCase() !== reading.focus.topic.trim().toLowerCase() ||
            !refs[1] ||
            !refs[2] ||
            refs[1].ordinal + 1 !== refs[2].ordinal ||
            (reading.focus.target === "submissions" &&
              (reading.focus.origin !== "explicit" ||
                documents.length < 2 ||
                !Number.isInteger(d.source.matched) ||
                d.source.matched < 0 ||
                d.points.length !== Math.min(3, d.source.matched) + 1)))) ||
        p.category !== "proposal" ||
        p.note ||
        !Number.isInteger(h.level) ||
        h.level < 1 ||
        h.level > 9 ||
        !/^[a-f0-9]{64}$/.test(h.styles_sha256) ||
        (reading.focus?.target !== "originals" &&
          !(
            reading.focus?.target === "submissions" &&
            reading.focus.facets?.length === 1
          )) ||
        h.label !== p.labels[0] ||
        body.length !== 1 + p.continuation.length ||
        p.continuation.some((k, i) => k !== body[i + 1]) ||
        refs.some(
          (r, i) =>
            !r ||
            r.cell ||
            r.version_id !== d.source.version_id ||
            (i > 0 && r.ordinal <= refs[i - 1]!.ordinal),
        ) ||
        !claim ||
        claim.labels.length !== labels.length ||
        claim.labels.some((k, i) => k !== labels[i]) ||
        claim.quotes.length !== body.length ||
        claim.quotes.some((k, i) => k !== body[i])
      )
        throw new Error("reading_identity_invalid");
    }
  }
  if (
    reading.focus?.target === "originals" ||
    reading.focus?.target === "rationale"
  )
    validateOriginals(wire, comparison);
  else if (documents.some((d) => d.points?.some((p) => p.rationale)))
    throw new Error("reading_identity_invalid");
  validateGuide(wire);
  validateReasonClauses(wire);
  const order = reading.record_order;
  if (order) {
    const identities = documents.map((d) => d.source.identity);
    const pair = [order.earlier, order.later];
    if (
      documents.length !== 2 ||
      new Set(pair).size !== 2 ||
      reading.focus.purpose !== "status" ||
      pair.some(
        (k) =>
          !identities.includes(k) || !wire.excerpts.some((e) => e.label === k),
      ) ||
      reading.claims.some(
        (c) =>
          c.quotes.length !== 1 ||
          !pair.includes(c.labels[0]) ||
          !documents.some(
            (d) =>
              d.source.identity === c.labels[0] &&
              d.points.some((p) => p.labels.at(-1) === c.quotes[0]),
          ),
      )
    )
      throw new Error("reading_identity_invalid");
  }
  const compared = (reading.compared ?? []).map(
    (row, i): Brief["compared"][number] => {
      const [a, b] = row.headings;
      if (
        row.headings.length !== 2 ||
        documents.length !== 2 ||
        !a ||
        !b ||
        a === b ||
        documents[0].chapters[i]?.label !== a ||
        documents[1].chapters[i]?.label !== b
      ) {
        throw new Error("reading_identity_invalid");
      }
      return { ...row, headings: [a, b] };
    },
  );
  if (reading.scope_notice != null) {
    const points = documents.flatMap((d) => d.points);
    if (
      typeof reading.scope_notice !== "string" ||
      !reading.scope_notice.trim() ||
      reading.focus.target !== "proceedings" ||
      reading.focus.origin !== "continued" ||
      !reading.focus.refinements.length ||
      reading.claims.length ||
      reading.record_digest ||
      reading.condition_check ||
      !points.length ||
      documents.some((d) =>
        d.points.some((p) =>
          p.labels.some(
            (label) =>
              !reading.references.some(
                (r) =>
                  r.label === label && r.version_id === d.source.version_id,
              ) || !wire.excerpts.some((e) => e.label === label),
          ),
        ),
      ) ||
      points.some(
        (p) =>
          p.record_role !== "范围说明" ||
          p.labels.length <= p.continuation.length,
      )
    )
      throw new Error("reading_identity_invalid");
  }
  const check = reading.condition_check;
  const checked: Brief["condition_check"] = check
    ? {
        ...check,
        terms: check.terms.map((pair): [string, string] => {
          if (
            pair.length !== 2 ||
            typeof pair[0] !== "string" ||
            typeof pair[1] !== "string"
          )
            throw new Error("reading_identity_invalid");
          return [pair[0], pair[1]];
        }),
      }
    : check;
  const proof = reading.condition_passages;
  const passages: Brief["condition_passages"] = proof
    ? {
        ...proof,
        groups: proof.groups.map(
          ({ match_span: span, ...group }): Schemas["ConditionGroup"] => {
            if (span == null) return group;
            if (
              span.length !== 2 ||
              !span.every(Number.isSafeInteger) ||
              span[0] < 0 ||
              span[1] <= span[0] ||
              span[1] > 5400
            )
              throw new Error("reading_identity_invalid");
            return { ...group, match_span: [span[0], span[1]] };
          },
        ),
      }
    : proof;
  const result: Result = {
    ...wire,
    reading: {
      ...reading,
      documents,
      compared,
      condition_check: checked,
      condition_passages: passages,
    },
  };
  if (checked) resolveCondition(result);
  return result;
}
export async function getTurn(kb: string, turn: string, signal?: AbortSignal) {
  return verifiedReceipt(
    kb,
    await readWire(kb, turn, signal),
    undefined,
    turn,
    signal,
  );
}
export async function passage(
  b: Brief,
  label: string,
  center?: number,
  signal?: AbortSignal,
) {
  const data = unwrap(
    await api.GET(refPath, {
      params: {
        path: { kb_id: b.kb_id, turn_id: b.id, label },
        query: { center },
      },
      signal,
    }),
  );
  const proof = b.condition_passages;
  if (proof?.method === "value-locations-v1") {
    const group = proof.groups.find((g) =>
      g.references.some((r) => r.label === label),
    );
    if (group) {
      const rows = await researchParagraphs(data, originalHash);
      const selected = rows.filter((r) => r.selected);
      const ref = group.references.find((r) => r.label === label)!;
      if (
        data.reference.label !== label ||
        !samePosition(data.reference, ref) ||
        (center === undefined && !selected.length) ||
        selected.length > 1
      )
        throw new Error("reading_identity_invalid");
      for (const row of selected) {
        if (row.fragments.length !== group.references.length)
          throw new Error("reading_identity_invalid");
        for (const [i, block] of row.fragments.entries()) {
          const want = group.references[i];
          if (
            block.ordinal !== want.ordinal ||
            block.location !== want.location ||
            block.selected !== (label === want.label) ||
            block.notation?.length ||
            (await originalHash(block.text)) !== want.text_sha256
          )
            throw new Error("reading_identity_invalid");
        }
      }
    } else if (data.paragraphs?.length)
      throw new Error("reading_identity_invalid");
  } else if (data.paragraphs?.length)
    throw new Error("reading_identity_invalid");
  return data;
}
export type TextHit = Schemas["FindPage"]["hits"][number];
export type LiteralSearch = Schemas["FindRequest"];
export type SearchRequest =
  LiteralSearch | Schemas["FindTogether"] | Schemas["FindSection"];

export function canReadOpening(b: Brief) {
  const f = b.focus;
  return (
    f.target === "submissions" &&
    f.origin === "explicit" &&
    f.facets?.length === 1 &&
    f.facets[0].name === f.topic &&
    f.facets[0].alternatives.includes(f.topic) &&
    b.documents.length > 1 &&
    b.documents.some((d) => d.source.format === "DOCX")
  );
}
export type ReaderWindow = Schemas["ReadWindow"];

const findPath = "/v1/knowledge-bases/{kb_id}/readings/{turn_id}/find" as const;
const openPath =
  "/v1/knowledge-bases/{kb_id}/readings/{turn_id}/find/open" as const;

export async function originalHash(text: string) {
  const digest = await crypto.subtle.digest(
    "SHA-256",
    new TextEncoder().encode(text),
  );
  const hex = Array.from(new Uint8Array(digest), (n) =>
    n.toString(16).padStart(2, "0"),
  ).join("");
  return hex;
}

export function samePosition(left: Ref, right: Ref) {
  return (
    left.block_id === right.block_id &&
    left.version_id === right.version_id &&
    left.ordinal === right.ordinal &&
    left.text_sha256 === right.text_sha256 &&
    left.location === right.location &&
    left.section === right.section &&
    left.cell?.frame === right.cell?.frame &&
    left.cell?.row === right.cell?.row &&
    left.cell?.column === right.cell?.column &&
    left.evidence_ids.length === right.evidence_ids.length &&
    left.evidence_ids.length > 0 &&
    left.evidence_ids.every((v, i) => right.evidence_ids[i] === v)
  );
}

function continued(hit: TextHit, request: SearchRequest) {
  if (!("continuation" in hit)) return [];
  const rest = hit.continuation;
  if (
    !("query" in request) ||
    !Array.isArray(rest) ||
    rest.length < 1 ||
    rest.length > 5 ||
    "spans" in hit ||
    hit.source.cell ||
    rest.some(
      (p, i) =>
        p.version_id !== hit.location.version_id ||
        p.ordinal !== hit.location.ordinal + i + 1 ||
        p.start !== 0 ||
        !Number.isSafeInteger(p.end) ||
        p.end <= 0 ||
        !/^[a-f0-9]{64}$/.test(p.text_sha256),
    )
  )
    throw new Error("reading_identity_invalid");
  return rest;
}

function checkMarks(
  b: Brief,
  request: SearchRequest,
  hit: TextHit,
  chars?: string[],
) {
  if ("section_opening" in request) {
    const literal = (t: string) => t.replace(/[A-Z]/g, (a) => a.toLowerCase());
    const doc = b.documents.find(
      (d) => d.source.version_id === hit.location.version_id,
    );
    if (
      !canReadOpening(b) ||
      doc?.source.format !== "DOCX" ||
      (request.version_id && doc.source.version_id !== request.version_id) ||
      "spans" in hit ||
      hit.source.cell ||
      hit.before.trim() ||
      hit.after.trim() ||
      literal(hit.match) !== literal(b.focus.topic) ||
      (chars && literal(chars.join("").trim()) !== literal(b.focus.topic))
    ) {
      throw new Error("reading_identity_invalid");
    }
    return;
  }
  if (!("all_facets" in request)) {
    if ("spans" in hit) throw new Error("reading_identity_invalid");
    return;
  }
  const facets = b.focus.facets ?? [];
  if (
    b.focus.target !== "submissions" ||
    request.version_id !== hit.location.version_id ||
    !("spans" in hit) ||
    !Array.isArray(hit.spans) ||
    hit.spans.length !== facets.length ||
    facets.length < 2 ||
    hit.spans[0]?.start !== hit.location.start ||
    hit.spans[0]?.end !== hit.location.end
  )
    throw new Error("reading_identity_invalid");
  for (const [i, p] of hit.spans.entries()) {
    if (
      !Number.isSafeInteger(p.start) ||
      !Number.isSafeInteger(p.end) ||
      p.start < 0 ||
      p.end <= p.start ||
      hit.spans.slice(0, i).some((x) => x.start < p.end && x.end > p.start)
    )
      throw new Error("reading_identity_invalid");
    if (chars) {
      const fold = (v: string) => v.toLowerCase().replace(/\s+/gu, " ");
      const body = chars.slice(p.start, p.end).join("");
      if (
        p.end > chars.length ||
        !facets[i].alternatives.some((term) => fold(term.trim()) === fold(body))
      )
        throw new Error("reading_identity_invalid");
    }
  }
}

export function findOptions(b: Brief, params: SearchRequest) {
  return queryOptions({
    queryKey: ["reader", b.kb_id, b.id, "find", params],
    queryFn: ({ signal }) => findText(b, params, signal),
    retry: false,
    gcTime: 0,
    refetchOnWindowFocus: false,
  });
}

export async function findText(
  b: Brief,
  body: SearchRequest,
  signal?: AbortSignal,
) {
  const data = unwrap(
    await api.POST(findPath, {
      params: { path: { kb_id: b.kb_id, turn_id: b.id } },
      body,
      signal,
    }),
  );
  const pool = [...b.references, ...(b.excluded ?? [])];
  const shown = new Set(
    b.study_proof
      ? b.references.map((r) => r.label)
      : b.claims.flatMap((c) => c.quotes),
  );
  for (const d of b.documents)
    for (const p of d.points ?? [])
      if (p.proposal_heading) shown.add(p.proposal_heading.label);
  for (const d of b.documents)
    if (d.grid) {
      for (const k of [...d.grid.headers, ...d.grid.rows.flat()])
        if (k) shown.add(k);
    }
  const seen = new Set<string>();
  for (const hit of data.hits) {
    checkMarks(b, body, hit);
    const extra = continued(hit, body).reduce((n, p) => n + p.end, 0);
    const { location: l, source: r, label } = hit;
    const prior = pool.find(
      (v) => v.version_id === l.version_id && v.ordinal === l.ordinal,
    );
    if (
      !b.documents.some((d) => d.source.version_id === l.version_id) ||
      (body.version_id && l.version_id !== body.version_id) ||
      l.version_id !== r.version_id ||
      l.text_sha256 !== r.text_sha256 ||
      l.ordinal !== r.ordinal ||
      l.start < 0 ||
      l.end <= l.start ||
      Array.from(hit.match).length !== Math.min(l.end - l.start + extra, 120) ||
      (prior?.label ?? null) !== label ||
      (prior && !samePosition(r, prior)) ||
      hit.excerpted !== !!(label && shown.has(label)) ||
      (body.not_excerpted && hit.excerpted) ||
      seen.has(r.label) ||
      !r.evidence_ids.length ||
      r.label !==
        `F${b.request.version_ids.indexOf(l.version_id) + 1}-${l.ordinal + 1}`
    )
      throw new Error("reading_identity_invalid");
    seen.add(r.label);
  }
  return data;
}

export async function openText(
  b: Brief,
  request: SearchRequest,
  hit: TextHit,
  center?: number,
  signal?: AbortSignal,
) {
  checkMarks(b, request, hit);
  const tail = continued(hit, request);
  const { location } = hit;
  const body =
    "section_opening" in request
      ? { section_opening: true as const, location, center }
      : "all_facets" in request && "spans" in hit
        ? { location, center, spans: hit.spans }
        : "query" in request
          ? {
              query: request.query,
              match_case: request.match_case,
              ignore_spaces: request.ignore_spaces,
              ...(tail.length ? { continuation: tail } : {}),
              location,
              center,
            }
          : undefined;
  if (!body) throw new Error("reading_identity_invalid");
  const data = unwrap(
    await api.POST(openPath, {
      params: { path: { kb_id: b.kb_id, turn_id: b.id } },
      body,
      signal,
    }),
  );
  if (
    !samePosition(data.reference, hit.source) ||
    data.reference.label !== hit.source.label
  )
    throw new Error("reading_identity_invalid");
  const rows = data.blocks.filter((x) => x.selected);
  if (
    (rows.length !== 1 || rows[0].ordinal !== location.ordinal) &&
    (rows.length || center === undefined)
  )
    throw new Error("reading_identity_invalid");
  const pieces = [location, ...tail];
  const match: string[] = [];
  let complete = true;
  for (const [i, part] of pieces.entries()) {
    const found = data.blocks.filter((x) => x.ordinal === part.ordinal);
    if (!found.length && center !== undefined) {
      complete = false;
      continue;
    }
    if (found.length !== 1 || found[0].selected !== (i === 0))
      throw new Error("reading_identity_invalid");
    const t = found[0].text;
    const chars = Array.from(t);
    if (i === 0) checkMarks(b, request, hit, chars);
    if (
      (await originalHash(t)) !== part.text_sha256 ||
      part.end > chars.length ||
      (i === 0 &&
        chars.slice(Math.max(0, part.start - 34), part.start).join("") !==
          hit.before) ||
      (i + 1 < pieces.length
        ? part.end !== chars.length
        : chars.slice(part.end, part.end + 42).join("") !== hit.after)
    )
      throw new Error("reading_identity_invalid");
    match.push(...chars.slice(part.start, part.end));
  }
  await verifyParagraphs(data, hit, originalHash);
  if (complete && match.slice(0, 120).join("") !== hit.match)
    throw new Error("reading_identity_invalid");
  return data;
}

export function canCompareProposals(
  b: Brief,
  active: string[],
  versions: Version[],
) {
  return (
    b.focus.purpose !== "clarify" &&
    active.length >= 2 &&
    active.length === b.documents.length &&
    active.length === b.request.version_ids.length &&
    new Set(b.documents.map((d) => d.source.publisher?.trim().toLowerCase()))
      .size === active.length &&
    active.every((id, i) => {
      const d = b.documents[i].source;
      const v = versions.find((v) => v.id === id);
      return (
        id === d.version_id &&
        id === b.request.version_ids[i] &&
        !!v &&
        v.status === "READY" &&
        v.source_sha256 === d.source_sha256 &&
        d.kind === "VENDOR_CONTRIBUTION" &&
        !!d.publisher &&
        checkedKind(v) === d.kind &&
        displayInfo(v)?.publisher === d.publisher
      );
    }) &&
    headerIdentity({
      ...b.request,
      header_checks: headerChecks(active, versions).header_checks,
    }) === headerIdentity(b.request)
  );
}

export async function sharedTopics(b: Brief, signal: AbortSignal) {
  const data = unwrap(
    await api.GET("/v1/knowledge-bases/{kb_id}/readings/{turn_id}/topics", {
      params: { path: { kb_id: b.kb_id, turn_id: b.id } },
      signal,
    }),
  );
  const ids = b.request.version_ids;
  if (
    data.turn_id !== b.id ||
    data.version_ids.length !== ids.length ||
    data.version_ids.some(
      (id, i) => id !== ids[i] || id !== b.documents[i]?.source.version_id,
    ) ||
    new Set(data.rows.map((x) => x.question)).size !== data.rows.length ||
    data.rows.some(
      (r) =>
        r.counts.length !== ids.length ||
        r.counts.some((n) => !Number.isSafeInteger(n) || n < 0) ||
        r.counts.filter((n) => n > 0).length < 2 ||
        !r.terms.length ||
        r.terms.length > 2 ||
        r.terms.some(
          (t) =>
            !/^(?:[A-Z][A-Z0-9-]{0,23}[A-Z0-9]|\p{Script=Han}{1,96})$/u.test(t),
        ) ||
        r.question !== "各方对 " + r.terms.join(" ") + " 分别有什么建议？",
    )
  )
    throw new Error("reading_identity_invalid");
  return data.rows;
}

export function explain(err: unknown) {
  const details: Record<string, string> = {
    study_record_empty: "该记录缺少可核对文字，试试同表中的其他行或列。",
    study_table_unavailable: "所选原表无法核对，请检查版本和表号。",
    study_split_header: "表头和正文之间有合并单元格，请检查表头行数。",
    study_record_invalid: "表头与所选对象重合，请检查表头和比较方向。",
    study_shared_heading:
      "首列字段含横向合并，不能唯一确定。请按行选择或打开原件。",
    study_record_too_large: "这两组记录太长，无法完整核查。请选取较小的表格。",
    study_field_missing: "无法独立核对两个字段的名称，请检查表头和比较方向。",
    study_disabled: "本次未开启原表比较，已保存的结果仍可重开。",
    study_basis_disabled:
      "当前无法新增比较前提。请重新打开原表选择器，已保存的结果仍可重开。",
    study_scale_unclear:
      "原表的指标或单位无法安全配对。取消计算差值后可以继续看两组原文。",
    study_condition_missing: "所选前提已不在本次记录内，请回到原表重选。",
    reading_revision_one_key:
      "请在问题里只写一个本表首列的完整编号。请保留大小写和连接符。",
    reading_revision_keys:
      "这张表的首列不全是可辨认的编号。可以关闭追踪，直接按行名查原表。",
    reading_revision_incomplete:
      "前后记录没有成对，或引用的编号不在本表。请检查列的方向和原始文件。",
    reading_revision_cycle: "记录出现循环指向，无法确认先后。请回到原文核对。",
    reading_revision_capacity:
      "关联超过可核对范围，未截断展示。可在原表里分段查阅。",
    reading_revision_columns: "请重新确认前身、后继和状态各自的表头。",
    reading_revision_disabled: "当前服务未开启文件关系核对。仍可直接查阅原表。",
    reading_match_changed: "查找位置已变化，请重新查找并核对当前版本。",
    reading_match_not_found: "该段落不在本轮可查的原文中。请重新选择资料。",
    reading_reply_disabled:
      "当前服务未开启指定回答追问。可以回到最新一轮继续。",
    reading_reply_unavailable:
      "这条回答无法带入当前资料范围。请重新打开要追问的回答并核对版本。",
    reading_reply_cleared:
      "该回答的主题限定已在后续取消。此次未保存，请在最新一轮重新指定主题。",
    reading_reply_group_changed:
      "这组资料的确认已变更。此次未保存，请在最新一轮重新核对资料。",
    pdf_area_single_version:
      "请只选一份原页研究 PDF，单独提问。其他版本的内容不会带入。",
    pdf_area_disabled: "原页研究已关闭。你仍可从历史中打开已保存的原页。",
    pdf_area_original_only: "该版本只供核对原页，请单独选择它。",
    reading_stale_head:
      "本次提问未保存。另一个窗口先提交了新问题，请核对最新一轮。",
    reading_not_observed: "暂未查到本次保存记录，提交仍可能在处理中。",
    reading_delivery_unknown:
      "连接中断，无法确认这次是否已保存。请先核对保存结果。",
    reading_header_changed:
      "无法从当前版本核实分组。请清除分组，重新核对原文。",
    reading_headers_disabled: "此服务未开启原文分组。已保存的导读仍可查看。",
    reading_topic_scope: "请确认当前选择是至少两份署名不同的完整提案。",
    reading_topic_capacity: "提案中的可选条件过多，请缩小范围或直接查找原文。",
    reading_preview_busy: "正在核对所选资料，请稍后重试。",
    reading_scope_too_large: "选中的资料超过本机单次阅读容量。请减少资料数量。",
    reading_source_not_ready: "资料仍在处理，准备完成后再试。",
    reading_key_conflict: "此提交编号对应另一条请求。请先核对最近的阅读记录。",
    reading_not_found: "无法读取这条记录，可能不在当前资料库。",
    reading_version_changed: "来源版本已发生变化，请重新确认。",
    unauthorized: "登录已失效，请重新登录。",
    version_not_found: "当前工作区无法读取这个版本。",
    reading_identity_invalid: "原文或版本无法核实，未显示内容。",
    reading_received_unverified:
      "已收到本轮回执，但页面校验未通过，答案未显示。请先核对记录，无需重复提交。",
  };
  return (
    (err instanceof Error && details[err.message]) ||
    "读取未完成。请检查当前来源和本地服务。"
  );
}
export const kindName = (k: string | undefined) => {
  const kinds: Record<string, string> = {
    VENDOR_CONTRIBUTION: "署名提案",
    MEETING_RECORD: "会议报告",
    FORMAL_STANDARD: "正式标准",
    MEETING_CONCLUSION: "会议结论",
    RESEARCH_PROPOSAL: "研究提案",
  };
  return kinds[k || ""] || "文档";
};
export const categories: Record<Category, string> = {
  identity: "来源",
  decision: "共识条目",
  open: "仍待明确",
  unapproved: "未获批准",
  proposal: "提案",
  observation: "观察",
  finding: "结论",
  summary: "摘要",
  mention: "相关表述",
};
export const names = (version: Version) => {
  const meta = version.source_metadata;
  const prefix = meta?.version_label;
  const name = version.filename.replace(
    /\.(pdf|docx|xlsx|md|markdown|txt)$/i,
    "",
  );
  return (
    (prefix && name.startsWith(prefix)
      ? name.slice(prefix.length).replace(/^[·\s_-]+/, "")
      : name) || name
  );
};

type Choice = {
  label: string;
  detail: string;
  ids: string[];
  source: "registered" | "headings" | "history";
  seenHere: boolean;
};

// Keep the list stable during an individual check/uncheck. Reorder only
// on an accepted answer or an explicit batch choice, following A/B/... .
export function inReadingOrder(versions: Version[], accepted: string[] = []) {
  const rank = new Map(accepted.map((id, i) => [id, i]));
  if (rank.size < 2) return versions;
  return [...versions].sort(
    (a, b) => (rank.get(a.id) ?? rank.size) - (rank.get(b.id) ?? rank.size),
  );
}

// Keep registered sets apart from user-confirmed openings. None of this
// ordering implies which file supersedes the other.
export function readingSets(
  versions: Version[],
  trail: History[],
  thread?: string,
) {
  const ready = new Map(
    versions.filter((v) => v.status === "READY").map((v) => [v.id, v]),
  );
  const families = new Map<string, Version[]>();
  for (const v of ready.values()) {
    const kind = checkedKind(v);
    if (!kind || kind === "UNCLASSIFIED") continue;
    const key = (v.readingTag ? "header:" : "manifest:") + kind;
    const bucket = families.get(key) ?? [];
    bucket.push(v);
    families.set(key, bucket);
  }
  const sets: Choice[] = [];
  function add(rows: Version[], label: string, source: Choice["source"]) {
    const ids = rows.map((r) => r.id);
    if (ids.length < 2 || ids.length > 4 || new Set(ids).size !== ids.length)
      return;
    const prior = sets.find((x) => x.ids.join(",") === ids.join(","));
    if (prior) {
      if (source === "history") prior.seenHere = true;
      return;
    }
    const detail = rows
      .map(
        (v, i) =>
          String.fromCharCode(65 + i) + "  " + names(v) + " · v" + v.sequence,
      )
      .join("\n");
    sets.push({ label, ids, detail, source, seenHere: source === "history" });
  }
  for (const rows of families.values()) {
    const kind = checkedKind(rows[0])!;
    if (new Set(rows.map((v) => v.document_id)).size !== rows.length) continue;
    // Sort only for reproducible A/B labels. Chronology is never inferred.
    const sorted = rows.sort(
      (a, b) =>
        (displayInfo(a)?.version_label ?? "").localeCompare(
          displayInfo(b)?.version_label ?? "",
          "en",
          { numeric: true },
        ) || a.id.localeCompare(b.id),
    );
    add(sorted, kindName(kind), rows[0].readingTag ? "headings" : "registered");
  }
  if (thread)
    for (const entry of trail) {
      const ids = entry.version_ids;
      if (
        !ids ||
        ids.length < 2 ||
        ids.length !== entry.source_count ||
        entry.thread_id !== thread ||
        !ids.every((id) => ready.has(id))
      )
        continue;
      const rows = ids.map((id) => ready.get(id)!);
      add(rows, entry.question, "history");
    }
  return sets;
}

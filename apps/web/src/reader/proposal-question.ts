import { checkedKind, displayInfo, headerIdentity } from "./reading-headings";
import type { Brief, Point, ReadRequest, Result, Version } from "./service";

export type Suggestion = {
  label: string;
  location: string;
  publisher: string;
  document: string;
  version: string;
  quote: string;
  note?: string;
};

export type PendingQuestion = {
  item: Suggestion;
  linkedHere?: boolean;
  turn: string;
  head: string;
  source: Brief;
  question: string;
};

// The leading quotation, not a byline, heading or qualifying clause. This
// controls discoverability only. The server rechecks the source on commit.
function selectable(point: Point) {
  return (
    point.category === "proposal" &&
    !point.rationale &&
    !point.record_role &&
    !point.marker &&
    !point.proposal_heading &&
    !point.local_heading &&
    !point.chapter &&
    !point.qualifications.includes("清单未完整解析")
  );
}

export function allReasons(b: Brief) {
  return (
    (b.focus.target == null || b.focus.target === "submissions") &&
    b.documents.length > 0 &&
    b.documents.every(({ source, points }) => {
      const proposals = points.filter((p) => p.category === "proposal");
      return (
        source.kind === "VENDOR_CONTRIBUTION" &&
        !!source.publisher &&
        proposals.length > 0 &&
        proposals.every(selectable)
      );
    })
  );
}

// A clarification has no evidence of its own. Only the user-selected or
// directly preceding answer can be opened, never a matching label elsewhere.
export function proposalSource(b: Brief) {
  if (b.focus.purpose !== "clarify") return b.id;
  if (
    b.choice?.state !== "unclear" ||
    b.documents.length ||
    b.references.length
  )
    return;
  return b.request.reply_to ?? b.request.expected_head ?? undefined;
}

export function sameSelection(a: ReadRequest, b: ReadRequest) {
  return (
    a.version_ids.length === b.version_ids.length &&
    a.version_ids.every((v, i) => v === b.version_ids[i]) &&
    headerIdentity(a) === headerIdentity(b)
  );
}

export function choicesFor(view: Brief, original: Result, versions: Version[]) {
  const b = original.reading;
  if (
    proposalSource(view) !== b.id ||
    b.thread_id !== view.thread_id ||
    b.kb_id !== view.kb_id ||
    !sameSelection(b.request, view.request) ||
    b.focus.purpose === "clarify" ||
    b.focus.origin === "cleared" ||
    (b.focus.target != null && b.focus.target !== "submissions")
  )
    return [];
  const refs = new Map(b.references.map((r) => [r.label, r]));
  const quotes = new Map(original.excerpts.map((e) => [e.label, e.text]));
  const result: Suggestion[] = [];
  const seen = new Set<string>();
  for (const { source, points } of b.documents) {
    const { publisher, version_id: version } = source;
    if (source.kind !== "VENDOR_CONTRIBUTION" || !publisher) continue;
    const file = versions.find((v) => v.id === version);
    if (
      !file ||
      file.status !== "READY" ||
      !b.request.version_ids.includes(version) ||
      file.source_sha256 !== source.source_sha256 ||
      file.sequence !== source.sequence ||
      checkedKind(file) !== source.kind ||
      displayInfo(file)?.publisher !== publisher
    )
      return [];
    for (const p of points) {
      if (!selectable(p)) continue;
      const labels = p.labels.slice(-1 - p.continuation.length);
      const label = labels[0];
      const ref = refs.get(label);
      if (
        !ref ||
        !/^E[1-9]\d{0,3}$/.test(label) ||
        seen.has(label) ||
        labels.length !== p.continuation.length + 1 ||
        p.continuation.some((c, i) => labels[i + 1] !== c) ||
        labels.some(
          (l) => refs.get(l)?.version_id !== version || !quotes.get(l)?.trim(),
        )
      )
        return [];
      seen.add(label);
      result.push({
        label,
        publisher,
        version,
        document:
          (source.version_label || source.filename) + " · v" + source.sequence,
        location: ref.location,
        quote: labels.map((l) => quotes.get(l)).join("\n"),
        note: p.note?.text,
      });
    }
  }
  return result;
}

export function pinQuestion(
  view: Brief,
  source: Brief,
  head: string,
  item: Suggestion,
): PendingQuestion {
  return {
    item,
    turn: view.id,
    head,
    source,
    question: item.label + " 这条建议是出于什么考虑？",
  };
}

export function stillBound(
  pick: PendingQuestion,
  current: Brief,
  request: ReadRequest,
) {
  return (
    pick.turn === current.id &&
    current.kb_id === pick.source.kb_id &&
    current.thread_id === pick.source.thread_id &&
    request.thread_id === current.thread_id &&
    proposalSource(current) === pick.source.id &&
    pick.head === request.expected_head &&
    pick.source.id === (request.reply_to ?? request.expected_head) &&
    request.question === pick.question &&
    sameSelection(pick.source.request, request)
  );
}

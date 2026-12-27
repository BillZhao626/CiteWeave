import { api, unwrap } from "../api";
import type { components } from "../generated/api";
import {
  originalHash,
  samePosition,
  type Brief,
  type Result,
  type Source,
} from "./service";

export type ProposalLine = components["schemas"]["ProposalLine"];
export type ProposalPage = components["schemas"]["ProposalPage"];

export function proposalCounts(b: Brief, doc: Source) {
  const leads = doc.points
    .filter((p) => !p.proposal_heading)
    .map((p) => p.labels[p.labels.length - p.continuation.length - 1]);
  const inAnswer = leads.filter((l) =>
    b.claims.some((c) => c.labels.includes(l)),
  ).length;
  return {
    answer: inAnswer,
    excerpt: leads.length - inAnswer,
    more: doc.source.matched - leads.length,
  };
}

export function proposalUse(b: Brief, line: ProposalLine) {
  if (!line.label) return "补充 · 未引用";
  return b.claims.some((c) => c.labels.includes(line.label!))
    ? "短答引用"
    : "已摘录";
}

function check(ok: unknown): asserts ok {
  if (!ok) throw new Error("reading_identity_invalid");
}

export async function proposalPage(
  result: Result,
  doc: Source,
  offset: number,
  signal?: AbortSignal,
) {
  const b = result.reading;
  const version_id = doc.source.version_id;
  const index = b.request.version_ids.indexOf(version_id);
  check(
    index >= 0 && b.focus.target === "submissions" && b.documents.includes(doc),
  );
  const page = unwrap(
    await api.GET(
      "/v1/knowledge-bases/{kb_id}/readings/{turn_id}/proposals/{version_id}",
      {
        params: {
          path: { kb_id: b.kb_id, turn_id: b.id, version_id },
          query: { offset },
        },
        signal,
      },
    ),
  );
  const end = offset + page.groups.length;
  check(
    page.turn_id === b.id &&
      page.version_id === version_id &&
      page.total === doc.source.matched &&
      page.offset === offset &&
      end <= page.total &&
      (page.groups.length > 0 || page.total === 0) &&
      (page.next_offset ?? null) === (end < page.total ? end : null) &&
      (offset
        ? page.previous_offset != null &&
          page.previous_offset >= 0 &&
          page.previous_offset < offset
        : page.previous_offset == null),
  );
  const positions = new Map(
    b.references
      .filter((r) => r.version_id === version_id)
      .map((r) => [r.ordinal, r]),
  );
  const original = new Map(result.excerpts.map((row) => [row.label, row.text]));
  let last = -1;
  for (const group of page.groups) {
    check(group.lines.length > 0);
    const first = group.lines[0];
    if (group.aid) {
      const aid = group.aid;
      check(
        aid.version_id === version_id &&
          aid.ordinals.length === group.lines.length &&
          aid.ordinals.every(
            (ordinal, j) => ordinal === group.lines[j].source.ordinal,
          ) &&
          aid.text.trim(),
      );
    }
    if (first.label) {
      const point = doc.points.find(
        (p) =>
          p.labels[p.labels.length - p.continuation.length - 1] === first.label,
      );
      check(
        point &&
          point.continuation.length === group.lines.length - 1 &&
          point.marker?.sha256 === group.marker?.sha256 &&
          point.continuation.every(
            (label, i) => group.lines[i + 1].label === label,
          ),
      );
    }
    for (const line of group.lines) {
      const ref = line.source;
      const old = positions.get(ref.ordinal);
      check(
        ref.version_id === version_id &&
          Number.isSafeInteger(ref.ordinal) &&
          ref.ordinal > last &&
          ref.label === "F" + (index + 1) + "-" + (ref.ordinal + 1) &&
          ref.evidence_ids.length > 0 &&
          (line.label ?? null) === (old?.label ?? null) &&
          (!old ||
            (samePosition(old, ref) &&
              original.get(old.label) === line.text)) &&
          line.text.trim() &&
          (await originalHash(line.text)) === ref.text_sha256,
      );
      last = ref.ordinal;
    }
  }
  return page;
}

export async function openProposal(
  b: Brief,
  line: ProposalLine,
  center?: number,
  signal?: AbortSignal,
) {
  const { version_id, ordinal } = line.source;
  const view = unwrap(
    await api.GET(
      "/v1/knowledge-bases/{kb_id}/readings/{turn_id}/proposals/{version_id}/{ordinal}",
      {
        params: {
          path: { kb_id: b.kb_id, turn_id: b.id, version_id, ordinal },
          query: { center },
        },
        signal,
      },
    ),
  );
  check(
    samePosition(view.reference, line.source) &&
      view.reference.label === line.source.label,
  );
  const rows = view.blocks.filter((x) => x.selected);
  if (rows.length === 0 && center !== undefined) {
    check(!view.blocks.some((x) => x.ordinal === ordinal));
    return view;
  }
  check(
    rows.length === 1 &&
      rows[0].ordinal === ordinal &&
      rows[0].location === line.source.location &&
      rows[0].text === line.text &&
      (await originalHash(rows[0].text)) === line.source.text_sha256,
  );
  return view;
}

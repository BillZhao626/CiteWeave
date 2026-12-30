import { api, unwrap } from "../api";
import type { components } from "../generated/api";
import type { Reading } from "./evolution-data";
import { paragraph, type Quote } from "./research-data";
import { originalHash, samePosition } from "./service";

type Sample = components["schemas"]["BodySkim"];
export type SkimRow = Sample["rows"][number];

export function inContext(row: SkimRow, rows: Quote[][]) {
  return rows.some(
    (v) =>
      v.length === row.pieces.length &&
      v.every((item, i) => {
        const expected = row.pieces[i];
        return (
          samePosition(expected.ref, item.ref) &&
          expected.text === item.text &&
          JSON.stringify(expected.notation ?? []) ===
            JSON.stringify(item.notation ?? [])
        );
      }),
  );
}

export async function checkSkim(r: Reading, s: Sample) {
  const source = r.documents[0]?.source;
  if (
    !source ||
    source.format !== "DOCX" ||
    r.documents.length !== 1 ||
    r.request.version_ids.length !== 1 ||
    r.request.version_ids[0] !== source.version_id ||
    s.reading_id !== r.id ||
    s.kb_id !== r.kb_id ||
    s.version.format !== source.format ||
    s.version.version_id !== source.version_id ||
    s.version.source_sha256 !== source.source_sha256 ||
    s.version.canonical_sha256 !== source.canonical_sha256 ||
    s.version.sequence !== source.sequence ||
    s.version.filename !== source.filename ||
    !Number.isSafeInteger(s.page_size) ||
    s.page_size < 1 ||
    s.omitted < 0 ||
    s.paragraphs < s.rows.length ||
    s.rows.length > 6 ||
    s.rows.length > 2 * s.sections
  )
    throw Error("research_scope_changed");
  let last = -1,
    previous = -1;
  const seen = new Set<string>();
  for (const row of s.rows) {
    const group = row.pieces;
    const ref = group[0]?.ref;
    if (
      !ref ||
      !Number.isSafeInteger(row.entry) ||
      row.entry < 0 ||
      row.entry >= s.paragraphs ||
      row.entry < previous ||
      row.offset !== Math.floor(row.entry / s.page_size) * s.page_size ||
      ref.ordinal <= last ||
      seen.has(ref.location) ||
      (group.length > 1 && !paragraph(group)) ||
      (group.length === 1 &&
        !/^word\/document\.xml:\/document\/body\/p\[[1-9]\d*\]$/u.test(
          ref.block_id,
        ))
    )
      throw Error("research_index_changed");
    last = group[group.length - 1].ref.ordinal;
    previous = row.entry;
    seen.add(ref.location);
    for (const piece of group) {
      const x = piece.ref;
      if (
        x.version_id !== source.version_id ||
        x.cell ||
        !x.evidence_ids.length ||
        !piece.text.trim() ||
        (await originalHash(piece.text)) !== x.text_sha256
      )
        throw Error("topic_excerpt_position_invalid");
    }
  }
  return s;
}

export async function fetchSkim(r: Reading, signal: AbortSignal) {
  const data = unwrap(
    await api.GET(
      "/v1/knowledge-bases/{kb_id}/readings/{turn_id}/research/skim",
      {
        params: {
          path: { kb_id: r.kb_id, turn_id: r.id },
          query: { version_id: r.request.version_ids[0] },
        },
        cache: "no-store",
        signal,
      },
    ),
  );
  return checkSkim(r, data);
}

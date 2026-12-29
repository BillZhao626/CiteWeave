import { api, unwrap } from "../api";
import type { components } from "../generated/api";
import type { Reading } from "./evolution-data";
import { checkPassage } from "./research-data";

type Directory = components["schemas"]["BodyIndex"];
export type SectionEntry = components["schemas"]["BodyEntry"];
export type Cursor = { offset: number; opened: number | null };

export function sectionLabel(entry: SectionEntry) {
  const range =
    entry.first === entry.last ? entry.first : entry.first + " – " + entry.last;
  return (
    entry.heading ||
    (entry.continuation ? "未分节正文" : "无标题正文") + " · " + range
  );
}

// A directory caption is never displayed as a verified quote. Only expose
// passages once the request, source version and each original have been bound.
export async function checkSections(
  r: Reading,
  cursor: Cursor,
  data: Directory,
) {
  const src = r.documents[0]?.source;
  const first = data.entries[0];
  if (
    !src ||
    src.format !== "DOCX" ||
    r.documents.length !== 1 ||
    r.request.version_ids.length !== 1 ||
    r.request.version_ids[0] !== src.version_id ||
    data.reading_id !== r.id ||
    data.kb_id !== r.kb_id ||
    data.version.version_id !== src.version_id ||
    data.version.format !== src.format ||
    data.version.source_sha256 !== src.source_sha256 ||
    data.version.canonical_sha256 !== src.canonical_sha256 ||
    data.version.sequence !== src.sequence ||
    data.version.filename !== src.filename ||
    data.offset !== cursor.offset ||
    data.opened !== cursor.opened ||
    data.total < data.offset + data.entries.length ||
    !!data.total !== !!first ||
    data.entries.some(
      (e, i) => e.index !== cursor.offset + i || e.paragraphs < 1,
    )
  )
    throw Error("research_scope_changed");
  const entry = data.entries.find((e) => e.index === cursor.opened);
  if (
    (cursor.opened !== null) !== !!entry ||
    !!entry !== !!data.excerpts.length
  )
    throw Error("research_index_changed");
  const groups = await Promise.all(
    data.excerpts.map(async (x) => {
      if (x.material.question !== r.request.question)
        throw Error("research_question_changed");
      return checkPassage(x, src, r.kb_id, r.id);
    }),
  );
  const rows = groups.flatMap((g) => g.rows);
  if (
    entry &&
    (rows.length !== entry.paragraphs ||
      rows[0][0].ref.location !== entry.first ||
      rows.at(-1)?.[0].ref.location !== entry.last ||
      groups.some((g, i) => i > 0 && g.span.first <= groups[i - 1].span.last) ||
      rows.some(
        (row, i) =>
          i > 0 && row[0].ref.location === rows[i - 1][0].ref.location,
      ))
  )
    throw Error("research_index_changed");
  return { data, entry, groups };
}

export async function fetchSections(
  r: Reading,
  cursor: Cursor,
  signal: AbortSignal,
) {
  const { offset, opened } = cursor;
  const data = unwrap(
    await api.GET(
      "/v1/knowledge-bases/{kb_id}/readings/{turn_id}/research/sections",
      {
        params: {
          path: { kb_id: r.kb_id, turn_id: r.id },
          query: {
            version_id: r.request.version_ids[0],
            offset,
            ...(opened !== null && { opened }),
          },
        },
        cache: "no-store",
        signal,
      },
    ),
  );
  return checkSections(r, cursor, data);
}

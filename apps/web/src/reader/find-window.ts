import type { ReaderWindow, TextHit } from "./service";

function invalid(): never {
  throw new Error("reading_identity_invalid");
}

// Keep saved and wire coordinates physical. Merge only the presentation
// (including Copy) and translate highlight offsets in Unicode code points.
export function visibleParagraphs(page: ReaderWindow, hit?: TextHit | null) {
  return projectParagraphs(page, hit);
}

function projectParagraphs(
  page: ReaderWindow,
  hit: TextHit | null | undefined,
) {
  const parts = hit
    ? [hit.location, ...("continuation" in hit ? hit.continuation : [])]
    : [];
  const spans = page.paragraphs ?? [];
  const blocks = page.blocks;
  const display = [];
  let group = 0;
  for (let i = 0; i < blocks.length;) {
    const start = blocks[i];
    const proof =
      spans[group]?.first === start.ordinal ? spans[group++] : undefined;
    const width = proof?.count ?? 1;
    if (
      proof &&
      (hit === undefined ||
        (hit && "spans" in hit) ||
        !Number.isInteger(width) ||
        width < 2 ||
        width > 6 ||
        i + width > blocks.length)
    )
      invalid();
    const rows = blocks.slice(i, i + width);
    const text = rows.map((row) => row.text).join("");
    const selected = rows.some((row) => row.selected);
    const ranges: { start: number; end: number }[] = [];
    let offset = 0;
    for (const [j, row] of rows.entries()) {
      if (
        proof &&
        (row.ordinal !== start.ordinal + j ||
          row.location !== start.location ||
          row.cell ||
          row.heading ||
          !!row.notation?.length ||
          !row.text.trim())
      )
        invalid();
      const coordinates = parts.find((p) => p.ordinal === row.ordinal);
      if (coordinates)
        ranges.push({
          start: offset + coordinates.start,
          end: offset + coordinates.end,
        });
      offset += Array.from(row.text).length;
    }
    if (proof && selected && ranges.length !== parts.length) invalid();
    display.push({
      ...start,
      fragments: rows,
      selected,
      text,
      proof,
      marks: selected && hit && "spans" in hit ? hit.spans : ranges,
    });
    i += width;
  }
  if (group !== spans.length) invalid();
  return display;
}

export async function verifyParagraphs(
  page: ReaderWindow,
  hit: TextHit,
  hash: (text: string) => Promise<string>,
) {
  const print = visibleParagraphs(page, hit);
  for (const row of print) {
    if (row.proof && (await hash(row.text)) !== row.proof.text_sha256)
      invalid();
    if (row.selected && "continuation" in hit && !row.proof) invalid();
  }
}

// A research bookmark selects one physical piece, not a text search match.
// Verify the complete paragraph, then highlight only that exact stored piece.
export async function researchParagraphs(
  page: ReaderWindow,
  hash: (text: string) => Promise<string>,
) {
  const rows = projectParagraphs(page, null);
  for (const row of rows) {
    if (row.proof && (await hash(row.text)) !== row.proof.text_sha256)
      invalid();
  }
  return rows;
}

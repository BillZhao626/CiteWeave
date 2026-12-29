import type { components } from "../generated/api";

type Quote = components["schemas"]["Original"];
// Paragraph membership comes from the service's complete_run checks.
// Independently reject separated physical parents, coordinates or versions on display.
export function paragraph(items: Quote[]) {
  if (items.length < 2 || items.length > 6) return;
  const head = items[0].ref;
  let parent = "",
    end = 0,
    text = "";
  for (const [i, { ref, text: t, notation }] of items.entries()) {
    const parts = /^(.+)#representation\[(\d+):(\d+)\]$/u.exec(ref.block_id);
    if (
      ref.cell ||
      !!notation?.length ||
      ref.section !== head.section ||
      !parts ||
      ref.version_id !== head.version_id ||
      ref.location !== head.location ||
      ref.ordinal !== head.ordinal + i ||
      (i && parts[1] !== parent) ||
      Number(parts[2]) !== end ||
      Number(parts[3]) !== end + Array.from(t).length ||
      !t.trim()
    )
      return;
    parent = parts[1];
    end = Number(parts[3]);
    text += t;
  }
  return text;
}

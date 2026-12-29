import type { Brief, ReadRequest, Result } from "./service";

// Missing fields in a historical request should behave just like the original bytes.
export function revisionIdentity(r: ReadRequest) {
  const c = r.revision_columns;
  return c
    ? JSON.stringify([
        c.frame,
        c.kind,
        c.previous,
        c.following,
        c.status ?? null,
      ])
    : "";
}

function invalid(): never {
  throw new Error("reading_identity_invalid");
}

export function checkRevision(result: Result) {
  const b: Brief = result.reading;
  const opt = b.request.revision_columns;
  const proof = b.revision_proof;
  if (!opt && !proof) return;
  const grid = b.documents[0]?.grid;
  if (
    !grid ||
    !opt ||
    !proof ||
    b.documents.length !== 1 ||
    b.focus.target !== "table" ||
    b.request.version_ids.length !== 1 ||
    b.request.reply_to ||
    b.request.version_ids[0] !== b.documents[0].source.version_id ||
    b.choice ||
    !["revision", "replacement"].includes(opt.kind)
  )
    invalid();
  const cells = new Map(b.references.map((r) => [r.label, r.cell]));
  const texts = new Map(result.excerpts.map((x) => [x.label, x.text]));
  const headers = grid.headers.map((label) => cells.get(label)?.column);
  const position = (column: number) => {
    const i = headers.indexOf(column);
    if (i < 1) invalid();
    return i;
  };
  const older = position(opt.previous),
    newer = position(opt.following);
  if (opt.status != null) position(opt.status);
  if (
    new Set([opt.previous, opt.following, opt.status]).size !== 3 ||
    grid.headers.some((h) => cells.get(h)?.frame !== opt.frame) ||
    texts.get(proof.selected) !== b.focus.topic
  )
    invalid();
  const byId = new Map(grid.rows.map((row) => [row[0], row]));
  if (!byId.has(proof.selected) || byId.size !== grid.rows.length) invalid();
  const contains = (label: string, id: string) => {
    const value = texts.get(id);
    return (
      !!value &&
      texts
        .get(label)
        ?.trim()
        .split(/[\s,;，；]+/u)
        .includes(value)
    );
  };
  const ids = new Set([proof.selected]);
  for (const s of proof.steps) {
    if (
      s.earlier === s.later ||
      byId.get(s.earlier)?.[newer] !== s.forward ||
      byId.get(s.later)?.[older] !== s.backward ||
      !contains(s.forward, s.later) ||
      !contains(s.backward, s.earlier)
    )
      invalid();
    ids.add(s.earlier);
    ids.add(s.later);
  }
  if (ids.size !== grid.rows.length) invalid();
  for (const k of proof.unverified ?? []) {
    if (!grid.rows.some((row) => row[older] === k || row[newer] === k))
      invalid();
  }
}

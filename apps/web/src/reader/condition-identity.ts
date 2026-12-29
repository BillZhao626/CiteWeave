import type { Result } from "./service";

function invalid(): never {
  throw new Error("reading_identity_invalid");
}

// The normal answer and its old label vector are immutable. The comparison
// binds a separate ordered vector, including subscript/superscript identity.
export async function checkConditionLines(
  result: Result,
  hash: (text: string) => Promise<string>,
) {
  const { reading: b, condition_lines: lines = [] } = result;
  const proof = b.condition_passages;
  if (!proof) {
    if (lines.length) invalid();
    return;
  }
  const versions = b.documents.map((d) => d.source.version_id);
  if (
    (proof.method !== "quantity-context-v1" &&
      proof.method !== "quantity-context-v2") ||
    !proof.expression ||
    !b.request.question.includes(proof.expression) ||
    !proof.groups.length ||
    !lines.length ||
    lines.length > 72 ||
    b.choice ||
    versions.length !== b.request.version_ids.length ||
    versions.some((v, i) => v !== b.request.version_ids[i]) ||
    b.documents.some(
      (d) => d.source.format !== "DOCX" || d.source.kind !== "UNCLASSIFIED",
    )
  )
    invalid();
  const prior = new Map<string, number>();
  const references = proof.groups.flatMap((g) => g.references);
  if (references.length !== lines.length) invalid();
  const labels = new Set(
    [...b.references, ...(b.excluded ?? [])].map((r) => r.label),
  );
  const groups = proof.groups.map(({ anchor, references: refs }) => {
    const first = refs[0];
    if (
      !first ||
      refs.length > 18 ||
      !versions.includes(first.version_id) ||
      first.ordinal <= (prior.get(first.version_id) ?? -1) ||
      !Number.isInteger(anchor) ||
      anchor < first.ordinal ||
      anchor >= first.ordinal + refs.length
    )
      invalid();
    prior.set(first.version_id, first.ordinal + refs.length - 1);
    return [
      anchor,
      refs.map((r, i) => {
        if (
          r.cell ||
          !r.evidence_ids.length ||
          r.version_id !== first.version_id ||
          r.ordinal !== first.ordinal + i
        )
          invalid();
        return [
          r.label,
          r.version_id,
          r.ordinal,
          r.block_id,
          r.location,
          r.section,
          r.evidence_ids,
          r.text_sha256,
        ];
      }),
    ];
  });
  const parts = await Promise.all(
    lines.map(async (line, i) => {
      const ref = references[i];
      if (
        line.label !== "Q" + (i + 1) ||
        line.label !== ref.label ||
        labels.has(line.label) ||
        typeof line.text !== "string" ||
        (await hash(line.text)) !== ref.text_sha256
      )
        invalid();
      return [
        line.label,
        (line.notation ?? []).map((p) => {
          if (!["text", "symbol", "sub", "sup"].includes(p.kind) || !p.value)
            invalid();
          return [p.kind, p.value];
        }),
      ];
    }),
  );
  const identity =
    proof.method === "quantity-context-v2"
      ? [
          proof.method,
          b.request.question,
          versions,
          b.focus.topic,
          b.focus.terms,
        ]
      : [];
  if (
    (await hash(
      JSON.stringify([...identity, proof.expression, groups, parts]),
    )) !== proof.view_sha256
  )
    invalid();
}

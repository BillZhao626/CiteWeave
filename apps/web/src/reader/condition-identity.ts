import type { Result } from "./service";
import { paragraph } from "./source-paragraph";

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
  const values = proof.method === "value-locations-v1";
  const review = proof.review;
  if ((proof.method === "pending-context-v1") !== !!review) invalid();
  if (
    review &&
    (!review.parent ||
      review.parent !== (b.request.reply_to ?? b.request.expected_head) ||
      !/^[0-9a-f]{64}$/.test(review.parent_sha256) ||
      proof.projection_stamp != null ||
      b.focus.turn_id !== review.parent ||
      b.focus.origin !== "continued" ||
      b.focus.purpose !== "status" ||
      b.focus.category !== "open" ||
      b.focus.target ||
      b.references.length ||
      b.claims.length ||
      b.excluded?.length ||
      !Array.isArray(review.signals) ||
      review.signals.length > lines.length)
  )
    invalid();
  if (
    values
      ? versions.length !== 1 ||
        b.request.expected_head ||
        b.request.reply_to ||
        proof.projection_stamp != null ||
        lines.length > 18 ||
        !Number.isInteger(proof.matched_paragraphs) ||
        proof.matched_paragraphs! < proof.groups.length ||
        proof.matched_paragraphs! > 100000
      : proof.matched_paragraphs != null
  )
    invalid();
  if (
    (proof.method !== "quantity-context-v1" &&
      proof.method !== "quantity-context-v2" &&
      !values &&
      !review) ||
    !proof.expression ||
    (!review && !b.request.question.includes(proof.expression)) ||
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
  let offset = 0;
  let width = 0;
  const groups = proof.groups.map(
    ({ anchor, references: refs, match_span: span }) => {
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
      if (values) {
        if (
          anchor !== first.ordinal ||
          !span ||
          span.length !== 2 ||
          !span.every(Number.isInteger) ||
          span[0] < 0 ||
          span[1] <= span[0]
        )
          invalid();
        const items = refs.map((ref, i) => ({ ...lines[offset + i], ref }));
        if (items.some((item) => item.notation?.length)) invalid();
        const whole =
          refs.length === 1 && !first.block_id.includes("#representation[")
            ? items[0].text
            : paragraph(items);
        if (!whole || span[1] > Array.from(whole).length) invalid();
        width += Array.from(whole).length;
        if (width > 5400) invalid();
      } else if (span != null) invalid();
      offset += refs.length;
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
    },
  );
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
  if (review) {
    let offset = 0;
    for (const s of review.signals) {
      if (
        ![
          "consensus-gap",
          "confirmation",
          "open",
          "conditional",
          "option",
          "support",
        ].includes(s.kind)
      )
        invalid();
      while (offset < lines.length && lines[offset].label !== s.label) offset++;
      if (offset++ >= lines.length) invalid();
    }
  }
  const identity =
    proof.method !== "quantity-context-v1"
      ? [
          proof.method,
          b.request.question,
          versions,
          b.focus.topic,
          b.focus.terms,
          ...(review
            ? [
                review.parent,
                review.parent_sha256,
                review.signals.map((s) => [s.label, s.kind]),
              ]
            : []),
          ...(values
            ? [proof.matched_paragraphs, proof.groups.map((g) => g.match_span)]
            : []),
        ]
      : [];
  if (
    (await hash(
      JSON.stringify([...identity, proof.expression, groups, parts]),
    )) !== proof.view_sha256
  )
    invalid();
}

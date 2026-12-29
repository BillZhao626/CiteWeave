import type { components } from "../generated/api";
import type { ReadRequest, Result } from "./service";

type Value = components["schemas"]["StudyValue"];
type Place = components["schemas"]["StudyRecord"];

export function studyIdentity(r: ReadRequest) {
  const c = r.study;
  const side = (s: Place) => [
    s.version_id,
    s.table,
    s.headers,
    s.axis,
    s.position,
  ];
  return c
    ? JSON.stringify([
        side(c.subject),
        side(c.baseline),
        c.measures ?? [],
        c.relative ?? false,
        c.context ?? null,
        ...(c.basis ? [c.basis.method, c.basis.conditions] : []),
        ...(c.aligned ? [c.aligned] : []),
      ])
    : "";
}

function invalid(): never {
  throw new Error("reading_identity_invalid");
}

// Match the returned signed difference without binary floating-point rounding.
// The server owns physical alignment, scale eligibility and all calculations.
function confirmedChange(
  a: string,
  b: string,
  heading: string,
  change: string,
) {
  const unit =
    /^(?:[^()[\]（）%％\n\r]+)(?:\(([^()]+)\)|（([^（）]+)）|\[([^\]]+)\])$/u.exec(
      heading,
    );
  if (!unit) invalid();
  const suffix = unit[1] || unit[2] || unit[3];
  const scale = 1_000_000_000n;
  const fixed = (n: string) => {
    if (!/^[+-]?[0-9]{1,12}(?:\.[0-9]{1,9})?$/.test(n)) invalid();
    const [whole, part = ""] = n.replace(/^[+-]/, "").split(".");
    return (
      (BigInt(whole) * scale + BigInt(part.padEnd(9, "0"))) *
      (n.startsWith("-") ? -1n : 1n)
    );
  };
  const d = fixed(a) - fixed(b);
  const magnitude = (d < 0n ? -d : d).toString().padStart(10, "0");
  const decimal = magnitude.slice(-9).replace(/0+$/, "");
  const expected =
    (d === 0n ? "" : d < 0n ? "-" : "+") +
    magnitude.slice(0, -9) +
    (decimal ? "." + decimal : "") +
    " " +
    (suffix === "%" ? "个百分点" : suffix);
  if (change !== expected) invalid();
}

// Match both sides and all literal spans before painting. The native layout
// and Decimal operations are verified against the original on the server.
export function checkStudy(result: Result) {
  const r = result.reading;
  const choice = r.request.study,
    proof = r.study_proof;
  if (!choice && !proof) return;
  if (
    !choice ||
    !proof ||
    proof.method !==
      (choice.aligned
        ? "word-records-v3"
        : choice.basis
          ? "word-records-v2"
          : "word-records-v1") ||
    (choice.basis &&
      (!["basis-v1", "basis-v2"].includes(choice.basis.method) ||
        !Array.isArray(choice.basis.conditions) ||
        choice.basis.conditions.length > 8 ||
        choice.basis.conditions.some(
          (v, i, z) =>
            !Number.isInteger(v) ||
            v <= (z[i - 1] ?? 0) ||
            v > 128 ||
            choice.measures.includes(v),
        ))) ||
    !proof.rows.length ||
    r.focus.target !== "table" ||
    r.focus.purpose !== "compare" ||
    r.focus.origin !== "explicit" ||
    r.choice ||
    r.guide_revision ||
    r.request.reply_to ||
    r.request.header_checks?.length ||
    r.revision_proof ||
    r.claims.length ||
    r.documents.some(
      (d) => d.grid || d.points.length || d.source.format !== "DOCX",
    )
  )
    invalid();
  const refs = new Map(r.references.map((x) => [x.label, x]));
  const text = new Map(result.excerpts.map((x) => [x.label, x.text.trim()]));
  const seen = new Set<string>();
  const versions = new Set([
    choice.subject.version_id,
    choice.baseline.version_id,
  ]);
  const same =
    versions.size === 1 && choice.subject.table === choice.baseline.table;
  if (
    versions.size !== r.request.version_ids.length ||
    r.request.version_ids.some((v) => !versions.has(v)) ||
    (!same && choice.measures.length && !choice.aligned) ||
    (choice.aligned != null &&
      (choice.aligned !== "matched-v1" ||
        same ||
        choice.basis?.method !== "basis-v2" ||
        choice.relative ||
        !choice.measures.length ||
        choice.measures.length > 8 ||
        choice.measures.some(
          (v, i, ns) => !Number.isInteger(v) || v <= (ns[i - 1] ?? 1),
        ) ||
        choice.subject.headers !== 1 ||
        choice.baseline.headers !== 1 ||
        choice.subject.axis !== choice.baseline.axis)) ||
    (same &&
      (choice.subject.position === choice.baseline.position ||
        choice.subject.headers !== choice.baseline.headers ||
        choice.subject.axis !== choice.baseline.axis))
  )
    invalid();
  function check(v: Value, s: Place, heading: boolean) {
    if (v.gap) {
      if (v.labels.length || v.text) invalid();
      return;
    }
    if (!v.labels.length || !v.text) invalid();
    let rest = v.text;
    for (const [index, id] of v.labels.entries()) {
      const ref = refs.get(id),
        part = text.get(id);
      if (!ref || ref.version_id !== s.version_id || !part) invalid();
      if (index) {
        if (rest.startsWith("\n")) rest = rest.slice(1);
        else if (heading && rest.startsWith(" / ")) rest = rest.slice(3);
        else invalid();
      }
      if (!rest.startsWith(part)) invalid();
      rest = rest.slice(part.length);
      seen.add(id);
    }
    if (rest) invalid();
  }
  for (const side of ["subject", "baseline"] as const) {
    check(proof[side], choice[side], true);
    const positions = new Set<number>();
    for (const row of proof.rows) {
      const field = row[side];
      if (!field) continue;
      if (positions.has(field.position)) invalid();
      positions.add(field.position);
      check(field.heading, choice[side], true);
      check(field.value, choice[side], false);
    }
    if (
      !positions.size ||
      (side === "subject" &&
        [...choice.measures, ...(choice.basis?.conditions ?? [])].some(
          (i) => !positions.has(i),
        ))
    )
      invalid();
  }
  for (const row of proof.rows) {
    const { subject: a, baseline: b } = row;
    if (!a && !b) invalid();
    if (!a || !b) {
      if (
        same ||
        (choice.aligned && a && choice.measures.includes(a.position)) ||
        row.match !== "unpaired" ||
        row.change ||
        row.percent ||
        row.reason
      )
        invalid();
      continue;
    }
    if (choice.aligned && choice.measures.includes(a.position)) {
      if (
        !row.change ||
        row.percent ||
        row.reason ||
        b.position <= 1 ||
        [a.value, b.value, a.heading, b.heading].some(
          (v) => v.gap || v.labels.length !== 1,
        ) ||
        proof.rows.some(
          (p) =>
            p !== row &&
            (p.subject?.heading.text === a.heading.text ||
              p.baseline?.heading.text === a.heading.text),
        )
      )
        invalid();
      confirmedChange(a.value.text, b.value.text, a.heading.text, row.change);
    }
    const expected =
      a.heading.gap || a.value.gap || b.value.gap
        ? "gap"
        : a.value.text === b.value.text
          ? "same"
          : "different";
    if (
      row.match !== expected ||
      a.heading.text !== b.heading.text ||
      (same && a.position !== b.position) ||
      !!(row.change || row.percent || row.reason) !==
        choice.measures.includes(a.position) ||
      (row.percent && (!row.change || !choice.relative)) ||
      (row.change && row.match === "gap")
    )
      invalid();
  }
  const tables = new Set<string>();
  for (const block of proof.above ?? []) {
    const place = [choice.subject, choice.baseline].find(
      (s) => s.version_id === block.version_id && s.table === block.table,
    );
    const key = block.version_id + "/" + block.table;
    if (
      choice.context !== "numbered" ||
      !place ||
      tables.has(key) ||
      !block.lines.length ||
      block.lines.length > 2
    )
      invalid();
    tables.add(key);
    for (const line of block.lines) {
      if (line.gap || line.labels.length !== 1 || seen.has(line.labels[0]))
        invalid();
      check(line, place, false);
    }
  }
  const corners = new Set<string>();
  for (const corner of proof.corners ?? []) {
    const side = [choice.subject, choice.baseline].find(
      (s) => s.version_id === corner.version_id && s.table === corner.table,
    );
    const id = corner.version_id + "/" + corner.table;
    if (
      choice.basis?.method !== "basis-v2" ||
      !side ||
      side.axis !== "col" ||
      !side.headers ||
      corners.has(id) ||
      corner.heading.gap ||
      !corner.heading.labels.length ||
      corner.heading.labels.some((label) => seen.has(label)) ||
      new Set(corner.heading.labels).size !== corner.heading.labels.length
    )
      invalid();
    corners.add(id);
    check(corner.heading, side, true);
  }
  if (seen.size !== r.references.length) invalid();
}

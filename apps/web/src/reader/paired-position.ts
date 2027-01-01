import { InvalidSheet } from "./local-sheet";
import {
  bandNames,
  type Comparison,
  type PairSpec,
  type Section,
} from "./paired-readings";

// One-based, in order of first appearance. Zero means all groups or all bands.
// Local labels never become an identifier in a shared note.
export type Position = { group: number; band: number };
export type Selection = {
  position: Position;
  label: string;
  section: Section;
  parent?: Section;
};

export function positionLabel(spec: PairSpec, pos: Position) {
  const groups = pos.group
    ? "第 " + pos.group + " 组"
    : spec.group
      ? "合看各组"
      : "";
  const band = pos.band
    ? bandNames(spec.limits.split(","), spec.percent)[pos.band - 1]
    : "";
  return [groups, band].filter(Boolean).join(" · ") || "全表";
}

export function isPart(pos?: Position) {
  return !!pos && (!!pos.group || !!pos.band);
}

export function locate(result: Comparison, position: Position): Selection {
  const { group, band } = position;
  const entries =
    group && result.spec.group ? result.groups[group - 1] : undefined;
  const buckets = entries ? entries.bands : result.pooled;
  const section = band ? buckets[band - 1] : (entries?.total ?? result.all);
  if (
    !Number.isSafeInteger(group) ||
    group < 0 ||
    (group && !entries) ||
    !Number.isSafeInteger(band) ||
    band < 0 ||
    !section?.items.length ||
    (band && !group && result.spec.group && result.groups.length < 2)
  )
    throw new InvalidSheet("原表中找不到这组记录，请核对组别和分档。");
  const label =
    [
      entries?.name ?? (band && result.spec.group ? "合看各组" : ""),
      band ? section.label : "",
    ]
      .filter(Boolean)
      .join(" · ") || "全部记录";
  return {
    position,
    label,
    section,
    parent: band ? entries?.total : undefined,
  };
}

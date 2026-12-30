import type { Doc } from "../api";
import type { Topic } from "./research-data";
import type { Version } from "./service";

export const isPageFile = (v: Version) =>
  v.profile?.["document_profile"] === "local-review-pdf-pages-v1";

export function revisionTargets(docs: Doc[], kb: string) {
  return docs.flatMap((d) => {
    if (d.kb_id !== kb || !d.active_version_id) return [];
    const row = d.versions.find((x) => x.version.id === d.active_version_id);
    if (!row || row.job.status !== "READY") return [];
    const v = row.version;
    if (
      v.kb_id !== kb ||
      v.document_id !== d.id ||
      v.status !== "READY" ||
      v.license !== "local-review-only" ||
      !isPageFile(v)
    )
      return [];
    return [
      {
        v,
        pending: d.versions.some(
          ({ version }) => !["READY", "FAILED_FINAL"].includes(version.status),
        ),
      },
    ];
  });
}

// The server relates immutable versions of the same document. Filenames,
// visible edition numbers and nearby questions are never join keys.
export function pageReview(t: Topic) {
  if (!t.pdf_areas) return;
  const updates = t.entries.flatMap((e) => e.updates);
  if (!updates.length) return;
  const pending = updates.filter((u) => !u.selected_version_id);
  if (pending.length) {
    const open = [...new Set(pending.map((u) => "v" + u.latest_sequence))];
    return {
      missing: true,
      hint:
        "尚未收录新版 " +
        open.join("、") +
        " 的原文。旧标记不会移动。" +
        (t.changed
          ? "依据已变，请复核原判断。"
          : "请打开新版，核对后收录到本议题。"),
      label: t.changed
        ? "原记录"
        : t.note?.checked
          ? "仅核过原有选区"
          : "待我核对",
    };
  }
  const numbers = [
    ...new Set(updates.flatMap((u) => [u.sequence, u.latest_sequence])),
  ].sort((a, b) => a - b);
  return {
    missing: false,
    hint: t.changed
      ? "新旧版原文已收录。请对照差异，复核原判断。"
      : !t.note?.checked
        ? "已收录不同版本的原文，请核对各自的条件。"
        : "",
    label: t.changed
      ? "原记录"
      : t.note?.checked
        ? "已核对所选原文 · " + numbers.map((v) => "v" + v).join("、")
        : "待我核对",
  };
}

export function updateLabel(updates: Topic["entries"][number]["updates"]) {
  const u = updates[0];
  if (!u) return "";
  return (
    " · " +
    (u.selected_version_id ? "另有标记 v" : "有新版 v") +
    u.latest_sequence
  );
}

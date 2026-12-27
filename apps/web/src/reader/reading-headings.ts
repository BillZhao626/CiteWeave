import { preview } from "./preview";
import { api, unwrap } from "../api";
import type { components } from "../generated/api";
import type { Brief, ReadRequest, Version } from "./service";

export type Heading = components["schemas"]["HeaderPreview"];
export type ReadingTag = Pick<
  Heading,
  "version_id" | "digest" | "kind" | "publisher" | "title"
>;

export function canInspect(v: Version) {
  const m = v.source_metadata;
  return (
    v.status === "READY" &&
    /\.(?:docx|txt|markdown|md)$/iu.test(v.filename) &&
    (!m?.kind || m.kind === "UNCLASSIFIED") &&
    !m?.version_label &&
    !m?.publisher &&
    !m?.catalogue_status
  );
}

export const displayInfo = (v: Version) => {
  const card = v.readingTag;
  return card && card.version_id === v.id && canInspect(v)
    ? { kind: card.kind, version_label: card.title, publisher: card.publisher }
    : v.source_metadata;
};

export const checkedKind = (v: Version) => {
  if (v.readingTag && v.readingTag.version_id === v.id && canInspect(v))
    return v.readingTag.kind;
  return v.source_metadata?.registration ===
    "SOURCE_MANIFEST_REGISTERED_NOT_HUMAN_GOLD"
    ? v.source_metadata.kind
    : undefined;
};

export function bindTags(versions: Version[], tags: ReadingTag[]) {
  return versions.map((v) => {
    const readingTag = tags.find((t) => t.version_id === v.id);
    return readingTag && canInspect(v) ? { ...v, readingTag } : v;
  });
}

export function headerChecks(
  ids: string[],
  versions: Version[],
): Pick<ReadRequest, "header_checks"> {
  const items = ids.flatMap((id) => {
    const version = versions.find((v) => v.id === id);
    return version &&
      canInspect(version) &&
      version.readingTag?.version_id === id
      ? [{ version_id: id, digest: version.readingTag.digest }]
      : [];
  });
  return items.length ? { header_checks: items } : {};
}

// ReadResult.documents lists evidence actually used after resolving an object.
// The signed-off selection may be wider. Only a continuation with the exact
// ordered version list can reuse its opening proofs. No new role is inferred.
export function continuationChecks(
  ids: string[],
  versions: Version[],
  prior?: ReadRequest,
): Pick<ReadRequest, "header_checks"> {
  const picked = headerChecks(ids, versions);
  const checks = prior?.header_checks;
  if (
    !prior ||
    !checks?.length ||
    prior.version_ids.length !== ids.length ||
    !prior.version_ids.every((id, i) => id === ids[i]) ||
    new Set(ids).size !== ids.length
  )
    return picked;
  const known = ids.filter((id) => checks.some((c) => c.version_id === id));
  if (
    known.length !== checks.length ||
    !checks.every(
      (c, i) =>
        known[i] === c.version_id &&
        versions.some((v) => v.id === c.version_id && canInspect(v)),
    ) ||
    picked.header_checks?.some(
      (p) =>
        !checks.some(
          (c) => c.version_id === p.version_id && c.digest === p.digest,
        ),
    )
  )
    return picked;
  return {
    header_checks: checks.map(({ version_id, digest }) => ({
      version_id,
      digest,
    })),
  };
}

export function headerIdentity(req: ReadRequest) {
  return (req.header_checks ?? [])
    .map((c) => c.version_id + "=" + c.digest)
    .join(",");
}

// An old answer may give us only some of the original group. Never infer
// another file's role from the latest selection or a matching filename.
export function reopenTags(brief?: Brief): ReadingTag[] {
  return (brief?.request.header_checks ?? []).flatMap((c) => {
    const item = brief?.documents.find(
      (d) => d.source.version_id === c.version_id,
    )?.source;
    if (
      !item?.version_label ||
      (item.kind !== "MEETING_RECORD" && item.kind !== "VENDOR_CONTRIBUTION")
    )
      return [];
    return [
      {
        ...c,
        title: item.version_label,
        kind: item.kind,
        publisher: item.publisher,
      },
    ];
  });
}

export async function inspectHeaders(
  kb: string,
  ids: string[],
  signal: AbortSignal,
) {
  const rows = unwrap(
    await preview(signal, () =>
      api.POST("/v1/knowledge-bases/{kb_id}/readings/headings", {
        params: { path: { kb_id: kb } },
        body: { version_ids: ids },
      }),
    ),
  );
  if (
    new Set(rows.map((c) => c.version_id)).size !== rows.length ||
    rows.some(
      (c) =>
        !ids.includes(c.version_id) ||
        !/^[0-9a-f]{64}$/.test(c.digest) ||
        !c.title?.trim() ||
        !c.title_location ||
        (c.kind === "VENDOR_CONTRIBUTION"
          ? !c.publisher || !c.byline || !c.byline_location
          : c.kind !== "MEETING_RECORD" ||
            c.publisher ||
            c.byline ||
            c.byline_location),
    )
  )
    throw new Error("reading_identity_invalid");
  return rows;
}

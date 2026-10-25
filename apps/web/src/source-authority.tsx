import type { components } from "./generated/api";

type Source = components["schemas"]["SourceMetadata"];
const labels: Record<NonNullable<Source["kind"]>, string> = {
  UNCLASSIFIED: "来源类型待登记",
  FORMAL_STANDARD: "正式规范",
  MEETING_RECORD: "会议记录",
  MEETING_CONCLUSION: "会议结论",
  VENDOR_CONTRIBUTION: "厂商贡献",
  RESEARCH_PROPOSAL: "研究提案",
};

export function SourceAuthority({ source }: { source?: Source }) {
  return (
    <div className="source-authority">
      <strong>{labels[source?.kind ?? "UNCLASSIFIED"]}</strong>
      {source?.version_label && <span> · {source.version_label}</span>}
      {source?.publisher && <p>发布方：{source.publisher}</p>}
      {source?.kind && source.kind !== "UNCLASSIFIED" && (
        <p>
          来源类型由清单登记，尚未经独立核验；不代表人工
          Gold、会议共识或内容正确性。
        </p>
      )}
    </div>
  );
}

import { useState } from "react";
import { FileText } from "lucide-react";
import type { Citation } from "./api";
import { PdfPage } from "./pdf-page";
import { NativeEvidence } from "./native-evidence";
import { CitationPassage } from "./citation-passage";

export function PdfEvidence({
  citation,
  citations = [citation],
  onSelect,
}: {
  citation: Citation;
  citations?: Citation[];
  onSelect?: (citation: Citation) => void;
}) {
  const [view, setView] = useState<"original" | "passage">("original");
  return (
    <>
      <nav className="evidence-view-tabs" aria-label="原文阅读方式">
        <button
          aria-pressed={view === "original"}
          onClick={() => setView("original")}
        >
          原文定位
        </button>
        <button
          aria-pressed={view === "passage"}
          onClick={() => setView("passage")}
        >
          连续段落
        </button>
      </nav>
      {view === "passage" ? (
        <CitationPassage
          citation={citation}
          citations={citations}
          onSelect={onSelect}
        />
      ) : citation.span.boxes.length ? (
        <PdfEvidenceCanvas key={citation.evidence_id} citation={citation} />
      ) : (
        <NativeEvidence key={citation.evidence_id} citation={citation} />
      )}
    </>
  );
}

function PdfEvidenceCanvas({ citation }: { citation: Citation }) {
  const initial = citation.span.boxes[0].page_index;
  return (
    <div className="pdf-viewer">
      <div className="source-meta">
        <FileText size={16} />
        <strong>{citation.filename}</strong>
      </div>
      <p className="version-meta">
        引用 {citation.label} · PDF 第 {initial + 1} 页 · 固定来源版本
      </p>
      <div className="evidence-chain" aria-label="引用来源链">
        <span className="selected-citation">{citation.label}</span>
        <span>引用</span>
        <span>→</span>
        <span>原文片段</span>
        <span>→</span>
        <a href={citation.content_url} target="_blank" rel="noreferrer">
          打开原始 PDF ↗
        </a>
      </div>
      <blockquote>{citation.span.quote}</blockquote>
      <details className="source-details">
        <summary>来源与版本详情</summary>
        <p className="version-meta">
          固定版本 {citation.document_version_id}
          <span className="block-id" title={citation.evidence_id}>
            EvidenceSpan {citation.evidence_id}
          </span>
        </p>
        <p className="version-meta">
          字符 {citation.span.start_offset}–{citation.span.end_offset} · 第{" "}
          {initial + 1} 页
        </p>
      </details>
      <PdfPage
        identity={citation.evidence_id}
        contentUrl={citation.content_url}
        ranges={citation.span.boxes}
      />
    </div>
  );
}

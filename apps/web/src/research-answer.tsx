import { Suspense, lazy, useState } from "react";
import type { Citation } from "./api";
import { CitationText } from "./citation-text";

const Markdown = lazy(() => import("./research-markdown"));
export type ResearchAnswerProps = {
  text: string;
  citations: Citation[];
  selected: Citation | null;
  onSelect: (citation: Citation) => void;
};
export function ResearchAnswer(props: ResearchAnswerProps) {
  const [sourceOpen, setSourceOpen] = useState(false);
  return (
    <div className="research-answer">
      <Suspense
        fallback={
          <div className="answer-verbatim">
            <CitationText {...props} />
          </div>
        }
      >
        <Markdown {...props} />
      </Suspense>
      <details
        className="source-details answer-original"
        onToggle={(event) => setSourceOpen(event.currentTarget.open)}
      >
        <summary>逐字原始输出</summary>
        {sourceOpen && <pre>{props.text}</pre>}
      </details>
    </div>
  );
}

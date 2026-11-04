import { useEffect, useId, useRef, useState } from "react";
import type { components } from "./generated/api";
import { citationForPart, citationParts } from "./citation-tokens";

type Evidence = components["schemas"]["QualityEvidenceView"];

export function QualityAnswer({
  detailKey,
  answer,
  evidence,
}: {
  detailKey: string;
  answer: string | null | undefined;
  evidence: readonly Evidence[];
}) {
  const [selection, setSelection] = useState<{
    detailKey: string;
    label: string;
  } | null>(null);
  const panelId = useId();
  const panel = useRef<HTMLElement>(null);
  const trigger = useRef<HTMLButtonElement | null>(null);
  // Repeated or missing labels have no unambiguous target in this exact Run.
  const bound = evidence.filter(
    (item) => evidence.filter((row) => row.label === item.label).length === 1,
  );
  const selected =
    selection?.detailKey === detailKey
      ? bound.find((item) => item.label === selection.label)
      : undefined;

  useEffect(() => {
    if (!selected) return;
    panel.current?.focus({ preventScroll: true });
    const returnTo = trigger.current;
    function escape(event: KeyboardEvent) {
      if (event.key === "Escape") {
        event.preventDefault();
        setSelection(null);
      }
    }
    document.addEventListener("keydown", escape);
    return () => {
      document.removeEventListener("keydown", escape);
      if (returnTo?.isConnected) returnTo.focus({ preventScroll: true });
    };
  }, [selected]);

  return (
    <>
      <pre className="quality-answer">
        {citationParts(answer ?? "MISSING · 未产生可接受的最终答案").map(
          (part, index) => {
            const item = citationForPart(part, bound);
            return item ? (
              <button
                key={index}
                type="button"
                className="inline-citation"
                aria-label={`查看本 Run 引用 ${item.label}`}
                aria-controls={panelId}
                aria-pressed={selected?.label === item.label}
                title={`查看 ${item.label} · ${item.filename ?? "保存的来源"} 原文片段`}
                onClick={(event) => {
                  trigger.current = event.currentTarget;
                  setSelection({ detailKey, label: item.label });
                }}
              >
                {part}
              </button>
            ) : (
              part
            );
          },
        )}
      </pre>
      {selected && (
        <section
          ref={panel}
          id={panelId}
          className="quality-inline-evidence"
          tabIndex={-1}
          aria-label={`引用 ${selected.label} 的原文片段`}
        >
          <h4>
            {selected.label} · {selected.filename ?? selected.source_version}
          </h4>
          <p>当前 Run 保存的原文片段；引用有效不代表语义支持。</p>
          <pre>{selected.quote}</pre>
          <details>
            <summary>定位与校验信息</summary>
            <p>
              DocumentVersion <code>{selected.document_version_id}</code> ·
              Evidence <code>{selected.evidence_id}</code>
            </p>
            <p>
              {selected.block_id} [{selected.start}:{selected.end}]
            </p>
            <code>{selected.sha256}</code>
          </details>
          <p>
            <button
              type="button"
              onClick={() => {
                setSelection(null);
                trigger.current?.focus();
              }}
            >
              返回答案
            </button>
          </p>
        </section>
      )}
    </>
  );
}

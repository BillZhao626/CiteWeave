import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  CornerDownRight,
  LoaderCircle,
  MessageCircleQuestion,
  X,
} from "lucide-react";
import { checkedKind } from "./reading-headings";
import { getTurn, type Result, type Version } from "./service";
import {
  choicesFor,
  pinQuestion,
  proposalSource,
  type PendingQuestion,
  type Suggestion,
} from "./proposal-question";
import "./proposal-picker.css";

type PickerProps = {
  view: Result;
  versions: Version[];
  head: string;
  recover: boolean;
  select: (pick: PendingQuestion) => void;
};

// The label comes from the exact statement displayed, never from an
// adjacent heading, the order of the cards, or a free-form text selection.
export function reasonShortcut(
  view: Result,
  versions: Version[],
  action: Pick<PickerProps, "select" | "head">,
) {
  const b = view.reading;
  const choices = choicesFor(b, view, versions);
  if (!choices.length) return;
  return (label: string) => {
    const item = choices.find((row) => row.label === label);
    if (!item) return null;
    const name = "追问这条建议的理由 · " + item.publisher + " · " + label;
    return (
      <button
        type="button"
        className="rd-reason-shortcut"
        aria-label={name}
        title={name}
        onClick={() => action.select(pinQuestion(b, b, action.head, item))}
      >
        <MessageCircleQuestion size={16} />
      </button>
    );
  };
}

export function ProposalQuestionButton(props: PickerProps) {
  const [open, show] = useState(false);
  const b = props.view.reading;
  const id = proposalSource(b);
  if (!id) return null;
  if (id === b.id) {
    if (!choicesFor(b, props.view, props.versions).length) return null;
  } else if (
    !props.recover ||
    !props.versions.some(
      (v) =>
        b.request.version_ids.includes(v.id) &&
        checkedKind(v) === "VENDOR_CONTRIBUTION",
    )
  ) {
    return null;
  }
  return (
    <>
      <button
        type="button"
        className="rd-topic-action"
        aria-haspopup="dialog"
        onClick={() => show(true)}
      >
        <MessageCircleQuestion size={15} />
        {id === b.id ? "选一条问理由" : "从原回答选建议"}
      </button>
      {open && <Picker {...props} sourceId={id} close={() => show(false)} />}
    </>
  );
}

function Picker({
  view,
  versions,
  sourceId,
  head,
  close,
  select,
}: PickerProps & { sourceId: string; close: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  const b = view.reading;
  const here = b.id === sourceId;
  const parent = useQuery({
    queryKey: ["proposal-source", b.kb_id, b.id, sourceId],
    queryFn: ({ signal }) => getTurn(b.kb_id, sourceId, signal),
    enabled: !here,
    retry: false,
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });
  const original = here ? view : parent.isSuccess ? parent.data : undefined;
  const choices = original ? choicesFor(b, original, versions) : [];
  function prepare(item: Suggestion) {
    if (!ref.current?.open || !original) return;
    ref.current.close();
    close();
    select(pinQuestion(b, original.reading, head, item));
  }
  const all = original?.reading.documents.reduce(
    (n, d) => n + d.points.filter((p) => p.category === "proposal").length,
    0,
  );
  return (
    <dialog
      ref={ref}
      aria-label="选择要追问的建议"
      className="rd-pick rd-question-picker"
      onCancel={(e) => {
        e.preventDefault();
        close();
      }}
    >
      <header>
        <h2>
          <MessageCircleQuestion size={20} />
          想核对哪条建议的理由？
        </h2>
        <button
          type="button"
          className="rd-icon"
          aria-label="关闭建议选择"
          onClick={close}
        >
          <X size={18} />
        </button>
      </header>
      {choices.length && original ? (
        <>
          <div className="rd-proposal-parent">
            <CornerDownRight size={16} />
            {original.reading.request.question}
          </div>
          <div className="rd-proposal-options">
            {choices.map((item, i) => (
              <div key={item.label}>
                {item.version !== choices[i - 1]?.version && (
                  <h3>
                    {item.publisher}
                    <small>{item.document}</small>
                  </h3>
                )}
                <button
                  type="button"
                  onClick={() => prepare(item)}
                  aria-label={"追问 " + item.publisher + " " + item.label}
                >
                  <span>{item.label}</span>
                  <span>{item.note || item.quote}</span>
                  <CornerDownRight size={16} />
                </button>
                {item.note && (
                  <details>
                    <summary>原文 · {item.location}</summary>
                    <blockquote>{item.quote}</blockquote>
                  </details>
                )}
              </div>
            ))}
          </div>
          <footer>
            <span>
              选择后会填入问题，确认后再发送。
              {choices.some((c) => c.note) && "译注请对照原文。"}
            </span>
            {all !== choices.length && (
              <span>
                仅列可追问的 {choices.length} 条建议。其余请回原回答核查。
              </span>
            )}
          </footer>
        </>
      ) : !here && parent.isPending ? (
        <p role="status">
          <LoaderCircle className="rd-spin" size={18} />
          正在核对原回答…
        </p>
      ) : (
        <p role="alert">
          {parent.isError
            ? "原回答暂时打不开，请关闭后重试。"
            : "原回答没有可按这组资料追问的建议。请从阅读历程打开原回答，核对资料和正文。"}
        </p>
      )}
    </dialog>
  );
}

export function ChosenProposal({
  pick,
  cancel,
  disabled,
  valid,
}: {
  pick: PendingQuestion;
  cancel: () => void;
  disabled: boolean;
  valid: boolean;
}) {
  const item = pick.item;
  return (
    <div className="rd-proposal-selected" role="group" aria-label="已选建议">
      <div>
        <strong>
          {item.publisher} · {item.document} · {item.location}
        </strong>
        <span title={item.quote}>{item.note || item.quote}</span>
        {pick.source.id !== pick.head && (
          <small>
            接在最新一轮之后 · 追问来源 · {pick.source.request.question}
          </small>
        )}
        {!valid && <small role="alert">来源已变，取消后请重新选择。</small>}
      </div>
      <button
        type="button"
        className="rd-icon"
        aria-label="取消所选建议"
        onClick={cancel}
        disabled={disabled}
      >
        <X size={16} />
      </button>
    </div>
  );
}

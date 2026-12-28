import { useEffect, useId, useRef, useState, type ReactNode } from "react";
import { BookOpenText, FileSearch, LoaderCircle, X } from "lucide-react";
import { canInspect } from "./reading-headings";
import { fieldValue, type FileCover, type CoverShelf } from "./file-covers";
import type { Version } from "./service";
import "./cover-shelf.css";

export function CoverBar({
  shelf,
  filtered,
  busy,
}: {
  shelf: CoverShelf;
  filtered: Version[];
  busy: boolean;
}) {
  if (!shelf.enabled) return null;
  const state = shelf.current;
  const remaining = filtered.filter(
    (v) => !v.readingTag && canInspect(v) && !state?.items.has(v.id),
  );
  const next = remaining.slice(0, 4);
  if (!state && !next.length) return null;
  const covered = state ? [...state.items.values()].filter(Boolean).length : 0;
  const opened = state?.items.size ?? 0;
  return (
    <div className="rd-cover-bar">
      <div>
        {state?.pending ? (
          <span role="status">
            <LoaderCircle size={14} className="rd-spin" />
            正在核对题头…
          </span>
        ) : next.length > 0 ? (
          <button
            className="rd-inline"
            type="button"
            disabled={busy}
            onClick={() => void shelf.open(next)}
          >
            <BookOpenText size={15} />
            {state?.failed
              ? "重新核对"
              : opened
                ? "再看 " + next.length + " 份"
                : "核对题名"}
          </button>
        ) : (
          <span role="status">
            已读到 {covered} / {opened} 份题头
          </span>
        )}
        {state ? (
          <button className="rd-inline" type="button" onClick={shelf.clear}>
            {state.pending ? "取消" : "收起题名"}
          </button>
        ) : (
          <span>
            {remaining.length > 4 ? "列表前 4 份" : next.length + " 份"} ·
            不改选择
          </span>
        )}
      </div>
      {state?.failed && (
        <p role="alert">题头未能核对。请检查资料版本后重试，或按文件名选择。</p>
      )}
    </div>
  );
}

function CoverDetails({
  file,
  card,
  close,
}: {
  file: Version;
  card: FileCover;
  close: () => void;
}) {
  const box = useRef<HTMLDialogElement>(null);
  const title = useId();
  const dismiss = () => {
    box.current?.close();
    close();
  };
  useEffect(() => {
    const dialog = box.current!;
    dialog.showModal();
    return () => dialog.close();
  }, []);
  return (
    <dialog
      className="rd-pick rd-cover-proof"
      ref={box}
      aria-labelledby={title}
      onCancel={(e) => {
        e.preventDefault();
        dismiss();
      }}
      onClick={(e) => {
        if (e.target === e.currentTarget) dismiss();
      }}
    >
      <div>
        <div className="rd-section-head">
          <h2 id={title}>题头原文</h2>
          <button
            type="button"
            className="rd-icon"
            aria-label="关闭题头"
            onClick={dismiss}
          >
            <X size={18} />
          </button>
        </div>
        <p>
          {file.filename} · v{file.sequence}
        </p>
        <dl>
          {[card.title, card.byline, card.purpose].map((line, i) => (
            <div key={i}>
              <dt>{line.location}</dt>
              <dd>{line.text}</dd>
            </div>
          ))}
        </dl>
        <p>题头只帮助辨认文件。提交用途不能证明提案已获通过。</p>
      </div>
    </dialog>
  );
}

export function ShelfItem({
  file,
  card,
  children,
}: {
  file: Version;
  card?: FileCover | null;
  children: ReactNode;
}) {
  const [opened, show] = useState<FileCover>();
  if (!card) return <>{children}</>;
  return (
    <div className="rd-shelf-item">
      {children}
      <button
        className="rd-shelf-proof"
        type="button"
        title="查看题头原文"
        aria-label={"查看题头原文 · " + file.filename + " · v" + file.sequence}
        onClick={() => show(card)}
      >
        <FileSearch size={16} />
      </button>
      {opened === card && (
        <CoverDetails card={card} file={file} close={() => show(undefined)} />
      )}
    </div>
  );
}
export function ShelfTitle({ card }: { card: FileCover }) {
  const title = fieldValue(card.title);
  // Mirror an explicit number in the title. A file number does not imply a date or a decision.
  const markers = title.match(/#\s*\d[\w.-]*/gu);
  return (
    <div className="rd-shelf-data">
      <strong>
        {markers?.length === 1 && (
          <span className="rd-cover-number">{markers[0]} </span>
        )}
        {fieldValue(card.byline)}
      </strong>
      <span className="rd-shelf-description">{title}</span>
    </div>
  );
}

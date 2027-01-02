import { useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { FileText, TextSelect, X } from "lucide-react";
import type { Topic } from "./research-data";
import type { MarkedPage } from "./pdf-strips";
import { pageReview } from "./review-state";
import { savedIds } from "./saved-locations";
import "./study-note.css";

// Only the original saved pins can contribute locations. Never interpret
// a letter, a formula, an external link or any other text as a source.
export function studyNote(topic: Topic, marks: MarkedPage[]) {
  const basis = savedIds(topic);
  const note = topic.note;
  if (!topic.pdf_areas || !topic.page_navigation || !basis || !note) return;
  const files = new Map<
    string,
    {
      source: MarkedPage["source"];
      rows: Pick<MarkedPage, "badge" | "area">[];
    }
  >();
  const matched = new Set<string>();
  const labels = new Set<string>();
  for (const { badge, area, source, entries } of marks) {
    const kept = entries.filter((e) => basis.has(e.id));
    if (!kept.length) continue;
    for (const e of kept) {
      if (matched.has(e.id)) return;
      matched.add(e.id);
    }
    if (labels.has(badge)) return;
    labels.add(badge);
    const id = source.version_id;
    if (!files.has(id)) files.set(id, { source, rows: [] });
    const file = files.get(id)!;
    if (
      source.source_sha256 !== file.source.source_sha256 ||
      source.sequence !== file.source.sequence ||
      source.filename !== file.source.filename
    )
      return;
    file.rows.push({ badge, area });
  }
  if (matched.size !== basis.size) return;
  const review = pageReview(topic);
  const state = topic.changed
    ? "收录有变，原判断待复核"
    : (review?.label ?? (note.checked ? "已核对所选原文" : "待核对"));
  const oneLine = (s: string) => s.replace(/[\r\n\u2028\u2029]/gu, " ");
  const title = oneLine(topic.title);
  const originals = Array.from(files.values()).map(({ source, rows }) => ({
    name: oneLine(source.filename) + " · v" + source.sequence,
    hash: source.source_sha256,
    rows: rows.map(({ badge, area }) => {
      const [left, top, right, bottom] = [
        area.left,
        area.top,
        area.right,
        area.bottom,
      ].map((n) => n / 100 + "%");
      return {
        badge,
        page: area.page,
        box: [left, top, right, bottom].join("  "),
        style: {
          left,
          top,
          width: (area.right - area.left) / 100 + "%",
          height: (area.bottom - area.top) / 100 + "%",
        },
      };
    }),
  }));
  const text = [
    "个人笔记 · " + title,
    "原记录 · " + state,
    "议题更新时间 " + topic.updated,
    ...(review?.hint ? [review.hint] : []),
    "",
    "保存判断时的标记 · PDF 文件页码",
    "以页面左上角为原点，依次为左、上、右、下边界",
    ...originals.flatMap(({ name, hash, rows }) => [
      "",
      name,
      ...rows.map(
        ({ badge, page, box }) => badge + " · 第 " + page + " 页    " + box,
      ),
      "SHA-256  " + hash,
    ]),
    "",
    "以下为个人原笔记。文中的链接和试算未经系统核实。",
    note.text,
  ].join("\n");
  return {
    title,
    state,
    hint: review?.hint,
    body: note.text,
    originals,
    text,
    files: files.size,
    marks: labels.size,
  };
}

type Snapshot = NonNullable<ReturnType<typeof studyNote>>;

function Preview({ record, close }: { record: Snapshot; close: () => void }) {
  const modal = useRef<HTMLDialogElement>(null);
  const field = useRef<HTMLTextAreaElement>(null);
  const [plain, setPlain] = useState(false);
  function pick() {
    field.current?.focus();
    field.current?.select();
  }
  useLayoutEffect(() => {
    if (plain) pick();
  }, [plain]);
  useLayoutEffect(() => {
    const node = modal.current!;
    node.showModal();
    return () => node.close();
  }, []);
  return createPortal(
    <dialog
      ref={modal}
      className="sn-preview"
      aria-label="抄录已保存的判断"
      onCancel={(e) => {
        e.stopPropagation();
        e.preventDefault();
        close();
      }}
    >
      <header>
        <div>
          <h2>{record.title}</h2>
          <span>
            {record.state} · {record.files} 份原件 · {record.marks} 处标记
          </span>
        </div>
        <button type="button" onClick={close} aria-label="关闭笔记预览">
          <X size={19} />
        </button>
      </header>
      {plain ? (
        <textarea
          readOnly
          rows={18}
          ref={field}
          value={record.text}
          aria-label="可选取的笔记全文"
          spellCheck={false}
        />
      ) : (
        <article aria-label="已保存的个人笔记" tabIndex={0}>
          {record.hint && <p className="sn-hint">{record.hint}</p>}
          <h3>个人判断</h3>
          <p className="sn-prose">{record.body}</p>
          <p>链接和试算来自个人笔记，未经系统核实。</p>
          <h3>保存时的原页位置</h3>
          <p>按 PDF 文件页码。百分数表示左、上、右、下边界。</p>
          {record.originals.map(({ name, hash, rows }) => (
            <section key={rows[0].badge}>
              <strong>{name}</strong>
              {rows.map(({ badge, page, box, style }) => (
                <div key={badge} className="sn-locator">
                  <span className="sn-page" aria-hidden="true">
                    <span style={style} />
                  </span>
                  <b>{badge}</b> 第 {page} 页
                  <span className="sn-box">{box}</span>
                </div>
              ))}
              <small>SHA-256&nbsp; {hash}</small>
            </section>
          ))}
        </article>
      )}
      <footer>
        <p>
          含文件名和个人文字。请确认可以带出。
          <br />
          副本不会随工作台中的更正或撤回而更新。
        </p>
        <div>
          {plain && (
            <button type="button" onClick={() => setPlain(false)}>
              返回预览
            </button>
          )}
          <button
            type="button"
            onClick={() => (plain ? pick() : setPlain(true))}
          >
            <TextSelect size={16} />
            全选文字
          </button>
        </div>
      </footer>
    </dialog>,
    document.body,
  );
}

export function StudyNote({
  topic,
  marks,
}: {
  topic: Topic;
  marks: MarkedPage[];
}) {
  const [open, setOpen] = useState(false);
  const record = studyNote(topic, marks);
  if (!record) return null;
  return (
    <>
      <button
        type="button"
        className="sn-open"
        aria-haspopup="dialog"
        onClick={() => setOpen(true)}
      >
        <FileText size={14} />
        抄录判断与原页位置
      </button>
      {open && <Preview record={record} close={() => setOpen(false)} />}
    </>
  );
}

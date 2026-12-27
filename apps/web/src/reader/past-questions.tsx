import { Fragment, useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import {
  ArrowUpRight,
  ChevronLeft,
  ChevronRight,
  FileText,
  History,
  LoaderCircle,
  Search,
  X,
} from "lucide-react";
import { displayInfo } from "./reading-headings";
import {
  literalRange,
  names,
  pastQuestions,
  type PastPage,
  type Version,
} from "./service";
import "./past-questions.css";

export function PastButton({
  kb,
  thread,
  turn,
  versions = [],
}: {
  versions?: Version[];
  kb: string;
  thread?: string;
  turn: string;
}) {
  const trigger = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  return (
    <>
      <button
        type="button"
        className="rd-past-open"
        ref={trigger}
        aria-label="搜索提问"
        title="搜索提问"
        aria-haspopup="dialog"
        onClick={() => setOpen(true)}
      >
        <History size={16} />
        <span>搜索提问</span>
      </button>
      {open && (
        <PastDialog
          versions={versions}
          kb={kb}
          thread={thread}
          turn={turn}
          close={() => {
            setOpen(false);
            trigger.current?.focus({ preventScroll: true });
          }}
        />
      )}
    </>
  );
}

type Props = {
  versions: Version[];
  kb: string;
  thread?: string;
  turn: string;
  close: () => void;
};

type Match = PastPage["items"][number];

function grouped(items: Match[], thread?: string) {
  const batches: Match[][] = [];
  for (const hit of items) {
    const last = batches.at(-1);
    if (last && hit.repeated_display && hit.thread_id !== thread)
      last.push(hit);
    else batches.push([hit]);
  }
  return batches;
}

const contentNames = {
  outline: "章节",
  passage: "正文",
  scope: "范围说明",
  table: "表格",
};

function filters(versions: Version[]) {
  const labels = new Set<string>();
  const duplicates = new Set<string>();
  const choices = versions
    .filter((v) => v.status === "READY")
    .map((v) => {
      const m = displayInfo(v);
      const label = [m?.publisher, m?.version_label, "v" + v.sequence, names(v)]
        .filter(Boolean)
        .join(" · ");
      if (labels.has(label)) duplicates.add(label);
      labels.add(label);
      return { id: v.id, label };
    });
  return choices.map(({ id, label }) => ({
    id,
    label: duplicates.has(label) ? id + " · " + label : label,
  }));
}

function PastDialog({ kb, thread, turn, close, versions }: Props) {
  const modal = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const controller = useRef<AbortController | null>(null);
  const [text, edit] = useState("");
  const [version, select] = useState("");
  const files = filters(versions);
  const unavailable = !!version && !files.some((v) => v.id === version);
  const canFind = !unavailable && (!!version || !!text.trim());
  const [state, set] = useState<"idle" | "pending" | "error" | PastPage>(
    "idle",
  );
  const [pages, navigate] = useState<string[]>([]);
  useEffect(() => {
    const el = modal.current!;
    el.showModal();
    input.current?.focus();
    return () => {
      controller.current?.abort();
      el.close();
    };
  }, []);
  function dismiss() {
    modal.current?.close();
    close();
  }
  function reset() {
    controller.current?.abort();
    set("idle");
    navigate([]);
  }
  async function find(history: string[]) {
    if (!canFind) return;
    controller.current?.abort();
    const req = new AbortController();
    controller.current = req;
    set("pending");
    navigate(history);
    try {
      const data = await pastQuestions(
        kb,
        text.trim() ? text : "",
        history.at(-1) ?? null,
        req.signal,
        version || undefined,
      );
      if (!req.signal.aborted) {
        set(data);
        if (list.current) list.current.scrollTop = 0;
        if (history.length) list.current?.focus();
      }
    } catch {
      if (!req.signal.aborted) set("error");
    }
  }
  const page = !unavailable && typeof state === "object" ? state : undefined;
  function renderMatch(x: Match) {
    const [a, b] = literalRange(x.question, text) ?? [0, 0];
    const content = (
      <>
        <small>
          {new Date(x.created_at).toLocaleString("zh-CN", {
            month: "numeric",
            day: "numeric",
            year: "numeric",
            hour: "2-digit",
            minute: "2-digit",
            hour12: false,
          })}
          {x.evidence_kind && <em>{contentNames[x.evidence_kind]}</em>}
          {x.id === turn ? (
            <em>当前查看</em>
          ) : x.thread_id === thread ? (
            <em>本次导读</em>
          ) : null}
          {x.sources && <ArrowUpRight size={15} />}
        </small>
        <strong>
          {x.question.slice(0, a)}
          {b > a && <mark>{x.question.slice(a, b)}</mark>}
          {x.question.slice(b)}
        </strong>
        {x.reply_to_question ? (
          <span className="rd-past-anchor">追问自 · {x.reply_to_question}</span>
        ) : (
          x.previous && (
            <span className="rd-past-prior">上一问 · {x.previous}</span>
          )
        )}
        <span>
          {x.sources === null
            ? "原件暂不可用，无法打开"
            : x.sources.length
              ? x.sources.join(" / ")
              : "当时需要澄清，未指定原件"}
        </span>
      </>
    );
    return x.sources ? (
      <Link
        key={x.id}
        target="_blank"
        rel="noopener noreferrer"
        to={{
          pathname: "/kb/" + kb,
          search: "?" + new URLSearchParams({ ask: "read", reading: x.id }),
        }}
      >
        {content}
      </Link>
    ) : (
      <div key={x.id}>{content}</div>
    );
  }
  return (
    <dialog
      ref={modal}
      className="rd-pick rd-past"
      aria-label="搜索提问"
      onCancel={dismiss}
    >
      <div>
        <header>
          <h2>
            <History size={18} />
            搜索提问
          </h2>
          <button
            type="button"
            className="rd-icon"
            onClick={dismiss}
            aria-label="关闭提问搜索"
          >
            <X size={18} />
          </button>
        </header>
        {(files.length > 0 || version) && (
          <label className="rd-past-source">
            <FileText size={16} aria-hidden="true" />
            <span>按资料查找</span>
            <select
              aria-label="按资料版本查找"
              value={version}
              onChange={(e) => {
                reset();
                select(e.target.value);
              }}
            >
              <option value="">全部提问</option>
              {unavailable && (
                <option value={version} disabled>
                  该版本已不可用
                </option>
              )}
              {files.map(({ id, label }) => (
                <option value={id} key={id}>
                  {label}
                </option>
              ))}
            </select>
          </label>
        )}
        <form
          role="search"
          onSubmit={(e) => {
            e.preventDefault();
            void find([]);
          }}
        >
          <label>
            <Search size={17} />
            <input
              ref={input}
              aria-label="过去问过的内容"
              placeholder={
                version ? "还记得问过什么？可选填" : "输入当时问题中的一段话"
              }
              autoComplete="off"
              maxLength={1200}
              value={text}
              onChange={(e) => {
                reset();
                edit(e.target.value);
              }}
            />
          </label>
          <button type="submit" disabled={!canFind || state === "pending"}>
            搜索
          </button>
        </form>
        {unavailable ? (
          <p role="alert">原来的版本已不可用，请重新选择资料。</p>
        ) : (
          <p className="rd-past-hint">
            {version
              ? "只看含这版正文、章节或表格的回答。可用原问缩小范围。"
              : files.length
                ? "按原问查找，忽略空格和英文大小写。只记得文件也可按资料查找。"
                : "只查本资料库的提问，忽略空格和英文大小写。"}
            原回答在新标签页打开。
          </p>
        )}
        <div
          ref={list}
          tabIndex={-1}
          className="rd-past-list"
          aria-label="提问搜索结果"
          role="region"
        >
          {state === "pending" && (
            <p role="status">
              <LoaderCircle className="animate-spin" size={16} />
              正在查找…
            </p>
          )}
          {!unavailable && state === "error" && (
            <p role="alert">
              暂时无法核对这批记录。
              <button onClick={() => void find(pages)}>重试</button>
            </p>
          )}
          {page && (
            <p role="status">
              {page.items.length
                ? "第 " +
                  (pages.length + 1) +
                  " 页 · 本页 " +
                  page.items.length +
                  " 条，由新到旧"
                : version
                  ? text.trim()
                    ? "这版资料没有匹配的提问。试试清空关键词。"
                    : "还没有含这版资料内容的回答。"
                  : "没有匹配的提问。试试缩短词组，或核对当前资料库。"}
            </p>
          )}
          {page &&
            grouped(page.items, thread).map(([first, ...others]) => (
              <Fragment key={first.id}>
                {renderMatch(first)}
                {others.length > 0 && (
                  <details className="rd-past-equal">
                    <summary>同一问答还有 {others.length} 条记录</summary>
                    {others.map(renderMatch)}
                  </details>
                )}
              </Fragment>
            ))}
        </div>
        {page && (pages.length > 0 || page.more) && (
          <footer>
            <button
              className="rd-small"
              disabled={!pages.length}
              onClick={() => void find(pages.slice(0, -1))}
            >
              <ChevronLeft size={15} />
              上一页
            </button>
            <button
              className="rd-small"
              disabled={!page.more}
              onClick={() => void find([...pages, page.items.at(-1)!.id])}
            >
              下一页
              <ChevronRight size={15} />
            </button>
          </footer>
        )}
      </div>
    </dialog>
  );
}

import { Fragment, useEffect, useRef, useState } from "react";
import { Link } from "react-router";
import {
  ArrowUpRight,
  ChevronLeft,
  ChevronRight,
  History,
  LoaderCircle,
  Search,
  X,
} from "lucide-react";
import { literalRange, pastQuestions, type PastPage } from "./service";
import "./past-questions.css";

export function PastButton({
  kb,
  thread,
  turn,
}: {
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

type Props = { kb: string; thread?: string; turn: string; close: () => void };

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

function PastDialog({ kb, thread, turn, close }: Props) {
  const modal = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const list = useRef<HTMLDivElement>(null);
  const controller = useRef<AbortController | null>(null);
  const [text, edit] = useState("");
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
  async function find(history: string[]) {
    if (!text.trim()) return;
    controller.current?.abort();
    const req = new AbortController();
    controller.current = req;
    set("pending");
    navigate(history);
    try {
      const data = await pastQuestions(
        kb,
        text,
        history.at(-1) ?? null,
        req.signal,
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
  const page = typeof state === "object" ? state : undefined;
  function renderMatch(x: Match) {
    const [a, b] = literalRange(x.question, text)!;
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
          {x.id === turn ? (
            <em>当前查看</em>
          ) : x.thread_id === thread ? (
            <em>本次导读</em>
          ) : null}
          {x.sources && <ArrowUpRight size={15} />}
        </small>
        <strong>
          {x.question.slice(0, a)}
          <mark>{x.question.slice(a, b)}</mark>
          {x.question.slice(b)}
        </strong>
        {x.previous && (
          <span className="rd-past-prior">上一问 · {x.previous}</span>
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
              placeholder="输入当时问题中的一段话"
              autoComplete="off"
              maxLength={1200}
              value={text}
              onChange={(e) => {
                controller.current?.abort();
                edit(e.target.value);
                set("idle");
                navigate([]);
              }}
            />
          </label>
          <button type="submit" disabled={!text.trim() || state === "pending"}>
            搜索
          </button>
        </form>
        <p className="rd-past-hint">
          只查本资料库的提问，忽略空格和英文大小写。原回答在新标签页打开。
        </p>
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
          {state === "error" && (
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

import { StudyPicker, type StudyOption, type Study } from "./study-fields";
import {
  RevisionPicker,
  type Columns,
  type RevisionOption,
} from "./revision-fields";
import {
  lazy,
  Suspense,
  useEffect,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
} from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useSearchParams, useLocation } from "react-router";
import {
  BookMarked,
  ArrowRight,
  ArrowUp,
  ArrowUpRight,
  BookOpen,
  Check,
  ChevronsUpDown,
  Columns2,
  CornerDownRight,
  FileText,
  FileSearch,
  FolderOpen,
  History,
  ListChecks,
  LoaderCircle,
  LockKeyhole,
  MessageSquareText,
  Plus,
  RefreshCw,
  Reply,
  Search,
  Table2,
  X,
} from "lucide-react";
import { api, unwrap } from "../api";
import { useReaderDocs } from "./library";
import { useRuntimeCapabilities } from "../readerMode";
import { useFileCovers, type CoverShelf } from "./file-covers";
import { CoverBar, ShelfItem, ShelfTitle } from "./cover-shelf";
import { HeadingPicker } from "./heading-picker";
import {
  useSavedGroup,
  matchesGroup,
  groupFiles,
  GroupBar,
  type Check as GroupCheck,
} from "./saved-group";
import {
  canInspect,
  bindTags,
  displayInfo,
  continuationChecks,
  headerIdentity,
  reopenTags,
  type ReadingTag,
} from "./reading-headings";
import { firstPair, practiceStep, trials } from "./examples";
import { PastButton } from "./past-questions";
import {
  ChosenProposal,
  ProposalQuestionButton,
  reasonShortcut,
} from "./proposal-picker";
import {
  allReasons,
  stillBound,
  type PendingQuestion,
} from "./proposal-question";
import { TopicButton } from "./topic-picker";
import { Answer } from "./answer";
import { Coverage } from "./coverage";
import { deliver, UnconfirmedReading } from "./delivery";
import { scopeOffer, type ScopeOffer } from "./scope-offer";
import "./scope-offer.css";
import "./reply.css";
import { ReaderUpload } from "./upload";
import {
  canCompareProposals,
  explain,
  getTurn,
  kindName,
  readingSets,
  inReadingOrder,
  names,
  recents,
  recentKey,
  UnverifiedReceipt,
  threadKey,
  turnKey,
  withReceipt,
  type History as Entry,
  type ReadRequest,
  type Result,
  type Version,
} from "./service";
import { isPageFile } from "./review-state";
import { pageFiles, spreadFile, type Originals } from "./page-originals";
import "./reader.css";

const tasks = [
  {
    label: "快速读懂",
    info: "提炼主要内容，回到原文确认重点",
    question: "请总结这份资料，列出最重要的内容。",
    Icon: BookOpen,
  },
  {
    label: "比较资料",
    info: "用同一个问题对照不同来源",
    question: "这几份材料有哪些异同？",
    Icon: Columns2,
  },
  {
    label: "梳理结论",
    info: "区分共识、提议与未决事项",
    question: "哪些已经明确了，哪些还在讨论？",
    Icon: ListChecks,
  },
];

function Library({
  allowPair,
  shelf,
  versions,
  scope,
  onChange,
  busy,
  kbId,
  add,
  inspect,
  clearTags,
  groupBar,
  history,
  trail,
  turn,
  jump,
  latest,
  thread,
}: {
  versions: Version[];
  scope: string[];
  allowPair: boolean;
  onChange: (ids: string[], isBatch?: boolean) => void;
  busy: boolean;
  kbId: string;
  add: () => void;
  shelf: CoverShelf;
  inspect?: () => void;
  clearTags?: () => void;
  groupBar?: ReactNode;
  turn: string;
  history: Entry[];
  trail: Entry[];
  jump: (id: string) => void;
  latest?: string;
  thread?: string;
}) {
  const [filter, setFilter] = useState("");
  const sets = readingSets(versions, trail, thread);
  const onlyPages =
    allowPair && versions.length > 0 && versions.every(isPageFile);
  const limit = onlyPages ? 2 : 4;
  const tagged = versions.filter((v) => v.readingTag).length;
  const pick = (ids: string[]) => {
    setFilter("");
    onChange(ids, true);
  };
  const select = (id: string) =>
    onChange(
      scope.includes(id) ? scope.filter((v) => v !== id) : [...scope, id],
    );
  const filtered = versions.filter((v) =>
    [
      v.filename,
      displayInfo(v)?.publisher,
      displayInfo(v)?.version_label,
      shelf.current?.items.get(v.id)?.title.text,
      shelf.current?.items.get(v.id)?.byline.text,
    ]
      .join(" ")
      .toLowerCase()
      .includes(filter.trim().toLowerCase()),
  );
  return (
    <>
      <div className="rd-section-head">
        <h2>
          参考资料{" "}
          <button className="rd-inline rd-add" disabled={busy} onClick={add}>
            <Plus size={14} />
            添加资料
          </button>
        </h2>
        <span>
          已选 {scope.length} / {limit}
        </span>
      </div>
      <p className="rd-muted">
        {onlyPages
          ? "单选可查页，选两份可并排翻阅。"
          : allowPair && versions.some(isPageFile)
            ? "原页 PDF 可单选或选两份并排看，其他导读至多四份。"
            : versions.some(isPageFile)
              ? "原页研究每次只选一份，其他导读可选至多四份。"
              : "勾选 1 至 4 份资料，限定下一轮范围。"}
      </p>
      {(inspect || !!tagged) && (
        <div className="rd-heading-action">
          {inspect && (
            <button
              type="button"
              className="rd-inline"
              disabled={busy}
              onClick={inspect}
            >
              <FileSearch size={14} />
              按原文分组
            </button>
          )}
          {!!tagged && clearTags && (
            <button
              type="button"
              className="rd-inline"
              disabled={busy}
              onClick={clearTags}
            >
              清除分组 · {tagged}
            </button>
          )}
        </div>
      )}
      {groupBar}
      {sets.length > 0 && (
        <div className="rd-set-list" role="group" aria-label="成组选择资料">
          {sets.slice(0, 4).map((s) => (
            <button
              key={s.ids.join(",")}
              type="button"
              className="rd-set"
              title={s.detail}
              disabled={busy}
              data-source={s.source}
              aria-pressed={scope.join(",") === s.ids.join(",")}
              onClick={() => pick(s.ids)}
            >
              {s.source === "history" ? (
                <History size={13} />
              ) : (
                <Columns2 size={13} />
              )}
              <span>{s.label}</span>
              <b>{s.ids.length}</b>
            </button>
          ))}
        </div>
      )}
      {versions.length > 4 && (
        <label className="rd-filter">
          <Search size={15} />
          <input
            type="search"
            placeholder="搜索标题、机构"
            aria-label="筛选参考资料"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
          />
        </label>
      )}
      <CoverBar shelf={shelf} filtered={filtered} busy={busy} />
      <div className="rd-doclist">
        {filtered.map((v) => {
          const m = displayInfo(v);
          const n = scope.indexOf(v.id);
          const card = shelf.current?.items.get(v.id);
          return (
            <ShelfItem file={v} card={card} key={v.id}>
              <label
                className={"rd-check" + (n >= 0 ? " on" : "")}
                title={v.filename}
              >
                <input
                  type="checkbox"
                  checked={n >= 0}
                  disabled={busy || (n < 0 && scope.length >= limit)}
                  onChange={() => select(v.id)}
                  aria-label={v.filename + " · v" + v.sequence}
                  aria-description={
                    card ? card.byline.text + ", " + card.title.text : undefined
                  }
                />
                <span aria-hidden="true" className="rd-check-box">
                  {n >= 0 ? <Check size={13} /> : null}
                </span>
                <div className="rd-record">
                  <div className="rd-record-label">
                    {n >= 0 && <b>{String.fromCharCode(65 + n)}</b>}
                    {isPageFile(v)
                      ? "PDF 原页"
                      : card
                        ? names(v)
                        : v.readingTag
                          ? "按原文 · " + kindName(v.readingTag.kind)
                          : m?.version_label ||
                            v.filename.split(".").at(-1)?.toUpperCase()}{" "}
                    <span>· v{v.sequence}</span>
                  </div>
                  {card ? (
                    <ShelfTitle card={card} />
                  ) : (
                    <strong>
                      {(m?.kind === "VENDOR_CONTRIBUTION" && m.publisher) ||
                        names(v)}
                    </strong>
                  )}
                  {card === null && (
                    <span className="rd-doc-desc">未核实完整题头</span>
                  )}
                  {m?.kind === "VENDOR_CONTRIBUTION" && (
                    <span className="rd-doc-desc">{names(v)}</span>
                  )}
                  {m?.kind &&
                    m.kind !== "UNCLASSIFIED" &&
                    m.kind !== "VENDOR_CONTRIBUTION" && (
                      <span className="rd-doc-desc">
                        {kindName(m.kind)}
                        {m.publisher ? " · " + m.publisher : ""}
                      </span>
                    )}
                </div>
              </label>
            </ShelfItem>
          );
        })}
        {!filtered.length && (
          <p className="rd-empty-note">
            {versions.length ? "未找到匹配资料。" : "还没有可阅读的版本。"}
          </p>
        )}
      </div>
      <div className="rd-manage">
        <Link className="rd-inline" to={`/documents?kb=${kbId}`}>
          <FolderOpen size={14} />
          管理资料 <ArrowUpRight size={13} />
        </Link>
        <button disabled={!scope.length || busy} onClick={() => onChange([])}>
          清空选择
        </button>
      </div>
      <div className="rd-recent">
        <div className="rd-section-head">
          <h2>
            <History size={16} />
            最近导读
          </h2>
        </div>
        <div className="rd-recent-list">
          {history.slice(0, 12).map((item) => (
            <button
              key={item.id}
              disabled={busy}
              aria-current={
                item.id === turn || thread === item.thread_id
                  ? "true"
                  : undefined
              }
              onClick={() => jump(item.id)}
            >
              {item.parent_id && item.title !== item.question && (
                <span className="rd-recent-scope" title={item.title}>
                  {item.title}
                </span>
              )}
              <span title={item.question}>{item.question}</span>
              <small>
                {item.source_count} 份资料 ·{" "}
                {item.id === latest
                  ? "当前记录"
                  : new Date(item.created_at).toLocaleDateString("zh-CN", {
                      month: "short",
                      day: "numeric",
                      hour: "2-digit",
                      minute: "2-digit",
                      hour12: false,
                    })}
              </small>
            </button>
          ))}
          {history.length === 0 && (
            <p className="rd-muted">提问后，导读记录将保存在这里。</p>
          )}
        </div>
      </div>
    </>
  );
}

function Welcome({
  browse,
  spread,
  allowPair,
  pair,
  pages,
  sheet,
  count,
  fill,
  versions,
  add,
  example,
  group,
  table,
  busy,
}: {
  pages: boolean;
  allowPair: boolean;
  browse?: () => void;
  spread?: { open: () => void; drafted: boolean };
  pair?: Originals;
  table?: { ready: boolean; open: () => void };
  group?: () => void;
  count: number;
  example: () => void;
  sheet: boolean;
  fill: (v: string) => void;
  versions: Version[];
  add: () => void;
  busy: boolean;
}) {
  if (pair)
    return (
      <section className="rd-welcome rd-pair-welcome">
        <div className="rd-hero-symbol">
          <Columns2 size={32} />
        </div>
        <div className="rd-kicker">CITEWEAVE · 双文档原页</div>
        <h1>{count ? "想把哪两处放在一起看？" : "先看原件，再留下判断"}</h1>
        <div className="rd-pair-files">
          {pair.map((v, i) => (
            <div key={v.id}>
              <b>{i ? "B" : "A"}</b>
              <span>{v.filename}</span>
              <small>
                v{v.sequence} · {v.page_count} 页
              </small>
            </div>
          ))}
        </div>
        {browse && (
          <button
            type="button"
            className="rd-primary rd-browse-pair"
            disabled={busy}
            onClick={browse}
          >
            <Columns2 size={17} />
            {count ? "先并排翻阅" : "并排翻阅这两份"}
            <ArrowRight size={16} />
          </button>
        )}
        <p>
          {count
            ? "也可以写下位置，如「A 的图 2 和 B 的第 3 页」。页码从 PDF 首页算起。"
            : "单选一份按词查页，或一起打开，在原件上框出需要比较的条件和结果。"}
        </p>
        <p>这里不自动回答。只有主动保存才会留下阅读记录。</p>
      </section>
    );
  if (pages)
    return (
      <section className="rd-welcome">
        <div className="rd-hero-symbol">
          <FileSearch size={32} />
        </div>
        <div className="rd-kicker">CITEWEAVE · PDF 原页研究</div>
        <h1>
          {count === 1
            ? "想核实哪一条结果？"
            : allowPair
              ? "选择要看的原件"
              : "先单独选一份原页 PDF"}
        </h1>
        <p>
          {count === 1
            ? "写下问题，按原文词查页。把表头和读数框在一起，保存到研究议题，下次直接回看。"
            : allowPair
              ? "选择一份原页 PDF 按词查页，或任选两份原页 PDF 并排翻阅。"
              : "每次核对一个文件版本。要跨文献研究，可以把各处标记存进同一议题。"}
        </p>
        {spread && (
          <>
            <button
              type="button"
              className="rd-primary rd-browse-pair"
              disabled={busy}
              onClick={spread.open}
            >
              <Columns2 size={17} />
              {spread.drafted ? "按问题对照两处" : "并排看这篇的两处"}
              <ArrowRight size={16} />
            </button>
            <p>先翻阅，也可以写下两个位置，如「图 2 和表 1」。收录时才保存。</p>
          </>
        )}
        <p>此模式由你核对原件并记录判断，不生成答案。</p>
      </section>
    );
  return (
    <section className="rd-welcome">
      <div className="rd-hero-symbol">
        {sheet || table ? <Table2 size={32} /> : <BookOpen size={32} />}
      </div>
      <div className="rd-kicker">CITEWEAVE · 文档导读</div>
      <h1>
        {table
          ? table.ready
            ? "已选好两组记录"
            : "两次测试能直接比吗？"
          : sheet
            ? "想查表里的哪一项？"
            : versions.length
              ? "想从资料里了解什么？"
              : "先添加一份资料"}
      </h1>
      {table ? (
        <>
          <p>
            {table.ready
              ? "核对下方问题后发送。每个条件、读数和差值都能回到两份原表。"
              : "先在两份记录中各选一组数据。勾选需要核对的测试条件，再决定要算哪些差值。"}
          </p>
          <button
            type="button"
            className="rd-small rd-add-main"
            disabled={busy}
            onClick={table.open}
          >
            <Columns2 size={16} />
            {table.ready ? "检查所选记录" : "选择两组数据"}
            <ArrowRight size={15} />
          </button>
        </>
      ) : sheet ? (
        <>
          <p>
            用第一列的名称提问，也可以同时比较几行。点击结果里的格子，回到原表核实。
          </p>
          <button
            className="rd-small rd-add-main"
            disabled={busy}
            onClick={() => fill("查看整张表")}
          >
            <Table2 size={16} />
            查看整张表
            <ArrowRight size={15} />
          </button>
        </>
      ) : versions.length ? (
        <>
          <p>
            {count > 1
              ? "已选择 " +
                count +
                " 份资料。可以直接比较，也可以只问其中的一个主题。"
              : "先读一份材料，再加入其他来源做比较。点击每一条依据，就能核对原文。"}
          </p>
          {group && (
            <button
              className="rd-small rd-add-main"
              disabled={busy}
              onClick={group}
            >
              <Columns2 size={16} /> 核对分组，选择先读的文件{" "}
              <ArrowRight size={15} />
            </button>
          )}
          <div className="rd-prompts">
            {tasks.map(({ label, info, question, Icon }) => (
              <button
                key={label}
                onClick={() => fill(question)}
                disabled={busy}
              >
                <Icon size={21} />
                <strong>
                  {label}
                  <ArrowUpRight size={15} />
                </strong>
                <span>{info}</span>
              </button>
            ))}
          </div>
        </>
      ) : (
        <>
          <p>
            上传 PDF、Word 或
            Excel。准备完成后，可以整理重点、比较资料并核对出处。
          </p>
          <div className="rd-start-actions">
            <button
              className="rd-small rd-add-main"
              onClick={add}
              disabled={busy}
            >
              选择文件开始导读 <ArrowRight size={15} />
            </button>
            <button
              type="button"
              className="rd-small"
              onClick={example}
              disabled={busy}
            >
              <Columns2 size={15} /> 试读两份会议纪要
            </button>
          </div>
        </>
      )}
    </section>
  );
}

function Timeline({
  turns,
  turn,
  jump,
  reset,
  busy,
}: {
  turns: Entry[];
  turn: string;
  jump: (turn: string) => void;
  reset: () => void;
  busy: boolean;
}) {
  const active = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    active.current?.scrollIntoView?.({ inline: "nearest", block: "nearest" });
  }, [turn, turns.length]);
  return (
    <div className="rd-time">
      <nav aria-label="阅读历程">
        {turns.map((x, i) => (
          <button
            disabled={busy}
            key={x.id}
            ref={turn === x.id ? active : undefined}
            onClick={() => jump(x.id)}
            aria-current={turn === x.id ? "step" : undefined}
            title={x.question}
          >
            <span>{String(i + 1).padStart(2, "0")}</span>
            {turns.some(
              (other) => other.id !== x.id && other.title === x.title,
            ) ? (
              <span className="rd-step-name">{x.question}</span>
            ) : (
              x.title
            )}
          </button>
        ))}
      </nav>
      <button className="rd-small" disabled={busy} onClick={reset}>
        <Plus size={15} />
        新导读
      </button>
    </div>
  );
}

function Composer({
  pair,
  paperNotice,
  comparison,
  pages,
  studyOption,
  revisionOption,
  picking,
  prepared,
  reply,
  topicsEnabled,
  canExplain,
  canSkim,
  offer,
  selectedKb,
  scope,
  versions,
  turn,
  result,
  busy,
  send,
  text,
  edit,
  input,
  disabled,
  open,
}: {
  pair?: boolean;
  paperNotice?: string;
  comparison?: { page: number; cancel: () => void };
  pages: boolean;
  studyOption?: StudyOption;
  revisionOption?: RevisionOption;
  picking?: {
    head: string;
    recover: boolean;
    select: (pick: PendingQuestion) => void;
  };
  prepared?: {
    pick: PendingQuestion;
    cancel: () => void;
    valid: boolean;
    locked: boolean;
  };
  reply?: { question: string; cancel: () => void };
  topicsEnabled: boolean;
  canExplain: boolean;
  canSkim: boolean;
  offer: ScopeOffer | null;
  selectedKb?: string;
  scope: string[];
  versions: Version[];
  turn: string;
  result?: Result;
  busy: boolean;
  send: (v: string, consented?: string[]) => void;
  text: string;
  edit: (v: string) => void;
  input: React.RefObject<HTMLTextAreaElement | null>;
  disabled: boolean;
  open: () => void;
}) {
  const choose = (value: string) => {
    edit(value);
    input.current?.focus();
  };
  const preview = useRef<HTMLElement>(null);
  const [dismissed, dismiss] = useState("");
  const offerId = offer
    ? JSON.stringify([turn, scope, text, offer.rows.map((v) => v.id)])
    : "";
  const proposal = offerId !== dismissed ? offer : null;
  const retain = () => {
    dismiss(offerId);
    input.current?.focus();
  };
  const ask = (e: FormEvent) => {
    e.preventDefault();
    if (proposal) {
      preview.current?.focus();
      return;
    }
    if (!disabled && !busy && !paperNotice && text.trim() && scope.length)
      send(text);
  };
  const meta = new Map(
    versions.map((v) => [v.id, displayInfo(v)?.version_label || names(v)]),
  );
  const before = result?.reading.request.version_ids;
  const changed =
    !!before &&
    (scope.length !== before.length || before.some((id, i) => id !== scope[i]));
  const choice = changed ? undefined : result?.reading.choice;
  const only = choice?.version_id;
  const selected =
    only && scope.includes(only)
      ? String.fromCharCode(65 + scope.indexOf(only))
      : undefined;
  const activeGroup = choice?.group
    ?.filter((id) => scope.includes(id))
    .map((id) => String.fromCharCode(65 + scope.indexOf(id)))
    .join("、");
  const unresolved = choice?.state === "unclear";
  const prefix = "全部资料都看，";
  const why =
    canExplain && result && !reply && !changed && allReasons(result.reading)
      ? result.reading.documents.length === 1
        ? "他们为什么这样建议？"
        : "各家提出这些建议的理由是什么？"
      : undefined;
  const skim =
    canSkim &&
    topicsEnabled &&
    !disabled &&
    !busy &&
    !reply &&
    result &&
    before?.length === 1 &&
    result.reading.documents.length === 1 &&
    result.reading.documents[0].source.version_id === before[0] &&
    result.reading.documents[0].source.format === "DOCX";
  const browse =
    topicsEnabled &&
    result &&
    !disabled &&
    !busy &&
    !changed &&
    !proposal &&
    canCompareProposals(result.reading, scope, versions);
  return (
    <div className="rd-compose">
      {!prepared &&
      (!reply || picking) &&
      !proposal &&
      !changed &&
      result &&
      (picking ||
        skim ||
        browse ||
        why ||
        !!result.reading.suggestions.length) ? (
        <div className="rd-follow" aria-label="追问建议">
          {skim && (
            <ResearchButton
              key={"skim-" + result.reading.id}
              kb={result.reading.kb_id}
              turn={result.reading.id}
              reading={result.reading}
              evolution
              single
              browse
              direct="skim"
            />
          )}
          {picking && (
            <ProposalQuestionButton
              key={turn + picking.head}
              view={result}
              versions={versions}
              {...picking}
            />
          )}
          {!reply && browse && (
            <TopicButton
              key={turn}
              b={result.reading}
              drafting={text.length > 0}
              choose={choose}
            />
          )}
          {!reply &&
            (why
              ? [why, ...result.reading.suggestions]
              : result.reading.suggestions
            ).map((q) => (
              <button
                key={q}
                disabled={disabled || busy}
                onClick={() => choose(q)}
              >
                <CornerDownRight size={13} />
                {q}
              </button>
            ))}
        </div>
      ) : null}
      <form onSubmit={ask} className="rd-write">
        {prepared && (
          <ChosenProposal
            pick={prepared.pick}
            cancel={prepared.cancel}
            valid={prepared.valid}
            disabled={prepared.locked || busy}
          />
        )}
        {reply && !prepared && (
          <div
            className="rd-reply-strip"
            role="group"
            aria-label="正在追问的回答"
          >
            <Reply size={17} />
            <span>
              <strong>追问这一答</strong>
              <span title={reply.question}>{reply.question}</span>
            </span>
            <small>接在最新一轮之后</small>
            <button
              type="button"
              className="rd-icon"
              aria-label="取消关联"
              disabled={busy || disabled}
              onClick={reply.cancel}
            >
              <X size={16} />
            </button>
          </div>
        )}
        {proposal && (
          <section
            key={offerId}
            ref={preview}
            className="rd-scope-offer"
            aria-label="建议的参考资料"
            role="group"
            tabIndex={-1}
            onKeyDown={(e) => {
              if (e.key === "Escape") retain();
            }}
          >
            <div className="rd-offer-copy">
              <strong>{proposal.title}</strong>
              <span>
                {proposal.source === "thread"
                  ? "来自本次对话"
                  : proposal.source === "headings"
                    ? "来自你核对的分组"
                    : "按资料类型推荐"}{" "}
                · 尚未切换
              </span>
            </div>
            <ol>
              {proposal.rows.map((v, i) => {
                const m = displayInfo(v);
                return (
                  <li key={v.id} title={v.filename + " · v" + v.sequence}>
                    <b>{String.fromCharCode(65 + i)}</b>
                    <div>
                      <span>
                        {(m?.kind === "VENDOR_CONTRIBUTION" && m.publisher) ||
                          names(v)}
                      </span>
                      <small>
                        {m?.version_label ?? v.filename} · v{v.sequence}
                      </small>
                    </div>
                  </li>
                );
              })}
            </ol>
            <div className="rd-offer-choices">
              <button
                type="button"
                className="rd-confirm"
                onClick={() =>
                  send(
                    text,
                    proposal.rows.map((v) => v.id),
                  )
                }
              >
                确认并发送 <ArrowUpRight size={15} />
              </button>
              <button type="button" className="rd-small" onClick={retain}>
                保留当前资料
              </button>
            </div>
          </section>
        )}
        {!prepared &&
          !proposal &&
          !changed &&
          (selected || activeGroup || unresolved) && (
            <div className="rd-pick-trace">
              {activeGroup && (
                <span>本轮已读 {activeGroup} · 可继续追问这几家</span>
              )}
              {selected && (
                <span>
                  继续只看 {selected} · {meta.get(only!) ?? "原文件"}
                </span>
              )}
              {unresolved &&
                scope.map((id, i) => {
                  const mark = String.fromCharCode(65 + i);
                  return (
                    <button
                      key={id}
                      type="button"
                      title={meta.get(id)}
                      disabled={disabled || busy}
                      onClick={() =>
                        choose(
                          "只看 " +
                            mark +
                            "，" +
                            text.replace(/^只看 [A-D]，|^全部资料都看，/u, ""),
                        )
                      }
                    >
                      只看 {mark}
                    </button>
                  );
                })}
              <button
                type="button"
                disabled={disabled || busy || text.startsWith(prefix)}
                onClick={() =>
                  choose(prefix + text.replace(/^只看 [A-D]，/u, ""))
                }
              >
                {text.startsWith(prefix) ? "已填入全部范围" : "改问全部资料"}
              </button>
            </div>
          )}
        <div className="rd-ask-line">
          <textarea
            ref={input}
            aria-label="导读问题"
            maxLength={1200}
            rows={2}
            value={text}
            readOnly={!!prepared}
            disabled={disabled || busy}
            onChange={(e) => {
              dismiss("");
              edit(e.target.value);
            }}
            onKeyDown={(e) => {
              if (
                e.key === "Enter" &&
                !e.shiftKey &&
                !e.nativeEvent.isComposing
              ) {
                e.preventDefault();
                e.currentTarget.form?.requestSubmit();
              }
            }}
            placeholder={
              pair
                ? "写下要核对的内容，也可指定两处原页…"
                : pages
                  ? scope.length
                    ? "写下要在原件中核实的问题…"
                    : "选中资料后，可提问或指定原页位置…"
                  : studyOption?.current
                    ? "想核对哪些差异？结果按本轮选定的记录和指标展示"
                    : revisionOption?.current
                      ? "输入一个完整编号，核对文件前后关系与状态"
                      : reply
                        ? "接着选中的回答提问…"
                        : turn
                          ? "继续追问，或换个主题…"
                          : scope.length === 1 &&
                              versions.some(
                                (v) =>
                                  v.id === scope[0] &&
                                  /\.xlsx$/i.test(v.filename),
                              )
                            ? "输入行名和想核对的字段，或先查看整张表"
                            : "例如：总结这份材料，重点看看有哪些结论？"
            }
          />
          <button
            type="submit"
            className={pair ? "rd-submit rd-pair-submit" : "rd-submit"}
            aria-label={
              busy
                ? "正在整理"
                : pair
                  ? "并排核对"
                  : proposal
                    ? "核对资料选择"
                    : "发送导读问题"
            }
            disabled={
              disabled || busy || !!paperNotice || !scope.length || !text.trim()
            }
            title={paperNotice}
          >
            {busy ? (
              <LoaderCircle className="rd-spin" size={20} />
            ) : pair ? (
              <>
                <Columns2 size={16} />
                并排核对
              </>
            ) : proposal ? (
              <ListChecks size={20} />
            ) : (
              <ArrowUp size={20} />
            )}
          </button>
        </div>
        <div className="rd-meta-line">
          <button
            type="button"
            disabled={busy || !!reply || !!prepared}
            className="rd-select"
            data-changed={changed}
            onClick={open}
          >
            <FileText size={13} />
            {scope.length
              ? (choice?.version_id || activeGroup || unresolved
                  ? "已选 "
                  : result
                    ? "下轮 "
                    : "本轮 ") +
                scope.length +
                " 份资料"
              : "选择参考资料"}
            <ChevronsUpDown size={13} />
          </button>
          {studyOption && (
            <StudyPicker
              option={studyOption}
              blocked={busy || disabled}
              key={studyOption.files.map((f) => f.id).join(":")}
            />
          )}
          {revisionOption && (
            <RevisionPicker
              option={revisionOption}
              key={revisionOption.version}
              blocked={busy || disabled}
            />
          )}
          {comparison && (
            <button
              type="button"
              className="rd-select pv-pick"
              aria-label="取消下问对照"
              title="仅用作原页核对，点击取消"
              disabled={busy}
              onClick={comparison.cancel}
            >
              对照第 {comparison.page} 页 <X size={13} />
            </button>
          )}
          {paperNotice ? (
            <span className="pv-notice" role="status">
              {paperNotice}
            </span>
          ) : (
            <span className="rd-current-files" aria-live="polite">
              {changed ? "已更改 · " : ""}
              {unresolved
                ? prepared
                  ? "将核对 " + prepared.pick.item.publisher + " 的建议"
                  : "请指定阅读范围"
                : scope.map((id) => meta.get(id) ?? "原版本").join(" · ")}
            </span>
          )}
          {pages ? (
            <span className="rd-local">仅查原页</span>
          ) : selectedKb && scope.length && !busy && !disabled ? (
            studyOption?.current ? (
              <span className="rd-local">按所选原表核对</span>
            ) : (
              <Coverage kb={selectedKb} ids={scope} byTable={!!studyOption} />
            )
          ) : (
            <span className="rd-local">
              <LockKeyhole size={12} />
              本地提取
            </span>
          )}
        </div>
      </form>
    </div>
  );
}

import type { Brief as ResearchReading } from "./service";
import { afterReceipt, useCurrentMark, type NextMark } from "./pdf-question";
const ResearchDialog = lazy(() => import("./research-dialog"));
const PdfWorkspace = lazy(() => import("./pdf-workspace"));
const PairReview = lazy(() => import("./pair-review"));
const TableReadout = lazy(() => import("./table-readout"));

function ResearchButton({
  kb,
  turn,
  reading,
  evolution,
  direct,
  single = false,
  browse,
  place,
}: {
  place?: { key: string; location: string };
  direct?: "body" | "table" | "skim";
  single?: boolean;
  browse?: boolean;
  kb: string;
  turn: string;
  reading?: ResearchReading;
  evolution: boolean;
}) {
  const [on, show] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  return (
    <>
      <button
        ref={trigger}
        type="button"
        className={
          place
            ? "cv-value-save"
            : direct
              ? "rd-small rd-source-check"
              : "rd-past-open rd-research"
        }
        aria-label={
          place
            ? "收录 " + place.location
            : direct === "skim"
              ? "首尾速读"
              : direct === "table"
                ? "找原表"
                : direct
                  ? "只查本文"
                  : "研究议题"
        }
        title={
          place
            ? "将整段原文收录到议题"
            : direct === "skim"
              ? "直接打开文首和靠后小节的原段，保留当前问答"
              : direct === "table"
                ? "查看本篇的表格及写到表号的原文"
                : direct
                  ? "只核对本轮选定的一份资料，保留原有问答"
                  : "研究议题"
        }
        aria-haspopup="dialog"
        onClick={() => show(true)}
      >
        {place ? (
          <>
            <BookMarked size={15} />
            收录此段
          </>
        ) : direct === "skim" ? (
          <>
            <BookOpen size={15} />
            首尾速读
          </>
        ) : direct === "table" ? (
          <>
            <Table2 size={16} />
            找原表
          </>
        ) : direct ? (
          <>
            <FileSearch size={16} />
            只查本文
          </>
        ) : (
          <>
            <BookMarked size={16} />
            <span>研究议题</span>
          </>
        )}
      </button>
      {on && (
        <Suspense fallback={<span role="status">正在打开…</span>}>
          <ResearchDialog
            evolution={evolution}
            direct={direct}
            initialSlot={place?.key}
            single={single}
            browse={browse}
            reading={reading}
            kb={kb}
            turn={turn}
            close={() => {
              show(false);
              trigger.current?.focus({ preventScroll: true });
            }}
          />
        </Suspense>
      )}
    </>
  );
}

export default function Reader({
  kbId,
  readerOnly,
}: {
  kbId: string;
  readerOnly?: boolean;
}) {
  const [params, setParams] = useSearchParams();
  const turn = params.get("reading") || "";
  const cache = useQueryClient();
  const kb = useQuery({
    queryKey: ["kb", kbId],
    queryFn: async () =>
      unwrap(
        await api.GET("/v1/knowledge-bases/{kb_id}", {
          params: { path: { kb_id: kbId } },
        }),
      ),
  });
  const docs = useReaderDocs(kbId);
  const rawVersions = (docs.data ?? []).flatMap((d) =>
    d.versions
      .filter((r) => r.version.status === "READY")
      .map((r) => r.version),
  );
  const current = useQuery({
    queryKey: turnKey(kbId, turn),
    queryFn: ({ signal }) => getTurn(kbId, turn, signal),
    enabled: !!turn,
    retry: false,
    gcTime: 0,
    staleTime: 15000,
    refetchOnWindowFocus: false,
  });
  const result =
    turn && !current.isError && current.data?.reading.id === turn
      ? current.data
      : undefined;
  const thread = result?.reading.thread_id;
  const features = useRuntimeCapabilities();
  const enabled = !!features.data?.reading_headers;
  const [tags, remember] = useState<{
    kb: string;
    thread?: string;
    revision?: string;
    tags: ReadingTag[];
  } | null>(null);
  const [inspecting, inspect] = useState<{
    kb: string;
    files: Version[];
    turn: string;
    restore?: { checks: GroupCheck[]; revision: string };
  } | null>(null);
  const history = useQuery({
    queryKey: recentKey(kbId),
    queryFn: () => recents(kbId),
    retry: false,
  });
  const trail = useQuery({
    queryKey: threadKey(kbId, thread),
    queryFn: () => recents(kbId, thread),
    enabled: !!thread,
    retry: false,
  });
  const latest = trail.data?.[0];
  const stale = !!result && !!latest && latest.id !== turn;
  const allowReply = !!features.data?.reading_explicit_replies;
  // Keep the displayed reading in place. A refresh of the timeline must not
  // silently change the write parent of an in-progress reply.
  const [reply, link] = useState<{ turn: string; head: string } | null>(null);
  const kept = useSavedGroup(
    kbId,
    thread,
    turn,
    enabled &&
      (!stale ||
        (allowReply && !!result?.reading.request.header_checks?.length)) &&
      (!!result?.reading.request.header_checks?.length ||
        rawVersions.some(canInspect)),
  );
  const remembered = kept.state;
  const belongs =
    tags?.kb === kbId && tags.thread === thread && (!turn || !!thread);
  const local =
    belongs && (!tags.revision || tags.revision === remembered?.revision)
      ? tags.tags
      : null;
  const forgotten = !!remembered?.revision && remembered.checks?.length === 0;
  const savedTags = local ?? (forgotten ? [] : reopenTags(result?.reading));
  const versions = enabled ? bindTags(rawVersions, savedTags) : rawVersions;
  const preserved = remembered?.checks ?? [];
  const restoreFiles = groupFiles(preserved, rawVersions);
  const activeGroup =
    preserved.length > 0 && matchesGroup(preserved, savedTags);
  const nav = useLocation();
  const initial = !turn ? firstPair(nav.state, kbId) : null;
  const tour = features.data?.reading_scoped_guides
    ? practiceStep(nav.state, kbId, turn)
    : null;
  const [paperNotice, setPaperNotice] = useState<string>();
  const [pickedMark, chooseMark] = useState<NextMark>();
  const [manual, setManual] = useState<{
    turn: string;
    ids: string[];
    order?: string[];
    trial?: boolean;
  } | null>(initial);
  const [pairStudy, pairUp] = useState<import("./pair-review").Review>();
  const [pairedTopic, inspectPair] = useState<{
    kb: string;
    id: string;
    turn: string;
  }>();
  function change(next: typeof manual) {
    pairUp(undefined);
    chooseMark(undefined);
    setManual(next);
  }
  const [pendingPick, prepare] = useState<PendingQuestion>();
  const [typed, edit] = useState(
    initial ? trials[initial.collection].question : "",
  );
  const [visible, toggle] = useState(false);
  const [adding, setAdding] = useState<"files" | "example" | null>(null);
  const add = () => {
    picker.current?.close();
    setAdding("files");
  };
  const picker = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const studyButton = useRef<HTMLButtonElement>(null);
  const [study, setStudy] = useState<{ scope: string; choice: Study }>();
  const [revision, setRevision] = useState<{
    scope: string;
    columns: Columns;
  }>();
  const receipt = useRef<{ intent: string; key: string } | null>(null);
  const locked = useRef(false);
  const focus = useRef<HTMLElement>(null);
  const invalidPair =
    !turn &&
    manual?.trial &&
    !(manual.order ?? manual.ids).every((id) =>
      versions.some((v) => v.id === id),
    );
  const scope =
    manual && manual.turn === turn
      ? invalidPair
        ? []
        : manual.ids
      : (result?.reading.request.version_ids ??
        (turn ? [] : versions.length === 1 ? [versions[0].id] : []));
  const pages = versions.some((v) => scope.includes(v.id) && isPageFile(v));
  const selectedMark = useCurrentMark(result?.reading, pickedMark);
  const comparison =
    selectedMark &&
    features.data?.reading_pdf_check &&
    pages &&
    pickedMark &&
    pickedMark.from === turn &&
    scope.length === 1 &&
    pickedMark.version === scope[0]
      ? pickedMark
      : undefined;
  const [place, rememberPage] = useState<import("./pdf-area-data").Place>();
  const pairFeature =
    !docs.isError &&
    !kb.isError &&
    !!features.data?.reading_pdf_pairs &&
    features.data.reading_pdf_areas &&
    features.data.reading_research;
  const allowPair = !turn && pairFeature;
  const enhanced = !!pairFeature && !!features.data?.reading_pdf_spreads;
  const single = enhanced ? spreadFile(kbId, scope, versions) : undefined;
  const pair = allowPair ? pageFiles(kbId, scope, versions) : undefined;
  const pageShelf =
    !!allowPair &&
    !scope.length &&
    !!versions.length &&
    versions.every(isPageFile);
  const pageBlocked =
    pages && !pair && (scope.length !== 1 || !features.data?.reading_pdf_areas);
  function jump(
    id: string,
    practice?: ReturnType<NonNullable<typeof tour>["after"]>,
    view?: ReturnType<typeof afterReceipt>,
  ) {
    prepare(undefined);
    link(null);
    inspect(null);
    change(null);
    setParams(
      id ? { ask: "read", reading: id } : { ask: "read" },
      practice || view ? { state: practice ?? view } : undefined,
    );
    toggle(false);
    setRecovered("");
    setRevision(undefined);
    setStudy(undefined);
    edit("");
    receipt.current = null;
    send.reset();
    if (focus.current) focus.current.scrollTop = 0;
    picker.current?.close();
  }
  const [recovered, setRecovered] = useState("");
  const send = useMutation({
    mutationFn: (action: Parameters<typeof deliver>[1]) =>
      deliver(kbId, action),
    retry: false,
    onSuccess: async ({ result: r, recovered: restored }) => {
      const b = r.reading;
      await cache.cancelQueries({ queryKey: recentKey(kbId) });
      cache.setQueryData(turnKey(kbId, b.id), r);
      cache.setQueryData<Entry[]>(threadKey(kbId, b.thread_id), (rows) =>
        withReceipt(rows, b, true),
      );
      cache.setQueryData<Entry[]>(recentKey(kbId), (rows) =>
        withReceipt(rows, b, false),
      );
      // A grouping chosen before the first question belongs only to the
      // conversation that actually committed it, never to another history.
      remember((current) =>
        current?.kb === kbId &&
        (current.thread ?? null) === (b.request.thread_id ?? null)
          ? { ...current, thread: b.thread_id }
          : current,
      );
      jump(
        b.id,
        tour?.after(b.id, b.request.version_ids, b.request.question),
        afterReceipt(b, comparison),
      );
      setRecovered(restored ? b.id : "");
      void cache.invalidateQueries({ queryKey: recentKey(kbId) });
    },
    onError: () => {
      void cache.invalidateQueries({ queryKey: recentKey(kbId) });
    },
    onSettled: () => {
      locked.current = false;
    },
  });
  const busy = send.isPending || kept.pending;
  const checkingGroup =
    enabled &&
    !!result?.reading.request.header_checks?.length &&
    local === null &&
    kept.loading &&
    !kept.state;
  const blocked = !!turn && (!result || !latest || checkingGroup);
  const canReply =
    allowReply &&
    stale &&
    !!latest &&
    !!result &&
    !blocked &&
    !trail.isError &&
    !docs.isError &&
    result.reading.focus.purpose !== "clarify" &&
    !!result.reading.references.length &&
    manual?.turn !== turn &&
    scope.every((id) => versions.some((v) => v.id === id)) &&
    (!result.reading.request.header_checks?.length ||
      (enabled &&
        !kept.error &&
        !forgotten &&
        !kept.loading &&
        (!remembered?.revision ||
          (remembered.checks &&
            matchesGroup(
              remembered.checks,
              result.reading.request.header_checks,
            ))) &&
        headerIdentity({
          ...result.reading.request,
          ...continuationChecks(scope, versions, result.reading.request),
        }) === headerIdentity(result.reading.request)));
  const replying =
    !!canReply && !!reply && reply.turn === turn && reply.head === latest?.id;
  // A picked E-label belongs to this exact answer. Never copy it as loose
  // text to a newer turn, another tab or a changed set of documents.
  const pick =
    pendingPick?.turn === turn &&
    pendingPick.source.kb_id === kbId &&
    pendingPick.head === latest?.id &&
    (!stale || replying)
      ? pendingPick
      : undefined;
  const draft = pick?.question ?? typed;
  const offer =
    !pages &&
    !pick &&
    result &&
    thread &&
    !blocked &&
    !busy &&
    !stale &&
    !send.error &&
    !docs.isError &&
    !trail.isError &&
    manual?.turn !== turn
      ? scopeOffer(draft, scope, versions, trail.data ?? [], thread, turn)
      : null;
  // Consent belongs to one draft and one ordered version selection. Never
  // carry it to a new thread, a target proposal or a suggested source change.
  const selectionScope = JSON.stringify([kbId, turn, scope]);
  const studyFiles = scope.flatMap((id) =>
    versions.filter(
      (v) => v.id === id && v.source_format === "DOCX" && v.status === "READY",
    ),
  );
  const allowStudy =
    !!features.data?.reading_study_comparisons &&
    !pick &&
    !replying &&
    scope.length > 0 &&
    scope.length <= 2 &&
    studyFiles.length === scope.length;
  const chosenStudy =
    allowStudy && study?.scope === selectionScope ? study.choice : undefined;
  const allowRevision =
    !!features.data?.reading_revision_links &&
    !pick &&
    !replying &&
    scope.length === 1 &&
    versions.some((v) => v.id === scope[0] && v.source_format === "XLSX");
  const columns =
    allowRevision && revision?.scope === selectionScope
      ? revision.columns
      : undefined;
  const makeRequest = (value: string, consented?: string[]): ReadRequest => {
    const chosen = consented ?? scope;
    return {
      ...continuationChecks(
        chosen,
        versions,
        enabled &&
          !consented &&
          local === null &&
          !forgotten &&
          !kept.error &&
          manual?.turn !== turn
          ? result?.reading.request
          : undefined,
      ),
      question: value,
      version_ids: chosen,
      ...(chosenStudy && !consented
        ? { study: chosenStudy, header_checks: undefined }
        : {}),
      ...(columns && !consented
        ? { revision_columns: columns, header_checks: undefined }
        : {}),
      thread_id: thread ?? null,
      expected_head: replying ? reply.head : (result?.reading.id ?? null),
      ...(replying || (pick && pick.source.id !== turn)
        ? {
            reply_to: pick?.source.id ?? turn,
            header_checks: result?.reading.request.header_checks,
          }
        : {}),
    };
  };
  const pickScope =
    !!features.data?.reading_proposal_reasons &&
    !!result &&
    !!latest &&
    (!stale || canReply) &&
    !blocked &&
    manual?.turn !== turn &&
    !docs.isError &&
    !trail.isError &&
    !kept.error &&
    scope.every((id) =>
      versions.some((v) => v.id === id && v.status === "READY"),
    ) &&
    !(
      result.reading.request.header_checks?.length &&
      (forgotten ||
        kept.loading ||
        (!!remembered?.revision &&
          (!remembered.checks ||
            !matchesGroup(
              remembered.checks,
              result.reading.request.header_checks,
            ))))
    );
  const picking =
    pickScope && latest && !busy && !draft && !send.error
      ? {
          head: latest.id,
          recover: allowReply,
          select: (chosen: PendingQuestion) => {
            if (
              locked.current ||
              typed ||
              chosen.turn !== turn ||
              chosen.head !== latest.id
            )
              return;
            if (stale && !replying) link({ turn, head: latest.id });
            prepare({ ...chosen, linkedHere: stale && !replying });
            requestAnimationFrame(() => input.current?.focus());
          },
        }
      : undefined;
  const validPick =
    !pick ||
    (!!pickScope &&
      !!result &&
      (pick.source.id === latest?.id || allowReply) &&
      stillBound(pick, result.reading, makeRequest(draft)));
  const ask = (value: string, consented?: string[]) => {
    if (
      locked.current ||
      !scope.length ||
      !value.trim() ||
      paperNotice ||
      (stale && !replying) ||
      blocked ||
      (turn && !result)
    )
      return;
    if (holdForCheck || !validPick || (pick && (value !== draft || consented)))
      return;
    if (pair) {
      if (!busy && !consented && !pick && value === draft)
        pairUp({ files: pair, question: value.trim() });
      return;
    }
    if (pageBlocked) return;
    if (consented) {
      if (
        !offer ||
        value !== draft ||
        offer.rows.map((v) => v.id).join() !== consented.join()
      )
        return;
      // Explicit choice survives a failed POST. Only a checked receipt
      // can change the thread head or replace the previous answer.
      change({ turn, ids: consented, order: consented });
    }
    const body = makeRequest(value, consented);
    const intent = JSON.stringify(body);
    if (receipt.current?.intent !== intent)
      receipt.current = { intent, key: crypto.randomUUID() };
    locked.current = true;
    send.mutate(
      send.error instanceof UnverifiedReceipt &&
        JSON.stringify(send.error.request) === intent
        ? send.error
        : { body, key: receipt.current.key },
    );
  };
  const problem =
    send.error ??
    current.error ??
    docs.error ??
    kb.error ??
    trail.error ??
    history.error;
  const awaitingCheck =
    problem instanceof UnverifiedReceipt ||
    problem instanceof UnconfirmedReading;
  // Check the original identity before allowing a second submission. Do not
  // infer that a changed thread head is an acknowledgement for this request.
  const holdForCheck =
    problem instanceof UnverifiedReceipt ||
    (problem instanceof UnconfirmedReading && !problem.checked);
  const carryDraft = stale && !!typed.trim() && !awaitingCheck;
  const conflict = stale && problem?.message === "reading_stale_head";
  const available = scope.every((id) => versions.some((v) => v.id === id));
  const draftSources =
    carryDraft || (stale && awaitingCheck)
      ? scope
          .map((id) => {
            const v = versions.find((item) => item.id === id);
            return v
              ? (displayInfo(v)?.version_label || names(v)) +
                  " · v" +
                  v.sequence
              : "资料版本不可用";
          })
          .join("、")
      : "";
  const acceptedSources = result?.reading.documents
    .map(
      ({ source: s }) => (s.version_label || s.filename) + " · v" + s.sequence,
    )
    .join("、");
  // On a confirmed empty lookup, keep retry bound to the original selection,
  // including the ordered header checks, thread head and optional reply.
  const retry =
    problem instanceof UnconfirmedReading &&
    problem.checked &&
    !blocked &&
    (!stale || replying) &&
    available &&
    problem.kb === kbId &&
    receipt.current?.key === problem.attempt.key &&
    receipt.current.intent === JSON.stringify(makeRequest(draft))
      ? problem.attempt
      : null;
  const displayOrder =
    (manual?.turn === turn ? manual.order : undefined) ??
    result?.reading.request.version_ids;
  const selectedSources = scope.flatMap((id) =>
    versions.filter((v) => v.id === id && canInspect(v)),
  );
  const group =
    enabled && selectedSources.length && !stale && !blocked
      ? () => {
          picker.current?.close();
          inspect({ kb: kbId, files: selectedSources, turn });
        }
      : undefined;
  const shelf = useFileCovers(
    kbId,
    versions,
    Boolean(
      enabled &&
      features.data?.reading_cover_previews &&
      !docs.isError &&
      !kb.isError,
    ),
  );
  const listed = inReadingOrder(versions, displayOrder);
  // Only offer the whole folder when both identities are visible here.
  // Never fill a partial selection, or take a question meant for another scope.
  const preview =
    pageShelf && listed.length === 2 && !draft.trim() && !manual?.trial
      ? pageFiles(
          kbId,
          listed.map((v) => v.id),
          versions,
        )
      : undefined;
  const originals = pair ?? preview;
  const readSpread =
    single &&
    !pick &&
    !holdForCheck &&
    !paperNotice &&
    !blocked &&
    !stale &&
    !awaitingCheck &&
    !manual?.trial
      ? (origin?: { id: string; page: number }) => {
          if (locked.current || busy || (origin?.id ?? "") !== turn) return;
          if (
            origin &&
            (!result ||
              trail.isError ||
              result.reading.id !== origin.id ||
              result.reading.request.version_ids.length !== 1 ||
              result.reading.request.version_ids[0] !== single[0].id ||
              result.reading.documents[0]?.source.source_sha256 !==
                single[0].source_sha256)
          )
            return;
          pairUp({
            files: single,
            question:
              origin && result ? result.reading.request.question : draft.trim(),
            origin,
          });
        }
      : undefined;
  const browse =
    originals &&
    !draft.trim() &&
    !pick &&
    !holdForCheck &&
    !paperNotice &&
    !blocked &&
    !stale &&
    !awaitingCheck
      ? () => {
          if (locked.current || busy) return;
          if (preview)
            change({
              turn,
              ids: preview.map((v) => v.id),
              order: displayOrder,
            });
          pairUp({ files: originals, question: "" });
        }
      : undefined;
  const library = (
    <Library
      allowPair={!!allowPair}
      shelf={shelf}
      versions={listed}
      scope={scope}
      busy={busy || holdForCheck || replying || !!pick}
      kbId={kbId}
      add={add}
      inspect={group}
      clearTags={
        activeGroup ? undefined : () => remember({ kb: kbId, thread, tags: [] })
      }
      groupBar={
        !stale &&
        !blocked &&
        enabled && (
          <GroupBar
            group={kept}
            tags={local ?? []}
            disabled={busy || holdForCheck || !!pick}
            available={!!restoreFiles.length}
            changed={(selected, revision) =>
              remember({
                kb: kbId,
                thread,
                tags: selected,
                revision: revision ?? undefined,
              })
            }
          />
        )
      }

      onChange={(ids, isBatch) =>
        change({ turn, ids, order: isBatch ? ids : displayOrder })
      }
      history={history.data ?? []}
      trail={trail.data ?? []}
      jump={jump}
      turn={turn}
      latest={latest?.id}
      thread={thread}
    />
  );
  const resumeWithSources = (question?: string) => {
    if (!result || !latest || !stale || busy || awaitingCheck) return;
    if (!scope.length) return;
    const ids = [...scope];
    jump(latest.id);
    change({ turn: latest.id, ids, order: ids });
    // Copy only the visible selection. Recover a topic at submit time
    // from the current chain. A later clear remains effective.
    edit(
      question ??
        "回到之前那" + ["", "一", "两", "三", "四"][ids.length] + "份资料，",
    );
  };
  const open = () => {
    toggle(true);
    picker.current?.showModal();
  };
  function reset() {
    const ids = [...scope];
    jump("");
    change({ turn: "", ids, order: ids });
    remember(null);
  }
  return (
    <div className="rd-desk">
      <aside className="rd-sidebar" aria-label="资料与记录">
        <div className="rd-kb">
          <FolderOpen size={17} />
          <strong>{kb.data?.name || "正在打开…"}</strong>
        </div>
        {library}
      </aside>
      <section className="rd-main">
        <div className="rd-top">
          <button className="rd-small rd-mobile-sources" onClick={open}>
            <FolderOpen size={15} />
            {scope.length} 份资料
          </button>
          <div className="rd-views">
            <span>
              <BookOpen size={16} />
              导读与比较
            </span>
            {!readerOnly && (
              <Link to={`/kb/${kbId}`}>
                <MessageSquareText size={16} />
                会话问答
              </Link>
            )}
          </div>
          {features.data?.reading_research && (
            <ResearchButton
              key={`research-${kbId}-${turn}`}
              reading={result?.reading}
              evolution={!!features.data?.reading_topic_evolution}
              browse={!!features.data?.reading_section_browse}
              single={!!features.data?.reading_source_checks}
              kb={kbId}
              turn={
                result?.reading.documents[0]?.source.review_pages
                  ? ""
                  : (result?.reading.id ?? "")
              }
            />
          )}
          <PastButton
            key={kbId}
            kb={kbId}
            thread={thread}
            turn={turn}
            versions={versions}
          />
          <button
            className="rd-icon rd-mobile-sources"
            aria-label="新建导读"
            onClick={reset}
            disabled={busy}
          >
            <Plus size={17} />
          </button>
          <span className="rd-local-top">
            <LockKeyhole size={13} />
            {readerOnly ? "本机导读 · CPU" : "原文仅在本机处理"}
          </span>
        </div>
        {turn && (
          <Timeline
            turns={[...(trail.data ?? [])].reverse()}
            turn={turn}
            jump={jump}
            reset={reset}
            busy={busy}
          />
        )}
        {tour?.item &&
          result &&
          !blocked &&
          !stale &&
          !busy &&
          !problem &&
          !replying &&
          !pick &&
          !draft &&
          !docs.isError &&
          !trail.isError &&
          manual?.turn !== turn &&
          !preserved.length &&
          tour.order.every((id) => versions.some((v) => v.id === id)) && (
            <div className="rd-practice">
              <span>试读下一问</span>
              <button
                type="button"
                onClick={() => {
                  if (locked.current || !tour.item) return;
                  change({ turn, ids: tour.ids, order: tour.order });
                  edit(tour.item.question);
                  input.current?.focus();
                }}
              >
                <span>
                  {tour.item.scope} · {tour.item.question}
                </span>
                <span>
                  填入问题 <CornerDownRight size={14} aria-hidden="true" />
                </span>
              </button>
            </div>
          )}
        <section
          ref={focus}
          className="rd-scroll"
          tabIndex={-1}
          aria-label="导读正文"
        >
          {docs.isPending || (turn && current.isPending) ? (
            <div role="status" className="rd-loading">
              正在核对资料与历史…
            </div>
          ) : result?.reading.documents[0]?.source.review_pages ? (
            <Suspense fallback={<p role="status">核对原件…</p>}>
              <PdfWorkspace
                key={result.reading.id}
                reading={result.reading}
                spread={
                  readSpread
                    ? (page) => readSpread({ id: result.reading.id, page })
                    : undefined
                }
                leads={!!features.data?.reading_pdf_leads}
                check={!!features.data?.reading_pdf_check}
                writable={!!features.data?.reading_pdf_areas}
                entryKey={nav.key}
                prior={place}
                remember={rememberPage}
                savingQuestion={busy}
                onNotice={setPaperNotice}
                state={nav.state}
                dismiss={() =>
                  setParams(params, { replace: true, state: null })
                }
                picked={comparison}
                pick={
                  busy ||
                  stale ||
                  blocked ||
                  holdForCheck ||
                  docs.isError ||
                  trail.isError ||
                  scope.length !== 1 ||
                  scope[0] !== result.reading.request.version_ids[0]
                    ? undefined
                    : (mark) => {
                        chooseMark(mark);
                        input.current?.focus();
                      }
                }
              />
            </Suspense>
          ) : result ? (
            <Answer
              key={turn}
              tableReadout={
                features.data?.reading_table_readout &&
                result.reading.request.version_ids.length === 1 &&
                result.reading.documents.length === 1 &&
                result.reading.documents[0].source.format === "DOCX" &&
                result.reading.documents[0].source.version_id ===
                  result.reading.request.version_ids[0] ? (
                  <Suspense
                    fallback={
                      <span className="rd-kicker" role="status">
                        准备读表…
                      </span>
                    }
                  >
                    <TableReadout
                      key={result.reading.id}
                      reading={result.reading}
                      browse={!!features.data.reading_section_browse}
                    />
                  </Suspense>
                ) : undefined
              }
              result={result}
              collect={
                features.data?.reading_research
                  ? (key, location) => (
                      <ResearchButton
                        place={{ key, location }}
                        kb={kbId}
                        turn={result.reading.id}
                        reading={result.reading}
                        evolution={!!features.data?.reading_topic_evolution}
                        browse={!!features.data?.reading_section_browse}
                        single={!!features.data?.reading_source_checks}
                      />
                    )
                  : undefined
              }
              sourceCheck={
                features.data?.reading_source_checks &&
                result.reading.request.version_ids.length === 1 &&
                result.reading.documents.length === 1 &&
                result.reading.documents[0].source.version_id ===
                  result.reading.request.version_ids[0] &&
                ["DOCX", "TXT", "MD", "PDF"].includes(
                  result.reading.documents[0].source.format,
                ) ? (
                  <>
                    {features.data.reading_table_discussion &&
                      result.reading.documents[0].source.format === "DOCX" && (
                        <ResearchButton
                          key={"tables-" + result.reading.id}
                          kb={kbId}
                          turn={result.reading.id}
                          reading={result.reading}
                          evolution
                          single
                          browse={!!features.data.reading_section_browse}
                          direct="table"
                        />
                      )}
                    <ResearchButton
                      key={"check-" + result.reading.id}
                      kb={kbId}
                      turn={result.reading.id}
                      reading={result.reading}
                      evolution
                      single
                      browse={!!features.data.reading_section_browse}
                      direct="body"
                    />
                  </>
                ) : null
              }
              askReason={
                picking ? reasonShortcut(result, versions, picking) : undefined
              }
              jump={jump}
              prompt={
                pick ||
                (stale && result.reading.focus.target !== "agenda") ||
                blocked ||
                awaitingCheck ||
                busy ||
                scope.join() !== result.reading.request.version_ids.join()
                  ? undefined
                  : (value) => {
                      // An agenda shortcut names its specific document and topic.
                      // Prepare it against the actual latest head, never branch
                      // silently off the older receipt or submit on click.
                      if (stale) {
                        resumeWithSources(value);
                        return;
                      }
                      edit(value);
                      input.current?.focus();
                    }
              }
              follow={
                pick || stale || blocked || busy || awaitingCheck
                  ? undefined
                  : (version, topic) => {
                      change({ turn, ids: [version] });
                      edit("只看“" + topic + "”这一节，帮我整理重点。");
                      input.current?.focus();
                    }
              }
            />
          ) : turn ? null : (
            <Welcome
              allowPair={!!allowPair}
              browse={browse}
              pair={originals}
              spread={
                readSpread
                  ? { open: () => readSpread(), drafted: !!draft.trim() }
                  : undefined
              }
              pages={pages || pageShelf}
              table={
                manual?.trial && initial?.collection === "field" && allowStudy
                  ? {
                      ready: !!chosenStudy,
                      open: () => studyButton.current?.click(),
                    }
                  : undefined
              }
              group={
                selectedSources.length > 1 && !savedTags.length
                  ? group
                  : undefined
              }
              count={scope.length}
              sheet={
                scope.length === 1 &&
                versions.some(
                  (v) => v.id === scope[0] && /\.xlsx$/i.test(v.filename),
                )
              }
              fill={(s) => {
                edit(s);
                input.current?.focus();
              }}
              versions={versions}
              add={add}
              example={() => setAdding("example")}
              busy={busy || holdForCheck}
            />
          )}
        </section>
        {!busy &&
          !pick &&
          !stale &&
          !blocked &&
          !holdForCheck &&
          !activeGroup &&
          remembered?.revision &&
          !!restoreFiles.length && (
            <div className="rd-notice rd-resume">
              <span>
                这次导读保存过 {restoreFiles.length}{" "}
                份资料的分组，当前选择不变。
              </span>
              <button
                type="button"
                disabled={kept.loading}
                className="rd-inline"
                onClick={() =>
                  inspect({
                    kb: kbId,
                    turn,
                    files: restoreFiles,
                    restore: {
                      checks: preserved,
                      revision: remembered.revision!,
                    },
                  })
                }
              >
                <FileSearch size={15} /> 核对已存分组
              </button>
            </div>
          )}
        {pageBlocked && (
          <p role="status" className="rd-notice warning">
            {scope.length !== 1
              ? allowPair
                ? "请单选一份原页 PDF，或只选两份可并排查看的原页 PDF。"
                : "本次含原页 PDF，请只选这一份核查。"
              : "原页研究已关闭。可从研究议题回看已保存的标记。"}
          </p>
        )}
        {send.isPending && (
          <p className="rd-notice" role="status">
            <LoaderCircle size={16} className="rd-spin" />
            {pages ? (
              "正在打开原件…"
            ) : (
              <>正在整理 {scope.length} 份资料并核对出处…</>
            )}
          </p>
        )}
        {invalidPair && !docs.isPending && !problem && (
          <p className="rd-notice warning" role="alert">
            这组示例已不可用。请重新选择可阅读的资料。
          </p>
        )}
        {!!recovered && recovered === turn && !problem && !busy && !stale && (
          <div className="rd-notice rd-recovered" role="status">
            <Check size={16} /> 已从保存记录找回本次回答，没有再次提交。
          </div>
        )}
        {problem && (
          <div className="rd-notice warning rd-delivery" role="alert">
            <span>
              {problem instanceof UnconfirmedReading &&
              problem.integrity &&
              !problem.checked
                ? "未能核实本次回执。请先核对保存结果，暂勿重新提交。"
                : explain(problem)}
              {awaitingCheck && result && (
                <span className="rd-previous-reading">
                  上方仍显示
                  {problem instanceof UnconfirmedReading &&
                  problem.attempt.body.reply_to
                    ? "你选中的旧回答"
                    : "先前的回答"}
                  {acceptedSources ? "（" + acceptedSources + "）" : ""}。
                </span>
              )}
              {problem instanceof UnconfirmedReading && (
                <>
                  {retry && "核对只查询记录。重试会沿用原问题和资料。"}
                  {(!stale || replying) && "草稿只保留在当前页面。"}
                </>
              )}
            </span>
            {problem instanceof UnverifiedReceipt ||
            problem instanceof UnconfirmedReading ? (
              <>
                <button
                  className="rd-inline"
                  onClick={() => {
                    if (!locked.current) {
                      locked.current = true;
                      send.mutate(problem);
                    }
                  }}
                  disabled={busy}
                >
                  <RefreshCw size={14} />
                  {problem instanceof UnverifiedReceipt
                    ? "重新核对本轮"
                    : "核对保存结果"}
                </button>
                {retry && (
                  <button
                    className="rd-reuse"
                    disabled={busy}
                    onClick={() => {
                      if (locked.current) return;
                      locked.current = true;
                      send.mutate(retry);
                    }}
                  >
                    按原选择重试
                  </button>
                )}
              </>
            ) : (
              !conflict && (
                <button
                  className="rd-inline"
                  onClick={() => {
                    send.reset();
                    void cache.invalidateQueries({
                      queryKey: ["reader", kbId],
                    });
                    void docs.refetch();
                  }}
                >
                  <RefreshCw size={14} />
                  刷新记录
                </button>
              )
            )}
          </div>
        )}
        {stale && latest && !replying ? (
          <div className="rd-notice rd-back-to-head">
            {awaitingCheck ? (
              <div className="rd-conflict">
                <span>
                  {latest.id ===
                  (problem instanceof UnconfirmedReading
                    ? problem.attempt.body.expected_head
                    : problem.request.expected_head)
                    ? "仍按原来的回答和提交位置核对。"
                    : "有更新，尚未核实是否为本次提问。"}
                </span>
                <strong>
                  待核对 ·{" "}
                  {problem instanceof UnconfirmedReading
                    ? problem.attempt.body.question
                    : problem.request.question}
                </strong>
                <span>{draftSources}</span>
              </div>
            ) : carryDraft ? (
              <div className="rd-conflict">
                <span>最新一轮 · {latest.question}</span>
                <strong>待确认 · {draft}</strong>
                <span>{draftSources} · 带过去后需重新确认发送</span>
              </div>
            ) : (
              <span>正在回看较早的一轮。</span>
            )}
            {canReply && !awaitingCheck && (
              <button
                type="button"
                className="rd-reuse rd-reply-here"
                disabled={busy}
                onClick={() => {
                  link({ turn, head: latest.id });
                  requestAnimationFrame(() => input.current?.focus());
                }}
              >
                <Reply size={15} /> 追问这一答
              </button>
            )}
            {result && !awaitingCheck && (
              <button
                className="rd-reuse"
                onClick={() =>
                  resumeWithSources(carryDraft ? draft : undefined)
                }
                disabled={busy || !scope.length || (!!carryDraft && !available)}
              >
                <FileText size={14} />{" "}
                {carryDraft
                  ? "带草稿去最新一轮"
                  : manual?.turn === turn
                    ? "带所选资料继续"
                    : "带这组资料继续"}
              </button>
            )}
            <button
              className="rd-inline"
              disabled={busy}
              onClick={() => jump(latest.id)}
            >
              {awaitingCheck
                ? "离开核对，查看最新一轮"
                : carryDraft
                  ? "放弃草稿并看最新一轮"
                  : "回到最新一轮继续"}{" "}
              <ArrowRight size={15} />
            </button>
          </div>
        ) : (
          <Composer
            pair={!!pair}
            paperNotice={paperNotice}
            comparison={
              comparison && {
                page: comparison.page,
                cancel: () => chooseMark(undefined),
              }
            }
            pages={pages || pageShelf}
            studyOption={
              allowStudy
                ? {
                    kb: kbId,
                    files: studyFiles,
                    button: studyButton,
                    current: chosenStudy,
                    previous:
                      result?.reading.request.version_ids.join() ===
                      scope.join()
                        ? result?.reading.request.study
                        : undefined,
                    choose: (next) => {
                      setStudy(
                        next
                          ? { scope: selectionScope, choice: next }
                          : undefined,
                      );
                      input.current?.focus();
                    },
                  }
                : undefined
            }
            revisionOption={
              allowRevision
                ? {
                    kb: kbId,
                    version: scope[0],
                    current: columns,
                    previous:
                      result?.reading.request.version_ids[0] === scope[0]
                        ? result.reading.request.revision_columns
                        : undefined,
                    choose: (next) => {
                      setRevision(
                        next
                          ? { scope: selectionScope, columns: next }
                          : undefined,
                      );
                      input.current?.focus();
                    },
                  }
                : undefined
            }
            prepared={
              pick
                ? {
                    pick,
                    valid: validPick,
                    locked: awaitingCheck,
                    cancel: () => {
                      if (pick.linkedHere) link(null);
                      else input.current?.focus();
                      prepare(undefined);
                    },
                  }
                : undefined
            }
            picking={picking}
            reply={
              replying && result
                ? {
                    question: result.reading.request.question,
                    cancel: () => link(null),
                  }
                : undefined
            }
            canExplain={
              !!features.data?.reading_proposal_reasons &&
              !stale &&
              !awaitingCheck &&
              !blocked
            }
            canSkim={
              !!features.data?.reading_skim &&
              !!features.data.reading_section_browse &&
              !!features.data.reading_source_checks
            }
            topicsEnabled={
              enabled &&
              !stale &&
              !kept.error &&
              !awaitingCheck &&
              !docs.isError &&
              !trail.isError &&
              !send.error
            }
            offer={chosenStudy ? null : offer}
            selectedKb={manual?.turn === turn ? kbId : undefined}
            scope={scope}
            versions={versions}
            result={result}
            turn={turn}
            busy={busy}
            send={ask}
            text={draft}
            edit={edit}
            input={input}
            disabled={pageBlocked || blocked || holdForCheck || !validPick}
            open={open}
          />
        )}
      </section>
      {pairStudy &&
        (pairStudy.origin?.id ?? "") === turn &&
        (pairStudy.files.length === 2 ? allowPair : enhanced) &&
        scope.length === pairStudy.files.length &&
        pairStudy.files.every(
          (v, i) => v.kb_id === kbId && scope[i] === v.id,
        ) && (
          <Suspense fallback={<p role="status">打开原件…</p>}>
            <PairReview
              {...pairStudy}
              enhanced={enhanced}
              close={(id) => {
                pairUp(undefined);
                if (id) inspectPair({ id, kb: kbId, turn });
                else input.current?.focus({ preventScroll: true });
              }}
            />
          </Suspense>
        )}
      {pairedTopic?.kb === kbId && turn === pairedTopic.turn && (
        <Suspense fallback={<p role="status">读取最新议题…</p>}>
          <ResearchDialog
            kb={kbId}
            turn={turn}
            initialTopic={pairedTopic.id}
            evolution={!!features.data?.reading_topic_evolution}
            browse={!!features.data?.reading_section_browse}
            single={!!features.data?.reading_source_checks}
            close={() => {
              inspectPair(undefined);
              input.current?.focus({ preventScroll: true });
            }}
          />
        </Suspense>
      )}
      {inspecting?.kb === kbId && inspecting.turn === turn && (
        <HeadingPicker
          kb={kbId}
          files={inspecting.files}
          saved={inspecting.restore?.checks}
          verify={async () => {
            if (!inspecting.restore) return true;
            const current = await kept.refresh();
            return (
              !!current?.checks &&
              inspecting.restore.revision === current.revision &&
              matchesGroup(current.checks, inspecting.restore.checks)
            );
          }}
          close={() => inspect(null)}
          confirm={(newTags, firstSource) => {
            if (
              !enabled ||
              busy ||
              stale ||
              (firstSource &&
                !inspecting.files.some((v) => v.id === firstSource)) ||
              inspecting.files.some(
                (v) =>
                  (!inspecting.restore && !scope.includes(v.id)) ||
                  !versions.some((x) => x.id === v.id && canInspect(x)),
              )
            )
              return;
            remember({
              kb: kbId,
              thread,
              tags: newTags,
              revision: inspecting.restore?.revision,
            });
            if (firstSource)
              change({ turn, ids: [firstSource], order: displayOrder });
            inspect(null);
            input.current?.focus();
          }}
        />
      )}
      {adding && (
        <ReaderUpload
          kb={kbId}
          docs={docs.data ?? []}
          preview={adding === "example"}
          close={() => setAdding(null)}
          useFiles={(ids, question) => {
            if (stale) jump("");
            change({ turn: stale ? "" : turn, ids, order: ids });
            if (question && !draft && !turn) edit(question);
            setAdding(null);
            input.current?.focus();
          }}
        />
      )}
      <dialog
        className="rd-pick"
        aria-label="选择本轮资料"
        ref={picker}
        onClose={() => toggle(false)}
        onClick={(e) => {
          if (e.currentTarget === e.target) picker.current?.close();
        }}
      >
        {visible && (
          <div>
            <div className="rd-section-head">
              <h2>{kb.data?.name}</h2>
              <button
                className="rd-icon"
                aria-label="关闭资料选择"
                onClick={() => picker.current?.close()}
              >
                <X size={17} />
              </button>
            </div>
            {library}
            <button
              className="rd-confirm"
              onClick={() => picker.current?.close()}
            >
              使用所选资料 · {scope.length}
            </button>
          </div>
        )}
      </dialog>
    </div>
  );
}

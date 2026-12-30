import { lazy, Suspense, useRef, useState } from "react";
import { Link, useNavigate } from "react-router";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  ArrowUp,
  ArrowRight,
  ArrowUpRight,
  BookOpen,
  Columns3,
  FolderOpen,
  Network,
  RadioTower,
  History,
  LockKeyhole,
  MessageSquareText,
  MessagesSquare,
  Sparkles,
} from "lucide-react";
import { listKBs, message } from "./api";
import { useRuntimeCapabilities } from "./readerMode";
import { newLibrary } from "./reader/library";
import { latestReading, recentInLibrary, recentKey } from "./reader/service";
import { trials, type ExampleSet } from "./reader/examples";
import { listTopics, topicListKey } from "./reader/research-data";
import "./reader/start.css";

const Trial = lazy(() => import("./reader/trial"));

const ResearchDialog = lazy(() => import("./reader/research-dialog"));

function TopicResume({ kb, browse }: { kb: string; browse: boolean }) {
  // Topics can contain authorized versions in multiple libraries.
  // Do not infer a library scope or resurrect the last open question.
  const [id, open] = useState("");
  const recent = useQuery({
    queryKey: [...topicListKey, 0],
    queryFn: ({ signal }) => listTopics(0, signal),
    enabled: !id,
    retry: false,
    gcTime: 0,
    refetchOnMount: "always",
  });
  const topic =
    recent.isSuccess && !recent.isFetching ? recent.data[0] : undefined;
  if (!topic && !id) return null;
  return (
    <div className="home-research">
      {topic && (
        <button
          type="button"
          className="home-latest home-topic"
          onClick={() => open(topic.topic_id)}
        >
          <span>继续研究议题</span>
          <strong>{topic.title}</strong>
          <small>
            {topic.pins} 组依据 ·{" "}
            {new Date(topic.updated).toLocaleDateString("zh-CN", {
              month: "short",
              day: "numeric",
            })}
          </small>
          <ArrowRight size={16} />
        </button>
      )}
      {id && (
        <Suspense fallback={<p role="status">正在核对研究记录…</p>}>
          <ResearchDialog
            kb={kb}
            turn=""
            initialTopic={id}
            browse={browse}
            evolution
            close={() => open("")}
          />
        </Suspense>
      )}
    </div>
  );
}

function LatestElsewhere({ kb }: { kb: string }) {
  const latest = useQuery({
    queryKey: ["reader", "workspace-resume"],
    queryFn: ({ signal }) => latestReading(signal),
    retry: false,
    gcTime: 0,
  });
  const entry = latest.data;
  if (!entry?.id || !entry.kb_id || entry.kb_id === kb || latest.isError)
    return null;
  return (
    <Link
      className="home-latest home-elsewhere"
      to={`/kb/${entry.kb_id}?ask=read&reading=${entry.id}`}
    >
      <span>回到最近一次导读</span>
      <strong>{entry.library}</strong>
      <small>
        {new Date(entry.created_at).toLocaleString("zh-CN", {
          month: "short",
          day: "numeric",
          hour: "2-digit",
          minute: "2-digit",
        })}
      </small>
      <ArrowRight size={16} />
    </Link>
  );
}

function Resume({ kb }: { kb: string }) {
  const history = useQuery({
    queryKey: [...recentKey(kb), "home"],
    queryFn: ({ signal }) => recentInLibrary(kb, signal),
    retry: false,
    gcTime: 0,
  });
  const current = history.data;
  if (!current || history.isError) return null;
  return (
    <Link
      to={`/kb/${kb}?ask=read&reading=${current.id}`}
      className="home-latest"
    >
      <span>当前库 · 继续上次导读</span>
      <strong>{current.question}</strong>
      <small>
        {current.source_count} 份资料 ·{" "}
        {new Date(current.created_at).toLocaleDateString("zh-CN", {
          month: "short",
          day: "numeric",
        })}
      </small>
      <ArrowRight size={16} />
    </Link>
  );
}
export function ResearchHome() {
  const kbs = useQuery({ queryKey: ["kbs"], queryFn: listKBs });
  const runtime = useRuntimeCapabilities();
  const readerOnly = runtime.data?.reader_only;
  const cache = useQueryClient();
  const [selected, setSelected] = useState("");
  const [question, setQuestion] = useState("");
  const [preview, setPreview] = useState<ExampleSet | null>(null);
  const [name, setName] = useState("");
  const [adding, setAdding] = useState(false);
  const kb =
    kbs.data?.find((k) => k.id === selected)?.id || kbs.data?.[0]?.id || "";
  const navigate = useNavigate();
  const pending = useRef<{ name: string; key: string } | null>(null);
  const open = (id: string) => void navigate(`/kb/${id}?ask=read`);
  const create = useMutation({
    mutationFn: async (title: string) => {
      if (pending.current?.name !== title)
        pending.current = { name: title, key: crypto.randomUUID() };
      return newLibrary(title, "", pending.current.key);
    },
    retry: false,
    onSuccess: (lib) => {
      void cache.invalidateQueries({ queryKey: ["kbs"] });
      open(lib.id);
    },
  });
  const creating = !kb || adding;
  return (
    <section className="research-home home-reader">
      <header className="home-lead">
        <h1>今天想读什么？</h1>
        <p>读一份长文，比较两次会议，或回到上次核对的那一页。</p>
      </header>
      <div className="home-options">
        <form
          className="home-library"
          onSubmit={(event) => {
            event.preventDefault();
            if (kbs.isPending || kbs.isError || create.isPending) return;
            if (!creating) return open(kb);
            if (name.trim()) create.mutate(name.trim());
          }}
        >
          <div className="home-row">
            <h2>
              <FolderOpen size={21} />
              我的资料
            </h2>
            <span>
              <LockKeyhole size={13} />
              {readerOnly ? "本机导读 · CPU" : "本机导读"}
            </span>
          </div>
          <p>打开知识库，阅读 PDF、Word、Excel、Markdown 或纯文本。</p>
          {kbs.isPending ? (
            <p role="status">正在读取知识库…</p>
          ) : kbs.isError ? (
            <p role="alert">
              {message(kbs.error)}{" "}
              <button type="button" onClick={() => void kbs.refetch()}>
                重试
              </button>
            </p>
          ) : (
            <>
              <div className="home-prompt">
                <label htmlFor="home-kb">
                  {creating ? "新知识库名称" : "选择知识库"}
                </label>
                {!!kb && (
                  <button
                    disabled={create.isPending}
                    type="button"
                    onClick={() => {
                      setAdding(!adding);
                      create.reset();
                    }}
                  >
                    {adding ? "返回已有知识库" : "新建知识库"}
                  </button>
                )}
              </div>
              <div className="home-actions">
                {creating ? (
                  <input
                    id="home-kb"
                    maxLength={100}
                    disabled={create.isPending}
                    placeholder="例如，项目会议"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                  />
                ) : (
                  <select
                    id="home-kb"
                    value={kb}
                    onChange={(e) => setSelected(e.target.value)}
                  >
                    {kbs.data.map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.name}
                      </option>
                    ))}
                  </select>
                )}
                <button
                  disabled={create.isPending || (creating && !name.trim())}
                  type="submit"
                >
                  {create.isPending
                    ? "创建中…"
                    : creating
                      ? "创建并导读"
                      : "打开导读"}
                  <ArrowRight size={16} />
                </button>
              </div>
              {create.isError && <p role="alert">{message(create.error)}</p>}
            </>
          )}
        </form>
        {runtime.data?.reading_headers &&
          runtime.data.reading_scoped_guides && (
            <section className="home-radio" aria-label="风港无线试读">
              <div>
                <span className="home-sample-mark" aria-hidden="true">
                  <MessagesSquare size={23} />
                </span>
                <div>
                  <small>风港无线 · 虚构试读</small>
                  <strong>告警该重发几次？</strong>
                </div>
              </div>
              <p>
                {runtime.data.reading_research &&
                runtime.data.reading_study_comparisons &&
                runtime.data.reading_cover_previews
                  ? "先追踪两家提案在会上怎么处理，再把场测表放进同一个库，核对送达率和时延。"
                  : runtime.data.reading_cover_previews
                    ? "对照两份提案和两次会议草案，看看重发上限是谁提的，会里是否同意。"
                    : "跟着三句提问回看上次会议，或对照两方提案的理由。"}
              </p>
              <div className="home-radio-actions">
                {runtime.data.reading_cover_previews && (
                  <button
                    className="home-radio-briefing"
                    disabled={create.isPending}
                    onClick={() => setPreview("briefing")}
                  >
                    <span>一起读四份原稿</span>
                    <ArrowRight size={16} />
                  </button>
                )}
                {runtime.data.reading_research &&
                  runtime.data.reading_study_comparisons &&
                  runtime.data.reading_cover_previews && (
                    <button
                      className="home-radio-field"
                      disabled={create.isPending}
                      onClick={() => setPreview("field")}
                    >
                      <span>比较两份场测表</span>
                      <ArrowRight size={16} />
                    </button>
                  )}
                <button
                  disabled={create.isPending}
                  onClick={() => setPreview("reports")}
                >
                  <span>读两次会议</span>
                  <ArrowRight size={15} />
                </button>
                <button
                  disabled={create.isPending}
                  onClick={() => setPreview("positions")}
                >
                  <span>看两方意见</span>
                  <ArrowRight size={15} />
                </button>
              </div>
            </section>
          )}
        {runtime.data?.reading_headers ? (
          <div className="home-samples" role="group" aria-label="原创试读资料">
            <button
              className="home-project"
              disabled={create.isPending}
              onClick={() => setPreview("project")}
            >
              <span className="home-sample-mark" aria-hidden="true">
                <RadioTower size={24} />
              </span>
              <span>
                <small>岛站通信 · 虚构示例</small>
                <strong>两次会议，哪些事定了？</strong>
                <span>试读报告与提案</span>
              </span>
              <ArrowRight size={17} />
            </button>
            <button
              disabled={create.isPending}
              onClick={() => setPreview("forum")}
            >
              <span className="home-sample-mark" aria-hidden="true">
                <Columns3 size={21} />
              </span>
              <span>
                <small>社区夜读 · 虚构示例</small>
                <strong>试读三份署名提案</strong>
              </span>
              <ArrowRight size={17} />
            </button>
            <button
              disabled={create.isPending}
              onClick={() => setPreview("library")}
            >
              <span className="home-sample-mark" aria-hidden="true">
                <BookOpen size={21} />
              </span>
              <span>
                <small>河岸书房 · 虚构示例</small>
                <strong>试读两份会议纪要</strong>
              </span>
              <ArrowRight size={17} />
            </button>
          </div>
        ) : (
          <button
            className="home-trial"
            disabled={create.isPending}
            onClick={() => setPreview("library")}
          >
            <span className="home-paper" aria-hidden="true">
              <i>A</i>
              <i>B</i>
            </span>
            <span className="home-trial-label">河岸书房 · 虚构示例</span>
            <strong>{trials.library.question}</strong>
            <span className="home-try">
              试读两份会议纪要 <ArrowRight size={16} />
            </span>
          </button>
        )}
      </div>
      {!!kb && !adding && !preview && (
        <>
          {runtime.isSuccess &&
            kbs.isSuccess &&
            runtime.data.reading_research &&
            runtime.data.reading_topic_evolution && (
              <TopicResume
                kb={kb}
                browse={!!runtime.data.reading_section_browse}
              />
            )}
          {!selected && <LatestElsewhere kb={kb} />}
          <Resume kb={kb} />
        </>
      )}
      {preview && (
        <Suspense fallback={<p role="status">正在打开示例…</p>}>
          <Trial collection={preview} close={() => setPreview(null)} />
        </Suspense>
      )}
      {readerOnly && (
        <p className="research-footnote">
          当前仅启用本机导读。可以比较资料、连续追问和核对原文。生成问答与 Agent
          已关闭。
        </p>
      )}
      {!!kb && runtime.isSuccess && !readerOnly && (
        <section className="home-talk" aria-labelledby="talk-label">
          <h2 id="talk-label">
            <MessageSquareText size={18} />
            会话问答
          </h2>
          <form
            className="research-composer"
            onSubmit={(event) => {
              event.preventDefault();
              if (kb && question.trim())
                void navigate(`/kb/${kb}`, {
                  state: { draftKb: kb, question: question.trim() },
                });
            }}
          >
            <label className="sr-only" htmlFor="research-question">
              你想研究什么？
            </label>
            <textarea
              id="research-question"
              placeholder="输入技术问题，进入工作区后选择范围并发送…"
              value={question}
              onChange={(event) => setQuestion(event.target.value)}
              rows={2}
              maxLength={4000}
            />
            <div className="research-composer-footer">
              <label>
                <BookOpen size={15} />
                <select
                  aria-label="研究知识库"
                  value={kb}
                  onChange={(event) => setSelected(event.target.value)}
                >
                  {!kbs.data?.length && <option value="">先创建知识库</option>}
                  {kbs.data?.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name}
                    </option>
                  ))}
                </select>
              </label>
              <button
                type="submit"
                aria-label="进入研究工作区"
                disabled={!kb || !question.trim()}
              >
                <ArrowUp size={19} />
              </button>
            </div>
          </form>
          <p className="research-footnote">
            会话问答使用单独的模型配置和文档权限，进入后再确认发送。
          </p>
          <div className="research-prompts" aria-label="研究问题起点">
            {[
              "梳理文档中的核心技术条件",
              "对比不同章节的适用范围",
              "定位公式、定义与例外情况",
            ].map((text) => (
              <button key={text} onClick={() => setQuestion(text)}>
                <Sparkles size={13} />
                {text}
                <ArrowUpRight size={13} />
              </button>
            ))}
          </div>
        </section>
      )}
      <div className="research-entry-grid">
        <Link to="/library">
          <BookOpen size={19} />
          <h2>浏览资料</h2>
          <p>{kbs.data?.length ?? 0} 个知识库 · 不可变文档版本</p>
          <span>
            浏览知识库 <ArrowUpRight size={14} />
          </span>
        </Link>
        <Link to="/runs?view=conversation">
          <History size={19} />
          <h2>会话记录</h2>
          <p>读取已有答案、引用与实际运行过程</p>
          <span>
            查看研究记录 <ArrowUpRight size={14} />
          </span>
        </Link>
        <Link to="/evaluation-workspace">
          <Network size={19} />
          <h2>质量中心</h2>
          <p>真实批次对比 · 保留缺失与失败</p>
          <span>
            打开质量中心 <ArrowUpRight size={14} />
          </span>
        </Link>
      </div>
    </section>
  );
}

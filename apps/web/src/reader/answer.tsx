import { SectionGuide, DraftNotice } from "./section-guide";
import { ConditionPassages } from "./condition-passages";
import { ValueLocations } from "./value-locations";
import { ConditionView } from "./condition-view";
import { SourceProof } from "./source-proof-view";
import { annotationSides } from "./source-proof";
import { useState } from "react";
import { inlineClaims, type InlineClaims } from "./inline-claims";
import { ChapterMap, type FollowChapter } from "./chapters";
import { leadReference, primary } from "./service";
import { StudyTable } from "./study-table";
import { RevisionTrail } from "./revision-trail";
import { GridAnswer } from "./grid";
import { RecordProgress } from "./progress";
import { CalculationView } from "./calculation";
import { ScheduleView } from "./schedule";
import { Proceedings } from "./proceedings";
import { RationaleView } from "./rationale";
import { Submissions, ProposalSection } from "./submissions";
import { AgendaNotes } from "./agenda";
import { MeetingNotes } from "./meeting";
import { RelatedPassages } from "./related";
import { FindInReading, type FindStart } from "./find";
import { SectionComparison } from "./comparison";
import { Printed, labelFor } from "./printed";
import {
  ArrowUpRight,
  CircleCheck,
  BookOpen,
  Info,
  ListFilter,
  PanelRightOpen,
  Search,
  FileText,
  ChevronDown,
  CornerDownRight,
} from "lucide-react";
import {
  categories,
  kindName,
  type Brief,
  type Category,
  type Point,
  type Result,
  type Source,
} from "./service";
import { Pill, QuoteDialog, type Target } from "./quote";

type Show = (t: Target) => void;
function NoteBody({ point: p }: { point: Point }) {
  const note = p.note;
  if (!note) return <span>{p.summary}</span>;
  const segments = note.text.split(/(?<=。)/u).filter(Boolean);
  if (note.pipeline !== "reading-parallel-v1" || segments.length < 2)
    return <span>{note.text}</span>;
  return (
    <span className="rd-conditions">
      {segments.map((part, i) => (
        <span key={i}>
          <strong>
            {i === 0 ? "一般要求" : i === 1 ? "例外条款" : "附注"}
          </strong>
          {part}
        </span>
      ))}
    </span>
  );
}

function RowItem({
  p,
  claim,
  show,
  excerpts,
  location,
  anchor,
  extended,
  askReason,
}: {
  askReason?: (label: string) => React.ReactNode;
  p: Point;
  claim?: Brief["claims"][number];
  show: Show;
  excerpts: Map<string, string>;
  anchor: string;
  location?: string;
  extended: boolean;
}) {
  const label = primary(p);
  const quote = excerpts.get(label);
  const verbatim =
    !!quote && !p.note && !p.continuation.length && p.summary === quote;
  return (
    <section className={claim ? "rd-row-point rd-claims" : "rd-row-point"}>
      <div className="rd-point-main">
        {verbatim ? (
          <span className="rd-inline-quote">{quote}</span>
        ) : (
          <NoteBody point={p} />
        )}
        {claim ? (
          <button
            type="button"
            className="rd-cite rd-multi"
            aria-label={anchor + " · 核对原文 " + label}
            title={[location, claim.labels.length + " 处依据"]
              .filter(Boolean)
              .join(" · ")}
            onClick={() => show({ label, group: claim.labels })}
          >
            {label}
            <ArrowUpRight size={12} />
          </button>
        ) : (
          <Pill
            label={label}
            group={p.labels}
            show={show}
            description={
              anchor + " · " + categories[p.category] + " · 核对原文"
            }
          />
        )}
        {(p.note || verbatim) &&
          p.category === "proposal" &&
          askReason?.(label)}
      </div>
      {p.qualifications.includes("清单未完整解析") && (
        <div className="rd-nuance">
          <Info size={12} />
          后续清单未能完整读取
        </div>
      )}
      {p.qualifications.includes("含待定项") && (
        <div className="rd-nuance">
          <Info size={12} />
          条款中还包含待定项
        </div>
      )}
      {p.note &&
        p.note.pipeline !== "reading-parallel-v1" &&
        /(?:上述|前述|该[一-龥]{1,10}|这种|这一)/.test(p.note.text) && (
          <div className="rd-nuance">
            <Info size={12} />
            含指代，建议核对前文
          </div>
        )}
      {!p.note &&
        p.qualifications.some((q) => q === "否定" || q === "条件") && (
          <div className="rd-nuance">
            <Info size={12} />
            注意原文中的
            {p.qualifications
              .filter((q) => q === "否定" || q === "条件")
              .join("与")}
            {p.qualifications.includes("否定") ? "表述" : "限定"}
          </div>
        )}
      {extended && verbatim && (
        <button
          type="button"
          className="rd-inline rd-statement-open"
          onClick={() => show({ label, group: p.labels })}
        >
          {location} · 连续原文 <ArrowUpRight size={13} />
        </button>
      )}
      {extended && quote && !verbatim && (
        <div className="rd-sample">
          <button
            className="rd-show-passage"
            onClick={() => show({ label, group: p.labels })}
          >
            <span>{quote}</span>
            <span className="rd-open-quote">
              连续原文 <ArrowUpRight size={13} />
            </span>
          </button>
        </div>
      )}
    </section>
  );
}

function SourceHead({
  item,
  show,
  id,
}: {
  item: Source;
  show: Show;
  id: string;
}) {
  const { source: s } = item;
  return (
    <div className="rd-source-title">
      <span className="rd-index">{id}</span>
      <div>
        <div className="rd-name">
          {s.label}
          {s.identity && <Pill label={s.identity} show={show} />}
        </div>
        <div className="rd-source-meta">
          {s.version_label || kindName(s.kind)} · v{s.sequence}
        </div>
      </div>
    </div>
  );
}

function SourceScope({ b }: { b: Brief }) {
  return (
    <details className="rd-scope-proof">
      <summary>
        <ListFilter size={15} />
        查看本轮范围与解析限制 <ChevronDown size={14} />
      </summary>
      <div>
        {b.documents.map(({ source: s, found }) => (
          <div className="rd-scope-line" key={s.version_id}>
            <div>
              <strong>{s.filename}</strong>
              <span>
                v{s.sequence} · {kindName(s.kind)}
                {s.publisher ? " · " + s.publisher : ""}
              </span>
            </div>
            <div>
              <span>
                {s.considered.toLocaleString()} 个可读块 /{" "}
                {s.blocks.toLocaleString()} 个原文块，{s.sections} 个章节，
                {s.gaps} 处解析提示。
              </span>
              {!b.condition_passages?.review && b.focus.terms.length > 0 && (
                <span>
                  检索词 {b.focus.terms.join(" / ")} · {s.matched} 块命中。
                </span>
              )}
              {b.condition_passages && (
                <span>
                  量值条件 {b.condition_passages.expression} ·{" "}
                  {
                    b.condition_passages.groups.filter(
                      (g) => g.references[0].version_id === s.version_id,
                    ).length
                  }{" "}
                  组原文
                </span>
              )}
              {!!found.length && (
                <span>
                  候选段落 ·{" "}
                  {found.map(([k, v]) => categories[k] + " " + v).join(" · ")}
                </span>
              )}
            </div>
          </div>
        ))}
        <p>
          {b.focus.target === "table"
            ? "按原表对齐，未核实的值不可用于计算。"
            : "按文档原有顺序整理正文。"}
          {b.condition_passages?.review
            ? "本轮只复核所沿用的原段，没有对全文再次检索。点击上方条件可回到提问来源。"
            : b.condition_passages
              ? "主题摘录的命中数按普通正文计算。条件原文另行核对同句中的量值、相邻列表和注释，可显示已校验的简单公式及上下标。只列部分匹配，不能据此认定适用范围相同或作出决定。"
              : "公式、图片、未核实的内容和部分表格不参与要点提取。"}
          数字是原文块或标记数量，不能视为通过的方案数量。所选文件的版本不会随资料库更新而改变。
        </p>
      </div>
    </details>
  );
}

function AnswerTable({
  merged,
  result,
  show,
  extended,
  askReason,
}: {
  askReason?: (label: string) => React.ReactNode;
  merged?: InlineClaims;
  result: Result;
  show: Show;
  extended: boolean;
}) {
  const { reading: b } = result;
  const heads = b.documents;
  const keys: Category[] = [];
  for (const d of heads) {
    for (const p of d.points)
      if (!keys.includes(p.category)) keys.push(p.category);
  }
  const excerpts = new Map(result.excerpts.map((x) => [x.label, x.text]));
  if (keys.length === 0) return null;
  const heading =
    merged && heads.every((d) => d.source.kind === "VENDOR_CONTRIBUTION")
      ? "按署名核对"
      : b.focus.purpose === "status"
        ? "按结论状态核对"
        : heads.length > 1
          ? "按资料对照"
          : "关键依据";
  const slot = (source: Source) =>
    b.request.version_ids.indexOf(source.source.version_id);
  return (
    <section
      className="rd-matrix"
      data-inline={merged ? true : undefined}
      aria-label={heading}
    >
      <div className="rd-matrix-tabs">
        <h3>{heading}</h3>
        <span>
          {b.references.length} 处定位 · {b.documents.length} 份资料
        </span>
      </div>
      <div className="rd-grid" data-columns={heads.length}>
        {heads.map((item) => (
          <article
            key={item.source.version_id}
            className="rd-article"
            data-order={slot(item)}
          >
            <SourceHead
              item={item}
              show={show}
              id={String.fromCharCode(65 + slot(item))}
            />
            {item.points.length === 0 ? (
              <p className="rd-missing">没有找到符合当前主题的完整段落。</p>
            ) : (
              keys.map((k) => {
                const points = item.points.filter((p) => p.category === k);
                if (!points.length) return null;
                const title =
                  merged &&
                  points.map((p) => merged.get(p)).find(Boolean)?.text;
                return (
                  <div key={k} className={"rd-grp is-" + k}>
                    <div className="rd-tag">
                      <i />
                      {title ??
                        (points.every(
                          (p) => p.note?.pipeline === "reading-parallel-v1",
                        )
                          ? "记录中的支持意见"
                          : categories[k])}
                    </div>
                    {points.map((p, n) => (
                      <RowItem
                        askReason={askReason}
                        key={n}
                        claim={merged?.get(p)}
                        p={p}
                        show={show}
                        anchor={item.source.label}
                        excerpts={excerpts}
                        location={
                          b.references.find((r) => r.label === primary(p))
                            ?.location
                        }
                        extended={extended}
                      />
                    ))}
                  </div>
                );
              })
            )}
          </article>
        ))}
      </div>
    </section>
  );
}

export function Answer({
  result,
  jump,
  follow,
  prompt,
  askReason,
  sourceCheck,
  tableReadout,
  collect,
}: {
  collect?: (key: string, location: string) => React.ReactNode;
  sourceCheck?: React.ReactNode;
  tableReadout?: React.ReactNode;
  askReason?: (label: string) => React.ReactNode;
  result: Result;
  jump: (id: string) => void;
  follow?: FollowChapter;
  prompt?: (text: string) => void;
}) {
  const { reading: b } = result;
  const [target, setTarget] = useState<Target>();
  const [expanded, setExpanded] = useState(false);
  const [finding, setFinding] = useState<FindStart>();
  const passages = b.condition_passages;
  const general = !passages || expanded;
  const values = passages?.method === "value-locations-v1";
  const primaryRows = passages?.groups.flatMap((g) =>
    values ? [g.references[0]] : g.references,
  );
  const all = (primaryRows ?? b.references).map((r) => r.label);
  const q = b.focus;
  const choice = b.choice;
  const onlyFile = choice?.version_id
    ? b.documents.find((d) => d.source.version_id === choice.version_id)?.source
    : undefined;
  const code = onlyFile
    ? String.fromCharCode(
        65 + b.request.version_ids.indexOf(onlyFile.version_id),
      )
    : "";
  const annotations = b.documents.flatMap((d) =>
    [
      ...d.points,
      ...(d.agenda_examples ?? []).filter((p) => p.record_role !== "评估候选"),
    ].filter((p) => p.note),
  );
  const marked = annotations.length > 0;
  const axis = b.claims[0]?.axis;
  const compared = !!b.compared?.length;
  const proceedings = q.target === "proceedings";
  const guided = q.target === "section-guide-v1";
  const submissions = q.target === "submissions";
  const rationale = q.target === "rationale";
  const agenda = q.target === "agenda";
  const meeting =
    q.target === "recap" ||
    q.target === "assignments" ||
    q.target === "deadline";
  const linked =
    b.claims.length > 0 &&
    b.documents.some((d) =>
      d.points.some((p) => p.qualifications.includes("另列条款")),
    );
  const literal =
    !!q.target && b.claims.length > 0 && b.claims.every((c) => c.quotes.length);
  const paired =
    literal &&
    b.documents.length === 2 &&
    b.documents.every((d) => d.points.length) &&
    b.claims.length === 2;
  const hint = labelFor(q.target);
  const sections = new Set(
    b.documents.flatMap((d) => d.chapters.map((c) => c.label)),
  );
  const excerpt = new Map(result.excerpts.map((x) => [x.label, x.text]));
  const matrix = b.documents.find((d) => d.grid)?.grid;
  const merged = !linked && !marked ? inlineClaims(result) : undefined;
  const gridTopic = matrix?.rows
    .map((r) => excerpt.get(r[0] ?? ""))
    .slice(0, 3)
    .join("、");
  const sourceTurn = b.request.reply_to ?? b.request.expected_head;
  const isEmpty =
    !b.study_proof && b.documents.every((d) => !d.points.length && !d.grid);
  const guide = (
    <>
      <div className="rd-title-line">
        <h1>{values ? "核对 " + passages.expression : b.title}</h1>
        {b.documents.length > 0 && (
          <div className="rd-cta-cluster">
            {sourceCheck}
            <button
              type="button"
              className="rd-small"
              onClick={() => setFinding({})}
            >
              <Search size={15} />
              查找原文
            </button>
            {all.length > 0 && (
              <>
                {!passages?.review && (!values || !isEmpty) && (
                  <button
                    className="rd-small"
                    disabled={isEmpty && !passages}
                    aria-pressed={expanded}
                    onClick={() => setExpanded(!expanded)}
                  >
                    <FileText size={15} />
                    {passages
                      ? expanded
                        ? "收起主题摘录"
                        : "展开主题摘录"
                      : matrix ||
                          b.study_proof ||
                          b.guide_revision === "contributions-v1" ||
                          b.guide_revision === "contributions-v2" ||
                          b.guide_revision === "contributions-reply-v1"
                        ? expanded
                          ? "隐藏引用编号"
                          : "显示引用编号"
                        : expanded
                          ? "收起摘录"
                          : literal
                            ? "全部摘录"
                            : "展开摘录"}
                  </button>
                )}
                <button
                  className="rd-small"
                  onClick={() => setTarget({ label: all[0], group: all })}
                >
                  <PanelRightOpen size={15} />
                  对读原文
                </button>
              </>
            )}
          </div>
        )}
      </div>
      {marked && !b.scope_notice && (
        <div className="rd-annotated">
          <BookOpen size={14} />
          已复用 {annotations.length} 条本机模型译注 ·
          数值和条件经过程序检查，请结合原文判断
        </div>
      )}
      {q.target === "adoption" && <p className="rd-limit">{b.guidance}</p>}
      <DraftNotice result={result} show={setTarget} />
      {tableReadout}
      {guided ? (
        <SectionGuide result={result} show={setTarget} expanded={expanded} />
      ) : rationale ? (
        <RationaleView result={result} show={setTarget} />
      ) : submissions ? (
        <Submissions
          askReason={askReason}
          result={result}
          show={setTarget}
          expanded={expanded}
          inspect={setFinding}
        />
      ) : proceedings ? (
        <Proceedings result={result} show={setTarget} expanded={expanded} />
      ) : agenda ? (
        <AgendaNotes result={result} show={setTarget} prompt={prompt} />
      ) : meeting ? (
        <>
          {b.claims.length > 0 && (
            <MeetingNotes result={result} show={setTarget} prompt={prompt} />
          )}
          {b.documents.some((d) => d.chapters.length > 0) && (
            <details className="rd-meeting-outline">
              <summary>按章节继续阅读</summary>
              {b.documents.map((d) => (
                <ChapterMap
                  key={d.source.version_id}
                  source={d}
                  show={setTarget}
                  excerpt={excerpt}
                  follow={follow}
                  many={false}
                />
              ))}
            </details>
          )}
        </>
      ) : compared ? (
        <SectionComparison result={result} show={setTarget} />
      ) : (
        b.documents.map((d) => (
          <ChapterMap
            key={d.source.version_id}
            source={d}
            show={setTarget}
            excerpt={excerpt}
            follow={follow}
            many={b.documents.length > 1}
          />
        ))
      )}
      {!proceedings &&
        !agenda &&
        !meeting &&
        !compared &&
        b.documents.some((d) => d.chapters.length > 0) &&
        !isEmpty && <h2 className="rd-examples">代表事项</h2>}
      {b.schedule && <ScheduleView b={b} show={setTarget} />}
      {b.condition_check && <ConditionView result={result} show={setTarget} />}
      {b.calculation && (
        <CalculationView calc={b.calculation} show={setTarget} />
      )}
      {values ? (
        <ValueLocations result={result} show={setTarget} collect={collect} />
      ) : (
        passages && <ConditionPassages result={result} show={setTarget} />
      )}
      {passages && expanded && (
        <p className="rd-caution">
          <Info size={15} />
          以下是原有的主题摘录，可能不符合本问的量值条件。
        </p>
      )}
      {general && !proceedings && axis && (
        <div className="rd-axis">
          <span>对照议题</span>
          <strong>{axis}</strong>
        </div>
      )}
      {b.study_proof && (
        <StudyTable result={result} show={setTarget} locators={expanded} />
      )}
      {b.revision_proof && <RevisionTrail result={result} show={setTarget} />}
      {matrix &&
        b.documents.map((d) => (
          <GridAnswer
            key={d.source.version_id}
            result={result}
            doc={d}
            show={setTarget}
            locators={expanded}
          />
        ))}
      {b.record_order && (
        <RecordProgress b={b} excerpt={excerpt} show={setTarget} />
      )}
      {linked && <RelatedPassages result={result} show={setTarget} />}
      {general &&
        !merged &&
        !guided &&
        !agenda &&
        !submissions &&
        !rationale &&
        !proceedings &&
        !meeting &&
        !matrix &&
        !b.study_proof &&
        !compared &&
        !b.record_order &&
        !isEmpty &&
        !linked && (
          <div
            className="rd-claims"
            data-parallel={!!axis}
            data-reading={literal ? (paired ? "pair" : "text") : undefined}
          >
            {b.claims.map((c, i) => {
              const exact = b.documents
                .flatMap((d) => d.points)
                .find(
                  (p) =>
                    p.note &&
                    (c.text.endsWith(p.note.text) ||
                      (p.note.pipeline === "reading-parallel-v1" &&
                        p.note.text.includes(
                          c.text.split("　").at(-1) ?? "",
                        ))) &&
                    p.labels.every((k) => c.labels.includes(k)),
                );
              const directLabels = b.schedule
                ? c.quotes
                : exact
                  ? [primary(exact)]
                  : c.labels.filter((label) =>
                      b.documents.some((d) =>
                        d.points.some((p) => primary(p) === label),
                      ),
                    );
              const lead = leadReference(c, directLabels);
              const locator = b.references.find((r) => r.label === lead);
              const location =
                locator &&
                b.documents.some(
                  (d) =>
                    d.source.version_id === locator.version_id &&
                    d.source.format === "PDF",
                )
                  ? locator.location
                  : "";
              const heading = literal && c.labels.find((k) => sections.has(k));
              // A source can have several quoted proposals. Bind its marker
              // and heading to this claim's own original, never its row index.
              const original =
                q.target === "originals"
                  ? b.documents
                      .flatMap((d) => d.points)
                      .find(
                        (p) =>
                          p.labels.length > 0 &&
                          p.labels.every((l) => c.labels.includes(l)) &&
                          c.quotes.every((l) => p.labels.includes(l)),
                      )
                  : undefined;
              const [name, ...rest] = marked ? c.text.split("　") : [];
              return (
                <p key={i}>
                  {rest.length ? (
                    <>
                      <strong className="rd-actor">{name}</strong>
                      {"　"}
                      {rest.join("　")}
                    </>
                  ) : c.quotes.length ? (
                    <strong className="rd-actor">
                      {(b.calculation || b.schedule) && paired
                        ? i
                          ? "B · "
                          : "A · "
                        : ""}
                      {c.text}
                    </strong>
                  ) : (
                    c.text
                  )}
                  {heading && (
                    <span className="rd-snippet-section">
                      {excerpt.get(heading)}
                    </span>
                  )}
                  {q.target === "originals" && (
                    <ProposalSection
                      heading={original?.proposal_heading}
                      result={result}
                      group={c.labels}
                      show={setTarget}
                    />
                  )}
                  {c.quotes.map((k) => {
                    if (q.target === "originals") {
                      const ref = b.references.find((r) => r.label === k);
                      const first = k === c.quotes[0];
                      return (
                        <button
                          type="button"
                          className="rd-quote-link"
                          key={k}
                          aria-label={`核对${b.request.reply_to ? "所选回答" : "上轮"}原文 ${k} · ${ref?.location}`}
                          onClick={() =>
                            setTarget({ label: k, group: c.labels })
                          }
                        >
                          <span className="rd-quote-position">
                            <b>{k}</b>
                            {ref?.location}
                            {first && original?.marker && (
                              <span>Word 自动编号</span>
                            )}
                            <ArrowUpRight size={13} />
                          </span>
                          <span className="rd-quote-body">
                            {excerpt.get(k)}
                          </span>
                        </button>
                      );
                    }
                    return (
                      <span key={k} className="rd-lead-excerpt">
                        <Printed
                          text={excerpt.get(k) ?? ""}
                          target={q.target}
                          marks={
                            q.amount_terms?.length
                              ? c.marks.filter((m) => m.label === k)
                              : undefined
                          }
                        />
                      </span>
                    );
                  })}{" "}
                  <button
                    className="rd-multi"
                    title="逐处核查原文"
                    onClick={() =>
                      setTarget({
                        label: lead,
                        group: c.labels,
                      })
                    }
                  >
                    <BookOpen size={13} />
                    {q.target === "adoption" && !directLabels.length
                      ? "核对报告标题"
                      : directLabels.length === 1
                        ? (location ? location + " · " : "原文 ") + lead
                        : (directLabels.length || c.labels.length) + " 处依据"}
                  </button>
                  {directLabels.length === 1 &&
                    (exact || c.quotes.includes(lead)) &&
                    askReason?.(lead)}
                </p>
              );
            })}
          </div>
        )}
      {marked && !q.target && !merged && !linked && (
        <SourceProof
          key={b.id}
          sides={annotationSides(result)}
          show={setTarget}
          subject="署名方的译注"
        />
      )}
      {general &&
        !guided &&
        !b.revision_proof &&
        !b.study_proof &&
        !proceedings &&
        q.target !== "adoption" && (
          <p className={"rd-caution" + (isEmpty ? " rd-missing" : "")}>
            <Info size={15} />
            {b.guidance}
          </p>
        )}
      {!!b.excluded?.length && (
        <div className="rd-exclusion">
          <strong>检索到了相近段落</strong>
          <span>
            提到相关金额，但不能据此回答本问。以下位置未计入答案引用。
          </span>
          {b.excluded.map((r) => {
            const file = b.documents.find(
              (d) => d.source.version_id === r.version_id,
            )?.source;
            return (
              <button
                key={r.label}
                type="button"
                title={file?.filename}
                onClick={() => setTarget({ label: r.label, group: [r.label] })}
              >
                <BookOpen size={14} />
                查看排除原因 ·{" "}
                {b.documents.length > 1 ? file?.filename + " · " : ""}
                {r.location}
                <ArrowUpRight size={14} />
              </button>
            );
          })}
        </div>
      )}
      {general &&
        !guided &&
        !proceedings &&
        q.target !== "adoption" &&
        q.target !== "table" &&
        ((!submissions && !literal) || expanded) && (
          <AnswerTable
            askReason={askReason}
            result={result}
            show={setTarget}
            extended={expanded}
            merged={merged}
          />
        )}
      {b.documents.length > 0 && <SourceScope b={b} />}
    </>
  );
  return (
    <article className="rd-brief">
      <header className="rd-brief-head">
        <div className="rd-question-line">
          <CornerDownRight size={16} />
          <span>{b.request.question}</span>
        </div>
        <div className="rd-meta-line">
          <span>
            <CircleCheck size={14} />
            已保存
          </span>
          {choice?.state === "missing_reference" ? (
            <span>未沿用引文 · 下一问仍读所选文件</span>
          ) : choice?.state === "unclear" ? (
            <span>尚未读取正文</span>
          ) : choice?.group?.length ? (
            <span className="rd-file-filter">
              <FileText size={14} />
              本轮只读{" "}
              {choice.group
                .map((id) =>
                  String.fromCharCode(65 + b.request.version_ids.indexOf(id)),
                )
                .join("、")}{" "}
              · {b.documents.map((d) => d.source.publisher).join(" / ")}
            </span>
          ) : onlyFile ? (
            <span className="rd-file-filter">
              <FileText size={14} />
              {"本轮只读 " +
                code +
                " · " +
                (choice?.record_number ? onlyFile.label : onlyFile.filename)}
              {!!choice?.record_number && onlyFile.identity && (
                <Pill label={onlyFile.identity} show={setTarget} />
              )}
            </span>
          ) : (
            <span>
              {choice?.state === "all" ? "已恢复全部 " : ""}
              {b.documents.length} 份资料
              {q.target === "originals" &&
                b.documents.some((d) => !d.points.length) &&
                " · 引用正文来自 1 份"}
            </span>
          )}
          {b.request.reply_to && (
            <button
              type="button"
              className="rd-trace rd-answer-link"
              onClick={() => jump(b.request.reply_to!)}
            >
              <CornerDownRight size={13} /> 查看追问来源{" "}
              <ArrowUpRight size={12} />
            </button>
          )}
          {choice?.state === "missing_reference" &&
            !b.request.reply_to &&
            b.request.expected_head && (
              <button
                type="button"
                className="rd-trace"
                onClick={() => jump(sourceTurn!)}
              >
                查看上一答 <ArrowUpRight size={12} />
              </button>
            )}
          {choice?.repeated && sourceTurn && (
            <button
              type="button"
              className="rd-trace rd-repeat"
              onClick={() => jump(sourceTurn!)}
              title={choice.task ?? ""}
            >
              <span>沿用问题 · {choice.task}</span> <ArrowUpRight size={12} />
            </button>
          )}
          {choice?.state === "continued" && (
            <button
              type="button"
              className="rd-trace"
              onClick={() => jump(choice.turn_id)}
            >
              沿用文件选择 <ArrowUpRight size={12} />
            </button>
          )}
          {passages?.review && !b.request.reply_to && (
            <button
              type="button"
              className="rd-trace"
              onClick={() => jump(passages.review!.parent)}
            >
              沿用上轮条件 <ArrowUpRight size={12} />
            </button>
          )}
          {!passages?.review &&
            (q.origin === "continued" || q.origin === "returned") &&
            q.turn_id && (
              <button className="rd-trace" onClick={() => jump(q.turn_id!)}>
                {q.origin === "returned"
                  ? "已回到"
                  : guided && !q.topic
                    ? "承接上问"
                    : matrix
                      ? "沿用所选行"
                      : b.schedule
                        ? "承接上问"
                        : "沿用主题"}{" "}
                {(matrix || q.topic) && <>· {matrix ? gridTopic : q.topic}</>}
                <ArrowUpRight size={12} />
              </button>
            )}
          {q.origin === "matched" && q.terms.length > 0 && (
            <span>{submissions ? "从共同议题举例" : "按标题定位"}</span>
          )}
          {!!hint && <span>查找{hint}</span>}
          {q.refinements.length > 0 && (
            <span>聚焦 {q.refinements.join(" · ")}</span>
          )}
          {q.origin === "cleared" && <span>已取消主题限定</span>}
        </div>
      </header>
      {guide}
      {finding && (
        <FindInReading
          b={b}
          start={finding}
          close={() => setFinding(undefined)}
        />
      )}
      {target && (
        <QuoteDialog
          result={result}
          target={target}
          choose={setTarget}
          close={() => setTarget(undefined)}
        />
      )}
    </article>
  );
}

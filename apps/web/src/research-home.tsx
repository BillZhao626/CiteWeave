import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { useQuery } from "@tanstack/react-query";
import {
  ArrowUp,
  ArrowUpRight,
  BookOpen,
  ScanLine,
  Network,
  History,
  Sparkles,
} from "lucide-react";
import { listKBs } from "./api";

export function ResearchHome() {
  const kbs = useQuery({ queryKey: ["kbs"], queryFn: listKBs });
  const [selected, setSelected] = useState("");
  const [question, setQuestion] = useState("");
  const kb = selected || kbs.data?.[0]?.id || "";
  const navigate = useNavigate();
  return (
    <section className="research-home">
      <div className="research-intro">
        <span className="research-mark">
          <ScanLine size={26} />
        </span>
        <p className="eyebrow">EVIDENCE-NATIVE RESEARCH</p>
        <h1>
          从一个好问题，
          <br />
          <span>走向有据可查的答案。</span>
        </h1>
        <p>深入技术文档。连接关键条件。让每一次研究，都能回到原文。</p>
      </div>
      <form
        className="research-composer"
        onSubmit={(event) => {
          event.preventDefault();
          if (kb && question.trim())
            void navigate(`/kb/${kb}?q=${encodeURIComponent(question.trim())}`);
        }}
      >
        <label className="sr-only" htmlFor="research-question">
          你想研究什么？
        </label>
        <textarea
          id="research-question"
          placeholder="你想研究什么？提出一个具体的技术问题…"
          value={question}
          onChange={(event) => setQuestion(event.target.value)}
          rows={3}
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
        进入工作区后确认文档范围再发送 · 答案引用绑定不可变来源版本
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
      <div className="research-entry-grid">
        <Link to="/library">
          <BookOpen size={19} />
          <h2>你的研究资料</h2>
          <p>{kbs.data?.length ?? 0} 个知识库 · 不可变文档版本</p>
          <span>
            浏览知识库 <ArrowUpRight size={14} />
          </span>
        </Link>
        <Link to="/runs?view=conversation">
          <History size={19} />
          <h2>回到研究现场</h2>
          <p>读取已有答案、引用与实际运行过程</p>
          <span>
            查看研究记录 <ArrowUpRight size={14} />
          </span>
        </Link>
        <Link to="/evaluation-workspace">
          <Network size={19} />
          <h2>理解答案质量</h2>
          <p>真实批次对比 · 保留缺失与失败</p>
          <span>
            打开质量中心 <ArrowUpRight size={14} />
          </span>
        </Link>
      </div>
      <footer className="research-principle">
        <span>
          01 <b>提出问题</b>
        </span>
        <i />
        <span>
          02 <b>阅读答案</b>
        </span>
        <i />
        <span>
          03 <b>核查依据</b>
        </span>
      </footer>
    </section>
  );
}

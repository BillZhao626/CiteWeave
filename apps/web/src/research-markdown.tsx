import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";
import {
  Children,
  isValidElement,
  cloneElement,
  createContext,
  useContext,
  type ReactNode,
} from "react";
import { CitationText } from "./citation-text";
import type { ResearchAnswerProps } from "./research-answer";
import "katex/dist/katex.min.css";

const AnswerContext = createContext<ResearchAnswerProps | null>(null);
function Prose({
  children,
  tag: Tag,
}: {
  children?: ReactNode;
  tag: "p" | "li" | "td" | "th" | "h2" | "h3" | "h4";
}) {
  const props = useContext(AnswerContext)!;
  // Decorate ordinary prose only. Code, links and MathML retain their own syntax.
  function citations(children: ReactNode): ReactNode {
    return Children.map(children, (child) => {
      if (typeof child === "string")
        return <CitationText {...props} text={child} />;
      if (
        isValidElement<{ children?: ReactNode; className?: string }>(child) &&
        ["strong", "em", "del"].includes(String(child.type))
      )
        return cloneElement(child, {}, citations(child.props.children));
      return child;
    });
  }
  return <Tag>{citations(children)}</Tag>;
}
// Stable renderer identities preserve the clicked citation across selection changes.
const components: Components = {
  p: ({ children }) => <Prose tag="p">{children}</Prose>,
  li: ({ children }) => <Prose tag="li">{children}</Prose>,
  td: ({ children }) => <Prose tag="td">{children}</Prose>,
  th: ({ children }) => <Prose tag="th">{children}</Prose>,
  h1: ({ children }) => <Prose tag="h2">{children}</Prose>,
  h2: ({ children }) => <Prose tag="h3">{children}</Prose>,
  h3: ({ children }) => <Prose tag="h4">{children}</Prose>,
  a: ({ href, children }) => (
    <a href={href} target="_blank" rel="noreferrer">
      {children}
    </a>
  ),
  img: ({ src, alt }) => (
    <a href={src} target="_blank" rel="noreferrer">
      {alt || "查看答案中的图像链接"}
    </a>
  ),
  table: ({ children }) => (
    <div className="answer-table">
      <table>{children}</table>
    </div>
  ),
};
export default function ResearchMarkdown(props: ResearchAnswerProps) {
  return (
    <AnswerContext value={props}>
      <div className="research-prose">
        <ReactMarkdown
          remarkPlugins={[remarkGfm, remarkMath]}
          rehypePlugins={[
            [
              rehypeKatex,
              { strict: "ignore", trust: false, maxExpand: 1000, maxSize: 30 },
            ],
          ]}
          components={components}
          skipHtml
        >
          {props.text}
        </ReactMarkdown>
      </div>
    </AnswerContext>
  );
}

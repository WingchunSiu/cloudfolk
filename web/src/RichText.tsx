import hljs from "highlight.js/lib/core";
import bash from "highlight.js/lib/languages/bash";
import css from "highlight.js/lib/languages/css";
import javascript from "highlight.js/lib/languages/javascript";
import json from "highlight.js/lib/languages/json";
import python from "highlight.js/lib/languages/python";
import sql from "highlight.js/lib/languages/sql";
import typescript from "highlight.js/lib/languages/typescript";
import xml from "highlight.js/lib/languages/xml";
import { Check, Copy, ExternalLink, WrapText } from "lucide-react";
import { isValidElement, memo, type ReactNode, useEffect, useState } from "react";
import Markdown, { type Components } from "react-markdown";
import gfm from "remark-gfm";

for (const [language, grammar] of Object.entries({
  bash,
  css,
  javascript,
  json,
  python,
  sql,
  typescript,
  xml,
}))
  hljs.registerLanguage(language, grammar);
hljs.registerAliases(["shell", "zsh"], { languageName: "bash" });

export function CopyButton({
  text,
  kind = "message",
  label = false,
}: {
  text: string;
  kind?: string;
  label?: boolean;
}) {
  const [feedback, show] = useState("");
  useEffect(() => {
    if (!feedback) return;
    const id = setTimeout(() => show(""), 1850);
    return () => clearTimeout(id);
  }, [feedback]);
  const action = "Copy " + kind;
  return (
    <button
      type="button"
      className="copy"
      aria-label={feedback || action}
      title={feedback || action}
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text);
          show("Copied");
        } catch {
          show("Copy failed");
        }
      }}
    >
      {feedback === "Copied" ? <Check /> : <Copy />}
      {label ? feedback || "Copy" : feedback && <span role="status">{feedback}</span>}
    </button>
  );
}
function Block({ children }: { children?: ReactNode }) {
  const [wrap, setWrap] = useState(false);
  if (!isValidElement<{ className?: string; children?: ReactNode }>(children))
    return <pre>{children}</pre>;
  const text = String(children.props.children ?? "").replace(/\n$/, "");
  const lang = children.props.className?.match(/language-([\w+#.-]+)/)?.[1]?.toLowerCase();
  // Only the highlighter produces HTML. Unknown languages use React text nodes.
  const grammar = lang && hljs.getLanguage(lang);
  return (
    <div className="codeblock">
      <div className="codebar">
        <span>{lang || "Plain text"}</span>
        <button
          type="button"
          aria-label="Wrap code"
          title="Wrap code"
          aria-pressed={wrap}
          onClick={() => setWrap(!wrap)}
        >
          <WrapText />
        </button>
        <CopyButton kind="code" text={text} label />
      </div>
      <pre tabIndex={0} className={wrap ? "wrapped" : undefined}>
        {grammar ? (
          <code
            dangerouslySetInnerHTML={{ __html: hljs.highlight(text, { language: lang }).value }}
          />
        ) : (
          <code>{text}</code>
        )}
      </pre>
    </div>
  );
}
const components: Components = {
  pre: Block,
  table: ({ children }) => (
    <div className="table-scroll" tabIndex={0}>
      <table>{children}</table>
    </div>
  ),
  a: ({ href, children }) =>
    href && /^https?:\/\//i.test(href) ? (
      <a href={href} target="_blank" rel="noopener noreferrer">
        {children}
        <ExternalLink size={12} />
      </a>
    ) : (
      <>{children}</>
    ),
  img: ({ alt }) => <em>{alt || "Image"}</em>,
};
export const RichText = memo(({ text }: { text: string }) => (
  <div className="prose" dir="auto">
    <Markdown skipHtml remarkPlugins={[gfm]} components={components}>
      {text}
    </Markdown>
  </div>
));

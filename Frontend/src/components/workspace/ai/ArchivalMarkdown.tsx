"use client";

import Markdown, { defaultUrlTransform, type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

interface ArchivalMarkdownProps {
  content: string;
  className?: string;
}

const ALLOWED_SAFE_HREF_RE = /^(https?:\/\/|mailto:)/i;

function sanitizeMarkdownHref(rawHref?: string): string | null {
  if (!rawHref) {
    return null;
  }
  const transformed = defaultUrlTransform(rawHref).trim();
  if (!transformed || !ALLOWED_SAFE_HREF_RE.test(transformed)) {
    return null;
  }
  return transformed;
}

const ARCHIVAL_COMPONENTS: Components = {
  h1: ({ children }) => (
    <h1 className="font-serif text-[18px] font-semibold text-[#1E1B18] mt-4 mb-2 pb-1 border-b border-[#D8CFC0] first:mt-0">
      {children}
    </h1>
  ),
  h2: ({ children }) => (
    <h2 className="font-serif text-[16px] font-semibold text-[#1E1B18] mt-4 mb-2 pb-1 border-b border-[#D8CFC0] first:mt-0">
      {children}
    </h2>
  ),
  h3: ({ children }) => (
    <h3 className="font-serif text-[14px] font-semibold text-[#7C241D] mt-3.5 mb-1.5 first:mt-0">
      {children}
    </h3>
  ),
  h4: ({ children }) => (
    <h4 className="font-serif text-[13px] font-semibold text-[#1E1B18] mt-3 mb-1 first:mt-0">
      {children}
    </h4>
  ),
  p: ({ children }) => (
    <p className="font-sans text-[13px] text-[#1E1B18] leading-relaxed my-2 first:mt-0 last:mb-0">
      {children}
    </p>
  ),
  strong: ({ children }) => <strong className="font-semibold text-[#1E1B18]">{children}</strong>,
  em: ({ children }) => <em className="italic text-[#5C5449]">{children}</em>,
  ul: ({ children }) => (
    <ul className="list-disc pl-5 my-2 space-y-1.5 text-[13px] text-[#1E1B18] marker:text-[#9A6B26]">
      {children}
    </ul>
  ),
  ol: ({ children }) => (
    <ol className="list-decimal pl-5 my-2 space-y-1.5 text-[13px] text-[#1E1B18] marker:text-[#7C241D] marker:font-mono">
      {children}
    </ol>
  ),
  li: ({ children }) => <li className="leading-relaxed pl-0.5">{children}</li>,
  hr: () => <hr className="my-3.5 border-0 border-t border-[#D8CFC0]" />,
  blockquote: ({ children }) => (
    <blockquote className="my-3 border-l-2 border-[#9A6B26] bg-[#F5F0E6] px-3.5 py-2.5 text-[13px] text-[#1E1B18] rounded-r-[2px]">
      {children}
    </blockquote>
  ),
  pre: ({ children }) => (
    <pre className="my-2.5 overflow-x-auto border border-[#D8CFC0] bg-[#F5F0E6] rounded-[2px] p-3 font-mono text-[12px] text-[#1E1B18]">
      {children}
    </pre>
  ),
  code: ({ className, children }) => {
    const isBlockCode = Boolean(className && className.includes("language-"));
    if (isBlockCode) {
      return <code className="font-mono text-[12px] text-[#1E1B18]">{children}</code>;
    }
    return (
      <code className="font-mono text-[12px] tabular-nums bg-[#F5F0E6] border border-[#D8CFC0] px-1.5 py-0.5 rounded-[2px] text-[#7C241D]">
        {children}
      </code>
    );
  },
  table: ({ children }) => (
    <div className="my-3 overflow-x-auto border border-[#D8CFC0] rounded-[2px]">
      <table className="w-full border-collapse text-left text-[12px]">{children}</table>
    </div>
  ),
  thead: ({ children }) => <thead className="bg-[#F5F0E6] text-[#5C5449]">{children}</thead>,
  th: ({ children }) => (
    <th className="border-b border-[#D8CFC0] px-2.5 py-1.5 font-mono text-[11px] uppercase tracking-[0.04em]">
      {children}
    </th>
  ),
  td: ({ children }) => (
    <td className="border-t border-[#D8CFC0] px-2.5 py-1.5 font-sans text-[#1E1B18] align-top">
      {children}
    </td>
  ),
  a: ({ href, children }) => {
    const safeHref = sanitizeMarkdownHref(href);
    if (!safeHref) {
      return <span className="text-[#5C5449]">{children}</span>;
    }
    return (
      <a
        href={safeHref}
        target="_blank"
        rel="noopener noreferrer"
        className="text-[#7C241D] underline decoration-[#9A6B26]/60 underline-offset-2 hover:text-[#5F1A15]"
      >
        {children}
      </a>
    );
  },
};

export function ArchivalMarkdown({ content, className }: ArchivalMarkdownProps) {
  if (!content.trim()) {
    return null;
  }

  return (
    <div className={className ? `min-w-0 ${className}` : "min-w-0"}>
      <Markdown
        remarkPlugins={[remarkGfm]}
        urlTransform={defaultUrlTransform}
        components={ARCHIVAL_COMPONENTS}
      >
        {content}
      </Markdown>
    </div>
  );
}

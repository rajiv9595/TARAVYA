export type MarkdownInlineSpan =
  | { kind: "text"; text: string }
  | { kind: "bold"; text: string }
  | { kind: "italic"; text: string }
  | { kind: "code"; text: string }
  | { kind: "link"; text: string; href: string };

export type MarkdownBlock =
  | { kind: "heading"; level: 1 | 2 | 3 | 4; spans: MarkdownInlineSpan[] }
  | { kind: "paragraph"; spans: MarkdownInlineSpan[] }
  | { kind: "blockquote"; spans: MarkdownInlineSpan[] }
  | { kind: "bulletList"; items: MarkdownInlineSpan[][] }
  | { kind: "orderedList"; items: { marker: string; spans: MarkdownInlineSpan[] }[] }
  | { kind: "table"; headers: MarkdownInlineSpan[][]; rows: MarkdownInlineSpan[][][] }
  | { kind: "codeBlock"; text: string }
  | { kind: "divider" };

const HEADING_RE = /^(#{1,4})\s+(.+?)\s*#*$/;
const DIVIDER_RE = /^\s*(?:---+|\*\*\*+|___+)\s*$/;
const BULLET_RE = /^\s*[-*•]\s+(.+)$/;
const ORDERED_RE = /^\s*(\d+)\.\s+(.+)$/;
const BLOCKQUOTE_RE = /^\s*>\s?(.*)$/;
const CODE_FENCE_RE = /^\s*```/;
const TABLE_SEPARATOR_RE = /^\s*\|?(?:\s*:?-{2,}:?\s*\|)+\s*:?-{2,}:?\s*\|?\s*$/;
const TABLE_SIMPLE_SEP_RE = /^\s*\|\s*:?-{2,}:?\s*\|\s*$/;
const SAFE_HREF_RE = /^(https?:\/\/|mailto:)/i;

const INLINE_TOKEN_RE =
  /(`[^`\n]+`|\*\*[^*\n]+?\*\*|__[^_\n]+?__|\[[^\]\n]+\]\([^)\s\n]+\)|\*[^*\n]+?\*|(?<![a-zA-Z0-9])_[^_\n]+?_(?![a-zA-Z0-9]))/g;

export function parseInlineMarkdown(text: string): MarkdownInlineSpan[] {
  if (!text) {
    return [];
  }

  const spans: MarkdownInlineSpan[] = [];
  let cursor = 0;

  INLINE_TOKEN_RE.lastIndex = 0;
  let match: RegExpExecArray | null = INLINE_TOKEN_RE.exec(text);

  while (match !== null) {
    const token = match[0];
    const start = match.index;

    if (start > cursor) {
      spans.push({ kind: "text", text: text.slice(cursor, start) });
    }

    if (token.startsWith("`") && token.endsWith("`")) {
      spans.push({ kind: "code", text: token.slice(1, -1) });
    } else if (
      (token.startsWith("**") && token.endsWith("**")) ||
      (token.startsWith("__") && token.endsWith("__"))
    ) {
      spans.push({ kind: "bold", text: token.slice(2, -2) });
    } else if (token.startsWith("[")) {
      const linkMatch = /^\[([^\]\n]+)\]\(([^)\s\n]+)\)$/.exec(token);
      if (linkMatch) {
        const label = linkMatch[1];
        const rawHref = linkMatch[2].trim();
        if (SAFE_HREF_RE.test(rawHref)) {
          spans.push({ kind: "link", text: label, href: rawHref });
        } else {
          spans.push({ kind: "text", text: label });
        }
      } else {
        spans.push({ kind: "text", text: token });
      }
    } else if (
      (token.startsWith("*") && token.endsWith("*")) ||
      (token.startsWith("_") && token.endsWith("_"))
    ) {
      spans.push({ kind: "italic", text: token.slice(1, -1) });
    } else {
      spans.push({ kind: "text", text: token });
    }

    cursor = start + token.length;
    match = INLINE_TOKEN_RE.exec(text);
  }

  if (cursor < text.length) {
    spans.push({ kind: "text", text: text.slice(cursor) });
  }

  return spans;
}

function isTableSeparatorLine(line: string): boolean {
  return TABLE_SEPARATOR_RE.test(line) || TABLE_SIMPLE_SEP_RE.test(line);
}

function splitPipeRow(line: string): string[] {
  let trimmed = line.trim();
  if (trimmed.startsWith("|")) {
    trimmed = trimmed.slice(1);
  }
  if (trimmed.endsWith("|")) {
    trimmed = trimmed.slice(0, -1);
  }
  return trimmed.split("|").map((cell) => cell.trim());
}

function looksLikeTableRow(line: string): boolean {
  const trimmed = line.trim();
  return trimmed.includes("|") && splitPipeRow(trimmed).length >= 1;
}

function isBlockStarter(lines: string[], idx: number): boolean {
  const line = lines[idx] ?? "";
  if (!line.trim()) {
    return true;
  }
  if (
    CODE_FENCE_RE.test(line) ||
    DIVIDER_RE.test(line) ||
    HEADING_RE.test(line) ||
    BULLET_RE.test(line) ||
    ORDERED_RE.test(line) ||
    BLOCKQUOTE_RE.test(line)
  ) {
    return true;
  }
  if (
    idx + 1 < lines.length &&
    looksLikeTableRow(line) &&
    isTableSeparatorLine(lines[idx + 1] ?? "")
  ) {
    return true;
  }
  return false;
}

export function parseMarkdownBlocks(rawContent: string): MarkdownBlock[] {
  const normalized = rawContent.replace(/\r\n?/g, "\n").trim();
  if (!normalized) {
    return [];
  }

  const lines = normalized.split("\n");
  const blocks: MarkdownBlock[] = [];
  let idx = 0;

  while (idx < lines.length) {
    const line = lines[idx];

    if (!line.trim()) {
      idx += 1;
      continue;
    }

    // Fenced code block
    if (CODE_FENCE_RE.test(line)) {
      idx += 1;
      const codeLines: string[] = [];
      while (idx < lines.length && !CODE_FENCE_RE.test(lines[idx])) {
        codeLines.push(lines[idx]);
        idx += 1;
      }
      if (idx < lines.length && CODE_FENCE_RE.test(lines[idx])) {
        idx += 1;
      }
      blocks.push({ kind: "codeBlock", text: codeLines.join("\n") });
      continue;
    }

    // Horizontal rule
    if (DIVIDER_RE.test(line)) {
      blocks.push({ kind: "divider" });
      idx += 1;
      continue;
    }

    // Heading (# .. ####)
    const headingMatch = HEADING_RE.exec(line.trim());
    if (headingMatch) {
      const level = Math.min(4, Math.max(1, headingMatch[1].length)) as 1 | 2 | 3 | 4;
      blocks.push({
        kind: "heading",
        level,
        spans: parseInlineMarkdown(headingMatch[2]),
      });
      idx += 1;
      continue;
    }

    // Pipe-delimited Markdown table
    if (
      idx + 1 < lines.length &&
      looksLikeTableRow(line) &&
      isTableSeparatorLine(lines[idx + 1])
    ) {
      const rawHeaders = splitPipeRow(line);
      const colCount = Math.max(1, rawHeaders.length);
      const headers = rawHeaders.map((cell) => parseInlineMarkdown(cell));
      idx += 2;

      const rows: MarkdownInlineSpan[][][] = [];
      while (idx < lines.length && lines[idx].trim() && looksLikeTableRow(lines[idx])) {
        const rawCells = splitPipeRow(lines[idx]);
        const normalizedCells: MarkdownInlineSpan[][] = [];
        for (let c = 0; c < colCount; c += 1) {
          normalizedCells.push(parseInlineMarkdown(rawCells[c] ?? ""));
        }
        rows.push(normalizedCells);
        idx += 1;
      }

      blocks.push({ kind: "table", headers, rows });
      continue;
    }

    // Blockquote
    if (BLOCKQUOTE_RE.test(line)) {
      const quoteLines: string[] = [];
      while (idx < lines.length) {
        const qMatch = BLOCKQUOTE_RE.exec(lines[idx]);
        if (!qMatch) {
          break;
        }
        quoteLines.push(qMatch[1].trim());
        idx += 1;
      }
      blocks.push({
        kind: "blockquote",
        spans: parseInlineMarkdown(quoteLines.filter(Boolean).join(" ")),
      });
      continue;
    }

    // Bullet list
    if (BULLET_RE.test(line)) {
      const items: MarkdownInlineSpan[][] = [];
      while (idx < lines.length) {
        const bMatch = BULLET_RE.exec(lines[idx]);
        if (!bMatch) {
          break;
        }
        items.push(parseInlineMarkdown(bMatch[1].trim()));
        idx += 1;
      }
      blocks.push({ kind: "bulletList", items });
      continue;
    }

    // Ordered list
    if (ORDERED_RE.test(line)) {
      const items: { marker: string; spans: MarkdownInlineSpan[] }[] = [];
      while (idx < lines.length) {
        const oMatch = ORDERED_RE.exec(lines[idx]);
        if (!oMatch) {
          break;
        }
        items.push({
          marker: `${oMatch[1]}.`,
          spans: parseInlineMarkdown(oMatch[2].trim()),
        });
        idx += 1;
      }
      blocks.push({ kind: "orderedList", items });
      continue;
    }

    // Paragraph (join contiguous non-starter lines)
    const paraLines: string[] = [line.trim()];
    idx += 1;
    while (idx < lines.length && !isBlockStarter(lines, idx)) {
      paraLines.push(lines[idx].trim());
      idx += 1;
    }
    blocks.push({
      kind: "paragraph",
      spans: parseInlineMarkdown(paraLines.join(" ")),
    });
  }

  return blocks;
}

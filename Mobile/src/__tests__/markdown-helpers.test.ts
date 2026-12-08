import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { parseInlineMarkdown, parseMarkdownBlocks } from "../lib/markdown-helpers.ts";

describe("markdown-helpers native archival parser", () => {
  it("parses headings (#..####), paragraphs, dividers, blockquotes, and lists cleanly", () => {
    const md = [
      "# Major Assessment",
      "## Dasha Convergence",
      "### Timing Notes",
      "",
      "The native holds **Swakshetra Jupiter** with *calm steadiness* in `shukla_paksha`.",
      "",
      "> Classical Rule: Jupiter aspects protect the 7th bhava.",
      "",
      "---",
      "",
      "- Primary window: Jan–Mar",
      "- Secondary transit: `Jupiter H5`",
      "",
      "1. Recite mantra daily",
      "2. Observe **Guruvara** fast",
    ].join("\n");

    const blocks = parseMarkdownBlocks(md);
    assert.equal(blocks[0]?.kind, "heading");
    assert.equal(blocks[0].level, 1);
    assert.equal(blocks[1]?.kind, "heading");
    assert.equal(blocks[1].level, 2);
    assert.equal(blocks[2]?.kind, "heading");
    assert.equal(blocks[2].level, 3);

    const para = blocks[3];
    assert.equal(para?.kind, "paragraph");
    assert.ok(para.spans.some((s) => s.kind === "bold" && s.text === "Swakshetra Jupiter"));
    assert.ok(para.spans.some((s) => s.kind === "italic" && s.text === "calm steadiness"));
    assert.ok(para.spans.some((s) => s.kind === "code" && s.text === "shukla_paksha"));

    assert.equal(blocks[4]?.kind, "blockquote");
    assert.equal(blocks[5]?.kind, "divider");
    assert.equal(blocks[6]?.kind, "bulletList");
    assert.equal(blocks[6].items.length, 2);
    assert.equal(blocks[7]?.kind, "orderedList");
    assert.equal(blocks[7].items.length, 2);
    assert.equal(blocks[7].items[1]?.marker, "2.");
  });

  it("parses pipe-delimited Markdown tables without leaking raw pipes or separators", () => {
    const md = [
      "### Convergence Timing Table",
      "",
      "| System | Window | Assessment |",
      "| :--- | :--- | :---: |",
      "| Parashari | **2026-11 to 2027-02** | Favorable |",
      "| KP 249 | 2027-01 Onwards | `Confirmed` |",
    ].join("\n");

    const blocks = parseMarkdownBlocks(md);
    assert.equal(blocks.length, 2);
    assert.equal(blocks[0]?.kind, "heading");

    const table = blocks[1];
    assert.equal(table?.kind, "table");
    assert.equal(table.headers.length, 3);
    assert.equal(table.headers[0]?.[0]?.text, "System");
    assert.equal(table.headers[2]?.[0]?.text, "Assessment");
    assert.equal(table.rows.length, 2);
    assert.equal(table.rows[0]?.[1]?.[0]?.kind, "bold");
    assert.equal(table.rows[1]?.[2]?.[0]?.kind, "code");
  });

  it("sanitizes unsafe javascript: markdown links and preserves snake_case tokens", () => {
    const spans = parseInlineMarkdown(
      "Check [malicious](javascript:alert(1)) and [docs](https://taravya.in) plus `shukla_paksha` and lagna_lord_strength.",
    );
    assert.ok(!spans.some((s) => s.kind === "link" && s.href.startsWith("javascript:")));
    assert.ok(spans.some((s) => s.kind === "link" && s.href === "https://taravya.in"));
    assert.ok(!spans.some((s) => s.kind === "italic"));
  });
});

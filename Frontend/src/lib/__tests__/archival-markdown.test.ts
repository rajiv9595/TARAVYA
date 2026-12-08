import assert from "node:assert/strict";
import fs from "node:fs";
import * as nodeModule from "node:module";
import { describe, it } from "node:test";
import { fileURLToPath } from "node:url";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import ts from "typescript";

type LoadHook = (
  url: string,
  context: unknown,
  nextLoad: (nextUrl: string, nextContext: unknown) => unknown,
) => unknown;
type RegisterHooksFn = (hooks: { load: LoadHook }) => void;

const registerHooks = (nodeModule as unknown as { registerHooks: RegisterHooksFn }).registerHooks;

registerHooks({
  load(url, context, nextLoad) {
    if (url.endsWith(".tsx")) {
      const source = fs.readFileSync(fileURLToPath(url), "utf8");
      const transpiled = ts.transpileModule(source, {
        fileName: fileURLToPath(url),
        compilerOptions: {
          target: ts.ScriptTarget.ES2022,
          module: ts.ModuleKind.ESNext,
          jsx: ts.JsxEmit.ReactJSX,
          esModuleInterop: true,
        },
      });
      return {
        format: "module",
        shortCircuit: true,
        source: transpiled.outputText,
      };
    }
    return nextLoad(url, context);
  },
});

const { ArchivalMarkdown } = await import("../../components/workspace/ai/ArchivalMarkdown.tsx");

describe("ArchivalMarkdown", () => {
  it("renders archival headings, bold emphasis, bullet/numbered lists, blockquote, and dividers cleanly", () => {
    const sample = [
      "### Career Trajectory & Dasha Outlook",
      "",
      "Your **Taurus Lagna** and **Venus Mahadasha** are well placed.",
      "",
      "- **Parashari View:** Strong 10th house connection.",
      "- **KP Timing:** Favorable 6th and 10th significators.",
      "",
      "1. Focus on steady authority.",
      "2. Pacify Saturn gently.",
      "",
      "> *Om Sham Shanicharaya Namah* — Saturday sesame daan.",
      "",
      "---",
      "",
      "Final balanced guidance with a [reference](https://findahelpline.com/).",
    ].join("\n");

    const html = renderToStaticMarkup(React.createElement(ArchivalMarkdown, { content: sample }));

    assert.match(html, /<h3[^>]*>Career Trajectory &amp; Dasha Outlook<\/h3>/);
    assert.match(html, /<strong[^>]*>Taurus Lagna<\/strong>/);
    assert.match(html, /<ul[^>]*>[\s\S]*<li[^>]*>/);
    assert.match(html, /<ol[^>]*>[\s\S]*<li[^>]*>/);
    assert.match(html, /<blockquote[^>]*>/);
    assert.match(html, /<hr[^>]*\/>/);
    assert.match(html, /href="https:\/\/findahelpline\.com\/"/);
    assert.ok(!html.includes("### "));
    assert.ok(!html.includes("**Taurus"));
    assert.ok(!html.includes("---"));
  });

  it("blocks raw HTML execution and unsafe javascript links", () => {
    const unsafe = [
      "Safe text <script>alert(1)</script> inline.",
      "",
      "Bad link [click me](javascript:alert(2)).",
    ].join("\n");

    const html = renderToStaticMarkup(React.createElement(ArchivalMarkdown, { content: unsafe }));

    assert.ok(!html.includes("<script>"));
    assert.ok(!html.includes("javascript:alert"));
    assert.match(html, /<span[^>]*>click me<\/span>/);
  });
});

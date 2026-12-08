import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { describe, it } from "node:test";
import { fileURLToPath } from "node:url";
import {
  ARCHIVAL_COLORS,
  ARCHIVAL_FONTS,
  ARCHIVAL_RADII,
  ARCHIVAL_SEMANTIC,
  ARCHIVAL_TOKENS,
} from "../tokens/archival.ts";

function collectTsFiles(dir: string): string[] {
  const out: string[] = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.name === "__tests__") {
      continue;
    }
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) {
      out.push(...collectTsFiles(full));
    } else if (entry.name.endsWith(".ts")) {
      out.push(full);
    }
  }
  return out;
}

describe("archival-tokens and platform boundary", () => {
  it("exposes exact TARAVYA Archival Parchment & Classical Ink palette and typography keys", () => {
    assert.equal(ARCHIVAL_COLORS.parchment, "#F5F0E6");
    assert.equal(ARCHIVAL_COLORS.surface, "#FAF7F0");
    assert.equal(ARCHIVAL_COLORS.parchmentDeep, "#EFE8DA");
    assert.equal(ARCHIVAL_COLORS.border, "#D8CFC0");
    assert.equal(ARCHIVAL_COLORS.ink, "#1E1B18");
    assert.equal(ARCHIVAL_COLORS.inkMuted, "#5C5449");
    assert.equal(ARCHIVAL_COLORS.crimson, "#7C241D");
    assert.equal(ARCHIVAL_COLORS.gold, "#9A6B26");
    assert.equal(ARCHIVAL_COLORS.sage, "#2D6A4F");

    assert.equal(ARCHIVAL_FONTS.serif, "Noto Serif");
    assert.equal(ARCHIVAL_FONTS.sans, "IBM Plex Sans");
    assert.equal(ARCHIVAL_FONTS.mono, "IBM Plex Mono");
    assert.equal(ARCHIVAL_RADII.sm, 2);
    assert.equal(ARCHIVAL_SEMANTIC.favorable.text, "#2D6A4F");
    assert.equal(ARCHIVAL_TOKENS.colors.crimson, "#7C241D");
  });

  it("enforces zero web/react/RN platform imports or browser storage globals inside packages/shared/src", () => {
    const sharedSrcDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
    const files = collectTsFiles(sharedSrcDir);
    assert.ok(files.length >= 15, `expected >= 15 shared modules, found ${files.length}`);

    const forbiddenPatterns: readonly { label: string; regex: RegExp }[] = [
      { label: "react import", regex: /from\s+["']react(?:\/|["'])/ },
      { label: "react-dom import", regex: /from\s+["']react-dom(?:\/|["'])/ },
      { label: "next import", regex: /from\s+["']next(?:\/|["'])/ },
      { label: "react-native import", regex: /from\s+["']react-native(?:\/|["'])/ },
      { label: "window global", regex: /\bwindow\b/ },
      { label: "document global", regex: /\bdocument\b/ },
      { label: "localStorage/sessionStorage", regex: /\b(?:localStorage|sessionStorage)\b/ },
    ];

    for (const filePath of files) {
      const text = fs.readFileSync(filePath, "utf8");
      for (const check of forbiddenPatterns) {
        assert.equal(
          check.regex.test(text),
          false,
          `Platform boundary violation (${check.label}) in ${filePath}`,
        );
      }
    }
  });
});

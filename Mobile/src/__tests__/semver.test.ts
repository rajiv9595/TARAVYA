import assert from "node:assert/strict";
import { describe, it } from "node:test";
import { compareSemver, isClientOutdated, parseSemver } from "../lib/semver.ts";

describe("semver utilities", () => {
  it("parses standard, v-prefixed, and prerelease semver strings", () => {
    assert.deepEqual(parseSemver("1.0.0"), [1, 0, 0]);
    assert.deepEqual(parseSemver("v2.14.3"), [2, 14, 3]);
    assert.deepEqual(parseSemver("1.4.0-rc.1+build42"), [1, 4, 0]);
    assert.equal(parseSemver("invalid"), null);
    assert.equal(parseSemver("1.2"), null);
    assert.equal(parseSemver(null), null);
  });

  it("compares numeric semver segments accurately", () => {
    assert.equal(compareSemver("1.0.0", "1.0.0"), 0);
    assert.equal(compareSemver("1.2.0", "1.10.0"), -1);
    assert.equal(compareSemver("2.0.0", "1.9.9"), 1);
    assert.equal(compareSemver("1.0.0", "bad"), null);
  });

  it("detects outdated client versions safely without false positives", () => {
    assert.equal(isClientOutdated("1.0.0", "1.0.1"), true);
    assert.equal(isClientOutdated("1.0.0", "1.0.0"), false);
    assert.equal(isClientOutdated("1.2.0", "1.0.9"), false);
    assert.equal(isClientOutdated("1.0.0", null), false);
    assert.equal(isClientOutdated("1.0.0", "invalid"), false);
  });
});

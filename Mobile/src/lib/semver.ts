export type SemverTuple = readonly [number, number, number];

export function parseSemver(raw: string | null | undefined): SemverTuple | null {
  if (!raw) {
    return null;
  }
  const cleaned = raw.trim().replace(/^v/i, "");
  const match = /^(\d+)\.(\d+)\.(\d+)(?:[-+].*)?$/.exec(cleaned);
  if (!match) {
    return null;
  }
  const major = Number.parseInt(match[1], 10);
  const minor = Number.parseInt(match[2], 10);
  const patch = Number.parseInt(match[3], 10);
  if (
    !Number.isSafeInteger(major) ||
    !Number.isSafeInteger(minor) ||
    !Number.isSafeInteger(patch)
  ) {
    return null;
  }
  return [major, minor, patch];
}

export function compareSemver(a: string, b: string): -1 | 0 | 1 | null {
  const pa = parseSemver(a);
  const pb = parseSemver(b);
  if (!pa || !pb) {
    return null;
  }
  for (let i = 0; i < 3; i += 1) {
    if (pa[i] < pb[i]) {
      return -1;
    }
    if (pa[i] > pb[i]) {
      return 1;
    }
  }
  return 0;
}

export function isClientOutdated(
  currentVersion: string,
  minRequiredVersion: string | null | undefined,
): boolean {
  if (!minRequiredVersion) {
    return false;
  }
  return compareSemver(currentVersion, minRequiredVersion) === -1;
}

"""Reproducible Swiss Ephemeris (.se1) fetch and SHA-256 verification CLI.

Downloads the approved V1 (1800-2399 AD) Swiss Ephemeris data files from a pinned
upstream ``aloistr/swisseph`` commit, verifies exact byte sizes and SHA-256 digests,
and atomically installs them into ``Backend/ephe/``.
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Final

SWISSEPH_COMMIT: Final[str] = "255717a309b3f14d1c7610baa1810b1d74510437"
BASE_URL: Final[str] = f"https://raw.githubusercontent.com/aloistr/swisseph/{SWISSEPH_COMMIT}/ephe"


@dataclass(frozen=True, slots=True)
class EphemerisArtifact:
    """Pinned Swiss Ephemeris binary file specification."""

    filename: str
    expected_bytes: int
    sha256: str


V1_ARTIFACTS: Final[tuple[EphemerisArtifact, ...]] = (
    EphemerisArtifact(
        filename="sepl_18.se1",
        expected_bytes=864591,
        sha256="9f057b316b1890a7f9340d0bf92db96edbab4939dbcc54762b62f6a70a059eb0",
    ),
    EphemerisArtifact(
        filename="semo_18.se1",
        expected_bytes=1304771,
        sha256="1ca07bd67c24374d77226180c20a4f9996cba013697894810518e7eb582ca4f7",
    ),
    EphemerisArtifact(
        filename="seas_18.se1",
        expected_bytes=240041,
        sha256="911a60ed2d706049dab426c03ebc58978fbef20ffd22f9ad957daa2a721e7d89",
    ),
)


def compute_sha256(file_path: Path) -> tuple[int, str]:
    """Return ``(byte_size, sha256_hex)`` for an existing file."""
    hasher = hashlib.sha256()
    total_bytes = 0
    with file_path.open("rb") as handle:
        while chunk := handle.read(65536):
            total_bytes += len(chunk)
            hasher.update(chunk)
    return total_bytes, hasher.hexdigest()


def verify_artifact(target_path: Path, artifact: EphemerisArtifact) -> bool:
    """Return True iff ``target_path`` exists and matches expected size and SHA-256."""
    if not target_path.is_file():
        return False
    size, digest = compute_sha256(target_path)
    return size == artifact.expected_bytes and digest == artifact.sha256


def download_with_retry(
    url: str,
    dest_tmp: Path,
    timeout_seconds: float,
    max_attempts: int,
) -> None:
    """Download ``url`` into ``dest_tmp`` using bounded timeouts and exponential backoff."""
    last_error: Exception | None = None
    for attempt in range(1, max_attempts + 1):
        try:
            request = urllib.request.Request(
                url,
                headers={"User-Agent": "taravya-ephemeris-fetcher/1.0"},
            )
            with (
                urllib.request.urlopen(request, timeout=timeout_seconds) as response,
                dest_tmp.open("wb") as out,
            ):
                while chunk := response.read(65536):
                    out.write(chunk)
            return
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
            if dest_tmp.exists():
                dest_tmp.unlink(missing_ok=True)
            if attempt < max_attempts:
                backoff_seconds = min(2.0 ** (attempt - 1), 8.0)
                print(
                    f"Download failed ({exc}); retrying in {backoff_seconds:.1f}s "
                    f"[{attempt}/{max_attempts}]...",
                    file=sys.stderr,
                )
                time.sleep(backoff_seconds)
    raise RuntimeError(f"Failed to download {url} after {max_attempts} attempts") from last_error


def sync_ephemeris(
    ephe_dir: Path,
    *,
    verify_only: bool = False,
    force: bool = False,
    timeout_seconds: float = 30.0,
    max_attempts: int = 3,
) -> int:
    """Fetch and/or verify all V1 Swiss Ephemeris files in ``ephe_dir``."""
    ephe_dir.mkdir(parents=True, exist_ok=True)

    for artifact in V1_ARTIFACTS:
        target = ephe_dir / artifact.filename
        if not force and verify_artifact(target, artifact):
            print(f"[OK] {artifact.filename} verified ({artifact.sha256[:12]}...)")
            continue

        if verify_only:
            print(
                f"[FAIL] {artifact.filename} missing or checksum mismatch at {target}",
                file=sys.stderr,
            )
            return 1

        url = f"{BASE_URL}/{artifact.filename}"
        tmp_path = ephe_dir / f"{artifact.filename}.tmp"
        print(f"[FETCH] {artifact.filename} <- {url}")
        download_with_retry(
            url=url,
            dest_tmp=tmp_path,
            timeout_seconds=timeout_seconds,
            max_attempts=max_attempts,
        )

        size, digest = compute_sha256(tmp_path)
        if size != artifact.expected_bytes or digest != artifact.sha256:
            tmp_path.unlink(missing_ok=True)
            raise RuntimeError(
                f"Checksum verification failed for {artifact.filename}: "
                f"got size={size}, sha256={digest}; "
                f"expected size={artifact.expected_bytes}, sha256={artifact.sha256}"
            )

        os.replace(tmp_path, target)
        print(f"[INSTALLED] {artifact.filename} ({size} bytes, sha256={digest[:12]}...)")

    return 0


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI options."""
    default_ephe = Path(
        os.environ.get("TARAVYA_EPHE_DIR", str(Path(__file__).resolve().parents[1] / "ephe"))
    )
    parser = argparse.ArgumentParser(
        description="Fetch and SHA-256 verify Swiss Ephemeris (.se1) V1 files.",
    )
    parser.add_argument(
        "--ephe-dir",
        type=Path,
        default=default_ephe,
        help="Target directory for .se1 files (defaults to TARAVYA_EPHE_DIR or Backend/ephe).",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Verify existing .se1 files without downloading.",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-download files even if already present and valid.",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=30.0,
        help="HTTP read timeout in seconds per attempt.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    args = parse_args(argv)
    return sync_ephemeris(
        ephe_dir=args.ephe_dir,
        verify_only=args.verify_only,
        force=args.force,
        timeout_seconds=args.timeout,
    )


if __name__ == "__main__":
    raise SystemExit(main())

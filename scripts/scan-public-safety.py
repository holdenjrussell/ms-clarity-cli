#!/usr/bin/env python3
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
EXCLUDED_DIRS = {".git", ".venv", "__pycache__", "build", "dist", ".pytest_cache", ".ruff_cache"}
ALLOWED_DOTENV = {".env.example"}
CLIENT_MARKERS = (
    "vita" + "hustle",
    "openclaw_" + "vita" + "hustle",
    "/Users/" + "nova",
    "/Volumes/" + "VitaPostgres",
    "ai.hermes.cron." + "vita",
)
SECRET_PATTERNS = {
    "GitHub token": re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b"),
    "Slack token": re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{20,}\b"),
    "AWS access key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "private key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
    "Clarity token assignment": re.compile(
        r"(?im)^\s*CLARITY_API_TOKEN\s*=\s*(?![\"']?(?:$|replace|example|your|synthetic))[A-Za-z0-9._-]{16,}"
    ),
    "database password": re.compile(
        r"postgres(?:ql)?://[^:\s]+:(?!(?:replace-with-|synthetic-|\{|\$))[^@\s]+@",
        re.IGNORECASE,
    ),
    "Slack channel id": re.compile(r"\bC0[A-Z0-9]{8,}\b"),
}


def candidate_files() -> list[Path]:
    files: list[Path] = []
    for path in ROOT.rglob("*"):
        if not path.is_file() or any(part in EXCLUDED_DIRS for part in path.relative_to(ROOT).parts):
            continue
        files.append(path)
    return sorted(files)


def read_text(path: Path) -> str | None:
    raw = path.read_bytes()
    if b"\x00" in raw:
        return None
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return None


def main() -> int:
    failures: list[str] = []
    scanned = 0
    for path in candidate_files():
        relative = path.relative_to(ROOT)
        if relative.name.startswith(".env") and relative.name not in ALLOWED_DOTENV:
            failures.append(f"unexpected environment file: {relative}")
        text = read_text(path)
        if text is None:
            continue
        scanned += 1
        lowered = text.lower()
        for marker in CLIENT_MARKERS:
            if marker.lower() in lowered:
                failures.append(f"client-specific marker in {relative}: {marker}")
        for label, pattern in SECRET_PATTERNS.items():
            if pattern.search(text):
                failures.append(f"possible {label} in {relative}")
    if failures:
        print("Public-safety scan failed:", file=sys.stderr)
        for failure in failures:
            print(f"- {failure}", file=sys.stderr)
        return 1
    print(f"Public-safety scan passed: {scanned} text files checked.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path


def main() -> int:
    skill_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("skills/microsoft-clarity")
    skill_file = skill_dir / "SKILL.md"
    metadata_file = skill_dir / "agents" / "openai.yaml"
    failures: list[str] = []
    if not skill_file.is_file():
        failures.append("SKILL.md is missing")
    else:
        text = skill_file.read_text(encoding="utf-8")
        if not text.startswith("---\n") or "\n---\n" not in text[4:]:
            failures.append("SKILL.md frontmatter is missing or malformed")
        if "name: microsoft-clarity" not in text:
            failures.append("SKILL.md name is not microsoft-clarity")
        if "description:" not in text:
            failures.append("SKILL.md description is missing")
        if "TODO" in text:
            failures.append("SKILL.md contains TODO placeholders")
        if len(text.splitlines()) > 500:
            failures.append("SKILL.md exceeds 500 lines")
    if not metadata_file.is_file():
        failures.append("agents/openai.yaml is missing")
    else:
        metadata = metadata_file.read_text(encoding="utf-8")
        if "$microsoft-clarity" not in metadata:
            failures.append("openai.yaml default prompt does not mention $microsoft-clarity")
    if failures:
        for failure in failures:
            print(f"ERROR: {failure}", file=sys.stderr)
        return 1
    print(f"Skill validation passed: {skill_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

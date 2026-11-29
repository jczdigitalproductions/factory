"""Check seat mandates are well-formed and generic.

  python lint_mandates.py ../mandates                     # header + generic checks
  python lint_mandates.py ../mandates --spec spec1.md ... # also flag spec-specific terms
  python lint_mandates.py ../mandates --workdir ~/band/band-work/result   # inherited instructions

Checks
 1. First lines are `Harness:`, `Model:`, optional `Effort:` with real (non-placeholder) values
    when --strict is given (use --strict right before the submitted run).
 2. No spec-specific tokens: endpoints (/path), CONSTANT_CASE field/error names, test IDs,
    and any distinctive term that appears in a supplied spec file.
 3. No inherited instruction files (CLAUDE.md, AGENTS.md, .cursorrules, .mcp.json, GEMINI.md)
    in the working directory, its parents, or the user's harness config that could make
    mandates project-specific.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

GENERIC_ALLOW = {
    "SHA", "PASS", "FAIL", "ACCEPT", "RETURN", "HTTP", "JSON", "README", "RUN", "MD",
    "API", "CLI", "OS", "ID", "URL",
}
INHERITED = ["CLAUDE.md", "AGENTS.md", "GEMINI.md", ".cursorrules", ".mcp.json", "CLAUDE.local.md"]


def header_issues(text: str, strict: bool) -> list[str]:
    lines = [l.strip() for l in text.splitlines() if l.strip()][:3]
    out = []
    if not lines or not lines[0].startswith("Harness:"):
        out.append("line 1 must be 'Harness: <name>'")
    if len(lines) < 2 or not lines[1].startswith("Model:"):
        out.append("line 2 must be 'Model: <exact model id>'")
    if strict:
        for l in lines[:3]:
            if "<" in l and ">" in l:
                out.append(f"placeholder not filled: {l}")
    return out


def spec_terms(spec_paths: list[Path]) -> set[str]:
    terms: set[str] = set()
    for p in spec_paths:
        t = p.read_text(errors="replace")
        terms |= set(re.findall(r"`([^`\s]{3,40})`", t))           # code-formatted names
        terms |= set(re.findall(r"\b[A-Z][A-Z0-9_]{3,}\b", t))      # CONSTANT_CASE
        terms |= set(re.findall(r"(?<!\w)/[a-z][a-z0-9_/{}-]{2,}", t))  # endpoints
    return {x for x in terms if x not in GENERIC_ALLOW}


def generic_issues(text: str, terms: set[str]) -> list[str]:
    out = []
    for m in re.findall(r"(?<![\w.])/(?:api|v\d)[a-z0-9_/{}-]*", text):
        out.append(f"endpoint-like path: {m}")
    for m in re.findall(r"\b(?:test|case)[_-]?\d{2,}\b", text, re.I):
        out.append(f"test-id-like token: {m}")
    for m in set(re.findall(r"\b[A-Z][A-Z0-9]*_[A-Z0-9_]+\b", text)):
        out.append(f"field/error-code-like token: {m}")
    for t in sorted(terms):
        if re.search(rf"(?<!\w){re.escape(t)}(?!\w)", text):
            out.append(f"spec-specific term: {t}")
    return out


def inherited(workdir: Path) -> list[Path]:
    found = []
    for d in [workdir, *workdir.parents]:
        for n in INHERITED:
            if (d / n).exists():
                found.append(d / n)
    home = Path.home()
    for p in [home / ".claude" / "CLAUDE.md", home / ".codex" / "AGENTS.md", home / ".codex" / "instructions.md"]:
        if p.exists():
            found.append(p)
    return found


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mandates", type=Path)
    ap.add_argument("--spec", type=Path, nargs="*", default=[])
    ap.add_argument("--workdir", type=Path)
    ap.add_argument("--strict", action="store_true")
    a = ap.parse_args()

    files = sorted(a.mandates.glob("*.md"))
    rc = 0
    if len(files) < 3:
        print(f"FAIL: need at least 3 mandates, found {len(files)}"); rc = 1
    terms = spec_terms(a.spec)
    for f in files:
        txt = f.read_text()
        issues = header_issues(txt, a.strict) + generic_issues(txt, terms)
        print(("FAIL " if issues else "ok   ") + f.name)
        for i in issues:
            print("     -", i)
        rc |= bool(issues)
    if a.workdir:
        inh = inherited(a.workdir.expanduser().resolve())
        for p in inh:
            print(f"WARN inherited instructions: {p} — read it; remove or neutralise anything project-specific")
    return rc


if __name__ == "__main__":
    sys.exit(main())

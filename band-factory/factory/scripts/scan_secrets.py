"""Scan a directory (e.g. the submission repo) for credentials and private content before publishing.

  python scan_secrets.py ~/band/band-work/result [--private-terms terms.txt]

Exit code 1 on any finding. room.json is scanned too; replace any hit with [REDACTED]
and rotate the credential.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

PATTERNS = {
    "anthropic key": r"sk-ant-[A-Za-z0-9_-]{20,}",
    "openai key": r"sk-(?:proj-)?[A-Za-z0-9_-]{32,}",
    "aws key": r"AKIA[0-9A-Z]{16}",
    "github token": r"gh[pousr]_[A-Za-z0-9]{30,}",
    "slack token": r"xox[abprs]-[A-Za-z0-9-]{10,}",
    "private key": r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
    "env assignment": r"(?im)^\s*(?:LLM_API_KEY|ANTHROPIC_API_KEY|OPENAI_API_KEY)\s*=\s*(?!replace-me|\[REDACTED\]|$)\S+",
    "bearer": r"(?i)authorization[\"']?\s*[:=]\s*[\"']?bearer\s+[A-Za-z0-9._-]{20,}",
}
SKIP_DIRS = {".git", ".venv", "node_modules", "__pycache__"}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path)
    ap.add_argument("--private-terms", type=Path, help="one private term per line (names, hosts, emails)")
    a = ap.parse_args()
    private = []
    if a.private_terms:
        private = [l.strip() for l in a.private_terms.read_text().splitlines() if l.strip()]
    hits = 0
    for p in a.root.rglob("*"):
        if not p.is_file() or SKIP_DIRS & set(p.parts) or p.stat().st_size > 50_000_000:
            continue
        try:
            t = p.read_text(errors="ignore")
        except OSError:
            continue
        for name, pat in PATTERNS.items():
            for m in re.finditer(pat, t):
                hits += 1
                print(f"{p}: {name}: {m.group(0)[:12]}…")
        for term in private:
            if term in t:
                hits += 1
                print(f"{p}: private term: {term}")
        if p.name.startswith(".env") or p.name in {".cognee.env", "credentials.json"}:
            hits += 1
            print(f"{p}: credential-style file present")
    print("clean" if not hits else f"{hits} finding(s)")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())

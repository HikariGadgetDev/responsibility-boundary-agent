#!/usr/bin/env python3
# ResponsibilityBoundaryAgent/script/ci_guard.py

"""
CI Guard — 禁句ゲート
src/rba/ 内のすべての .py ファイルを走査し、
forbidden_words.txt に含まれる語句が検出されたらビルド失敗（exit 1）。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path


def load_forbidden_words(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    words = []
    for line in text.splitlines():
        w = line.strip()
        if w and not w.startswith("#"):
            words.append(w.lower())
    return words


def scan_directory(root: Path, words: list[str]) -> list[dict]:
    violations: list[dict] = []
    for py_file in sorted(root.rglob("*.py")):
        try:
            content = py_file.read_text(encoding="utf-8").lower()
        except Exception:
            continue
        for lineno, line in enumerate(content.splitlines(), start=1):
            for word in words:
                if word in line:
                    violations.append({
                        "file": str(py_file.relative_to(root.parent.parent)),
                        "line": lineno,
                        "word": word,
                        "text": line.strip()[:120],
                    })
    return violations


def main() -> int:
    parser = argparse.ArgumentParser(description="Forbidden words CI guard")
    parser.add_argument("--root", default="src/rba", help="Root directory to scan")
    parser.add_argument(
        "--words",
        default=str(Path(__file__).parent / "forbidden_words.txt"),
        help="Path to forbidden_words.txt",
    )
    args = parser.parse_args()

    root = Path(args.root)
    words_path = Path(args.words)

    if not root.is_dir():
        print(f"ERROR: root directory not found: {root}")
        return 1

    if not words_path.is_file():
        print(f"ERROR: forbidden words file not found: {words_path}")
        return 1

    words = load_forbidden_words(words_path)
    if not words:
        print("WARNING: forbidden words list is empty")
        return 0

    print(f"Scanning {root} for {len(words)} forbidden words...")
    violations = scan_directory(root, words)

    if not violations:
        print(f"✓ PASS — no forbidden words found in {root}")
        return 0

    print(f"\n✗ FAIL — {len(violations)} violation(s) found:\n")
    for v in violations:
        print(f"  {v['file']}:{v['line']}  [{v['word']}]  {v['text']}")

    return 1


if __name__ == "__main__":
    sys.exit(main())

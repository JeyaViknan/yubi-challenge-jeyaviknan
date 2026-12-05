"""Count the words in a Markdown file and fail above a limit.

    python scripts/wordcount.py                     # SUBMISSION.md, limit 800
    python scripts/wordcount.py README.md --limit 0 # just print the count

A word is any whitespace-separated token with at least one letter or digit, so table pipes,
dashes and bullets do not count, while numbers, paths and code do.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LIMIT = 800


def count_words(text: str) -> int:
    return sum(1 for token in text.split() if any(ch.isalnum() for ch in token))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", nargs="?", type=Path, default=ROOT / "SUBMISSION.md")
    parser.add_argument("--limit", type=int, default=LIMIT, help="0 means no limit")
    args = parser.parse_args()
    words = count_words(args.path.read_text(encoding="utf-8"))
    print(f"{args.path.name}: {words} words" + (f" (limit {args.limit})" if args.limit else ""))
    return 1 if args.limit and words > args.limit else 0


if __name__ == "__main__":
    sys.exit(main())

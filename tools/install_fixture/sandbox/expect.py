#!/usr/bin/env python3
"""Compares what a program printed with the lines it had to print, for the installer's workflow.

    python tools/install_fixture/sandbox/expect.py WANTED PRINTED

Each line of WANTED has to come in PRINTED, in that order; what stands between them does not matter, since a PC's own
figures differ. Line breaks and repeated blanks count as one blank. A line that starts with `!` must not come at all;
`#` starts a comment. Exit code 0, or 1 with the first line that is missing.
"""
import sys
from pathlib import Path


def compare(wanted, printed):
    """What is wrong, or ''."""
    text, at = " ".join(printed.split()), 0
    for line in wanted.splitlines():
        line = " ".join(line.split())
        if not line or line.startswith("#"):
            continue
        if line.startswith("!"):
            if line[1:].strip() in text:
                return "this must not come: " + line[1:].strip()
            continue
        found = text.find(line, at)
        if found < 0:
            return "%s: %s" % ("this comes too early" if line in text else "this is missing", line)
        at = found + len(line)
    return ""


def main(argv):
    wanted, printed = (Path(name).read_text(encoding="utf-8-sig", errors="replace") for name in argv)
    wrong = compare(wanted, printed)
    print(wrong or "Everything came that had to.")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

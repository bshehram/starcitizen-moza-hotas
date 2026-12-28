"""Runs a test suite and says whether anything failed that is not known to fail on GitHub's runner.

    python tools/install_fixture/sandbox/known.py known.txt python dashboard/tests/run_parallel.py

The output goes through as it comes. Exit 0 when the suite passed, or when each failed test is named in the list (one
a line, the test, then the reason) or passes when it runs once more by itself: that machine is slow in bursts, and each run
another test missed its time (Dec 28, 2026). 1 for any other failure, for more than AGAIN of them (that is no burst), and
when the suite did not say which tests failed."""
import re
import subprocess
import sys
from pathlib import Path

FAILED = re.compile(r"^(?:FAIL|ERROR): .*?\(([\w.]+)\)")
TOTAL = re.compile(r"^FAILED \((.*)\)$")
AGAIN = 5
REPO = Path(__file__).resolve().parents[3]


def read(path):
    """{test: reason}."""
    lines = [line.split(None, 1) for line in Path(path).read_text(encoding="utf-8").splitlines()
             if line.strip() and not line.startswith("#")]
    return {name: reason.strip() for name, reason in lines}


def passes_alone(name):
    """The test run once more, with nothing beside it: true when it ran and passed."""
    module, rest = name.split(".", 1)
    for folder in ("dashboard/tests", "tools", "ffb/tests"):
        if (REPO / folder / (module + ".py")).is_file():
            # -k takes the end of the test's name; no test found is exit 5
            return subprocess.run([sys.executable, "-B", "-m", "unittest", "discover", "-s", folder, "-p", module + ".py",
                                   "-k", "*" + rest], cwd=REPO, timeout=600).returncode == 0
    return False


def verdict(lines, code, known, alone=passes_alone):
    """(exit code, the lines to say). The suite's own last total must be the number of failures it named; a
    test counts each time (a file that imports another file's cases runs them too)."""
    if code == 0:
        return 0, ["Every test passed."]
    named = [found.group(1) for found in map(FAILED.match, lines) if found]
    failed = set(named)
    totals = [found.group(1) for found in map(TOTAL.match, lines) if found]
    total = sum(int(n) for n in re.findall(r"(?:failures|errors)=(\d+)", totals[-1])) if totals else -1
    said = ["Known on this machine, not counted: %s: %s" % (name, known[name]) for name in sorted(failed & set(known))]
    new = sorted(failed - set(known))
    if len(new) <= AGAIN:
        passed = [name for name in new if alone(name)]
        said += ["Failed in the suite and passed by itself, not counted: %s" % name for name in passed]
        new = [name for name in new if name not in passed]
    said += ["NOT KNOWN: %s" % name for name in new]
    if total != len(named):
        said.append("The suite counted %s failures and named %d." % (total if totals else "no", len(named)))
    return (1 if new or not failed or total != len(named) else 0), said


def main(argv):
    known, lines = read(argv[0]), []
    with subprocess.Popen([sys.executable if argv[1] == "python" else argv[1]] + argv[2:], stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT) as suite:
        for raw in suite.stdout:
            lines.append(raw.decode("utf-8", "replace").rstrip("\r\n"))
            print(lines[-1], flush=True)
    code, said = verdict(lines, suite.returncode, known)
    print("\n".join([""] + said), flush=True)
    return code


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))

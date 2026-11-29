"""A test's tool (stage 4b-B): `python terminal_host.py <mode> [code] -- <scdash.py's arguments>`.

Runs `dashboard/scdash.py`'s own command line with the arguments after `--`, with the terminal's
lead given to the service in code: the stand-in's path (`terminal_standin.py`), the mode and the
code. An instance a test starts as a process of its own (`test_service_helpers.Instance.spawn`)
is reached by no constructor argument, and the lead may come from no setting, environment
variable, request or option (CONTRACT.md, "The command line"), so this wraps the service's
constructor before the command line runs. It lives in tests/, and nothing in the product knows it.
"""
import runpy
import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parent
DASHBOARD = TESTS.parent
SCRIPT = DASHBOARD / "scdash.py"
STANDIN = TESTS / "terminal_standin.py"


def main(argv):
    if "--" not in argv or argv.index("--") < 1:
        raise SystemExit("usage: terminal_host.py <mode> [code] -- <scdash.py's arguments>")
    cut = argv.index("--")
    lead = [str(STANDIN)] + argv[:cut]
    if str(DASHBOARD) not in sys.path:
        sys.path.insert(0, str(DASHBOARD))
    from scdash import service

    made = service.Service.__init__

    def with_the_lead(self, *args, **kwargs):
        kwargs.setdefault("terminal_lead", lead)
        made(self, *args, **kwargs)

    service.Service.__init__ = with_the_lead
    sys.argv = [str(SCRIPT)] + argv[cut + 1:]
    runpy.run_path(str(SCRIPT), run_name="__main__")      # its own sys.exit() ends this process


if __name__ == "__main__":
    main(sys.argv[1:])

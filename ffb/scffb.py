#!/usr/bin/env python3
"""scffb: force feedback for the MOZA AB6 from Star Citizen's telemetry (plan T693).

The entry script, a dispatcher only. Each command belongs to one module of the `scffb` package,
which exposes `register(subparsers)` (adding its own commands, each with `set_defaults(func=...)`)
and the handlers, each returning an exit code. Only the module of the command asked for is
imported, so `run --dry` never imports `moza.py`. A command whose module does not exist yet answers
"not built yet" with exit 2. Later stages add modules and never edit this file.

    python ffb/scffb.py sdk fetch|verify     MOZA's SDK in ffb/sdk/ (sdkfile.py)
    python ffb/scffb.py probe                read what the base and the rig say, once (probe.py)
    python ffb/scffb.py bench ...            the hands-off bench (bench.py)
    python ffb/scffb.py run|status|stop|set|replay|buttons ...   the service (service.py)
    python ffb/scffb.py install|uninstall    the logon task (task.py)
    python ffb/scffb.py flight [TRACE]       read a flight's trace and effect log (flight.py)
    python ffb/scffb.py centering [FILE ...] the AB6's return to center, read only (centering.py)

Exit codes: 0 done, 2 usage (and "not built yet"), 3 another instance holds the lock, 4 the SDK
file is missing or does not match the manifest.
"""
import argparse
import importlib
import sys
from pathlib import Path

FFB = Path(__file__).resolve().parent
ROOT = FFB.parent
for _path in (str(FFB), str(ROOT / "dashboard")):
    if _path not in sys.path:
        sys.path.insert(0, _path)

EXIT_USAGE = 2

# command -> (module, one line of help for the list)
COMMANDS = {
    "sdk": ("scffb.sdkfile", "fetch or verify MOZA's Flight SDK"),
    "probe": ("scffb.probe", "read the SDK's devices, the base's settings and the rig's HID state once"),
    "bench": ("scffb.bench", "the hands-off bench runs"),
    "run": ("scffb.service", "run the service"),
    "status": ("scffb.service", "say what the service is doing, and what is missing"),
    "stop": ("scffb.service", "ask the running service to stop"),
    "set": ("scffb.service", "change a setting"),
    "replay": ("scffb.service", "replay a recorded stream through the effects"),
    "buttons": ("scffb.service", "say which base is found and which button plays which effect"),
    "flight": ("scffb.flight", "read a flight's trace and effect log: false and missing plays"),
    "centering": ("scffb.centering", "how the AB6 returns to center: bench records and traces, "
                                     "before and after (no device)"),
    "install": ("scffb.task", "install the logon task"),
    "uninstall": ("scffb.task", "remove the logon task"),
}


def _not_built(name):
    def handler(args):
        print("scffb: '%s' is not built yet" % name)
        return EXIT_USAGE
    return handler


def _import(module):
    """The module, or None when it does not exist yet (an import error inside it is raised)."""
    try:
        return importlib.import_module(module)
    except ModuleNotFoundError as e:
        if e.name == module:
            return None
        raise


def build_parser(wanted=None):
    """The parser. With `wanted` (a command name), that command's module is imported and registers
    its commands; every other command is a placeholder that answers "not built yet"."""
    parser = argparse.ArgumentParser(prog="scffb.py", description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", metavar="command")
    registered = set()
    if wanted in COMMANDS:
        module = _import(COMMANDS[wanted][0])
        if module is not None:
            before = set(sub.choices)
            module.register(sub)
            registered = set(sub.choices) - before
    for name, (module, text) in COMMANDS.items():
        if name not in registered:
            p = sub.add_parser(name, help=text, add_help=False)
            p.add_argument("rest", nargs=argparse.REMAINDER)
            p.set_defaults(func=_not_built(name))
    return parser


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    wanted = argv[0] if argv and argv[0] in COMMANDS else None
    parser = build_parser(wanted)
    args = parser.parse_args(argv)
    func = getattr(args, "func", None)
    if func is None:
        parser.print_help()
        return EXIT_USAGE
    code = func(args)
    return int(code or 0)


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Sets up the parts of this repo a person chooses: `Install.cmd` finds Python and starts this (plan T1194).

    python tools/install.py --check             what the parts need and what this PC has; changes nothing
    python tools/install.py --dry-run --check   the same
    python tools/install.py                     the first run, or the menu of a later one

    --home DIR       the folder the program is put in (default: %LOCALAPPDATA%\\Programs\\starcitizen-moza-hotas)
    --live DIR       the game's LIVE folder, when it should not be looked for
    --answers FILE   the answers as JSON, for tests and unattended runs
    --dry-run        look for real, and print each change as `would: ...` instead of making it
    --bootstrap      Install.cmd started this
    --continue       the installer started its own copy in the home

Exit codes: 0 done, 1 a step failed or was skipped, 2 it could not run, 3 the person quit.

The work is in `tools/scinstall/`: `world.py` (the one door to the PC), `checks.py` (what is needed), `screens.py`
(every sentence), `flow.py` (the questions and the order of the work), `state.py` (the record and the log), and the
steps in `home.py`, `prereqs.py` and `parts.py`. Python 3.12 or newer, standard library only.
"""
import argparse
import importlib
import os
import sys

sys.dont_write_bytecode = True           # a look must leave nothing behind, not even a __pycache__

from scinstall import checks, flow, screens, state  # noqa: E402
from scinstall.world import DryWorld, RealWorld  # noqa: E402

DONE, FAILED, CANNOT_RUN, QUIT = 0, 1, 2, 3
SOURCE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def parser():
    p = argparse.ArgumentParser(prog="python tools/install.py", allow_abbrev=False,
                                description="Set up the parts of this repo that you choose.")
    p.add_argument("--check", action="store_true", help="say what the parts need and what this PC has; change nothing")
    p.add_argument("--dry-run", action="store_true", help="print each change instead of making it")
    p.add_argument("--home", metavar="DIR", help="the folder to put the program in")
    p.add_argument("--live", metavar="DIR", help="the game's LIVE folder")
    p.add_argument("--answers", metavar="FILE", help="the answers as JSON, for tests and unattended runs")
    p.add_argument("--bootstrap", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--continue", dest="resumed", action="store_true", help=argparse.SUPPRESS)
    return p


def check(world, args, source=SOURCE):
    """W2's table for every need, and the one that is not tried because trying it writes."""
    for line in checks.rows(world, checks.look(world, source, args.home, args.live)):
        world.say(line)
    world.say(screens.render("W2.mappings"))
    return DONE


def modules():
    """The steps, or None when one of their files is not there: a download that is not whole."""
    found = []
    for name in ("home", "prereqs", "parts"):
        try:
            found.append(importlib.import_module("scinstall." + name))
        except ModuleNotFoundError as error:
            if error.name != "scinstall." + name:
                raise
            return None
    return flow.Modules(*found)


def setup(world, args, steps, source=SOURCE):
    """The questions and the work. In a dry run the world that looks is written down, and the one that would
    change something is tied up around it."""
    log = state.Log(world, steps.setup_folder(world), args.dry_run)
    world = state.LoggedWorld(world, log)
    if args.dry_run:
        world = DryWorld(world)
    answers = None
    if args.answers:
        try:
            answers = flow.read_answers(world.read_bytes(args.answers))
        except (OSError, flow.BadAnswers) as error:
            why = str(error) if isinstance(error, flow.BadAnswers) else type(error).__name__
            world.say(screens.render("answers.bad", file=world.shown(args.answers), why=why.rstrip(".")))
            return CANNOT_RUN
    return flow.run(world, log, steps, source, home=args.home, live=args.live, answers=answers,
                    answers_file=args.answers, resumed=args.resumed)


def main(argv=None, world=None, steps=None):
    args = parser().parse_args(argv)
    for name in ("home", "live", "answers"):
        if getattr(args, name):
            setattr(args, name, os.path.abspath(getattr(args, name)))
    world = world or RealWorld()
    if sys.version_info[:2] < checks.OLDEST_PYTHON:
        world.say(screens.render("old_python", version=".".join(map(str, sys.version_info[:3]))))
        return CANNOT_RUN
    if args.check:
        return check(DryWorld(world), args)
    steps = steps or modules()
    if steps is None:
        world.say(screens.render("not_built"))
        return CANNOT_RUN
    return setup(world, args, steps)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(QUIT)

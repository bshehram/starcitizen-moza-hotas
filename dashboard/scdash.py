"""The dashboard's command line. Run from the project root:

    python dashboard/scdash.py start                    # the background service; waits until it answers
    python dashboard/scdash.py status [--json]          # running or not, port, game, memory, last event
    python dashboard/scdash.py telemetry-facts          # the game's telemetry facts this session, from files only
    python dashboard/scdash.py stop                     # stops it, and it stays stopped until `start`
    python dashboard/scdash.py run                      # the service in the foreground, until Ctrl+C
    python dashboard/scdash.py replay "26 Nov 26 (15 11 12)"   # a past log, at speed, on port 47827
    python dashboard/scdash.py replay <log> --plan dashboard/plan.example.json   # with a plan of its own
    python dashboard/scdash.py timeline [log] [--json] [--list --since 2026-11-26]
    python dashboard/scdash.py places                   # names for the places 5.0 logs as a number, from every log
    python dashboard/scdash.py sun ["<place>"] [--time "9:00 PM"]   # is it light there, and until when: day and night on Nyx I
    python dashboard/scdash.py sun "Nyx I" --region "Planters Claim" --local 22:00   # some of its places; when it is 22:00 there
    python dashboard/scdash.py sun saw sunrise [--at "<place>"] [--time "7:20 AM"]   # what was seen sets the clock
    python dashboard/scdash.py frames read <file> [--hz 60]   # a frame-rate run file or a PresentMon CSV, per place
    python dashboard/scdash.py frames last | compare [code]   # the newest readings; the gain verdicts
    python dashboard/scdash.py open [--portrait | --landscape]   # the dashboard's own window; starts the service if needed
    python dashboard/scdash.py close                    # asks that window to close, and waits until its browser has ended
    python dashboard/scdash.py page [daylight]          # one section by itself, in your usual browser; no name: the list
    python dashboard/scdash.py shortcut [--desktop]     # writes dashboard/SC Dashboard.lnk, which runs `open`
    python dashboard/scdash.py install [--print]        # the logon task: the service starts at sign-in
    python dashboard/scdash.py uninstall                # removes it again (a running service keeps running)

Every service command takes `--data <folder>` (default dashboard/data) and, where it makes sense,
`--port`, `--log`, `--live` and `--process`: an instance belongs to its data folder, so tests and
replays run beside the live one.

The game's LIVE folder is found in one order by every command, and by the service and its
window, through one function (`config.live_folder`, since T248; T222 brought `timeline` and
`replay` into the order): `--live`, else `live` in the data folder's config.json, else the
SCDASH_LIVE variable, else the repo's place in the game install. `timeline` and `replay`
take no `--data` for it and read dashboard/data/config.json. A log path given to them wins.

`install` registers a Task Scheduler task (scdash/task.py) that starts the service at each sign-in
and again within five minutes when it has stopped; refused without elevation, it writes a shortcut
in the Startup folder instead (no relaunch). While the task is installed, `start` (and so `open`)
asks the scheduler to start the service, so the scheduler knows the instance it would otherwise
start a second copy of every five minutes. `install --print` shows the definition and changes
nothing. Only these commands run `schtasks`, never the service.

`open` is also run by `pythonw` from the shortcut, with no console: then what the user must see
(a problem, or "already open") goes into a message box, and a problem also into the service's log.

Import note: this script sits beside the package folder `scdash/`. Python puts the script's own
folder (dashboard/) first on sys.path, and the import system prefers a package directory over a
module file of the same name, so `import scdash` below finds the package, not this file, whether
this is run from the project root, from inside dashboard/, or by the test runner (which adds
dashboard/ to sys.path itself). It needs scdash/__init__.py to exist; without it the folder
would be a namespace package and this file would win.
"""
import argparse
import http.client
import json
import os
import shutil
import sys
import tempfile
import time
import webbrowser
from datetime import datetime, timedelta
from pathlib import Path

import scdash
from scdash import config, timeline

if not hasattr(scdash, "__path__"):        # guard: we must have the package, not this script
    raise SystemExit("import scdash found %s instead of the package folder" % scdash.__file__)

PLAN_COPY_MAX = 1 << 20          # `replay --plan`: a larger file is refused (the plan reader takes 256 KB)

# `--live`'s help, the same for every command that takes it (`config.live_folder` is the order).
LIVE_DEFAULT = "default: data/config.json's \"live\", else %s, else found from the repo" % config.LIVE_ENV

# Read before anything replaces the streams: under pythonw (the shortcut) there are none, so
# `open` has nobody to print to and uses a message box instead.
HAS_CONSOLE = sys.stdout is not None

TITLE = "SC Dashboard"
SHORTCUT_NAME = "SC Dashboard.lnk"     # git-ignored (*.lnk): a shortcut holds absolute paths
REPO_SHORTCUT_ENV = "SCDASH_TEST_REPO_SHORTCUT"   # a test's folder for the repo's own shortcut (see _repo_shortcut_folder)
ICON = Path(__file__).resolve().parent / "scdash.ico"   # made by dashboard/make_icon.py


def main(argv=None):
    ap = argparse.ArgumentParser(prog="scdash", description="Star Citizen side-screen dashboard")
    sub = ap.add_subparsers(dest="command", required=True)

    tl = sub.add_parser("timeline", help="print a compact account of one log, or list the sessions")
    tl.add_argument("log", nargs="?", help="a log file, or a piece of a session's name: a backup's, or the "
                                           "current Game.log's (default: LIVE\\Game.log)")
    tl.add_argument("--json", action="store_true", help="the same as data")
    tl.add_argument("--all", action="store_true", help="also the minor events (zones, menus, storage)")
    tl.add_argument("--list", action="store_true", help="list the sessions in logbackups and Game.log")
    tl.add_argument("--since", help="with --list: only sessions started on or after this date (YYYY-MM-DD, local)")
    tl.add_argument("--live", help="the game's LIVE folder (%s)" % LIVE_DEFAULT)

    rc = sub.add_parser("record", help="read the session recordings: the merged timeline, the list, the checks")
    rc.add_argument("run", nargs="?", help="a recording's name or a piece of it (default: the newest)")
    rc.add_argument("--list", action="store_true", help="every recording: start, length, lines, dropped, how it ended")
    rc.add_argument("--json", action="store_true", help="the same as data, with the checks, the bindings and the stats")
    rc.add_argument("--all", action="store_true", help="every speed change, not only moves of 5 m/s or more")
    rc.add_argument("--checks", action="store_true", help="the checklist's items alone, over every recording (or RUN); "
                    "runs tools/validate_actionmaps.py for item 28 (its counts only)")
    rc.add_argument("--no-validator", action="store_true", help="with --checks: do not run the validator (item 28 reads seen)")
    rc.add_argument("--captures", help="Game Bar's captures folder (default: the Videos folder's Captures)")
    rc.add_argument("--live", help="the game's LIVE folder, for the matching Game.log (%s)" % LIVE_DEFAULT)
    rc.add_argument("--data", help="the data folder holding record/ (default dashboard/data)")

    la = sub.add_parser("last", help="the closing state: each value of the game's state last known, with its time "
                                     "(for after the game)")
    la.add_argument("run", nargs="?", help="a recording's name or a piece of it: that recording's own state "
                                           "(default: last.json with the newest recording)")
    la.add_argument("--list", action="store_true", help="every recording, newest first, with the balance at its close")
    la.add_argument("--all", action="store_true", help="also every other item (the stream's other numbers and flags)")
    la.add_argument("--json", action="store_true", help="the same as data: recording, items, summary, problems")
    la.add_argument("--data", help="the data folder holding record/ and sessions/ (default dashboard/data)")

    fr = sub.add_parser("frames", help="read the frame-rate captures: a run file or a PresentMon CSV, the newest "
                                       "readings, the gain verdicts (scdash/frames.py)")
    fsub = fr.add_subparsers(dest="frames_command", required=True)
    frr = fsub.add_parser("read", help="the figures per place of a run file (a path, or a name in data/frames/), "
                                       "or of a PresentMon capture CSV as one place")
    frr.add_argument("file", help="a run file or a PresentMon capture CSV")
    frr.add_argument("--hz", type=_hz_arg, help="a CSV's screen refresh rate, for the refresh lock (without it, "
                                                "a CSV's frames neither GPU-bound nor waiting read as unknown)")
    frl = fsub.add_parser("last", help="the newest run's lines of data/frames/readings.jsonl, as a table")
    frc = fsub.add_parser("compare", help="what counts as a real gain, grouped by system, kind of place, seat or "
                                          "foot, ship and activity, every run's seconds pooled (PERFORMANCE.md decision 6); "
                                          "`places`, or a place code, for the verdicts place by place")
    frc.add_argument("code", nargs="?", help="a place code, or `places` for every place (default: the grouped table)")
    for p in (frr, frl, frc):
        p.add_argument("--data", help="the data folder holding frames/ (default dashboard/data)")

    run = sub.add_parser("run", help="run the service in the foreground until Ctrl+C (for development)")
    _instance_args(run)
    _base_args(run)
    run.add_argument("--background", action="store_true",
                     help="how `start` runs it: log to the data folder only, and exit at once after a `stop`")

    st = sub.add_parser("start", help="start the background service and wait until it answers")
    _instance_args(st)
    _base_args(st)
    st.add_argument("--wait", type=float, default=15.0, help="seconds to wait for it to answer (default 15)")

    sp = sub.add_parser("stop", help="stop the service; it stays stopped until `start`")
    sp.add_argument("--data", help="the instance's data folder (default dashboard/data)")
    sp.add_argument("--port", type=_port_arg, help="the port, when there is no run.json")
    sp.add_argument("--wait", type=float, default=15.0, help="seconds to wait for it to end (default 15)")

    ss = sub.add_parser("status", help="is it running, on which port, game seen, memory, last event")
    ss.add_argument("--data", help="the instance's data folder (default dashboard/data)")
    ss.add_argument("--port", type=_port_arg, help="the port, when there is no run.json")
    ss.add_argument("--json", action="store_true", help="the same as data, for scripts")

    tf = sub.add_parser("telemetry-facts", help="what the game's files say about its telemetry this session: the log's "
                                                "lines (a passphrase masked), the game's switches, the service's "
                                                "lines; reads files only and connects to nothing but the dashboard")
    tf.add_argument("--log", help="the game's log (default: LIVE\\Game.log)")
    tf.add_argument("--live", help="the game's LIVE folder, for its profile and user.cfg (%s; with --log alone, "
                                   "the log's folder)" % LIVE_DEFAULT)
    tf.add_argument("--data", help="the dashboard's data folder, for service.log (default dashboard/data)")

    rp = sub.add_parser("replay", help="serve the dashboard from a past log, at speed, on a port of its own")
    rp.add_argument("log", help="a log file, or a piece of a session's name (a backup's, or the current "
                                "Game.log's) such as \"26 Nov 26 (15 11 12)\"")
    speed = rp.add_mutually_exclusive_group()
    speed.add_argument("--speed", type=float, help="how many times faster than it was played")
    speed.add_argument("--minutes", type=float, default=1.5,
                       help="how long the whole log should take (default 1.5; ignored with --speed)")
    rp.add_argument("--port", type=_port_arg, default=config.REPLAY_PORT, help="default %d" % config.REPLAY_PORT)
    rp.add_argument("--data", help="its data folder (default: a new temporary folder, removed afterwards)")
    rp.add_argument("--keep", action="store_true", help="keep the temporary data folder")
    rp.add_argument("--terminal", action="store_true", help="lay the page out with the terminal region")
    rp.add_argument("--exit-at-end", action="store_true", help="stop when the log has been fed")
    rp.add_argument("--live", help="the game's LIVE folder, to find a session by name (%s)" % LIVE_DEFAULT)
    rp.add_argument("--plan", help="a plan.json to replay with (copied into the replay's own folder; "
                                   "for example dashboard/plan.example.json). Without it there is no plan")
    _base_args(rp)

    pl = sub.add_parser("places", help="read every session log for the places 5.0 logs as a number alone and keep their "
                                       "names in data/places.json, where the service reads them (T1109)")
    pl.add_argument("--live", help="the game's LIVE folder (%s)" % LIVE_DEFAULT)
    pl.add_argument("--data", help="the data folder (default dashboard/data)")

    su = sub.add_parser("sun", help="is it light there: day and night where the user is and at Nyx I's guild halls, at one place, "
                                    "or at a planet's or moon's places; `saw` notes a sunrise or sunset seen (plan T1108)")
    su.add_argument("what", nargs="*", metavar="PLACE | saw CHANGE",
                    help="a place's name, a planet's or moon's, or `saw` and one of light, sunrise, sunset, dark")
    su.add_argument("--at", metavar="PLACE", help="saw: where (default: where the running service has the user)")
    su.add_argument("--time", metavar='"7:20 AM"',
                    help="by this PC's clock: with saw, when it was; with a place, the time asked about (default: now)")
    su.add_argument("--local", metavar="22:00",
                    help="by the place's own clock, noon its sun at the highest: when it is that time there next, and how light it is "
                         "then, the soonest first; also 22, 10pm, \"10:30 pm\", noon, midnight: sun \"Nyx I\" --halls --local 22:00. "
                         "With --time, counted from then")
    su.add_argument("--date", metavar="YYYY-MM-DD",
                    help="the day of --time (default: with a place today, with saw the last time it was that time)")
    only = su.add_argument_group("which places of a planet or moon", "They go together: every one given must hold.")
    only.add_argument("--region", metavar="NAME", help='of this region alone, by its name or a part of it: sun "Nyx I" --region "Planters Claim"')
    only.add_argument("--halls", action="store_true", help='the guild halls alone: sun "Nyx I" --halls')
    only.add_argument("--hostile", action="store_true", help='the hostile sites alone: sun "Nyx I" --region planters --hostile')
    only.add_argument("--ground", metavar="WORD", help="on this ground alone, desert or snow, as the page names it, or no-trees for open "
                                                       "ground: sun Hurston --ground no-trees")
    only.add_argument("--all", action="store_true", help='every one of them, not the first %d: sun "Nyx I" --hostile --all' % SUN_ROWS)
    su.add_argument("--data", help="the data folder (default dashboard/data)")

    op = sub.add_parser("open", help="open the dashboard in its own window, starting the service if it is not running")
    _instance_args(op)
    op.add_argument("--wait", type=float, default=15.0, help="seconds to wait for a service it starts (default 15)")
    # T059: without either, a window on the main screen takes the shape of the page's Layout setting
    # when it is Landscape or Portrait, and is landscape with "Follow the window".
    shape = op.add_mutually_exclusive_group()
    shape.add_argument("--portrait", action="store_true",
                       help="on the main screen, a window for 1080x1920, whatever the Layout setting says")
    shape.add_argument("--landscape", action="store_true",
                       help="on the main screen, a window for 1920x1080, whatever the Layout setting says")
    op.add_argument("--main", action="store_true",
                    help="a window on the main screen even when there is a second display")
    op.add_argument("--browser", help="the browser program: a path, or a name such as chrome.exe "
                                      "(default: the window.browser setting, else Edge, else Chrome)")

    cl = sub.add_parser("close", help="ask the dashboard's own window to close and wait until its browser has ended "
                                      "(Setup runs it before it takes the dashboard away)")
    cl.add_argument("--data", help="the instance's data folder (default dashboard/data)")

    pg = sub.add_parser("page", help="open one section by itself in your usual browser: the dashboard's address when it "
                                     "runs, else the file on disk, which needs no service. Without a name: the pages "
                                     "and their addresses")
    pg.add_argument("name", nargs="?", help="the page, such as daylight")
    pg.add_argument("--data", help="the instance's data folder (default dashboard/data)")

    sc = sub.add_parser("shortcut", help="write dashboard/SC Dashboard.lnk, a shortcut that runs `open` without a console")
    sc.add_argument("--desktop", action="store_true", help="also put it on your Desktop")
    sc.add_argument("--folder", help="write it into this folder instead of dashboard/")

    ins = sub.add_parser("install", help="register the logon task: the service starts at sign-in, and again "
                                         "within five minutes if it has stopped")
    ins.add_argument("--data", help="the instance's data folder (default dashboard/data)")
    ins.add_argument("--print", action="store_true", help="print the task definition it would register, and change nothing")

    un = sub.add_parser("uninstall", help="remove the logon task (or the Startup shortcut) that install made")
    un.add_argument("--data", help="the instance's data folder (default dashboard/data)")

    args = ap.parse_args(argv)
    return {"timeline": cmd_timeline, "record": cmd_record, "last": cmd_last, "frames": cmd_frames, "run": cmd_run, "start": cmd_start, "stop": cmd_stop,
            "status": cmd_status, "telemetry-facts": cmd_telemetry_facts, "replay": cmd_replay, "places": cmd_places, "sun": cmd_sun, "open": cmd_open, "close": cmd_close,
            "page": cmd_page, "shortcut": cmd_shortcut, "install": cmd_install, "uninstall": cmd_uninstall}[args.command](args)


def _port_arg(text):
    lo, hi = config.BOUNDS["port"]
    try:
        v = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError("not a number: %r" % text) from None
    if not lo <= v <= hi:
        raise argparse.ArgumentTypeError("a port from %d to %d" % (lo, hi))
    return v


def _hz_arg(text):
    """--hz: a refresh rate above 0 (frames read)."""
    try:
        v = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError("not a number: %r" % text) from None
    if not 0 < v < 10_000:
        raise argparse.ArgumentTypeError("a refresh rate above 0, such as 60 or 143.9")
    return v


def _base_arg(text):
    """--base: what theme.parse_base accepts, as the canonical "r,g,b"; anything else is a usage error."""
    from scdash import theme
    rgb = theme.parse_base(text)
    if rgb is None:
        raise argparse.ArgumentTypeError("not a base color: %r (three whole numbers 0 to 255, such as 0,0,255)"
                                         % text[:40])
    return "%d,%d,%d" % rgb


def _base_args(p):
    p.add_argument("--base", type=_base_arg, metavar="R,G,B",
                   help="the base color for this run, as MOZA Cockpit writes an LED color "
                        "(default: theme.base in data/config.json, else 0,0,255); the file's theme.base is then not "
                        "read, its theme.appearance still is")


def _instance_args(p):
    p.add_argument("--data", help="the instance's data folder (default dashboard/data)")
    p.add_argument("--port", type=_port_arg, help="the port (default: data/config.json, else %d)" % config.PORT)
    p.add_argument("--log", help="the log to follow (default: LIVE\\Game.log)")
    p.add_argument("--live", help="the game's LIVE folder (%s)" % LIVE_DEFAULT)
    p.add_argument("--process", help="the game's process name (default StarCitizen.exe)")


def _resolve(args):
    """(Paths, settings, notes, log path) for a service command."""
    from scdash.service import Paths
    paths = Paths(args.data if args.data else config.DATA_DIR)
    overrides = {"port": getattr(args, "port", None), "game_process": getattr(args, "process", None),
                 "live": getattr(args, "live", None)}
    settings, notes = config.load_settings(paths.data, overrides)
    log = getattr(args, "log", None)
    if log:
        log = Path(log).resolve()
    else:
        live = config.live_folder(settings)
        log = config.game_log(live) if live else None
    return paths, settings, notes, log


# load_settings' notes that change the LIVE folder `timeline` and `replay` find: a `live` value it
# refused, and a config.json it could not read (then no `live` was taken from it).
_LIVE_NOTE = "setting 'live' "
_UNREADABLE_NOTE = config.CONFIG_NAME + " could not be read"


def _live_for_logs(flag, say_unreadable=True):
    """`timeline`'s and `replay`'s LIVE folder (T222), found as `run` finds it (`config.live_folder`):
    `flag` (their `--live`), else dashboard/data/config.json's `live` (they take no `--data`; the
    file is read by `config.load_settings`, as the service reads it), else SCDASH_LIVE, else the
    repo's place. A `live` value the file holds and load_settings refuses is said on stderr in the
    words `run` logs ("config: <note>"), with the flag given too, as `run` does; so is a file that
    cannot be read, unless `say_unreadable` is False (`timeline`'s joystick read says that one)."""
    settings, notes = config.load_settings(config.DATA_DIR, {"live": flag})
    for note in notes:
        if note.startswith(_LIVE_NOTE) or (say_unreadable and note.startswith(_UNREADABLE_NOTE)):
            print("config: %s" % note, file=sys.stderr)
    return config.live_folder(settings)


def _live_unknown(log_path_too):
    """What `timeline` says when no LIVE folder is known and it needs one."""
    return "LIVE folder unknown: pass %s--live, set \"live\" in dashboard/data/config.json, or set %s" % (
        "a log path, " if log_path_too else "", config.LIVE_ENV)


# ---------------------------------------------------------------------------- run, start, stop, status

def cmd_run(args):
    from scdash import service
    paths, settings, notes, log = _resolve(args)
    if not args.background:
        info = service.instance_info(paths, settings["port"])
        if info["healthy"]:
            print("Already running (pid %d, http://127.0.0.1:%d/): not starting another."
                  % (info["run"]["pid"], info["port"]))
            return service.EXIT_RUNNING
    svc = service.Service(paths.data, log, settings, background=args.background, notes=notes,
                          console=not args.background, base=args.base)
    code = svc.run()
    if not args.background and svc.refusal:
        why = svc.refusal
        if why[0] == "lock":
            print("Not started: another instance holds the lock for %s." % paths.data)
        elif why[0] == "port":
            print("Not started: %s." % why[2])
    return code


def _forward(args, paths):
    out = ["--data", str(paths.data)]
    for flag, val in (("--port", args.port), ("--live", args.live), ("--process", args.process),
                      ("--base", getattr(args, "base", None))):        # `open` has no --base
        if val is not None:
            out += [flag, str(val)]
    if args.log:
        out += ["--log", str(Path(args.log).resolve())]
    return out


def _wait_healthy(paths, port, seconds):
    from scdash import service
    end = time.monotonic() + seconds
    while True:
        info = service.instance_info(paths, port)
        if info["healthy"] or time.monotonic() >= end:
            return info
        time.sleep(0.25)


def cmd_start(args):
    paths, settings, notes, log = _resolve(args)
    return _ensure_running(args, paths, settings, print)[0]


def _already_running(args, info, say):
    """What `start` and `open` say when an instance already answers. They started nothing, so a
    `--base` given (`start` has one, `open` none) was not applied: the running instance keeps its
    own base color, and only a new start takes the flag (the review, T034: it was dropped without
    a word)."""
    say("Already running: pid %d, http://127.0.0.1:%d/" % (info["run"]["pid"], info["port"]))
    base = getattr(args, "base", None)
    if base is not None:
        say("--base %s was not applied: the running instance keeps its own base color. To use it, "
            "stop the service, then start it again with --base %s." % (base, base))


def _ensure_running(args, paths, settings, say):
    """`start`'s work, shared with `open`: make sure an instance for this data folder answers,
    starting one if none does. Each message goes to `say`. Returns (exit code, instance info)."""
    from scdash import service
    port = settings["port"]
    if paths.stopped.exists():
        try:
            paths.stopped.unlink()
            say("Removed the stop marker: automatic starts work again.")
        except OSError as e:
            say("Could not remove the stop marker %s (%s)." % (paths.stopped, e))
            return 1, None
    info = service.instance_info(paths, port)
    if info["healthy"]:
        _already_running(args, info, say)
        return 0, info
    if info["lock_held"]:
        info = _wait_healthy(paths, port, args.wait)
        if info["healthy"]:
            _already_running(args, info, say)
            return 0, info
        say("An instance holds the lock for %s but does not answer; not starting another. "
            "See %s." % (paths.data, paths.log))
        return 1, info
    via = _through_the_task(args, paths, say)       # the task's name when the scheduler took the run
    if via:
        code, info = _wait_started(args, paths, port, None, via, say, info)
        if code is not None:
            return code, info
        # The scheduler started it, so there is no process of ours whose exit code could be read.
        # The lock first: held, the instance is this folder's own, still coming up or hung.
        if paths.lock().held_elsewhere():
            say('Asked the scheduler to start the service (the logon task "%s"), but it did not answer within %.0f s. '
                "See %s; `status` shows the task." % (via, args.wait, paths.log))
            return 1, info
        if service.probe_health(port)[0] != "none":
            _port_taken(port, paths, say)
            return service.EXIT_PORT, info
        # Nothing came up and nothing holds the lock: the scheduler took the run and started nothing
        # (with IgnoreNew, while it still counts an earlier start as running; T051 F3).
        say('The scheduler took the run of the logon task "%s", but nothing came up within %.0f s and nothing holds '
            "the instance's lock: starting directly, so the scheduler does not know this instance." % (via, args.wait))
    proc = service.launch_background(_forward(args, paths))
    code, info = _wait_started(args, paths, port, proc, None, say, info)
    if code is not None:
        return code, info
    say("Started (pid %d), but it did not answer within %.0f s. See %s." % (proc.pid, args.wait, paths.log))
    return 1, info


def _wait_started(args, paths, port, proc, via, say, info):
    """Wait up to `args.wait` for the instance a start asked for: (exit code, info) once it is
    healthy or `proc` (a direct start's process) has exited, or (None, info) when the time ran out.
    `via` is the task's name when the scheduler started it; `info` is the last look at the instance."""
    from scdash import service
    end = time.monotonic() + args.wait
    while time.monotonic() < end:
        code = proc.poll() if proc is not None else None
        if code is not None:
            if code == service.EXIT_RUNNING:
                info = _wait_healthy(paths, port, max(1.0, end - time.monotonic()))
                if info["healthy"]:
                    _already_running(args, info, say)
                    return 0, info
            if code == service.EXIT_PORT:
                _port_taken(port, paths, say)
                return service.EXIT_PORT, info
            say("Not started: the service exited with code %d. See %s." % (code, paths.log))
            return code or 1, info
        info = service.instance_info(paths, port)
        if info["healthy"]:
            say("Started%s: pid %d, http://127.0.0.1:%d/" % (' through the logon task "%s"' % via if via else "",
                                                               info["run"]["pid"], info["port"]))
            return 0, info
        time.sleep(0.2)
    return None, info


def _port_taken(port, paths, say):
    """What `start` says when the service could not bind its port."""
    from scdash import service
    kind, why = service.probe_health(port)
    if kind == "scdash":
        say("Not started: another dashboard instance (pid %s, another data folder) is using port %d."
            % (why.get("pid"), port))
    else:
        say("Not started: port %d is taken by another program, not this dashboard (%s). "
            "Set \"port\" in %s to another number." % (port, why or "it answered", paths.config))


# A flag given to `start` (or `open`) that the task cannot pass on: the task runs `run --background`
# with --data alone, so with any of these the instance is started directly.
_OVERRIDES = (("--port", "port"), ("--log", "log"), ("--live", "live"), ("--process", "process"), ("--base", "base"))


def _through_the_task(args, paths, say):
    """With the logon task installed, the scheduler is asked to start the
    instance (`schtasks /Run`), so that it knows it; one started any other way would have it launch
    a copy every five minutes, each finding the lock and exiting. Returns the task's name when the
    scheduler took the run, or None to start directly, having said why when a task is installed."""
    from scdash import task
    from scdash.service import shown_path
    info = task.read_info(paths.data)
    if info is None or info.get("how") != "task":
        return None
    name = task.task_name(paths.data)               # never task.json's: every account can write data/
    given = [flag for flag, attr in _OVERRIDES if getattr(args, attr, None) is not None]
    if given:
        say("Starting it directly, not through the logon task, which runs without %s: the scheduler does not "
            "know this instance." % " and ".join(given))
        return None
    python = info.get("python")
    if not isinstance(python, str) or not Path(python).is_file():
        say("The logon task points at a Python that is no longer there (%s): starting directly. `install` "
            "repairs the task." % (shown_path(python) if isinstance(python, str) else "none recorded"))
        return None
    try:
        if not task.exists(name):
            say('data/task.json names the logon task "%s", but the scheduler does not have it: starting directly. '
                "`install` registers it again." % name)
            return None
        code, out, err = task.run_task(name)
    except task.SchedulerError as e:
        say("The scheduler could not be asked (%s): starting directly, so the scheduler does not know this "
            "instance." % e)
        return None
    if code != 0:
        say('The scheduler refused to run the logon task "%s" (schtasks exit %d: %s): starting directly, so the '
            "scheduler does not know this instance." % (name, code, task.said(out, err)))
        return None
    return name


def cmd_stop(args):
    from scdash import service
    from scdash.words import iso
    paths, settings, notes, log = _resolve(args)
    service.write_json(paths.stopped, {
        "stopped": iso(time.time()),
        "about": "Written by `scdash stop`. A background start that finds this file exits at once, "
                 "so a stop stays stopped; `scdash start` removes it."})
    info = service.instance_info(paths, settings["port"])
    if info["healthy"]:
        pid = info["run"]["pid"]
        try:
            asked = service.ask_to_stop(info)
        except (service.NotListening, OSError):
            asked = False
        if not asked:
            print("Could not ask the instance (pid %d) to stop." % pid)
            return 1
        end = time.monotonic() + args.wait
        while time.monotonic() < end:
            if not paths.lock().held_elsewhere() and not service.instance_info(paths, info["port"])["healthy"]:
                print("Stopped (pid %d). It stays stopped until `start`." % pid)
                return 0
            time.sleep(0.2)
        print("Asked the instance (pid %d) to stop, but it is still running after %.0f s." % (pid, args.wait))
        return 1
    if info["lock_held"]:
        print("An instance holds the lock for %s but does not answer; not stopped. See %s."
              % (paths.data, paths.log))
        return 1
    if info["run"]:
        try:
            paths.run.unlink()
        except OSError:
            pass
        print("Not running (removed a stale run.json left by pid %d). It stays stopped until `start`."
              % info["run"]["pid"])
        return 0
    print("Not running. It stays stopped until `start`.")
    return 0


# status's Layout line: page.orientation in words (stage S2)
LAYOUT_WORDS = {"auto": "follow the window", "landscape": "landscape", "portrait": "portrait"}


def cmd_status(args):
    from scdash import service, task
    from scdash.words import clean_all, clock, day_clock, duration
    paths, settings, notes, log = _resolve(args)
    info = service.instance_info(paths, args.port or settings["port"])
    st = service.instance_status(info)
    out = {"running": bool(info["healthy"]), "port": info["port"], "data_dir": str(paths.data),
           "pid": info["run"]["pid"] if info["healthy"] else None,
           "stop_marker": paths.stopped.exists(), "lock_held": bool(info["lock_held"]),
           "port_user": info["port_user"], "port_note": info["port_note"], "hung": bool(info["hung"]),
           "stale_run_json": bool(info["run"] and not info["healthy"] and not info["hung"]), "status": st,
           "autostart": task.autostart(paths.data)}
    # The session id is the log's first line, and the rest came over the wire: no control or bidi
    # character from either reaches the console, or a script reading --json.
    out = clean_all(out)
    st = out["status"]
    if args.json:
        print(json.dumps(out, indent=2, ensure_ascii=False))
        return 0
    auto = "  Autostart %s" % _autostart_words(out["autostart"], day_clock)
    if info["hung"]:
        print("Running but not answering: pid %d, port %d (data %s). It is this dashboard's own process, "
              "hung, suspended or busy; `stop` cannot reach it, and `start` will not start a second one."
              % (info["run"]["pid"], info["port"], paths.data))
        if out["stop_marker"]:
            print("  Note      a stop marker is present.")
        print("  " + _taskbar_line())                  # plan T627: one Taskbar line, whatever the service's state
        print(auto)
        return 0
    if not info["healthy"]:
        print("Not running (data %s)." % paths.data)
        if info["lock_held"]:
            print("  An instance holds the lock but does not answer on port %d." % info["port"])
        if info["port_user"] == "foreign":
            print("  Port %d is used by another program: %s." % (info["port"], out["port_note"]))
        elif info["port_user"] == "scdash":
            print("  Port %d is used by another dashboard instance (pid %s)." % (info["port"], info["health"]["pid"]))
        if out["stale_run_json"]:
            print("  run.json is stale (left by pid %d)." % info["run"]["pid"])
        if out["stop_marker"]:
            print("  Stopped on purpose: automatic starts exit until `start`.")
        print("  " + _taskbar_line())
        print(auto)
        return 0
    s = st or {}
    mem = s.get("memory") or {}
    game = s.get("game") or {}
    sess = s.get("session") or {}
    lg = s.get("log") or {}
    print("Running: pid %d, http://127.0.0.1:%d/, up %s (%s mode)" % (
        info["run"]["pid"], info["port"], duration(s.get("uptime_s")), s.get("mode", "?")))
    lp = s.get("loop") or {}                          # T141: the server answers, but is the main loop turning?
    if lp.get("turning") is False and isinstance(lp.get("last_turn_s"), (int, float)):
        print("  Warning   main loop not turning for %d s: the page's stream is refused, so the page "
              "shows no connection" % lp["last_turn_s"])
    if game.get("running"):
        print("  Game      running%s" % (" since %s" % _clock_iso(game["since"], clock) if game.get("since") else ""))
    else:
        print("  Game      not running%s" % (" (last seen %s)" % _clock_iso(game["last_seen"], clock)
                                             if game.get("last_seen") else ""))
    print("  Log       %s (%s, at byte %s)" % (lg.get("path"), lg.get("status"), lg.get("offset")))
    print("  Session   %s, %s events, last at %s" % (
        sess.get("id"), sess.get("events"), _clock_iso(sess.get("last_event"), clock) or "-"))
    if sess.get("unreadable"):
        print("  Unreadable lines skipped: %d" % sess["unreadable"])
    if sess.get("withheld"):
        print("  Notices withheld (a shape that may name a player, not read): %d" % sess["withheld"])
    mb = lambda v: "%.1f MB" % (v / 1e6) if v else "?"   # noqa: E731
    print("  Memory    %s private working set, %s working set, %s committed" % (
        mb(mem.get("private_ws")), mb(mem.get("working_set")), mb(mem.get("private"))))
    print("  CPU       %.1f s in all; below-normal priority: %s" % (s.get("cpu_s", 0), "yes" if s.get("below_normal_priority") else "no"))
    print("  Pages     %s connected; %s state sends; %s errors caught" % (
        s.get("pages"), s.get("publishes"), s.get("errors")))
    th = s.get("theme") or {}
    if th.get("base"):
        print("  Theme     %s (%s)%s" % (th["base"], th.get("from"),
                                        ", %s" % th["appearance"] if th.get("appearance") else ""))
    pg = s.get("page") or {}                          # the page's layout (stage S2)
    if pg.get("orientation"):
        print("  Layout    %s (%s)" % (LAYOUT_WORDS.get(pg["orientation"], pg["orientation"]), pg.get("from")))
    b = s.get("board") or {}
    if b.get("view"):
        how = "picked by hand; the rules would show %s" % b.get("auto") if b.get("picked") else "rule %s" % b.get("rule")
        nxt = _clock_iso(b.get("next_change"), day_clock) if b.get("next_change") else None
        print("  View      %s (%s)%s" % (b["view"], how, "; changes by itself at %s" % nxt if nxt else ""))
    pl = s.get("plan") or {}
    if pl:
        if pl.get("loaded"):
            print("  Plan      loaded%s%s" % ("; run %s" % pl["run"] if pl.get("run") else "",
                                           "; updated %s" % _clock_iso(pl["updated"], day_clock) if pl.get("updated") else ""))
        else:
            print("  Plan      none")
        if pl.get("notice"):
            print("  Notice    %s" % pl["notice"])
    if b:
        probs = b.get("problem_list") or []
        print("  Problems  %d%s" % (b.get("problems") or 0, ": %s" % "; ".join(probs) if probs else ""))
    w = s.get("window") or {}
    if w:
        print("  Window    %s" % _window_words(w, day_clock))
    tl = s.get("telemetry") or {}
    if tl:                                         # stage 6b-B: the game's stream
        print("  Telemetry %s" % _telemetry_words(tl))
    tm = s.get("terminal")
    if isinstance(tm, dict):                       # stage S4: the Claude terminal's switch
        print("  Terminal  %s" % _terminal_words(tm, s.get("mode")))
    fr = s.get("frames")
    if isinstance(fr, dict):                       # T619 stage F3: the frame capture's switch and state
        print("  Frames    %s" % _frames_words(fr))
    sx = s.get("stats")
    if isinstance(sx, dict):                       # T658 stage S2: the stats panel's switch and sampler
        print("  Stats     %s" % _stats_words(sx))
    print("  " + _taskbar_line())
    print(auto)
    if out["stop_marker"]:
        print("  Note      a stop marker is present, though it runs (a manual `run`?)")
    return 0


def _telemetry_words(t):
    """`status`'s one line about the game's telemetry stream (the `telemetry` block, stage 6b-B):
    the condition in words, the port the game's log announced, the reader's own reason when it
    waits. No reading value is in the block, so none can be here.

    5.0 (plan T981 stage A4): "refused" and "off in game" have words of their own, and the two
    cautions of the game's side (its Trigger Actions option on, its local services open to other
    computers) each add a line of their own under it, so the one string may hold three lines."""
    text = _telemetry_condition_words(t)
    side = t.get("game_side") if isinstance(t.get("game_side"), dict) else {}
    for key, words in (("triggers", "the game's Trigger Actions option is on"),
                       ("external", "the game's local services accept other computers")):
        if side.get(key) is True:
            text += "\n  Caution   %s" % words
    return text + _telemetry_source_words(t)


def _telemetry_source_words(t):
    """Plan T1009 stage S4a: the reader's source and the bridge, as two lines under the condition:
    `Source`, then `Bridge` (its state, reason, SDK tag, frames and exits; "none made" with no reader).
    Counters and fixed words only. The bridge's `gap_total` is left out: it counts frames the game
    built and did not send, which is the stream's normal sampling, not a loss (telemetry_sdk)."""
    num = lambda v: v if isinstance(v, int) and not isinstance(v, bool) else 0      # noqa: E731
    word = lambda v: v if isinstance(v, str) and v else "?"                          # noqa: E731
    text = "\n  Source    sdk (CIG's bridge feeds the page)"
    reader = t.get("reader") if isinstance(t.get("reader"), dict) else {}
    br = reader.get("bridge") if isinstance(reader.get("bridge"), dict) else None
    if br is None:
        text += "\n  Bridge    none made"
    else:
        hello = br.get("bridge") if isinstance(br.get("bridge"), dict) else {}
        reason = br.get("reason") if isinstance(br.get("reason"), str) and br.get("reason") else ""
        text += "\n  Bridge    %s%s; sdk %s; frames %d; exits %d" % (
            word(br.get("state")), " (%s)" % reason if reason else "", word(hello.get("sdk_tag")),
            num(br.get("frames")), num(br.get("exits")))
    return text


def cmd_telemetry_facts(args):
    """`telemetry-facts` (plan T981 stage A7): `telemetry_facts.facts` over the followed log, the game's
    LIVE folder and the data folder, with the dashboard's own status's telemetry line(s). The one
    request made is the status call `status` makes, to the dashboard's own port (never the game's).
    With --log alone, the game's side is read from the log's folder, as the service reads it."""
    from scdash import service, telemetry_facts
    from scdash.words import clean_all
    paths, settings, notes, log = _resolve(args)
    if log is None:
        print(_live_unknown(True), file=sys.stderr)
        return 2
    if not log.is_file():
        print("No log at %s" % log, file=sys.stderr)
        return 2
    live = Path(args.live).resolve() if args.live else log.parent
    lines = []
    try:
        info = service.instance_info(paths, settings["port"])
        st = service.instance_status(info) if info["healthy"] else None
    except Exception as e:                         # a failure to ask is not a failure of the facts
        info, st = None, None
        lines.append("The service could not be asked (%s): the service is not running, as far as this "
                     "command can tell" % e.__class__.__name__)
    if info is not None:
        if info["hung"]:
            lines.append("The service runs but does not answer (pid %s)" % info["run"]["pid"])
        elif not info["healthy"]:
            lines.append("The service is not running (data %s)" % paths.data)
        elif not isinstance(st, dict):
            lines.append("The service runs on port %d but did not answer its status call" % info["port"])
        elif isinstance(st.get("telemetry"), dict) and st["telemetry"]:
            lines += ("Status: Telemetry %s" % _telemetry_words(clean_all(st["telemetry"]))).split("\n")
        else:
            lines.append("The service runs on port %d; its status has no telemetry block" % info["port"])
    code, out = telemetry_facts.facts(log, live, paths.data, service_lines=[x.strip() for x in lines])
    for line in out:
        print(line)
    return code


def _telemetry_condition_words(t):
    """`_telemetry_words`' first line: the condition."""
    cond = t.get("condition")
    reader = t.get("reader") if isinstance(t.get("reader"), dict) else {}
    reason = reader.get("reason") if isinstance(reader.get("reason"), str) else ""
    if reader.get("state") == "idle":
        reason = ""                                # given while the gate was shut: not why it waits now (T077 F1)
    detail = t.get("detail") if isinstance(t.get("detail"), str) else ""
    port = t.get("port")
    if cond == "off":
        if t.get("why_off") == "config" and detail:
            return "off: %s" % detail              # a setting that could not be used means off
        return {"config": "off in config.json (telemetry.enabled is false)", "replay": "not in a replay",
                "no log": "off: no log is followed"}.get(t.get("why_off"), "off")
    if cond == "idle":
        return "idle: the game is not running"
    if cond == "refused":
        return "Telemetry refused on port %s%s" % (port, ": %s" % reason if reason else "")
    if cond == "off in game":
        return "Telemetry off in the game's options"
    if cond == "not announced":
        return "not announced by the game this session%s" % (": %s" % detail if detail else "")
    if cond == "no program file":                  # the gate's own look, so no bridge is started
        return "no program file%s" % (": %s" % detail if detail else "")
    if cond == "no bridge":                        # plan T1009 S4a: CIG's bridge cannot run
        return "no bridge: CIG's bridge cannot run%s" % (": %s" % reason if reason else "")
    if cond == "streaming":
        text = "streaming on port %s%s" % (port, " (no new readings)" if reader.get("stale") else "")
    elif cond == "waiting":
        if reason:
            text = "waiting: %s" % reason
        elif reader.get("connected"):
            text = "waiting on port %s: connected" % port
        else:
            text = "waiting on port %s" % port
    else:
        text = str(cond)
    more = []
    if t.get("stale_turns"):
        more.append("stale on %d turn(s)" % t["stale_turns"])
    if t.get("lost"):
        more.append("lost %d time(s) while announced" % t["lost"])
    return text + ("; %s" % ", ".join(more) if more else "")


TERMINAL_STATE_WORDS = {"idle": "Claude not running", "starting": "Claude starting",
                        "exited": "Claude has exited", "failed": "Claude could not be started",
                        "missing": "Claude Code was not found"}


def _frames_words(f):
    """`status`'s line for the frame capture (T619 stage F3): the switch, then the state's words; the run
    file and its rows while capturing."""
    if not f.get("enabled"):
        why = f.get("why_off")
        return "off" + (" (%s)" % why if why else "")
    text = f.get("text") or f.get("state") or "?"
    if f.get("state") == "capturing" and f.get("run"):
        text += " (%s, %s rows)" % (f["run"], f.get("rows", 0))
    return "on: %s" % text


STATS_SOURCE_WORDS = (("gpu", "gpu"), ("cpu_power", "cpu power"), ("cpu", "cpu load"), ("mem", "memory"))


def _stats_words(x):
    """`status`'s line for the stats panel (T658 stage S2): the switch and why it is off; while on, whether
    it samples, for how many pages, the mean CPU time of a sample, and the GPU and CPU power sources (the
    two another PC may lack), with CPU load and memory added when they are not read:

        on: sampling for 1 page, 0.9 ms a sample (gpu ok, cpu power ok)
        on: no page open, not sampling
        off (stats.enabled is false in config.json)"""
    if not x.get("enabled"):
        why = x.get("why_off")
        return "off" + (" (%s)" % why if why else "")
    pages = x.get("pages") if isinstance(x.get("pages"), int) and not isinstance(x.get("pages"), bool) else 0
    if not x.get("sampling"):
        return "on: no page open, not sampling" if pages <= 0 else "on: not sampling yet (%d page%s open)" % (
            pages, "" if pages == 1 else "s")
    ms = x.get("last_ms")
    cost = ("%.1f ms a sample" % ms) if isinstance(ms, (int, float)) and not isinstance(ms, bool) else "no sample timed yet"
    sources = x.get("sources") if isinstance(x.get("sources"), dict) else {}
    parts = []
    for key, word in STATS_SOURCE_WORDS:
        state = sources.get(key)
        if key in ("gpu", "cpu_power") or (state is not None and state != "ok"):
            parts.append("%s %s" % (word, state if isinstance(state, str) else "?"))
    return "on: sampling for %d page%s, %s%s" % (pages, "" if pages == 1 else "s", cost,
                                                  " (%s)" % ", ".join(parts) if parts else "")


def _terminal_words(t, mode=None):
    """`status`'s one line about the Claude terminal (the `terminal` block; stage S4):
    the switch, where it came from, and what
    runs. The one formatter of the line, for every form:

        on (config.json); Claude running for 12 min 00 s, the window attached
        off (default)
        off (config.json); Claude is being ended (3 processes)
        off (config.json holds a value the switch cannot use)
        none in a replay"""
    from scdash.words import duration
    if mode == "replay":
        return "none in a replay"
    if t.get("from") == "refused":
        return "off (config.json holds a value the switch cannot use)"
    origin = t.get("from") if t.get("from") in ("config.json", "default") else "?"
    procs = t.get("processes")
    procs = procs if isinstance(procs, int) and not isinstance(procs, bool) else 0
    if t.get("enabled") is not True:
        text = "off (%s)" % origin
        if procs > 0:
            text += "; Claude is being ended (%d process%s)" % (procs, "" if procs == 1 else "es")
        return text
    state = t.get("state")
    if state == "running":
        what = "Claude running for %s, %s" % (duration(t.get("seconds")),
                                               "the window attached" if t.get("reader") else "no window attached")
    else:
        what = TERMINAL_STATE_WORDS.get(state, "Claude %s" % state)
    return "on (%s); %s" % (origin, what)


def _autostart_words(a, clock):
    """`status`'s one line about how the service starts by itself (the `autostart` block)."""
    if not a.get("installed"):
        return "not installed (`install` registers the logon task)"
    bits = []
    if a.get("how") == "task":
        head = 'the logon task "%s"' % a.get("name")
        if a.get("registered") is True:
            bits.append("registered")
        elif a.get("scheduler_note"):
            bits.append(a["scheduler_note"])
    else:
        head = "the Startup shortcut %s" % a.get("shortcut")
        bits.append("no five-minute relaunch")
    try:
        when = _clock_iso(a.get("installed_at"), clock)
    except (TypeError, ValueError, OverflowError, OSError):
        when = None
    if when:
        bits.append("installed %s" % when)
    text = head + (" (%s)" % "; ".join(bits) if bits else "")
    if a.get("problems"):
        text += ": " + "; ".join(a["problems"])
    return text


def _clock_iso(text, clock):
    if not text:
        return None
    t = datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    return clock(t)


def _window_words(w, clock):
    """`status`'s one line about the window following the game (the `window` block)."""
    parts = ["with the game %s" % (w.get("with_game") or "off")]
    if w.get("with_game") not in (None, "off") and not w.get("follows_game"):
        parts.append("not followed in this mode")
    own = w.get("own") or {}
    if own:
        parts.append("its own window %s since %s (%s, pid %s)" % (
            "open" if w.get("own_open") else "gone", _clock_iso(own.get("opened"), clock), own.get("name"), own.get("pid")))
    if w.get("opening"):
        parts.append("opening now")
    if w.get("close_due"):
        parts.append("closes at %s" % _clock_iso(w["close_due"], clock))
    seen = w.get("watch") or {}
    if seen.get("state"):                              # T1243: the last change seen while the game ran
        by = {"minimized": ", %s in front", "covered": " by %s"}.get(seen["state"], "")
        parts.append("%s at %s%s%s" % (seen["state"], _clock_iso(seen.get("at"), clock), by % seen["by"] if by and seen.get("by") else "",
                                       ", left down for this run of the game" if seen.get("left_down") else ""))
    if w.get("last"):
        parts.append("last: %s" % w["last"])
    return "; ".join(parts)


# ---------------------------------------------------------------------------- replay

def cmd_replay(args):
    from scdash import service
    from scdash.words import iso
    live = _live_for_logs(args.live)
    src = timeline.find_log(args.log, live)
    if not timeline.is_session_log(src):
        raise SystemExit("%s is a launcher shader-cache run, not a game session" % src.name)
    if args.port == config.PORT:
        raise SystemExit("replay never uses the live port %d: pick another with --port" % config.PORT)
    live_data = config.DATA_DIR.resolve()
    temp = args.data is None
    data = Path(tempfile.mkdtemp(prefix="scdash-replay-")) if temp else Path(args.data).resolve()
    if data == live_data or live_data in data.parents:
        raise SystemExit("replay never uses the live data folder %s: pick another with --data" % live_data)
    try:
        for name in ("source.log", "Game.log", "plan.json"):  # opened in place: never through a link
            bad = service.link_on_the_way(data, data / "replay" / name, include_self=True)
            if bad is not None:
                raise SystemExit("replay never writes through a junction or a link: %s" % bad)
        # The replay's plan is its own copy, data/replay/plan.json: taken from --plan, or none at
        # all (a copy an earlier replay left in a kept folder is removed). The live plan is never read.
        plan_copy = data / "replay" / "plan.json"
        if args.plan:
            plan_src = Path(args.plan)
            try:
                size = plan_src.stat().st_size
            except OSError as e:
                raise SystemExit("--plan %s cannot be read (%s)" % (plan_src, e.__class__.__name__)) from None
            if size > PLAN_COPY_MAX:
                raise SystemExit("--plan %s is larger than %d KB, more than a plan can be" % (plan_src, PLAN_COPY_MAX // 1024))
            service.atomic_write(plan_copy, plan_src.read_bytes()[:PLAN_COPY_MAX + 1])
        elif plan_copy.exists():
            plan_copy.unlink()
        # The names kept for the numbers 5.0 logs its places as (T1109): a copy, as the plan's is.
        kept = service.read_json(config.DATA_DIR / config.PLACES_NAME)
        if isinstance(kept, dict) and service.link_on_the_way(data, data / config.PLACES_NAME, include_self=True) is None:
            service.write_json(data / config.PLACES_NAME, kept)
        # A copy in the replay's own folder, taken now: the feed may take minutes, and a live
        # Game.log must never be held open that long.
        copy = service.copy_log(src, data / "replay" / "source.log")
        first, last = service.log_span(copy)
        if first is None:
            raise SystemExit("%s has no timed first line: not a game log" % src)
        span = (last - first) if last else 0.0
        speed = args.speed if args.speed else max(1.0, span / max(1.0, args.minutes * 60))
        settings, notes = config.load_settings(data, {"port": args.port})
        settings.update(poll_seconds=0.25, process_check_seconds=0.5, state_save_seconds=2.0)
        settings["terminal"] = dict(settings["terminal"], enabled=bool(args.terminal))   # the block's other keys kept
        feed = data / "replay" / "Game.log"
        clock = service.ReplayClock(first, speed)
        feeder = service.ReplayFeeder(copy, feed, clock)
        info = {"source": src.name, "speed": round(speed, 1), "from": iso(first), "to": iso(last)}
        svc = service.Service(data, feed, settings, mode="replay", clock=clock, probe=feeder, feeder=feeder,
                              notes=notes, replay_info=info, exit_when_done=args.exit_at_end, console=True,
                              plan_path=plan_copy, base=args.base)
        feeder.logger = svc.log
        print("Replay of %s (%s of log) at %.1fx%s: http://127.0.0.1:%d/  data %s%s. Ctrl+C to stop." % (
            src.name, _span_words(span), speed, " with the plan %s" % Path(args.plan).name if args.plan else "",
            args.port, data, " (temporary)" if temp and not args.keep else ""))
        sys.stdout.flush()
        code = svc.run()
        if svc.refusal and svc.refusal[0] == "port":
            print("Not started: %s." % svc.refusal[2])
        return code
    finally:
        if temp and not args.keep:
            shutil.rmtree(data, ignore_errors=True)


def cmd_places(args):
    """T1109: every session log read once through the state, the oldest first, with one table of kept places: what each
    session was told of a number (the log's own pairs, a sure arrival) stays in it. Then data/places.json is saved. The
    service may be running: it takes the file in when it next saves its own."""
    from scdash import service
    from scdash.names import KEPT_NUMBER_RE, KeptPlaces
    from scdash.pipeline import read_whole
    live = _live_for_logs(args.live)
    if live is None:
        raise SystemExit(_live_unknown(False))
    data = Path(args.data).resolve() if args.data else config.DATA_DIR
    path = data / config.PLACES_NAME
    bad = service.link_on_the_way(data, path, include_self=True)
    if bad is not None:
        raise SystemExit("places never writes through a junction or a link: %s" % bad)
    names = timeline.load_names()
    names.kept = KeptPlaces()
    old = service.read_json(path)
    if old is None and path.exists():
        raise SystemExit("%s cannot be read: nothing is written over it" % path.name)
    names.kept.take(old)
    before = len(names.kept.rows)
    targets, logs = set(), 0
    for row in timeline.list_sessions(live):
        log = config.game_log(live) if row["current"] else config.backups_dir(live) / row["file"]
        reader = read_whole(log, names, keep_events=False)
        logs += 1
        targets.update(j["_id"] for j in reader.state.jumps if KEPT_NUMBER_RE.fullmatch(j["_id"]))
    if names.kept.changed:
        service.write_json(path, names.kept.out())
    named = sum(1 for n in targets if any(names.numbered(n)))
    print("%d logs read: %d places were quantum targets logged as a number, %d of them are named now and %d are not." % (
        logs, len(targets), named, len(targets) - named))
    print("%s: %d numbers kept, %d of them new." % (path.name, len(names.kept.rows), len(names.kept.rows) - before))
    return 0


SUN_STATES = {"day": "light", "dusk": "getting dark", "dark": "dark", "dawn": "getting light", None: "not known"}


SUN_ROWS = 60                        # a planet's places in the terminal, at most


def _sun_line(r, now, tail=""):
    from scdash.words import clock
    nexts = ["%s %s (%d min)" % (name, clock(ms / 1000.0, seconds=False), (ms / 1000.0 - now) // 60)
             for name, ms in ((r["next"], r["next_ms"]), (r["then"], r["then_ms"])) if name]
    return "%s%s%s: %s" % (r["name"], " (%s)" % r["sub"] if r["sub"] else "", tail, ", ".join([SUN_STATES[r["state"]]] + nexts))


def _sun_local(r, hour, now):
    """A place's line for `--local`: the moment to the full minute after it, so that at that minute it is that time there."""
    from scdash.words import clock
    at = -(-r["at_ms"] // 60000) * 60.0
    mins, told = int(at - now) // 60, clock(at, seconds=False)
    away = "%d h %02d min" % divmod(mins, 60) if mins >= 60 else "%d min" % mins
    return "%s%s: %02d:%02d there %s, %s then" % (
        r["name"], " (%s)" % r["sub"] if r["sub"] else "", int(hour), round(hour % 1 * 60),
        "about now (%s)" % told if r["now"] else "at %s, in %s" % (told, away), SUN_STATES[r["state"]])


def _sun_only(args, sites, key):
    """What `--region`, `--halls`, `--hostile` and `--ground` ask of the places of a body, as `daylight.listing` takes it. One
    that fits nothing there says what there is, and ends with 2."""
    from scdash import daylight
    name, places, only = sites.bodies[key]["name"], sites.places[key], {}
    if args.region is not None:
        there = sorted({s.part for s in places} - {None})
        fit = daylight.meant(args.region, there)
        if len(fit) != 1:
            _refuse("%s has no regions" % name if not there else "%r is part of %d regions' names: %s" % (args.region, len(fit), ", ".join(fit))
                    if fit else "no region of %s has %r in its name. They are: %s" % (name, args.region, ", ".join(there)))
        only["region"] = fit[0]
    for flag, of, what in (("halls", "hall", "guild halls"), ("hostile", "hostile", "sites known as hostile")):
        if getattr(args, flag):
            if not any(getattr(s, of) for s in places):
                _refuse("%s has no %s" % (name, what))
            only[flag] = True
    if args.ground is not None:
        word = args.ground.replace("-", " ").strip().lower()
        there = sorted({daylight.ground_on(sites, s) for s in places} - {None})
        only["land"] = daylight.NO_TREES if word == daylight.NO_TREES else word.capitalize()
        if only["land"] not in there + [daylight.NO_TREES]:
            _refuse("no place on %s stands on %r. There is: %s" % (name, args.ground, ", ".join(there + ["no-trees"])))
    return only


def _refuse(text):
    print(text, file=sys.stderr)
    raise SystemExit(2)


def _sun_time(args, now, seen=True):
    """`--time` on `--date`, this PC's time; else now. With no date it is today, and for a sighting (`seen`), which is over,
    the last time it was that time."""
    if args.time is None:
        if args.date:
            raise SystemExit("--date needs --time")
        return now
    for form in ("%I:%M %p", "%I:%M:%S %p", "%H:%M", "%H:%M:%S"):
        try:
            at = datetime.strptime(args.time.strip().upper(), form)
            break
        except ValueError:
            continue
    else:
        raise SystemExit('--time takes a time such as "7:20 AM", not %r' % args.time)
    try:
        day = datetime.strptime(args.date, "%Y-%m-%d") if args.date else datetime.fromtimestamp(now)
    except ValueError:
        raise SystemExit("--date takes a day such as 2026-12-23, not %r" % args.date) from None
    when = day.replace(hour=at.hour, minute=at.minute, second=at.second, microsecond=0)
    if seen and not args.date and when.timestamp() > now:
        when -= timedelta(days=1)
    if seen and when.timestamp() > now:
        raise SystemExit("that time is still to come")
    return when.timestamp()


def cmd_sun(args):
    """Plans T1108 R9 and T1144: `sun` prints the running service's places and the guild halls, `sun "<place>"` one place,
    now or at `--time`, `sun "<planet or moon>"` its places, those with light first and the most of it left at the top, all
    of them or those `_sun_only` picks; `--local` asks instead when it is that time there, by the place's own clock;
    `sun saw` adds a line to data/daylight.jsonl, which the service takes in within seconds. Reads the service's state over
    its GET; with none running the clock is worked out here, for the installed build."""
    from scdash import daylight, refdata, service
    from scdash.words import clean_all, day_clock
    if args.what[:1] != ["saw"]:
        if args.at:
            raise SystemExit('--at goes with saw (sun saw sunset --at "<place>"); a place by itself is: sun "<place>"')
        if not args.what and (args.time or args.date):
            raise SystemExit('--time and --date go with a place (sun "<place>" --time "9:00 PM") or with saw')
    if args.local is not None:
        if not args.what or args.what[0] == "saw":
            _refuse('--local goes with a place, a planet or a moon: sun "Nyx I" --local 22:00')
        hour = daylight.hour_of(args.local)
        if hour is None:
            _refuse('--local takes a time such as 22:00, 22, 10pm, "10:30 pm", noon or midnight, not %r' % args.local)
    narrowed = any((args.region is not None, args.halls, args.hostile, args.ground is not None, args.all))
    paths = service.Paths(args.data if args.data else config.DATA_DIR)
    settings, _ = config.load_settings(paths.data, {})
    ref, names, now = refdata.shared(), timeline.load_names(), time.time()
    sites, seen = ref.day_sites(names), daylight.Sightings(paths.daylight)
    if not sites.bodies:
        raise SystemExit("reference/daylight.json holds no planet: nothing to say")
    key, still = sites.body_named(" ".join(args.what)), daylight.still(" ".join(args.what))
    if still:
        print("%s: %s." % (still["name"], still["say"]))
        return 0
    if narrowed and key is None:
        _refuse('--region, --halls, --hostile, --ground and --all go with a planet or a moon: sun "Nyx I" --halls')
    seen.refresh(sites)
    info, msg = service.instance_info(paths, settings["port"]), {}
    if info["healthy"]:
        try:
            status, raw = service.http_call(info["port"], "GET", "/api/state")
            msg = clean_all(json.loads(raw.decode("utf-8"))) if status == 200 else {}
        except (service.NotListening, OSError, ValueError):
            pass
    board = (msg.get("board") or {}).get("daylight") or {}
    change = ((msg.get("state") or {}).get("session") or {}).get("build") or _installed_change(settings)

    def place_of(text):
        place = sites.named(text)
        if place is None:
            same = sites.called(text)
            if same:
                raise SystemExit("%d places are called %r: say which by its id: %s" % (len(same), text, "; ".join(
                    "%s (%s, %s)" % (s.place, sites.bodies[s.body]["name"], s.under) for s in same)))
            like = sites.like(text)
            raise SystemExit("no place called %r%s" % (text, ": did you mean %s?" % ", ".join(like) if like else ""))
        return place

    def clock_of(place):
        return daylight.judge(seen.lines, sites, sites.by_place[place].body, change)
    if args.what[:1] == ["saw"]:
        if len(args.what) != 2 or args.what[1] not in daylight.CHANGES:
            raise SystemExit("saw takes one of: %s" % ", ".join(daylight.CHANGES))
        saw, when = args.what[1], _sun_time(args, now)
        place = place_of(args.at) if args.at else next((r["place"] for r in board.get("rows") or () if r["why"] == "here"), None)
        wide = not args.at and place in sites.by_place and sites.by_place[place].kind == "region"
        if place is None or wide:
            raise SystemExit("where? --at \"<place>\": %s" % ("the service has only the region you are in, %s" % sites.by_place[place].name
                                                              if wide else "the service does not have you at a place on the ground"
                                                              if info["healthy"] else "the service is not running"))
        if change is None:
            raise SystemExit("the game's build is not known (no build_manifest.id): nothing noted")
        bad = service.link_on_the_way(paths.data, paths.daylight, include_self=True)
        if bad is not None:
            raise SystemExit("sun never writes through a junction or a link: %s" % bad)
        before, twice = clock_of(place)["shift"], seen.had(when, place, saw)
        paths.data.mkdir(parents=True, exist_ok=True)
        seen.add(when, place, saw, "claude", change)
        seen.refresh(sites)
        clock = clock_of(place)
        print("Noted: %s at %s, %s.%s" % (saw, sites.by_place[place].name, day_clock(when),
                                          " It was noted before too, within 20 minutes: both count." if twice else ""))
        print("The sun runs %+.1f min against the model (it was %+.1f). %s." % (clock["shift"], before, daylight.trust(clock)["text"]))
        return 0
    skipped = " Lines passed over in %s: %d." % (paths.daylight.name, seen.skipped) if seen.skipped else ""
    if key:
        only, when = _sun_only(args, sites, key), _sun_time(args, now, seen=False)
        clock = daylight.judge(seen.lines, sites, key, change)
        rows = (daylight.listing(sites, key, when, clock["shift"], **only) if args.local is None else
                daylight.local_listing(sites, key, hour, when, clock["shift"], clock["err_min"], **only))
        if not rows:
            _refuse("no place on %s is all of that at once" % sites.bodies[key]["name"])
        print("%s%s, one turn in %.1f min. %s.%s" % ("At %s: " % day_clock(when) if args.time else "", sites.bodies[key]["name"],
                                                     sites.bodies[key]["hours"] * 60, daylight.trust(clock)["text"], skipped))
        shown = rows if args.all else daylight.spread(sites, rows, SUN_ROWS)
        for r in shown:
            local = daylight.local_time(sites.bodies[key], sites.by_place[r["place"]].lon, when, clock["shift"])
            print("  " + ("%s, local %s" % (_sun_line(r, when), local) if args.local is None else _sun_local(r, hour, when)))
        if len(rows) > len(shown):
            region = None if args.region else next((s.part for s in sites.places[key] if s.part), None)
            print("  %d more. %s" % (len(rows) - len(shown), " ".join(
                ['One region: --region "%s".' % region] * bool(region) + ["The guild halls: --halls."] * bool(sites.halls[key] and not only)
                + ["All of them: --all."])))
        return 0
    if args.what:
        place = place_of(" ".join(args.what))
        clock, when = clock_of(place), _sun_time(args, now, seen=False)
        line = (_sun_line(daylight.row(sites, place, when, clock["shift"])[0], when) if args.local is None else
                _sun_local(daylight.local_row(sites, place, hour, when, clock["shift"], clock["err_min"]), hour, when))
        print(("At %s: " % day_clock(when) if args.time else "") + line)
        print(daylight.trust(clock)["text"] + ".")
        return 0
    key = next((k for k, b in sites.bodies.items() if b["name"] == board.get("body")), next((k for k in sites.order if sites.halls[k]), sites.order[0]))
    clock = daylight.judge(seen.lines, sites, key, change)
    print("%s, one turn in %.1f min. %s.%s" % (sites.bodies[key]["name"], sites.bodies[key]["hours"] * 60, daylight.trust(clock)["text"], skipped))
    if not info["healthy"]:
        print("The service is not running: where you are is not known.")
    for r in board.get("rows") or ():
        tail = {"heading": ", heading there", "here": ", here"}.get(r["why"], ", job %s" % r["job"])
        at = dict(daylight.row(sites, r["place"], now, clock["shift"])[0], name=r["name"]) if r["place"] else r    # a job's own spot
        print("  " + _sun_line(at, now, tail))
    if sites.halls[key]:
        print("The guild halls:")
    for r in daylight.halls(sites, key, now, clock["shift"])[0]:
        print("  " + _sun_line(r, now))
    return 0


def _installed_change(settings):
    """The installed build's change number, from the game's build_manifest.id; None when it cannot be told."""
    from scdash.service import read_json
    live = config.live_folder(settings)
    data = (read_json(live / "build_manifest.id") if live else None) or {}
    change = (data.get("Data") or {}).get("RequestedP4ChangeNum") if isinstance(data, dict) else None
    return change if isinstance(change, str) and change.isdigit() else None


def _span_words(seconds):
    from scdash.words import duration
    return duration(seconds)


# ---------------------------------------------------------------------------- open, shortcut

class _Out:
    """Where `open` tells the user things. With a console, everything is printed. Without one
    (pythonw from the shortcut), what the user must see goes into a message box and the rest
    nowhere: the window appearing is the news. A problem is also written to the service's log."""

    def __init__(self, paths, console):
        self.paths, self.console = paths, console

    def say(self, text):
        if self.console:
            print(text)

    def tell(self, text):
        """Something the user must see though nothing failed ("already open"). Returns 0."""
        if self.console:
            print(text)
        else:
            _message_box(text, error=False)
        return 0

    def fail(self, text, code=1, detail=None):
        """A problem: in the log, and printed or in a box. `detail` is the reason a step already
        printed with a console (`_ensure_running`'s last line): it goes into the log and the box,
        and is not printed a second time."""
        full = "%s %s" % (text, detail) if detail else text
        _log_line(self.paths, "ERROR", full)
        if self.console:
            print(text)
        else:
            _message_box(full, error=True)
        return code


def _message_box(text, error):
    from scdash import winutil
    winutil.message_box(TITLE, text, error=error)


def _log_line(paths, level, text):
    """One line in the service's log (data/service.log), in its format, from this process. Never
    through a junction or a link; a failure to write is passed over."""
    from scdash import service
    try:
        paths.data.mkdir(parents=True, exist_ok=True)
        if service.link_on_the_way(paths.data, paths.log, include_self=True) is not None:
            return
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S,%f")[:-3]
        with open(paths.log, "a", encoding="utf-8", errors="backslashreplace") as f:
            f.write("%s %s open: %s\n" % (stamp, level, text))
    except OSError:
        pass


def cmd_open(args):
    """The dashboard in its own window. The decision is
    `window.open_window`'s, the one the service also uses when the game starts. The net: from the
    shortcut there is no console, so an unexpected error would show nothing at all. It is caught
    here, its kind goes into a message box (printed, with a console) and its traceback into
    data/service.log."""
    try:
        return _open(args)
    except Exception as e:                             # noqa: BLE001 - the net, see above
        import traceback
        from scdash.service import Paths
        try:
            paths = Paths(args.data if getattr(args, "data", None) else config.DATA_DIR)
        except Exception:                              # noqa: BLE001
            paths = None
        tb = traceback.format_exc().rstrip()
        if paths is not None:
            _log_line(paths, "ERROR", "failed with an unexpected error:\n%s" % tb)
        where = paths.log if paths is not None else "data/service.log"
        text = "Opening the dashboard window failed with an unexpected error (%s). The details are in %s." % (
            e.__class__.__name__, where)
        if HAS_CONSOLE:
            print(text)
            print(tb, file=sys.stderr)
        else:
            try:
                _message_box(text, error=True)
            except Exception:                          # noqa: BLE001 - nothing more can be shown
                pass
        return 1


def layout_of(status):
    """The page's Layout setting (`page.orientation`) as the running instance holds it now, from
    its /api/status (`page`): the live value, the one the page in a
    new window is drawn with. "auto" ("Follow the window", today's window) when it cannot be read:
    no status, an instance from before the setting, a block or a word that is not one of
    config.ORIENTATIONS. Never an error (T059)."""
    page = status.get("page") if isinstance(status, dict) else None
    word = page.get("orientation") if isinstance(page, dict) else None
    return word if isinstance(word, str) and word in config.ORIENTATIONS else "auto"


def _open(args):
    """`open`: the browser and the profile first (nothing is started when there is nothing to show
    it in), then the service (`_ensure_running`, the code `start` uses; nothing is opened unless the
    instance is healthy), then `window.open_window` at the running instance's own port. On the
    main screen the window takes the shape of the page's Layout setting when it is forced, read
    live from that instance (`layout_of`), unless --portrait or --landscape says otherwise (T059)."""
    from scdash import service, window, winutil
    paths, settings, notes, log = _resolve(args)
    out = _Out(paths, HAS_CONSOLE)
    wset = settings["window"]
    named = args.browser or wset.get("browser")
    browser = window.find_browser(named)
    if browser is None:
        if named:
            return out.fail("The browser %r was not found. Give the full path to its program with --browser, "
                            "or set \"window\": {\"browser\": ...} in %s." % (named, paths.config))
        return out.fail("No browser to show the dashboard in: neither Microsoft Edge nor Google Chrome was found. "
                        "Install one, or name another Chromium browser with --browser.")
    try:
        profile = window.profile_dir(wset.get("profile"), live=config.live_folder(settings))
    except window.Refused as e:
        return out.fail("%s The setting is in %s." % (e, paths.config))
    said = []

    def say(text):
        said.append(text)
        out.say(text)
    code, info = _ensure_running(args, paths, settings, say)
    if code != 0 or not info or not info["healthy"]:
        return out.fail("The dashboard service is not running, so there is nothing to show.",
                        code or 1, detail=said[-1] if said else None)
    status = service.instance_status(info)
    status = status if isinstance(status, dict) else {}
    loop = status.get("loop") if isinstance(status.get("loop"), dict) else {}
    if loop.get("turning") is False:
        # T141 (review T143): the server answers, but no page can connect while the main loop is
        # stuck, so the wait for a page would end empty and a second window would open.
        age = loop.get("last_turn_s")
        return out.fail("The dashboard service answers, but its main loop has not turned for %s, so no page can "
                        "connect: nothing was opened (a window would only be a second one). Try again in a "
                        "moment; if it stays so, restart the service."
                        % ("%d s" % age if isinstance(age, (int, float)) else "a while"))
    landscape = getattr(args, "landscape", False)
    place = window.placement(winutil.monitors(), portrait=args.portrait, main=args.main, landscape=landscape,
                             layout=layout_of(status))
    if place["where"] == "side" and (args.portrait or landscape):
        say("--%s is for the main screen: on the second display the window takes the display's own shape."
            % ("portrait" if args.portrait else "landscape"))

    def pages():
        return (service.instance_status(info) or {}).get("pages") or 0
    # Stage 4b-C: the window gets a one-time ticket in its address (written to ticket.json in the
    # instance's private folder just before the launch, and only for one); never printed, logged or
    # put in a box. Stage S4: whenever the instance keeps a window key (`terminal.window_key`, every
    # live instance), the terminal's switch on or off, so a window opened while it is off works when
    # it is turned on. An instance from before S4 does not say it: no ticket, as before.
    ticket, made = None, []
    if (status.get("terminal") or {}).get("window_key") is True:
        from scdash import windowkey
        files = service.PrivateFiles(paths.data)

        def ticket():
            made.append(windowkey.write_ticket(files))
            return made[-1]
    res = window.open_window(browser, profile, "http://127.0.0.1:%d/" % info["port"], pages, settings["retry_ms"],
                             place, say=say, max_pages=settings["max_pages"], ticket=ticket)
    if made and res["outcome"] != "opened":
        try:
            windowkey.remove_ticket(files, made[-1])       # nothing was opened: its ticket goes
        except windowkey.READ_FAULTS:
            pass                                           # it expires within two minutes all the same
    if res["outcome"] == "already_open":
        return out.tell(res["text"])
    if res["outcome"] != "opened":
        return out.fail(res["text"])
    text = window.opened_text(place, window.browser_label(browser), res)   # handed over, or ended at start: said
    _log_line(paths, "INFO", "started %s (pid %d). %s" % (browser.name, res["pid"], text))   # before a box: it waits
    if window.needs_telling(res, place):
        # T098: the user must see it, from the shortcut too (a box, as "already open"); T059: so must a
        # page drawn smaller because a flag shaped the window against the Layout setting.
        out.tell(text)
    else:
        say(text)
    return 0


def cmd_close(args):
    """`close`: the dashboard's own window, by its browser profile (`window.close_profile`). Exit 0 when none is
    open now, 1 when it is still open, 2 when the settings name a profile folder that is refused, and 3 when the
    dashboard of another copy of this repo answers: every copy's window runs from the same profile folder unless
    the settings say otherwise, so the window is taken for that copy's and left open."""
    from scdash import service, window
    paths, settings, notes, log = _resolve(args)
    live = config.live_folder(settings)
    try:
        profile = window.profile_dir(settings["window"].get("profile"), live=live)
    except window.Refused as e:
        print("%s The setting is in %s." % (e, paths.config))
        return 2
    info = service.instance_info(paths, settings["port"])
    if info["port_user"] == "scdash" and not info["healthy"]:
        print("Left open: another copy's dashboard answers on port %d, and its window uses the same browser profile."
              % info["port"])
        return 3
    what, pid = window.close_profile(profile, live=live)
    if what == "open":
        print("Asked the dashboard's window to close, but its browser (pid %d) still runs after %d s." % (
            pid, window.CLOSE_WAIT))
    elif what == "unclear":
        print("Nothing was asked to close: the browser of the profile folder could not be told.")
    else:
        print({"none": "No dashboard window is open.", "closed": "Closed the dashboard's window (pid %s)." % pid,
               "fenced": window.FENCE_LINE}[what])
    return 1 if what in ("open", "unclear") else 0


PAGE_BUILD = "python tools/pages.py build"


def _page_now(info, path, file):
    """Which of a page's two addresses opens now, and why: ("service", why), ("file", why), or
    (None, why) when there is neither. The service's counts when this data folder's own instance
    answers (`service.instance_info`, as `status` finds it), is no replay, and has the page: one
    started before this version, or in a folder without the file, answers 404 there."""
    from scdash import service
    why = "the dashboard is not running"
    if info["hung"]:
        why = "the dashboard is running but not answering"
    elif info["healthy"] and info["run"].get("mode") == "replay":
        why = "what runs is a replay"
    elif info["healthy"]:
        try:
            status, _ = service.http_call(info["port"], "GET", path)
        except (service.NotListening, OSError, http.client.HTTPException):
            status = None
        if status == 200:
            return "service", "the dashboard is running"
        why = "the running dashboard does not have this page yet: stop it and start it again"
    return ("file", why) if file.is_file() else (None, "not built, run %s" % PAGE_BUILD)


def cmd_page(args):
    """Plan T1160: `page` lists the pages that stand alone (`server.PAGES`) with their two addresses,
    the service's and the file's, and which opens now; `page <name>` opens it in the browser this PC
    uses for web pages and prints the address. It starts no service and nothing else that stays."""
    from scdash import server, service
    pages = {path.lstrip("/"): (path, Path(config.PAGES_DIR) / name) for path, name in server.PAGES.items()}
    if args.name is not None and args.name not in pages:
        print("There is no page called %r. The pages: %s." % (args.name, ", ".join(pages)))
        return 2
    paths = service.Paths(args.data if args.data else config.DATA_DIR)
    settings, _ = config.load_settings(paths.data, {})
    info = service.instance_info(paths, settings["port"])
    live = info["healthy"] and info["run"].get("mode") != "replay"
    port = info["port"] if live else settings["port"]

    def look(name):
        path, file = pages[name]
        which, why = _page_now(info, path, file)
        return {"service": "http://127.0.0.1:%d%s" % (port, path), "file": file.as_uri()}, which, why
    if args.name is None:
        for name in pages:
            address, which, why = look(name)
            print(name)
            print("  Dashboard   %s" % address["service"])
            print("  File        %s" % address["file"])
            now = {"service": "the dashboard's address, because %s", "file": "the file, because %s", None: "nothing: %s"}
            print("  Opens now   %s" % (now[which] % why))
        return 0
    address, which, why = look(args.name)
    if which is None:
        print("The page %s cannot be opened: %s" % (args.name, why))
        return 1
    if not webbrowser.open(address[which]):
        print("No browser could be opened. The page's address: %s" % address[which])
        return 1
    print("Opened %s" % address[which])
    if which == "file" and (info["healthy"] or info["hung"]):
        print("  The file, because %s" % why)
    return 0


def cmd_shortcut(args):
    """Write `SC Dashboard.lnk`: pythonw running this script's `open`, with no console, for the
    taskbar, the Start menu or the Desktop. The file holds absolute paths, so it is git-ignored.

    Plan T627: the shortcut carries the taskbar identity read from the open dashboard window
    (`window.app_identity`), so a button pinned from it and the window are one button: exit 0 and
    `Taskbar identity: <id>`. With no window open, or no single id to read, it is written without one,
    the reason and the next step are printed, and the exit code is 3."""
    from scdash import winutil
    if not winutil.IS_WINDOWS:
        print("A .lnk shortcut is a Windows file: nothing was written.")
        return 2
    exe = Path(sys.executable)
    target = exe.with_name("pythonw.exe")
    if not target.is_file():
        target = exe
        print("No pythonw.exe beside %s: the shortcut uses python.exe, which shows a console window." % exe.name)
    script = Path(__file__).resolve()
    folders = [Path(args.folder).resolve() if args.folder else _repo_shortcut_folder()]
    if args.desktop:
        folders.append(winutil.desktop_folder())
    # Plan T627: the taskbar identity of the open window, written on the shortcut, so that a button
    # pinned from it and the window are one button. Read from the window, never made up (WN-9).
    identity = _taskbar_identity()
    app_id = identity["app_id"]
    for folder in folders:
        path = folder / SHORTCUT_NAME
        try:
            folder.mkdir(parents=True, exist_ok=True)
            winutil.write_shortcut(path, target, '"%s" open' % script, workdir=script.parent.parent,
                                   description="Open the Star Citizen side-screen dashboard in its own window",
                                   icon=(ICON, 0) if ICON.is_file() else None, app_id=app_id)
        except OSError as e:
            print("Could not write %s (%s)." % (path, e))
            return 1
        print("Wrote %s" % path)
    if not app_id:
        from scdash import window
        print("The shortcut has no taskbar identity: %s. Pinned now, it would give the window a second "
              "taskbar button." % window.hide_home(identity["why"]))
        print("Open the window (`scdash.py open`), run `shortcut%s` again, then pin."
              % (" --desktop" if args.desktop else ""))
        return 3
    print("Taskbar identity: %s" % app_id)
    print("To pin it: right-click it, choose Show more options, then Pin to taskbar (or Pin to Start). "
          "It runs `open`, which starts the service if needed and opens the window; the window then "
          "sits on the pinned button.")
    return 0


def _repo_shortcut_folder():
    """The folder of the repo's own shortcut, the one `shortcut` writes with no --folder and `status`
    reads: this script's folder, dashboard/. `SCDASH_TEST_REPO_SHORTCUT`, when set, is used instead:
    the test library sets it to an empty temporary folder for every test and every process a test
    starts, so no test reads or writes the checkout's own git-ignored shortcut (review T635, F1)."""
    seam = os.environ.get(REPO_SHORTCUT_ENV)
    return Path(seam) if seam else Path(__file__).resolve().parent


def _taskbar_profile():
    """The browser profile folder the shortcut's window runs from: `window.profile_dir` of the default
    data folder's settings, because the shortcut (and a button pinned from it) runs `open` with no
    --data. Raises `window.Refused` for a refused `window.profile` setting."""
    from scdash import window
    settings, _notes = config.load_settings(config.DATA_DIR)
    return window.profile_dir((settings.get("window") or {}).get("profile"), live=config.live_folder(settings))


def _taskbar_identity():
    """`window.app_identity` of the shortcut's profile folder; never raises (a refused setting, or any
    fault, is the answer's `why`)."""
    from scdash import window
    try:
        return window.app_identity(_taskbar_profile())
    except Exception as e:                             # noqa: BLE001 - shown as the reason, never raised
        why = str(e) if isinstance(e, window.Refused) else "it could not be read (%s)" % type(e).__name__
        return {"app_id": None, "windows": 0, "hwnd": None, "why": why}


def _names_open(arguments, script):
    """Does a shortcut's argument text run this `scdash.py` with `open` (as `shortcut` writes it)?"""
    text = (arguments or "").strip()
    if text.startswith('"'):
        end = text.find('"', 1)
        if end < 0:
            return False
        first, rest = text[1:end], text[end + 1:]
    else:
        first, _sep, rest = text.partition(" ")
    words = rest.split()
    try:
        same = os.path.normcase(os.path.abspath(first)) == os.path.normcase(str(script))
    except (OSError, ValueError):
        return False
    return same and words[:1] == ["open"]


def _taskbar_line():
    """`status`'s Taskbar line (plan T627): `window.taskbar_state` over the window's identity and the
    Desktop shortcut, the repo's and every pinned shortcut that runs this `scdash.py open`. A fault
    while reading (COM, a broken link) is `Taskbar   could not be read (<kind>)`; never raises."""
    from scdash import window, winutil
    try:
        script = Path(__file__).resolve()
        shortcuts = []
        for where, path in (("Desktop", winutil.desktop_folder() / SHORTCUT_NAME),
                            ("the repo", _repo_shortcut_folder() / SHORTCUT_NAME)):
            if path.is_file():
                shortcuts.append({"where": where, "path": str(path), "app_id": winutil.read_shortcut(path)["app_id"]})
        for path in winutil.taskbar_pins():
            lnk = winutil.read_shortcut(path)
            if _names_open(lnk.get("arguments"), script):
                shortcuts.append({"where": "pinned", "path": str(path), "app_id": lnk["app_id"]})
        text = window.taskbar_state(_taskbar_identity(), shortcuts)["text"]
    except Exception as e:                             # noqa: BLE001 - status never fails on it
        text = "%scould not be read (%s)" % (window.TASKBAR_LABEL, type(e).__name__)
    return window.hide_home(text)


# ---------------------------------------------------------------------------- install, uninstall (the logon task)

def _left_alone_advice(kind, command):
    """What to do about a task of our name that `install` or `uninstall` leaves alone."""
    if kind == "checkout":
        return ": run `%s` in that copy" % command
    if kind == "foreign":
        return ": if it is not needed, remove or rename it in Task Scheduler, or give this instance another --data folder"
    return ": look at it in Task Scheduler"


def _uninstall_command(paths):
    from scdash import task
    return "python dashboard\\scdash.py uninstall" + ("" if task.is_default(paths.data) else ' --data "%s"' % paths.data)


def _shown_value(v):
    """A read-back value as `install` names it in a difference."""
    from scdash.service import shown_path
    if v is None:
        return "nothing (the element is absent)"
    if isinstance(v, list):
        return ", ".join(v) if v else "none"
    return '"%s"' % shown_path(v)


def cmd_install(args):
    """`install`: register the logon task (scdash/task.py), read it back and
    compare it field by field, then write data/task.json. Refused by the scheduler (no elevation):
    a shortcut in the Startup folder instead, said plainly. Never elevates, never asks to. A second
    `install` replaces the one task (`/F`). `--print` shows the definition and changes nothing."""
    from scdash import service, task, window, winutil
    from scdash.service import Paths, shown_path
    paths = Paths(args.data if args.data else config.DATA_DIR)
    name = task.task_name(paths.data)
    if not winutil.IS_WINDOWS:
        print("The logon task is a Windows feature: nothing was done.")
        return 2
    python = task.interpreter()
    if python is None:
        print("No pythonw.exe beside %s: a task that ran python.exe would open a console window at each sign-in. "
              "Nothing was registered." % shown_path(sys.executable))
        return 1
    try:
        act = task.action(paths.data, python)
        user = winutil.current_user_sid()
    except (ValueError, OSError) as e:
        print("The task cannot be registered: %s. Nothing was registered." % e)
        return 1
    xml = task.task_xml(user, act["command"], act["arguments"], act["workdir"])
    if args.print:
        sys.stdout.write(xml)
        return 0
    try:
        code, raw, _ = task.query_xml(name)
        why = task.left_alone(raw, act["workdir"]) if code == 0 else None
        if why:
            print('A task named "%s" is already registered, and %s. It is left as it is, and nothing was changed%s.'
                  % (name, window.hide_home(why[1]), _left_alone_advice(why[0], "install")))
            return 1
        code, out, err = task.create(name, xml)
    except task.SchedulerError as e:
        print("The task was not registered: %s." % e)
        return 1
    if code != 0:
        return _install_startup(paths, name, act, code, task.said(out, err))
    try:
        qcode, raw, qerr = task.query_xml(name)
        if qcode == 0:
            diffs = task.verify(task.intended(user, act["command"], act["arguments"], act["workdir"]), raw)
        else:
            diffs = [("the read-back", "the task's definition", "schtasks exit %d: %s" % (qcode, task.said(raw, qerr)))]
    except task.SchedulerError as e:
        diffs = [("the read-back", "the task's definition", str(e))]
    if diffs:
        print('The scheduler took the logon task "%s", but what it holds is not what was intended:' % name)
        for where, want, got in diffs:
            print("  %s: intended %s; the scheduler has %s" % (where, _shown_value(want), _shown_value(got)))
        print(_undo_install(paths, name))
        return 1
    try:
        task.write_info(paths.data, task.make_info(paths.data, "task", act))
    except OSError as e:
        print('Registered the logon task "%s", but %s could not be written (%s), so `start` and `status` do not '
              "know about it. Run `install` again." % (name, shown_path(task.info_path(paths.data)), e))
        return 1
    print('Registered the logon task "%s" and read it back from the scheduler: every setting is as intended.' % name)
    print("  Runs    %s" % window.hide_home("%s %s" % (act["command"], act["arguments"])))
    print("  In      %s" % window.hide_home(act["workdir"]))
    print("  When    at each sign-in of this account, then every five minutes; a copy that finds the service "
          "running exits at once")
    print("  As      this account, with its ordinary rights (not elevated), on its own desktop")
    print("The five-minute relaunch begins at your next sign-in: it belongs to the sign-in trigger. Until then, "
          "`start` and `open` start the service through the task.")
    print("Wrote %s." % shown_path(task.info_path(paths.data)))
    sc = task.shortcut_path(paths.data)
    if sc.is_file():
        try:
            sc.unlink()
            print("Removed the Startup shortcut %s: the task takes its place." % shown_path(sc))
        except OSError as e:
            print("The Startup shortcut %s could not be removed (%s): it would start a second copy at sign-in, "
                  "which finds the first and exits. Delete it by hand." % (shown_path(sc), e))
    # Only an instance with a run.json can be healthy, and then on run.json's own port: no other
    # port is looked at (a test's data folder must never lead to the live one's).
    info = service.instance_info(paths) if service.valid_run(service.read_json(paths.run)) else {"healthy": False}
    if info["healthy"]:
        print("The service running now (pid %d) was started directly and keeps running; the scheduler does not know "
              "it. `stop`, then `start`, hands it to the task." % info["run"]["pid"])
    print("To remove the task: %s" % _uninstall_command(paths))
    return 0


def _undo_install(paths, name):
    """A task the read-back did not confirm is removed again, so nothing half right stays registered;
    a data/task.json that names a task goes with it. What was done, as a sentence."""
    from scdash import task
    try:
        code, out, err = task.delete(name)
        gone = code == 0 and not task.exists(name)
    except task.SchedulerError as e:
        return "It could not be removed again (%s): run `uninstall`." % e
    if not gone:
        return "It could not be removed again (schtasks exit %d: %s): run `uninstall`." % (code, task.said(out, err))
    info = task.read_info(paths.data)
    if info is not None and info.get("how") == "task":
        try:
            task.info_path(paths.data).unlink()
        except OSError:
            pass
    return "It was removed again, so nothing half right is left registered. Nothing starts the service by itself now."


def _install_startup(paths, name, act, code, words):
    """The scheduler refused the task: a shortcut in the user's Startup folder instead,
    unless a task of this name still stands (an earlier `install`), which is left as it is."""
    from scdash import task, winutil
    from scdash.service import shown_path
    try:
        still = task.exists(name)
    except task.SchedulerError:
        still = False
    if still:
        print('The scheduler refused to replace the logon task "%s" (schtasks exit %d: %s). The task registered '
              "earlier is unchanged, and nothing else was written." % (name, code, words))
        return 1
    sc = task.shortcut_path(paths.data)
    try:
        sc.parent.mkdir(parents=True, exist_ok=True)
        winutil.write_shortcut(sc, act["command"], act["arguments"], workdir=act["workdir"],
                               description="Starts the Star Citizen dashboard's service at sign-in (scdash install)")
    except OSError as e:
        print("The scheduler refused the logon task (schtasks exit %d: %s), and the Startup shortcut %s could not "
              "be written either (%s). Nothing starts the service by itself." % (code, words, shown_path(sc), e))
        return 1
    print("The scheduler refused the logon task (schtasks exit %d: %s)." % (code, words))
    print("Wrote a shortcut in your Startup folder instead: %s" % shown_path(sc))
    print("It starts the service at each sign-in, but it has no five-minute relaunch: if the service stops, it "
          "stays stopped until `start` or the next sign-in.")
    print("If the scheduler's words above do not say that access was denied, the task's definition itself may be "
          "at fault: `install --print` shows it.")
    try:
        task.write_info(paths.data, task.make_info(paths.data, "startup", act, shortcut=sc))
        print("Wrote %s." % shown_path(task.info_path(paths.data)))
    except OSError as e:
        print("%s could not be written (%s): `status` does not know about the shortcut."
              % (shown_path(task.info_path(paths.data)), e))
    print("To remove it: %s" % _uninstall_command(paths))
    return 0


def cmd_uninstall(args):
    """`uninstall`: the task, if the scheduler has it; the Startup shortcut, if it is
    there; then data/task.json, once nothing else failed. Nothing to remove is not an error. It does
    not stop a running instance: `stop` does."""
    from scdash import task, window, winutil
    from scdash.service import Paths, read_json, shown_path
    paths = Paths(args.data if args.data else config.DATA_DIR)
    name = task.task_name(paths.data)
    if not winutil.IS_WINDOWS:
        print("The logon task is a Windows feature: nothing was done.")
        return 2
    removed, failed = 0, False
    try:
        code, raw, _ = task.query_xml(name)
        if code == 0:
            why = task.left_alone(raw, config.REPO_ROOT)
            if why:
                print('The task named "%s" is not removed: %s. Nothing was removed%s.'
                      % (name, window.hide_home(why[1]), _left_alone_advice(why[0], "uninstall")))
                return 1
            dcode, out, err = task.delete(name)
            if dcode == 0 and not task.exists(name):
                print('Removed the logon task "%s".' % name)
                removed += 1
            else:
                print('Could not remove the logon task "%s" (schtasks exit %d: %s).' % (name, dcode, task.said(out, err)))
                failed = True
    except task.SchedulerError as e:
        print("The scheduler could not be asked (%s): nothing was removed." % e)
        return 1
    shortcuts = [task.shortcut_path(paths.data)]
    recorded = read_json(task.info_path(paths.data))
    if isinstance(recorded, dict) and isinstance(recorded.get("shortcut"), str):
        p = Path(recorded["shortcut"])
        # Only a file of our own name: data/task.json is writable by every account.
        if p.name == task.shortcut_name(paths.data) and os.path.normcase(str(p)) != os.path.normcase(str(shortcuts[0])):
            shortcuts.append(p)
    for sc in shortcuts:
        if not sc.is_file():
            continue
        try:
            sc.unlink()
            print("Removed the Startup shortcut %s." % shown_path(sc))
            removed += 1
        except OSError as e:
            print("Could not remove the Startup shortcut %s (%s)." % (shown_path(sc), e))
            failed = True
    ip = task.info_path(paths.data)
    if ip.exists() and not failed:
        try:
            ip.unlink()
            print("Removed %s." % shown_path(ip))
            removed += 1
        except OSError as e:
            print("Could not remove %s (%s)." % (shown_path(ip), e))
            failed = True
    if failed:
        return 1
    if not removed:
        print('Nothing to remove: no logon task named "%s", no Startup shortcut and no %s.' % (name, shown_path(ip)))
        return 0
    print("A service already running keeps running: `stop` stops it.")
    return 0


# ---------------------------------------------------------------------------- timeline


def cmd_timeline(args):
    if args.list:                                   # no joystick check here: only the LIVE folder is read
        live = _live_for_logs(args.live)
        if live is None:
            raise SystemExit(_live_unknown(False))
        since = None
        if args.since:
            since = datetime.strptime(args.since, "%Y-%m-%d").astimezone().timestamp()
        rows = timeline.list_sessions(live, since)
        if args.json:
            print(timeline.dumps(timeline.rows_json(rows)))
        else:
            sys.stdout.write(timeline.render_list(rows))
        return 0
    # T207: the preflight check's devices from dashboard/data/config.json, read as the service reads
    # them (a refused list is the default, said here on stderr so --json stays JSON). Read before the
    # LIVE folder, so a file that cannot be read is said once, in these words, whatever comes next.
    joysticks, notes = config.load_joysticks(config.DATA_DIR)
    for note in notes:
        print("config: %s" % note, file=sys.stderr)
    live = _live_for_logs(args.live, say_unreadable=False)
    if args.log:
        path = timeline.find_log(args.log, live)
    else:
        if live is None:
            raise SystemExit(_live_unknown(True))
        path = config.game_log(live)
    reader, summary = timeline.run(path, joysticks=joysticks)
    if args.json:
        print(timeline.dumps(timeline.render_json(reader, summary, show_all=args.all)))
    else:
        sys.stdout.write(timeline.render_text(reader, summary, show_all=args.all))
    return 0


def cmd_record(args):
    """The session recorder's reader (T220 stage R4, scdash/recordread.py): read only, prints to the
    console. The LIVE folder is found as `timeline` finds it; the joystick list from the data folder's
    config.json; with --checks, item 28's validator is run unless --no-validator."""
    from scdash import recordread
    data = Path(args.data) if args.data else config.DATA_DIR
    joysticks, notes = config.load_joysticks(data)
    for note in notes:
        print("config: %s" % note, file=sys.stderr)
    live = _live_for_logs(args.live, say_unreadable=False)
    # Item 28 (T262 R8): --checks runs the validator as a child process, no window, 30 s at most, its
    # counts line alone kept; --no-validator skips it, and one that cannot start gives None.
    validator = recordread.run_validator() if args.checks and not args.no_validator else None
    sys.stdout.write(recordread.command(data, args.run, args.list, args.json, args.all, args.checks,
                                        args.captures, live, joysticks, validator=validator))
    return 0


def cmd_last(args):
    """The closing state's reader (plan T539 §5.6, scdash/lastread.py): read only, prints to the console;
    exit 1 when there is neither a recording nor a last.json."""
    from scdash import lastread
    data = Path(args.data) if args.data else config.DATA_DIR
    text, code = lastread.command(data, args.run, args.list, args.json, args.all)
    sys.stdout.write(text)
    return code


def cmd_frames(args):
    """The frame-rate reader (T619 stage F1, scdash/frames.py): read only, prints to the console. An
    empty data folder prints "no captures yet"; a problem (a file that cannot be read, a CSV without a
    needed column, a run file of another version) is one line on stderr and exit 1."""
    from scdash import frames
    data = Path(args.data) if args.data else config.DATA_DIR
    target = getattr(args, "file", None) or getattr(args, "code", None)
    try:
        text, code = frames.command(data, args.frames_command, target, getattr(args, "hz", None))
    except (ValueError, OSError, UnicodeDecodeError) as e:
        raise SystemExit("frames: %s" % " ".join(str(e).split()))
    sys.stdout.write(text)
    return code


if __name__ == "__main__":
    # Under pythonw there are no standard streams: give them somewhere harmless to go.
    for _name in ("stdout", "stderr"):
        if getattr(sys, _name) is None:
            setattr(sys, _name, open(os.devnull, "w", encoding="utf-8"))
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())

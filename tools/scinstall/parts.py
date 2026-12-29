"""Each part's own steps, the check afterwards, and taking a part away (plan T1194, sections 7.3, 7.5 and 8.4).

    F1  MOZA's SDK file        F2  force feedback at sign-in   F3  or a shortcut that starts it
    D1  the joystick check     D2  the dashboard at sign-in    D3  its service      D4  its window and shortcuts
    G1  the game's tables      G2  the guide from them         G3  its window and shortcuts

The steps run the repo's own commands, the ones its READMEs give (R21), from the copy in `options["repo"]`, with
`SCDASH_LIVE` in their environment. `STEPS` names them. A step is `step(world, record, options)` and gives a result
of `checks.result`. It looks first, by the same command that shows it is done, and is ok with `detail` "already"
when nothing is left to do; so every step may run twice. What is to be recorded is in its field `record`. A failure
has the id of its section 9 sentence in `sentence` and in `cause`; `cause` is "game_running" for the one step that
needs the game closed. Under a `DryWorld` a step says what it would run and is ok with `detail` "dry run".

**The two windows** (D4, G3) are never opened while the game runs. A shortcut gets its taskbar identity from the
open window, so one written beside the game has none; the field `window` is False then, and the step is not "already"
until the shortcut names this copy and has an identity (`names`, `has_identity`: read from the .lnk itself).

**`checks(world, record, options)`** gives a result for each row of section 7.5, for the chosen parts only: `label`
is the row's name and `says` its words, on one line. `known` is False for what cannot be told now.

**`undo(world, record, options, part)`** stops a part's service and takes its start at sign-in away.
**`remove(...)`** is `home.remove` with the parts' own windows closed first, so that no file of theirs is in use.

**Another copy of this program** may be on the PC, set up by hand. Its logon tasks (F2; D2's own command looks itself),
its Desktop shortcuts (D4, G3), its windows and their browser folder (`remove`) stay as they are, and `left` or the
failure's sentence says so (`another_copys`, `others_windows`). What a copy that is gone left behind is no one's.

No step sets a strength or a setting of a part (but D1's, in a file that is not there yet), and none touches the
game's files or MOZA Cockpit. Of the game's telemetry option only "there is a passphrase" is read, never one.
"""
import collections
import html
import json
import ntpath
import re

from . import checks as needs
from . import home, screens
from .checks import BINDINGS, DASHBOARD, FFB, GUIDE, result
from .world import DryWorld, Ran, command_words, join

SCFFB, SCDASH = "ffb/scffb.py", "dashboard/scdash.py"
GUIDE_PY, GUIDE_WINDOW = "tools/guide.py", "tools/guide_window.py"
OLD_TABLES = "guide/data/game/prev"

SDK_FILE = "ffb\\sdk\\MOZA_SDK.dll"
CONFIG = "dashboard\\data\\config.json"
NO_JOYSTICKS = b'{"joysticks": {"expected": []}}\n'
FFB_TASK, DASHBOARD_TASK = "scffb", 'the logon task "SC Dashboard" (registered'
STARTUP = "the Startup shortcut "
FFB_LINK = "Start force feedback.lnk"
FFB_RUN = ("ffb\\scffb.py", "run", "--background")

MINUTES = 3                              # for a command that is over in seconds: its own waits are shorter
KB_MINUTES, BUILD_MINUTES, CHECK_MINUTES = 60, 30, 10          # about 3, 1 and 1/2 minutes here
ANSWER_S = 30                            # for the force feedback service to give its first word
IDENTITY_TRIES, IDENTITY_S = 4, 2        # for the window to be there
NO_DIFF = 2                              # `guide.py kb diff` could not make one
GAME_RUNS, NO_IDENTITY = 3, 3            # `guide.py kb build` refused; `shortcut` wrote one without an identity

STEPS_OF = {FFB: ("F1", "F2", "F3"), DASHBOARD: ("D1", "D2", "D3", "D4"), GUIDE: ("G1", "G2", "G3"),
            BINDINGS: ("M1", "M2")}
# The needs of section 6 that matter once a part is set up; the rest (winget, Rust, ...) is for Setup's own work.
AFTERWARDS = ("windows", "powershell", "python", "zstandard", "game", "browser", "disk", "smart_app_control")

STATUS_ROW = re.compile(r"^  ([A-Z][a-z]+) +(\S.*)$", re.M)
LOG_ROW = re.compile(r"(\S.*)\\([^\\]+) \((missing|waiting|idle|read), at byte \d+\)")
NO_GAME_YET = ("idle: the game is not running", "idle (game not running);")      # status's Telemetry, and its Bridge
WROTE = re.compile(r"^Wrote (.+)$", re.M)
NOT_WRITTEN = re.compile(r"^Could not write (.+) \(", re.M)
IDENTITY = bytes.fromhex("55284C9F799F394BA8D0E1D42DE1D5F3")     # in a .lnk: the property set of the taskbar identity

# What `scffb.py status --json` answers, (state, why, the stream's own why), as a row of the table "When you feel
# nothing" in ffb/README.md: the id of its words, whether the set-up is right, and what W6 says it waits for.
FFB_ANSWERS = {
    ("idle", "", ""): ("ffb.idle", True, None),
    ("waiting", "stream", "no bridge"): ("ffb.no_bridge", False, None),
    ("waiting", "stream", "no game folder"): ("ffb.no_game_folder", False, None),
    ("waiting", "stream", "off in game"): ("ffb.off_in_game", False, "telemetry"),
    ("waiting", "stream", "refused"): ("ffb.refused", False, "telemetry"),
    ("waiting", "stream", ""): ("ffb.stream", True, None),
    ("waiting", "rig", ""): ("ffb.rig", False, None),
    ("waiting", "cockpit", ""): ("ffb.cockpit", False, "cockpit"),
    ("waiting", "base", ""): ("ffb.base", False, "cockpit"),
    ("waiting", "base mode", ""): ("ffb.base_mode", False, "cockpit"),
    ("waiting", "sdk file", ""): ("ffb.sdk_file", False, None),
    ("ready", "not seated", ""): ("ffb.seat", True, None),
    ("ready", "not pilot", ""): ("ffb.seat", True, None),
    ("ready", "not a spaceship", ""): ("ffb.seat", True, None),
    ("ready", "game not in front", ""): ("ffb.front", True, None),
    ("ready", "no fresh data", ""): ("ffb.no_data", True, None),
    ("active", "", ""): ("ffb.active", True, None),
    ("off", "settings", ""): ("ffb.off", False, None),
    ("fault", "base faults", ""): ("ffb.fault", False, None),
    ("fault", "sdk file changed", ""): ("ffb.fault_file", False, None),
}


# What closes a part's own windows, and the script a shortcut to them starts.
CLOSES = {DASHBOARD: ((SCDASH, "close"),), GUIDE: ((GUIDE_WINDOW, "close"), (GUIDE_WINDOW, "close", "--side"))}
OPENED_BY = {DASHBOARD: SCDASH, GUIDE: GUIDE_WINDOW}
OTHERS_WINDOW = 3                        # `scdash.py close`: another copy's dashboard answers
PINNED = "Microsoft\\Internet Explorer\\Quick Launch\\User Pinned\\TaskBar"       # under %APPDATA%
PROGRAMS = "Microsoft\\Windows\\Start Menu\\Programs"


# -- words ---------------------------------------------------------------------------------------

def words(text_id, **fields):
    """A text of `screens` on one line: it becomes a part of another, or a row."""
    return " ".join(screens.render(text_id, **fields).split())


def last_line(text):
    lines = [line.strip() for line in text.split("\n") if line.strip()]
    return lines[-1] if lines else ""


def read_json(text):
    """The JSON object a command printed, or None."""
    try:
        found = json.loads(text[text.index("{"):text.rindex("}") + 1])
    except ValueError:
        return None
    return found if isinstance(found, dict) else None


# -- running the repo's commands -----------------------------------------------------------------

class Stopped(Exception):
    """A step cannot go on; `result` says why."""

    def __init__(self, one):
        super().__init__(one["detail"])
        self.result = one


class Work:
    """One step (or one `undo`, or the checks) at work: the repo's commands, and the results it can come to."""

    def __init__(self, name, world, options, title=None):
        self.name, self.world, self.options = name, world, options
        self.title = title or re.sub(r" \(.*\)$", "", screens.TEXTS.get("step." + name, name))
        self.dry = is_dry(world)
        self.pythonw = join(ntpath.dirname(options["python"]), "pythonw.exe")

    def path(self, inside):
        return join(self.options["repo"], inside.replace("/", "\\"))

    def look(self, script, *rest, minutes=MINUTES):
        """What a command that only looks gives; `missing` when this copy is not there (yet)."""
        if not self.world.is_file(self.path(script)):
            return Ran(None, "", "missing")
        return self.start(self.command(script, *rest), minutes, looks=True)

    def close(self, script, *rest):
        """Run a window's `close`, from this copy or, when that is half gone already, from the one Setup runs from."""
        for folder in (self.options["repo"], self.options.get("source")):
            there = join(folder, script.replace("/", "\\")) if folder else None
            if there and self.world.is_file(there):
                return self.start([self.options["python"], "-X", "utf8", there, *rest], MINUTES)
        return Ran(None, "", "missing")

    def do(self, script, *rest, minutes=MINUTES, fine=(0,)):
        return self.do_args(self.command(script, *rest), minutes, fine)

    def do_args(self, args, minutes=MINUTES, fine=(0,)):
        """Run a command that changes something. Raises Stopped for an exit code that is not `fine`."""
        ran = self.start(args, minutes)
        if ran.code not in fine:
            raise Stopped(self.no_success(args, ran, minutes))
        return ran

    def command(self, script, *rest):
        return [self.options["python"], "-X", "utf8", self.path(script), *rest]

    def start(self, args, minutes, looks=False):
        live = self.options.get("live")
        return self.world.run(args, 60 * minutes, env={"SCDASH_LIVE": live} if live else {}, changes=not looks,
                              cwd=self.options["repo"])

    # what a step comes to

    def done(self, found=None, detail="already", **fields):
        return result(self.name, True, found, detail, **fields)

    def skipped(self, text_id, **fields):
        return self.done(None, words(text_id), skipped=True, **fields)

    def left_out(self, sentence, why, **fields):
        """Not done, because something of another's is in the way: it stays, and the sentence says how to go on."""
        return self.done(None, words(why), skipped=True, cause=sentence, why=words(why), **fields)

    def dry_run(self):
        return self.done(None, "dry run")

    def failed(self, sentence, detail, /, cause=None, **fields):
        return result(self.name, False, None, detail, sentence, cause=cause or sentence, **fields)

    def not_done(self, line, detail="", /, **fields):
        """S12 with a line of the command's, or with one of our own."""
        line = " ".join(self.world.shown(line).split())
        return self.failed("S12", detail or line, step=self.title, line=line.rstrip("."), **fields)

    def no_success(self, args, ran, minutes):
        """The sentence for a command that did not end well."""
        detail = "%s: %s" % (command_words(args), ran.why or "exit %s" % ran.code)
        program = ntpath.basename(args[0])
        if ran.why == "denied" or ran.why == "failed" and "[WinError 225]" in ran.out:       # 225: "a virus"
            return self.failed("S7", detail, file=self.world.shown(args[0]))
        if ran.why == "timeout":
            return self.not_done(words("why.timeout", minutes=minutes), detail)
        if ran.why:
            return self.not_done(words("why.no_start", program=program), detail)
        return self.not_done(last_line(ran.out) or words("why.silent", code=ran.code), detail)


def is_dry(world):
    """Whether a change would only be printed; `world` may be wrapped, as by the log."""
    while world is not None and not isinstance(world, DryWorld):
        world = vars(world).get("world")
    return world is not None


def step(name):
    """A step of `STEPS` from a function `body(work, record)`."""
    def made(body):
        def run(world, record, options):
            try:
                return body(Work(name, world, options), record)
            except Stopped as stop:
                return stop.result
        run.__name__, run.__doc__ = body.__name__, body.__doc__
        return run
    return made


# -- force feedback ------------------------------------------------------------------------------

@step("F1")
def sdk_file(work, record):
    """MOZA's SDK file is the one this repo pins. The step only looks: `sdk fetch` stays by hand."""
    if work.dry and not work.world.is_file(work.path(SCFFB)):
        return work.dry_run()                            # the copy is not made yet
    for path in (work.path(SDK_FILE), work.path(SCFFB)):
        if not work.world.is_file(path):
            return work.failed("S7", "it is not there", file=work.world.shown(path))
    ran = work.look(SCFFB, "sdk", "verify")
    if ran.code != 0:
        return work.no_success(work.command(SCFFB, "sdk", "verify"), ran, MINUTES)
    return work.done("verified", last_line(ran.out))


@step("F2")
def ffb_at_signin(work, record):
    """The logon task `scffb`, and the service running now. Its command would write over a task of that name, so
    one that is not this program's, or starts another copy of it, ends the step before anything is changed."""
    if not work.options["autostart"].get(FFB):
        return work.skipped("skip.not_chosen")
    task = task_of(work, FFB_TASK)
    if task and task.what and not SCFFB_RUN.match(task.what):
        return work.left_out("F2.foreign", "out.ffb_task", program=work.world.shown(task.program))
    other = task and another_copys(work, task.folder, SCFFB, printed=True)
    if other:
        return work.left_out("F2.other", "out.ffb_other", folder=work.world.shown(other))
    state = ffb_status(work)
    if state and task_is_ours(work, FFB_TASK, work.pythonw):
        return work.done(state["state"])
    work.do(SCFFB, "install")
    work.do_args([work.world.system32("schtasks.exe"), "/Run", "/TN", FFB_TASK])
    if work.dry:
        return work.dry_run()
    for _ in range(ANSWER_S):
        state = ffb_status(work)
        if state:
            return work.done(state["state"], "set up")
        work.world.sleep(1)
    return work.not_done(words("why.no_answer"), "no state after %d s" % ANSWER_S)


@step("F3")
def ffb_shortcut(work, record):
    """No start at sign-in: a shortcut in the Start menu that starts the service."""
    if work.options["autostart"].get(FFB):
        return work.skipped("skip.not_chosen")
    folder = home.start_menu_folder(work.world)
    link = join(folder, FFB_LINK)
    if names(work.world, link, work.options["repo"], work.pythonw):
        return work.done(link, record=with_shortcuts(record, [link]))
    try:
        work.world.make_dir(folder)
        work.world.write_shortcut(link, work.pythonw, FFB_RUN, work.options["repo"], words("F3.about"))
    except OSError as e:
        return work.not_done(words("why.not_written", file=link), type(e).__name__)
    if work.dry:
        return work.dry_run()
    if not work.world.is_file(link):
        return work.not_done(words("why.not_written", file=link))
    return work.done(link, "written", record=with_shortcuts(record, [link]))


def ffb_status(work):
    """The service's own word, a dict with a `state`; None when none runs or it cannot be read."""
    return ffb_state(work.look(SCFFB, "status", "--json"))


def ffb_state(ran):
    said = read_json(ran.out)
    return said if said and isinstance(said.get("state"), str) else None


Task = collections.namedtuple("Task", "program folder what")
SCFFB_RUN = re.compile(r'"?ffb[\\/]scffb\.py"?(?:\s|$)', re.I)


def task_of(work, name):
    """The program, the folder and the arguments of a logon task ("" for what it does not name), None when there
    is none."""
    ran = work.start([work.world.system32("schtasks.exe"), "/Query", "/TN", name, "/XML"], MINUTES, looks=True)
    if ran.code != 0:
        return None
    found = [re.search("<%s>(.*?)</%s>" % (tag, tag), ran.out, re.S)
             for tag in ("Command", "WorkingDirectory", "Arguments")]
    return Task(*(html.unescape(m.group(1)).strip() if m else "" for m in found))


def task_is_ours(work, name, program=None):
    """Whether a logon task runs from this copy, and `program` when one is given; None when there is no task."""
    task = task_of(work, name)
    if task is None:
        return None
    return same_path(task.folder, work.options["repo"]) and (program is None or same_path(task.program, program))


def same_path(said, path):
    """Whether what schtasks said is `path`, by what is sure to arrive: it prints in the console's old code page, so
    a letter outside ASCII may be another one here, and in Japanese or Chinese half of it may be a plain letter."""
    def plain(text):
        return re.sub(r"(?:[^\x20-\x7e]|\?)+", "?", text.replace("/", "\\").rstrip("\\").lower())
    return plain(said) == plain(path) or plain(said) == plain(as_printed(path))


def as_printed(path, codec="oem"):
    """A path as it arrives here from a program that prints it in the PC's old code page (`World.run` reads UTF-8)."""
    try:
        return path.encode(codec, "replace").decode("utf-8", "replace")
    except LookupError:                                  # "oem" is Windows' alone
        return path


def another_copys(work, folder, script, printed=False):
    """`folder` when another copy of this program is there, by its `script`; None when it is this copy's, or a
    folder that holds none (any more). `printed`: schtasks said it, and when its name did not arrive whole, nobody
    can look there, so it counts as another copy's."""
    if not folder or same_path(folder, work.options["repo"]) or same_place(work.world, folder, work.options["repo"]):
        return None
    unsure = printed and not re.fullmatch(r"[\x20-\x3e\x40-\x7e]+", folder)
    return folder if unsure or work.world.is_file(join(folder, script.replace("/", "\\"))) else None


def same_place(world, one, other):
    """The same folder under another name: a short one of Windows, a link, other letters."""
    try:
        return world.real_path(one).lower() == world.real_path(other).lower()
    except (OSError, ValueError):
        return False


# -- the dashboard -------------------------------------------------------------------------------

@step("D1")
def no_joystick_check(work, record):
    """Without both MOZA devices, a new `config.json` turns the launch check off. One that is there stays (R8)."""
    path = work.path(CONFIG)
    both = needs.ab6(work.world)["ok"] and needs.mtq(work.world)["ok"]
    if work.world.is_file(path):
        there = bytes_of(work.world, path)               # one that cannot be read is a person's too
        off = there == NO_JOYSTICKS
        return work.done(None, off=off, yours=not both and not off and not says_which_joysticks(there))
    if both:
        return work.skipped("skip.both_seen", off=False, yours=False)
    try:
        work.world.make_dir(ntpath.dirname(path))
        work.world.write_bytes(path, NO_JOYSTICKS, new=True)
        if work.dry:
            return work.dry_run()
        json.loads(work.world.read_bytes(path))
    except (OSError, ValueError) as e:
        return work.not_done(words("why.not_written", file=path), type(e).__name__)
    return work.done("off", "written", off=True, yours=False)


def says_which_joysticks(config):
    """Whether a person's config.json has a list of its own of the devices to expect."""
    try:
        return isinstance(json.loads(config.decode("utf-8-sig"))["joysticks"]["expected"], list)
    except (AttributeError, ValueError, KeyError, TypeError):
        return False


@step("D2")
def dashboard_at_signin(work, record):
    """The logon task `SC Dashboard`; where Windows refuses it, the command writes a Startup shortcut instead."""
    if not work.options["autostart"].get(DASHBOARD):
        return work.skipped("skip.not_chosen")
    if signin_of(dashboard_status(work)) == "task":
        return work.done("task")
    work.do(SCDASH, "install")
    if work.dry:
        return work.dry_run()
    status = dashboard_status(work)
    kind = signin_of(status)
    if not kind:
        return work.not_done(status.get("Autostart") or words("why.no_answer"), "status does not show it")
    return work.done(kind, status["Autostart"])


@step("D3")
def dashboard_service(work, record):
    """The service runs and answers."""
    address = dashboard_status(work)["address"]
    if address:
        return work.done(address)
    work.do(SCDASH, "start")
    if work.dry:
        return work.dry_run()
    status = dashboard_status(work)
    if not status["address"]:
        return work.not_done(words("why.no_answer"), status["first"])
    return work.done(status["address"], "started")


@step("D4")
def dashboard_window(work, record):
    return window(work, record, SCDASH, "SC Dashboard.lnk", "dashboard")


def dashboard_status(work):
    """`scdash.py status` as {"first": its first line, "address": where it runs or None, "Log": ..., ...}."""
    ran = work.look(SCDASH, "status")
    text = ran.out if ran.code == 0 else ""
    said = dict(reversed(STATUS_ROW.findall(text)))      # of a label that comes twice the first one counts
    said["first"] = text.split("\n")[0]
    running = re.match(r"Running: .*?(http://127\.0\.0\.1:\d+/)", said["first"])
    said["address"] = running.group(1) if running else None
    return said


def signin_of(status):
    """"task", "startup", or None when the dashboard does not start at sign-in, or its start has a fault."""
    line = status.get("Autostart", "")
    if not line.endswith(")"):                           # a fault stands behind the brackets
        return None
    return "task" if line.startswith(DASHBOARD_TASK) else "startup" if line.startswith(STARTUP) else None


# -- SC Guide ------------------------------------------------------------------------------------

@step("G1")
def guide_tables(work, record):
    """The game's own tables, read from the installed game: only with the game closed."""
    if guide_age(work) == "current":
        return work.done("current")
    if not work.dry and work.world.is_running(needs.GAME):
        return work.failed("S6", needs.GAME, cause="game_running")
    ran = work.do(GUIDE_PY, "kb", "build", minutes=KB_MINUTES, fine=(0, GAME_RUNS))
    if ran.code == GAME_RUNS and work.world.is_running(needs.GAME) is None:
        return work.not_done(last_line(ran.out))         # it could not see what runs either
    if ran.code == GAME_RUNS:
        return work.failed("S6", last_line(ran.out), cause="game_running")
    return work.dry_run() if work.dry else work.done("built", last_line(ran.out))


@step("G2")
def guide_app(work, record):
    """The guide made from the tables, with what the last patch changed: G1 keeps the tables of the build before."""
    if guide_is_whole(work):
        return work.done("current")
    if work.world.is_dir(work.path(OLD_TABLES)):
        work.do(GUIDE_PY, "kb", "diff", fine=(0, NO_DIFF))       # with no list of changes the guide is still right
    work.do(GUIDE_PY, "build", minutes=BUILD_MINUTES)
    if work.dry:
        return work.dry_run()
    ran = work.look(GUIDE_PY, "check", minutes=CHECK_MINUTES)
    if not is_current(ran):
        return work.not_done(last_line(ran.out) or words("why.no_answer"), "check, exit %s" % ran.code)
    return work.done("built", last_line(ran.out))


@step("G3")
def guide_window(work, record):
    return window(work, record, GUIDE_WINDOW, "SC Guide.lnk", "guide\\data")


def guide_age(work):
    """The game's tables against the installed game and this program: "current", "patched" (the game is
    newer), "older" (the program is), or None: there are none, or not all."""
    ran = work.look(GUIDE_PY, "status")
    if ran.code != 0 or not last_line(ran.out).startswith("Stale: ") or re.search(r"^  \S+ +missing$", ran.out, re.M):
        return None
    if last_line(ran.out) == "Stale: nothing":
        return "current"
    return "patched" if "STALE: from build " in ran.out else "older"


def guide_is_whole(work):
    return is_current(work.look(GUIDE_PY, "check", minutes=CHECK_MINUTES))


def is_current(ran):
    return ran.code == 0 and last_line(ran.out).startswith("check: app data current")


# -- the two windows and their shortcuts ---------------------------------------------------------

def window(work, record, script, link, own_folder):
    """Open a part's window, then write its shortcuts: the Start menu's, and the Desktop's when it was asked for.
    With the game running only the shortcuts are written, without the taskbar identity of the window. A Desktop
    shortcut of that name that opens another copy's window stays, and `left` says so."""
    world, options = work.world, work.options
    menu, desktop = home.start_menu_folder(world), join(home.desktop_folders(world)[0], link)
    other = options["desktop"] and another_copys(work, opens(world, desktop, script), script)
    on_desktop = options["desktop"] and not other
    left = {"left": [words("left.link_other", name=link[:-4], folder=world.shown(other))]} if other else {}
    links = [join(menu, link)] + [desktop] * bool(on_desktop)
    right = all(names(world, one, work.path(script), work.pythonw) for one in links)
    marked = right and all(has_identity(world, one) for one in links)
    may_open = needs.game_closed(world)["ok"]
    own = join(work.path(own_folder), link)              # `--desktop` writes this copy's own one too
    if marked or right and not may_open:
        there = [own] if not options["in_place"] and world.is_file(own) else []
        return work.done(links[0], window=marked, record=with_shortcuts(record, links + there), **left)

    no_window = None
    if may_open:
        try:
            work.do(script, "open")
        except Stopped as stop:                          # the shortcuts are of use without it
            no_window = stop.result
    kept = {own.lower()} if options["in_place"] and world.is_file(own) else set()
    home.note(options, **with_shortcuts(record, links + ([] if kept else [own])))      # so a cut leaves none unknown
    wrote, failure = [], None
    for where in [("--folder", menu)] + [("--desktop",)] * bool(on_desktop):
        ran, failure = write_links(work, script, where, wait=may_open and not no_window)
        wrote += [path for path in WROTE.findall(ran.out) if path.lower() not in kept]
        if failure:
            break
    if work.dry:
        return work.dry_run()
    if not failure and not world.is_file(links[0]):
        failure = work.not_done(words("why.not_written", file=links[0]))
    fields = {"window": may_open, "record": with_shortcuts(record, wrote), **left}
    if failure or no_window:
        failure = failure or no_window
        failure["fields"].update(fields)
        return failure
    return work.done(links[0], "opened" if may_open else "written, the window not opened", **fields)


def write_links(work, script, where, wait):
    """Run `shortcut` until the open window has given it its identity; (what ran, the failure or None)."""
    args = work.command(script, "shortcut", *where)
    for left in range(IDENTITY_TRIES if wait else 1, 0, -1):
        ran = work.start(args, MINUTES)
        if ran.code != NO_IDENTITY or left == 1:
            break
        work.world.sleep(IDENTITY_S)
    if ran.code in (0, NO_IDENTITY):
        return ran, None
    refused = NOT_WRITTEN.search(ran.out)
    if where == ("--desktop",) and refused and not inside(refused.group(1), work.options["repo"]):
        return ran, work.failed("S8", last_line(ran.out))
    return ran, work.no_success(args, ran, MINUTES)


def names(world, link, *paths):
    """Whether a .lnk is there and holds each of `paths`: its target, its arguments or its folder."""
    held = bytes_of(world, link)
    return held is not None and all(any(form in held.lower() for form in forms(path)) for path in paths)


def opens(world, link, script):
    """The folder of the copy of this program whose `script` a .lnk starts, None when it names none. A .lnk holds
    its arguments in UTF-16."""
    held = bytes_of(world, link) or b""
    place = re.compile(r'((?:[a-z]:|\\\\)[^":<>|?*\x00-\x1f]*?)\\' + re.escape(script.replace("/", "\\")), re.I)
    for start in (0, 1):
        found = place.search(held[start:].decode("utf-16-le", "replace").replace("/", "\\"))
        if found:
            return found.group(1)
    return None


def has_identity(world, link):
    return IDENTITY in (bytes_of(world, link) or b"")


def bytes_of(world, path):
    """What a file holds, None when it is not there or cannot be read."""
    try:
        return world.read_bytes(path)
    except OSError:
        return None


def forms(path):
    """A path as a .lnk holds it: its arguments and folder in UTF-16, its target in the PC's code page."""
    return path.encode("utf-16-le").lower(), path.encode("cp1252", "replace").lower()


def inside(path, folder):
    return (path.lower() + "\\").startswith(folder.lower().rstrip("\\") + "\\")


def with_shortcuts(record, paths):
    """The record's list of shortcuts with `paths` in it, each once."""
    kept = list(record.get("shortcuts") or [])
    for path in paths:
        if path.lower() not in [k.lower() for k in kept]:
            kept.append(path)
    return {"shortcuts": kept}


STEPS = {"F1": sdk_file, "F2": ffb_at_signin, "F3": ffb_shortcut,
         "D1": no_joystick_check, "D2": dashboard_at_signin, "D3": dashboard_service, "D4": dashboard_window,
         "G1": guide_tables, "G2": guide_app, "G3": guide_window}


# -- taking a part away --------------------------------------------------------------------------

def undo(world, record, options, part):
    """Stop a part's service and take its start at sign-in away, by the part's own `stop` and `uninstall`; the
    files and the shortcuts are `home.remove`'s. Both commands may run when there is nothing left to do."""
    work = Work("undo." + part, world, options, screens.TEXTS.get("undo." + part))
    steps_done = [one for one in record.get("steps_done") or [] if one not in STEPS_OF[part]]
    left, failure = [], None
    try:
        if part == FFB:
            work.do(SCFFB, "stop")
            if task_is_ours(work, FFB_TASK) is False:
                left.append(words("left.task_other", name=FFB_TASK))
            else:
                work.do(SCFFB, "uninstall")
        elif part == DASHBOARD:
            work.do(SCDASH, "stop")
            ran = work.do(SCDASH, "uninstall", fine=(0, 1))          # a Startup shortcut goes with it
            if ran.code == 1 and not ran.out.startswith("The task named "):
                failure = work.no_success(work.command(SCDASH, "uninstall"), ran, MINUTES)
            elif ran.code == 1:                                       # another copy's: the command leaves it alone
                left.append(words("left.task_other", name="SC Dashboard"))
    except Stopped as stop:
        failure = stop.result
    if failure:
        failure["fields"]["left"] = left
        return failure
    return work.done(None, "dry run" if work.dry else "undone", record={"steps_done": steps_done}, left=left)


def remove(world, record, options, chosen, keep_data):
    """`home.remove`, with the windows of the parts that go closed first: their browsers hold files of theirs open.
    `chosen` is its `parts`. The windows of another copy of this program stay open, and the browser folder that all
    copies share stays with them. A window that does not close is no failure here: what is in use is said then."""
    work = Work("remove", world, options)
    gone = [part for part in CLOSES if chosen is None or part in chosen]
    shared = others_windows(work) if gone else {}
    for part in gone:
        for script, *rest in [] if part in shared else CLOSES[part]:
            ran = work.close(script, *rest)
            if ran.code == OTHERS_WINDOW:
                shared[part] = None
    result = home.remove(world, record, {**options, "windows_stay": list(CLOSES) if shared else []}, chosen, keep_data)
    if shared and not keep_data and windows_at(world):
        text = words("left.windows", path=world.shown(windows_at(world)))
        result["fields"]["left"] = [text] + list(result["fields"].get("left") or [])
    return result


def windows_folder(world, record, options):
    """The browser folder of the two windows, which `remove` deletes with the data; None when there is none, or
    when it stays because another copy of this program uses it."""
    folder = windows_at(world)
    return folder if folder and not others_windows(Work("remove", world, options)) else None


def windows_at(world):
    local = world.env("LOCALAPPDATA")
    folder = join(local, "scdash") if local else None
    return folder if folder and world.is_dir(folder) else None


def others_windows(work):
    """The parts whose window another copy of this program opens too, each with that copy's folder: by the
    dashboard's logon task, and by the shortcuts on the Desktop, in the taskbar and in the Start menu."""
    world, found = work.world, {}
    task = task_of(work, "SC Dashboard")
    if task and another_copys(work, task.folder, SCDASH, printed=True):
        found[DASHBOARD] = task.folder
    roaming = world.env("APPDATA") or join(world.env("USERPROFILE") or "", "AppData\\Roaming")
    for folder in home.desktop_folders(world) + [join(roaming, one) for one in (
            PINNED, PROGRAMS, PROGRAMS + "\\Startup")]:
        try:
            names_there = world.list_dir(folder) if world.is_dir(folder) else []
        except OSError:
            continue
        for name in names_there:
            for part, script in OPENED_BY.items() if name.lower().endswith(".lnk") else ():
                other = None if part in found else another_copys(work, opens(world, join(folder, name), script), script)
                if other:
                    found[part] = other
    return found


# -- the check afterwards ------------------------------------------------------------------------

def checks(world, record, options):
    """The rows of section 7.5 for the chosen parts, in the plan's order. Nothing is changed."""
    work = Work("checks", world, options)
    chosen = {part for part in needs.PARTS if options["parts"].get(part)}
    found = needs.look(world, options["source"], None if options["in_place"] else options["repo"], options.get("live"))
    rows = [need_row(world, found[need]) for need in AFTERWARDS
            if chosen & set(needs.NEEDED_BY[need]) and (need != "smart_app_control" or not found[need]["ok"])]
    if chosen & {FFB, DASHBOARD}:
        # The dashboard works without the bridge: one the person did not want is no fault, nor is what it would read.
        declined = FFB not in chosen and record.get("bridge") in ("declined", "not-asked")
        rows.append(bridge_row(found["bridge"], declined))
        if found["bridge"]["ok"] or not declined:
            rows.append(telemetry_row(work, found["bridge"]["ok"]))
    if FFB in chosen:
        rows += [cockpit_row(work, found), ffb_row(work)]
        waits = [one["id"] for one in rows if one["id"] in ("telemetry", "cockpit") and not one["ok"]
                 and one["fields"]["known"]]
        rows[-1]["fields"]["waiting"] = rows[-1]["fields"]["waiting"] or next(iter(waits), None)
    if DASHBOARD in chosen:
        rows += dashboard_rows(work, found["bridge"]["ok"])
    if GUIDE in chosen:
        rows.append(guide_row(work))
    if BINDINGS in chosen:
        rows.append(bindings_row(work))
    return rows


def row(need, part, ok, says, detail="", **fields):
    return result(need, ok, says if ok else None, detail, label=words("label." + need), says=says, part=part, **fields)


def need_row(world, one):
    """A need of section 6 as a row: W2's two columns, or the sentence of section 9 when it has one."""
    label, says = re.split(r"\s{2,}", needs.row(world, one).strip(), maxsplit=1)
    says = " ".join(says.split())
    fields = one["fields"]
    if one["sentence"] in ("S1", "S4"):
        says = words(one["sentence"], **{name: fields[name] for name in screens.fields_of(one["sentence"])})
    return {**one, "fields": {**fields, "label": label, "says": says, "part": "all"}}


def bridge_row(one, declined=False):
    text_id = "check.bridge" + ("" if one["ok"] else ".fault" if one["fields"]["fault"] else
                                ".declined" if declined else ".no")
    return row("bridge", "bridge", one["ok"], words(text_id), one["detail"])


def telemetry_row(work, built):
    """The game's telemetry option, by the bridge's `facts`: it is on when the game's profile holds a passphrase."""
    live, found = work.options.get("live"), None
    if built and live:
        ran = work.start([work.path("scsdk/bin/scbridge.exe"), "facts", "--live", live], MINUTES, looks=True)
        there = (read_json(ran.out) or {}).get("passphrase") if ran.code == 0 else None
        found = there.get("found") if isinstance(there, dict) else None
    if not isinstance(found, bool):
        text_id = "check.telemetry." + ("unread" if built else "unknown")
        return row("telemetry", "bridge", False, words(text_id), "not known", known=False)
    says = words("check.telemetry") if found else words("W5.telemetry", mark=" ").split("] ", 1)[1]
    return row("telemetry", "bridge", found, says, "found" if found else "not found", known=True)


def cockpit_row(work, found):
    """MOZA Cockpit's settings of the base, by `probe`, which reads them once and needs the game closed."""
    def said(ok, text, detail="", known=True):
        return row("cockpit", FFB, ok, text, detail, known=known)

    if not found["game_closed"]["ok"]:
        return said(False, words("check.cockpit.later"), needs.GAME, known=False)
    if not found["cockpit"]["ok"]:
        return said(False, words("check.cockpit.closed"), needs.COCKPIT)
    ran = work.look(SCFFB, "probe")
    base = (read_json(ran.out) or {}).get("sdk")
    info = base.get("info") if isinstance(base, dict) else None
    if not isinstance(info, dict):
        return said(False, words("check.cockpit.no_base"), "probe, exit %s" % (ran.why or ran.code))
    spring = info.get("spring")
    good = {"mode": info.get("mode") in ("integrated", "telemetry"),
            "work_mode": info.get("work_mode") == "force_feedback",
            "ffb_on": info.get("ffb_on") is True, "spring": isinstance(spring, (int, float)) and spring > 0}
    wrong = [name for name, ok in good.items() if not ok]
    unread = [name for name in wrong if info.get(name) is None]
    says = [words("check.cockpit." + name) for name in wrong if name not in unread]
    says += [words("check.cockpit.unread")] * bool(unread)
    return said(not wrong, "; ".join(says) or words("check.cockpit"),
                ", ".join("%s %s" % (name, info.get(name)) for name in good))


def ffb_row(work):
    """The service's own answer as one row of its guide's table."""
    ran = work.look(SCFFB, "status", "--json")
    state = ffb_state(ran)
    if state is None and (ran.code != 0 or "no service is running" not in ran.out):
        said = last_line(ran.out) or ran.why or "nothing"
        return row("ffb", FFB, False, words("ffb.unknown", words=said), said, waiting=None)
    if state is None:
        by_hand = not work.options["autostart"].get(FFB)
        return row("ffb", FFB, False, words("ffb.none.by_hand" if by_hand else "ffb.none"), "none runs", waiting=None)
    text = {name: value if isinstance(value, str) else "" for name, value in state.items()}
    sources = state.get("sources") if isinstance(state.get("sources"), dict) else {}
    third = sources.get("stream_why") if isinstance(sources.get("stream_why"), str) else ""
    answer = (text["state"], text.get("why", ""), third if text.get("why") == "stream" else "")
    said = ", ".join(word for word in answer if word)
    text_id, right, waiting = FFB_ANSWERS.get(answer, ("ffb.unknown", False, None))
    if text_id == "ffb.off" and state.get("settings") == "invalid":        # nobody switched it off
        text_id = "ffb.off_unread"
    if text_id == "ffb.unknown" and answer[:2] == ("waiting", "stream"):
        return row("ffb", FFB, False, words("ffb.stream.other", why=third), said, waiting=None)
    fields = {"words": said} if text_id == "ffb.unknown" else {}
    return row("ffb", FFB, right, words(text_id, **fields), said, waiting=waiting)


def dashboard_rows(work, built):
    """Whether it runs, and the lines of its `status` a person may need, in words for one who never saw it: the
    line itself is the row's detail. What only the bridge reads has no row where none is `built`."""
    status = dashboard_status(work)
    address, asked, kind = status["address"], work.options["autostart"].get(DASHBOARD), signin_of(status)
    says = words("check.dashboard", address=address) if address else words("check.dashboard.no")
    rows = [row("dashboard", DASHBOARD, address, says, status["first"], address=address)]
    signin = words("check.dashboard." + ("signin" if kind else "no_signin" if asked else "by_hand"))
    for name, line, says in (("log", status.get("Log"), log_words(status.get("Log"))),
                             ("signin", status.get("Autostart", signin), signin),
                             ("telemetry", status.get("Telemetry") if built else None, None),
                             ("bridge", status.get("Bridge") if built else None, None)):
        if line:
            says = says or (words("check.dashboard.waiting") if line.startswith(NO_GAME_YET) else line)
            rows.append(row("dashboard_" + name, DASHBOARD, name != "signin" or kind or not asked, says, line))
    return rows


def log_words(line):
    """The game's log as the dashboard follows it: which one, or that the game has not written it yet. None for a
    line in another form, which is then shown as it is."""
    found = LOG_ROW.fullmatch(line or "")
    if not found:
        return None
    folder, name, state = found.groups()
    if state in ("missing", "waiting"):
        return words("check.dashboard.waiting")
    return words("check.dashboard.log", file=screens.short_path(folder, 20) + "\\" + name)


def guide_row(work):
    """Whole, by `check`; and still the installed game's, which only `status` can tell."""
    age, whole = guide_age(work), guide_is_whole(work)
    text_id = {"patched": "check.guide.old", "older": "check.guide.newer"}.get(age, "check.guide.no")
    if age == "current" and whole:
        text_id = "check.guide"
    return row("guide", GUIDE, text_id == "check.guide", words(text_id), "tables %s, app data %s"
               % (age or "missing", "current" if whole else "not current"))


def bindings_row(work):
    """What the game holds, by `validate_actionmaps.py` once the game has saved a profile; else the copy."""
    world, live = work.world, work.options.get("live")
    path = join(live, *needs.IN_THE_GAME, "MOZA.xml") if live else None
    there, ours = path and bytes_of(world, path), bytes_of(world, work.path("MOZA.xml"))
    copy = ("missing" if not path or not world.is_file(path) else
            "same" if there is not None and there == ours else "changed")
    saved = bool(live) and world.is_file(join(live, "user\\client\\0\\Profiles\\default\\actionmaps.xml"))
    held = saved and work.look("tools/validate_actionmaps.py").code == 0
    says = words("check.profile" if held else "check.profile.no" if copy == "same" else "check.profile." + copy)
    return row("bindings", BINDINGS, held, says, "the copy: %s; the game's saved profile: %s"
               % (copy, "holds it" if held else "does not hold it" if saved else "none"), copy=copy)

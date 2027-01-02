"""Paths and defaults.

The repo sits in the game's own folder, at LIVE\\user\\client\\0\\controls\\mappings, so LIVE is
found from this file's location: four folders above the repo root (the same rule as
tools/gamedata.py). A clone outside a game install (the repo's tools are also used from a Mac)
has no LIVE there; set the environment variable SCDASH_LIVE, or pass --live, to point at one.
"""
import os
import stat
from pathlib import Path

from . import theme as _theme
from .terminal import DEFAULT_NOTE as _TERMINAL_NOTE

PACKAGE_DIR = Path(__file__).resolve().parent          # dashboard/scdash
DASHBOARD_DIR = PACKAGE_DIR.parent                     # dashboard
REPO_ROOT = DASHBOARD_DIR.parent                       # the mappings folder
DATA_DIR = DASHBOARD_DIR / "data"                      # git-ignored: the only place private data goes
REFERENCE_DIR = DASHBOARD_DIR / "reference"            # generic game data, committed
LOCATIONS_FILE = REFERENCE_DIR / "locations.json"
SESSIONS_DIR = DATA_DIR / "sessions"                   # session summaries (written from stage 2 on)
UNMAPPED_FILE = DATA_DIR / "unmapped.json"             # location codes and contracts with no known entry

LIVE_ENV = "SCDASH_LIVE"

# Reading the log.
POLL_SECONDS = 1.0            # the service polls once a second
READ_PIECE = 1 << 20          # read at most 1 MB at a time, so a flood cannot grow memory
HEAD_BYTES = 4096             # enough to hold the log's first line (about 100 bytes in practice)
MAX_LINE = 64 * 1024          # a longer line is cut to this; the longest seen in 2026-11 was 1,181 bytes

# State sizes (bounded everything).
FEED_LEN = 50
MAX_CONTRACTS = 30
MAX_OBJECTIVES = 20
MAX_PLACES = 100
MAX_TRADES = 200
MAX_LIST = 100                # refinery notices, blueprints, screenshots, deaths, jumps

# Preflight (root AGENTS.md §1): the devices that must be in the game's `Connected joystick<n>`
# lines, in the order the game usually lists them (the game numbers them from 0, so joystick0 is
# the game's js1). Matched on the device name (case-insensitive) or on the first part of its GUID
# (USB product and vendor id), either is enough. Since T207 a setting, `joysticks.expected`
# (`joysticks_setting` below); this pair, the user's MOZA rig, is its default, and an empty list
# turns the check off.
EXPECTED_JOYSTICKS = (
    {"label": "AB6", "name": "MOZA AB6 FFB Base", "guid_prefix": "1002346E"},
    {"label": "MTQ", "name": "MOZA MTQ Throttle Panel", "guid_prefix": "1101346E"},
)
JOYSTICKS_MAX = 8                 # entries in joysticks.expected (the game binds js1 to js8)
JOYSTICK_LABEL_CHARS = 24         # a label stands in the page's texts ("AB6 not connected")
JOYSTICK_NAME_CHARS = 128         # a device name as the log gives it (the longest seen: 33)
JOYSTICK_GUID_DIGITS = 8          # the GUID's first part, before its first dash

PORT = 47826                  # the live service
REPLAY_PORT = 47827           # `replay`, so it never meets the live instance

# ---------------------------------------------------------------------------- the service
# Local settings live in data/config.json (git-ignored); dashboard/config.example.json documents
# every key. A key missing from the file takes its default here; a key with the wrong type is
# ignored with a note in the service log. Keys starting with "_" are comments.

CONFIG_NAME = "config.json"
EXAMPLE_CONFIG = DASHBOARD_DIR / "config.example.json"
WEB_DIR = DASHBOARD_DIR / "web"
PAGES_DIR = REPO_ROOT / "docs"         # the pages that stand alone, made by tools/pages.py (server.PAGES)

DEFAULTS = {
    "port": PORT,                       # 127.0.0.1:<port>
    "live": None,                       # the game's LIVE folder; None: SCDASH_LIVE, else the repo's place (live_folder)
    "game_process": "StarCitizen.exe",  # the program whose presence means "the game is running"
    "poll_seconds": POLL_SECONDS,       # log poll while the game runs
    "process_check_seconds": 10.0,      # how often to look for the game process
    "state_save_seconds": 10.0,         # data/state.json at most this often, and only on change
    "push_min_seconds": 0.5,            # at most two state sends a second to each page
    "keepalive_seconds": 15.0,          # a keepalive event on each event stream after this long with nothing sent
    "retry_ms": 3000,                   # how soon a page reconnects after losing the stream
    "max_pages": 4,                     # event streams at once (a browser allows 6 connections)
    "log_max_bytes": 1_000_000,         # data/service.log, rotated at this size
    "log_backups": 1,                   # rotated copies kept (service.log.1)
    "sessions_keep": 500,               # session summaries kept in data/sessions/
    # The game's own telemetry stream (stage 6b-B): read when the game has
    # started it and its log announced it (the user's launcher variable); false leaves
    # the stream alone whatever the game does. The port comes from the game's log, never from here.
    # CIG's bridge reads it (plan T1009; since stage S7, Dec 19, 2026, the one reader there is).
    # `capture` has the bridge record the stream, read through telemetry_capture(). Stage B1:
    # `texts`, whether the model carries the texts the game sent (a place, a jurisdiction, a quantum
    # destination, a contract's title, giver and objective; shown on the page only, never
    # stored, logged or sent: R-B3); on by the user's answer to plan Q1 (Dec 18). telemetry_texts().
    "telemetry": {"enabled": True, "capture": False, "texts": True},
    # Stage M2: the rig's own buttons, read only, while the game runs, for
    # the operator mode; since stage H1 read as USB HID devices (scdash/riginput.py),
    # built and measured at 0.18 to 0.25 % of one core (by the PC's load, game closed). Off: switching it on waits for stage H2 and is
    # the user's (approved 2026-12-02, once H1 and H2 are reviewed and on main, then a flight).
    # Judged alone by `rig_input_setting`.
    "rig_input": {"enabled": False},
    # The Claude terminal panel (stage 4b-B; dashboard/STATE.md, "The terminal"). Read once, when the
    # service starts, but for `enabled`, which since stage S4 is also looked at while the service runs
    # (`terminal_switch`, Service._take_terminal) and written by the settings pop-up. Off by default.
    "terminal": {"enabled": False, "program": None, "arguments": [], "brief": "prompts/SCBOT-DASHBOARD.md",
                 "brief_note": _TERMINAL_NOTE, "autostart": True, "linger_seconds": 60,
                 "priority": "below_normal", "scrollback": 5000, "replay_kb": 256, "caution": True,
                 "non_ascii_keys": "utf8"},
    # `open` (stage 4): the browser that shows the window (None: Edge, then Chrome) and the
    # window's own profile folder (None: %LOCALAPPDATA%\scdash\browser). The service follows the
    # game with it: `with_game` "off" (the code's default: hundreds of tests start a stand-in game),
    # "side" (open it when the game starts, only on a display besides the main one that has the
    # side monitor's size) or "always" (also on the main screen); the window it opened itself is
    # asked to close `close_after_game_minutes` after the game exits (0: never).
    "window": {"browser": None, "profile": None, "with_game": "off", "close_after_game_minutes": 5.0},
    # The color the page takes its colors from: red, green, blue as MOZA
    # Cockpit writes an LED color. Checked by theme.parse_base and stored as "r,g,b". The look:
    # "dark", "light", or "system", which each browser resolves.
    # Unlike the other settings both are also looked at while the service runs (Service._refresh_theme).
    "theme": {"base": "0,0,255", "appearance": "dark"},
    # T207: the Preflight check's devices (`EXPECTED_JOYSTICKS` is the default; an empty list turns
    # the check off). Read when the service starts; judged alone by `joysticks_setting`.
    "joysticks": {"expected": [dict(w) for w in EXPECTED_JOYSTICKS]},
}

# Settings that take one of a few words. Anything else takes the default, with a note.
CHOICES = {
    "window.with_game": ("off", "side", "always"),
    "theme.appearance": _theme.APPEARANCES,
    "terminal.priority": ("below_normal", "normal"),
    "terminal.non_ascii_keys": ("utf8", "key_records"),
}

# The page's layout (stage S2): "auto" (the default: the
# layout follows the shape of its window), "landscape" or "portrait" (that layout whatever the
# window's shape, drawn smaller and whole in a window of the other shape). Like the theme it is
# looked at while the service runs (Service._refresh_theme), and every open page follows it.
ORIENTATIONS = ("auto", "landscape", "portrait")
# Plan DX §5.7: page.controls, "hide" (the default since 2026-12-12, the user's choice; DECISIONS ST-11)
# or "show": the controls block on each activity view drawn or not. Judged in the same group, read live
# the same way, sent as service.page.controls; a wrong word takes the default with a note and leaves the
# layout as the file has it.
CONTROLS = ("show", "hide")
DEFAULTS["page"] = {"orientation": "auto", "controls": "hide"}
CHOICES["page.orientation"] = ORIENTATIONS
CHOICES["page.controls"] = CONTROLS

# Stage L1: the window the service opened closes when the RSI Launcher
# exits. `close_with_launcher` true or false (false, the code's default, looks for no launcher at
# all; a value that is not true or false is false, with a note); `launcher_process` the program
# whose processes mean "the launcher runs", a bare file name, looked for by name in the game
# check's own snapshot of the process list (never opened). The tests' fence on that name is
# `service.fenced_launcher_name`.
LAUNCHER_PROCESS = "RSI Launcher.exe"
LAUNCHER_NAME_MAX = 64
DEFAULTS["window"]["close_with_launcher"] = False
DEFAULTS["window"]["launcher_process"] = LAUNCHER_PROCESS


def bare_file_name(value):
    """(ok, value): a program's file name alone, as the process list shows it ("RSI Launcher.exe"):
    a text of 1 to LAUNCHER_NAME_MAX characters, with no folder, drive or stream part (no \\ / :),
    no control character, not starting or ending with a space, not "." or ".."."""
    ok = (isinstance(value, str) and 0 < len(value) <= LAUNCHER_NAME_MAX and value == value.strip()
          and value not in (".", "..") and not any(c in value for c in "\\/:") and all(ord(c) >= 32 for c in value))
    return ok, value


# T1243 (DECISIONS WN-11, the user's word of Dec 29, 2026: "Come back by itself"): while the game runs, a
# dashboard window that was minimized is shown again after about 5 s, without the focus
# (window.WindowWatch). True, the code's default, or false: then it is only said, in the log and in the
# session's recording, that it was minimized or covered, and by which program. A value that is not true
# or false is true, with a note.
DEFAULTS["window"]["restore_during_game"] = True

# Stage LW: after a game quit read live in the log, the service asks the
# RSI Launcher's main window to close, once, when it is the foreground window (window.LauncherWatch,
# winutil.close_launcher_window). True or false; false, the code's default, posts nothing (the watch
# still writes what it saw at a quit); a value that is not true or false is false, with a note. It
# shares window.launcher_process with stage L1. The lead turns it on in the live config after review.
DEFAULTS["window"]["close_launcher_after_quit"] = False

# The session recorder (scdash/recorder.py; the design is T220's, its §6): for every run of the game, the
# rig's presses, what the page was sent, the game's readings and the service's own marks, in one file under
# data/record/. Off in the code, so a clone of the public repo and every test instance record nothing
# unless told to; on in the user's own config.json, their choice (2026-12-03, as rig_input). Judged alone
# by `record_setting`, failing closed.
DEFAULTS["record"] = {"enabled": False}

# The frame capture (T619 stage F3; scdash/framecap.py, scdash/frames.py): while the game runs, its frames
# one row a second into data/frames/, and at the game's quit a reading per place. One switch for all of
# it (the user's words of 2026-12-11). Off in the code, so a clone of the public repo, a replay and every
# test instance capture nothing; on in the user's own config.json. Judged alone by `frames_setting`,
# failing closed, as `record`.
DEFAULTS["frames"] = {"enabled": False}

# The trade desk (plan T943 stage TD2; scdash/tradedesk.py): on the user's press on Cargo the service starts
# the trade reader, tools/trade.py, which goes online for its prices and CargoDeck's route finder. Off in the
# code, so a clone of the public repo, a replay and every test instance start nothing; on in the user's own
# config.json, their choice (Dec 17, the plan's Q2). Judged alone by `trade_setting`, failing closed as
# `frames`; read live (the settings pop-up's `trade.enabled`).
DEFAULTS["trade"] = {"enabled": True}            # on by default (the user, Dec 17)

# The alerts from the game's stream (stage EA, plan T1049 5.4; `alerts.stream_alerts`): low oxygen, health,
# food, water or fuel, a body too cold or too hot, radiation, intoxication, an incoming missile. On by default;
# read once, when the service starts; judged alone by `alerts_setting`, failing closed. The log's own alerts
# have no switch.
DEFAULTS["alerts"] = {"stream": True}

# The stats panel (T658 stage S1; scdash/sysstats.py): the PC's load, temperatures, power and memory and
# the game's frame rate, sampled once a second while a dashboard page is open, beside the Events feed.
# Off in the code and in config.example.json, so a clone of the public repo, a replay and every test
# instance sample nothing; on in the user's own config.json. `limits` are the numbers at which a value
# turns amber (`warn`) and red (`bad`): the recommended ones are these, the plan's (T658 PLAN.md,
# *Levels*); the settings pop-up changes them and puts them back to these (`stats.limits`, stage S5).
# `fps` is low-is-bad (amber under 45, red under 30); the rest are high-is-bad, in percent but for
# `gpu_temp` (degrees C); `gpu_temp` null is read from the card itself (10 under its "GPU max"
# threshold, and that threshold), 83 / 93 when the card gives none. Every limit is read through
# `stats_limits`, which `stats_setting` calls. No CPU temperature: the user's answer of 2026-12-12 to the
# plan's Q1. Judged alone by `stats_setting`, failing closed as `frames`. The last three (plan T1009 stage
# B6a) judge the game's own server numbers: `server_fps` (the server's frame rate) low is bad, `ping` in ms
# and `loss` (packets lost, percent) high is bad. They are shown and judged only in a live instance, where
# the game's stream brings those numbers.
STATS_LOW_IS_BAD = ("fps", "server_fps")
DEFAULTS["stats"] = {"enabled": False,
                     "limits": {"fps": {"warn": 45, "bad": 30},
                                "gpu_temp": None,
                                "gpu_power_pct": {"warn": 95, "bad": 100},
                                "vram_pct": {"warn": 90, "bad": 97},
                                "cpu_load": {"warn": 85, "bad": 95},
                                "mem_pct": {"warn": 85, "bad": 95},
                                "server_fps": {"warn": 10, "bad": 5},
                                "ping": {"warn": 150, "bad": 300},
                                "loss": {"warn": 2, "bad": 10}}}
# The limits' rows (T658 stage S5, plan section 9): each pair's name, its label and unit as the settings
# pop-up shows them, and the whole numbers it may hold, both ends included, in the pop-up's order (the
# service's `service.stats.limits`). The one table of them; the recommended numbers stay in DEFAULTS above
# (and `gpu_temp`'s with the card, `sysstats.limit_pair`). A pair is judged by `stats_pair_fault`.
STATS_LIMIT_ROWS = (("fps", "Frame rate", "fps", 1, 1000),
                    ("gpu_temp", "GPU temperature", "\u00b0C", 30, 120),
                    ("gpu_power_pct", "GPU power", "% of limit", 10, 110),
                    ("vram_pct", "GPU memory", "%", 1, 100),
                    ("cpu_load", "CPU load", "%", 1, 100),
                    ("mem_pct", "Memory", "%", 1, 100))
# Three more rows, in the same form and after those (plan T1009 stage B6a): the game's server numbers. The
# service adds them to `service.stats.limits`, and takes them at the settings endpoint, only in a live
# instance (`Service._st_rows`).
STATS_SERVER_ROWS = (("server_fps", "Server frame rate", "fps", 1, 1000),
                     ("ping", "Ping", "ms", 1, 9999),
                     ("loss", "Packet loss", "%", 1, 100))
_STATS_ROWS = {row[0]: row for row in STATS_LIMIT_ROWS + STATS_SERVER_ROWS}

# Every number's allowed range, both ends included. A value outside it is a mistake in the file:
# it takes the default, with a note in the log. (A tiny poll would spin the loop; a zero log size
# or zero backups would stop the log from ever rotating.)
BOUNDS = {
    "port": (1024, 65535),
    "poll_seconds": (0.25, 10.0),
    "process_check_seconds": (2.0, 300.0),
    "state_save_seconds": (2.0, 3600.0),
    "push_min_seconds": (0.1, 10.0),
    "keepalive_seconds": (2.0, 120.0),
    "retry_ms": (500, 60000),
    "max_pages": (1, 5),
    "log_max_bytes": (50_000, 50_000_000),
    "log_backups": (1, 10),
    "sessions_keep": (10, 100_000),
    "window.close_after_game_minutes": (0.0, 240.0),
    "terminal.linger_seconds": (10, 3600),
    "terminal.scrollback": (500, 20000),
    "terminal.replay_kb": (16, 2048),
}

# Not settings: internal bounds.
MAX_BODY = 64 * 1024                 # largest request body the server reads
MAX_CONNECTIONS = 16                 # requests being served at once, event streams included
REQUEST_TIMEOUT = 5.0                # seconds a request's head (and body) may take to arrive, in all
FIRST_BYTE_TIMEOUT = 1.0             # seconds a new connection has to send its first byte
MAX_HEAD = 16 * 1024                 # a request head (request line and headers), in all
MAX_HEADER_LINES = 40                # header lines in one request head
MAX_WAITING = 64                     # connections whose head is still arriving; over it the oldest goes
READ_BUDGET = 16 << 20               # bytes read per loop turn while catching up on a big log
MAX_UNMAPPED = 2000                  # codes kept in data/unmapped.json
RUN_JSON_RETRY_SECONDS = 2.0         # between tries at an unwritable run.json
RUN_JSON_GIVE_UP_SECONDS = 20.0      # then the instance stops (exit 3): nothing could find or stop it
SERVER_CHECK_SECONDS = 10.0          # the main loop looks at the server's thread at least this often

# Stage 3 in the service: the plan, the board, what the user changes on the page.
PLAN_NAME = "plan.json"              # data/plan.json, written by tools/guide.py build, only read here
PLACES_NAME = "places.json"          # data/places.json: what places the numbers of 5.0's quantum targets are (T1109)
PLACES_SAVE_SECONDS = 30.0           # it is saved at most this often, and only when a name was learned
PLAN_CHECK_SECONDS = 1.0             # plan.json is looked at on a loop turn at most this often (one stat)
MAX_UNMAPPED_CONTRACTS = 500         # contracts kept in data/unmapped.json (each up to ~1 KB)
CATCH_UP_PUBLISH_SECONDS = 2.0       # while catching up on a large log, a half-read state goes out at most this often
CHANGE_LOCK_SECONDS = 5.0            # a change from the page waits this long for the main loop, then 503
MAX_USER_OPS = 100                   # changes kept to merge into a state.json that could not be read yet
ERROR_FULL_AGAIN_SECONDS = 3600.0    # a repeating error is logged in full again at most this often
MAX_ERROR_KINDS = 50                 # distinct errors remembered for that
MAX_PROBLEM_SETS = 100               # distinct sets of board problems logged, once each
MAX_USER_EXTRA_KEYS = 32             # keys of the user block beside timers and view, kept for later stages
MAX_USER_EXTRA_BYTES = 16 * 1024     # those keys together, as JSON
MAX_USER_EXTRA_DEPTH = 16            # how deep one of them may nest
MAX_DATA_FILE_BYTES = 32 << 20       # state.json or unmapped.json larger than this is moved aside, not read
SHUTDOWN_LOCK_SECONDS = 30.0         # the last save waits this long for a change in flight
SHUTDOWN_SAVE_SECONDS = 30.0         # ... and this long for its write (and one in flight) to end
MAX_DAMAGED_COPIES = 5               # state.damaged.json and state.damaged-2..5.json (the same for unmapped)
MAX_RIG_IMAGES = 64                  # images served from web/rig/ (the cards make about ten)
MAX_RIG_FILE_BYTES = 1 << 20         # each file served from web/rig/ (2026-11-28: the images 5 to 15 KB, rig.json 89 KB)
# The actions list's start-up step (scdash/actions.py): the builder
# is given this time limit (--time-limit) and ends itself when it is up (exit 17); the step waits
# for it that long and the grace more, then stops waiting. The service ends no process.
ACTIONS_BUILD_SECONDS = 30.0
ACTIONS_WAIT_GRACE_SECONDS = 5.0
MAX_CONFIG_BYTES = 1 << 20           # a larger config.json is not read: the defaults at the start, the theme kept live


def config_signature(path):
    """One stat of config.json: (size, st_mtime_ns), "missing" when there is no file, or None when
    the stat failed for another reason or the name is not a plain file (a folder in its place).
    The service's live look compares it with the signature it recorded (Service._refresh_theme)."""
    try:
        st = os.stat(path)
    except FileNotFoundError:
        return "missing"
    except (OSError, ValueError):
        return None
    if not stat.S_ISREG(st.st_mode):
        return None
    return (st.st_size, st.st_mtime_ns)


def read_config(path, doubled=None):
    """The one reader of config.json, used at the start (`load_settings`) and by the service's
    live look (`Service._refresh_theme`), so one file never means two things. Returns
    (kind, value), and never raises:

    - ("object", dict): the file is a JSON object;
    - ("missing", None): there is no file;
    - ("unreadable", why): it could not be opened now (held without sharing, a folder in its
      place): a look tries again later;
    - ("damaged", why): over MAX_CONFIG_BYTES, not UTF-8, not JSON, nested deeper than json
      reads, or not an object.

    At most MAX_CONFIG_BYTES and one byte are read, from a binary handle; the text is decoded as
    utf-8-sig (Windows PowerShell 5.1 saves with a byte-order mark, which gave every setting its
    default before), and parsed with ValueError and RecursionError caught (a file nested 100,000
    deep raised out of load_settings).

    `doubled` (settings stage S3): a list, when given,
    gets every key written twice in one object of the file, anywhere in it, once per repeat, in the
    order the parser meets them (an inner object before the one around it). JSON keeps the last
    of the two, so the settings pop-up's write, which writes the whole file again, would lose the
    first: the endpoint refuses such a file. Without the list the file is parsed as before and
    nothing else changes: the value returned is the same either way."""
    import json
    try:
        with open(path, "rb") as f:
            data = f.read(MAX_CONFIG_BYTES + 1)
    except FileNotFoundError:
        return "missing", None
    except (OSError, ValueError) as e:
        return "unreadable", "could not be opened (%s)" % e.__class__.__name__
    if len(data) > MAX_CONFIG_BYTES:
        return "damaged", "larger than %d KB" % (MAX_CONFIG_BYTES // 1024)
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return "damaged", "not UTF-8"
    hook = None
    if doubled is not None:
        def hook(pairs):                               # json's own object, the last of a key written twice kept
            obj = {}
            for k, v in pairs:
                if k in obj:
                    doubled.append(k)
                obj[k] = v
            return obj
    try:
        obj = json.loads(text, object_pairs_hook=hook)
    except RecursionError:
        return "damaged", "nested too deep"
    except ValueError:
        return "damaged", "not JSON"
    if not isinstance(obj, dict):
        return "damaged", "not a JSON object"
    return "object", obj


def theme_setting(obj, flag_base=None):
    """What a config.json object (read by `read_config`) says the theme is, judged by the rules
    `load_settings` uses: (theme, given, notes). `theme` is {"base": canonical "r,g,b",
    "appearance": word}, each key judged alone (a refused one takes its default); `given` is True
    when the file holds an accepted theme.base; `notes` are load_settings' notes for what was
    refused (a `theme` that is not an object, or one of its keys), else []. An absent `theme` or
    key is the default.

    `flag_base` is the --base flag's canonical "r,g,b", when the run has one: the file's
    theme.base is then not read (dropped before it is judged, so it is not noted either), the
    base is the flag's, and a refused `theme` says so (the review T049's F7: it named 0,0,255)."""
    default = dict(DEFAULTS["theme"])
    if flag_base is not None:
        default["base"] = flag_base
    if "theme" not in obj:
        return default, False, []
    th = obj["theme"]
    if flag_base is not None and isinstance(th, dict):
        th = {k: v for k, v in th.items() if k != "base"}
    notes = []
    ok, val = _check("theme", default, th, notes)
    if not ok:
        return default, False, ["setting %r has the wrong type or is out of range; using %r" % ("theme", default)]
    given = flag_base is None and "base" in th and _theme.parse_base(th["base"]) is not None
    return val, given, notes


def page_setting(obj):
    """What a config.json object says the page's layout is, by load_settings' rules: (page, given,
    notes). `page` is {"orientation": word, "controls": word} (plan DX §5.7); `given` is True when
    the file holds an accepted page.orientation (only that: `controls` does not count); `notes` say
    what was refused (a `page` that is not an object, a word that is not one of ORIENTATIONS or
    CONTROLS, a key `page` does not have), and a refused word leaves the other as the file has it. An
    absent `page` or key is the default.
    Judged alone: nothing in it touches the theme, and nothing in the theme touches it."""
    default = dict(DEFAULTS["page"])
    if "page" not in obj:
        return default, False, []
    notes = []
    ok, val = _check("page", default, obj["page"], notes)
    if not ok:
        return default, False, [_refused("page")]
    given = isinstance(obj["page"], dict) and obj["page"].get("orientation", None) in ORIENTATIONS
    return val, given, notes


# Stage S4: the terminal's switch, judged while the service
# runs by the start's rule, and failing closed as the telemetry switch does.
TERMINAL_NOT_AN_OBJECT = "setting 'terminal' is not an object; the terminal is off"
TERMINAL_NOT_A_SWITCH = "setting 'terminal.enabled' must be true or false; the terminal is off"


def terminal_switch(obj):
    """What a config.json object (read by `read_config`) says the terminal's switch is: (on, from,
    refused). `from` is "config.json" when the file holds `true` or `false` in `terminal.enabled`,
    "default" when it holds no `terminal` or no such key (off), and "refused" when it holds a value
    the switch cannot use (a `terminal` that is not an object, an `enabled` of "true", 1, null...):
    then the terminal is off and `refused` is a few fixed words that name no value from the file
    (for the log and `status`); otherwise it is None. Only `true` is on."""
    if not isinstance(obj, dict) or "terminal" not in obj:
        return False, "default", None
    block = obj["terminal"]
    if not isinstance(block, dict):
        return False, "refused", TERMINAL_NOT_AN_OBJECT
    if "enabled" not in block:
        return False, "default", None
    value = block["enabled"]
    if value is True or value is False:
        return value, "config.json", None
    return False, "refused", TERMINAL_NOT_A_SWITCH


# Stage 4b-B: the terminal's settings that are not a plain number, word or switch (dashboard/STATE.md,
# "The terminal"): (ok, value) for each.
TERMINAL_ARGUMENTS_MAX, TERMINAL_ARGUMENT_CHARS, TERMINAL_NOTE_CHARS = 16, 200, 600
TERMINAL_RULES = {
    "terminal.arguments": lambda v: (isinstance(v, list) and len(v) <= TERMINAL_ARGUMENTS_MAX and all(
        isinstance(a, str) and len(a) <= TERMINAL_ARGUMENT_CHARS for a in v), list(v) if isinstance(v, list) else None),
    "terminal.brief": lambda v: (v is None or (isinstance(v, str) and bool(v.strip())), v),
    "terminal.brief_note": lambda v: (isinstance(v, str) and len(v) <= TERMINAL_NOTE_CHARS, v),
}


# Stage 6b-B: the telemetry switch fails closed. The user's decision (2026-11-29, the review T077's C):
# a `telemetry` value that is present but cannot be used, or a config.json that cannot be read or is
# damaged at the start, means the stream is left alone. Every other setting takes its default then;
# for this one the default (on) would read a stream the file may have meant to switch off.
def telemetry_setting(kind, raw):
    """The `telemetry` block from what `read_config` gave (`kind`, `raw`): {"enabled": bool}, and
    "refused" (a few fixed words on why it is off) when the file's value could not be used. Off,
    with "refused", for: a file that could not be read or is damaged; a `telemetry` that is not an
    object; a key in it other than TELEMETRY_KEYS (a misspelling such as "Enabled" or "enable";
    keys starting with "_" are comments); an `enabled` that is not true or false ("false", 0,
    null); a `capture` or a `texts` (stage B1) that is not true or false. No `telemetry`, or one
    with no `enabled` key, is the default (on). `capture` and `texts` are in the block only when
    the file names them; read them with telemetry_capture() and telemetry_texts(), which give
    DEFAULTS' value for a block without them. `source` chose between our own reader and CIG's
    until stage S7 (Dec 19, 2026): a file that still has it, with any value, loads as if it were
    not there. The words name no
    value and no key from the file: the service puts them in `status` and its log."""
    if kind in ("unreadable", "damaged"):
        return {"enabled": False, "refused": "%s could not be read at the start (%s); with the file unusable "
                                             "the stream is left alone" % (CONFIG_NAME, raw)}
    if kind != "object" or not isinstance(raw, dict) or "telemetry" not in raw:
        return {"enabled": DEFAULTS["telemetry"]["enabled"]}
    block = raw["telemetry"]
    if not isinstance(block, dict):
        why = "telemetry in %s is not an object" % CONFIG_NAME
    elif any(not (isinstance(k, str) and (k in TELEMETRY_KEYS or k.startswith("_"))) for k in block):
        # The words stay stage 6b-B's (test_readouts_service pins them), though there are more keys since.
        why = "telemetry in %s has a key other than enabled" % CONFIG_NAME
    elif "enabled" in block and not isinstance(block["enabled"], bool):
        why = "telemetry.enabled in %s is not true or false" % CONFIG_NAME
    elif "capture" in block and not isinstance(block["capture"], bool):
        why = "telemetry.capture in %s is not true or false" % CONFIG_NAME
    elif "texts" in block and not isinstance(block["texts"], bool):
        why = "telemetry.texts in %s is not true or false" % CONFIG_NAME
    else:
        out = {"enabled": block.get("enabled", DEFAULTS["telemetry"]["enabled"])}
        for key in ("capture", "texts"):
            if key in block:
                out[key] = block[key]
        return out
    return {"enabled": False, "refused": why + "; a wrong value means off"}


TELEMETRY_KEYS = ("enabled", "capture", "texts", "source")     # "source": an old file's, not read (above)


def telemetry_capture(block):
    """Whether `block` (telemetry_setting's) asks the bridge to record: True or False; DEFAULTS'
    for a block without a usable `capture`."""
    c = block.get("capture") if isinstance(block, dict) else None
    return c if isinstance(c, bool) else DEFAULTS["telemetry"]["capture"]


def telemetry_texts(block):
    """Stage B1: whether the model may carry the texts the game sent (`telemetry.texts`): True or
    False; DEFAULTS' (True, the user's answer to plan T1009 Q1) for a block without a usable `texts`.
    `Readouts(..., texts=)` takes it."""
    t = block.get("texts") if isinstance(block, dict) else None
    return t if isinstance(t, bool) else DEFAULTS["telemetry"]["texts"]


# Stage M2: the rig's buttons fail closed as the telemetry switch does,
# and are off by default. The words name no value and no key from the file.
def rig_input_setting(kind, raw):
    """The `rig_input` block from what `read_config` gave (`kind`, `raw`): {"enabled": bool}, and
    "refused" (a few fixed words on why it is off) when the file's value could not be used. Off,
    with "refused", for: a file that could not be read or is damaged; a `rig_input` that is not an
    object; a key in it other than `enabled` (keys starting with "_" are comments); an `enabled`
    that is not true or false. No `rig_input`, or one with no `enabled` key, is the default (off)."""
    if kind in ("unreadable", "damaged"):
        return {"enabled": False, "refused": "%s could not be read at the start (%s); with the file unusable "
                                             "the rig's buttons are not read" % (CONFIG_NAME, raw)}
    if kind != "object" or not isinstance(raw, dict) or "rig_input" not in raw:
        return dict(DEFAULTS["rig_input"])
    block = raw["rig_input"]
    if not isinstance(block, dict):
        why = "rig_input in %s is not an object" % CONFIG_NAME
    elif any(not (isinstance(k, str) and (k == "enabled" or k.startswith("_"))) for k in block):
        why = "rig_input in %s has a key other than enabled" % CONFIG_NAME
    elif "enabled" in block and not isinstance(block["enabled"], bool):
        why = "rig_input.enabled in %s is not true or false" % CONFIG_NAME
    else:
        return {"enabled": block.get("enabled", DEFAULTS["rig_input"]["enabled"])}
    return {"enabled": False, "refused": why + "; a wrong value means off"}


# The session recorder (T220's design §6): judged alone and failing closed, as the two switches above.
# The words name no value and no key from the file.
def record_setting(kind, raw):
    """The `record` block from what `read_config` gave (`kind`, `raw`): {"enabled": bool}, and
    "refused" (a few fixed words on why it is off) when the file's value could not be used. Off,
    with "refused", for: a file that could not be read or is damaged; a `record` that is not an
    object; a key in it other than `enabled` (keys starting with "_" are comments); an `enabled`
    that is not true or false. No `record`, or one with no `enabled` key, is the default (off)."""
    if kind in ("unreadable", "damaged"):
        return {"enabled": False, "refused": "%s could not be read at the start (%s); with the file unusable "
                                             "nothing is recorded" % (CONFIG_NAME, raw)}
    if kind != "object" or not isinstance(raw, dict) or "record" not in raw:
        return dict(DEFAULTS["record"])
    block = raw["record"]
    if not isinstance(block, dict):
        why = "record in %s is not an object" % CONFIG_NAME
    elif any(not (isinstance(k, str) and (k == "enabled" or k.startswith("_"))) for k in block):
        why = "record in %s has a key other than enabled" % CONFIG_NAME
    elif "enabled" in block and not isinstance(block["enabled"], bool):
        why = "record.enabled in %s is not true or false" % CONFIG_NAME
    else:
        return {"enabled": block.get("enabled", DEFAULTS["record"]["enabled"])}
    return {"enabled": False, "refused": why + "; a wrong value means off"}


# The frame capture (T619 stage F3): judged alone and failing closed, exactly as `record_setting`.
def frames_setting(kind, raw):
    """The `frames` block from what `read_config` gave (`kind`, `raw`): {"enabled": bool}, and
    "refused" (a few fixed words on why it is off) when the file's value could not be used. Off,
    with "refused", for: a file that could not be read or is damaged; a `frames` that is not an
    object; a key in it other than `enabled` (keys starting with "_" are comments); an `enabled`
    that is not true or false. No `frames`, or one with no `enabled` key, is the default (off)."""
    if kind in ("unreadable", "damaged"):
        return {"enabled": False, "refused": "%s could not be read at the start (%s); with the file unusable "
                                             "no frames are captured" % (CONFIG_NAME, raw)}
    if kind != "object" or not isinstance(raw, dict) or "frames" not in raw:
        return dict(DEFAULTS["frames"])
    block = raw["frames"]
    if not isinstance(block, dict):
        why = "frames in %s is not an object" % CONFIG_NAME
    elif any(not (isinstance(k, str) and (k == "enabled" or k.startswith("_"))) for k in block):
        why = "frames in %s has a key other than enabled" % CONFIG_NAME
    elif "enabled" in block and not isinstance(block["enabled"], bool):
        why = "frames.enabled in %s is not true or false" % CONFIG_NAME
    else:
        return {"enabled": block.get("enabled", DEFAULTS["frames"]["enabled"])}
    return {"enabled": False, "refused": why + "; a wrong value means off"}


def _limit_whole(name, v):
    """A limit's number: a whole number (an int, never a bool: JSON's 45.0 and 1e3 are floats) from the
    pair's min to its max (STATS_LIMIT_ROWS, STATS_SERVER_ROWS)."""
    lo, hi = _STATS_ROWS[name][3:5]
    return isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi


def stats_pair_fault(name, warn, bad):
    """None when `warn` and `bad` are a usable pair for the limit `name` (a name of STATS_LIMIT_ROWS or
    STATS_SERVER_ROWS): whole numbers from its min to its max, amber (`warn`) above red (`bad`) for a frame
    rate (low is bad: STATS_LOW_IS_BAD) and below red for the rest, never equal. Else the fault in words
    that name the pair by its label: "GPU memory: whole numbers from 1 to 100", "Frame rate: amber must be
    above red". T658 stage S5: the settings endpoint answers with them; `stats_limits` judges a pair of the
    file by the same rule."""
    _, label, _, lo, hi = _STATS_ROWS[name]
    if not (_limit_whole(name, warn) and _limit_whole(name, bad)):
        return "%s: whole numbers from %d to %d" % (label, lo, hi)
    low = name in STATS_LOW_IS_BAD
    if not (warn > bad if low else warn < bad):
        return "%s: amber must be %s red" % (label, "above" if low else "below")
    return None


def stats_limits(block):
    """(limits, problems): the stats panel's limits from a `stats.limits` value (None when the file
    gives none), each entry over its recommended pair in DEFAULTS["stats"]["limits"]. An entry is a
    `{"warn": <number>, "bad": <number>}` object (keys starting with "_" are comments); a number left out
    is the recommended one. The pair is kept only when `stats_pair_fault` finds no fault (since T658 stage
    S5, the settings endpoint's rule): whole numbers within the pair's range of STATS_LIMIT_ROWS or
    STATS_SERVER_ROWS, for `fps` and `server_fps` (low is bad) warn above bad, for the rest warn below bad.
    `gpu_temp` is null (from the card) unless both its numbers are given. Anything else takes the
    recommended pair (or null) with one problem line; an unknown entry is ignored with one. The words name
    no value from the file and no key but the limits' own names. This is the one reader of the limits: the
    service (its message's rows and the sampler, T658 stage S5) and `python -m scdash.sysstats` go through
    it."""
    recommended = DEFAULTS["stats"]["limits"]
    limits = {name: (dict(pair) if isinstance(pair, dict) else pair) for name, pair in recommended.items()}
    problems = []
    if block is None:
        return limits, problems
    if not isinstance(block, dict):
        return limits, ["stats.limits in %s is not an object; the recommended limits are used" % CONFIG_NAME]
    for name, given in block.items():
        if not isinstance(name, str) or name.startswith("_"):
            if not isinstance(name, str):
                problems.append("stats.limits in %s has an entry that is not named; it is ignored" % CONFIG_NAME)
            continue
        if name not in recommended:
            problems.append("stats.limits in %s has an entry it does not know; it is ignored" % CONFIG_NAME)
            continue
        default = recommended[name]
        why = None
        if given is None and default is None:
            continue
        if not isinstance(given, dict):
            why = "is not an object"
        elif any(not (isinstance(k, str) and (k in ("warn", "bad") or k.startswith("_"))) for k in given):
            why = "has a key other than warn and bad"
        else:
            pair = {}
            for key in ("warn", "bad"):
                if key in given:
                    pair[key] = given[key]
                elif default is not None:
                    pair[key] = default[key]
            if len(pair) < 2:
                why = "needs both warn and bad"
            elif not all(_limit_whole(name, pair[key]) for key in ("warn", "bad")):
                why = "has a number that is not a whole number from %d to %d" % _STATS_ROWS[name][3:5]
            elif not (pair["warn"] > pair["bad"] if name in STATS_LOW_IS_BAD else pair["warn"] < pair["bad"]):
                why = "has warn and bad the wrong way round" if name not in STATS_LOW_IS_BAD else \
                    "needs warn above bad (a low frame rate is the bad one)"
            else:
                limits[name] = {"warn": pair["warn"], "bad": pair["bad"]}
        if why is not None:
            problems.append("stats.limits.%s in %s %s; %s used" % (
                name, CONFIG_NAME, why,
                "the recommended limit is" if default is not None else "the card's own threshold is"))
    return limits, problems


def trade_setting(kind, raw):
    """The `trade` block from what `read_config` gave (`kind`, `raw`): {"enabled": bool}, and "refused"
    (a few fixed words on why it is off) when the file's value could not be used, by `frames_setting`'s
    rules: a file that could not be read or is damaged, a `trade` that is not an object, a key in it other
    than `enabled` (keys starting with "_" are comments), an `enabled` that is not true or false. No
    `trade`, or one with no `enabled` key, is the default (on, the user's choice of Dec 17)."""
    if kind in ("unreadable", "damaged"):
        return {"enabled": False, "refused": "%s could not be read at the start (%s); with the file unusable "
                                             "the trade desk is off" % (CONFIG_NAME, raw)}
    if kind != "object" or not isinstance(raw, dict) or "trade" not in raw:
        return dict(DEFAULTS["trade"])
    block = raw["trade"]
    if not isinstance(block, dict):
        why = "trade in %s is not an object" % CONFIG_NAME
    elif any(not (isinstance(k, str) and (k == "enabled" or k.startswith("_"))) for k in block):
        why = "trade in %s has a key other than enabled" % CONFIG_NAME
    elif "enabled" in block and not isinstance(block["enabled"], bool):
        why = "trade.enabled in %s is not true or false" % CONFIG_NAME
    else:
        return {"enabled": block.get("enabled", DEFAULTS["trade"]["enabled"])}
    return {"enabled": False, "refused": why + "; a wrong value means off"}


# Stage EA: the stream's alerts, judged alone and failing closed as `trade_setting`. The words name no value
# and no key from the file.
def alerts_setting(kind, raw):
    """The `alerts` block from what `read_config` gave (`kind`, `raw`): {"stream": bool}, and "refused"
    (a few fixed words on why it is off) when the file's value could not be used: a file that could not be
    read or is damaged, an `alerts` that is not an object, a key in it other than `stream` (keys starting
    with "_" are comments), a `stream` that is not true or false. No `alerts`, or one with no `stream` key,
    is the default (on)."""
    if kind in ("unreadable", "damaged"):
        return {"stream": False, "refused": "%s could not be read at the start (%s); with the file unusable "
                                            "the stream raises no alerts" % (CONFIG_NAME, raw)}
    if kind != "object" or not isinstance(raw, dict) or "alerts" not in raw:
        return dict(DEFAULTS["alerts"])
    block = raw["alerts"]
    if not isinstance(block, dict):
        why = "alerts in %s is not an object" % CONFIG_NAME
    elif any(not (isinstance(k, str) and (k == "stream" or k.startswith("_"))) for k in block):
        why = "alerts in %s has a key other than stream" % CONFIG_NAME
    elif "stream" in block and not isinstance(block["stream"], bool):
        why = "alerts.stream in %s is not true or false" % CONFIG_NAME
    else:
        return {"stream": block.get("stream", DEFAULTS["alerts"]["stream"])}
    return {"stream": False, "refused": why + "; a wrong value means off"}


# The stats panel (T658 stage S1): judged alone and failing closed as `frames_setting`, with its limits.
def stats_setting(kind, raw):
    """The `stats` block from what `read_config` gave (`kind`, `raw`): {"enabled": bool, "limits":
    {...}}, every limit filled in (`stats_limits`); "refused" (a few fixed words on why it is off) when
    the switch's value could not be used, and "problems" (a list of words) when a limit could not.
    Off, with "refused", for: a file that could not be read or is damaged; a `stats` that is not an
    object; a key in it other than `enabled` and `limits` (keys starting with "_" are comments); an
    `enabled` that is not true or false. No `stats`, or one with no `enabled` key, is the default (off).
    A wrong limit never turns the switch off: it takes its recommended pair, with a problem line."""
    limits = stats_limits(None)[0]
    if kind in ("unreadable", "damaged"):
        return {"enabled": False, "limits": limits,
                "refused": "%s could not be read at the start (%s); with the file unusable "
                           "no stats are sampled" % (CONFIG_NAME, raw)}
    if kind != "object" or not isinstance(raw, dict) or "stats" not in raw:
        return {"enabled": DEFAULTS["stats"]["enabled"], "limits": limits}
    block = raw["stats"]
    if not isinstance(block, dict):
        why = "stats in %s is not an object" % CONFIG_NAME
    elif any(not (isinstance(k, str) and (k in ("enabled", "limits") or k.startswith("_"))) for k in block):
        why = "stats in %s has a key other than enabled and limits" % CONFIG_NAME
    elif "enabled" in block and not isinstance(block["enabled"], bool):
        why = "stats.enabled in %s is not true or false" % CONFIG_NAME
    else:
        limits, problems = stats_limits(block.get("limits"))
        out = {"enabled": block.get("enabled", DEFAULTS["stats"]["enabled"]), "limits": limits}
        if problems:
            out["problems"] = problems
        return out
    return {"enabled": False, "limits": limits, "refused": why + "; a wrong value means off"}


def _refused(key):
    return "setting %r has the wrong type or is out of range; using %r" % (key, DEFAULTS[key])


# T207: the expected joysticks (dashboard/STATE.md, "`preflight`"). A list of at most JOYSTICKS_MAX
# entries, each {"label", "name", "guid_prefix"}; an empty list turns the check off. A list that
# cannot be used is refused whole and the default (the MOZA pair) stands, with one note that names
# no value from the file.
JOYSTICK_KEYS = ("label", "name", "guid_prefix")
_HEX = frozenset("0123456789abcdefABCDEF")


def default_joysticks():
    """A fresh copy of the default list (the MOZA pair)."""
    return [dict(w) for w in EXPECTED_JOYSTICKS]


def is_default_joysticks(expected):
    """True when `expected` is the MOZA pair, entry for entry (the page's MOZA words go with it)."""
    return isinstance(expected, (list, tuple)) and [dict(w) for w in expected] == default_joysticks()


def _joystick_text(value, most):
    """A label or a name: a text of 1 to `most` characters once its outer spaces are taken off, with
    no control or format character (a bidi mark included) and at least one character that shows on
    its own (a letter, digit, punctuation or symbol: the rule of `service.visible`, so a combining
    mark alone is refused, review T210 N6). The stripped text, or None."""
    import unicodedata
    if not isinstance(value, str):
        return None
    text = value.strip()
    if not 0 < len(text) <= most:
        return None
    if any(unicodedata.category(c) in ("Cc", "Cf", "Cs", "Zl", "Zp") for c in text):
        return None
    if not any(unicodedata.category(c)[0] in "LNPS" for c in text):
        return None
    return text


def judge_joysticks(value):
    """(list, None) for a usable `joysticks.expected`, the entries as fresh dicts with exactly the
    keys JOYSTICK_KEYS (label and name stripped, guid_prefix in upper case or None), or (None, why)
    with a few fixed words. Usable: a list of at most JOYSTICKS_MAX objects; each with a `label` of
    1 to JOYSTICK_LABEL_CHARS characters, unique in the list whatever its case; a `name` of 1 to
    JOYSTICK_NAME_CHARS characters; and a `guid_prefix` of exactly JOYSTICK_GUID_DIGITS hex digits,
    or null or left out (the name alone then matches); no other key but "_" comments."""
    if not isinstance(value, list):
        return None, "it is not a list"
    if len(value) > JOYSTICKS_MAX:
        return None, "it has more than %d entries" % JOYSTICKS_MAX
    out, labels = [], set()
    for n, entry in enumerate(value, 1):
        if not isinstance(entry, dict):
            return None, "entry %d is not an object" % n
        if any(not (isinstance(k, str) and (k in JOYSTICK_KEYS or k.startswith("_"))) for k in entry):
            return None, "entry %d has a key other than label, name and guid_prefix" % n
        label = _joystick_text(entry.get("label"), JOYSTICK_LABEL_CHARS)
        if label is None:
            return None, "entry %d's label is not a text of 1 to %d characters" % (n, JOYSTICK_LABEL_CHARS)
        name = _joystick_text(entry.get("name"), JOYSTICK_NAME_CHARS)
        if name is None:
            return None, "entry %d's name is not a text of 1 to %d characters" % (n, JOYSTICK_NAME_CHARS)
        prefix = entry.get("guid_prefix")
        if prefix is not None:
            if not (isinstance(prefix, str) and len(prefix) == JOYSTICK_GUID_DIGITS and all(c in _HEX for c in prefix)):
                return None, "entry %d's guid_prefix is not %d hex digits or null" % (n, JOYSTICK_GUID_DIGITS)
            prefix = prefix.upper()
        if label.casefold() in labels:
            return None, "entry %d's label is the label of an entry before it" % n
        labels.add(label.casefold())
        out.append({"label": label, "name": name, "guid_prefix": prefix})
    return out, None


def joysticks_setting(obj):
    """The `joysticks` block of a config.json object (`read_config`'s, or None for no file):
    ({"expected": [...]}, notes). No block, or no `expected` in it, is the default. A block that is
    not an object, or an `expected` `judge_joysticks` refuses, takes the default with one note and
    `"refused": True` in the block (`joysticks_refused`); a key of the block other than `expected`
    is noted and ignored, as in any other block."""
    default = {"expected": default_joysticks()}
    if not isinstance(obj, dict) or "joysticks" not in obj:
        return default, []
    block = obj["joysticks"]
    refused = {"expected": default_joysticks(), "refused": True}     # the Preflight view says so (T210 N1)
    if not isinstance(block, dict):
        return refused, ["setting 'joysticks' is not an object; using the default list (AB6, MTQ)"]
    notes = ["unknown setting %r ignored" % ("joysticks." + k) for k in block
             if isinstance(k, str) and k != "expected" and not k.startswith("_")]
    if "expected" not in block:
        return default, notes
    expected, why = judge_joysticks(block["expected"])
    if expected is None:
        notes.append("setting 'joysticks.expected' refused (%s); using the default list (AB6, MTQ)" % why)
        return refused, notes
    return {"expected": expected}, notes


def joysticks_refused(settings):
    """True when the settings' `joysticks` block was refused at the start (`joysticks_setting`
    marks it), so the Preflight view can say the default list stands in (review T210 N1)."""
    block = settings.get("joysticks") if isinstance(settings, dict) else None
    return isinstance(block, dict) and block.get("refused") is True


def expected_joysticks(settings):
    """The list a service runs with, from its settings (`load_settings`' dict, or one a test made):
    the judged `joysticks.expected`, else the default (a fresh copy)."""
    block = settings.get("joysticks") if isinstance(settings, dict) else None
    if isinstance(block, dict) and "expected" in block:
        expected, _ = judge_joysticks(block["expected"])
        if expected is not None:
            return expected
    return default_joysticks()


def load_joysticks(data_dir):
    """(expected list, notes) from data_dir/config.json alone, read as `load_settings` reads it: for
    `timeline`, which runs without a service. A file that cannot be read gives the default, noted."""
    kind, raw = read_config(Path(data_dir) / CONFIG_NAME)
    notes = []
    if kind != "object":
        if kind != "missing":
            notes.append("%s could not be read (%s); using the default list (AB6, MTQ)" % (CONFIG_NAME, raw))
        raw = None
    block, more = joysticks_setting(raw)
    return block["expected"], notes + more


def load_settings(data_dir, overrides=None):
    """The settings: defaults, then data_dir/config.json (through `read_config`), then
    `overrides` (command-line flags). Returns (settings, notes): `notes` are plain-words problems
    with the file, for the log."""
    s = {k: (dict(v) if isinstance(v, dict) else v) for k, v in DEFAULTS.items()}
    notes = []
    kind, raw = read_config(Path(data_dir) / CONFIG_NAME)
    # Stage 6b-B: telemetry is judged alone, and it fails closed. No note here: the service logs why
    # once, at its start, and `status` says it.
    telemetry = telemetry_setting(kind, raw)
    rig_input = rig_input_setting(kind, raw)          # stage M2: judged alone too, failing closed
    record = record_setting(kind, raw)                # the session recorder: the same
    frames = frames_setting(kind, raw)                # the frame capture (T619 stage F3): the same
    stats = stats_setting(kind, raw)                  # the stats panel (T658 stage S1): the same
    trade = trade_setting(kind, raw)                  # the trade desk (plan T943 stage TD2): the same
    alerts = alerts_setting(kind, raw)                # the stream's alerts (stage EA): the same
    if kind != "object":
        if kind != "missing":
            notes.append("%s could not be read (%s); using the defaults" % (CONFIG_NAME, raw))
        raw = None
    joysticks, joy_notes = joysticks_setting(raw)     # T207: judged alone, a refused list noted once
    notes.extend(joy_notes)
    for k, v in (raw or {}).items():
        if k.startswith("_") or k in ("telemetry", "rig_input", "joysticks", "record", "frames", "stats",
                                      "trade", "alerts"):    # each judged alone
            continue
        if k not in DEFAULTS:
            notes.append("unknown setting %r ignored" % k)
            continue
        ok, val = _check(k, DEFAULTS[k], v, notes)
        if ok:
            s[k] = val
        else:
            notes.append(_refused(k))
    s["telemetry"] = telemetry
    s["rig_input"] = rig_input
    s["record"] = record
    s["frames"] = frames
    s["stats"] = stats
    s["trade"] = trade
    s["alerts"] = alerts
    s["joysticks"] = joysticks
    for k, v in (overrides or {}).items():
        if v is None:
            continue
        if k in BOUNDS and not _check(k, DEFAULTS[k], v)[0]:
            notes.append("%s %r is out of range; using %r" % (k, v, s[k]))
            continue
        s[k] = v
    return s, notes


def _check(key, default, value, notes=None):
    """(ok, value) for one setting. In a block of settings ("window": {...}) with `notes` given, a
    key that is wrong takes its own default with a note, and the rest of the block is kept (a bad
    close delay must not drop the browser setting beside it), and a key the block does not have is
    ignored with a note; without `notes`, the whole block is refused, and an unknown key is ignored
    silently. The theme is judged the same way (a bad theme.base does not reset theme.appearance):
    `theme_setting` gives its notes to the live look."""
    if key == "theme.base":                          # the one setting with its own parser: stored as "r,g,b"
        rgb = _theme.parse_base(value)
        return rgb is not None, ("%d,%d,%d" % rgb if rgb is not None else None)
    if key in TERMINAL_RULES:                        # stage 4b-B: a list of texts, a path or null, a bounded text
        return TERMINAL_RULES[key](value)
    if key == "window.launcher_process":             # stage L1: a bare file name
        return bare_file_name(value)
    if isinstance(default, dict):
        if not isinstance(value, dict):
            return False, None
        out = dict(default)
        for k, v in value.items():
            if k.startswith("_"):
                continue
            if k in default:
                name = key + "." + k
                ok, val = _check(name, default[k], v, notes)
                if ok:
                    out[k] = val
                elif notes is None:
                    return False, None
                elif name in CHOICES:
                    notes.append("setting %r must be one of %s; using %r"
                                 % (name, ", ".join(repr(c) for c in CHOICES[name]), default[k]))
                else:
                    notes.append("setting %r has the wrong type or is out of range; using %r" % (name, default[k]))
            elif notes is not None:
                # A misspelled key ("with_gmae") is said, as one at the top level is (T037).
                notes.append("unknown setting %r ignored" % (key + "." + k))
        return True, out
    if default is None:                              # a path: a string or null
        return (value is None or isinstance(value, str)), value
    if isinstance(default, bool):
        return isinstance(value, bool), value
    if isinstance(default, int):
        if isinstance(value, bool) or not isinstance(value, int):
            return False, None
        lo, hi = BOUNDS.get(key, (0, 2 ** 31))
        return (lo <= value <= hi), value
    if isinstance(default, float):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return False, None
        lo, hi = BOUNDS.get(key, (1e-9, 1e9))
        value = float(value)
        return (lo <= value <= hi), value
    if isinstance(default, str):
        if key in CHOICES:
            return value in CHOICES[key], value
        return isinstance(value, str) and bool(value), value
    return False, None


def live_folder(settings=None):
    """The game's LIVE folder, in the one order every part of the dashboard finds it (T222; one
    function since T248): `--live`, else `live` in the data folder's config.json, else the
    SCDASH_LIVE variable, else the repo's place in the game install (`default_live`). None when
    none is known.

    `settings` is what `load_settings` returned: `--live` reaches it there as an override over
    config.json's `live`, so the flag needs no argument of its own. An empty `live` counts as unset
    (`--live ""` skips config.json's), and so does a missing one: `live_folder()` with no settings
    is the variable, else the repo's place. The force feedback service (`ffb/scffb/sources.py`) calls
    it with config.json's settings since T1155; it has no `--live`. Nothing else in the dashboard
    reads the `live` setting,
    and the one other caller of `default_live` is screenshots/capture.py's wrapper of the same
    name, which skips config.json on purpose (test_live_folder.OneFunction checks the code for
    both)."""
    live = settings.get("live") if isinstance(settings, dict) else None
    return Path(live) if live else default_live()


def default_live():
    """LIVE from the environment, else from the repo's place in the game install, else None.
    The service and the command line call only `live_folder`, which puts `--live` and config.json's
    `live` before this; the one other caller is screenshots/capture.py, which skips config.json on
    purpose (a screenshot tool does not follow the player's own config)."""
    env = os.environ.get(LIVE_ENV)
    if env:
        return Path(env)
    parents = REPO_ROOT.parents
    if len(parents) > 4:
        live = parents[4]
        if (live / "Game.log").exists() or (live / "logbackups").is_dir():
            return live
    return None


def game_log(live):
    return Path(live) / "Game.log"


def backups_dir(live):
    return Path(live) / "logbackups"

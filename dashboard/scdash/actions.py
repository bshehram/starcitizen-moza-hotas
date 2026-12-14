"""The actions list's start-up step.

The rig reference's list of every action of the game, bound or not, is `data/rig/actions.json`,
written by `tools/gamedata.py actions` (dashboard/RIG.md, "actions.json"). The service checks it
once, when it starts, and nothing watches it while the service runs (the user's choice).
Beside it, `data/rig/actions.state.json` records the last check: its result, the builder's
exit code, how long it took, the list as it then was on disk, and, after a build that read the
game's files, the size and time of the seven files the list was made from.

- **Keep** when the record says `built`, the list's game part was read, the list is on disk with
  the recorded size and time, and each of the five inputs (the game's `build_manifest.id` and
  `Data.p4k`, `MOZA.xml`, `rig.json`, the builder, and since stage K4 the game's saved profile,
  which may be missing, and `reference/keys.hand.json`) has its recorded size and time. That costs a
  few file stats and one read of a file under 1 KB.
- **Build** otherwise, by running the builder as a child process: after the server is listening
  and the log has been read once (or 30 s after the start), on a thread of its own
  (`scdash-actions`) that never holds the service's lock while it waits.
- **Record** the result. The inputs are recorded as current only after a `built`, and they are
  the stats taken before the child started, so a file that changed during the build makes the
  next start build again. After `kept-game` or `failed` the record keeps the inputs of the last
  `built` (none when there never was one), so the next start builds again: a list whose game part
  was not read is never current.

Nothing here ends a process (`tests/test_service.py` NothingEndsAProcess): the child is given
`--time-limit` and ends itself (exit 17). The step waits for it that long plus a grace, then stops
waiting and logs the child's process id. Nothing of the child decides anything but its exit code
and the list it leaves; its last lines go to the service's log, never to the page. The game's
files are read in the child only: this module uses the standard library and opens neither.

**The switch** (`switch()`), read once when the service is made: `SCDASH_ACTIONS` unset or empty
runs the real builder, `tools/gamedata.py`; `off` runs no step (every test instance: no stat, no
child, no block; the route still serves a list in the instance's own data folder); any other
value is the path of a script run in its place with the same arguments (the tests' stand-in).

**On Windows, a pipe cannot be closed while a thread is blocked reading it:** the close waits for
that read to return [seen 2026-11-28, a scratch test: 5.06 s, until the child wrote again]. So the
pipes are read and then closed by their own reader threads, which end as soon as the child's ends
of the pipes close: at once for a child that has exited. A child that ignores its time limit
keeps its two reader threads (daemons) until it is ended by hand.
"""
import json
import os
import stat
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import config
from .server import SURROGATES, Refused, _plain
from .words import clean_text

ENV = "SCDASH_ACTIONS"
RIG_DIR = "rig"                          # the list's folder inside the data folder
LIST_NAME = "actions.json"
RECORD_NAME = "actions.state.json"
RECORD_SCHEMA = 1
RECORD_MAX = 64 * 1024                   # a larger record is damaged: treated as absent
FIRST_READ_WAIT_SECONDS = 30.0           # the step waits this long for the log's first read, then runs anyway
FIRST_READ_POLL_SECONDS = 0.05
READER_JOIN_SECONDS = 2.0                # after the child's exit, its pipes' last bytes are awaited this long
TAIL_BYTES = 2048                        # the last bytes of each pipe kept for the service's log
FACT_CHARS = 40                          # build and generated, as the step reads them from the list
CONTENT_TYPE = "application/json; charset=utf-8"
INPUTS = ("manifest", "archive", "profile", "rig", "builder", "saved", "lists")
OLD_INPUTS = ("manifest", "archive", "profile", "rig", "builder")   # a record written before stage K4
NULLABLE = ("saved",)                    # the game's saved profile may be missing: recorded as null
INPUT_WORDS = {"manifest": "build_manifest.id", "archive": "Data.p4k", "profile": "MOZA.xml", "rig": "rig.json",
               "builder": "the builder", "saved": "the saved profile", "lists": "keys.hand.json"}
SAVED_PARTS = ("user", "client", "0", "Profiles", "default", "actionmaps.xml")   # under the LIVE folder
RESULTS = ("built", "kept-game", "failed")
# The builder's exit codes (tools/gamedata.py EXIT_*) as the page's reason words.
# Every other code is "error": 1 and 2 are Python's own (a traceback, an argparse error), a
# negative or very large one a crash. 10 never comes back: the service does not pass --check.
REASONS = {11: "no-game", 12: "no-zstd", 13: "no-rig", 14: "no-profile", 15: "busy", 16: "error", 17: "timeout"}
REASON_WORDS = ("no-game", "no-zstd", "no-rig", "no-profile", "no-builder", "busy", "timeout", "error")
IS_WINDOWS = os.name == "nt"


def switch(environ=None):
    """The step's switch, `SCDASH_ACTIONS`: ("builder", tools/gamedata.py) when unset or empty,
    ("off", None) for `off`, else ("script", <that path>)."""
    value = (os.environ if environ is None else environ).get(ENV) or ""
    if not value.strip():
        return "builder", config.REPO_ROOT / "tools" / "gamedata.py"
    if value.strip().lower() == "off":
        return "off", None
    return "script", Path(value)


def saved_path(live):
    """The game's saved profile (stage K4, KY-F1): `<LIVE>/user/client/0/Profiles/default/actionmaps.xml`,
    or None with no LIVE folder. Only ever stat-ed here; the builder reads it."""
    return Path(live).joinpath(*SAVED_PARTS) if live else None


def list_path(data_dir):
    return Path(data_dir) / RIG_DIR / LIST_NAME


def record_path(data_dir):
    return Path(data_dir) / RIG_DIR / RECORD_NAME


def signature(path):
    """[size, st_mtime_ns] of a regular file (links followed), or None. A stat only: the file is
    not read, and on Windows the stat shares the file with every other program."""
    if path is None:
        return None
    try:
        st = os.stat(path)
    except (OSError, ValueError):
        return None
    if not stat.S_ISREG(st.st_mode):
        return None
    return [st.st_size, st.st_mtime_ns]


def served_signature(path):
    """[size, st_mtime_ns] of the list as the route would serve it: a plain folder and a plain file
    (`server._plain`: no junction, no link, a single name), else None. lstat only."""
    path = Path(path)
    if not _plain(str(path.parent), folder=True):
        return None
    try:
        st = os.lstat(path)
    except (OSError, ValueError):
        return None
    if not _plain(str(path)):
        return None
    return [st.st_size, st.st_mtime_ns]


def read_served(path):
    """The list's bytes by the route's rule: a plain folder and a plain file of at most
    config.MAX_RIG_FILE_BYTES, read from disk now; None for anything else."""
    if path is None:
        return None
    path = Path(path)
    if not (_plain(str(path.parent), folder=True) and _plain(str(path))):
        return None
    try:
        with open(path, "rb") as f:
            data = f.read(config.MAX_RIG_FILE_BYTES + 1)
    except (OSError, ValueError):
        return None
    return data if len(data) <= config.MAX_RIG_FILE_BYTES else None


def serve(path):
    """GET /rig/actions.json: the route's answer, or a 404 (`server.Refused`, as `_file` does)."""
    data = read_served(path)
    if data is None:
        raise Refused(404, "not found")
    return 200, (data, CONTENT_TYPE, ())


def _fact(text):
    """A text of the list for the block and the record: no control or bidi character, at most 40
    characters. (A lone surrogate is left to `json_text`, which every message and file goes
    through, so a record the step wrote always reads back.)"""
    return clean_text(text)[:FACT_CHARS]


def list_facts(raw):
    """What the service takes from a list: {build, generated, game_read}, from `_meta.build.version`,
    `_meta.generated` and `_meta.game_read`, each of its type (a text cut to 40 characters, with no
    control or bidi character; a bool), or None when the bytes are not such a list. Nothing else
    of the file is kept."""
    if raw is None:
        return None
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):          # UnicodeDecodeError is a ValueError
        return None
    meta = doc.get("_meta") if isinstance(doc, dict) else None
    build = meta.get("build") if isinstance(meta, dict) else None
    if not isinstance(build, dict):
        return None
    version, generated, game_read = build.get("version"), meta.get("generated"), meta.get("game_read")
    if not (isinstance(version, str) and isinstance(generated, str) and isinstance(game_read, bool)):
        return None
    return {"build": _fact(version), "generated": _fact(generated), "game_read": game_read}


def replay_block(path):
    """A replay's block (a replay runs no step): `ready`, read once from the default data
    folder's list, or None when there is no usable list there."""
    facts = list_facts(read_served(path))
    if facts is None:
        return None
    return {"state": "ready", "rev": 0, "has_list": True, "build": facts["build"], "generated": facts["generated"],
            "reason": None}


def _int(x):
    return type(x) is int and x >= 0


def _sig_ok(v):
    return isinstance(v, list) and len(v) == 2 and _int(v[0]) and _int(v[1])


def _text_or_none(x):
    """A text the step itself could have written: at most 40 characters, and nothing `clean_text`
    takes out (a control or bidi character, a line break) and no lone surrogate. The keep path
    sends the record's build and day to the page and to the log as they are, so a record edited
    by hand with a line break or U+202E in them is damaged: absent, one build (the review T047)."""
    return x is None or (isinstance(x, str) and len(x) <= FACT_CHARS and clean_text(x) == x
                         and SURROGATES.search(x) is None)


def valid_record(rec):
    """The record if it has the shape this module writes, else None (damaged: treated as absent)."""
    if not isinstance(rec, dict) or type(rec.get("schema")) is not int or rec.get("schema") != RECORD_SCHEMA:
        return None
    if rec.get("result") not in RESULTS:
        return None
    if not (rec.get("code") is None or type(rec.get("code")) is int):
        return None
    if not (rec.get("took_ms") is None or _int(rec.get("took_ms"))):
        return None
    lst = rec.get("list")
    if lst is not None:
        if not (isinstance(lst, dict) and _int(lst.get("size")) and _int(lst.get("mtime_ns"))
                and _text_or_none(lst.get("build")) and _text_or_none(lst.get("generated"))
                and isinstance(lst.get("game_read"), bool)):
            return None
    inputs = rec.get("inputs")
    if inputs is not None:
        if not (isinstance(inputs, dict) and set(inputs) in (set(INPUTS), set(OLD_INPUTS))
                and all(_sig_ok(v) or (v is None and k in NULLABLE) for k, v in inputs.items())):
            return None
    return rec


def read_record(path):
    """The record of the last check, or None when there is none or it is damaged."""
    path = Path(path)
    try:
        st = os.lstat(path)
    except (OSError, ValueError):
        return None
    if st.st_size > RECORD_MAX or not _plain(str(path)):
        return None
    try:
        with open(path, "rb") as f:
            raw = f.read(RECORD_MAX + 1)
        rec = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError, RecursionError):
        return None
    return valid_record(rec)


def _utc_now():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class _Tail(threading.Thread):
    """Reads one of the child's pipes to its end, keeping the last TAIL_BYTES, then closes it. A
    thread of its own: on Windows a close from another thread would wait for the read (above)."""

    def __init__(self, pipe, name):
        super().__init__(name="scdash-actions-" + name, daemon=True)
        self.pipe = pipe
        self.data = b""
        self.start()

    def run(self):
        try:
            while True:
                chunk = self.pipe.read1(4096)
                if not chunk:
                    break
                self.data = (self.data + chunk)[-TAIL_BYTES:]
        except (OSError, ValueError):
            pass
        finally:
            try:
                self.pipe.close()
            except (OSError, ValueError):
                pass

    def text(self):
        lines = [ln.strip() for ln in self.data.decode("utf-8", "replace").splitlines()]
        return clean_text(" | ".join(ln for ln in lines if ln)) or "-"


class Step:
    """One start's check of the list, and its build when one is needed. `start()` sets the first
    block and starts the thread; the thread runs `run_once()`, which never runs twice.

    The service hands in what the step needs of it: `publish(block)` (store the block and send it),
    `linked(path)` (a junction or a link on the
    way to a file in the data folder, logged once), `write(path, obj)` (a JSON file written
    atomically, never through a link), `error(where)` (an error caught, logged as the service logs
    them), `ready()` (the log has been read once) and `stopping()` (a stop was asked for)."""

    def __init__(self, data_dir, live, builder, log, publish, linked, write, error, ready, stopping,
                 profile=None, rig=None, build_seconds=None, grace=None, saved=None, lists=None, game=None):
        self.data = Path(data_dir)
        self.list = list_path(self.data)
        self.record = record_path(self.data)
        self.live = Path(live) if live else None
        self.builder = Path(builder)
        self.profile = Path(profile) if profile else config.REPO_ROOT / "MOZA.xml"
        self.rig = Path(rig) if rig else config.WEB_DIR / "rig" / "rig.json"
        # stage K4 (KY-F1): the game's saved profile and the hand table are inputs too
        self.saved = Path(saved) if saved else saved_path(self.live)
        self.lists = Path(lists) if lists else config.REFERENCE_DIR / "keys.hand.json"
        self._game = game                # KY-F3: a callable, True while the game's process is alive
        self.reruns = 0                  # KY-F2: the runs started after a game run ended
        self.build_seconds = config.ACTIONS_BUILD_SECONDS if build_seconds is None else float(build_seconds)
        self.grace = config.ACTIONS_WAIT_GRACE_SECONDS if grace is None else float(grace)
        self.first_read_wait = FIRST_READ_WAIT_SECONDS
        self.log = log
        self._publish, self._linked, self._write, self._error = publish, linked, write, error
        self._ready, self._stopping = ready, stopping
        self.block = None                # replaced whole, never changed in place
        self.outcome = {"result": None, "code": None, "took_ms": None}   # the record's, for `status`
        self.child = None                # the builder's Popen, once started (the tests end a stand-in that hangs)
        self.thread = None
        self.tails = ()
        self._ran = False
        self._rev = 0
        self._pause = threading.Event()  # never set: a wait that a test cannot mistake for a sleep

    def inputs(self):
        live = self.live
        return {"manifest": live / "build_manifest.id" if live else None, "archive": live / "Data.p4k" if live else None,
                "profile": self.profile, "rig": self.rig, "builder": self.builder, "saved": self.saved,
                "lists": self.lists}

    def command(self):
        """The child's command line: no shell, the builder's own arguments."""
        return [sys.executable, str(self.builder), "actions", "--p4k", str(self.live / "Data.p4k"),
                "--mapping", str(self.profile), "--rig", str(self.rig), "--out", str(self.list),
                "--lists", str(self.lists)] + (["--saved", str(self.saved)] if self.saved else []) + [
                "--time-limit", "%g" % self.build_seconds]

    # ------------------------------------------------------------------ the thread

    def start(self):
        """The first block (`checking`, and whether a list is there by the route's rule: one lstat
        of the folder and one of the file), then the thread. Once per start."""
        if self.thread is not None:
            return
        self._set({"state": "checking", "rev": 0, "has_list": served_signature(self.list) is not None,
                   "build": None, "generated": None, "reason": None})
        self.thread = threading.Thread(target=self._run, name="scdash-actions", daemon=True)
        self.thread.start()

    def rerun(self):
        """KY-F2: the check once more, after a game run ended with the saved profile changed: on a
        new `scdash-actions` thread, only when the first run is over and no other is in flight. The
        run itself starts no child while the game's process is alive (KY-F3). True when started."""
        if self.thread is None or self.thread.is_alive() or (self._game is not None and self._game()):
            return False
        self._ran = False
        self.reruns += 1
        self.thread = threading.Thread(target=self._run, name="scdash-actions", daemon=True)
        self.thread.start()
        return True

    def saved_changed(self):
        """Does the saved profile's stat differ from the record's (KY-F2, KY-M6)? False when the
        record holds no saved profile (a record from before stage K4, or none: the next start builds)."""
        rec = read_record(self.record)
        inputs = (rec or {}).get("inputs") or {}
        return "saved" in inputs and signature(self.saved) != inputs["saved"]

    def _run(self):
        try:
            self.run_once()
        except Exception:                              # noqa: BLE001 - logged; the service runs on
            self._error("the actions list's start-up step")
            if not self._stopping():
                self._set(dict(self.block or {}, state="failed", reason="error"))

    def _set(self, block):
        self.block = block
        self._publish(dict(block))

    def _wait_for_first_read(self):
        end = time.monotonic() + self.first_read_wait
        while not self._ready() and not self._stopping():
            left = end - time.monotonic()
            if left <= 0:
                self.log.info("actions list: the log's first read has not ended %.0f s after the start: checking anyway",
                              self.first_read_wait)
                return
            self._pause.wait(min(FIRST_READ_POLL_SECONDS, left))

    def run_once(self):
        if self._ran:
            return
        self._ran = True
        self._wait_for_first_read()
        if self._stopping():
            return
        t0 = time.monotonic()
        # The two names the child and the step write, before anything is read through them: a
        # junction or a link on the way is refused (`mkdir` below only ever makes plain folders).
        for path in (self.list, self.record):
            if self._linked(path):                     # logged once, by the service
                return self._end(t0, "failed", None, "error", None, write=False)
        record = read_record(self.record)
        now = {k: signature(p) for k, p in self.inputs().items()}
        why = self._why_build(record, now, served_signature(self.list))
        if why is None:
            lst = record["list"]
            self.outcome = {k: record.get(k) for k in ("result", "code", "took_ms")}
            self.log.info("actions list: current (build %s, made %s): no build", lst["build"], lst["generated"])
            self._set({"state": "ready", "rev": self._rev, "has_list": True, "build": lst["build"],
                       "generated": lst["generated"], "reason": None})
            return
        carry = record.get("inputs") if record else None
        self.log.info("actions list: building (%s)", why)
        if self.live is None:
            return self._end(t0, "failed", None, "no-game", carry, why="the game's LIVE folder is not known")
        if not self.builder.is_file():
            return self._end(t0, "failed", None, "no-builder", carry, why="the builder is not there")
        try:
            self.list.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            self._error("making the folder of %s" % LIST_NAME)
            return self._end(t0, "failed", None, "error", carry)
        before = served_signature(self.list)
        if self.reruns and self._game is not None and self._game():
            # KY-F3: a run after a game run never starts the builder while the game's process is alive
            self.log.info("actions list: the game is running again: no build now (the next start builds)")
            return
        self._set(dict(self.block, state="building", reason=None))
        kw = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS} if IS_WINDOWS else {}
        try:
            child = subprocess.Popen(self.command(), cwd=str(config.REPO_ROOT), stdin=subprocess.DEVNULL,
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kw)
        except (OSError, ValueError, subprocess.SubprocessError):
            self._error("starting the actions builder")
            return self._end(t0, "failed", None, "error", carry)
        self.child = child
        self.tails = (_Tail(child.stdout, "out"), _Tail(child.stderr, "err"))
        try:
            code = child.wait(self.build_seconds + self.grace)
        except subprocess.TimeoutExpired:
            code = None
            self.log.warning("actions list: the builder (pid %d) did not end within its %g s and %g s more: no longer "
                             "waited for, and left alone (it ends itself, or is ended by hand)",
                             child.pid, self.build_seconds, self.grace)
        else:
            for tail in self.tails:
                tail.join(READER_JOIN_SECONDS)
        after = served_signature(self.list)
        if after is not None and after != before:
            self._rev += 1
        if code is None:
            return self._end(t0, "failed", None, "timeout", carry, after=after)
        if code == 0:
            facts = list_facts(read_served(self.list)) if after is not None else None
            if facts is None:
                return self._end(t0, "failed", code, "error", carry, after=after,
                                 why="it exited 0 and left no list the service can read")
            if facts["game_read"]:
                return self._end(t0, "built", code, None, now, after=after, facts=facts)
            return self._end(t0, "kept-game", code, None, carry, after=after, facts=facts)
        return self._end(t0, "failed", code, REASONS.get(code, "error"), carry, after=after)

    def _why_build(self, record, now, listsig):
        """Why the list is to be built, in words for the log, or None to keep it (rule 1)."""
        if record is None:
            return "no record of a check, or a damaged one"
        if record["result"] != "built":
            return "the last check's result was %s" % record["result"]
        lst = record.get("list")
        if not lst or not lst["game_read"]:
            return "the list's game part was not read"
        if listsig is None:
            return "no list"
        if listsig != [lst["size"], lst["mtime_ns"]]:
            return "the list is not the one recorded"
        inputs = record.get("inputs")
        if not inputs:
            return "no inputs recorded"
        if set(inputs) != set(INPUTS):
            return "the record is from before the saved profile and the hand table were inputs"
        for k in INPUTS:
            if now[k] is None and k not in NULLABLE:
                return "%s not found" % INPUT_WORDS[k]
            if now[k] != inputs[k]:
                return "%s changed" % INPUT_WORDS[k]
        return None

    def _end(self, t0, result, code, reason, inputs, write=True, after=None, facts=None, why=None):
        """The result: the record written (unless `write` is false or a stop was asked for), the
        block set and sent, one line in the log with the builder's last lines."""
        took = int(round((time.monotonic() - t0) * 1000))
        if self._stopping():
            self.log.info("actions list: the service is stopping: the result (%s) is not recorded", reason or result)
            return
        if after is None:
            after = served_signature(self.list)
        if after is not None and facts is None:
            facts = self._facts_of(after)
        entry = None
        if after is not None:
            entry = {"size": after[0], "mtime_ns": after[1], "build": (facts or {}).get("build"),
                     "generated": (facts or {}).get("generated"), "game_read": bool((facts or {}).get("game_read"))}
        rec = {"schema": RECORD_SCHEMA, "checked": _utc_now(), "result": result, "code": code, "took_ms": took,
               "list": entry}
        if inputs is not None and set(inputs) == set(INPUTS) \
                and all(_sig_ok(inputs.get(k)) or (k in NULLABLE and inputs.get(k) is None) for k in INPUTS):
            rec["inputs"] = {k: list(inputs[k]) if inputs[k] is not None else None for k in INPUTS}
        if write:
            try:
                self._write(self.record, rec)
            except Exception:                          # noqa: BLE001 - the next start builds again
                self._error("writing %s" % RECORD_NAME)
        self.outcome = {"result": result, "code": code, "took_ms": took}
        said = "; the builder said: %s / %s" % (self.tails[0].text(), self.tails[1].text()) if self.tails else ""
        line = "actions list: %s%s (exit %s, %.2f s)%s%s" % (
            result, " (%s)" % reason if reason else "", code, took / 1000.0, ": " + why if why else "", said)
        (self.log.info if result == "built" else self.log.warning)(line)
        self._set({"state": "failed" if result == "failed" else "ready", "rev": self._rev, "has_list": after is not None,
                   "build": (facts or {}).get("build"), "generated": (facts or {}).get("generated"),
                   "reason": reason if result == "failed" else None})

    def _facts_of(self, sig):
        """The list's build and day for the block after a failure: from the record when it holds this
        very list (same size and time), else read from the list (by the route's rule)."""
        rec = read_record(self.record)
        lst = (rec or {}).get("list")
        if lst and [lst["size"], lst["mtime_ns"]] == sig:
            return {"build": lst["build"], "generated": lst["generated"], "game_read": lst["game_read"]}
        return list_facts(read_served(self.list))

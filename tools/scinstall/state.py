"""The installer's record of what it did, and the log of each run (plan T1194, sections 10 and 11.2).

**The record**, `state.json` in the setup folder, holds the answers, the plan of work and each finished step, so that
a run that was cut off can go on and a later one knows what to check, repair and remove. `new_record` has its shape.
The keys the plan does not name are the flow's own: `date`, `steps` (this run's plan of work), `skipped`, `left_out`,
`joystick`, `window_later`, `keep_data`, and `pending`: what a step is about to do, written down before it does it,
so that a run that is cut off between the two leaves nothing that the next one does not know (`home.about_to`). It is
written through a temporary file that is flushed to the disk. One that cannot be read counts as none; the next save
keeps it as `state.damaged.json`. Reading changes nothing.

**The log** is one text file a run. `Install.cmd` makes it and names it in `SCINSTALL_LOG`; without that the first line
makes one. Every line passes `scrub` before it is written. A log that cannot be written stops nothing. In a dry run no
file is written: the lines go to the window, with `log: ` in front.

`LoggedWorld` wraps a world and writes down each command with its exit code and last lines, and each line shown. In a
dry run it stands inside the `DryWorld`, so that the steps can still tell that nothing is to be changed.
Never written: the environment of a command, and the output of the commands in `SILENT`, which read the game's own
files or its telemetry (`scbridge facts` prints the length and the source of the passphrase).
"""
import json
import ntpath
import re
from urllib.parse import quote

from .world import CHANGES, READS, World, command_words, join, program_name

SCHEMA = 1
RECORD, DAMAGED = "state.json", "state.damaged.json"
BRIDGE = ("built", "declined", "failed", "not-asked")
KINDS = {"mode": str, "home": str, "python": str, "live": str, "channel": str, "parts": dict, "autostart": dict,
         "desktop": bool, "bridge": str, "installed_by_setup": list, "env": dict, "shortcuts": list,
         "steps_done": list, "finished": bool, "date": str, "steps": list, "skipped": list, "left_out": dict,
         "pending": dict}

LOG_VARIABLE = "SCINSTALL_LOG"
LOG_NAME = re.compile(r"setup-\d{8}-\d{6}\.log", re.I)
LOG_BYTES, LOGS_KEPT = 2 * 2 ** 20, 10
LAST_LINES, LINE_LENGTH = 40, 1000       # of a command's output
SILENT = ("scbridge", "validate_actionmaps.py")
PYTHON_CAME = re.compile(r"bootstrap: said: Python (\d+\.\d+)[\d.]* is installed\.")


# -- the record ----------------------------------------------------------------------------------

def new_record(before=None, **known):
    """An empty record with `known` in it. What an earlier one says is on the PC because of Setup is taken over."""
    record = {"schema": SCHEMA, "mode": "copy", "home": "", "python": "", "live": "", "channel": "",
              "parts": {}, "autostart": {}, "desktop": True, "bridge": "not-asked", "installed_by_setup": [],
              "env": {}, "profile_copy": None, "shortcuts": [], "steps_done": [], "finished": False,
              "date": "", "steps": [], "skipped": [], "left_out": {}, "joystick": None, "window_later": False,
              "keep_data": True, "pending": {}}
    for key in ("installed_by_setup", "env", "profile_copy", "shortcuts", "pending"):
        if before and key in before:
            record[key] = before[key]
    record.update(known)
    return record


def read_record(data):
    """The record in these bytes, or None when they are not one."""
    try:
        record = json.loads(data.decode("utf-8"))
    except ValueError:
        return None
    if not isinstance(record, dict) or record.get("schema") != SCHEMA or not record.get("home"):
        return None
    whole = new_record()
    whole.update(record)
    if any(not isinstance(whole[key], kind) for key, kind in KINDS.items()) or whole["bridge"] not in BRIDGE:
        return None
    return whole


def load(world, folder):
    """The record in the setup folder, or None. Changes nothing, also when it finds one it cannot read."""
    try:
        return read_record(world.read_bytes(join(folder, RECORD)))
    except OSError:
        return None


def save(world, folder, record):
    """Write the record; one that is there and cannot be read is kept beside it. Raises OSError."""
    path = join(folder, RECORD)
    world.make_dir(folder)
    if world.is_file(path) and load(world, folder) is None:
        world.replace(path, join(folder, DAMAGED))
    data = json.dumps(record, indent=1, ensure_ascii=False) + "\n"
    world.write_bytes(path + ".tmp", data.encode("utf-8"), flush=True)       # the old record or the new one, never half
    world.replace(path + ".tmp", path)


def forget(world, folder):
    """Delete the record: nothing of Setup's is on this PC any more."""
    if world.is_file(join(folder, RECORD)):
        world.remove_file(join(folder, RECORD))


# -- the scrubber --------------------------------------------------------------------------------

def scrub(text, folders=(), users=(), computers=()):
    """`text` with each of `folders` (profile folders) as %USERPROFILE%, each of `users` as <user> and each of
    `computers` as <pc>: in any case, with either slash, also as a web address or JSON spells them. A name counts
    only as a whole word, so `example` stays in `examples`; an underscore ends a word."""
    for folder in sorted(filter(None, folders), key=len, reverse=True):
        parts = [_any_form(part) for part in re.split(r"[\\/]+", folder.rstrip("\\/"))]
        text = re.sub(r"[\\/]+".join(parts) + r"(?![\w-]|\.\w)", "%USERPROFILE%", text, flags=re.I)
    names = {name: word for word, group in (("<pc>", computers), ("<user>", users)) for name in group if name}
    if names:
        ordered = sorted(names, key=len, reverse=True)
        words = "|".join("(%s)" % _any_form(name) for name in ordered)
        text = re.sub(r"(?<![^\W_])(?:%s)(?![^\W_])" % words, lambda m: names[ordered[m.lastindex - 1]], text,
                      flags=re.I)
    return text


def _any_form(name):
    """A pattern for a name as it is, in a web address, in JSON, and from a program that wrote another code page."""
    forms = {name, quote(name), json.dumps(name)[1:-1], re.sub(r"[^\x00-\x7f]", "\ufffd", name)}
    return "(?:%s)" % "|".join(re.escape(form) for form in sorted(forms, key=len, reverse=True))


# -- the log -------------------------------------------------------------------------------------

class Log:
    """The log of this run. `folder` is the setup folder; in a dry run the lines are shown instead."""

    def __init__(self, world, folder, dry=False):
        self.world, self.dry = world, dry
        self.folder = join(folder, "logs")
        self.path = None if dry else world.env(LOG_VARIABLE) or None
        self.works = True
        self.folders = world.profile_folders()
        self.users = [world.env("USERNAME")] + [ntpath.basename(f) for f in self.folders]
        self.computers = [world.env("COMPUTERNAME")]

    def clean(self, text):
        return scrub(text, self.folders, self.users, self.computers)

    def add(self, text):
        """One entry; its second and later lines are set in."""
        first, *rest = self.clean(str(text)).split("\n")
        if self.dry:
            for line in [first] + ["  " + line for line in rest]:
                self.world.say("log: " + line)
            return
        stamp = self.world.now().strftime("%H:%M:%S ")
        self._append("".join(line.rstrip() + "\r\n" for line in [stamp + first] + [" " * 11 + r for r in rest]))

    def said(self, line):
        """A line the person saw. In a dry run it is on the window already."""
        if not self.dry:
            self.add("said: " + line)

    def _append(self, lines):
        """Read, add, write: another program (Install.cmd, the copy in the home) writes in the same file while
        this one waits for it, so nothing is kept in memory."""
        if not self.works:
            return
        try:
            if not self.path:
                self.world.make_dir(self.folder)
                self.path = join(self.folder, self.world.now().strftime("setup-%Y%m%d-%H%M%S.log"))
            before = self.world.read_bytes(self.path) if self.world.is_file(self.path) else b""
            data = before + lines.encode("utf-8", "replace")
            if len(data) > LOG_BYTES:
                data = data[-LOG_BYTES:]
                data = data[data.find(b"\n") + 1:]
            self.world.write_bytes(self.path, data)
        except OSError:
            self.works = False

    def prune(self):
        """Keep the newest logs. Called once the person said yes to a change, not before (R1)."""
        if self.dry:
            return
        names = sorted(name for name in self.world.list_dir(self.folder) if LOG_NAME.fullmatch(name))
        for name in names[:-LOGS_KEPT]:
            try:
                self.world.remove_file(join(self.folder, name))
            except OSError:
                pass

    def python_installed(self):
        """`Python.Python.3.15` when Install.cmd installed Python in this run, by the line it left in this log."""
        try:
            text = self.world.read_bytes(self.path).decode("utf-8", "replace") if self.path else ""
        except OSError:
            return None
        came = PYTHON_CAME.search(text)
        return "Python.Python." + came.group(1) if came else None


# -- a world that is written down ----------------------------------------------------------------

class LoggedWorld(World):
    """Another world, with every command and every line shown in the log."""

    def __init__(self, world, log):
        self.world, self.log = world, log

    def run(self, args, timeout, env=None, attached=False, changes=True, cwd=None, on_line=None):
        ran = self.world.run(args, timeout, env=env, attached=attached, changes=changes, cwd=cwd, on_line=on_line)
        words = "ran %s: %s" % (command_words(args), "exit %s" % ran.code if ran.code is not None else ran.why)
        names = [program_name(str(args[0]))] + [ntpath.basename(str(a)).lower() for a in args[1:4]]
        if any(name in SILENT for name in names):
            words += " (its output is not kept)"
        elif ran.out:
            words += "".join("\n" + line[:LINE_LENGTH] for line in ran.out.split("\n")[-LAST_LINES:])
        self.log.add(words)
        return ran

    def print_line(self, text):
        self.world.print_line(text)
        if text:
            self.log.said(text)

    def read_line(self, prompt):
        answer = self.world.read_line(prompt)
        for line in prompt.rstrip().split("\n"):
            self.log.said(line)
        return answer

    def say_over(self, text):
        """The one line that is written over again and again: shown, not written down."""
        self.world.say_over(text)


def _passed_on(name):
    def method(self, *args, **kwargs):
        return getattr(self.world, name)(*args, **kwargs)
    return method


for _name in READS + CHANGES:
    if _name not in vars(LoggedWorld):
        setattr(LoggedWorld, _name, _passed_on(_name))

"""The program's folder, its update and its removal; the game's profile; the variable; the shortcuts
(plan T1194, sections 8.1 to 8.4; steps H1, H2, M1, M2 and Z1).

**The rule of this module (R6, R16, R17).** A file is replaced or deleted only while its SHA-256 is one that was
recorded when Setup put it there. A name of the manifest is used only when it stays below the program's folder and
no link or junction lies on the way to it. A shortcut is deleted only in the three folders where Setup writes them
and while it still names the program; the profile's copy only under its own name in the game's profiles folder; the
variable only while it holds the recorded value. So a record or a manifest edited to name another place deletes
nothing there.

**The manifest** (`manifest.json` in `setup_folder`) is the plan's: `schema`, `commit`, `date`, `files` {name:
SHA-256}, the names with "/" between the folders. While files are being put in place it has one key more,
`pending`: {"files": {name: [hashes]}}, the hashes a file may have by then. It is written before the first file. So
a run that was cut off half way is told apart from a folder with a person's own files: the next run knows both the
old and the new files as Setup's, goes on, and can even go on with a newer copy.

**What is about to be done** outside the program's folder is in the record before it is done, in the record's own
`pending` (`about_to`): the variable, the profile's copy, and what an update stops and has to build again. What stands
there counts as Setup's like what the record says; the step's result takes it out again (`settled`).

**What a person changed stays.** The new file is put beside it as `<name>.new`, which is recorded like any other;
the manifest then holds the new file's hash under the name itself too, so that a person who takes the new one is
back in step. A file that is the same in the new version as in the one installed before gets no `.new`: there is
nothing new to show, and a person who deleted the `.new` of an earlier update does not get it again. *Repair*
(`restore`) leaves a changed file too.

**Damage is no change of the person's.** A file of the manifest that is empty now or holds only zero bytes is what a
power cut leaves: it counts as gone. An update and *Repair* write it again, *Remove* deletes it. Only the manifest
makes it so: an empty file in a folder without one is somebody's.

**In place** (a Git clone, R19): no copy, no manifest, no update, and *Remove* deletes no file of the clone.

Every file is written under a second name first (`<name>.setup-tmp`: never an `.xml` name, since the game lists
those) and then moved over the old one in one step.

**A step** is `step(world, record, options)` and gives `checks.result`. It writes no record: what is to be recorded
comes back in the field `record`, whole values by their key (`shortcuts`, `env`, `profile_copy` = {"path",
"sha256"}). `skipped`: left out on purpose; `cause`: the sentence of a failure once more; `retry` false: trying again
cannot help. A step that finds its work done says "already", and "dry run" in a dry run.
"""
import datetime
import errno
import hashlib
import json
import ntpath
import re

from . import screens
from .checks import (BINDINGS, DASHBOARD, FFB, GUIDE, HOME_NAME, IN_THE_GAME, PARTS, disk, is_clone, own_place,
                     profile_folders, result, take_write_test, write_test)
from .world import DryWorld, is_full, join

ENV = "SCDASH_LIVE"
PROFILE = "MOZA.xml"
VERSION = "tools\\scinstall\\VERSION"
ENTRY = "tools/install.py"
OWN = ("install.cmd", ENTRY, "tools/scinstall/")        # Setup itself: *Remove* deletes these last
TEMP, NEW = ".setup-tmp", ".new"
DAMAGED = "damaged"                      # `seen` of a file of the manifest that is empty or holds only zeros

# What the parts write inside the program's folder; never copied, never in a manifest.
DATA = {DASHBOARD: "dashboard/data", FFB: "ffb/data", GUIDE: "guide/data", "bridge": "scsdk/bin"}
LEFT_OUT = (".git",) + tuple(DATA.values())
BROWSER_DATA = {DASHBOARD: ("browser",), GUIDE: ("guide", "guide-side")}       # under %LOCALAPPDATA%\scdash
CARGO_FOLDER = "scsdk-bridge-target"                                           # under %TEMP%, `tools/scsdk.py`
PLAIN_BUILDS = "scsdk-build-" + 16 * "[0-9a-f]"          # under %ProgramData%, what a build that was cut off left there

SETUP_LINK, CARDS_LINK = "Setup.lnk", "Button cards.lnk"
LINK_OF = {CARDS_LINK.lower(): BINDINGS, "start force feedback.lnk": FFB, "sc dashboard.lnk": DASHBOARD,
           "sc guide.lnk": GUIDE, "sc guide (side screen).lnk": GUIDE}
DESKTOP = "desktop"                      # `remove` takes this beside the parts: only the Desktop's shortcuts
SHELL_FOLDERS = "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Explorer\\Shell Folders"

# The script of each service, and how its answer to `status` and to `stop` begins when none runs.
STOPS = {DASHBOARD: ("dashboard\\scdash.py", "Not running"), FFB: ("ffb\\scffb.py", "scffb: no service is running")}
STATUS_S, STOP_S = 60, 120
BRIDGE_FILES = ("scsdk/sdk_manifest.json", "scsdk/bridge/")
LINES_OF_CHANGED = 8                     # this many files are named, then the rest is counted

PART_OF_NAME = re.compile(r'[^<>:"/\\|?*\x00-\x1f]*[^<>:"/\\|?*\x00-\x1f. ]')   # no "..", no "a:b", no "a."
SHA = re.compile(r"[0-9a-f]{64}")
STAMP = re.compile(r"([0-9a-f]{7,64}) (\S+)")


# -- paths ---------------------------------------------------------------------------------------

def tidy(path):
    return ntpath.normpath(path.replace("/", "\\"))


def under(path, folder):
    """Whether a path is a folder or lies below it."""
    return (tidy(path).lower() + "\\").startswith(tidy(folder).lower().rstrip("\\") + "\\")


def same(one, other):
    return tidy(one).lower() == tidy(other).lower()


def really(world, path):
    return tidy(world.real_path(tidy(path)))


def setup_folder(world):
    """Where the record, the manifest and the logs are."""
    return join(world.env("LOCALAPPDATA") or "", HOME_NAME, "setup")


def start_menu_folder(world):
    roaming = world.env("APPDATA") or join(world.env("USERPROFILE") or "", "AppData\\Roaming")
    return join(roaming, "Microsoft\\Windows\\Start Menu\\Programs\\SC MOZA")


def desktop_folders(world):
    """The Desktop, where Windows says it is (OneDrive may have moved it), and where it is otherwise."""
    said = world.reg_value(SHELL_FOLDERS, "Desktop")
    found = [said] if isinstance(said, str) and is_full(said) else []
    return found + [join(world.env("USERPROFILE") or "", "Desktop")]


def manifest_path(world):
    return join(setup_folder(world), "manifest.json")


def in_place(options):
    return bool(options.get("in_place"))


def program_folder(record, options):
    """The folder the parts run from: the home, or the clone."""
    return tidy(options["repo"] if in_place(options) else record["home"])


def live_folder(record, options):
    live = options.get("live") or record.get("live")
    return tidy(live) if live else None


def in_the_game(world, record, options, path):
    """Whether a folder is, or would be made, inside the game's own folder: only MOZA.xml goes there (R6)."""
    path, live = really(world, path), live_folder(record, options)
    names = tuple(path.lower().split("\\"))
    n = len(IN_THE_GAME)
    return bool(live and under(path, really(world, live))) or any(
        names[i:i + n] == IN_THE_GAME for i in range(len(names) - n + 1))


def files_of(world, root, left_out=()):
    """The files below a folder as "a/b.txt", sorted. No link is followed or named; the names in `left_out` and
    Python's `__pycache__` folders are passed over."""
    found, folders = [], [""]
    while folders:
        folder = folders.pop()
        for one in world.list_dir(join(root, folder.replace("/", "\\"))):
            name = folder + one
            path = join(root, name.replace("/", "\\"))
            if name.lower() in left_out or one.lower() == "__pycache__" or world.is_link(path):
                continue
            if world.is_dir(path):
                folders.append(name + "/")
            else:
                found.append(name)
    return sorted(found)


# -- the version ---------------------------------------------------------------------------------

def version(world, folder):
    """(commit, date) of a copy of the program, the date as GitHub wrote it; ("", "") when its VERSION is not
    filled in, as in a Git clone."""
    try:
        line = world.read_bytes(join(folder, VERSION)).decode("utf-8", "replace").strip()
    except OSError:
        return "", ""
    m = STAMP.fullmatch(line)
    return m.groups() if m and moment(m.group(2)) else ("", "")


def moment(date):
    try:
        when = datetime.datetime.fromisoformat(date)
    except (TypeError, ValueError):
        return None
    return when if when.tzinfo else when.replace(tzinfo=datetime.timezone.utc)


def dates_in_words(world, *dates):
    """Dates as the screens show them, "Dec 28, 2026", with the time when two of them are the same day; "?" for
    one that is not known."""
    here = world.now().tzinfo
    whens = [when and when.astimezone(here) for when in map(moment, dates)]
    known = [when.date() for when in whens if when]
    with_time = len(set(known)) < len(known)
    return ["?" if when is None else "%s %d, %d" % (when.strftime("%b"), when.day, when.year)
            + (when.strftime(", %I:%M %p").replace(", 0", ", ") if with_time else "") for when in whens]


# -- the manifest --------------------------------------------------------------------------------

def read_manifest(world):
    """The manifest, or None when there is none that can be used."""
    try:
        read = json.loads(world.read_bytes(manifest_path(world)))
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(read, dict) or read.get("schema") != 1 or not isinstance(read.get("files"), dict):
        return None
    pending = read.get("pending") if isinstance(read.get("pending"), dict) else None
    out = {"schema": 1, "commit": str(read.get("commit") or ""), "date": str(read.get("date") or ""),
           "files": {n: h for n, h in read["files"].items() if isinstance(h, str) and SHA.fullmatch(h)}}
    if pending:
        files = pending.get("files") if isinstance(pending.get("files"), dict) else {}
        out["pending"] = {"files": {n: [h for h in hashes if isinstance(h, str) and SHA.fullmatch(h)]
                                    for n, hashes in files.items() if isinstance(hashes, list)}}
    return out


def write_manifest(world, manifest):
    world.make_dir(setup_folder(world))
    data = (json.dumps(manifest, indent=1, ensure_ascii=False) + "\n").encode("utf-8")
    put(world, manifest_path(world), data, flush=True)


def ours(manifest):
    """{name in lower case: the hashes under which that file is Setup's own}."""
    found = {}
    if manifest:
        for name, one in manifest["files"].items():
            found.setdefault(name.lower(), set()).add(one)
        for name, hashes in manifest.get("pending", {}).get("files", {}).items():
            found.setdefault(name.lower(), set()).update(hashes)
    return found


def ours_beside(known, name):
    """The hashes under which `<name>.new` is Setup's own: also one that a cut-off run put there."""
    return known.get((name + NEW).lower(), set()) | known.get(name.lower(), set())


def marked(manifest, files):
    """The manifest while `files` {name: bytes} are being put in place."""
    manifest = manifest or {"schema": 1, "commit": "", "date": "", "files": {}}
    hashes = {name: list(known) for name, known in manifest.get("pending", {"files": {}})["files"].items()}
    for name, data in files.items():
        if sha(data) not in hashes.setdefault(name, []):
            hashes[name].append(sha(data))
    return dict(manifest, pending={"files": hashes})


def unfinished(manifest):
    """Whether files were being put in place when the run was cut off."""
    return bool(manifest and manifest.get("pending", {}).get("files"))


def sha(data):
    return hashlib.sha256(data).hexdigest()


def full_path(home, name):
    """A name of the manifest as a full path, or None for one that could lead out of the program's folder or into
    what the parts write."""
    parts = name.split("/")
    if not all(PART_OF_NAME.fullmatch(part) for part in parts):
        return None
    if any((name.lower() + "/").startswith(out + "/") for out in LEFT_OUT):
        return None
    return join(home, *parts)


def behind_a_link(world, home, name):
    """Whether a link or a junction lies between the program's folder and a name, or is that name."""
    path = home
    for part in name.split("/"):
        path = join(path, part)
        if world.is_link(path):
            return True
    return False


def seen(world, home, name, known=()):
    """The SHA-256 of a file of the program's folder; "" when nothing is there; None when it is nothing Setup
    may touch: a name that leads elsewhere, a link or something behind one, a folder. DAMAGED when `known`, the
    hashes under which it is Setup's own, were given and it is empty now or holds only zeros. Raises OSError."""
    path = full_path(home, name)
    if path is None or behind_a_link(world, home, name) or world.is_dir(path):
        return None
    if not world.is_file(path):
        return ""
    data = world.read_bytes(path)
    now = sha(data)
    return DAMAGED if known and now not in known and not data.strip(b"\0") else now


# -- what is about to be done --------------------------------------------------------------------

def pending(record):
    found = record.get("pending")
    return found if isinstance(found, dict) else {}


def note(options, **known):
    """Have the flow write these keys into the record now, before a step does what they say."""
    if options.get("note"):
        options["note"](known)


def about_to(record, options, **coming):
    """Write down what a step is about to do. A run that is cut off right after it, or right after the deed, leaves
    a record that knows of it."""
    note(options, pending={**pending(record), **coming})


def settled(record, key):
    """`pending` once more, for a step's result, without what is done or given up now."""
    return {"pending": {name: value for name, value in pending(record).items() if name != key}}


# -- writing and deleting ------------------------------------------------------------------------

def put(world, path, data, **ways):
    """Write a file under a second name and move it into place, so that nobody ever sees half of it. `ways`:
    `flush=True` for one that has to outlive a power cut."""
    temp = path + TEMP
    try:
        try:
            world.write_bytes(temp, data, new=True, **ways)
        except FileExistsError:                        # left by a run that was cut off, or a link with that name
            world.remove_file(temp)
            world.write_bytes(temp, data, new=True, **ways)
        world.replace(temp, path)
    except OSError as error:
        try:
            world.remove_file(temp)
        except OSError:
            pass
        raise type(error)(error.errno, error.strerror, path) from error


def delete(world, path, busy):
    """Delete a file, or a link itself. One that cannot be deleted goes into `busy`."""
    try:
        world.remove_file(path)
    except FileNotFoundError:
        pass
    except OSError:
        busy.append(path)


def delete_tree(world, folder, busy):
    """Delete a folder and what is in it. A link is taken away itself; what it leads to is not touched."""
    linked, held = world.is_link(folder), len(busy)
    if not linked and not world.is_dir(folder):
        return
    if dry(world):
        world.would("delete the folder %s and everything in it" % folder)
        return
    for name in [] if linked else world.list_dir(folder):
        path = join(folder, name)
        if world.is_link(path) or world.is_dir(path):
            delete_tree(world, path, busy)
        else:
            delete(world, path, busy)
    try:
        world.remove_dir(folder)
    except FileNotFoundError:
        pass
    except OSError:
        if linked:                                     # a link to a file
            delete(world, folder, busy)
        elif len(busy) == held:                        # else it is not empty because of what is named already
            busy.append(folder)


def drop_empty_folders(world, home, names):
    """Remove the folders the names were in, from the innermost out, each only when it is empty."""
    folders = {name.rsplit("/", i)[0] for name in names if full_path(home, name)
               for i in range(1, name.count("/") + 1)}
    for folder in sorted(folders, key=lambda f: -f.count("/")):
        path = full_path(home, folder)
        if world.is_dir(path) and not behind_a_link(world, home, folder) and not world.list_dir(path):
            try:
                world.remove_dir(path)
            except OSError:                            # someone's current folder; it is empty, and that is all
                pass


# -- what a step gives back ----------------------------------------------------------------------

def dry(world):
    return isinstance(world, DryWorld)


def done(world, step, words, /, **fields):
    return result(step, True, None, "dry run" if dry(world) else words, **fields)


def failed(step, sentence, words="", /, **fields):
    return result(step, False, None, words, sentence, cause=sentence, **fields)


def not_done(step, words, /, sentence=None, **fields):
    """Left out on purpose. With a sentence, there is something the person has to know."""
    out = result(step, True, None, words, skipped=True, **fields)
    return dict(out, sentence=sentence)


def blocked(world, step, error, home):
    """A file of the program's folder could not be read or written."""
    path = error.filename or home
    words = "%s: %s" % (type(error).__name__, path)
    if error.errno == errno.ENOSPC:
        room = disk(world, home)["fields"]
        return failed(step, "S4", words, **{name: room[name] for name in ("need", "drive", "free", "other")})
    if not can_write(world, home):
        return failed(step, "S11.home", words, folder=home)
    return failed(step, "S7", words, file=path)


def can_write(world, folder):
    try:
        write_test(world, folder)
    except OSError:
        return False
    return True


def step_failed(step, error, **fields):
    return failed(step, "S12", str(error), step=screens.TEXTS["step." + step], line=error.strerror or str(error),
                  **fields)


# -- H1: the copy --------------------------------------------------------------------------------

def refused(world, record, options, home, source):
    """Why the program cannot go into a folder, as (sentence, words, fields), or None."""
    if not is_full(home) or in_the_game(world, record, options, home):
        return "S11.home", "not a full path, or inside the game's folder", {"folder": home}
    if is_clone(world, home):
        return "home.taken", "a Git clone", {"folder": home, "file": ".git"}
    if under(really(world, home), really(world, source)) and not same(really(world, home), really(world, source)):
        return "home.same", "inside the downloaded folder", {}
    return None


def copy_program(world, record, options):
    """H1. Every file of the source is in the home with the same SHA-256, and in the manifest."""
    if in_place(options):
        return not_done("H1", "a Git clone is used where it is")
    home, source = tidy(record["home"]), tidy(options["source"])
    why = refused(world, record, options, home, source)
    if why:
        return failed("H1", why[0], why[1], retry=False, **why[2])
    manifest = read_manifest(world)
    try:
        if same(really(world, home), really(world, source)):
            return started_from_home(world, home, manifest)
        stamp = version(world, source)
        if manifest and not unfinished(manifest) and world.is_file(full_path(home, ENTRY)) \
                and stamp != (manifest["commit"], manifest["date"]):
            return done(world, "H1", "already: another version is installed, and an update is asked for first")
        files = {name: world.read_bytes(full_path(source, name)) for name in files_of(world, source, LEFT_OUT)}
        if manifest is None:
            for name, data in files.items():
                if seen(world, home, name) not in ("", sha(data)):
                    return failed("H1", "home.taken", "no manifest, and %s is another file" % name, retry=False,
                                  folder=home, file=name)
        return bring_over(world, "H1", home, files, stamp, manifest)
    except OSError as error:
        return blocked(world, "H1", error, home)


def started_from_home(world, home, manifest):
    """H1 when Setup runs from the home itself: nothing to copy from."""
    if manifest is None:
        return failed("H1", "home.same", "the home has no manifest", retry=False)
    if unfinished(manifest):
        return failed("H1", "again.cut_off", "the manifest is marked as unfinished", retry=False)
    for name in manifest["files"]:                     # a person who took the new form of a file deletes its `.new`
        if not name.endswith(NEW) and seen(world, home, name) == "":
            return failed("H1", "S7", "gone since it was copied", file=full_path(home, name))
    return done(world, "H1", "already")


def bring_over(world, step, home, files, stamp, manifest):
    """Make the home hold `files` {name: bytes}, the version `stamp`, by the cases of section 8.3. `kept` in the
    result: the files a person changed, whose new form lies beside them. Raises OSError."""
    known = ours(manifest)
    before = {name.lower(): one for name, one in (manifest or {"files": {}})["files"].items()}
    recorded, writing, kept, linked = {}, {}, [], []
    for name, data in files.items():
        new, mine = sha(data), known.get(name.lower(), ())
        now = seen(world, home, name, mine)
        recorded[name] = new
        if now is None:
            linked.append(name)
            del recorded[name]
        elif now in ("", DAMAGED) or now in mine:
            if now != new:
                writing[name] = data
        elif now != new:
            beside = seen(world, home, name + NEW, ours_beside(known, name))
            if before.get(name.lower()) == new:        # nothing new since: one that lies there already stays Setup's
                if beside not in ("", None) and (beside == new or beside in ours_beside(known, name)):
                    recorded[name + NEW] = beside
                continue
            kept.append(name)
            if beside in ("", DAMAGED, new) or beside in ours_beside(known, name):
                recorded[name + NEW] = new
                if beside != new:
                    writing[name + NEW] = data
    staying = {name.lower() for name in recorded}      # a file that only changed the case of its name stays
    passed = [low for low in known if low not in staying]
    gone = [low for low in passed if seen(world, home, low, known[low]) in {DAMAGED, *known[low]}]
    final = {"schema": 1, "commit": stamp[0], "date": stamp[1], "files": dict(sorted(recorded.items()))}
    fields = {"kept": kept, "written": len(writing), "deleted": len(gone),
              "left": [line(world, "left.other", full_path(home, name) or name) for name in linked]}
    if not writing and not gone and final == manifest:
        return done(world, step, "already", **fields)
    if dry(world):
        world.would("put %d files in %s" % (len(writing), home))
        if gone:
            world.would("delete %d files there that this version does not have" % len(gone))
        return done(world, step, "", **fields)

    world.make_dir(home)
    marking = marked(manifest, files)
    if marking != manifest:
        write_manifest(world, marking)
    made = {home}
    for name, data in writing.items():
        path = full_path(home, name)
        if ntpath.dirname(path) not in made:
            world.make_dir(ntpath.dirname(path))
            made.add(ntpath.dirname(path))
        put(world, path, data)
    for low in passed:
        path = full_path(home, low)
        if low in gone:
            world.remove_file(path)
        if path and world.is_file(path + TEMP) and not behind_a_link(world, home, low + TEMP):
            world.remove_file(path + TEMP)             # left by a run that was cut off
    drop_empty_folders(world, home, passed)
    for name in writing:                               # an antivirus may take a new file away again
        if seen(world, home, name) != recorded[name]:
            raise FileNotFoundError(errno.ENOENT, "gone right after it was written", full_path(home, name))
    write_manifest(world, final)
    return done(world, step, "%d files written, %d deleted, %d kept" % (len(writing), len(gone), len(kept)), **fields)


# -- the update ----------------------------------------------------------------------------------

def update_needed(world, record, options):
    """Whether the source is newer than what is installed: `newer`; `installed` and `offered` are the two dates as
    words. Not ok when an update was cut off and this copy cannot finish it."""
    if in_place(options):
        return result("update", True, None, "a Git clone", newer=False, installed="", offered="")
    home, source, manifest = tidy(record["home"]), tidy(options["source"]), read_manifest(world)
    if manifest is None or not manifest["files"]:
        return result("update", True, None, "nothing is installed yet", newer=False, installed="", offered="")
    here = same(really(world, home), really(world, source))
    stamp = version(world, source)
    installed, offered = dates_in_words(world, manifest["date"], stamp[1])
    have, offer = moment(manifest["date"]), moment(stamp[1])
    newer = not here and offer is not None and (have is None or offer > have)
    fields = {"newer": newer, "installed": installed, "offered": offered}
    if unfinished(manifest) and not newer:
        return failed("update", "again.cut_off", "the manifest is marked as unfinished", retry=False, **fields)
    out = result("update", True, None, "installed %s, offered %s" % (manifest["date"] or "?", stamp[1] or "?"),
                 **fields)
    return out if newer or here else dict(out, sentence="again.not_newer")


def update(world, record, options):
    """Bring the home to the source's version. The services of the installed parts are stopped and not started
    again: `stopped` names them. `rebuild_bridge`: the bridge was built and its source is another now. Both are in
    the record before the first service is stopped, so that a run that was cut off anywhere, also after its last
    file, still gives them."""
    needed = update_needed(world, record, options)
    if not needed["ok"]:
        return needed
    before = pending(record).get("update")
    before = before if isinstance(before, dict) else {}
    stopped = before.get("stopped") if isinstance(before.get("stopped"), list) else []
    todo = {"stopped": [part for part in STOPS if part in stopped], "bridge": before.get("bridge") is True}
    if not needed["fields"]["newer"]:
        needed["fields"].update(stopped=todo["stopped"], rebuild_bridge=todo["bridge"],
                                record=settled(record, "update"))
        return dict(needed, sentence=None) if before else needed       # the files were all there when it was cut off
    home, source = tidy(record["home"]), tidy(options["source"])
    why = refused(world, record, options, home, source)
    if why:
        return failed("update", why[0], why[1], retry=False, **why[2])
    manifest = read_manifest(world)
    try:
        files = {name: world.read_bytes(full_path(source, name)) for name in files_of(world, source, LEFT_OUT)}
        bridge = [{n: h for n, h in one.items() if n.lower().startswith(BRIDGE_FILES) and not n.endswith(NEW)}
                  for one in (manifest["files"], {name: sha(data) for name, data in files.items()})]
        todo["bridge"] = todo["bridge"] or record.get("bridge") == "built" and bridge[0] != bridge[1]
        now = running(world, record, options, home)
        todo["stopped"] = [part for part in STOPS if part in todo["stopped"] or part in now]
        about_to(record, options, update=todo)
        fault = stop_services(world, record, options, home, todo["stopped"])
        if fault:
            return fault
        out = bring_over(world, "update", home, files, version(world, source), manifest)
    except OSError as error:
        return blocked(world, "update", error, home)
    if out["ok"]:
        out["fields"]["record"] = settled(record, "update")
    out["fields"].update(stopped=todo["stopped"], installed=needed["fields"]["installed"],
                         offered=needed["fields"]["offered"], rebuild_bridge=todo["bridge"])
    return out


def ask_services(world, record, options, home, word, seconds):
    """Say a word to the service of each installed part: (part, script, the answer, whether it says that none ran)."""
    live = live_folder(record, options)
    for part, (script, nothing) in STOPS.items():
        path = join(home, script)
        if (record.get("parts") or {}).get(part) and world.is_file(path):
            ran = world.run([options["python"], "-X", "utf8", path, word], seconds, env={ENV: live} if live else None,
                            changes=word != "status", cwd=home)
            yield part, script, ran, ran.code == 0 and ran.out.lstrip().startswith(nothing)


def running(world, record, options, home):
    """The parts whose service runs. One that cannot be told counts as one: it is started again after the update."""
    return [part for part, _, _, none in ask_services(world, record, options, home, "status", STATUS_S) if not none]


def stop_services(world, record, options, home, stopped):
    """Stop the services of the installed parts; one that ran after all goes into `stopped`. Gives the failed result,
    or None."""
    for part, script, ran, none in ask_services(world, record, options, home, "stop", STOP_S):
        if ran.code != 0:
            words = (ran.out.strip().split("\n") or [""])[-1] or ran.why or "exit code %s" % ran.code
            return failed("update", "S12", words, step=ntpath.basename(script) + " stop", line=words)
        if not none and part not in stopped:
            stopped.append(part)
    return None


# -- U2: the program's files, in *Repair* --------------------------------------------------------

def look_over(world, home, manifest):
    """The files of the manifest that are not as Setup put them there: (gone or damaged, changed by the person). A
    `.new` that is gone is no fault: the person took it, or did not want it."""
    broken, changed, known = [], [], ours(manifest)
    for name, one in sorted(manifest["files"].items()):
        mine = known[name.lower()]
        now = seen(world, home, name, mine)
        if now in ("", DAMAGED):
            broken += [] if name.endswith(NEW) else [name]
        elif now is None or now not in mine:
            changed.append(name)
    return broken, changed


def whole_setup(world, record):
    """Whether the Setup in the program's folder can run: none of its own files is gone or damaged."""
    home, manifest = tidy(record["home"]), read_manifest(world)
    if not world.is_file(full_path(home, ENTRY)):
        return False
    try:
        broken = look_over(world, home, manifest)[0] if manifest else []
        return not any(name.lower().startswith(OWN) for name in broken)
    except OSError:
        return False


def restore(world, record, options):
    """U2. The program's files are as Setup put them there. One that is gone or damaged is put back, when the copy
    this runs from has the very same file; else it is named, and the person is told where to get it. One that the
    person changed is named and left (R16)."""
    if in_place(options):
        return not_done("U2", "a Git clone is used where it is")
    home, source, manifest = tidy(record["home"]), tidy(options["source"]), read_manifest(world)
    here = same(really(world, home), really(world, source))
    if manifest is None or not manifest["files"]:      # its list is gone: only a whole copy can make it again
        if here:
            return not_done("U2", "no manifest", "repair.lost")
        return dict(copy_program(world, record, options), id="U2")
    if unfinished(manifest):
        return not_done("U2", "the manifest is marked as unfinished", "again.cut_off")
    try:
        broken, changed = look_over(world, home, manifest)
        back = {}
        for name in [] if here else broken:
            path = full_path(source, name)
            data = world.read_bytes(path) if world.is_file(path) else b""
            if sha(data) == manifest["files"][name]:
                back[name] = data
        for name, data in back.items():
            world.make_dir(ntpath.dirname(full_path(home, name)))
            put(world, full_path(home, name), data)
        for name in [] if dry(world) else back:        # an antivirus may take a new file away again
            if seen(world, home, name) != manifest["files"][name]:
                raise FileNotFoundError(errno.ENOENT, "gone right after it was written", full_path(home, name))
    except OSError as error:
        return blocked(world, "U2", error, home)
    lost = [name for name in broken if name not in back]
    left = (named(world, home, list(back), "repair.back", "repair.back_more")
            + named(world, home, lost, "repair.gone", "repair.gone_more")
            + named(world, home, changed, "left.changed", "left.more"))
    if changed:
        left.append(screens.render("repair.changed"))
    words = "%d put back, %d missing or damaged, %d changed" % (len(back), len(lost), len(changed))
    if lost:
        return not_done("U2", words, "repair.lost", left=left)
    return done(world, "U2", words if back or changed else "already", left=left)


def named(world, home, names, one, more):
    """A line for each of the first few files, and one that counts the rest."""
    lines = [line(world, one, full_path(home, name) or name) for name in names[:LINES_OF_CHANGED]]
    return lines + ([line(world, more, count=len(names) - LINES_OF_CHANGED)] if len(names) > LINES_OF_CHANGED else [])


# -- H2: the variable ----------------------------------------------------------------------------

def tell_where_the_game_is(world, record, options):
    """H2. The user's variable SCDASH_LIVE names the game's folder."""
    live, own = live_folder(record, options), own_place(program_folder(record, options))
    if live is None:
        return not_done("H2", "no folder of the game is known")
    if own and same(own, live):
        return done(world, "H2", "already: the program is in the game's own folder")
    now = world.user_env(ENV)
    known = {"env": {**(record.get("env") or {}), ENV: live}, **settled(record, "env")}
    if isinstance(now, str) and now and same(now, live):
        if now in values_of(record) - {(record.get("env") or {}).get(ENV)}:       # set by a run that was cut off then
            return done(world, "H2", "already", record=known)
        return done(world, "H2", "already")
    about_to(record, options, env={ENV: live})
    try:
        world.set_user_env(ENV, live)
    except OSError as error:
        return step_failed("H2", error, record=settled(record, "env"))
    return done(world, "H2", "set", record=known)


def values_of(record):
    """The values of SCDASH_LIVE that are Setup's: the recorded one, and one that it was about to set."""
    found = [one.get(ENV) for one in (record.get("env"), pending(record).get("env")) if isinstance(one, dict)]
    return {one for one in found if isinstance(one, str)}


# -- M1: the profile's copy ----------------------------------------------------------------------

def profile_path(live):
    return join(live, *IN_THE_GAME, PROFILE)


def another_copy(world, folder):
    """A MOZA.xml in a folder below the game's profiles: the game lists those too, so a second one of ours would
    show twice (R7). Folders whose name starts with a dot are passed over, as the game does [inferred]."""
    folders = [folder]
    while folders:
        above = folders.pop()
        for name in world.list_dir(above):
            below = join(above, name)
            if name.startswith(".") or not world.is_dir(below):
                continue
            if world.is_file(join(below, PROFILE)):
                return join(below, PROFILE)
            if not world.is_link(below):
                folders.append(below)
    return None


def copy_profile(world, record, options):
    """M1. MOZA.xml is in the game's profiles folder, unless one that is not Setup's own copy is there."""
    live, repo = live_folder(record, options), program_folder(record, options)
    if live is None:
        return not_done("M1", "no folder of the game is known")
    path = profile_path(live)
    folder, game = ntpath.dirname(path), join(live, *IN_THE_GAME[:3])
    if under(really(world, repo), really(world, folder)):
        return done(world, "M1", "already: the program itself is in the game's profiles folder")
    origin = profile_to_copy(world, record, options, repo)
    try:
        data = world.read_bytes(origin)
    except OSError as error:
        return failed("M1", "S7", type(error).__name__, file=origin)
    mine, now = profile_hashes(record).get(path.lower(), (path, set()))[1], None
    known = {"profile_copy": {"path": path, "sha256": sha(data)}, **settled(record, "profile_copy")}
    try:
        if world.is_link(path):
            return not_done("M1", "a link is there", "again.foreign_profile")
        if world.is_file(path):
            now = sha(world.read_bytes(path))
            if now == sha(data) and mine:
                take_profiles(world, record, options, [], [], but=path)
                return done(world, "M1", "already", record=known)
            if now == sha(data):                       # the person put it there, so it stays theirs
                return done(world, "M1", "already: the same file was there before")
            if now not in mine:
                return not_done("M1", "another %s is there" % PROFILE, "again.foreign_profile")
        elif not world.is_dir(game):
            return failed("M1", "M1.no_folder", "no " + game)
        else:
            other = another_copy(world, folder)
            if other:
                return not_done("M1", "another one: " + other, "again.foreign_profile")
        about_to(record, options, profile_copy={**known["profile_copy"], "before": now})
        world.make_dir(folder)
        put(world, path, data)
    except OSError as error:                           # where nothing of ours is, one the person copies is theirs
        return failed("M1", "S11.game", "%s: %s" % (type(error).__name__, error.filename), folder=folder,
                      record={"pending": pending(record)} if world.is_file(path) else settled(record, "profile_copy"))
    take_profiles(world, record, options, [], [], but=path)              # an earlier copy, in another channel's folder
    return done(world, "M1", "copied", record=known)


def profile_to_copy(world, record, options, repo):
    """The MOZA.xml that M1 copies: the program's own. In a dry run the program's folder does not have it yet, or
    has the old one, so it is the one that would be there by then: the source's, unless the person changed theirs."""
    own, source = join(repo, PROFILE), join(tidy(options["source"]), PROFILE)
    if dry(world) and not in_place(options) and world.is_file(source):
        mine = ours(read_manifest(world)).get(PROFILE.lower(), ())
        if seen(world, repo, PROFILE, mine) in ("", DAMAGED, *mine):
            return source
    return own


def profile_hashes(record):
    """{path in lower case: (path, the hashes under which the MOZA.xml there is Setup's own copy)}: the recorded one,
    and one that it was about to put there, or in its place."""
    found = {}
    for copied in (record.get("profile_copy"), pending(record).get("profile_copy")):
        if isinstance(copied, dict) and isinstance(copied.get("path"), str):
            path = tidy(copied["path"])
            hashes = found.setdefault(path.lower(), (path, set()))[1]
            hashes.update(one for one in (copied.get("sha256"), copied.get("before")) if isinstance(one, str))
    return found


def take_profiles(world, record, options, left, busy, but=""):
    """Delete the profile's copies, all `but` the one at that path. Gives what the record holds from now on."""
    known, held = profile_hashes(record), len(busy)
    put_there = profile_hashes({"profile_copy": record.get("profile_copy")})
    for low, (path, hashes) in known.items():
        if low != but.lower():
            take_profile(world, record, options, path, hashes, low in put_there, left, busy)
    return {} if len(busy) > held else {"profile_copy": None, **settled(record, "profile_copy")}


def take_profile(world, record, options, path, hashes, was_put, left, busy):
    """Delete a copy of the profile while it is still that. `was_put`: it was there for sure, so a file that is
    another one now was changed; else the person may have put theirs there before Setup did, and nothing is said."""
    named = tuple(path.lower().split("\\"))[-len(IN_THE_GAME) - 1:] == IN_THE_GAME + (PROFILE.lower(),)
    clone = in_place(options) and under(really(world, path), really(world, program_folder(record, options)))
    if not is_full(path) or not named or clone or world.is_link(path):
        left.append(line(world, "left.other", path))
        return
    try:
        if world.is_file(path + TEMP):
            world.remove_file(path + TEMP)
        if world.is_file(path):
            if sha(world.read_bytes(path)) in hashes:
                delete(world, path, busy)
            elif was_put:
                left.append(line(world, "left.changed", path))
    except OSError:
        busy.append(path)


# -- M2 and Z1: the shortcuts --------------------------------------------------------------------

def names_place(world, link, place):
    """Whether a shortcut names a folder, or something in it, as what it starts, in its arguments or as the folder
    it starts in. A `.lnk` holds these as text, in Unicode or in the PC's own code page. Raises OSError."""
    data, place = world.read_bytes(link), tidy(place)
    inside = re.compile(re.escape(place.lower()) + r'(?=[\\"\x00]|$)')
    whole = (chr(len(place)) + place).lower()          # a text in Unicode has its length in front, and no end mark
    for coding, start in (("utf-16-le", 0), ("utf-16-le", 1), ("utf-8", 0), ("mbcs", 0)):
        try:
            text = data[start:].decode(coding, "replace").replace("/", "\\").lower()
        except LookupError:                            # "mbcs" is Windows' alone
            continue
        if inside.search(text) or whole in text:
            return True
    return False


def shortcut(world, record, options, step, name, target, about, folder):
    """A shortcut in the Start menu's SC MOZA folder."""
    path = join(start_menu_folder(world), name)
    listed = [one for one in record.get("shortcuts") or [] if isinstance(one, str)]
    fields = {} if any(same(one, path) for one in listed) else {"record": {"shortcuts": listed + [path]}}
    try:
        if world.is_file(path) and names_place(world, path, target):
            return done(world, step, "already", **fields)
        note(options, **fields.get("record", {}))      # before it is there: a name with nothing behind it does no harm
        world.make_dir(start_menu_folder(world))
        world.write_shortcut(path, target, folder=folder, description=screens.TEXTS[about])
    except OSError as error:
        return step_failed(step, error)
    return done(world, step, "written", **fields)


def cards_shortcut(world, record, options):
    """M2."""
    return shortcut(world, record, options, "M2", CARDS_LINK, join(program_folder(record, options), "cards"),
                    "link.cards", None)


def setup_shortcut(world, record, options):
    """Z1. It does not start in the program's folder: a window that stands in a folder keeps *Remove*, which is
    started from this very shortcut, from taking that folder away."""
    return shortcut(world, record, options, "Z1", SETUP_LINK, join(program_folder(record, options), "Install.cmd"),
                    "link.setup", world.env("USERPROFILE"))


# -- removing ------------------------------------------------------------------------------------

def line(world, text_id, path=None, **fields):
    """A finished line of what stays and why."""
    return screens.render(text_id, **fields, **({} if path is None else {"path": world.shown(path)}))


def remove(world, record, options, parts, keep_data):
    """Take away what Setup put on the PC, each thing only while it is still what was recorded (R17).

    `parts`: None or all four for everything; else only what belongs to those parts, or "desktop" for the Desktop's
    shortcuts, and the program stays. `keep_data`: the settings, recordings and the Guide's data stay. The parts'
    logon tasks and services are `parts.undo`'s, before this. In the result, `left` says what stays and why, one
    finished line each, and `record` what the record holds from now on.

    Setup itself goes last, its shortcut in the Start menu first of it: until then the way to finish a removal that was
    cut off, or that met a file in use, is the one the person knows. From there on it is a downloaded `Install.cmd`."""
    everything = parts is None or set(parts) >= set(PARTS)
    chosen = set(PARTS) if everything else set(parts)
    home, left, busy, new = program_folder(record, options), [], [], {}
    clone = in_place(options) or is_clone(world, home)
    setup_link = join(start_menu_folder(world), SETUP_LINK)
    listed = [tidy(one) for one in record.get("shortcuts") or [] if isinstance(one, str)]
    last = [one for one in listed if everything and same(one, setup_link)]
    stay = take_shortcuts(world, [one for one in listed if one not in last], home, everything, chosen, left, busy)
    if BINDINGS in chosen:
        new.update(take_profiles(world, record, options, left, busy))
    if everything:
        new.update(take_variable(world, {**record, **new}, left, busy))
        take_write_tests(world, live_folder(record, options), home, busy)
    names, known, changed = {}, {}, []
    if everything and not clone:
        names, known = program_names(read_manifest(world))
        if dry(world):
            world.would("delete the program's %d files in %s" % (len(names), home))
        changed += take_files(world, home, [low for low in names if not low.startswith(OWN)], names, known, left, busy)
        take_compiled(world, home, names, busy)
    if not clone and not keep_data:
        take_data(world, home, [DATA[part] for part in DATA if everything or part in chosen], left, busy)
        take_browser_data(world, everything, chosen, options.get("windows_stay") or (), busy)
    if everything and not clone and is_full(world.env("TEMP") or ""):
        delete_tree(world, join(world.env("TEMP"), CARGO_FOLDER), busy)
    if everything and not clone and is_full(world.env("ProgramData") or ""):
        for folder in world.folders_like(world.env("ProgramData"), PLAIN_BUILDS):
            delete_tree(world, folder, [])             # one that is another person's stays, and holds up nothing
    if names and not dry(world):
        drop_empty_folders(world, home, names)
    if not busy:
        last = take_shortcuts(world, last, home, everything, chosen, left, busy)
    new["shortcuts"] = stay + last
    if everything and not clone and not busy:
        changed += take_files(world, home, [low for low in names if low.startswith(OWN)], names, known, left, busy)
        if not dry(world):
            drop_empty_folders(world, home, names)
    left += named(world, home, changed, "left.changed", "left.more")
    if everything and not clone and not busy:
        finish_home(world, home, keep_data, left, busy)
    if busy:
        return failed("remove", "remove.busy", "; ".join(busy), file=busy[0], left=left, record=new)
    return done(world, "remove", "removed", left=left, record=new)


def take_shortcuts(world, listed, home, everything, chosen, left, busy):
    """Delete those of the recorded shortcuts that are the chosen parts'. Gives those that stay in the record."""
    menu, desktops, stay = start_menu_folder(world), desktop_folders(world), []
    for path in listed:
        folder, name = ntpath.split(path)
        on_desktop = any(same(folder, one) for one in desktops)
        if not (everything or LINK_OF.get(name.lower()) in chosen or DESKTOP in chosen and on_desktop):
            stay.append(path)
            continue
        place = on_desktop or same(folder, menu) or under(folder, home)
        if not is_full(path) or not place or not name.lower().endswith(".lnk") or world.is_link(path):
            left.append(line(world, "left.other", path))
            continue
        held = len(busy)
        try:
            if world.is_file(path) and not names_place(world, path, home):
                left.append(line(world, "left.changed", path))
            elif world.is_file(path):
                delete(world, path, busy)
        except OSError:
            busy.append(path)
        if len(busy) > held:
            stay.append(path)
    if everything and world.is_dir(menu) and not world.list_dir(menu):
        try:
            world.remove_dir(menu)
        except OSError:
            pass
    return stay


def take_variable(world, record, left, busy):
    """Remove SCDASH_LIVE while it holds what Setup put there. Gives what the record holds from now on."""
    mine, now = values_of(record), world.user_env(ENV)
    if now is not None and now in mine:
        try:
            world.remove_user_env(ENV)
        except OSError:
            busy.append(ENV)
            return {}
    elif now is not None and mine:
        left.append(line(world, "left.variable"))
    return {"env": {name: value for name, value in (record.get("env") or {}).items() if name != ENV},
            **settled(record, "env")}


def take_write_tests(world, live, home, busy):
    """Delete the empty file that a write test left when it was cut off."""
    for folder in (profile_folders(live) if live else []) + [home]:
        try:
            take_write_test(world, folder)
        except OSError:
            busy.append(folder)


def program_names(manifest):
    """The manifest's files as {name in lower case: name}, and the hashes under which each is Setup's own."""
    known = ours(manifest)
    names = {low: low for low in known}
    names.update((name.lower(), name) for name in (manifest or {"files": ()})["files"])
    return names, known


def take_files(world, home, chosen, names, known, left, busy):
    """Delete the `chosen` of the program's files, each while it is unchanged or damaged, and what a cut-off run left
    beside them. Gives the ones that stay because the person changed them."""
    changed = []
    for low, name in sorted((low, names[low]) for low in chosen):
        path = full_path(home, name)
        try:
            now = seen(world, home, name, known[low])
            if now is None:
                left.append(line(world, "left.other", path or name))
                continue
            beside = seen(world, home, name + NEW, ours_beside(known, name))
            if now and now != DAMAGED and now not in known[low]:
                changed.append(name)
            elif now and not dry(world):
                delete(world, path, busy)
            if beside and (beside == DAMAGED or beside in ours_beside(known, name)) and not dry(world):
                delete(world, path + NEW, busy)
            if world.is_file(path + TEMP) and not world.is_link(path + TEMP) and not dry(world):
                delete(world, path + TEMP, busy)
        except OSError:
            busy.append(path)
    return changed


def take_compiled(world, home, names, busy):
    """Delete what Python made of the program's scripts: `__pycache__/x.cpython-315.pyc` for a recorded `x.py`."""
    if dry(world):
        return
    scripts = {}
    for low in names:
        folder, _, name = low.rpartition("/")
        if name.endswith(".py"):
            scripts.setdefault(folder, set()).add(name[:-3])
    for folder, stems in scripts.items():
        inside = (folder + "/" if folder else "") + "__pycache__"
        path = full_path(home, inside)
        if path is None or behind_a_link(world, home, inside) or not world.is_dir(path):
            continue
        for name in world.list_dir(path):
            low = name.lower()
            if low.endswith(".pyc") and low.split(".")[0] in stems and world.is_file(join(path, name)):
                delete(world, join(path, name), busy)
        if not world.list_dir(path):
            try:
                world.remove_dir(path)
            except OSError:
                pass


def take_data(world, home, names, left, busy):
    """Delete folders the parts write into. One that is a link is taken away itself; one behind a link is left."""
    for name in names:
        path = join(home, name.replace("/", "\\"))
        if behind_a_link(world, home, name.rpartition("/")[0]):
            left.append(line(world, "left.other", path))
        else:
            delete_tree(world, path, busy)


def take_browser_data(world, everything, chosen, stay, busy):
    """The browser profiles of the two windows: they hold the windows' places. `stay`: the parts whose window another
    copy of the program opens too."""
    if not world.env("LOCALAPPDATA"):
        return
    folder = join(world.env("LOCALAPPDATA"), "scdash")
    if everything and not stay:
        delete_tree(world, folder, busy)
    elif not world.is_link(folder):
        for part in BROWSER_DATA:
            for name in BROWSER_DATA[part] if part in chosen and part not in stay else ():
                delete_tree(world, join(folder, name), busy)
        if everything and world.is_dir(folder) and not world.list_dir(folder):
            delete_tree(world, folder, busy)


def finish_home(world, home, keep_data, left, busy):
    """The program's folder itself, when nothing is in it any more, and the manifest."""
    if dry(world) or busy:
        return
    if world.is_dir(home):
        data = [name for name in DATA.values() if world.is_dir(join(home, name.replace("/", "\\")))]
        if keep_data and data:
            left.append(line(world, "left.data", home))
        if files_of(world, home, LEFT_OUT) or world.list_dir(home) and not data:
            left.append(line(world, "left.folder", home))
        if world.is_link(home):
            left.append(line(world, "left.other", home))
        elif not world.list_dir(home):
            try:
                world.remove_dir(home)
            except OSError:
                left.append(line(world, "left.empty", home))
    for path in (manifest_path(world) + TEMP, manifest_path(world)):
        if world.is_file(path):
            delete(world, path, busy)


def data_size(world, record, options):
    """How many bytes the parts have written in the program's folder; what a link leads to is not counted."""
    home = program_folder(record, options)
    return sum(folder_size(world, join(home, name.replace("/", "\\"))) for name in DATA.values()
               if not behind_a_link(world, home, name))


def folder_size(world, folder):
    """The bytes of the files below a folder; what a link leads to is not counted."""
    size = 0
    for one in [] if world.is_link(folder) else files_of(world, folder):
        try:
            size += world.file_size(join(folder, one.replace("/", "\\")))
        except OSError:                                # a log that is just being replaced
            pass
    return size


STEPS = {"H1": copy_program, "H2": tell_where_the_game_is, "M1": copy_profile, "M2": cards_shortcut,
         "Z1": setup_shortcut}

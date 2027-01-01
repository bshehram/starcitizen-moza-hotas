"""Puts our pages, keys and dials into the Stream Deck profile of Cloud Imperium Games' StarDeck, and takes them out.

    python deck/layout.py check     what would be written, one line a cell; writes nothing
    python deck/layout.py apply     backs the profile up, then writes deck/layout.json into it
    python deck/layout.py undo      puts the newest backup back, whole: one step back, whatever that step was
    python deck/layout.py remove    takes our pages, keys and dials out, and leaves everything else as it is now

Exit codes: 0 the profile matches (or the work is done), 10 `check` found something to write, 2 refused and nothing
written, 1 the work failed and the profile is as it was (or the message says what to run).

`--profiles-dir <folder>` works on another `ProfilesV3` folder, such as a copy, and `--plugins-dir` names the plugins
folder when it is not beside it. Without them: the Stream Deck app's own folders under %APPDATA%.

The profile is the user's own data. So `apply`, `undo` and `remove` refuse while the game runs, and on the app's own folder while
the app runs (it rewrites these files); a cell this tool did not make is never written over; and the changed profile is
built as a whole beside the old one, checked, and only then moved into its place.

What is known of the files was read on 2027-01-01 from a profile the app (8.0) wrote: compact JSON with sorted names,
UTF-8, no line end; a page is a folder named by an upper-case UUID, listed in lower case in the top manifest.

A cell of deck/layout.json is one of three: `stroke`, a key or dial of our plugin, its settings as written; `copy`, one
of the user's own StarDeck cells, as it is at that moment; `goto`, the app's own "Go to Page" key with a picture from
deck/imgs/. Our pages are opened by `goto` and not by StarDeck's page tab, because StarDeck 1.0.0 opens no page past
its own nine.

The requirements L-R1 to L-R8 that the comments name are this tool's; `test_layout.py` has a test named for each.
"""
import argparse
import base64
import copy
import csv
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
LAYOUT_FILE = HERE / "layout.json"
PICTURES = HERE / "imgs"                       # the pictures of the `goto` keys, 144 x 144 PNG
DATA_DIR = HERE / "data"                       # git-ignored: backup/ and undone/ hold copies of the user's profile

MATCHES, FAILED, REFUSED, WOULD_CHANGE = 0, 1, 2, 10
GAME, APP = "starcitizen.exe", "streamdeck.exe"

CONTROLLER = {"key": "Keypad", "dial": "Encoder"}
SIZE = {"key": (9, 4), "dial": (6, 1)}         # columns and rows of the Stream Deck + XL
GO_TO_PAGE = {"Name": "Go to Page", "UUID": "com.elgato.streamdeck.page.goto",        # from the app's own plugin folder
              "Plugin": {"Name": "Pages", "UUID": "com.elgato.streamdeck.page", "Version": "1.0"}}
IDS = uuid.UUID("5d7f2c0e-4b1a-5c39-9f60-2a8e1b7d4c31")   # the namespace of every id this tool makes

# The keys SC Keys knows, by the game's own names; the plugin sends nothing for any other.
KEY_NAMES = {"f4", "f5", "f6", "f7", "f8", "lalt", "np_add", "np_subtract", "np_multiply", "left", "right", "up",
             "down", "pgup", "pgdn", "p", "i", "o"} | {"np_%d" % n for n in range(10)}
GESTURES = {"key": {"press"}, "dial": {"left", "right", "push"}}

# Where a profile is built, and where the old one waits, for the moment of the swap. They sit beside `ProfilesV3`, on
# the same drive (a folder moves in one step only within a drive) and outside the folder the app reads profiles from.
NEW, OLD = "scmoza-layout.new", "scmoza-layout.old"
MOVE_WAITS = (0, 0.1, 0.2, 0.4, 0.8, 1.6)      # a virus scanner or the search index can hold a folder for a moment


class Refusal(Exception):
    """Nothing was written, and why."""


class Failure(Exception):
    """The work broke off, and what state the profile is in."""


# ---------------------------------------------------------------- the layout file

def load_layout(path):
    """deck/layout.json, checked. Every fault is named at once."""
    try:
        layout = json.loads(Path(path).read_text(encoding="utf-8"))
        pages = layout["pages"]
        faults = []
        names = [page["name"] for page in pages]
        added = {page["name"] for page in pages if page["add"]}
        written = {(page["name"], kind, cell) for page in pages for kind in CONTROLLER
                   for cell in page.get(kind + "s", {})}
        if layout["version"] != 1:
            faults.append("version %r is not one this tool reads" % layout["version"])
        if len(set(names)) != len(names):
            faults.append("a page is named twice")
        for part, wanted in (("profile", {"name", "installed_by"}), ("plugin", {"uuid", "action", "name", "version"})):
            if set(layout[part]) != wanted:
                faults.append("%s needs exactly %s" % (part, ", ".join(sorted(wanted))))
        for page in pages:
            extra = set(page) - {"name", "add", "keys", "dials"}
            if extra:
                faults.append("%s: unknown name %s" % (page["name"], ", ".join(sorted(extra))))
            for kind in CONTROLLER:
                for cell, entry in page.get(kind + "s", {}).items():
                    where = "%s / %s %s" % (page["name"], kind, cell)
                    faults += ["%s: %s" % (where, fault) for fault in entry_faults(kind, cell, entry, added, written)]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise Refusal("the layout file cannot be read (%s: %s)" % (type(e).__name__, e)) from None
    if faults:
        raise Refusal("the layout file does not fit:\n  " + "\n  ".join(faults))
    return layout


def entry_faults(kind, cell, entry, added, written):
    """What is wrong with one cell of the layout."""
    place = re.fullmatch(r"(\d),(\d)", cell)
    if not place or int(place[1]) >= SIZE[kind][0] or int(place[2]) >= SIZE[kind][1]:
        return ["no such %s on this deck" % kind]
    more = {"stroke": set(), "copy": {"set", "no_press", "lit_on_added"}, "goto": {"image", "title"}}
    kinds = set(more) & set(entry)
    if len(kinds) != 1:
        return ["a cell is one of stroke, copy and goto"]
    extra = set(entry) - kinds - more[min(kinds)]
    if extra:
        return ["unknown name %s" % ", ".join(sorted(extra))]
    if "stroke" in entry:
        return stroke_faults(kind, entry["stroke"])
    if "goto" in entry:
        return [] if kind == "key" and is_picture(entry.get("image", "")) else ["goto is a key with an image"]
    source = tuple(entry["copy"])
    if len(source) != 3 or source[1] != kind:
        return ["copies a %s: [page, \"%s\", \"column,row\"]" % (kind, kind)]
    if source in written or source[0] in added:
        return ["copies a cell this layout writes"]
    return []


def is_picture(name):
    """A picture's name: a file name without its ending, so that no name can lead out of the folder."""
    return isinstance(name, str) and re.fullmatch(r"[a-z0-9_]+", name)


def stroke_faults(kind, stroke):
    """What SC Keys would refuse in a cell's settings (the plugin's own rules, K-R2 and K-R8)."""
    gestures = {g: stroke[g] for g in GESTURES[kind] if g in stroke}
    faults = []
    if not stroke.get("label") or not isinstance(stroke["label"], str):
        faults.append("a stroke needs a label")
    if not gestures:
        faults.append("a %s needs %s" % (kind, " or ".join(sorted(GESTURES[kind]))))
    extra = set(stroke) - {"label", "image", *(["hint"] if kind == "dial" else [])} - set(gestures)
    if extra:
        faults.append("unknown setting %s on a %s" % (", ".join(sorted(extra)), kind))
    if not is_picture(stroke.get("image", "none")):
        faults.append("image %r is not a file name of small letters, digits and _" % stroke["image"])
    for gesture, keys in sorted(gestures.items()):
        down = list(keys["hold"]) + [keys["key"]]
        # Alt + F4 closes the game: never both in one stroke, whatever else is right about it.
        if "f4" in down and {"lalt", "ralt"} & set(down):
            faults.append("%s holds F4 together with an Alt key, which closes the game" % gesture)
        faults += ["%s: the plugin knows no key %r" % (gesture, name) for name in down if name not in KEY_NAMES]
        if len(set(down)) != len(down):
            faults.append("%s names a key twice" % gesture)
        if keys["mode"] not in (("tap", "through") if gesture == "press" else ("tap",)):
            faults.append("%s: no mode %r here" % (gesture, keys["mode"]))
        extra = set(keys) - {"hold", "key", "mode"}
        if extra - {"repeat_ms"}:
            faults.append("%s: unknown setting %s" % (gesture, ", ".join(sorted(extra - {"repeat_ms"}))))
        if "repeat_ms" in extra and not (gesture == "press" and keys["mode"] == "tap"
                                         and type(keys["repeat_ms"]) is int and keys["repeat_ms"] > 0):
            faults.append("%s: repeat_ms is a number of milliseconds on a key in tap mode" % gesture)
    return faults


# ---------------------------------------------------------------- the profile on disk

def as_the_app_writes(content):
    return json.dumps(content, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode("utf-8")


def read_json(path, what):
    try:
        raw = path.read_bytes()
        return raw, json.loads(raw.decode("utf-8"))
    except (OSError, ValueError) as e:
        raise Refusal("%s cannot be read (%s)" % (what, type(e).__name__)) from None


def find_profiles(profiles_dir, name, installed_by):
    """The folders of the profiles with this name that this plugin installed. One that cannot be read is not one."""
    found = []
    for folder in sorted(Path(profiles_dir).glob("*.sdProfile")):
        try:
            _, top = read_json(folder / "manifest.json", "a profile")
            if top.get("Name") == name and top.get("InstalledByPluginUUID") == installed_by:
                found.append(folder)
        except (Refusal, AttributeError):
            continue
    return found


def refuse_a_link(folders):
    """A profile that is a link to a folder elsewhere would be swapped for a folder, or write through the link."""
    if any(folder.is_symlink() or folder.is_junction() for folder in folders):
        raise Refusal("the profile's folder is a link to another place")


def find_profile(profiles_dir, wanted):
    if not Path(profiles_dir).is_dir():
        raise Refusal("there is no such profiles folder")
    found = find_profiles(profiles_dir, wanted["name"], wanted["installed_by"])
    refuse_a_link(found)
    if len(found) > 1:
        raise Refusal("the profile \"%s\" is there %d times: which one is in use cannot be told"
                      % (wanted["name"], len(found)))
    if not found:
        cut_off = (Path(profiles_dir).resolve().parent / OLD).exists()
        raise Refusal("the profile \"%s\" was not found%s" % (wanted["name"], "; an earlier run was cut off: `undo` "
                                                              "puts the backup back" if cut_off else ""))
    return found[0]


def page_id(name):
    return str(uuid.uuid5(IDS, "page/" + name))


def action_id(page, kind, cell):
    """The mark of a placement this tool made (L-R4). It goes into no setting, so StarDeck sees nothing of it."""
    return str(uuid.uuid5(IDS, "cell/%s/%s/%s" % (page, kind, cell)))


def picture_id(page, cell):
    """The name of a cell's picture in its page's `Images` folder, as the app names them [seen]: a UUID in 26 letters
    of base 32 with V and W for the last two digits, then a Z. The app keeps such a name through its own saves."""
    name = base64.b32hexencode(uuid.uuid5(IDS, "picture/%s/%s" % (page, cell)).bytes).decode()[:26]
    return name.translate(str.maketrans("UV", "VW")) + "Z.png"


class Page:
    def __init__(self, folder, content, raw=None):
        self.folder, self.content, self.raw = folder, content, raw     # raw is None for a page that is not there yet

    def cells(self, kind, to_write=False):
        """The map of cell to placement, for keys or for dials."""
        for controller in self.content["Controllers"]:
            if controller.get("Type") == CONTROLLER[kind]:
                if controller.get("Actions") is None and to_write:
                    controller["Actions"] = {}
                return {} if controller.get("Actions") is None else controller["Actions"]
        raise Refusal("the page \"%s\" has no %ss" % (self.content.get("Name"), kind))


class Profile:
    """The profile as it is now: the top manifest and the listed pages, in their order."""

    def __init__(self, folder):
        self.raw, self.top = read_json(folder / "manifest.json", "the profile's manifest")
        try:
            self.order = list(self.top["Pages"]["Pages"])
            there = {p.name.lower(): p.name for p in (folder / "Profiles").iterdir()}
            self.pages = []
            for listed in self.order:
                name = there[listed.lower()]
                raw, content = read_json(folder / "Profiles" / name / "manifest.json", "a page's manifest")
                self.pages.append(Page(name, content, raw))
        except (KeyError, TypeError, AttributeError, OSError) as e:
            raise Refusal("the profile is not laid out as this tool knows it (%s)" % type(e).__name__) from None

    def place(self, name):
        """A page's place from 0, or None."""
        places = [i for i, page in enumerate(self.pages) if page.content.get("Name") == name]
        if len(places) > 1:
            raise Refusal("the profile has %d pages named \"%s\"" % (len(places), name))
        return places[0] if places else None


# ---------------------------------------------------------------- what the profile should hold

class Settings:
    """StarDeck's own description of what each of its keys takes: `assistant/<key>.json` in its plugin (L-R6)."""

    def __init__(self, plugins_dir, plugin):
        self.folder = Path(plugins_dir) / (plugin + ".sdPlugin") / "assistant"
        self.prefix = plugin + "."
        self.known = {}

    def put(self, where, cell, values):
        """Set values in a StarDeck cell, each one only if its name and its value fit. A name that came with the
        user's own cell is not looked up: StarDeck wrote it there, and uses more names than these files list."""
        kind = cell["UUID"].removeprefix(self.prefix)
        if kind not in self.known:
            _, schema = read_json(self.folder / (kind + ".json"), "StarDeck's own list of settings, assistant/%s.json "
                                  "in its plugin folder (--plugins-dir names it)," % kind)
            self.known[kind] = schema.get("properties", {})
        for name, value in values.items():
            rule = self.known[kind].get(name)
            fault = "StarDeck knows no such setting" if rule is None else misfit(rule, value)
            if fault:
                raise Refusal("%s: %s = %r does not fit a %s key (%s)" % (where, name, value, kind, fault))
            cell["Settings"][name] = value


def misfit(rule, value):
    """Why a value does not fit a JSON Schema rule, or None. The parts of the standard that StarDeck's files use."""
    kind = {"string": str, "integer": int, "boolean": bool}.get(rule.get("type"))
    if kind and type(value) is not kind:
        return "not a %s" % rule["type"]
    if len(str(value)) > rule.get("maxLength", 10 ** 6):
        return "longer than %d" % rule["maxLength"]
    if "minimum" in rule and value < rule["minimum"] or "maximum" in rule and value > rule["maximum"]:
        return "out of range"
    if "const" in rule and value != rule["const"] or "enum" in rule and value not in rule["enum"]:
        return "not one of its values"
    if "pattern" in rule and not re.search(rule["pattern"], str(value)):
        return "not written as it must be"
    for choice in ("oneOf", "anyOf"):
        if choice in rule and all(misfit(option, value) for option in rule[choice]):
            return "not one of its values"
    return None


def rewritten(raw, content, what):
    """The new bytes of a file, or None when it already says the same. What it held must come out as the very bytes it
    was, so that the cells this tool did not make keep theirs: else the app writes its files in a new way."""
    if raw is not None:
        if json.loads(raw.decode("utf-8")) == content:
            return None
        if as_the_app_writes(json.loads(raw.decode("utf-8"))) != raw:
            raise Refusal("%s is not written the way this tool knows, so it could not leave the rest of it as it is"
                          % what)
    return as_the_app_writes(content)


class Plan:
    """What `apply` would do: `cells` (one line each), `files` (path in the profile to bytes),
    `folders` (to make when they are not there), `added` (the names of the new pages) and `notes`."""

    def __init__(self, profile_dir, layout, plugins_dir):
        self.layout, self.now = layout, Profile(profile_dir)
        self.folder, self.stardeck = Path(profile_dir), layout["profile"]["installed_by"]
        self.settings = Settings(plugins_dir, self.stardeck)
        self.cells, self.files, self.folders, self.added, self.notes = [], {}, [], [], []
        order = self.now.order
        pages, self.place = {}, {}
        for entry in layout["pages"]:
            name, at = entry["name"], self.now.place(entry["name"])
            if at is not None:
                pages[name] = copy.deepcopy(self.now.pages[at])
            elif not entry["add"]:
                raise Refusal("the page \"%s\" is not in the profile" % name)
            elif page_id(name) in [listed.lower() for listed in order]:
                raise Refusal("the page this tool made as \"%s\" has another name now: name it back first" % name)
            else:
                pages[name], at = self.new_page(name), len(order)
                order = order + [page_id(name)]
                self.added.append(name)
                # Every page has a folder for pictures, most of them empty [seen].
                self.folders += ["Profiles/" + pages[name].folder, "Profiles/%s/Images" % pages[name].folder]
            self.place[name] = at
        foreign = []
        for entry in layout["pages"]:
            for kind in CONTROLLER:
                foreign += self.fill(entry, kind, pages[entry["name"]])
        if foreign:
            raise Refusal("a key or dial the layout needs holds something this tool did not make:\n  "
                          + "\n  ".join(foreign))
        for name, page in pages.items():
            self.write("Profiles/%s/manifest.json" % page.folder, page.raw, page.content, name)
        top = copy.deepcopy(self.now.top)
        top["Pages"]["Pages"] = order
        self.write("manifest.json", self.now.raw, top, "the profile's manifest")

    def new_page(self, name):
        """An empty page, in the shape of the user's Ship page."""
        content = copy.deepcopy(self.source_page("Ship").content)
        content["Name"] = name
        if "Icon" in content:
            content["Icon"] = ""
        for controller in content["Controllers"]:
            controller["Actions"] = {}
        return Page(page_id(name).upper(), content)

    def source_page(self, name):
        at = self.now.place(name)
        if at is None:
            raise Refusal("the page \"%s\", which the layout copies from, is not in the profile" % name)
        return self.now.pages[at]

    def write(self, path, raw, content, what):
        """Note a file to write, unless it already says the same."""
        written = rewritten(raw, content, what)
        if written is not None:
            self.files[path] = written

    def fill(self, entry, kind, page):
        """Put one page's keys or dials in; returns the cells that are not ours to write (L-R4)."""
        name, foreign, wanted = entry["name"], [], entry.get(kind + "s", {})
        cells = page.cells(kind, to_write=bool(wanted))
        for cell in sorted(wanted, key=lambda c: c.split(",")[::-1]):
            where = "%s / %s %s" % (name, kind, cell)
            there = cells.get(cell)
            if there and there.get("ActionID") != action_id(name, kind, cell):
                foreign.append("%s (%s)" % (where, there.get("Name")))
                continue
            placement, what = self.build(where, name, kind, cell, wanted[cell])
            placement["ActionID"] = action_id(name, kind, cell)
            pictures = self.picture(name, cell, page.folder, wanted[cell]) if "goto" in wanted[cell] else {}
            if there != placement or pictures:
                cells[cell] = placement
                self.files.update(pictures)
                self.cells.append("%s / %s" % (where, what))
        for cell, there in cells.items():
            if cell not in wanted and there and there.get("ActionID") == action_id(name, kind, cell):
                self.notes.append("%s / %s %s was written by an earlier layout and stays: clear it in the app"
                                  % (name, kind, cell))
        return foreign

    def picture(self, page, cell, folder, entry):
        """The picture file a `goto` key needs in its page's folder, unless it is there already."""
        images = "Profiles/%s/Images" % folder
        path, source = "%s/%s" % (images, picture_id(page, cell)), PICTURES / (entry["image"] + ".png")
        try:
            data = source.read_bytes()
        except OSError:
            raise Refusal("the picture %s is missing" % shown(source)) from None
        if data[:8] != b"\x89PNG\r\n\x1a\n" or [int.from_bytes(data[i:i + 4], "big") for i in (16, 20)] != [144, 144]:
            raise Refusal("the picture %s is not a PNG of 144 x 144" % shown(source))
        there = self.folder / path
        if there.is_file() and there.read_bytes() == data:
            return {}
        self.folders.append(images)
        return {path: data}

    def build(self, where, page, kind, cell, entry):
        """A cell as it should be, but for its id, and what to call it."""
        if "stroke" in entry:
            plugin = self.layout["plugin"]
            placement = self.template(kind)
            placement.update(Name=plugin["name"], UUID=plugin["action"], LinkedTitle=False, Resources=None, State=0,
                             States=[{}], Settings=copy.deepcopy(entry["stroke"]),
                             Plugin={"Name": plugin["name"], "UUID": plugin["uuid"], "Version": plugin["version"]})
            return placement, "stroke %s" % entry["stroke"]["label"]
        if "goto" in entry:
            at = self.place.get(entry["goto"], self.now.place(entry["goto"]))
            if at is None:
                raise Refusal("%s: the page \"%s\" to go to is not in the profile" % (where, entry["goto"]))
            state = {"FontFamily": "", "FontSize": 12, "FontStyle": "", "FontUnderline": False,
                     "Image": "Images/" + picture_id(page, cell), "OutlineThickness": 2,
                     "ShowTitle": "title" in entry, "TitleAlignment": "middle", "TitleColor": "#ffffff"}
            if "title" in entry:
                state["Title"] = entry["title"]
            # Counted from 1: in the app's own packaged profiles "Home" is 1 and is the first page [seen].
            return {**copy.deepcopy(GO_TO_PAGE), "LinkedTitle": True, "Resources": None, "State": 0, "States": [state],
                    "Settings": {"PageIndex": at + 1}}, "go to %s, page %d" % (entry["goto"], at + 1)
        source = entry["copy"]
        placement = self.stardeck_cell(*source)
        if entry.get("no_press"):
            placement["Settings"] = {k: v for k, v in placement["Settings"].items() if not k.startswith("press_")}
        if entry.get("set"):
            self.settings.put(where, placement, entry["set"])
        # Not in the assistant files, and on every key StarDeck placed: the page it sits on, and its profile's name.
        placement["Settings"]["sd_page"] = self.place[page]
        if entry.get("lit_on_added"):
            if placement["UUID"] != self.stardeck + ".page-nav":
                raise Refusal("%s / %s %s is not a page tab any more, and %s needs one" % (*source, where))
            # The pages a tab is lit on beside its own, "3,4". Not in the assistant files either: the tab's own name.
            lit = str(placement["Settings"].get("nav_also") or "")
            if not re.fullmatch(r"(\d+(,\d+)*)?", lit):
                raise Refusal("%s: the copied tab's list of pages reads %r, which this tool does not know"
                              % (where, lit))
            pages = lit.split(",") if lit else []
            ours = [str(self.place[p["name"]] + 1) for p in self.layout["pages"] if p["add"]]
            pages += [number for number in ours if number not in pages]
            placement["Settings"]["nav_also"] = ",".join(pages)
        label = entry.get("set", {}).get("label_text")
        return placement, "copy of %s %s %s%s" % (*source, " as %s" % label if label else "")

    def stardeck_cell(self, page, kind, cell):
        """A deep copy of one of the user's own StarDeck cells, as it is now (L-R6)."""
        there = self.source_page(page).cells(kind).get(cell)
        if not there:
            raise Refusal("%s / %s %s, which the layout copies, is empty" % (page, kind, cell))
        if there.get("Plugin", {}).get("UUID") != self.stardeck:
            raise Refusal("%s / %s %s, which the layout copies, is not one of StarDeck's (%s)"
                          % (page, kind, cell, there.get("Name")))
        if "\"Images/" in json.dumps(there):
            raise Refusal("%s / %s %s, which the layout copies, has a picture of its own, which a copy on another "
                          "page would not find" % (page, kind, cell))
        return copy.deepcopy(there)

    def template(self, kind):
        """The shape of a placement of ours: a StarDeck cell of the same kind on the Ship page, its content replaced."""
        for _, there in sorted(self.source_page("Ship").cells(kind).items()):
            if there and there.get("Plugin", {}).get("UUID") == self.stardeck:
                return copy.deepcopy(there)
        raise Refusal("the Ship page has no StarDeck %s to take the shape from" % kind)


class Removal:
    """What `remove` would do: `files` (path in the profile to bytes), `gone` (paths to delete), `cells` (how many keys
    and dials go from pages that stay) and `pages` (the names of the pages that go)."""

    def __init__(self, profile_dir, layout):
        now = Profile(profile_dir)
        ours = {page_id(page["name"]) for page in layout["pages"] if page["add"]}
        # By their ids, so that a cell an earlier layout wrote goes too, and one the user has moved since.
        names = {page["name"] for page in layout["pages"]} | {page.content.get("Name") for page in now.pages}
        made = {action_id(name, kind, "%d,%d" % (x, y)) for name in names for kind, (columns, rows) in SIZE.items()
                for x in range(columns) for y in range(rows)}
        self.files, self.gone, self.cells, self.pages, foreign = {}, [], 0, [], []
        for page in now.pages:
            name, added = page.content.get("Name"), page.folder.lower() in ours
            left, taken = copy.deepcopy(page), []
            for kind in CONTROLLER:
                cells = left.cells(kind)
                mine = [cell for cell, there in cells.items() if there and there.get("ActionID") in made]
                taken += [cells.pop(cell) for cell in mine]
                foreign += ["%s / %s %s (%s)" % (name, kind, cell, there.get("Name"))
                            for cell, there in cells.items() if added and there]
            if added:
                self.pages.append(name)
                self.gone.append("Profiles/" + page.folder)
            elif taken:
                self.cells += len(taken)
                path = "Profiles/%s/" % page.folder
                self.files[path + "manifest.json"] = rewritten(page.raw, left.content, name)
                still = json.dumps(left.content)
                self.gone += [path + picture for picture in
                              sorted(set(re.findall(r'"(Images/[A-Za-z0-9_.-]+)"', json.dumps(taken))))
                              if picture not in still and (Path(profile_dir) / path / picture).is_file()]
        if foreign:
            raise Refusal("a page this tool made holds something it did not: move it to another page first, or take "
                          "it off\n  " + "\n  ".join(foreign))
        if self.pages:
            top = copy.deepcopy(now.top)
            top["Pages"]["Pages"] = [listed for listed in now.order if listed.lower() not in ours]
            for name in ("Current", "Default"):              # the page shown now, and the one shown first
                if str(top["Pages"].get(name)).lower() in ours:
                    top["Pages"][name] = top["Pages"]["Pages"][0]
            self.files["manifest.json"] = rewritten(now.raw, top, "the profile's manifest")


# ---------------------------------------------------------------- what runs, and whose folder it is

def running_programs():
    """Lower-case names of the running programs. Raises OSError when they cannot be listed."""
    if sys.platform != "win32":
        raise OSError("only the program list of Windows is known here")
    done = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, timeout=30)
    names = {row[0].lower() for row in csv.reader(io.StringIO(done.stdout.decode("utf-8", "replace"))) if row}
    if done.returncode or "tasklist.exe" not in names:        # a whole list has the lister itself in it
        raise OSError("tasklist gave no list")
    return names


def app_folder():
    """The Stream Deck app's own folder, or None when this PC does not say where that is."""
    appdata = os.environ.get("APPDATA")
    return Path(appdata) / "Elgato" / "StreamDeck" if appdata else None


def is_the_apps(folder):
    """Whether a folder lies in the app's own, however it is spelled: compared as folders on the disk, after links
    are followed, never as text. Where that cannot be told, the answer is yes. The app's profiles folder counts for
    itself too: it may be a link to a place outside the app's folder."""
    app = app_folder()
    if app is None:
        return True
    if not app.exists():
        return False
    try:
        real = Path(folder).resolve(strict=True)
        places = [place for place in (app, app / "ProfilesV3") if place.exists()]
        return any(os.path.samefile(above, place) for above in (real, *real.parents) for place in places)
    except OSError:
        return True


def refuse_while_running(profiles_dir, programs):
    """L-R2: nothing is written while the game runs, nor in the app's folder while the app runs."""
    try:
        names = programs()
    except (OSError, subprocess.SubprocessError) as e:
        raise Refusal("what runs on this PC cannot be told (%s)" % type(e).__name__) from None
    if GAME in names:
        raise Refusal("Star Citizen is running: wait until it is closed")
    if APP in names and is_the_apps(profiles_dir):
        raise Refusal("the Stream Deck app is running and rewrites these files: close it first")


# ---------------------------------------------------------------- copies, and the swap

def tree(folder):
    """Every file and folder below this one: path to SHA-256, or "folder"."""
    return {path.relative_to(folder).as_posix():
            "folder" if path.is_dir() else hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(Path(folder).rglob("*"))}


def write_flushed(path, data):
    """Write a file and wait until the disk has it: this may be the user's only copy when the power goes."""
    with open(path, "wb") as file:
        file.write(data)
        file.flush()
        os.fsync(file.fileno())


def copy_flushed(source, target):
    write_flushed(target, Path(source).read_bytes())
    shutil.copystat(source, target)


def keep_copy(profiles_dir, profile_dir, wanted, root):
    """Copy the whole profile to <root>/<time>/profile and check the copy file by file (L-R3). Its record,
    `backup.json`, is written last: a folder without one is a copy that was cut off, and is never put back."""
    stamp = time.strftime("%Y-%m-%d-%H%M%S")
    folder, n = root / stamp, 2
    while folder.exists():
        folder, n = root / ("%s-%d" % (stamp, n)), n + 1
    # The profile's own folder name (46 characters) goes into the record, not the path: Windows' limit is near.
    before = tree(profile_dir)
    shutil.copytree(profile_dir, folder / "profile", copy_function=copy_flushed)
    if not tree(folder / "profile") == before == tree(profile_dir):
        shutil.rmtree(folder, ignore_errors=True)
        raise Failure("the copy in %s did not come out the same as the profile; nothing was changed" % shown(folder))
    record = {"version": 1, "taken_ns": time.time_ns(), "profiles_dir": str(Path(profiles_dir).resolve()),
              "profile": profile_dir.name, "name": wanted["name"], "installed_by": wanted["installed_by"],
              "tree": before}
    write_flushed(folder / "backup.json", json.dumps(record, indent=1, sort_keys=True).encode("utf-8"))
    return folder, record


def newest_backup(profiles_dir, root, out):
    """The newest whole backup of this profiles folder. One taken from another folder, such as a test's copy, is
    never put into this one. One whose record cannot be read is passed over, and named."""
    here, found = os.path.normcase(str(Path(profiles_dir).resolve())), []
    for path in root.glob("*/backup.json"):
        try:
            _, record = read_json(path, "a backup")
            if os.path.normcase(record["profiles_dir"]) == here:
                found.append((record["taken_ns"], path.parent, record))
        except (Refusal, KeyError, TypeError):
            out("note: the record of the backup %s cannot be read, so it is passed over" % shown(path.parent))
    if not found:
        raise Refusal("there is no backup of this profiles folder in %s" % shown(root))
    _, folder, record = max(found, key=lambda f: f[:2])
    return folder, record


def move(source, target):
    """Move a folder in one step, trying again for a few seconds while something holds it."""
    for wait in MOVE_WAITS:
        time.sleep(wait)
        try:
            return os.rename(source, target)
        except PermissionError as e:
            held = e
    raise held


def put_in_place(target, source, expected, last_look, files=(), folders=(), gone=()):
    """Build the whole profile beside the old one, check it, then swap the two folders (L-R7). Until the swap the
    old profile is untouched; the swap is two renames, and when the second fails the first is taken back."""
    beside = target.parent.resolve().parent
    new, old = beside / NEW, beside / OLD
    try:
        if new.exists():
            shutil.rmtree(new)
        if old.exists() and target.exists():
            shutil.rmtree(old)                 # an earlier run's, left after its swap was done
        shutil.copytree(source, new, copy_function=copy_flushed)
        for path in gone:
            shutil.rmtree(new / path) if (new / path).is_dir() else (new / path).unlink()
        for path in folders:
            (new / path).mkdir(exist_ok=True)
        for path, written in dict(files).items():
            write_flushed(new / path, written)
        if tree(new) != expected:
            raise Failure("the new profile did not come out as planned")
        last_look()
        if target.exists():
            move(target, old)
        try:
            move(new, target)
        except BaseException:
            if old.exists():
                move(old, target)
            raise
    except (OSError, shutil.Error, Failure) as e:
        raise Failure("%s: %s" % (e if isinstance(e, Failure) else "writing failed (%s)" % type(e).__name__,
                                  "the profile is not in its place, run `undo`" if old.exists()
                                  else "the profile is as it was")) from None
    finally:
        shutil.rmtree(new, ignore_errors=True)
    shutil.rmtree(old, ignore_errors=True)


def shown(path):
    """A path for the screen, from the repo's folder on, without the user's folders."""
    path = Path(path)
    return path.relative_to(HERE.parent).as_posix() if path.is_relative_to(HERE.parent) else path.name


# ---------------------------------------------------------------- the four commands

def check(profiles_dir, plugins_dir, layout, out):
    plan = Plan(find_profile(profiles_dir, layout["profile"]), layout, plugins_dir)
    for line in plan.cells:
        out(line)
    for note in plan.notes:
        out("note: " + note)
    plugin = layout["plugin"]
    if not (Path(plugins_dir) / (plugin["uuid"] + ".sdPlugin") / "manifest.json").exists():
        out("note: %s (%s) is not installed, so its keys would do nothing yet" % (plugin["name"], plugin["uuid"]))
    if not plan.files:
        out("The profile holds everything the layout names: nothing to write.")
        return MATCHES
    dials = sum(" / dial " in line for line in plan.cells)
    out("%d keys and %d dials to write%s." % (len(plan.cells) - dials, dials, "".join(
        "; \"%s\" becomes page %d" % (name, plan.place[name] + 1) for name in plan.added)))
    return WOULD_CHANGE


def apply(profiles_dir, plugins_dir, layout, programs, data, out):
    profile_dir = find_profile(profiles_dir, layout["profile"])

    refuse_while_running(profiles_dir, programs)
    if not Plan(profile_dir, layout, plugins_dir).files:
        out("The profile already holds everything the layout names: nothing written, no backup taken.")
        return MATCHES
    backup, record = keep_copy(profiles_dir, profile_dir, layout["profile"], data / "backup")
    out("Backup: %s (%d files, each checked)" % (shown(backup), sum(v != "folder" for v in record["tree"].values())))
    # Planned again from the checked copy, so that what is written and what `undo` gives back are one state.
    plan = Plan(backup / "profile", layout, plugins_dir)
    expected = dict(record["tree"])
    expected.update({path: "folder" for path in plan.folders})
    expected.update({path: hashlib.sha256(written).hexdigest() for path, written in plan.files.items()})

    def last_look():
        refuse_while_running(profiles_dir, programs)
        if tree(profile_dir) != record["tree"]:
            raise Failure("something else changed the profile meanwhile")

    put_in_place(profile_dir, backup / "profile", expected, last_look, plan.files, plan.folders)
    out("%d cells written in %d files. `undo` puts the backup back." % (len(plan.cells), len(plan.files)))
    return MATCHES


def remove(profiles_dir, layout, programs, data, out):
    profile_dir = find_profile(profiles_dir, layout["profile"])
    refuse_while_running(profiles_dir, programs)
    if not Removal(profile_dir, layout).files:
        out("The profile holds nothing of ours: nothing written, no backup taken.")
        return MATCHES
    backup, record = keep_copy(profiles_dir, profile_dir, layout["profile"], data / "backup")
    out("Backup: %s (%d files, each checked)" % (shown(backup), sum(v != "folder" for v in record["tree"].values())))
    plan = Removal(backup / "profile", layout)
    expected = {path: what for path, what in record["tree"].items()
                if not any(path == gone or path.startswith(gone + "/") for gone in plan.gone)}
    expected.update({path: hashlib.sha256(written).hexdigest() for path, written in plan.files.items()})

    def last_look():
        refuse_while_running(profiles_dir, programs)
        if tree(profile_dir) != record["tree"]:
            raise Failure("something else changed the profile meanwhile")

    put_in_place(profile_dir, backup / "profile", expected, last_look, plan.files, gone=plan.gone)
    out("Taken out: %s%d keys and dials on the other pages. Everything else is as it was."
        % ("the pages %s, and " % " and ".join(plan.pages) if plan.pages else "", plan.cells))
    return MATCHES


def undo(profiles_dir, programs, data, out):
    """Needs no layout file: a backup's record says all it needs."""
    if not Path(profiles_dir).is_dir():
        raise Refusal("there is no such profiles folder")
    refuse_while_running(profiles_dir, programs)
    backup, record = newest_backup(profiles_dir, data / "backup", out)
    target = Path(profiles_dir) / record["profile"]
    refuse_a_link([target])
    if tree(backup / "profile") != record["tree"]:
        raise Refusal("the backup %s is not what it was when it was taken" % shown(backup))
    if any(folder.name != target.name for folder in find_profiles(profiles_dir, record["name"],
                                                                  record["installed_by"])):
        raise Refusal("the profile \"%s\" was installed anew since the backup %s: putting that back would make a "
                      "second one" % (record["name"], shown(backup)))
    now = tree(target) if target.exists() else None
    if now == record["tree"]:
        out("The profile already is what %s holds: nothing written." % shown(backup))
        return MATCHES
    if now is not None:
        kept, _ = keep_copy(profiles_dir, target, record, data / "undone")
        out("The profile as it was until now is kept in %s" % shown(kept))

    def last_look():
        refuse_while_running(profiles_dir, programs)
        if (tree(target) if target.exists() else None) != now:
            raise Failure("something else changed the profile meanwhile")

    put_in_place(target, backup / "profile", record["tree"], last_look)
    out("The backup %s is back in place, whole." % shown(backup))
    return MATCHES


def main(argv=None, programs=running_programs, data=DATA_DIR, layout_file=LAYOUT_FILE, out=print):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("check", "apply", "undo", "remove"))
    parser.add_argument("--profiles-dir", type=Path, help="another ProfilesV3 folder (default: the app's own)")
    parser.add_argument("--plugins-dir", type=Path, help="the Plugins folder (default: beside the profiles folder)")
    given = parser.parse_args(argv)
    try:
        profiles = given.profiles_dir or (app_folder() and app_folder() / "ProfilesV3")
        if profiles is None:
            raise Refusal("this PC has no %APPDATA%: name the folder with --profiles-dir")
        plugins = given.plugins_dir or Path(os.path.abspath(profiles)).parent / "Plugins"
        if given.command == "undo":
            return undo(profiles, programs, data, out)
        layout = load_layout(layout_file)
        if given.command == "check":
            return check(profiles, plugins, layout, out)
        if given.command == "remove":
            return remove(profiles, layout, programs, data, out)
        return apply(profiles, plugins, layout, programs, data, out)
    except Refusal as e:
        out("Refused, nothing written: %s" % e)
        return REFUSED
    except (Failure, OSError, shutil.Error) as e:
        out("Failed: %s" % (e if isinstance(e, Failure) else "%s, before the profile was touched" % type(e).__name__))
        return FAILED


if __name__ == "__main__":
    sys.exit(main())

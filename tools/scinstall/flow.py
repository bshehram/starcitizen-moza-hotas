"""The questions, the order of the work and the second runs (plan T1194, sections 7, 8.4 and 9).

`run` is the whole of it: a first run, the menu of a later one (check, change, repair, remove), an update, or the rest
of a run that was cut off. It asks, says what it will do, and works through a list of steps.

**The plan of work** is `record["steps"]`, a list of ids run in order by `Flow.work`. The steps of section 7.3 have the
plan's ids. The flow's own are `O.<part>` (stop a part's service and take its sign-in start away: `parts.undo`),
`R.<part>`, `R.desktop` and `R.all` (`home.remove`), `U1` (`home.update`) and `U2` (`home.restore`, in *Repair*). The
record is written after each step, so the next run can go on from there (R15); what a step must not do unknown it has
written down before it does it, through `options["note"]`. Nothing is written before the last question's yes (R1).

**The steps** come through one object with the methods of `Modules`; the tests have their own. What a step gets and
gives back is the steps' contract: a result of `checks.result`, whose fields the flow reads by name.

**Two copies.** H1 puts the program into its home and Z1 makes the Start menu's way back to it. From there on the home's
own `tools/install.py --continue` does the work, in the same window, with the record as the only thing handed over. A
dry run and a run from the home itself stay in one process. So does a removal, which deletes the home's copy: whatever
Setup was started finishes it. And so does every run when the home's own Setup is damaged.

Every sentence is in `screens.py`. A question with an answers file is printed with the answer it took.
"""
import copy
import datetime
import json
import re
import traceback

from . import checks, screens, state
from .checks import BINDINGS, DASHBOARD, FFB, GUIDE, PARTS
from .world import is_full, join

DONE, FAILED, CANNOT_RUN, QUIT = 0, 1, 2, 3
HAND_OVER_S = 24 * 3600                  # the home's copy asks questions and waits for downloads
BEFORE_THE_HOME = ("U1", "U2", "H1", "Z1")       # what runs from the folder that was downloaded
WITH_A_SERVICE = (FFB, DASHBOARD)
PART_OF = {"B": "bridge", "F": FFB, "D": DASHBOARD, "G": GUIDE, "M": BINDINGS}
TOOL_STEPS = {"rust": "B1", "protoc": "B2", "cpp": "B3"}
CAME_WITH = (("Python.Python.", "python"), ("Rustlang.", "rust"), ("Google.Protobuf", "protoc"), ("Microsoft.", "cpp"))
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()

# What a step adds: MB on the disk, and minutes, at least and at most. Measured on a clean Windows with a fast line on
# Dec 28, 2026 (T1210): the program 64 MB, Rust 702 MB in 8 s, Protobuf 10 MB in 3 s, Microsoft's tools 4,422 MB in
# 145 s, the build 485 MB in 90 s. The most is for a slow line.
COST = {"H1": (60, 1, 1), "B1": (700, 1, 10), "B2": (10, 0, 2), "B3": (4400, 2, 23), "B4": (500, 2, 5),
        "D3": (0, 1, 1), "G1": (140, 3, 3)}

ANSWERS = {"parts": list, "live": str, "bridge": str, "autostart": dict, "desktop": bool, "start": str, "resume": str,
           "update": str, "again": str, "remove": str, "keep_data": bool}
WAYS = {"1": "check", "2": "change", "3": "repair", "4": "remove"}


class Quit(Exception):
    """The person typed Q, or there is no more input."""


class Stop(Exception):
    """The run ends here with this exit code; what there was to say has been said."""


class BadAnswers(Exception):
    """The answers file cannot be used; the text says why."""


class Modules:
    """The steps as the modules `home`, `prereqs` and `parts` have them."""

    def __init__(self, home, prereqs, parts):
        self.steps = {**home.STEPS, **prereqs.STEPS, **parts.STEPS}
        self.undo, self.checks = parts.undo, parts.checks
        self.remove, self.windows_folder = parts.remove, parts.windows_folder     # it calls `home.remove`
        self.update, self.update_needed, self.restore = home.update, home.update_needed, home.restore
        self.data_size, self.folder_size, self.setup_folder = home.data_size, home.folder_size, home.setup_folder
        self.whole_setup = home.whole_setup

    def run(self, step, world, record, options):
        return self.steps[step](world, record, options)


# -- small things ----------------------------------------------------------------------------------

def same(one, other):
    return bool(one and other) and tidy(one).lower() == tidy(other).lower()


def tidy(path):
    return path.replace("/", "\\").rstrip("\\")


def read_answers(data):
    """The answers file (plan, section 11.2) as {question: what a person would type}. Raises BadAnswers."""
    try:
        given = json.loads(data.decode("utf-8-sig"))
    except ValueError as error:
        raise BadAnswers("it is not JSON (%s)" % error) from None
    if not isinstance(given, dict):
        raise BadAnswers("it is not a JSON object")
    typed = {}
    for key, value in given.items():
        if key not in ANSWERS:
            raise BadAnswers("it answers \"%s\", which is no question" % key)
        if not isinstance(value, ANSWERS[key]):
            raise BadAnswers("the answer to \"%s\" has the wrong form" % key)
        if key == "parts":
            if not value or any(part not in PARTS for part in value):
                raise BadAnswers("\"parts\" takes one or more of %s" % ", ".join(PARTS))
            typed[key] = " ".join(str(PARTS.index(part) + 1) for part in sorted(value, key=PARTS.index))
        elif key == "autostart":
            for part, start in value.items():
                if part not in WITH_A_SERVICE or not isinstance(start, bool):
                    raise BadAnswers("\"autostart\" takes ffb and dashboard, each true or false")
                typed["autostart." + part] = "Y" if start else "N"
        elif key == "keep_data":
            typed[key] = "K" if value else "D"
        elif isinstance(value, bool):
            typed[key] = "Y" if value else "N"
        elif key == "live":
            typed[key] = value
        else:
            read = read_way if key == "again" else read_yes
            if read(value) is None:
                raise BadAnswers("the answer to \"%s\" is not one of its answers" % key)
            typed[key] = value.upper()
    return typed


def read_yes(answer):
    return {"y": True, "yes": True, "n": False, "no": False}.get(answer.lower())


def read_way(answer):
    return WAYS.get(answer)


def read_keep(answer):
    return {"k": True, "keep": True, "d": False, "delete": False}.get(answer.lower())


def read_parts(answer):
    """The parts for `2 3`, `2,3`, `23` or `A`; None when it is anything else."""
    words = re.sub(r"\band\b|[,;&+.\s]", " ", answer.lower()).split()
    if words in (["a"], ["all"]):
        return list(PARTS)
    if not words or any(re.fullmatch(r"[1-4]+", word) is None for word in words):
        return None
    return [part for number, part in enumerate(PARTS, 1) if str(number) in "".join(words)]


def cost(steps):
    """(disk, minutes) as words for a list of steps. From 2 GB on the disk is in whole ones, rounded up."""
    disk, least, most = (sum(COST.get(step, (0, 0, 0))[n] for step in steps) for n in range(3))
    if disk < 1000:
        disk = "%d MB" % round(disk, -1)
    else:
        disk = "%s GB" % (re.sub(r"\.0$", "", "%.1f" % (disk / 1000)) if disk < 2000 else -(-disk // 1000))
    if most <= 5:
        least = most = max(most, 2)
    else:
        least, most = least // 5 * 5 or least, -(-most // 5) * 5
    return disk, str(most) if least == most else "%d to %d" % (least, most)


def listed(words):
    """`a`, `a and b`, `a, b and c`."""
    return " and ".join(filter(None, [", ".join(words[:-1]), words[-1]]))


def label(part):
    return screens.TEXTS["label." + part]


# -- the run ---------------------------------------------------------------------------------------

def run(world, log, steps, source, **ways):
    """Ask, work, and give the exit code: 0 every chosen part is set up, 1 a step failed or was skipped, 2 it could
    not run, 3 the person quit. `ways` are the arguments of `Flow`."""
    flow = Flow(world, log, steps, source, **ways)
    try:
        code = flow.go()
    except Stop as stop:
        code = stop.args[0]
    except (Quit, KeyboardInterrupt):
        flow.say_stopped()
        code = QUIT
    except OSError as error:                           # the record: every other write is a step's, and caught there
        log.add("the record could not be written: %s" % error)
        flow.say("S11.setup", folder=world.shown(flow.folder))
        code = FAILED
    flow.dry_end()
    flow.hold(code)
    log.add("ended with exit code %d" % code)
    return code


class Flow:
    """One run. `home` and `live`: the folders the person named; `answers`: what `read_answers` gave, None when a
    person types; `resumed`: the installer started its own copy in the home."""

    def __init__(self, world, log, steps, source, home=None, live=None, answers=None, answers_file=None, resumed=False):
        self.world, self.log, self.steps, self.source = world, log, steps, source
        self.home, self.answers, self.answers_file, self.resumed = home, answers, answers_file, resumed
        self.live = live or (answers or {}).get("live")
        self.dry = log.dry
        self.folder = steps.setup_folder(world)
        self.copy_from = source                        # where H1 and U1 take the program from
        self.record = None
        self.saved = self.dry_said = self.at_work = False

    # -- saying and asking

    def say(self, text_id, **fields):
        self.world.say(screens.render(text_id, **fields))

    def gap(self):
        self.world.say("")

    def dry_end(self):
        if self.dry and not self.dry_said:
            self.dry_said = True
            self.gap()
            self.say("dry.end")

    def say_stopped(self):
        """The person stopped the run. In the middle of the work it can go on later, and the log says how far it was."""
        half = self.at_work and not self.dry
        self.say("ask.quit_half" if half else "ask.quit")
        if half and self.log.path:
            self.say("W6.log", log=self.world.shown(self.log.path))

    def hold(self, code):
        """`Install.cmd` keeps the window open when a run did not end well, but not once *Remove* has deleted it."""
        if code != DONE and self.at_work and self.answers is None and "R.all" in self.record["steps"] \
                and not self.world.is_file(join(self.source, "Install.cmd")):
            self.world.ask(screens.TEXTS["W6.close"] + " ")

    def ask(self, key, text, default, read, choices):
        """The answer to a question. `default` is (the value, how it would be typed); `read` turns what was typed
        into a value, None when it is not understood: then the question is asked again."""
        while True:
            if self.answers is None:
                typed = self.world.ask(text + " ")
            else:
                typed = self.answers.pop(key, default[1])
                self.world.say((text + " " + typed).rstrip())
            if typed is None or typed.lower() in ("q", "quit"):
                self.log.add("question %s: quit" % key)
                raise Quit
            value = read(typed) if typed else default[0]
            self.log.add("question %s: %s" % (key, typed or "%s (Enter)" % default[1]))
            if value is not None:
                return value
            self.say("ask.again", choices=choices)

    def yes(self, key, text, default=True):
        if not default:
            text = text.replace("[Y/n]", "[y/N]")
        return self.ask(key, text, (default, "Y" if default else "N"), read_yes, "Y, N, Q")

    def sentence(self, text_id, result, step=None):
        """A sentence of section 9 with the values the result has for it; S12 when it lacks one."""
        values = {"step": self.step_name(step), "line": (result["detail"] or "it gave no reason").rstrip(". \n"),
                  "without": self.without_the_bridge(), **result["fields"]}
        for key, value in values.items():
            if isinstance(value, str) and is_full(value):
                values[key] = self.world.shown(value)
        try:
            return screens.render(text_id, **{name: values[name] for name in screens.fields_of(text_id)})
        except (KeyError, screens.WrongFields) as error:
            self.log.add("no text for %s: %s" % (text_id, error))
            return self.sentence("S12", dict(result, fields={}), step)

    def without_the_bridge(self):
        chosen = (self.record or {}).get("parts", {})
        return screens.TEXTS["Q3.without_ffb" if chosen.get(FFB) else "Q3.without_dashboard"]

    def step_name(self, step):
        kind, _, what = (step or "Z2").partition(".")
        if kind == "O":
            return screens.TEXTS["undo." + what]
        if kind == "R" and what in PARTS:
            return screens.render("step.R", part=label(what))
        return screens.TEXTS["step." + (step or "Z2")]

    # -- the start of a run

    def go(self):
        self.record = state.load(self.world, self.folder)
        self.log.add("setup %s from %s with %s" % (self.version(), self.source, self.world.this_python()))
        if self.dry:
            self.say("dry.start")
            self.gap()
        record = self.record
        if record is None:
            return self.first()
        if self.resumed and not record["finished"]:
            return self.work()
        there = self.world.is_file(join(record["home"], "tools\\install.py"))
        if not record["finished"] and (there or {"H1", "R.all"} & set(record["steps"])):
            text = "again.unfinished_remove" if "R.all" in record["steps"] else "again.unfinished"
            if self.yes("resume", screens.render(text, date=self.day(record["date"]))):
                return self.go_on(there)
            self.gap()
            if record["steps"][:1] in (["H1"], ["Z1"]) and not record["steps_done"]:
                return self.first(record)
        if not there:
            return self.first(record)
        if self.home and not same(self.home, record["home"]):
            self.say("again.one_home", home=self.world.shown(record["home"]))
        code = self.offer_update()
        return self.menu() if code is None else code

    def version(self):
        try:
            data = self.world.read_bytes(join(self.source, "tools\\scinstall\\VERSION"))
            return data.decode("utf-8", "replace").strip()
        except OSError:
            return "of an unknown version"

    def go_on(self, there):
        """The rest of a run that was cut off."""
        record = self.record
        if "H1" in record["steps"]:
            if "H1" not in record["steps_done"]:
                record["home"] = self.home or record["home"]
            elif not there:                            # the person deleted the folder in between
                record["steps_done"] = []
        if self.live:
            record["live"], record["channel"] = tidy(self.live), re.split(r"[\\/]", tidy(self.live))[-1]
        if "U1" in record["steps"] and "U1" not in record["steps_done"]:
            needed = self.steps.update_needed(self.world, copy.deepcopy(record), self.options())
            if not needed["ok"]:
                self.world.say(self.sentence(needed["sentence"] or "S12", needed, "U1"))
                return CANNOT_RUN
        return self.work()

    def day(self, date):
        """`Dec 28` for an ISO date."""
        try:
            when = datetime.datetime.fromisoformat(date)
        except ValueError:
            return date or "?"
        return "%s %d" % (MONTHS[when.month - 1], when.day)

    def look(self, home=None):
        found = checks.look(self.world, self.source, home, self.live)
        for one in found.values():
            self.log.add("check %s: %s, %s (%s)" % (one["id"], "ok" if one["ok"] else "no", one["found"] or "nothing",
                                                    one["detail"]))
        return found

    # -- the first run

    def first(self, before=None):
        """The whole way from the welcome on. `before`: a record whose program is gone or was never whole; its
        answers are the defaults, and what it put on this PC stays known."""
        clone = checks.is_clone(self.world, self.source) and not self.home
        home = tidy(self.source if clone else self.home or checks.default_home(self.world))
        self.say("W1")
        self.gap()
        found = self.look(self.home)
        shown = ["windows", "winget", "python", "game", "ab6", "ab9", "mtq", "browser", "disk", "smart_app_control",
                 "game_closed"]
        hidden = {need for need in ("winget", "smart_app_control", "game_closed") if found[need]["ok"]}
        for line in checks.rows(self.world, {need: found[need] for need in shown if need not in hidden}):
            self.world.say(line)
        for need in ("windows", "disk"):
            if not found[need]["ok"]:
                self.gap()
                self.world.say(self.sentence(found[need]["sentence"], found[need]))
                raise Stop(CANNOT_RUN)
        self.record = state.new_record(before, mode="in-place" if clone else "copy", home=home,
                                       python=found["python"]["fields"].get("path") or self.world.this_python())
        picked = self.choose(found, before)
        ids = ([] if clone else ["H1"]) + ["Z1"] + self.set_up(found, picked, picked["parts"]) + ["Z2"]
        return self.start(ids, picked)

    # -- the questions

    def choose(self, found, before=None):
        """Q1 to Q5: {parts, bridge, missing, autostart, desktop, left_out}. `before`: the record whose answers are
        the defaults."""
        was = [part for part in PARTS if (before or {}).get("parts", {}).get(part)]
        parts = self.which_parts(found, was)
        if not (before and self.record is before):     # a change keeps its game folder
            self.which_game(found)
        picked = {"bridge": "not-asked", "missing": [], "left_out": {}, "autostart": {}}
        if set(parts) & set(WITH_A_SERVICE):
            self.which_bridge(found, parts, picked)
        if not parts:
            self.nothing()
        starts = (before or {}).get("autostart", {})
        for part in (p for p in WITH_A_SERVICE if p in parts):
            self.gap()
            picked["autostart"][part] = self.yes("autostart." + part, screens.render(
                "Q4", what=screens.TEXTS["Q4." + part]), starts.get(part, True))
        windows = [label(part) for part in (DASHBOARD, GUIDE) if part in parts]
        picked["desktop"] = before["desktop"] if before else True
        if windows:
            self.gap()
            picked["desktop"] = self.yes("desktop", screens.render("Q5", what=listed(windows)), picked["desktop"])
        if BINDINGS in parts and BINDINGS not in was and not self.in_the_game():
            self.may_copy(picked)
        picked["parts"] = parts
        return picked

    def nothing(self):
        self.gap()
        self.say("W3.no")
        raise Stop(QUIT)

    def which_parts(self, found, was):
        """Q1. Force feedback needs a base, the AB6 or the AB9; the bindings name the AB6 and the MTQ by their ids."""
        ab6, mtq, base = found["ab6"]["ok"], found["mtq"]["ok"], checks.base_word(found)
        fits = {FFB: base, DASHBOARD: True, GUIDE: True, BINDINGS: ab6 and mtq}
        usual = was or [part for part in PARTS if fits[part]]
        default = " ".join(str(PARTS.index(part) + 1) for part in usual)
        note4 = "" if ab6 and mtq else screens.TEXTS["Q1.no_mtq" if not mtq else "Q1.no_ab6_4"]
        self.gap()
        parts = self.ask("parts", screens.render("Q1", note1="" if base else screens.TEXTS["Q1.no_ab6"], note4=note4,
                                                 default=default), (usual, default), read_parts, "1, 2, 3, 4, A, Q")
        for part, note in ((FFB, {"AB9": "Q1.ab9", None: "Q1.anyway1"}.get(base)), (BINDINGS, note4 and "Q1.anyway4")):
            if note and part in parts and part not in was:
                self.say(note)
        return list(parts)

    def which_game(self, found):
        """Q2: the game's folder goes into the record; without one there is nothing to set up."""
        places = found["game"]["fields"]["places"]
        place = places[0] if places else None
        if len(places) > 1:
            self.gap()
            numbers = {str(n): one for n, one in enumerate(places, 1)}
            text = screens.render("Q2", places=screens.places_list([(c, self.world.shown(p)) for c, p in places]))
            place = self.ask("game", text, (place, "1"), numbers.get, ", ".join(list(numbers) + ["Q"]))
        while place is None:
            self.gap()
            typed = tidy(self.ask("live", screens.render("Q2.none"), ("", ""), lambda path: path.strip("\"' "), "Q"))
            if not typed:
                self.nothing()
            if is_full(typed) and checks.is_game_folder(self.world, typed):
                place = typed.split("\\")[-1], typed
            else:
                self.say("Q2.wrong")
        self.record.update(channel=place[0], live=tidy(place[1]))

    def which_bridge(self, found, parts, picked):
        """Q3, or S9 in its place. Without the bridge force feedback is taken out of `parts`."""
        if found["bridge"]["ok"]:
            picked["bridge"] = "built"
            return
        missing = [tool for tool in TOOL_STEPS if not found[tool]["ok"]]
        self.gap()
        if found["smart_app_control"]["ok"]:
            disk, minutes = cost([TOOL_STEPS[tool] for tool in missing] + ["B4"])
            build = self.yes("bridge", screens.bridge_question(missing, disk, minutes, FFB in parts), FFB in parts)
        else:
            build = self.yes("bridge", screens.TEXTS["S9"], False)
        told = found["smart_app_control"]["ok"]        # Q3's own N says what is left out; S9 does not
        if build and {"rust", "cpp"} & set(missing):
            room = checks.disk(self.world, self.record["home"], bridge=True)
            if not room["ok"]:
                self.gap()
                self.say("S4.tools", **{name: room["fields"][name] for name in ("need", "drive", "free")})
                build = told = False
        if not build and not told:
            self.say("Q3.out_ffb" if FFB in parts else "Q3.out_dashboard")
        picked.update(bridge="build" if build else "declined", missing=missing)
        if not build and FFB in parts:
            parts.remove(FFB)

    def may_copy(self, picked):
        """The write test of the game's folder, before the summary says that MOZA.xml goes there."""
        one = checks.mappings_writable(self.world, self.record["live"])
        self.log.add("check mappings: %s, %s" % ("ok" if one["ok"] else "no", one["detail"]))
        if not one["ok"]:
            self.gap()
            self.world.say(self.sentence(one["sentence"] or "mappings.none", one))
            picked["left_out"][BINDINGS] = screens.TEXTS["out.mappings"]

    def in_the_game(self):
        """The program is in the game's own folder for profiles: the game and MOZA.xml need no step."""
        return same(checks.own_place(self.record["home"]), self.record["live"])

    # -- the plan of work

    def set_up(self, found, picked, parts):
        """The steps of section 7.3 that set `parts` up, with the bridge when it is to be built."""
        ids, live = [], self.record["live"]
        if not self.in_the_game() and not same(self.world.user_env("SCDASH_LIVE"), live):
            ids.append("H2")
        if {DASHBOARD, GUIDE} & set(parts) and not found["zstandard"]["ok"]:
            ids.append("H3")
        if picked["bridge"] == "build":
            ids += [TOOL_STEPS[tool] for tool in picked["missing"]] + ["B4"]
        if FFB in parts:
            ids += ["F1", "F2" if picked["autostart"][FFB] else "F3"]
        if DASHBOARD in parts:
            ids += [] if found["ab6"]["ok"] and found["mtq"]["ok"] else ["D1"]
            ids += (["D2"] if picked["autostart"][DASHBOARD] else []) + ["D3", "D4"]
        if GUIDE in parts:
            ids += ["G1", "G2", "G3"]
        if BINDINGS in parts:
            ids += [] if self.in_the_game() or BINDINGS in picked["left_out"] else ["M1"]
            ids.append("M2")
        return ids

    def start(self, ids, picked, gone=()):
        """W3, its question, and the work. `gone`: the parts that are taken away."""
        say, home = [("W3.head", {})], self.world.shown(self.record["home"])
        signin = {part: screens.TEXTS["W3.signin"] if picked["autostart"].get(part) else "" for part in WITH_A_SERVICE}
        if gone:
            say.append(("W3.take_away", {"parts": listed([label(part) for part in gone])}))
        if "R.desktop" in ids:
            say.append(("W3.desktop_off", {}))
        if "H1" in ids:
            say += [("W3.home", {"home": home}), ("W3.home_other", {})]
        elif self.record["mode"] == "in-place" and "Z1" in ids:
            say.append(("W3.in_place", {"home": home}))
        tools = [screens.TEXTS["tool." + tool] for tool, step in TOOL_STEPS.items() if step in ids]
        lines = (("U2", "W3.files", {}), ("H2", "W3.live", {}), ("H3", "W3.zstandard", {}),
                 ("B4", "W3.tools" if tools else "W3.bridge", {"tools": listed(tools)} if tools else {}),
                 ("F1", "W3.ffb", {"signin": signin[FFB]}), ("D3", "W3.dashboard", {"signin": signin[DASHBOARD]}),
                 ("G1", "W3.guide", {}), ("M1", "W3.bindings", {}), ("M2", "W3.cards", {}))
        say += [(text_id, fields) for step, text_id, fields in lines
                if step in ids and not (step == "M2" and "M1" in ids)]
        disk, minutes = cost(ids)
        say.append(("W3.time", {"minutes": minutes}) if disk == "0 MB" else
                   ("W3.sum", {"disk": disk, "minutes": minutes}))
        self.gap()
        for text_id, fields in say:
            self.say(text_id, **fields)
        if not self.yes("start", screens.TEXTS["W3.start"]):
            self.say("W3.no")
            raise Stop(QUIT)
        bridge = {"build": "not-asked"}.get(picked["bridge"], picked["bridge"])
        return self.begin(ids, parts={part: part in picked["parts"] for part in PARTS}, bridge=bridge,
                          autostart={part: bool(picked["autostart"].get(part)) for part in WITH_A_SERVICE},
                          desktop=picked["desktop"], left_out=picked["left_out"])

    def begin(self, ids, **known):
        """Write the plan of work down and do it. The first thing that is written."""
        record = self.record
        record.update(steps=ids, steps_done=[], skipped=[], left_out={}, finished=False, window_later=False,
                      date=self.world.now().isoformat(timespec="seconds"))
        record.update(known)
        python = self.log.python_installed()
        if python and python not in record["installed_by_setup"]:
            record["installed_by_setup"] = record["installed_by_setup"] + [python]
        self.save()
        self.log.prune()
        return self.work()

    def save(self):
        """In a dry run once: the words of one save say all of them."""
        if not (self.dry and self.saved):
            state.save(self.world, self.folder, self.record)
            self.saved = True

    def note(self, known):
        """What a step is about to do, in the record before it does it."""
        self.record.update(known)
        self.save()

    # -- the work

    def options(self):
        record = self.record
        python = record["python"] if self.world.is_file(record["python"]) else self.world.this_python()
        building = any(step in record["steps"] for step in ("B4", "U1"))
        return {"source": self.copy_from, "repo": record["home"], "python": python, "live": record["live"],
                "parts": dict(record["parts"]), "autostart": dict(record["autostart"]), "desktop": record["desktop"],
                "in_place": record["mode"] == "in-place", "note": self.note,
                "protoc": checks.find_protoc(self.world) if building else None}

    def work(self):
        """Do what is left of the plan of work."""
        self.at_work = True
        if not self.resumed:                           # else the lines go on under the first copy's
            self.gap()
        record, results = self.record, []
        stays = self.dry or "R.all" in record["steps"]           # a removal deletes the copy it would be handed to
        for step in list(record["steps"]):
            if step in record["steps_done"] or step in record["skipped"] or step not in record["steps"]:
                continue
            if step not in BEFORE_THE_HOME and not stays and not same(self.source, record["home"]):
                code = self.hand_over()
                if code is not None:
                    return code
            result = self.one(step)
            if step == "Z2":
                results = result["fields"].get("results", [])
        if "R.all" in record["steps"]:
            return self.removed()
        return self.finish(results)

    def hand_over(self):
        """The home's own copy does the rest and gives its exit code; None when it cannot, or Windows would not start
        it: then this copy goes on."""
        record = self.record
        if not self.steps.whole_setup(self.world, copy.deepcopy(record)):
            self.log.add("the Setup in %s is not whole: this one goes on" % record["home"])
            self.source = record["home"]
            return None
        args = [self.options()["python"], "-X", "utf8", join(record["home"], "tools\\install.py"), "--continue"]
        if self.answers is not None and self.answers_file:
            args += ["--answers", self.answers_file]
        env = {state.LOG_VARIABLE: self.log.path} if self.log.path else {}
        try:
            ran = self.world.run(args, HAND_OVER_S, env=env, attached=True)
        except KeyboardInterrupt:                      # the copy got it too, and said so
            raise Stop(QUIT) from None
        if ran.code is None:
            self.source = record["home"]
        return ran.code

    def call(self, step):
        """One try of a step. A step that raises has failed."""
        kind, _, what = step.partition(".")
        record, options = copy.deepcopy(self.record), self.options()
        try:
            if kind == "O":
                return self.steps.undo(self.world, record, options, what)
            if kind == "R":
                return self.steps.remove(self.world, record, options, None if what == "all" else [what],
                                         record["keep_data"] if what == "all" else True)
            if step in ("U1", "U2"):
                return (self.steps.update if step == "U1" else self.steps.restore)(self.world, record, options)
            if step == "Z2" and self.dry:              # nothing was done, and the look opens the flight base
                return checks.result(step, True, None, "dry run", results=[])
            if step == "Z2":
                return checks.result(step, True, results=self.steps.checks(self.world, record, options))
            return self.steps.run(step, self.world, record, options)
        except Exception as error:                     # noqa: BLE001 - the person gets a sentence, the log the rest
            self.log.add(traceback.format_exc().rstrip())
            return checks.result(step, False, None, "%s: %s" % (type(error).__name__, error), "S12")

    def one(self, step):
        """A step with its lines, until it is done or skipped (section 9)."""
        steps, tries = self.record["steps"], 0
        self.say("W4.step", number=steps.index(step) + 1, total=len(steps), step=self.step_name(step))
        while True:
            result = self.call(step)
            fields, cause = result["fields"], result["fields"].get("cause") or result["sentence"]
            self.log.add("step %s: %s%s, %s" % (step, "ok" if result["ok"] else "failed", ", skipped" if
                                                fields.get("skipped") else "", cause or result["detail"] or "done"))
            self.record.update(fields.get("record") or {})
            if fields.get("restart"):
                self.restart(step, result)
            if fields.get("skipped"):
                why = self.sentence(cause, result, step) if cause else result["detail"]
                self.say("W4.skipped", why=why.replace("\n", " "))
                if cause:
                    self.leave_out(step, fields.get("why") or screens.TEXTS[
                        {"again.foreign_profile": "out.foreign", "repair.lost": "out.files",
                         "again.cut_off": "out.files"}.get(cause, "out.other")])
            elif result["ok"]:
                self.say("W4.ok")
            else:
                tries += 1
                if self.try_again(step, result, cause, tries):
                    continue
                self.save()
                return result
            for line in fields.get("left") or []:
                self.world.say(line)
            for name in fields.get("kept") or []:
                self.say("again.kept_yours", name=name)
            self.done(step, fields)
            return result

    def done(self, step, fields):
        record = self.record
        record["steps_done"] = record["steps_done"] + [step]
        if step == "B4":
            record["bridge"] = "built"
        elif step == "D1":
            record["joystick"] = "yours" if fields.get("yours") else "off" if fields.get("off", True) else None
        elif step in ("D4", "G3") and fields.get("window") is False:
            record["window_later"] = True
        elif step == "U1":
            record["steps"] = [s for s in record["steps"] if self.after_update(s, fields)]
        elif step == "R.all":
            state.forget(self.world, self.folder)
            return
        self.save()

    def restart(self, step, result):
        """Windows wants a restart: the next run goes on from here."""
        if result["ok"]:
            self.record["steps_done"] = self.record["steps_done"] + [step]
        self.save()
        self.say("S13")
        raise Stop(FAILED)

    def try_again(self, step, result, cause, tries):
        """The prompt after a failure: True to try again; what is skipped is noted; Q ends the run."""
        first = tries == 1 and result["fields"].get("retry") is not False
        part = PART_OF.get(step[0]) if "." not in step else None
        if cause == "game_running" or cause == "S6":
            text = screens.render("B4.wait" if step == "B4" else "S6")
            default = (True, "") if self.answers is None or first else (False, "S")
            again = self.ask("game_running", text, default, {"s": False, "S": False}.get, "S, Q")
            why = screens.TEXTS["out.game"]
        else:
            self.world.say(self.sentence(cause or "S12", result, step))
            whole = step in ("H1", "U1")
            text = "fail.all" if whole else "fail.bridge" if part == "bridge" else "fail.part" if part else "fail.step"
            default = (True, "R") if first else (False, "Q" if whole else "S")
            read = {"r": True} if whole else {"r": True, "s": False}
            again = self.ask("fail", screens.TEXTS[text], default, lambda typed: read.get(typed.lower()),
                             "R, Q" if whole else "R, S, Q")
            if whole and not again:
                if self.answers is None:
                    raise Quit
                raise Stop(FAILED)
            why = screens.render("out.failed", step=self.step_name(step))
        if not again:
            self.skip(step, part, result["fields"].get("why") or why, later=cause in ("game_running", "S6"))
        return again

    def skip(self, step, part, why, later):
        """The person skipped a step: what cannot work without it is not tried. `later`: only because the game runs,
        so the part stays one that Repair sets up."""
        record = self.record
        waiting = [s for s in record["steps"] if s not in record["steps_done"]]
        away = [s for s in waiting if part and "." not in s and PART_OF.get(s[0]) == part] or [step]
        self.leave_out(step, why)
        if part == "bridge":
            record["bridge"] = "failed"
            if record["parts"].get(FFB):
                away += [s for s in waiting if s[0] == "F"]
                record["left_out"][FFB] = screens.TEXTS["out.bridge"]
        record["skipped"] = record["skipped"] + away
        for one in PARTS:                              # a part nothing was done for is not one to check or remove
            mine = [s for s in record["steps"] if "." not in s and PART_OF.get(s[0]) == one]
            if mine and not later and all(s in record["skipped"] for s in mine):
                record["parts"][one] = False

    def leave_out(self, step, why):
        part = "program" if step == "U2" else PART_OF.get(step[0]) if "." not in step else None
        if part:
            self.record["left_out"][part] = why

    # -- the end

    def finish(self, results):
        record = self.record
        record.update(finished=True, date=self.world.now().isoformat(timespec="seconds"))
        self.save()
        told = ("telemetry", "cockpit", "ffb", "dashboard", "guide", "bindings")
        odd = [one for one in results if not one["ok"] and one["id"] not in told and one["fields"].get("known", True)
               and not (one["id"] in ("bridge", "rust", "protoc", "cpp") and record["bridge"] != "built")]
        if odd:
            self.gap()
            self.show_rows(odd)
        self.by_hand(results)
        self.gap()
        self.say("W6.head")
        code = FAILED if record["left_out"] or record["skipped"] else DONE
        for part in ("program", "bridge") + PARTS:
            code = self.end_of(part, {one["id"]: one for one in results}, code)
        if record["window_later"]:
            self.say("W6.window_later")
        if {"H1", "U1"} & set(record["steps"]):
            self.say("W6.delete")
        self.say("W6.tail" if record["mode"] == "copy" else "W6.tail_in_place")
        self.say("W6.guides", home=self.world.shown(record["home"]))
        if self.log.path:
            self.say("W6.log", log=self.world.shown(self.log.path))
        return self.close(code)

    def end_of(self, part, found, code):
        """W6's line for a part, and the exit code with what the final check says of it."""
        record, one, name = self.record, found.get(part), label(part).ljust(14)
        if part == "program" and part in record["left_out"]:
            self.say("W6.part", part=name, says=record["left_out"][part])
        elif part in record["left_out"]:
            self.say("W6.left_out", part=name, why=record["left_out"][part])
        elif part in ("program", "bridge") or not record["parts"].get(part):
            pass
        elif part == FFB:
            waiting = one and one["fields"].get("waiting")
            if waiting:
                self.say("W6.ffb", what=screens.TEXTS["W6.ffb." + waiting])
            else:
                self.say("W6.ffb.ready")
        elif part == BINDINGS:
            self.say("W6.bindings.held" if one and one["ok"] else "W6.bindings")
        elif one and not one["ok"]:
            self.say("W6.part", part=name, says=one["fields"].get("says") or one["detail"])
            return FAILED
        elif part == DASHBOARD:
            signin = screens.TEXTS["W6.dashboard.signin"] if record["autostart"].get(DASHBOARD) else ""
            address = one["fields"].get("address") if one else None
            self.say("W6.dashboard", address=address or "http://127.0.0.1:47826/", signin=signin)
        else:
            self.say("W6.guide")
        return code

    def by_hand(self, results, checking=False):
        """W5: what only the person can do, each with what the check says of it. The count is of what is open. After
        *Check* only what is known to be open: its rows say the rest."""
        record, found = self.record, {one["id"]: one for one in results}
        chosen = {part for part in PARTS if record["parts"].get(part)}
        wanted = [("telemetry", FFB in chosen or (DASHBOARD in chosen and record["bridge"] == "built")),
                  ("cockpit", FFB in chosen), ("bindings", BINDINGS in chosen and self.ours_to_load(found.get(BINDINGS)))]
        items = []
        for need, matters in wanted:
            if matters:
                one = found.get(need)
                known = one is None or one["fields"].get("known", True)
                text_id = self.cockpit_step() if need == "cockpit" else "W5." + need
                items.append((text_id, "x" if one and one["ok"] else " " if known else "?"))
        if checking:
            items = [item for item in items if item[1] == " "]
        open_ones = sum(mark != "x" for _, mark in items)
        if open_ones:
            self.gap()
            if open_ones == 1:
                self.say("W5.head_one")
            else:
                self.say("W5.head", count=screens.TEXTS["W5." + {2: "two", 3: "three"}[open_ones]])
            self.gap()
            for text_id, mark in items:
                self.say(text_id, mark=mark)
        note = {"off": "W5.joystick", "yours": "W5.joystick_yours"}.get(record["joystick"])
        if DASHBOARD in chosen and note and not checking:
            self.gap()
            self.say(note)

    def cockpit_step(self):
        """W5's step in MOZA Cockpit, by the base this PC has. It looks for itself: a run that goes on, an update and
        *Check* have no results of `look`, and the final check has no row for a base."""
        base = checks.base_word({"ab6": checks.ab6(self.world), "ab9": checks.ab9(self.world)})
        return "W5.cockpit.ab9" if base == "AB9" else "W5.cockpit"

    def ours_to_load(self, one):
        """Whether the MOZA.xml in the game's folder is this program's: beside another one, "Load, pick MOZA" would load
        that. `one`: the final check's row, None when nothing was checked."""
        if one is None:
            return BINDINGS not in self.record["left_out"]
        return one["ok"] or one["fields"].get("copy", "same") == "same"

    def show_rows(self, results):
        width = max(16, *(len(one["fields"].get("label", "")) for one in results))
        for one in results:
            self.say("check.row", label=one["fields"].get("label", one["id"]).ljust(width),
                     says=one["fields"].get("says") or one["found"] or one["detail"])

    def close(self, code):
        """`Install.cmd` waits by itself when the exit code is not 0."""
        self.dry_end()
        if code == DONE:
            if self.answers is None:
                self.world.ask(screens.TEXTS["W6.close"] + " ")
            else:
                self.say("W6.close")
        return code

    # -- running it again

    def offer_update(self):
        """The question when this copy is newer than the installed one; None to go on to the menu."""
        record = self.record
        here = same(self.source, record["home"])
        if record["mode"] == "in-place":
            if not here:
                self.say("again.clone")
                self.copy_from = record["home"]
            return None
        needed = self.steps.update_needed(self.world, copy.deepcopy(record), self.options())
        fields = needed["fields"]
        if not needed["ok"] or not fields.get("newer"):
            if needed["sentence"]:
                self.world.say(self.sentence(needed["sentence"], needed, "U1"))
                self.gap()
            self.copy_from = record["home"]
            return None
        if not self.yes("update", screens.render("again.newer", new=fields["offered"], old=fields["installed"])):
            self.copy_from = record["home"]
            self.gap()
            return None
        ids = ["U1"] + (["B4"] if record["bridge"] == "built" else [])
        if record["parts"].get(FFB):
            ids.append("F2" if record["autostart"].get(FFB) else "F3")
        if record["parts"].get(DASHBOARD):
            ids.append("D3")
        if record["parts"].get(BINDINGS) and not self.in_the_game():
            ids.append("M1")
        if record["parts"].get(GUIDE):                 # each looks first: a newer program may read the game another way
            ids += ["G1", "G2"]
        return self.begin(ids + ["Z2"], left_out={})

    def after_update(self, step, fields):
        """Whether a step planned with an update is still wanted, now that the update says what it did."""
        stopped = fields.get("stopped") or []
        return {"B4": fields.get("rebuild_bridge"), "F2": FFB in stopped, "F3": FFB in stopped,
                "D3": DASHBOARD in stopped}.get(step, True)

    def menu(self):
        """R1 and its four ways."""
        record = self.record
        parts = ", ".join(label(part) for part in PARTS if record["parts"].get(part))
        update = "\n" + screens.TEXTS["R1.update"] if record["mode"] == "copy" else ""
        text = screens.render("R1", parts=parts, date=self.day(record["date"]), update=update,
                              home=self.world.shown(screens.short_path(record["home"], 32)))
        way = self.ask("again", text, ("check", "1"), read_way, "1, 2, 3, 4, Q")
        return getattr(self, way)()

    def check(self):
        self.gap()
        result = self.call("Z2")
        if not result["ok"]:
            self.world.say(self.sentence("S12", result, "Z2"))
            return FAILED
        results, record = result["fields"]["results"], self.record
        self.say("check.head")
        self.show_rows(results)
        self.by_hand(results, checking=True)
        self.gap()
        told = [one for one in results if one["id"] in (DASHBOARD, GUIDE) or (one["id"] == "bridge" and
                                                                             record["bridge"] == "built")]
        return self.close(DONE if all(one["ok"] for one in told) else FAILED)

    def change(self):
        """The questions again, and only what they changed."""
        record = self.record
        found = self.look(record["home"])
        picked = self.choose(found, record)
        was = [part for part in PARTS if record["parts"].get(part)]
        now = [part for part in PARTS if part in picked["parts"]]
        gone = [part for part in was if part not in now]
        anew = {part for part in now if part not in was}
        ids = []
        for part in was:
            starts = bool(record["autostart"].get(part))
            if part in gone:
                ids += (["O." + part] if part in WITH_A_SERVICE else []) + ["R." + part]
            elif part in WITH_A_SERVICE and starts != picked["autostart"][part]:
                ids += ["O." + part] if starts else []
                anew.add(part)
        windows = {DASHBOARD, GUIDE} & set(now)
        if picked["desktop"] and not record["desktop"]:
            anew |= windows
        elif record["desktop"] and not picked["desktop"] and windows:
            ids.append("R.desktop")
        ids += self.set_up(found, picked, [part for part in now if part in anew])
        if not ids:
            self.gap()
            self.say("change.none")
            return self.close(DONE)
        return self.start(ids + ["Z2"], picked, gone)

    def repair(self):
        """The program's own files, then every step again for the parts that are installed; each looks first whether it
        is done. A file is put back from the copy this runs from, also when it is no newer version."""
        record = self.record
        self.copy_from = self.source
        found = self.look(record["home"])
        parts = [part for part in PARTS if record["parts"].get(part)]
        build = not found["bridge"]["ok"] and (record["bridge"] in ("built", "failed") or FFB in parts)
        picked = {"parts": parts, "autostart": record["autostart"], "desktop": record["desktop"], "left_out": {},
                  "bridge": "build" if build else record["bridge"],
                  "missing": [tool for tool in TOOL_STEPS if not found[tool]["ok"]]}
        picked["autostart"] = {part: bool(record["autostart"].get(part)) for part in WITH_A_SERVICE}
        files = ["U2"] if record["mode"] == "copy" else []
        return self.start(files + ["Z1"] + self.set_up(found, picked, parts) + ["Z2"], picked)

    def remove(self):
        """What goes, what stays, one question, and one more for the data."""
        record, home = self.record, self.world.shown(self.record["home"])
        clone = record["mode"] == "in-place"
        services = [part for part in WITH_A_SERVICE if record["parts"].get(part)]
        tools = [screens.TEXTS["tool." + tool] for start, tool in CAME_WITH
                 if any(one.startswith(start) for one in record["installed_by_setup"])]
        self.gap()
        self.say("remove.goes")
        if services:
            self.say("remove.services", parts=listed([label(part) for part in services]))
        if not clone:
            self.say("remove.program", home=home)
        self.say("remove.rest")
        if not clone and record["bridge"] in ("built", "failed"):
            self.say("remove.build")
        self.say("remove.stays")
        if clone:
            self.say("remove.stays_clone")
        if tools:
            self.say("remove.stays_tools" if len(tools) > 1 else "remove.stays_tool", tools=listed(tools))
        self.say("remove.stays_game")
        self.say("remove.stays_cockpit")
        if not self.yes("remove", screens.TEXTS["remove.ask"], False):
            self.say("W3.no")
            return QUIT
        keep = clone or self.keep_data(home)
        return self.begin(["O." + part for part in services] + ["R.all"], keep_data=keep)

    def keep_data(self, home):
        """The question about what the parts have written, with everything that D takes. True when there is nothing."""
        record, options = copy.deepcopy(self.record), self.options()
        windows = self.steps.windows_folder(self.world, record, options)
        size = self.steps.data_size(self.world, record, options)
        size += self.steps.folder_size(self.world, windows) if windows else 0
        if not size:
            return True
        self.gap()
        bridge = screens.TEXTS["remove.data.bridge"] if record["bridge"] == "built" else ""
        text = screens.render("remove.data", home=home, size=cost_words(size), bridge=bridge, windows=screens.render(
            "remove.data.windows", folder=self.world.shown(windows)) if windows else "")
        return self.ask("keep_data", text, (True, "K"), read_keep, "K, D, Q")

    def removed(self):
        record = self.record
        if "R.all" in record["skipped"]:
            record["finished"] = True
            self.save()
            return FAILED
        self.gap()
        self.say("remove.done", folder=self.world.shown(self.log.folder))
        return self.close(FAILED if record["skipped"] else DONE)


def cost_words(size):
    """Bytes as `160 MB` or `1.2 GB`."""
    mb = size / 1e6
    return "%.1f GB" % (mb / 1000) if mb >= 1000 else "%d MB" % max(1, round(mb))

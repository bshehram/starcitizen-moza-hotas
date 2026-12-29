"""Video 3, SC Guide: the guide it films, and what the hand does on it.

The data is real: the game's own tables, built the way ../../guide/screenshots/capture.py builds its pictures, in a temporary
folder, with no record of a player and nothing from a community site; it checks both and stops the film on a hit.
Two things are drawn, and the video says so: the Start menu, and Setup's window (its words are the installer's own).
A step's `do` is a function do_<name>(film, seconds, more); `film` is Guide below, kit/page.py's machine without a dashboard.
"""
import html
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import page
from story import REPO, Wrong

DESK_PAGE = (1920, 1080)
NEWS = "4.10.201.48085__5.0.205.33738"           # what is shown on the Changes page: the step from Alpha 4.10 to 5.0
SLOWLY = 5
KARNA = "#/blueprints/bp:bp_craft_ksar_rifle_energy_01"
RECORD = ".recpane .rec"
ASKING = [236, 0, 1310, 617]                      # the camera on the search box and what it finds
LIVE_TEXT = re.compile(r"\buex|scmdb|sc-trade|cargodeck\.|wiki api", re.I)


def game_tables():
    """guide/data of this checkout, or of the main one when this is a worktree: only its game tables are read."""
    for folder in (REPO, *REPO.parents):
        if (folder / "guide" / "data" / "game" / "live" / "blueprints.json").is_file():
            return folder / "guide" / "data"
    raise Wrong("The game's tables are not here. Make them, with the game closed: python tools/guide.py kb build")


class Guide(page.Film):
    """The machine with a guide of its own in place of a dashboard."""

    def __init__(self, folder):
        super().__init__(folder)
        sys.path.insert(0, str(REPO / "guide" / "screenshots"))
        import importlib.util
        spec = importlib.util.spec_from_file_location("guide_capture", REPO / "guide" / "screenshots" / "capture.py")
        self.maker = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.maker)
        self.home, self.trees, self.spots = Path(tempfile.mkdtemp(prefix="sc-howto-guide-")), {}, 0
        self.warp(0.25)

    def close(self):
        try:
            super().close()
        finally:
            shutil.rmtree(self.home, ignore_errors=True)

    # -- the guides

    def tree(self, which):
        """The page of a guide: "now" from the installed game's tables, "before" from the build before it."""
        if which not in self.trees:
            data, tree = game_tables(), self.home / which
            try:
                if which == "now":
                    tree.mkdir()
                    self.trees[which] = self.maker.build(tree, data / "game" / "live")
                    self.news(tree, data)
                else:
                    self.trees[which] = self.older(tree, data)
                self.maker.check_build(tree)
            except SystemExit as wrong:
                raise Wrong("The guide for the film was not built: %s" % wrong) from None
        return self.trees[which]

    def older(self, tree, data):
        """The guide as it was a build ago, opened by the shortcut after the game's patch: it knows both numbers."""
        shutil.copytree(self.tree("now").parents[2], tree)
        shutil.rmtree(tree / "guide" / "data" / "changes")
        for file in (data / "game" / "prev").glob("*.json"):
            shutil.copy2(file, tree / "guide" / "data" / "game" / "live")
        was, is_ = (json.loads((data / "game" / side / "blueprints.json").read_text(encoding="utf-8"))["_meta"]["build"] for side in ("prev", "live"))
        for file in (tree / "reference").glob("*.json"):         # the tables shared with the dashboard: the same in both builds
            table = json.loads(file.read_text(encoding="utf-8"))
            table["_meta"].update(build=was["version"] if isinstance(table["_meta"]["build"], str) else was, change=was["change"])
            file.write_text(json.dumps(table), encoding="utf-8")
        self.build(tree)
        import guide_app_support
        guide_app_support.write_status(tree, version=is_["version"])
        return tree / "guide" / "app" / "index.html"

    @staticmethod
    def build(tree):
        done = subprocess.run([sys.executable, "-B", str(REPO / "tools" / "guide.py"), "build", "--data", str(tree / "guide" / "data"),
                               "--ref", str(tree / "reference"), "--no-plan"], capture_output=True, text=True, encoding="utf-8", errors="replace")
        if done.returncode:
            raise Wrong("The guide for the film was not built: %s" % (done.stdout + done.stderr)[-800:])

    def news(self, tree, data):
        """What the patch to 5.0 changed, without the part about what a player owns and without the dashboard's tables."""
        source, target = data / "changes" / NEWS, tree / "guide" / "data" / "changes" / NEWS
        target.mkdir(parents=True)
        told = json.loads((source / "summary.json").read_text(encoding="utf-8"))
        told["touches"], told["tables"] = None, {k: v for k, v in told["tables"].items() if "/" not in k}
        (target / "summary.json").write_text(json.dumps(told), encoding="utf-8")
        for table in told["tables"]:
            shutil.copy2(source / (table + ".json"), target)
        self.build(tree)

    def show(self, address, ready, size=page.WIDE_PAGE):
        """A page of our own in front of the camera."""
        self.guard()
        self.shut()
        if self.edge is None:
            self.edge = self.browser()
        target = self.edge.new_page(address)
        if not target.wait(ready, 30):
            raise Wrong("The page did not draw: %s" % address)
        eyes = page.Eyes(self, "wide-%d" % (len(list(self.folder.glob("wide-*"))) + 1), target, size, page.SHARP)
        eyes.fit()
        self.eyes["wide"] = eyes
        eyes.start()
        self.page = self.line_to(target)
        self.page.call("Emulation.setFocusEmulationEnabled", {"enabled": True})
        self.away()
        time.sleep(1.2)

    def guide(self, which, route, size=page.WIDE_PAGE):
        self.show(self.tree(which).resolve().as_uri() + route, "window.SCG && SCG.frame && SCG.frame.phase() === 'ready'", size)

    def nobodys(self, step):
        super().nobodys(step)
        found = LIVE_TEXT.search(self.js("document.body.innerText") or "")
        if found:
            raise Wrong("The page of step %s names a community site: %s." % (step, found.group()))

    def near(self, css, above=60, tall=415):
        """The camera close to a part of the record: as wide as the record, from `above` over `css` on."""
        x, y, w, h = self.box(".recpane")
        self.look([x, max(y, min(self.box(css)[1] - above, y + h - tall)), w, tall])

    def on(self, title, route):
        """The record is open: a rehearsal of one scene begins without the ones before it."""
        if not self.js("[...document.querySelectorAll('.recpane .rh')].some((e) => e.getClientRects().length && e.textContent.includes(%s))" % json.dumps(title)):
            self.js("SCG.go(%s)" % json.dumps(route))
            self.ready(title)

    # -- the hand

    def move(self, where, seconds=0.7):
        """To the first words of what is meant: a cell of a table is wider than what it says."""
        if isinstance(where, str):
            x, y, w, h = self.box(where)
            where = (x + min(w / 2, 64), y + min(h / 2 + 5, 26))
        super().move(where, seconds)

    def spot(self, css, text=None, nth=0, whole=False):
        """The element `css` that says `text`, as a selector for the pointer and the camera."""
        self.spots += 1
        found = self.js("(() => { const t = %s, all = [...document.querySelectorAll(%s)].filter((e) => e.getClientRects().length && (t === null || (%s ? "
                        "e.textContent.trim() === t : e.textContent.includes(t)))); if (!all[%d]) return false; all[%d].setAttribute('data-film', '%d'); return true; })()"
                        % (json.dumps(text), json.dumps(css), "true" if whole else "false", nth, nth, self.spots))
        if not found:
            raise Wrong("Nothing on the page is %s with %r." % (css, text))
        return '[data-film="%d"]' % self.spots

    def scroll(self, box, to, seconds=1.0, room=90):
        """The wheel, softly (filmed slower than it is shown, so that it runs smoothly): `to` is a selector that then stands near the top of `box`, or a number of pixels from its top."""
        # Every section keeps its own record on the page: the one that shows is meant.
        seen = "[...document.querySelectorAll(%s)].find((e) => e.getClientRects().length)" % json.dumps(box)
        top = self.js(seen + ".scrollTop")
        end = to if isinstance(to, (int, float)) else self.js(
            "(() => { const b = %s, e = document.querySelector(%s); return b.scrollTop + e.getBoundingClientRect().top - b.getBoundingClientRect().top - %d; })()" % (seen, json.dumps(to), room))
        end = max(0, min(end, self.js("(() => { const b = %s; return b.scrollHeight - b.clientHeight; })()" % seen)))
        begin, from_, seconds = time.monotonic(), self.now(), seconds * SLOWLY
        while True:
            part = min(1.0, (time.monotonic() - begin) / seconds)
            soft = part * part * (3 - 2 * part)
            self.js("%s.scrollTop = %f" % (seen, top + (end - top) * soft))
            if part >= 1:
                break
            time.sleep(0.01)
        self.mark("slow", t=from_, to=round(self.now(), 3), speed=SLOWLY)
        self.step_began += seconds - seconds / SLOWLY

    def keys(self, *names):
        for name in names:
            self.mark("key", key=name)

    def control_k(self):
        self.keys("Ctrl", "K")
        for kind in ("rawKeyDown", "keyUp"):
            self.page.call("Input.dispatchKeyEvent", {"type": kind, "key": "k", "code": "KeyK", "windowsVirtualKeyCode": 75, "modifiers": 2})

    def write(self, text, each=0.17):
        for letter in text:
            self.page.call("Input.insertText", {"text": letter})
            time.sleep(each)

    def at_part(self, seconds, part):
        """Waits until this part of the step has gone by."""
        time.sleep(max(0, seconds * part - self.since()))

    def rest(self, seconds):
        self.over(seconds - self.since())

    def along(self, css, seconds):
        """The pointer goes along what is said: from one spot to the next, each for its share."""
        for n, one in enumerate(css):
            self.move(one, 0.6)
            time.sleep(max(0, seconds / len(css) - 0.6))

    def ready(self, title):
        """The record with this title is there."""
        if not self.page.wait("[...document.querySelectorAll('.recpane .rh')].some((e) => e.getClientRects().length && e.textContent.includes(%s))" % json.dumps(title), 6):
            raise Wrong("The record %s did not open." % title)
        time.sleep(0.25)


Film = Guide                                     # kit/page.py makes this one


# --- The sets -------------------------------------------------------------------------------------------------------

def desk(film):
    film.guide("now", KARNA, DESK_PAGE)


def now(film):
    film.guide("now", KARNA)


def fresh(film):
    film.guide("now", "#/search")


def before(film):
    film.guide("before", KARNA)


def changes(film):
    film.guide("now", "#/changes")


def gun(film):
    film.guide("now", "#/gear/gear:ksar_rifle_energy_01")


def drawn(film):
    file = film.home / "drawn.html"
    if not file.is_file():
        for name, icon in (("guide", "guide/app/icon/guide.ico"), ("dashboard", "dashboard/scdash.ico")):
            shutil.copy2(REPO / icon, film.home / (name + ".ico"))
        file.write_text(DRAWN.replace("%LINES%", json.dumps(setup_says())), encoding="utf-8")
    film.show(file.as_uri(), "document.readyState === 'complete'")


SETS = {"desk": desk, "now": now, "fresh": fresh, "before": before, "changes": changes, "gun": gun, "drawn": drawn}


# --- What a step does -------------------------------------------------------------------------------------------------

def do_leaf(film, seconds, more):
    """On the desk: from one section to the next, as a hand would."""
    film.look()
    for part, name in ((0.3, "Ships"), (0.46, "Gear"), (0.62, "Missions"), (0.78, "Places")):
        film.at_part(seconds, part)
        film.click(film.spot(".nav__a", name, whole=True), 0.5)
    film.rest(seconds)


def do_your_patch(film, seconds, more):
    """The number of the game's build, on top."""
    film.look()
    film.at_part(seconds, 0.12)
    film.look([964, 0, 940, 442])
    film.move((1500, 300), 0.6)
    film.move(film.spot(".build span", "5."), 1.2)
    film.at_part(seconds, 0.66)
    film.look()
    film.along([film.spot(".nav__a", n, whole=True) for n in ("Missions", "Ships", "Blueprints")], seconds * 0.3)
    film.rest(seconds)


def do_open_it(film, seconds, more):
    """The drawn Start menu: the button, the folder, SC Guide."""
    film.look()
    film.at_part(seconds, 0.1)
    film.click("#start", 0.9)
    film.js("menu(true)")
    film.at_part(seconds, 0.38)
    film.click("#folder", 0.8)
    film.js("folder(true)")
    film.look([420, 200, 1080, 509])
    film.at_part(seconds, 0.72)
    film.click("#guide", 0.7)
    film.rest(seconds)


def do_ask(film, seconds, more):
    """The search: the box, Ctrl K, some letters."""
    film.look()
    film.along([film.spot(".nav__a", n, whole=True) for n in ("Blueprints", "Ships", "Places")], seconds * 0.36)
    film.at_part(seconds, 0.42)
    film.look(ASKING)
    film.click([700, 36], 0.9)
    film.control_k()
    film.at_part(seconds, 0.74)
    film.write("karna")
    film.rest(seconds)


def do_pick(film, seconds, more):
    """All the names with it; the rifle's blueprint."""
    film.look(ASKING)
    row = film.spot(".hit .row__name", "Karna Rifle", whole=True)
    film.along([film.spot(".hit .row__name", 'Karna "%s" Rifle' % n, whole=True) for n in ("Alpine Sunset", "Valor")], seconds * 0.42)
    film.move(row, 0.8)
    film.at_part(seconds, 0.84)
    film.click(row, 0.2)
    film.away()
    film.ready("Karna Rifle")
    film.look(".recpane")
    film.rest(seconds)


def do_recipe(film, seconds, more):
    """Down to the recipe: what goes in, line by line."""
    film.on("Karna Rifle", KARNA)
    film.look(".recpane")
    head = film.spot(".recpane .cap", "Crafting", whole=True)
    film.move(".recpane .rh", 0.5)
    film.scroll(RECORD, head, 1.4, 20)
    film.near(film.spot(".recpane *", "Craft time", whole=True), 14, 470)
    film.at_part(seconds, 0.24)
    for part, name in ((0.24, "Riccite"), (0.42, "Beryl"), (0.56, "Beradom")):
        film.at_part(seconds, part)
        film.move(film.spot(".recpane td", name), 0.6)
    film.at_part(seconds, 0.8)
    film.move(film.spot(".recpane dd, .recpane .sg *", "180"), 0.8)
    film.rest(seconds)


def do_quality(film, seconds, more):
    film.near(film.spot(".recpane td", "Recoil"), 90)
    film.move(film.spot(".recpane td", "Recoil"), 0.8)
    film.at_part(seconds, 0.5)
    film.move(film.spot(".recpane td", "Fire Rate"), 0.8)
    film.rest(seconds)


def do_pool(film, seconds, more):
    """Where the blueprint comes from: its pool."""
    film.on("Karna Rifle", KARNA)
    film.look(".recpane")
    how = film.spot(".recpane .cap", "How to get it", whole=True)
    film.scroll(RECORD, how, 1.2, 60)
    film.near(how, 60)
    link = film.spot(".recpane a", "BP_MISSIONREWARD_CFP_Outpost_RegionAB")
    film.at_part(seconds, 0.3)
    film.move(link, 0.7)
    film.at_part(seconds, 0.45)
    film.click(link, 0.1)
    film.ready("BP_MISSIONREWARD")
    film.near(".recpane .rh", 0)
    film.at_part(seconds, 0.72)
    film.along([film.spot(".recpane td", "Karna Rifle"), film.spot(".recpane td", "Karna Rifle Battery")], seconds * 0.2)
    film.rest(seconds)


def do_jobs(film, seconds, more):
    """The jobs that draw from the pool."""
    jobs = film.spot(".recpane .cap", "Awards", whole=True)
    film.scroll(RECORD, jobs, 1.2, 20)
    film.near(jobs, 20)
    film.at_part(seconds, 0.25)
    film.move(film.spot(".recpane td", "Assistance needed"), 0.6)
    film.at_part(seconds, 0.5)
    film.move(film.spot(".recpane td", "Citizens for Prosperity"), 0.7)
    film.at_part(seconds, 0.75)
    film.move(film.spot(".recpane td", "Pyro", whole=True), 0.7)
    film.rest(seconds)


def do_standing(film, seconds, more):
    """The reputation each job asks for."""
    film.near(film.spot(".recpane .cap", "Awards", whole=True), 20)
    film.along([film.spot(".recpane th", "Standing"), film.spot(".recpane td", "0 to 21,150", whole=True), film.spot(".recpane td", "0 to 21,150", 1, whole=True)], seconds * 0.55)
    film.at_part(seconds, 0.62)
    film.move(film.spot(".recpane td", "350 to 21,150"), 1.0)
    film.rest(seconds)


def do_ore(film, seconds, more):
    """Back to the blueprint, and on to its first ore."""
    if not film.js("location.hash.includes('pool:')"):
        film.on("Karna Rifle", KARNA)
        film.js("SCG.go('#/go/pool:bp_missionreward_cfp_outpost_regionab')")
        film.ready("BP_MISSIONREWARD")
    film.look()
    film.click(".hb[aria-label=Back]", 0.7)
    film.ready("Karna Rifle")
    film.look(".recpane")
    film.at_part(seconds, 0.34)
    link = film.spot(".recpane td a", "Riccite")
    film.scroll(RECORD, link, 0.7, 220)
    film.near(link, 180)
    film.at_part(seconds, 0.5)
    film.click(link, 0.7)
    film.ready("Riccite")
    film.near(film.spot(".recpane th", "Place"), 26)
    film.at_part(seconds, 0.72)
    film.along([film.spot(".recpane td", "Adir"), film.spot(".recpane td", "Bloom"), film.spot(".recpane td", "Vatra")], seconds * 0.25)
    film.rest(seconds)


def do_place(film, seconds, more):
    """The place, and what else is there."""
    link = film.spot(".recpane a", "Bloom", whole=True)
    film.scroll(RECORD, link, 1.0, 260)
    film.near(link, 200)
    film.at_part(seconds, 0.24)
    film.click(link, 0.7)
    film.ready("Bloom")
    film.near(film.spot(".recpane a", "Riccite"), 330)
    film.at_part(seconds, 0.45)
    film.move(film.spot(".recpane a", "Riccite"), 0.7)
    film.at_part(seconds, 0.62)
    film.move(film.spot(".recpane a", "Beradom"), 0.7)
    film.rest(seconds)


def do_ship(film, seconds, more):
    """A ship: found with the search, then its figures."""
    film.look(ASKING)
    film.control_k()
    film.move([700, 36], 0.5)
    film.write("aurora mk ii", 0.07)
    if not film.page.wait("[...document.querySelectorAll('.hit .row__name')].some((e) => e.textContent === 'RSI Aurora Mk II')", 5):
        raise Wrong("The search did not find the ship.")
    film.click(film.spot(".hit .row__name", "RSI Aurora Mk II", whole=True), 0.5)
    film.away()
    film.ready("RSI Aurora Mk II")
    film.near(".recpane .rh", 0)
    film.at_part(seconds, 0.46)
    cargo = film.spot(".recpane *", "Cargo", whole=True)
    film.scroll(RECORD, cargo, 0.8, 30)
    film.near(cargo, 30)
    film.at_part(seconds, 0.74)
    guns = film.spot(".recpane .cap", "Stock weapons and shields")
    film.scroll(RECORD, guns, 1.0, 30)
    film.near(guns, 30)
    film.rest(seconds)


def do_mission(film, seconds, more):
    film.look(ASKING)
    film.control_k()
    film.move([700, 36], 0.5)
    film.write("minor mining job", 0.06)
    if not film.page.wait("[...document.querySelectorAll('.hit')].some((e) => e.textContent.includes('Minor Mining Job'))", 5):
        raise Wrong("The search did not find the mission.")
    film.click(film.spot(".hit .row__name", "Minor Mining Job"), 0.5)
    film.away()
    film.ready("Minor Mining Job")
    film.near(".recpane .rh", 0)
    film.at_part(seconds, 0.6)
    film.along([film.spot(".recpane a", "Recco"), film.spot(".recpane a", "BP_MISSIONREWARD")], seconds * 0.35)
    film.rest(seconds)


def do_newer(film, seconds, more):
    """The game has been patched: the line on top."""
    film.look()
    film.at_part(seconds, 0.3)
    film.move(".band__k", 1.0)
    film.look([0, 0, 1240, 584])
    film.at_part(seconds, 0.7)
    film.move((1000, 86), 1.0)
    film.rest(seconds)


def do_repair(film, seconds, more):
    """The drawn Start menu again, then Setup's window: 3, yes, and it works."""
    film.look()
    film.js("menu(true); folder(true)")
    film.at_part(seconds, 0.2)
    film.click("#setup", 0.8)
    film.js("setup(0)")
    film.away()
    for part, n in ((0.52, 1), (0.6, 2), (0.7, 3), (0.76, 4), (0.8, 5), (0.84, 6)):
        film.at_part(seconds, part)
        film.js("setup(%d)" % n)
    film.rest(seconds)


def do_changes(film, seconds, more):
    """What the patch changed: the counts, then a list."""
    film.look()
    film.at_part(seconds, 0.12)
    film.look([240, 330, 914, 415])
    film.move(film.spot("td", "Personal weapons"), 0.9)
    film.at_part(seconds, 0.45)
    film.click(film.spot("tr[data-table=fps_weapons] td[data-kind=added] a"), 0.8)
    film.page.wait("document.querySelectorAll('.row[data-kind=added]').length > 5", 5)
    film.at_part(seconds, 0.6)
    film.look([964, 139, 940, 442])
    film.move(film.spot(".row[data-kind=added] a", "Model-K2 Rifle", whole=True), 0.8)
    film.rest(seconds)


def do_limits(film, seconds, more):
    """What the game's files do not hold, in the guide's own words."""
    film.guard()
    film.look(".recpane")
    line = film.spot(".recpane .cap", "Not in the files")
    film.scroll(RECORD, line, 2.2, 260)
    film.near(line, 240)
    film.move(line, 0.8)
    film.rest(seconds)


def do_yours(film, seconds, more):
    film.look()
    film.at_part(seconds, 0.1)
    film.move(film.spot(".nav__a", "Now", whole=True), 0.7)
    film.look([0, 72, 960, 452])
    film.along([film.spot(".nav__a", n, whole=True) for n in ("Plans", "Journal", "Hangar", "Notes")], seconds * 0.6)
    film.rest(seconds)


# --- What is drawn ------------------------------------------------------------------------------------------------------

def setup_says():
    """Setup's window for a Repair of the guide alone, part by part, in the installer's own words."""
    sys.path.insert(0, str(REPO / "tools" / "scinstall"))
    import screens
    say = screens.TEXTS
    steps = ["U2", "Z1", "G1", "G2", "G3", "Z2"]
    line = [say["W4.step"].format(number=n, total=len(steps), step=say["step." + s]) for n, s in enumerate(steps, 1)]
    ok = " " + say["W4.ok"]
    menu = say["R1"].format(parts="SC Guide", date="Dec 28", home=r"C:\...\starcitizen-moza-hotas", update="")
    plan = "\n".join([" 3", "", say["W3.head"], say["W3.files"], say["W3.guide"], say["W3.start"]])
    parts = [menu, plan, " y\n\n" + line[0] + ok, "\n" + line[1] + ok, "\n" + line[2], ok + "\n" + line[3] + ok, "\n" + line[4] + ok + "\n" + line[5] + ok]
    return [html.escape(p) for p in parts]


DRAWN = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>Drawing</title><style>
* { box-sizing: border-box; margin: 0; }
body { width: 1920px; height: 904px; overflow: hidden; font: 22px "Segoe UI", sans-serif; color: #1b1f24;
       background: radial-gradient(1300px 800px at 70% 20%, #24476b, #0f1c2c 70%); }
.bar { position: absolute; left: 0; right: 0; bottom: 0; height: 64px; background: #e8edf3; display: flex; justify-content: center; align-items: center; gap: 18px; }
#start { width: 52px; height: 52px; border-radius: 8px; display: grid; grid-template-columns: 17px 17px; gap: 3px; align-content: center; justify-content: center; }
#start i { width: 17px; height: 17px; background: #1476d4; } #start.on { background: #fff; }
.find { width: 300px; height: 42px; border-radius: 21px; background: #fff; border: 1px solid #cfd6de; padding: 6px 22px; color: #6b7480; font-size: 20px; }
.menu { position: absolute; left: 560px; bottom: 80px; width: 800px; height: 760px; border-radius: 14px; background: #f1f4f8; padding: 30px 44px; box-shadow: 0 24px 70px #0009;
        opacity: 0; transform: translateY(60px); transition: opacity .25s, transform .25s; }
.menu.on { opacity: 1; transform: none; }
.menu h2 { font-size: 24px; font-weight: 600; margin: 66px 0 12px; }
.menu > .find { position: absolute; left: 44px; right: 44px; top: 28px; width: auto; }
.menu b { display: block; font-weight: 400; color: #5a6470; margin: 12px 0 4px; }
.one { width: max-content; display: flex; align-items: center; gap: 20px; height: 62px; padding: 0 14px; border-radius: 8px; }
.dir { width: 38px; height: 28px; background: #f3c04b; border-radius: 4px; position: relative; } .dir::before { content: ""; position: absolute; left: 0; top: -6px; width: 18px; height: 8px; background: #d99e22; border-radius: 3px 3px 0 0; }
.app { width: 36px; height: 36px; border-radius: 8px; background: #b9c4d0; }
.open { position: absolute; left: 700px; top: 250px; width: 520px; height: 330px; border-radius: 14px; background: #fff; box-shadow: 0 18px 60px #0008; opacity: 0; transform: scale(.86); transition: .22s; pointer-events: none; }
.open.on { opacity: 1; transform: none; pointer-events: auto; }
.open h3 { text-align: center; font-size: 30px; font-weight: 600; margin: 34px 0 34px; }
.apps { display: flex; justify-content: space-around; padding: 0 22px; } .apps div { width: 150px; text-align: center; border-radius: 10px; padding: 14px 0; font-size: 22px; }
.apps img, .apps svg { width: 64px; height: 64px; display: block; margin: 0 auto 12px; }
.win { position: absolute; inset: 24px 150px 82px; background: #0c0c0c; border-radius: 10px; overflow: hidden; box-shadow: 0 24px 80px #000a; display: none; }
.win.on { display: block; } .win header { height: 46px; background: #f0f3f8; font-size: 20px; line-height: 46px; padding: 0 20px; }
.win pre { font: 29px/1.34 Consolas, monospace; color: #e4e4e4; padding: 18px 22px; white-space: pre-wrap; }
.win pre::after { content: "_"; }
</style></head><body>
<div class="menu"><div class="find">Search for apps, settings, and documents</div><h2>All</h2>
<b>F</b><div class="one"><span class="dir"></span>File Explorer</div><b>M</b><div class="one"><span class="app"></span>Microsoft Edge</div>
<b>S</b><div class="one" id="folder"><span class="dir"></span>SC MOZA</div><div class="one"><span class="app"></span>Settings</div></div>
<div class="open"><h3>SC MOZA</h3><div class="apps"><div><img src="dashboard.ico" alt="">SC Dashboard</div><div id="guide"><img src="guide.ico" alt="">SC Guide</div>
<div id="setup"><svg viewBox="0 0 64 64"><rect x="4" y="10" width="56" height="44" rx="5" fill="#fff" stroke="#7b8794" stroke-width="4"/><rect x="4" y="10" width="56" height="12" fill="#7b8794"/><circle cx="32" cy="38" r="8" fill="none" stroke="#7b8794" stroke-width="5"/></svg>Setup</div></div></div>
<div class="win"><header>Star Citizen on a MOZA rig: setup</header><pre></pre></div>
<div class="bar"><div id="start"><i></i><i></i><i></i><i></i></div><div class="find">Search</div></div>
<script>
const $ = (s) => document.querySelector(s), says = %LINES%;
function menu(on) { $(".menu").classList.toggle("on", on); $("#start").classList.toggle("on", on); }
function folder(on) { $(".open").classList.toggle("on", on); }
function setup(n) { menu(false); folder(false); $(".win").classList.add("on"); $("pre").innerHTML = says.slice(0, n + 1).join(""); }
</script></body></html>"""

"""Films the dashboard's own page: a service of its own with an invented session, in a browser nobody sees.

Nothing here reaches the dashboard a player has running, its data or a real game log: the service, its folder, its
port, the stand-in game and the stand-in telemetry are the ones the dashboard's own tests use (dashboard/tests), and
the browser starts through tools/headless.py, as every browser of this repo does.

A take is a folder with a picture of the page for each change (wide/, tall/) and marks.jsonl: what happened when.
The session itself (its sets, and what a step's `do` does) is in <video>/session.py.
"""
import base64
import datetime
import importlib.util
import json
import msvcrt
import sys
import tempfile
import threading
import time
from pathlib import Path

from story import OUT, REPO, VIDEOS, Wrong

DASH = REPO / "dashboard"
WIDE_PAGE = (1920, 904)          # the page as wide as the video's picture; its letters are then easy to read
TALL_PAGE = (1080, 1920)         # the page on a screen that stands upright
SHARP = 2.5                      # pictures larger than the page, for the close looks
FASTER = 6                       # a step with `fast` is filmed this many times longer, and shown at that speed
OUTSIDE = -1000                  # where the pointer is when it is not shown


class Eyes(threading.Thread):
    """Takes a picture of one page again and again, and keeps each one that differs from the last."""

    def __init__(self, film, name, target, size, sharp):
        super().__init__(daemon=True)
        self.film, self.name, self.target = film, name, target
        self.size, self.sharp = size, sharp
        self.on, self.over, self.count, self.fault = threading.Event(), False, 0, None
        self.folder = film.folder / name
        self.folder.mkdir()

    def fit(self):
        self.target.call("Emulation.setDeviceMetricsOverride", {
            "width": self.size[0], "height": self.size[1], "deviceScaleFactor": self.sharp, "mobile": False})

    def run(self):
        last = None
        try:
            while not self.over:
                if not self.on.wait(0.2):
                    continue
                at = self.film.now()
                with self.film.shutter:
                    shot = self.target.call("Page.captureScreenshot", {"format": "jpeg", "quality": 95, "optimizeForSpeed": True}, timeout=60)["data"]
                if shot != last:
                    self.count += 1
                    file = "%s/%05d.jpg" % (self.name, self.count)
                    (self.film.folder / file).write_bytes(base64.b64decode(shot))
                    self.film.mark("shot", t=at, eyes=self.name, file=file)
                    last = shot
                time.sleep(0.01)
        except Exception as wrong:                   # noqa: BLE001 - said by the film, in its own thread
            self.fault = wrong


class Film:
    """The machine: a set (a service and what it knows), the page in it, the pointer, the camera."""

    def __init__(self, folder):
        sys.path[:0] = [p for p in (str(DASH / "screenshots"), str(DASH / "tests"), str(DASH)) if p not in sys.path]
        import capture
        import test_page_browser
        import test_readouts
        self.capture, self.T, self.RD = capture, test_page_browser, test_readouts
        self.H = test_page_browser.H
        self.folder, self.began = folder, time.monotonic()
        self.shutter = threading.Lock()              # no click while a picture is taken: the page would lose it
        self.lock, self.marks = threading.Lock(), open(folder / "marks.jsonl", "a", encoding="utf-8")
        self.scene = self.edge = None
        self.eyes, self.at, self.fast = {}, (OUTSIDE, OUTSIDE), 1
        try:
            self.privacy = capture.Privacy()
        except SystemExit:                           # no game log on this PC, so nothing of anybody's to look for
            self.privacy = None
        self.mark("screen", w=round(WIDE_PAGE[0] * SHARP), h=round(WIDE_PAGE[1] * SHARP))

    # -- the clock and the marks

    def now(self):
        return time.monotonic() - self.began

    def mark(self, kind, t=None, **more):
        with self.lock:
            self.marks.write(json.dumps({"kind": kind, "t": round(self.now() if t is None else t, 3), **more}) + "\n")
            self.marks.flush()

    # -- a set

    def guard(self):
        if self.capture.game_running():
            raise Wrong("Star Citizen is running. Nothing is filmed while you play: try again after you quit.")

    def open(self, log, game=True, picks=(), actions=False, wide=WIDE_PAGE, env=()):
        """A new dashboard that has read `log` (a list of lines, session.py's) up to now. `picks`: ores with a lowest quality.
        `actions`: with the list of the game's own actions, which the dashboard makes from the installed game.
        `env`: more for the dashboard's environment, such as an invented folder for force feedback."""
        self.guard()
        self.shut()
        given = {"telemetry": {"enabled": True}, "joysticks": {"expected": []}}        # as Setup leaves it with no MOZA gear
        if actions:
            live = self.capture.default_live()
            if not live or not (Path(live) / "Data.p4k").is_file():
                raise Wrong("The list of the game's actions is made from the game itself. Say where it is: SCDASH_LIVE.")
            given["live"] = str(live)
        text = self.written(log)
        env = {"SCDASH_TEST_TRADE": str(DASH / "tests" / "tradedesk_standin.py"), **dict(env)}
        self.scene = self.capture.scene_class()(text, settings=given, stream=True, game=game, lead=1.0, until="all", env=env)
        self.capture.declare_5_0(self.scene.stream)
        # Scene moves the log's last line to just before now; these lines already have their own times.
        self.scene.inst.write_log(self.scene.stream.announce(text))
        self.scene.start(actions="" if actions else "off")
        if actions and not self.H.wait_until(lambda: ((self.H.state(self.scene.port) or {}).get("service") or {}).get("actions", {}).get("state") == "ready", 90):
            raise Wrong("The list of the game's actions was not made.")
        if self.edge is None:
            self.edge = self.browser()
        for name, size, sharp in (("wide", wide, SHARP), ("tall", TALL_PAGE, 1)):
            page = self.edge.new_page(self.scene.url)
            if not page.wait(self.capture.READY, 25):
                raise Wrong("The page did not draw.")
            eyes = Eyes(self, "%s-%d" % (name, len(list(self.folder.glob(name + "-*"))) + 1), page, size, sharp)
            eyes.fit()
            self.eyes[name] = eyes
            eyes.start()
        # The hands have a line of their own to the page: the camera's is busy.
        self.page = self.line_to(self.eyes["wide"].target)
        if picks:
            self.post("/api/picks/ores", {"ores": [{"ore": ore, "min_quality": least} for ore, least in picks]})
        time.sleep(1.5)

    def browser(self):
        class Edge(self.T.Edge):
            """The tests' browser, with the page's own soft changes, which the tests switch off."""

            @classmethod
            def _switches(cls, extra):
                args, off = super()._switches(extra)
                return [a for a in args if "reduced-motion" not in a], off
        found = self.T.find_edge()
        if not found:
            raise Wrong("Microsoft Edge is not here.")
        return Edge(found)

    def line_to(self, target):
        found = [t for t in self.edge._list() if t.get("id") == target.target_id]
        line = self.T.Target(found[0]["webSocketDebuggerUrl"])
        line.call("Runtime.enable")
        return line

    def watch(self, name):
        """One page in front and filmed: a page behind another loses the hand's clicks while the other is pictured."""
        for eyes in self.eyes.values():
            eyes.on.clear()
        time.sleep(0.3)
        line = self.page if name == "wide" else self.line_to(self.eyes[name].target)
        line.call("Page.bringToFront")
        self.eyes[name].on.set()
        time.sleep(0.4)

    def shut(self):
        for eyes in self.eyes.values():
            eyes.over = True
            eyes.join(70)
            self.edge.browser.call("Target.closeTarget", {"targetId": eyes.target.target_id}, timeout=10)
            eyes.target.close()
        self.eyes = {}
        if self.scene:
            self.scene.stop()
            self.scene = None

    def close(self):
        try:
            self.shut()
        finally:
            if self.edge:
                self.edge.close()
            self.marks.close()

    # -- what the game would write and send

    @staticmethod
    def stamp(t):
        ms = round(t * 1000)
        return datetime.datetime.fromtimestamp(ms // 1000, datetime.timezone.utc).strftime("<%Y-%m-%dT%H:%M:%S.") + "%03dZ> " % (ms % 1000)

    def written(self, lines):
        """Log lines as bytes: (how many seconds ago, text) each, or a text for now."""
        out = []
        for line in lines:
            ago, text = line if isinstance(line, tuple) else (0, line)
            when = self.stamp(time.time() - ago)
            out.append(when + text.replace("{now}", when.strip()))
        return ("\r\n".join(out) + "\r\n").encode("utf-8")

    def log(self, *lines):
        self.scene.inst.write_log(self.written(lines), "ab")

    def ship(self, cls, **now):
        """The ship's readings from now on, as the game's telemetry has them."""
        more = {"vehicle": {"state": {
            "master_mode": {"mode": now.pop("mode", "SCM"), "spooled": True},
            "shields": {"level": now.pop("shields", 1.0), "faces": [1.0]}, "health": now.pop("hull", 1.0)}}}
        balance = now.pop("balance", 412300)
        given = {"fuel": 0.8, "gear": "RETRACTED", "vtol": "RETRACTED", "power": self.RD.POWER_ALL, "cm": (48, 12), "lights": True, "lamp": False}
        message = self.RD.seated(cls=cls, **{**given, **now})
        self.capture.merge(message, more)
        message["actor"]["state"]["uec_balance"] = balance
        self.scene.stream.play([self.scene.stream.encode(message)])

    def foot(self, balance=412300):
        self.scene.stream.foot(balance)

    def start_game(self):
        self.scene.game.start()
        self.scene.with_game = True

    def fresh_log(self, lines):
        """The game has started: a new log, as it writes one at each start."""
        self.scene.inst.write_log(self.scene.stream.announce(self.written(lines)))

    # -- the length of a step

    def since(self):
        """How much of the step has gone by, in seconds."""
        return (time.monotonic() - self.step_began) / self.fast

    def over(self, seconds, *events, readings=None):
        """Lets `seconds` of the video go by. `events`: (part of it from 0 to 1, what to do). `readings` is called with
        that part a few times a second, for the ship's numbers."""
        begin, wait = time.monotonic(), max(0.1, seconds) * self.fast
        events = sorted(events, key=lambda e: e[0])
        while True:
            part = min(1.0, (time.monotonic() - begin) / wait)
            while events and events[0][0] <= part:
                events.pop(0)[1]()
            if readings and part < 1:
                readings(part)
            for eyes in self.eyes.values():
                if eyes.fault:
                    raise Wrong("The camera stopped: %s" % eyes.fault)
            if part >= 1:
                return
            time.sleep(0.12)

    # -- what is looked at, and the pointer

    def js(self, code):
        return self.page.js(code)

    def box(self, selector):
        found = self.js("(() => { const all = [...document.querySelectorAll(%s)].filter((e) => e.getClientRects().length); if (!all.length) return null;"
                        " const r = all.map((e) => e.getBoundingClientRect()); const x = Math.min(...r.map((b) => b.left)), y = Math.min(...r.map((b) => b.top));"
                        " return [x, y, Math.max(...r.map((b) => b.right)) - x, Math.max(...r.map((b) => b.bottom)) - y]; })()" % json.dumps(selector))
        if not found:
            raise Wrong("Nothing on the page is %r. It shows: %s" % (selector, self.js("(document.getElementById('view-host') || document.body).className")))
        return found

    def look(self, what=None):
        """What fills the picture from now on: a selector, [x, y, w, h] in the page's own measure, or all of it."""
        rect = [0, 0, *WIDE_PAGE] if what is None else self.box(what) if isinstance(what, str) else what
        x, y, w, h = rect
        room = 0 if what is None else 14
        self.mark("front", title="", rect=[round(v * SHARP) for v in (x - room, y - room, w + 2 * room, h + 2 * room)])

    def move(self, where, seconds=0.7):
        """The pointer goes to the middle of `where` (a selector or x, y), as a hand moves it."""
        if isinstance(where, str):
            x, y, w, h = self.box(where)
            where = (x + w / 2, y + h / 2)
        start = self.at if self.at[0] >= 0 else (min(WIDE_PAGE[0] - 1, where[0] + 420), min(WIDE_PAGE[1] - 1, where[1] + 330))
        begin = time.monotonic()
        while True:
            part = min(1.0, (time.monotonic() - begin) / seconds)
            soft = part * part * (3 - 2 * part)
            self.at = tuple(a + (b - a) * soft for a, b in zip(start, where))
            self.mark("mouse", x=round(self.at[0] * SHARP), y=round(self.at[1] * SHARP))
            self.page.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": self.at[0], "y": self.at[1], "button": "none", "buttons": 0})
            if part >= 1:
                return
            time.sleep(0.015)

    def click(self, where, seconds=0.7, until=None):
        """A click as a hand makes it. `until`: what is then true on the page (JavaScript). The page takes no click in the
        moment after it has drawn itself anew, so a click that did nothing is made once more, as a person would."""
        for n in range(3):
            self.page.wait("!document.querySelector('[aria-busy]')", 10)
            self.move(where, seconds if n == 0 else 0.1)
            time.sleep(0.25)
            self.mark("click")
            with self.shutter:
                time.sleep(0.05)
                for kind, down in (("mouseMoved", 0), ("mousePressed", 1), ("mouseReleased", 0)):
                    self.page.call("Input.dispatchMouseEvent", {"type": kind, "x": self.at[0], "y": self.at[1], "clickCount": 1,
                                                                "button": "none" if kind == "mouseMoved" else "left", "buttons": down})
            time.sleep(0.3)
            if until is None or self.page.wait(until, 1.5):
                return
        raise Wrong("A click on %s did not bring: %s" % (where, until))

    def type(self, text):
        for letter in text:
            self.page.call("Input.insertText", {"text": letter})
            time.sleep(0.13)

    def away(self):
        """No pointer in the picture."""
        if self.at[0] < 0:                           # nothing to take away; a page behind another answers only after seconds
            self.mark("mouse", x=OUTSIDE, y=OUTSIDE)
            return
        self.at = (OUTSIDE, OUTSIDE)
        self.mark("mouse", x=OUTSIDE, y=OUTSIDE)
        self.page.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": 2, "y": 2, "button": "none", "buttons": 0})

    def post(self, path, body):
        return self.js("window.scdash.post(%s, %s)" % (json.dumps(path), json.dumps(body)))

    def nobodys(self, step):
        """Stops when the page's words hold something of the person this PC belongs to."""
        found = self.privacy.hits(self.js(self.capture.PAGE_TEXT) or "") if self.privacy else []
        if found:
            raise Wrong("The page of step %s shows something of yours: %s." % (step, ", ".join(found)))

    def shows(self, view, seconds=15):
        if not self.page.wait("document.getElementById('view-host').classList.contains('v--%s')" % view, seconds):
            raise Wrong("The page shows %s, not %s." % (self.js("document.getElementById('view-host').className"), view))

    def warp(self, speed):
        """How fast the stars of the drawn game go by, in the pictures of a desk."""
        self.mark("warp", v=speed)


def session(name):
    """<video>/session.py: SETS, and a function do_<name> for each thing a step can do."""
    file = VIDEOS / name / "session.py"
    spec = importlib.util.spec_from_file_location("session_" + name, file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def turn():
    """Waits until no other film is being taken on this PC: two at once would both stutter. Windows ends it with the program."""
    ours, said = open(Path(tempfile.gettempdir()) / "sc-howto-film.lock", "a+b"), False
    while True:
        try:
            ours.seek(0)
            msvcrt.locking(ours.fileno(), msvcrt.LK_NBLCK, 1)
            return ours
        except OSError:
            if not said:
                print("Another video is being filmed. This one starts after it.", flush=True)
            said = True
            time.sleep(2)


def film(name, story, spoken):
    """A take: its folder with marks.jsonl and the pictures."""
    with turn():
        return taken(name, story, spoken)


def taken(name, story, spoken):
    folder = OUT / name / "takes" / datetime.datetime.now().strftime("%m%d-%H%M%S") / "out"
    folder.mkdir(parents=True)
    acts = session(name)
    machine, now = getattr(acts, "Film", Film)(folder), None          # a video's session.py can bring a machine of its own
    try:
        for step in story["steps"]:
            if "do" not in step:
                continue
            machine.guard()
            if step["set"] != now:
                now = step["set"]
                acts.SETS[now](machine)
            seconds = spoken[step["id"]] + step.get("pause", 0.35)
            machine.fast = FASTER if step.get("fast") else 1
            machine.watch("tall" if step["view"] == "desk-tall" else "wide")
            ready = getattr(acts, "before_" + step["do"].replace("-", "_"), None)
            if ready:                                # what the step needs and the video does not show: it then begins softly
                ready(machine)
                time.sleep(1.0)
            machine.mark("step", id=step["id"], soft=bool(ready))
            machine.step_began = time.monotonic()
            getattr(acts, "do_" + step["do"].replace("-", "_"))(machine, seconds, step.get("with"))
            machine.mark("off")
            machine.nobodys(step["id"])
            for eyes in machine.eyes.values():
                eyes.on.clear()
            print("  %s %s" % (step["id"], step["do"]), flush=True)
        machine.mark("end")
    except AssertionError as wrong:
        raise Wrong("The take was not finished: %s" % wrong) from None
    finally:
        machine.close()
    return folder

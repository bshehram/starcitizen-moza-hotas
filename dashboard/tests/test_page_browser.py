"""The page (stage 3) in a real browser: headless Edge, driven over the DevTools protocol, showing a
real service instance that follows a sample log.

What is checked: every view the service can send has a renderer and draws its own blocks; no text
on the page is under 18 px (as drawn: zoom and transforms count, font-size-adjust fails), in every
view, landscape and portrait, terminal region on and off, the toast and the offline banner too;
text from the log or the plan is never parsed as markup, and no markup writer is called by any
name nor anything outside the origin requested (a guard installed before the page's script);
every countdown moves with the one-second tick; picking a view by hand, going back to Live,
adding and removing a quick timer work with real pointer events; a refused change is shown, not
swallowed; Combat's objective outranks its tally and its controls' key shows only with a marked
row on screen; Now's countdown many hours out steps back for the next step; a quiet service
(keepalives only) stays live, a hung one (nothing at all on an open stream) raises the banner
and is connected to again, a crashed one raises it and a restarted one reloads the page; and
the base color: /theme.css colors the first paint by itself, a change of config.json
recolors the open page with no reload, a swap that fails keeps the colors and heals by itself,
a revision that is not one adds no link, and no base moves a fixed color.

The instance is the real service (`scdash.py run --background`) with a temporary data folder, a
free port, a stand-in game process (test_service_helpers.FakeGame) and a sample log whose times
are moved to just before now, so the board sees a session in progress. Edge runs with a profile
folder of its own and is closed through the DevTools protocol, then through the handle this test
holds; its feature that hands tabs to Windows' Alt+Tab list is off, so it registers none there
and no ending, a kill included, can leave one (T114, `Edge.NO_SHELL_TABS`). Skipped when Edge is
not installed (the repo is public; set SCDASH_EDGE to its path).

The helpers here (`Edge`, `shift_log`, `Scene`) are also what the page's capture scripts use."""
import base64
import json
import math
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import browser_gate
import scdash_testlib as lib
headless = browser_gate.helper()         # tools/headless.py: every test browser starts through it (T347, T350)
if headless is None:
    raise ImportError("tools/headless.py could not be loaded; no test browser starts without it (T350)")
import test_service_helpers as H
from scdash import plan as P

EDGE_PATHS = (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")
FLOOR_PX = 18                     # nothing under 18 px
SETTLE = 0.6                      # s: longer than app.js MOVED_MS, so the next test click is taken
TARGETS = ((1920, 1080), (1080, 1920))


def find_edge():
    env = os.environ.get("SCDASH_EDGE")
    if env and os.path.isfile(env):
        return env
    for p in EDGE_PATHS:
        if os.path.isfile(p):
            return p
    return None


# ---------------------------------------------------------------- a minimal DevTools client

# the desk panel's door to the Shops table (T1079)
SHOPS_GROUP = ["Shops", "What each shop sells, and who sells a thingShops table"]


class WS:
    """A WebSocket client, just enough for the DevTools protocol (text frames, no extensions)."""

    def __init__(self, url):
        assert url.startswith("ws://")
        hostport, _, path = url[5:].partition("/")
        host, _, port = hostport.partition(":")
        self.s = socket.create_connection((host, int(port)), timeout=30)
        key = base64.b64encode(os.urandom(16)).decode()
        self.s.sendall(("GET /%s HTTP/1.1\r\nHost: %s\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        "Sec-WebSocket-Key: %s\r\nSec-WebSocket-Version: 13\r\n\r\n" % (path, hostport, key)).encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += self.s.recv(4096)
        head, _, self.rest = buf.partition(b"\r\n\r\n")
        assert b" 101 " in head.split(b"\r\n")[0], head

    def _read(self, n):
        while len(self.rest) < n:
            b = self.s.recv(1 << 16)
            if not b:
                raise ConnectionError("closed")
            self.rest += b
        out, self.rest = self.rest[:n], self.rest[n:]
        return out

    def send(self, text):
        data = text.encode()
        hdr = bytearray([0x81])
        n = len(data)
        if n < 126:
            hdr.append(0x80 | n)
        elif n < 65536:
            hdr.append(0x80 | 126)
            hdr += struct.pack(">H", n)
        else:
            hdr.append(0x80 | 127)
            hdr += struct.pack(">Q", n)
        mask = os.urandom(4)
        hdr += mask
        self.s.sendall(bytes(hdr) + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))

    def recv(self):
        msg = b""
        while True:
            b0, b1 = self._read(2)
            op, n = b0 & 0x0F, b1 & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read(8))[0]
            payload = self._read(n)
            if op == 8:
                raise ConnectionError("ws closed")
            if op in (9, 10):
                continue
            msg += payload
            if b0 & 0x80:
                return msg.decode("utf-8", "replace")

    def close(self):
        try:
            self.s.close()
        except OSError:
            pass


class Target:
    def __init__(self, ws_url):
        self.ws = WS(ws_url)
        self.n = 0
        self.events = []

    def call(self, method, params=None, timeout=30):
        self.n += 1
        mid = self.n
        self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        self.ws.s.settimeout(timeout)
        while True:
            m = json.loads(self.ws.recv())
            if m.get("id") == mid:
                if "error" in m:
                    raise RuntimeError("%s: %s" % (method, m["error"]))
                return m.get("result", {})
            self.events.append(m)

    def take_events(self, method):
        out = [e for e in self.events if e.get("method") == method]
        self.events = [e for e in self.events if e.get("method") != method]
        return out

    def pump(self, seconds=0.05):
        """Read whatever events arrive in `seconds` (the protocol pushes them unasked), and no
        longer: under a flood of events (a page asking for a sheet in a loop) a read until the
        first quiet gap never ended (T039)."""
        end = time.monotonic() + seconds
        self.ws.s.settimeout(seconds)
        try:
            while time.monotonic() < end:
                self.events.append(json.loads(self.ws.recv()))
        except (socket.timeout, TimeoutError):
            pass
        finally:
            self.ws.s.settimeout(30)

    def js(self, expr, timeout=30):
        r = self.call("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True},
                      timeout=timeout)
        if "exceptionDetails" in r:
            raise RuntimeError("page script failed: %s" % (r["exceptionDetails"].get("exception", {}).get("description")
                                                            or r["exceptionDetails"].get("text")))
        return r.get("result", {}).get("value")

    def wait(self, expr, timeout=15.0, step=0.1):
        end = time.monotonic() + timeout
        while True:
            v = self.js(expr)
            if v or time.monotonic() >= end:
                return v
            time.sleep(step)

    def size(self, w, h):
        self.call("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "deviceScaleFactor": 1, "mobile": False})
        time.sleep(0.15)

    def screenshot(self, path):
        data = self.call("Page.captureScreenshot", {"format": "png"}, timeout=60)["data"]
        Path(path).write_bytes(base64.b64decode(data))

    def center(self, selector):
        r = self.js("(() => { const e = document.querySelector(%s); if (!e) return null; const r = e.getBoundingClientRect();"
                    " return r.width && r.height ? [r.x + r.width / 2, r.y + r.height / 2] : null; })()" % json.dumps(selector))
        if not r:
            raise AssertionError("nothing to click at %s" % selector)
        return r

    def click(self, selector):
        """A real pointer click: move, press and release at the element's center."""
        x, y = self.center(selector)
        for kind in ("mouseMoved", "mousePressed", "mouseReleased"):
            self.call("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "button": "left",
                                                   "buttons": 1 if kind == "mousePressed" else 0, "clickCount": 1})

    def type_text(self, text):
        self.call("Input.insertText", {"text": text})

    def close(self):
        self.ws.close()


DEVTOOLS_PATH = re.compile(r"/devtools/browser/[0-9A-Fa-f-]{36}")


def devtools_port(f):
    """(port, browser path) from Edge's DevToolsActivePort file `f`, or None while it is not
    there or not whole. Edge writes the file in place and holds it without sharing for a moment:
    a read in that moment raises PermissionError (the review measured 47 such reads in 25
    launches, T034), which only means "not yet", as any OSError here does."""
    try:
        lines = f.read_text(encoding="ascii", errors="replace").split("\n")
    except OSError:
        return None
    if len(lines) < 2 or not lines[0].strip().isdigit() or not DEVTOOLS_PATH.fullmatch(lines[1].strip()):
        return None
    return int(lines[0].strip()), lines[1].strip()


class Edge:
    """Headless Edge with a profile folder of its own; closed through the protocol, then through
    the handle we hold. Only ever one at a time. If anything fails after the launch (the port
    file never comes, the protocol does not answer), that Edge is ended through the same handle
    and its profile removed before the error goes on: a headless Edge left running holds its
    profile and, outside the run's job object, outlives the run (seen 2026-11-28, T034).

    It never shows in Windows' Alt+Tab (T114): see NO_SHELL_TABS."""

    PORT_WAIT = 30.0                   # s for the DevToolsActivePort file
    # Edge hands its tabs to Windows' Alt+Tab list through the shell's tab manager
    # (Windows.UI.Shell.WindowTabManager), and headless Edge registers its pages there too, under
    # the page's title [seen in Edge 158's own log, 2026-11-30]. Now and then a registration outlives
    # its browser, and Explorer shows a dead "SC Dashboard" entry until it is restarted. The user's
    # counts after an Explorer restart (T114, 2026-11-30) [seen]: a page run without this switch (253
    # tests, every browser closed through Browser.close) added 1; a run with 13 units killed at their
    # limit, Edge open, added 1 more; with the switch, two page runs and two such cuts (28 browsers
    # killed) added 0. So it is neither every kill nor never a clean close: a race in Edge's
    # unregistering, likely [verify]. With this feature off, Edge logs "msWindowTabManagerPublic is
    # not enabled." and registers nothing, so no ending can leave one. EdgeTabsStayOutOfAltTab checks
    # the log.
    NO_SHELL_TABS = "msWindowTabManagerPublic"

    @classmethod
    def _switches(cls, extra):
        """(this class's own switches with the other words of `extra`, the features to turn off). A
        `--disable-features=` in `extra` is merged into the one switch: Chromium keeps only the last
        copy of a switch, so a second one would turn NO_SHELL_TABS back on."""
        off, rest = [cls.NO_SHELL_TABS], []
        for a in extra:
            if a.startswith("--disable-features="):
                off += [f for f in a.split("=", 1)[1].split(",") if f and f not in off]
            else:
                rest.append(a)
        return (["--remote-debugging-port=0", "--disable-extensions", "--disable-background-networking",
                 "--disable-component-update", "--disable-sync", "--force-prefers-reduced-motion",
                 "--hide-scrollbars", "--window-size=1920,1080"] + rest + ["about:blank"], off)

    @classmethod
    def command(cls, edge, prof, extra=()):
        """Edge's command line, as tools/headless.py builds it (headless, the profile, the GPU off,
        one merged --disable-features), with this class's switches and `extra`'s."""
        args, off = cls._switches(extra)
        return headless.command(edge, prof, args=args, disable_features=off)

    def __init__(self, edge, extra=()):
        # Through tools/headless.py (T350): a seeded profile, so Edge tries no Windows sign-in, and
        # the guard around the launch (on a first launch, a ten-second canary hold).
        self.prof = headless.new_profile("scdash-edge-")
        args, off = self._switches(extra)
        try:
            self.proc = headless.start(edge, self.prof, args=args, disable_features=off,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except BaseException:
            H.remove_tree(self.prof)
            raise
        try:
            f = self.prof / "DevToolsActivePort"
            got = H.wait_until(lambda: devtools_port(f), self.PORT_WAIT)
            if not got:
                raise RuntimeError("Edge wrote no complete %s within %g s (exit code %r)"
                                   % (f.name, self.PORT_WAIT, self.proc.poll()))
            self.port, path = got
            self.browser = Target("ws://127.0.0.1:%d%s" % (self.port, path))
        except BaseException:
            self._end()
            raise

    def _end(self):
        """Ends this Edge through the handle this test holds, removes its profile, and last reads
        the account once more (headless.ended(), which raises if the guard finds a failed sign-in).
        The handle is the browser's because tools/headless.py starts it without __COMPAT_LAYER, under
        which Edge relaunches itself and the process started is not the browser (T473, T475). That is
        checked here: on Windows the profile's `lockfile`, which a running browser holds open
        delete-on-close, must be gone within LOCK_GONE seconds. One still there is a browser that
        outlived its test: its profile is left for it, and the test fails, naming the folder."""
        try:
            if self.proc.poll() is None:
                self.proc.kill()
            self.proc.wait(10)
        except Exception:                              # noqa: BLE001 - the profile goes either way
            pass
        lock = self.prof / "lockfile"
        left = os.name == "nt" and not H.wait_until(lambda: not lock.exists(), self.LOCK_GONE)
        if not left:
            H.remove_tree(self.prof)
        headless.ended()
        if left:
            raise RuntimeError("a headless Edge still runs from %s after its test ended the process it started "
                               "(pid %s): that process was not the browser (T475). It is left running; end it by "
                               "its profile folder." % (self.prof, getattr(self.proc, "pid", "?")))

    LOCK_GONE = 5.0                                    # seconds for the lockfile to go after the kill

    def new_page(self, url, before=()):
        """A page at `url`; each script in `before` runs in it ahead of the page's own, on every
        load (so a reload keeps it)."""
        r = self.browser.call("Target.createTarget", {"url": "about:blank"})
        tid = r["targetId"]
        for _ in range(100):
            for t in self._list():
                if t.get("id") == tid and t.get("webSocketDebuggerUrl"):
                    page = Target(t["webSocketDebuggerUrl"])
                    page.target_id = tid                   # for Target.closeTarget
                    page.call("Page.enable")
                    page.call("Runtime.enable")
                    page.size(1920, 1080)
                    for src in before:
                        page.call("Page.addScriptToEvaluateOnNewDocument", {"source": src})
                    page.call("Page.navigate", {"url": url})
                    return page
            time.sleep(0.05)
        raise RuntimeError("no page target")

    def _list(self):
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("GET", "/json/list")
        d = c.getresponse().read()
        c.close()
        return json.loads(d)

    def close(self):
        try:
            self.browser.call("Browser.close", timeout=5)
        except Exception:                              # noqa: BLE001
            pass
        try:
            self.proc.wait(15)
        except subprocess.TimeoutExpired:
            pass
        self._end()


# ---------------------------------------------------------------- scenes: a sample log moved to now

def iso_ms(t):
    ms = int(round(t * 1000))
    return datetime.fromtimestamp(ms // 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (ms % 1000)


def parse_stamp(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).timestamp()


def shift_log(data, end_at, until=None, append=b""):
    """The log's lines up to the time `until` (ISO, the log's own times; None: all of them, quit
    line excepted), with every time moved so the last kept line is at `end_at` (epoch seconds).
    `append` is more lines in the log's own times, moved by the same amount. Returns (bytes, delta)."""
    def stamp(ln):
        if ln.startswith(b"<") and b">" in ln[:40]:
            try:
                return parse_stamp(ln[1:ln.index(b">")].decode("ascii"))
            except ValueError:
                return None
        return None

    at = data.find(b"<SystemQuit>")
    if until is None and at >= 0:
        data = data[:data.rfind(b"\n", 0, at) + 1]
    limit = parse_stamp(until) if until and until != "all" else None
    keep = []
    for ln in data.split(b"\n"):
        t = stamp(ln)
        if limit is not None and t is not None and t > limit:
            break
        keep.append(ln)
    keep += append.split(b"\n") if append else []
    times = [t for t in (stamp(ln) for ln in keep) if t is not None]
    delta = end_at - max(times)
    out = []
    for ln in keep:
        t = stamp(ln)
        if t is not None:
            ln = b"<" + iso_ms(t + delta).encode("ascii") + ln[ln.index(b">"):]
        out.append(ln)
    text = b"\n".join(x for x in out if x.strip()) + b"\n"
    return text, delta


def shift_plan(plan, delta):
    """A plan with each of its times (an ISO string with an offset) moved by `delta` seconds."""
    def move(v):
        if isinstance(v, str) and len(v) >= 19 and v[4] == "-" and v[10] == "T":
            try:
                t = datetime.fromisoformat(v).timestamp() + delta
                return datetime.fromtimestamp(t, timezone.utc).isoformat().replace("+00:00", "Z")
            except ValueError:
                return v
        if isinstance(v, dict):
            return {k: move(x) for k, x in v.items()}
        if isinstance(v, list):
            return [move(x) for x in v]
        return v
    return move(plan)


# The test plan of tests/test_views.py (RUN_A), for samples/run_a.log, with notes, a sell list and
# more materials.
RUN_A_PLAN = {
    "updated": "2026-11-26T15:00:00-08:00",
    "preflight": ["Switch on the AB6 base before you start the game"],
    "notes": ["Tungsten first, then the OX hauls the lots home"],
    "objectives": [{"id": "ore", "title": "Ore for the drives", "status": "in_progress",
                    "next_step": "Run A: Tungsten at ARC-L4",
                    "materials": [{"name": "Tungsten", "need_scu": 2.22, "held_scu": 0.4, "min_quality": 600},
                                  {"name": "Beryl", "need_scu": 2.22, "held_scu": 0.84, "min_quality": 700}]},
                   {"id": "rmc", "title": "RMC for repairs aboard the carrier", "status": "planned"}],
    "current_run": "run-a",
    "runs": [{"id": "run-a", "name": "Run A", "kind": "mining", "status": "in_progress", "targets": ["Tungsten"],
              "legs": [{"to": "ARC-L4 field", "codes": ["LOC_RR_S3_L4"], "view": "mining", "do": "Mine Tungsten"},
                       {"to": "MIC-L2", "codes": ["LOC_RR_S4_L2", "RR_MIC_L2"], "view": "refinery", "refine": ["Tungsten"]},
                       {"to": "New Babbage", "codes": ["NewBabbage_LOC", "Stanton4_NewBabbage"], "view": "cargo",
                        "do": "Haul the lots home"}]}],
    "timers": [{"id": "old", "kind": "refinery", "label": "Tungsten", "location": "MIC-L2",
                "started_at": "2026-11-26T15:40:00-08:00", "ready_at": "2026-11-26T16:20:00-08:00"},
               {"id": "new", "kind": "refinery", "label": "Beryl", "location": "MIC-L2 Long Forest Station",
                "started_at": "2026-11-26T16:00:00-08:00", "ready_at": "2026-11-26T18:00:00-08:00"}],
}


class Scene:
    """A real service instance (`run --background`) following a sample log moved to just before
    now, with a plan and settings of its own and a stand-in game process. Stopped through its
    shutdown endpoint; its folder removed.

    `stream=True` (stage 6b-C) gives it the game's telemetry stream as stage 6b-B's tests play it:
    a `test_service_helpers.PlayedStream` beside the instance's log, announced in the log's start-up
    block, offered as `scene.stream` (`seat()`, `foot()`, `silent()`, ...). It sends nothing until
    told to, and only to the instance: the fake refuses the game's port 2942 in this process.

    `note=True` (T1210) writes a plan.json nobody can read, so the page draws the plan's note, one line. The
    frames of some views were measured while every page with no plan had such a line: their `region` helper makes
    the window just high enough for the view, so without the line it is that much lower than the design's."""

    def __init__(self, sample, until=None, plan=None, terminal=False, append=b"", lead=20.0, game=True, settings=None,
                 term_settings=None, env=None, stream=False, note=False):
        self.with_game = game
        self.inst = H.Instance()
        self.inst.data.mkdir(parents=True)
        raw = lib.sample_bytes(sample) if isinstance(sample, str) else sample
        log, self.delta = shift_log(raw, time.time() - lead, until, append)
        self.game = H.FakeGame(self.inst.dir)           # first: a stream's program file is named after it
        self.stream = H.PlayedStream(self.inst.dir, self.game.name) if stream else None
        if self.stream is not None:
            log = self.stream.announce(log)
        self.inst.write_log(log)
        if plan is not None:
            (self.inst.data / "plan.json").write_text(json.dumps(shift_plan(plan, self.delta)), encoding="utf-8")
        elif note:
            (self.inst.data / "plan.json").write_text("{", encoding="utf-8")
        # Stage 4b-D: a scene with the terminal on runs the stand-in for Claude Code (terminal_standin.py,
        # given to the service as the terminal's lead through terminal_host.py), never a program found on
        # the PATH: `terminal` is True (the stand-in's `raw` mode), a mode, or (mode, code), and `program`
        # is the running Python. `term_settings` adds other keys of the block, `env` variables for the
        # instance (and so for the stand-in). A test that writes its own config.json with the terminal on
        # and no program is held by scdash_testlib's PATH fence (test_page_terminal.TheScenesAreFenced).
        self.term_lead = None
        block = {"enabled": False}
        if terminal:
            self.term_lead = "raw" if terminal is True else terminal
            block = dict({"enabled": True, "program": sys.executable}, **(term_settings or {}))
        self.env = dict(env or {})
        conf = dict(settings or {}, terminal=block)
        (self.inst.data / "config.json").write_text(json.dumps(conf), encoding="utf-8")

    def start(self):
        if self.with_game:
            self.game.start()
        self.proc = self.inst.spawn(process=self.game.name, terminal=self.term_lead, env=self.env)
        H.wait_until(lambda: H.state(self.inst.port) is not None, 20)
        return self

    @property
    def url(self):
        return "http://127.0.0.1:%d/" % self.inst.port

    @property
    def port(self):
        return self.inst.port

    def stop(self):
        try:
            H.end_instance(self.inst.data, self.inst.procs)
        finally:
            if self.stream is not None:
                self.stream.cleanup()
            if self.with_game:
                self.game.stop()                       # its program file is in the folder
            if not H.remove_tree(self.inst.dir):
                raise AssertionError("could not remove %s" % self.inst.dir)


# The rig controls block on Travel, Mining, Salvage, Combat and Cargo (`page.controls`) is hidden by
# default since Dec 12 (the user; DECISIONS ST-11). A scene whose tests are about that block, or
# measure a view with it drawn (as every view was measured until then), shows it with this setting
# (task T673); the other scenes run with the default. test_page_controls has the default's tests.
CONTROLS_SHOWN = {"page": {"controls": "show"}}


class ScenePrices(unittest.TestCase):
    """T368: a scene's service reads its prices from tests/prices_fixture.json, a tracked table of invented
    figures, through SCDASH_TEST_PRICES, which test_service_helpers.Instance.spawn sets for every instance
    it starts. Before, it read the checkout's git-ignored data/reference/prices.json (refdata.RefData takes
    config.DATA_DIR, not the instance's data folder), so a class could pass in one checkout and fail in
    another. No browser: the service's own model is read."""

    def ref(self, env, **kw):
        from scdash import refdata
        with mock.patch.dict(os.environ, {k: v for k, v in os.environ.items() if k != refdata.PRICES_ENV}, clear=True):
            if env is not None:
                os.environ[refdata.PRICES_ENV] = env
            return refdata.RefData(**kw)

    def test_with_the_variable_unset_or_empty_the_checkouts_file_is_read_as_before(self):
        from scdash import config, refdata
        self.assertEqual(refdata.PRICES_ENV, H.PRICES_ENV)
        for env in (None, ""):
            self.assertEqual(self.ref(env).prices_path, config.DATA_DIR / "reference" / "prices.json", env)
            self.assertEqual(self.ref(env).prices_path.with_name("pay.json"), config.DATA_DIR / "reference" / "pay.json")

    def test_the_variable_names_the_file_and_an_argument_comes_first(self):
        self.assertEqual(self.ref(str(H.TEST_PRICES)).prices_path, H.TEST_PRICES)
        other = Path(tempfile.gettempdir()) / "scdash-no-such-prices.json"
        self.assertEqual(self.ref(str(H.TEST_PRICES), prices=other).prices_path, other)
        ref = self.ref(str(H.TEST_PRICES))
        self.assertTrue(ref.prices_available())
        self.assertEqual(ref.price("Laranite", "mic-l2")["sell"], 28100, "the fixture's own figure")

    def selling(self, env=None):
        """Selling's model from a scene's service at MIC-L2 (the hand pick sends it there)."""
        from scdash import server, service
        scene = Scene("run_a.log", until="2026-11-27T00:03:10.000Z", env=env)
        self.addCleanup(scene.stop)
        scene.start()
        run = H.wait_until(lambda: service.read_json(service.Paths(scene.inst.data).run), 10)
        st, _, raw = H.request(scene.port, "POST", "/api/view", {"Content-Type": "application/json",
                               server.TOKEN_HEADER: run["token"], "Origin": scene.url.rstrip("/")}, {"view": "selling"})
        self.assertEqual(st, 200, raw)
        m = H.wait_until(lambda: (lambda s: s and s["board"]["model"].get("view") == "selling" and s["board"]["model"])(
            H.state(scene.port)), 15)
        self.assertTrue(m, "Selling was not drawn")
        self.assertEqual((m["where"], m["rows_from"], m["prices_note"]), ("MIC-L2 Long Forest Station", "place", None))
        return m

    def test_a_scenes_service_draws_the_fixtures_prices(self):
        with open(H.TEST_PRICES, encoding="utf-8") as f:
            table = json.load(f)
        here = sorted(((r["sell"], name) for name, c in table["commodities"].items() for r in c["rows"]
                       if r["place"] == "mic-l2" and r["sell"]), reverse=True)
        m = self.selling()
        self.assertEqual([(x["what"], x["uex"]) for x in m["rows"]],
                         [(name, "{:,}".format(sell)) for sell, name in here][:len(m["rows"])])
        self.assertEqual(len(m["rows"]), min(8, len(here)), "this terminal's best-paying goods, from the fixture alone")

    def test_a_callers_env_names_another_price_table(self):
        """T368's review, finding F4: Instance.spawn sets SCDASH_TEST_PRICES to the fixture unless the
        caller's `env` names the variable itself (as Scene(env=...) hands it on). A table of one invented
        price at MIC-L2 is all the scene's Selling then lists."""
        with open(H.TEST_PRICES, encoding="utf-8") as f:
            terminal = json.load(f)["terminals"]["1"]
        self.assertEqual(terminal["place"], "mic-l2")
        folder = Path(tempfile.mkdtemp(prefix="scdash-prices-"))
        self.addCleanup(shutil.rmtree, folder, True)
        own = folder / "prices.json"
        own.write_text(json.dumps({"terminals": {"1": terminal}, "commodities": {"Laranite": {"rows": [
            {"terminal": 1, "place": "mic-l2", "buy": None, "sell": 99900, "date": "2026-11-24"}]}}}), encoding="utf-8")
        m = self.selling(env={H.PRICES_ENV: str(own)})
        self.assertEqual([(x["what"], x["uex"]) for x in m["rows"]], [("Laranite", "99,900")])


# The script run in the page to find text under the floor: every element that holds text of its
# own (and every ::before / ::after with content), drawn on the page, outside the terminal region
# (whose type is sized for the keyboard). The size is the one drawn: the computed size
# times what `zoom` and `transform` do to the element (its drawn box over its layout box, on the
# longer side, which the rounding of offsetWidth/offsetHeight moves least), and any
# `font-size-adjust` is a failure of its own (the page review: all three slipped past).
SMALL_TYPE = r"""
(() => {
  const out = [];
  const floor = %d;
  // the scale an element is drawn at: its box on the screen over its layout box. offsetWidth is the
  // layout width rounded to a whole pixel, so a gap of half a pixel or less is that rounding, not a
  // scale (a 19.5 px count read as type drawn at 17.5 px: review T064)
  const drawn = (el) => {
    const r = el.getBoundingClientRect(), w = el.offsetWidth, h = el.offsetHeight;
    const [a, n] = w >= h ? [r.width, w] : [r.height, h];
    if (!(w > 0 || h > 0)) {
      const z = el.currentCSSZoom || 1;
      return Math.abs(z - 1) < 0.02 ? 1 : z;
    }
    if (Math.abs(a - n) <= 0.51) return 1;
    const k = a / n;
    return Math.abs(k - 1) < 0.02 ? 1 : k;
  };
  for (const el of document.querySelectorAll("body *")) {
    if (el.closest("svg") || el.closest(".term")) continue;
    if (!el.getClientRects().length) continue;
    const own = Array.from(el.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim());
    const cs = getComputedStyle(el);
    const what = el.tagName + "." + el.className;
    // the controls block's type steps (DECISIONS PG-14): inside a .ctl with a data-step, every text is
    // exactly that step's size, never under 12 px; nowhere else under the floor
    const stepped = el.closest(".ctl[data-step]");
    // the settings pop-up's steps (T674, DECISIONS PG-2's exception for the pop-up): inside a .set with a
    // data-step, no text under that step's size, and the step never under 12 px
    const setStep = el.closest(".set[data-step]");
    if (own && setStep) {
      const n = +setStep.dataset.step, fs = parseFloat(cs.fontSize) * drawn(el);
      if (!(n >= 12) || fs < n - 0.01)
        out.push("set step " + setStep.dataset.step + ": " + Math.round(fs * 10) / 10 + "px " + what + ": " + el.textContent.trim().slice(0, 40));
    } else if (own && stepped) {
      const n = +stepped.dataset.step, px = parseFloat(cs.fontSize);
      if (!(n >= 12) || Math.abs(px - n) > 0.01 || px * drawn(el) < 12 - 0.01)
        out.push("step " + stepped.dataset.step + ": " + px + "px " + what + ": " + el.textContent.trim().slice(0, 40));
    } else if (own) {
      const fs = parseFloat(cs.fontSize) * drawn(el);
      if (fs < floor - 0.01) out.push(Math.round(fs * 10) / 10 + "px " + what + ": " + el.textContent.trim().slice(0, 40));
    }
    if (own && cs.fontSizeAdjust && cs.fontSizeAdjust !== "none") out.push("font-size-adjust " + cs.fontSizeAdjust + " " + what);
    for (const pse of ["::before", "::after"]) {
      const ps = getComputedStyle(el, pse);
      const c = ps.content;
      if (c && c !== "none" && c !== "normal" && c !== '""' && ps.display !== "none") {
        const fs = parseFloat(ps.fontSize) * drawn(el);
        if (fs < floor - 0.01) out.push(Math.round(fs * 10) / 10 + "px " + what + pse + " " + c);
      }
    }
  }
  return out;
})()
""" % FLOOR_PX

# Installed before the page's own script: every way of writing markup is recorded when it is used
# (however its name was spelled), and so is every request the content policy refused (an outside
# address, an IP or another port of localhost included). The page must leave both lists empty.
GUARD = r"""
(() => {
  const g = window.__guard = { markup: [], csp: [] };
  const wrap = (proto, name) => {
    const d = proto && Object.getOwnPropertyDescriptor(proto, name);
    if (!d) return;
    if (d.set) Object.defineProperty(proto, name, Object.assign({}, d, { set(v) { g.markup.push(name); return d.set.call(this, v); } }));
    else if (typeof d.value === "function") { const f = d.value; proto[name] = function (...a) { g.markup.push(name); return f.apply(this, a); }; }
  };
  for (const n of ["innerHTML", "outerHTML", "insertAdjacentHTML", "setHTMLUnsafe", "setHTML"]) wrap(Element.prototype, n);
  for (const n of ["innerHTML", "setHTMLUnsafe"]) wrap(window.ShadowRoot && ShadowRoot.prototype, n);
  for (const n of ["write", "writeln"]) wrap(Document.prototype, n);
  wrap(Range.prototype, "createContextualFragment");
  wrap(DOMParser.prototype, "parseFromString");
  wrap(window.HTMLIFrameElement && HTMLIFrameElement.prototype, "srcdoc");
  if (Document.parseHTMLUnsafe) { const f = Document.parseHTMLUnsafe; Document.parseHTMLUnsafe = function (...a) { g.markup.push("parseHTMLUnsafe"); return f.apply(this, a); }; }
  document.addEventListener("securitypolicyviolation", (e) => g.csp.push(e.violatedDirective + " " + e.blockedURI), true);
})();
"""

# For the liveness checks: the page's EventSource, with a switch that drops what arrives on it
# while the stream stays open ("state": the states only; "all": the keepalives too), and a count
# of the streams the page opened.
HUSH = r"""
(() => {
  const Real = window.EventSource;
  const g = window.__es = { hush: null, opened: 0 };
  const W = function (url) {
    const es = new Real(url);
    g.opened++;
    const add = es.addEventListener.bind(es);
    es.addEventListener = (type, fn, opt) => add(type, (e) => {
      if (g.hush === "all" || (g.hush === "state" && type === "state")) return;
      fn(e);
    }, opt);
    return es;
  };
  W.CLOSED = Real.CLOSED; W.OPEN = Real.OPEN; W.CONNECTING = Real.CONNECTING;
  window.EventSource = W;
})();
"""

# The text drawn largest in the view: its size and its element's classes.
LARGEST = r"""
(() => {
  let best = null;
  for (const el of document.querySelectorAll("#view-host *")) {
    if (el.closest("svg") || !el.getClientRects().length || el.closest(".is-cut")) continue;
    if (!Array.from(el.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim())) continue;
    const fs = parseFloat(getComputedStyle(el).fontSize);
    if (!best || fs > best.fs + 0.5) best = { fs: fs, el: el };
  }
  if (!best) return { fs: 0, in: "" };
  let n = best.el;
  while (n && n.parentElement && n.parentElement.id !== "view-host" && !/^(obj |now__next|cargo__next|next)/.test(n.className)) n = n.parentElement;
  return { fs: best.fs, in: String(n.className), text: best.el.textContent.trim().slice(0, 30) };
})()
"""

# Each controls pane (T221): the names of the rows it draws, and any trace of the "not yet confirmed"
# marking it had until then (its key, a marked row's class, a ring, the words).
CTL_MARKS = r"""
Array.from(document.querySelectorAll("#view-host .ctl")).filter((c) => c.getClientRects().length).map((c) => {
  const marks = Array.from(c.querySelectorAll(".ctl__key, .ctl--unv, .ctl__mark")).map((n) => n.className);
  for (const u of c.querySelectorAll("use")) if ((u.getAttribute("href") || "") === "#i-ring") marks.push("a ring");
  if (/not yet|confirmed|unverified|\btrial\b/i.test(c.innerText)) marks.push("the words: " + c.innerText);
  return [Array.from(c.querySelectorAll(".ctl__item")).filter((r) => r.getClientRects().length).map((r) => r.querySelector("dt").textContent), marks];
})
"""

# The countdowns drawn in the view (h:mm:ss), by position.
COUNTDOWNS = r"""
Array.from(document.querySelectorAll("#view-host *")).filter((n) => n.children.length === 0 && /^\d+:\d\d:\d\d$/.test(n.textContent.trim()))
  .map((n) => n.className + "=" + n.textContent.trim())
"""


def view_names():
    names = list(P.VIEWS)
    if P.REFERENCE not in names:
        names.append(P.REFERENCE)
    return names


@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class PageInTheBrowser(unittest.TestCase):
    """One service and one browser for all the checks: run_a.log stopped on the arrival at MIC-L2
    (the run's second leg: the Refinery view), with the plan written for it."""

    @classmethod
    def setUpClass(cls):
        notes = ["<img src=x id=pwn onerror=\"document.title='pwned'\"> & <b id=pwn2>bold</b> \u202e reversed"]
        plan = dict(RUN_A_PLAN, notes=notes + RUN_A_PLAN["notes"])
        cls.scene = Scene("run_a.log", until="2026-11-27T00:03:10.000Z", plan=plan, terminal=True).start()
        cls.edge = None
        try:
            cls.edge = Edge(find_edge())
            cls.page = cls.edge.new_page(cls.scene.url, before=(GUARD,))
            ok = cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20)
            if not ok:
                raise AssertionError("the page drew nothing")
        except Exception:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            if getattr(cls, "page", None):
                cls.page.close()
            if cls.edge:
                cls.edge.close()
        finally:
            cls.scene.stop()

    def tearDown(self):
        self.page.call("Fetch.disable")
        self.post("/api/view/live", {})
        self.page.js("document.documentElement.dataset.terminal = 'on'")
        self.page.size(1920, 1080)

    # helpers
    def post(self, path, body):
        return self.page.js("window.scdash.post(%s, %s)" % (json.dumps(path), json.dumps(body)))

    def shown(self):
        return self.page.js("document.getElementById('view-host').className")

    def pick(self, name):
        a = self.post("/api/view", {"view": name})
        self.assertTrue(a.get("ok"), a)
        # the view's own class, whatever else the host carries (Crafting with nothing picked adds v--table: AC3 part V, c5)
        self.assertTrue(self.page.wait("document.getElementById('view-host').classList.contains('v--%s')" % name, 10),
                        "the page did not draw %s (it shows %s)" % (name, self.shown()))

    def unbusy(self):
        """Before a click that follows a change through the service: app.js change() holds every
        control (aria-busy) until the service's answer and MOVED_MS more, and drops a click before
        that. The view's class changes with the stream's message, which can come before the
        answer, so a fixed wait after the class raced it (review T064; the same helper as
        test_page_rig.RigInTheBrowser's)."""
        self.assertTrue(self.page.wait("!document.querySelector('[aria-busy]')", 10), "a control stayed busy")
        time.sleep(SETTLE)

    # the checks
    def test_every_view_the_service_can_send_has_a_renderer_and_draws(self):
        drawn = self.page.js("window.scdash.views")
        self.assertEqual(sorted(drawn), sorted(view_names()))
        for name in view_names():
            self.pick(name)
            blocks = self.page.js("document.querySelectorAll('#view-host > .blk').length")
            self.assertGreater(blocks, 0, name)
            # the view fits its region: nothing scrolls out of sight
            over = self.page.js("(() => { const v = document.getElementById('view'); return [v.scrollHeight - v.clientHeight, v.scrollWidth - v.clientWidth]; })()")
            self.assertLessEqual(max(over), 1, "%s overflows its region by %s" % (name, over))

    def test_no_text_under_18_px_in_any_view_either_way_up_terminal_on_and_off(self):
        problems = []
        self.page.js("document.getElementById('sw-more').click()")       # the panel is part of the page too
        for name in view_names():
            self.pick(name)
            for w, h in TARGETS:
                for term in ("on", "off"):
                    self.page.size(w, h)
                    self.page.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
                    time.sleep(0.1)
                    for x in self.page.js(SMALL_TYPE):
                        problems.append("%s %dx%d terminal %s: %s" % (name, w, h, term, x))
        self.page.js("document.getElementById('sw-more').click()")
        self.assertEqual(problems, [])

    def test_text_from_the_plan_is_text_never_markup(self):
        self.pick("now")
        self.assertIsNone(self.page.js("document.getElementById('pwn') && 'img'"))
        self.assertIsNone(self.page.js("document.getElementById('pwn2') && 'b'"))
        self.assertNotEqual(self.page.js("document.title"), "pwned")
        self.assertTrue(self.page.js("document.getElementById('view-host').textContent.includes('<img src=x id=pwn')"))

    def test_no_view_writes_markup_or_reaches_another_origin(self):
        """Every view drawn in two shapes with the guard installed before the page's own script:
        no markup writer was called by any name, and the content policy refused nothing."""
        for name in view_names():
            self.pick(name)
            for w, h in TARGETS:
                self.page.size(w, h)
            time.sleep(0.2)
        self.assertEqual(self.page.js("window.__guard"), {"markup": [], "csp": []})

    def test_each_view_draws_its_own_model(self):
        """Each view picked shows its own pieces, not the empty frame and not another view's."""
        own = {"now": ".now__top", "travel": ".dest", "mining": ".ores, .empty", "salvage": ".act__head",
               "combat": ".act__head", "cargo": ".act__head", "mission": ".act__head", "contracts": ".trk__head", "refinery": ".refhero",
               "selling": ".act__head", "preflight": ".fail__head", "idle": ".idle__hello", "reference": ".rig",
               # AC3 part V: the blueprint table in the view's place with nothing picked (c5), the cards, or the empty
               # block of a service with no blueprint table (c6)
               "crafting": ".otab, .bpcs, .empty",
               "trade": ".td, .empty",   # plan T998 MG4: the desk frame, or "No trade desk"
               "ship": ".sx-head", "me": ".sx-head", "game": ".sx-head",      # plan T1049 EP1: the status pages
               "daylight": ".ds"}      # plan T1144 stage C
        for name in view_names():
            self.pick(name)
            self.assertTrue(self.page.wait("!!document.querySelector('#view-host > %s')" % own[name].replace(", ", ", #view-host > "), 5),
                            "%s does not draw its own blocks" % name)
            self.assertFalse(self.page.js("Array.from(document.querySelectorAll('#view-host .empty__t, #view-host .vfail__t'))"
                                          ".some((n) => /could not be|Nothing to show here yet/.test(n.textContent))"),
                             "%s drew the empty frame" % name)
            kind = self.page.js("(document.querySelector('#view-host .act__kind') || {}).textContent || null")
            if kind is not None:
                # a table in the view's place heads with its own title, as the layer does (Mining's "Ores", stage
                # P4b; Crafting's "Blueprints" with nothing picked, AC3 part V c5)
                table = self.page.js("document.getElementById('view-host').classList.contains('v--table')")
                want = {"mining": "ores", "crafting": "blueprints"}.get(name, name) if table else name
                self.assertEqual(kind.lower(), want, "the %s view is headed %s" % (name, kind))

    def test_the_one_second_tick_moves_every_countdown(self):
        """The tick keeps going between messages, and every countdown on the view follows it (the
        head's chip, the Now view's figure, the other timers)."""
        for name in ("mining", "now", "refinery"):
            self.pick(name)
            time.sleep(0.3)
            before = self.page.js(COUNTDOWNS)
            self.assertTrue(before, "%s shows no countdown" % name)
            time.sleep(2.3)
            after = self.page.js(COUNTDOWNS)
            self.assertEqual(len(after), len(before), name)
            same = [a for a, b in zip(before, after) if a == b]
            self.assertEqual(same, [], "%s: countdowns that did not move in 2.3 s" % name)

    def test_the_clock_keeps_its_width_from_one_minute_to_the_next(self):
        """The strip's clock takes tabular figures (T142, item 2): its `font` shorthand reset `.num`'s,
        so each minute its block changed width and the strip's later cells moved (T050). Two times of
        as many digits, the narrowest and the widest, are drawn equally wide, in both layouts."""
        clock = ("((a, b) => { const c = document.getElementById('s-clock'); const was = c.textContent;"
                 " c.textContent = a; const wa = c.getBoundingClientRect().width;"
                 " c.textContent = b; const wb = c.getBoundingClientRect().width;"
                 " c.textContent = was; return [wa, wb, getComputedStyle(c).fontVariantNumeric]; })('1:11 PM', '8:48 PM')")
        for w, h in TARGETS:
            self.page.size(w, h)
            wa, wb, fvn = self.page.js(clock)
            self.assertIn("tabular-nums", fvn)
            self.assertAlmostEqual(wa, wb, delta=0.01, msg="%dx%d: 1:11 PM is %.2f px, 8:48 PM %.2f" % (w, h, wa, wb))

    def test_pick_a_view_go_back_to_live_add_and_remove_a_timer_with_the_pointer(self):
        p = self.page
        auto = self.shown()
        p.click("#sw-more")
        self.assertTrue(p.wait("!document.getElementById('panel').hidden", 5))
        p.click('#picks .pick[data-view="mining"]')
        self.assertTrue(p.wait("document.getElementById('view-host').className === 'v v--mining'", 10))
        self.assertTrue(p.wait("!document.getElementById('pickbar').hidden", 5))
        self.assertEqual(p.js("document.getElementById('sw-live').getAttribute('aria-pressed')"), "false")
        self.unbusy()
        p.click("#pickbar-live")
        self.assertTrue(p.wait("document.getElementById('view-host').className === %s" % json.dumps(auto), 10))
        self.assertTrue(p.wait("document.getElementById('pickbar').hidden", 5))
        self.unbusy()
        # the rig reference, and back with the switcher's Live cell
        p.click("#sw-rig")
        self.assertTrue(p.wait("document.getElementById('view-host').className === 'v v--reference'", 10))
        self.assertEqual(p.js("document.getElementById('sw-rig').getAttribute('aria-pressed')"), "true")
        self.unbusy()
        p.click("#sw-live")
        self.assertTrue(p.wait("document.getElementById('view-host').className === %s" % json.dumps(auto), 10))
        self.unbusy()
        # a quick timer: named, added, shown, removed
        p.click("#sw-more")
        self.assertTrue(p.wait("!document.getElementById('panel').hidden", 5))
        p.click("#q-label")
        p.type_text("Tea break")
        p.click("#qmins .qmin")
        self.assertTrue(p.wait("Array.from(document.querySelectorAll('#qlist .qrow__name')).some((n) => n.textContent === 'Tea break')", 10))
        self.assertEqual(p.js("document.getElementById('q-label').value"), "")
        self.unbusy()
        p.click("#qlist .qdel")
        self.assertTrue(p.wait("!document.querySelector('#qlist .qrow')", 10))
        p.click("#sw-more")
        self.assertTrue(p.wait("document.getElementById('panel').hidden", 5))

    def test_a_refused_change_is_shown_and_changes_nothing(self):
        p = self.page
        auto = self.shown()
        p.call("Fetch.enable", {"patterns": [{"urlPattern": "*/api/view*", "requestStage": "Request"}]})
        p.click("#sw-more")
        p.wait("!document.getElementById('panel').hidden", 5)
        p.click('#picks .pick[data-view="combat"]')
        paused = self._paused()
        body = base64.b64encode(b'{"error": "still reading the log: pick again in a moment"}').decode()
        p.call("Fetch.fulfillRequest", {"requestId": paused, "responseCode": 503, "body": body,
                                        "responseHeaders": [{"name": "Content-Type", "value": "application/json"}]})
        self.assertTrue(p.wait("!document.getElementById('toast').hidden && document.getElementById('toast').textContent.includes('Not taken')", 5))
        self.assertIn("busy", p.js("document.getElementById('toast').textContent"))
        self.assertEqual(p.js(SMALL_TYPE), [], "the toast keeps the floor")
        self.assertEqual(self.shown(), auto)
        self.assertIsNone(p.js("document.querySelector('[aria-busy]') && 'busy'"))
        # no answer at all
        p.click('#picks .pick[data-view="combat"]')
        paused = self._paused()
        p.call("Fetch.failRequest", {"requestId": paused, "errorReason": "ConnectionRefused"})
        self.assertTrue(p.wait("document.getElementById('toast').textContent.includes('did not answer')", 5))
        self.assertEqual(self.shown(), auto)
        p.call("Fetch.disable")
        p.click("#toast")
        self.assertTrue(p.wait("document.getElementById('toast').hidden", 5))

    def _paused(self):
        end = time.monotonic() + 10
        while time.monotonic() < end:
            self.page.pump(0.1)
            ev = self.page.take_events("Fetch.requestPaused")
            if ev:
                return ev[0]["params"]["requestId"]
        raise AssertionError("the request was not sent")


@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class StickBaseMissingInTheBrowser(unittest.TestCase):
    """samples/preflight_fail.log (the keyboard took joystick 1, no AB6) at the main menu: the page
    goes red. The Preflight view is the failure drawn in full (the alert is not repeated above it);
    any other view carries the red alert across its top."""

    @classmethod
    def setUpClass(cls):
        cls.scene = Scene("preflight_fail.log", plan=RUN_A_PLAN).start()     # its timers end up two days out
        cls.edge = None
        try:
            cls.edge = Edge(find_edge())
            cls.page = cls.edge.new_page(cls.scene.url, before=(GUARD,))
            cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20)
        except Exception:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            if getattr(cls, "page", None):
                cls.page.close()
            if cls.edge:
                cls.edge.close()
        finally:
            cls.scene.stop()

    def test_a_countdown_hours_away_steps_back_and_the_next_step_leads(self):
        """Now with its nearest timer far out (app.js FAR_TIMER_HOURS): the next step is the
        larger type, the countdown steps back; in every shape."""
        p = self.page
        a = p.js("window.scdash.post('/api/view', {view: 'now'})")
        self.assertTrue(a.get("ok"), a)
        self.assertTrue(p.wait("document.getElementById('view-host').className === 'v v--now'", 10))
        try:
            for w, h, term in ((1920, 1080, "on"), (1920, 1080, "off"), (1080, 1920, "off"), (2560, 1300, "off")):
                p.size(w, h)
                p.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
                time.sleep(0.2)
                self.assertTrue(p.js("!!document.querySelector('.now__top--far')"), "the far countdown is not marked")
                fs = p.js("Object.fromEntries(['.now__next .next', '.count__fig', '.mat__held', '.trow__fig'].map((s) => "
                          "[s, Math.max(0, ...Array.from(document.querySelectorAll('#view-host ' + s)).map((n) => parseFloat(getComputedStyle(n).fontSize)))]))")
                lead = fs.pop(".now__next .next")
                self.assertTrue(all(lead > x for x in fs.values()), "%dx%d %s: the next step at %s px, the others %s" % (w, h, term, lead, fs))
        finally:
            p.size(1920, 1080)
            p.js("document.documentElement.dataset.terminal = 'on'")
            p.js("window.scdash.post('/api/view/live', {})")

    def test_the_red_screen_and_the_red_alert(self):
        p = self.page
        self.assertTrue(p.wait("document.getElementById('view-host').className === 'v v--preflight'", 10))
        self.assertTrue(p.js("document.getElementById('app').classList.contains('is-fail')"))
        self.assertEqual(p.js("document.querySelector('.fail__kicker').textContent"), "Preflight failed")
        self.assertIn("Stick base", p.js("document.querySelector('.fail__title').textContent"))
        self.assertEqual(p.js("document.getElementById('s-sticks').textContent"), "Fail")
        self.assertEqual(p.js("document.getElementById('s-state').textContent"), "Preflight failed")
        self.assertEqual(p.js("document.querySelector('.dev--bad .dev__name b').textContent"), "MOZA AB6 FFB Base")
        a = p.js("window.scdash.post('/api/view', {view: 'now'})")
        self.assertTrue(a.get("ok"), a)
        self.assertTrue(p.wait("document.getElementById('view-host').className === 'v v--now'", 10))
        alert = p.js("(() => { const a = document.querySelector('#alerts .alert--bad'); return a && [a.querySelector('.alert__kind').firstChild.textContent, a.querySelector('.alert__title').textContent]; })()")
        self.assertEqual(alert, ["Preflight failed", "Stick base not detected"])
        self.assertEqual(p.js("window.__guard"), {"markup": [], "csp": []}, "the alert was drawn as text")
        self.assertFalse(p.js("document.getElementById('app').classList.contains('is-fail')"))
        p.js("window.scdash.post('/api/view/live', {})")
        self.assertTrue(p.wait("document.getElementById('view-host').className === 'v v--preflight'", 10))


@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class CombatInTheBrowser(unittest.TestCase):
    """samples/built_bounty.log: Combat with a bounty contract. The objective is the largest type
    on the view, the tally smaller under it; no controls row carries a "not yet confirmed" mark
    (T221)."""

    @classmethod
    def setUpClass(cls):
        cls.scene = Scene("built_bounty.log", terminal=True, settings=CONTROLS_SHOWN).start()
        cls.edge = None
        try:
            cls.edge = Edge(find_edge())
            cls.page = cls.edge.new_page(cls.scene.url)
            if not cls.page.wait("document.getElementById('view-host').className === 'v v--combat'", 20):
                raise AssertionError("not the Combat view")
        except Exception:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            if getattr(cls, "page", None):
                cls.page.close()
            if cls.edge:
                cls.edge.close()
        finally:
            cls.scene.stop()

    SHAPES = ((1920, 1080, "on"), (1920, 1080, "off"), (1080, 1920, "on"), (1080, 1920, "off"), (2560, 1300, "off"),
              (1920, 950, "on"), (1280, 720, "on"), (1280, 720, "off"))

    def test_the_objective_outranks_the_tally(self):
        p = self.page
        for w, h, term in self.SHAPES:
            p.size(w, h)
            p.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
            time.sleep(0.2)
            got = p.js(LARGEST)
            self.assertTrue(got["in"].startswith("obj obj--now"), "%dx%d %s: the largest type is %s" % (w, h, term, got))
            order = p.js("Array.from(document.querySelectorAll('#view-host > .blk')).map((n) => n.dataset.key)")
            self.assertLess(order.index("main"), order.index("hero"), "the contract comes before the tally: %s" % order)

    def test_no_controls_key_and_no_mark_on_a_row(self):
        """T221 (the user, 2026-12-03: "can we also remove that stupid 'NOT YET TESTED IN GAME' label"):
        rows the data calls not yet confirmed in a ship (unverified or trial) are drawn like the rest,
        with no ring, no dimmer words and no key in the head. Until then the key showed while such a
        row was on screen (the marked rows here are past the first six controls: a portrait window 1300
        px high with the terminal on cuts them all)."""
        p = self.page
        items = json.loads((lib.DASHBOARD / "reference" / "controls.json").read_text(encoding="utf-8"))["modes"]["combat"]["items"]
        marked = {x["where"] for x in items if x.get("status") in ("unverified", "trial")}
        self.assertTrue(marked, "the data has rows not yet confirmed")
        drawn = set()
        for w, h, term in self.SHAPES + ((1080, 1300, "on"),):
            p.size(w, h)
            p.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
            time.sleep(0.25)
            for rows, marks in p.js(CTL_MARKS):
                self.assertEqual(marks, [], "%dx%d %s" % (w, h, term))
                drawn |= set(rows) & marked
        self.assertEqual(drawn, marked, "every row the data marks drawn in some shape: the check proves something")


@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class StaysAliveInTheBrowser(unittest.TestCase):
    """The page against a service that goes quiet, hangs or restarts. The service sends its
    keepalive event every 2 s here (`keepalive_seconds`, the setting's lowest), so the page's
    limit is 2 x 2 s + 3 s = 7 s with neither a state nor a keepalive."""

    BANNER = "!document.getElementById('offline').hidden"
    LIMIT = 7.0

    @classmethod
    def setUpClass(cls):
        cls.scene = Scene("run_a.log", until="2026-11-26T23:23:00.000Z", plan=RUN_A_PLAN,
                          settings={"keepalive_seconds": 2}).start()
        cls.edge = None
        try:
            cls.edge = Edge(find_edge())
            cls.page = cls.edge.new_page(cls.scene.url, before=(HUSH,))
            if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
                raise AssertionError("the page drew nothing")
        except Exception:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            if getattr(cls, "page", None):
                cls.page.close()
            if cls.edge:
                cls.edge.close()
        finally:
            cls.scene.stop()

    def test_a_hung_service_looks_offline_and_a_quiet_one_does_not(self):
        p = self.page
        p.js("window.__es.hush = null")
        self.assertFalse(p.js(self.BANNER))
        # quiet: no state for longer than the limit, the keepalives still coming
        p.js("window.__es.hush = 'state'")
        time.sleep(self.LIMIT + 2)
        self.assertFalse(p.js(self.BANNER), "a quiet service (keepalives only) is not offline")
        # hung: nothing at all, the stream still open
        opened = p.js("window.__es.opened")
        p.js("window.__es.hush = 'all'")
        t0 = time.monotonic()
        self.assertTrue(p.wait(self.BANNER, self.LIMIT + 5), "a stream that brings nothing is not live")
        took = time.monotonic() - t0
        self.assertGreater(took, self.LIMIT - 2 - 1.5, "the banner came before the limit")
        self.assertEqual(p.js(SMALL_TYPE), [], "the banner keeps the floor")
        self.assertTrue(p.wait("window.__es.opened > %d" % opened, 8), "the page connects again")
        # back: the next state or keepalive takes the banner down
        p.js("window.__es.hush = null")
        self.assertTrue(p.wait("!(%s)" % self.BANNER, 10), "the banner stays up after the service answers again")

    def test_a_stream_refused_with_an_http_error_is_tried_again_after_5_s(self):
        """The browser connects again by itself only after a network error; a stream answered with an
        HTTP error is closed for good, and the page's own timer opens a new one 5 s later (T142, item 7:
        no test covered a lost timer, the review's mutation `no-reconnect`). The stream is made to go
        quiet (HUSH), so the page opens a new one; that request is answered 503 (the Fetch domain), and
        the next must come about 5 s later, well before the quiet check would open one again (7 s of
        silence and 5 s more)."""
        p = self.page
        p.js("window.__es.hush = null")
        self.assertTrue(p.wait("!(%s)" % self.BANNER, 10))
        p.call("Fetch.enable", {"patterns": [{"urlPattern": "*/api/stream*", "requestStage": "Request"}]})
        try:
            p.js("window.__es.hush = 'all'")
            first = self._paused(self.LIMIT + 12)
            refused_at = time.monotonic()
            body = base64.b64encode(b'{"error": "a test refusal"}').decode()
            p.call("Fetch.fulfillRequest", {"requestId": first, "responseCode": 503, "body": body,
                                            "responseHeaders": [{"name": "Content-Type", "value": "application/json"}]})
            p.js("window.__es.hush = null")
            second = self._paused(10)
            took = time.monotonic() - refused_at
            p.call("Fetch.continueRequest", {"requestId": second})
        finally:
            p.call("Fetch.disable")
        self.assertGreater(took, 4.0, "the page tried again before its 5 s")
        self.assertLess(took, 8.5, "the page did not try again 5 s after the refusal (it took %.1f s)" % took)
        self.assertTrue(p.wait("!(%s)" % self.BANNER, 15), "the banner stays up on the new stream")

    def _paused(self, seconds):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.page.pump(0.1)
            ev = self.page.take_events("Fetch.requestPaused")
            if ev:
                return ev[0]["params"]["requestId"]
        raise AssertionError("no stream was asked for in %g s" % seconds)

    def test_a_restarted_service_is_seen_and_the_page_reloads_itself(self):
        p = self.page
        p.js("window.__es.hush = null")
        p.js("window.__mark = 1")
        self.scene.inst.crash(self.scene.inst.procs[-1])
        self.assertTrue(p.wait(self.BANNER, 8), "no banner after the service went away")
        self.scene.inst.spawn(process=self.scene.game.name)
        self.assertTrue(p.wait("window.__mark === undefined && !!document.getElementById('view-host')"
                               " && !document.getElementById('view-wait')", 40), "the page did not reload itself")
        self.assertTrue(p.wait("!(%s)" % self.BANNER, 10))
        a = p.js("window.scdash.post('/api/view/live', {})")
        self.assertTrue(a.get("ok"), "the reloaded page's token works: %s" % a)


# ---------------------------------------------------------------- the base color

# The page's EventSource with every state message rewritten before the page sees it: the
# service.theme.rev of each is replaced by window.__rev while that is set; window.__seen counts them.
REWRITE = r"""
(() => {
  const Real = window.EventSource;
  window.__rev = null;
  window.__seen = 0;
  const W = function (url) {
    const es = new Real(url);
    const add = es.addEventListener.bind(es);
    es.addEventListener = (type, fn, opt) => add(type, (e) => {
      if (type === "state") window.__seen++;
      if (type !== "state" || window.__rev === null) return fn(e);
      const p = JSON.parse(e.data);
      if (p.service && p.service.theme) p.service.theme.rev = window.__rev;
      fn({ data: JSON.stringify(p) });
    }, opt);
    return es;
  };
  W.CLOSED = Real.CLOSED; W.OPEN = Real.OPEN; W.CONNECTING = Real.CONNECTING;
  window.EventSource = W;
})();
"""

# A color read as the browser resolves it: a probe element's computed `color` with the token as
# its color (the lead's rule: a later look may write a token as light-dark(), whose text
# getPropertyValue returns as it is).
PROBE = r"""
((names) => {
  const el = document.createElement("i");
  document.body.appendChild(el);
  const out = {};
  for (const n of names) { el.style.color = "var(" + n + ")"; out[n] = getComputedStyle(el).color; }
  el.remove();
  return out;
})(%s)
"""
APPLIED = "getComputedStyle(document.documentElement).getPropertyValue('--theme-rev').trim()"
# (stage 4b-D: with the terminal on, xterm.js's own stylesheet is linked too, before the page's; not a theme link)
THEME_LINKS = "[...document.querySelectorAll('link[rel=stylesheet]:not(.term-vendor)')].map((l) => l.getAttribute('href'))"
# The custom properties named --c-* set inline on <html>: none, since the colors come from
# /theme.css alone (a later stage may set others there, such as --fw).
INLINE_COLORS = "[...document.documentElement.style].filter((n) => n.startsWith('--c-'))"


def css_color(value):
    """A token's value as a computed `color` reads: #RRGGBB as rgb(r, g, b), rgba() with its alpha."""
    value = value.strip()
    m = re.fullmatch(r"#([0-9A-Fa-f]{6})", value)
    if m:
        return "rgb(%d, %d, %d)" % tuple(int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4))
    m = re.fullmatch(r"rgba\(\s*(\d+),\s*(\d+),\s*(\d+),\s*([\d.]+)\s*\)", value)
    if m:
        return "rgba(%s, %s, %s, %s)" % (m.group(1), m.group(2), m.group(3), ("%g" % float(m.group(4))))
    raise ValueError(value)


def stylesheet_root():
    import test_page_static as S
    return S.root_split(S.read("style.css"))[0]


@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class ThemeInTheBrowser(unittest.TestCase):
    """The base color in the browser: one service with a stand-in game (the live look then runs
    once a second) and its config.json changed under it. Colors are read through a probe
    element (PROBE), the revision with getPropertyValue."""

    @classmethod
    def setUpClass(cls):
        from scdash import theme
        cls.theme = theme
        cls.scene = Scene("run_a.log", until="2026-11-26T23:23:00.000Z", plan=RUN_A_PLAN, terminal=True,
                          settings={"theme": {"base": "0,255,0"}})
        cls.addClassCleanup(cls.scene.stop)            # also when start() or the rest of this fails
        cls.scene.start()
        cls.edge = Edge(find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = None

    def tearDown(self):
        """The page's tab is closed, not only its protocol connection: a tab left open keeps its
        event stream, and from the fifth the service (max_pages 4) refuses the stream, so a later
        test's page would get no message at all."""
        if self.page is not None:
            for method, params in (("Fetch.disable", {}), ("Network.setBlockedURLs", {"urls": []})):
                try:
                    self.page.call(method, params)
                except Exception:                      # noqa: BLE001
                    pass
            self.page.close()
            self.edge.browser.call("Target.closeTarget", {"targetId": self.page.target_id})
            self.page = None
            self.assertTrue(H.wait_until(lambda: H.status(self.scene.port)["pages"] == 0, 10),
                            "the closed tab's stream is gone")

    # helpers
    def open(self, before=(), wait_view=True):
        self.page = self.edge.new_page(self.scene.url, before=before)
        if wait_view:
            self.assertTrue(self.page.wait("document.getElementById('view-host') && "
                                           "!document.getElementById('view-wait')", 20), "the page drew nothing")
        return self.page

    def rev_of(self, base, appearance="dark"):
        rgb = self.theme.parse_base(base)
        return self.theme.sheet(self.theme.derive(rgb)["tokens"], self.theme.derive(rgb, self.theme.LIGHT)["tokens"],
                                appearance)[0]

    def want(self, base):
        return {k: css_color(v) for k, v in self.theme.derive(self.theme.parse_base(base))["tokens"].items()}

    def colors(self, names):
        return self.page.js(PROBE % json.dumps(list(names)))

    def set_base(self, base, wait=True):
        conf = {"terminal": {"enabled": True}, "theme": {"base": base}}
        (self.scene.inst.data / "config.json").write_text(json.dumps(conf), encoding="utf-8")
        if wait:
            rev = self.rev_of(base)
            self.assertTrue(H.wait_until(lambda: H.state(self.scene.port)["service"]["theme"]["rev"] == rev, 15),
                            "the service did not take %s" % base)

    @staticmethod
    def theme_requests(p):
        """The theme sheet's requests the page sent since the last call (Network.enable first):
        each one that was sent counts, blocked or not, in a way the page's own resource timing
        (250 entries at most) does not."""
        p.pump(0.2)
        return [e["params"]["request"]["url"].rsplit("/", 1)[-1] for e in p.take_events("Network.requestWillBeSent")
                if "/theme.css" in e["params"]["request"]["url"]]

    @staticmethod
    def paused(p, seconds):
        """The requests the Fetch domain holds, waiting up to `seconds` for the first."""
        end = time.monotonic() + seconds
        while True:
            p.pump(0.1)
            held = p.take_events("Fetch.requestPaused")
            if held or time.monotonic() >= end:
                return held

    def open_on(self, base, before=()):
        self.set_base(base)
        p = self.open(before=before)
        self.assertTrue(p.wait("%s === %s" % (APPLIED, json.dumps(self.rev_of(base))), 10), "%s applied" % base)
        p.call("Network.enable")
        self.theme_requests(p)                         # from here on
        return p

    # the checks
    def test_the_stylesheet_alone_colors_the_first_paint(self):
        """No state ever reaches the page (HUSH from the start), so only the link in index.html
        can have colored it."""
        self.set_base("0,255,0")
        p = self.open(before=(HUSH, "window.__es.hush = 'state';"), wait_view=False)
        self.assertTrue(p.wait("document.readyState === 'complete'", 15))
        time.sleep(1.0)
        self.assertEqual(p.js("window.__es.opened"), 1)
        self.assertTrue(p.js("!!document.getElementById('view-wait')"), "no state was drawn")
        self.assertEqual(self.colors(["--c-accent"])["--c-accent"], self.want("0,255,0")["--c-accent"])
        self.assertEqual(p.js(APPLIED), H.state(self.scene.port)["service"]["theme"]["rev"])
        self.assertEqual(p.js(INLINE_COLORS), [], "no color custom property set inline on <html>")
        self.assertEqual(p.js(THEME_LINKS), ["/style.css", "/theme.css"])

    def test_a_change_recolors_the_open_page_with_no_reload(self):
        self.set_base("0,255,0")
        p = self.open()
        self.assertTrue(p.wait("%s === %s" % (APPLIED, json.dumps(self.rev_of("0,255,0"))), 10))
        p.js("window.__marker = 'kept'")
        t0 = time.monotonic()
        self.set_base("255,0,0", wait=False)
        red = self.rev_of("255,0,0")
        self.assertTrue(p.wait("%s === %s" % (APPLIED, json.dumps(red)), 10, step=0.05), p.js(APPLIED))
        took = time.monotonic() - t0
        self.assertLess(took, 5.0, "a second or two with a game process")
        self.assertEqual(self.colors(["--c-accent"])["--c-accent"], self.want("255,0,0")["--c-accent"])
        self.assertEqual(p.js("window.__marker"), "kept", "the page was not reloaded")
        self.assertEqual(p.js(THEME_LINKS), ["/style.css", "/theme.css?v=" + red], "exactly one theme link")
        self.assertEqual(p.js(INLINE_COLORS), [])

    def test_a_swap_that_fails_keeps_the_colors_and_heals_by_itself(self):
        self.set_base("0,255,0")
        p = self.open(before=(HUSH,))
        green = self.want("0,255,0")
        self.assertTrue(p.wait("%s === %s" % (APPLIED, json.dumps(self.rev_of("0,255,0"))), 10))
        p.call("Network.enable")
        p.call("Network.setBlockedURLs", {"urls": ["*theme.css?v=*"]})
        self.theme_requests(p)
        self.set_base("0,0,255")
        time.sleep(7.0)                                # the message, the blocked load, its error, one retry 5 s on
        asked = self.theme_requests(p)
        self.assertTrue(1 <= len(asked) <= 2, "the first try and one retry 5 s later, no more: %s" % asked)
        self.assertEqual(p.js(APPLIED), self.rev_of("0,255,0"))
        self.assertEqual(self.colors(["--c-accent", "--c-bg"]), {k: green[k] for k in ("--c-accent", "--c-bg")})
        links = p.js(THEME_LINKS)
        self.assertEqual(len(links), 2, links)
        p.js("window.__es.hush = 'state'")             # from here on no message reaches the page
        p.call("Network.setBlockedURLs", {"urls": []})
        blue = self.rev_of("0,0,255")
        self.assertTrue(p.wait("%s === %s" % (APPLIED, json.dumps(blue)), 10, step=0.1),
                        "healed within 10 s, with no new message")
        self.assertEqual(self.colors(["--c-accent"])["--c-accent"], self.want("0,0,255")["--c-accent"])
        self.assertEqual(p.js(THEME_LINKS), ["/style.css", "/theme.css?v=" + blue])

    def test_a_revision_that_is_not_one_adds_no_link(self):
        self.set_base("0,255,0")
        p = self.open(before=(REWRITE,))
        green = self.rev_of("0,255,0")
        self.assertTrue(p.wait("%s === %s" % (APPLIED, json.dumps(green)), 10))
        before = p.js(THEME_LINKS)
        ids = []
        try:
            for i, bad in enumerate(('x"><', "../app.js", "r555fe09dd6bA", " " + self.rev_of("0,0,255"),
                                     self.rev_of("0,0,255") + "0", "", None, 7, [self.rev_of("0,0,255")])):
                p.js("window.__rev = %s; window.__seen = 0" % json.dumps(bad))
                answer = p.js("window.scdash.post('/api/timers/add', %s)" % json.dumps({"label": "T%d" % i, "minutes": 30}))
                ids.append(answer["timer"]["id"])                 # a change, so a message goes out
                self.assertTrue(p.wait("window.__seen > 0", 10), repr(bad))
                time.sleep(0.3)
                self.assertEqual(p.js(THEME_LINKS), before, repr(bad))
                self.assertEqual(p.js(APPLIED), green, repr(bad))
        finally:
            for tid in ids:
                p.js("window.scdash.post('/api/timers/remove', %s)" % json.dumps({"id": tid}))
        p.js("window.__rev = null")
        self.set_base("0,0,255")
        self.assertTrue(p.wait("%s === %s" % (APPLIED, json.dumps(self.rev_of("0,0,255"))), 10), "a real one still works")

    def test_a_load_that_brings_another_revision_asks_once_and_forgets(self):
        """A message names a well-formed revision the service does not hold (blue's, while it
        serves green): the page asks once per such message, and the load that brings green asks
        nothing more. Then blue comes for real and is asked for again: the first ask is not
        remembered past its message, and the applied revision is read from the page, not assumed
        to be the one asked for. (The review, T034: without the "asked" guard, 247 requests in
        2.5 s; without its reset, or with the revision assumed, blue never came.)"""
        p = self.open_on("0,255,0", before=(REWRITE,))
        green, blue = self.rev_of("0,255,0"), self.rev_of("0,0,255")
        ids = []
        try:
            p.js("window.__rev = %s; window.__seen = 0" % json.dumps(blue))
            answer = p.js("window.scdash.post('/api/timers/add', %s)" % json.dumps({"label": "Ask once", "minutes": 30}))
            ids.append(answer["timer"]["id"])                     # a change, so a message goes out
            self.assertTrue(p.wait("window.__seen > 0", 10))
            time.sleep(2.0)
            asked, seen = self.theme_requests(p), p.js("window.__seen")
            self.assertTrue(1 <= len(asked) <= seen, "one request per message (%d): %s" % (seen, asked[:5]))
            self.assertEqual(set(asked), {"theme.css?v=" + blue})
            self.assertEqual(p.js(APPLIED), green, "the service serves green whatever is asked")
            self.assertEqual(p.js(THEME_LINKS), ["/style.css", "/theme.css?v=" + blue], "one theme link")
            p.js("window.__rev = null")
            self.set_base("0,0,255", wait=False)
            self.assertTrue(p.wait("%s === %s" % (APPLIED, json.dumps(blue)), 10, step=0.1),
                            "blue, asked for once already, is asked for again: %s" % p.js(APPLIED))
            self.assertEqual(self.colors(["--c-accent"])["--c-accent"], self.want("0,0,255")["--c-accent"])
        finally:
            for tid in ids:
                p.js("window.scdash.post('/api/timers/remove', %s)" % json.dumps({"id": tid}))

    def test_a_change_while_the_new_sheet_loads_waits_for_that_load(self):
        """green -> blue, whose sheet's request is held (the Fetch domain) -> red, then let go: no
        second link while the first loads, the held load brings red (the service answers its
        current sheet), the page reads red from it and asks nothing more. (The review, T034:
        without the loading guard two links loaded at once; with the revision assumed to be the one
        asked for, a second request followed.)"""
        p = self.open_on("0,255,0")
        blue, red = self.rev_of("0,0,255"), self.rev_of("255,0,0")
        p.call("Fetch.enable", {"patterns": [{"urlPattern": "*theme.css?v=*"}]})
        try:
            self.set_base("0,0,255")
            held = self.paused(p, 10)
            self.assertEqual([e["params"]["request"]["url"].rsplit("/", 1)[-1] for e in held], ["theme.css?v=" + blue])
            self.set_base("255,0,0")
            time.sleep(1.0)                                       # the message naming red reaches the page
            self.assertEqual(self.paused(p, 0.5), [], "no second request while the first loads")
            self.assertEqual(p.js(THEME_LINKS), ["/style.css", "/theme.css", "/theme.css?v=" + blue],
                             "the applied link and the one loading, no third")
            p.call("Fetch.continueRequest", {"requestId": held[0]["params"]["requestId"]})
            self.assertTrue(p.wait("%s === %s" % (APPLIED, json.dumps(red)), 10, step=0.1), p.js(APPLIED))
            self.assertEqual(self.paused(p, 2.0), [], "red came with that load: nothing more is asked")
            self.assertEqual(p.js(THEME_LINKS), ["/style.css", "/theme.css?v=" + blue])
            self.assertEqual(self.colors(["--c-accent"])["--c-accent"], self.want("255,0,0")["--c-accent"])
        finally:
            for e in self.paused(p, 0.1):
                p.call("Fetch.continueRequest", {"requestId": e["params"]["requestId"]})
            p.call("Fetch.disable")

    def test_the_fixed_colors_do_not_move_and_the_derived_ones_are_the_module_s(self):
        self.set_base("255,0,0")
        p = self.open()
        self.assertTrue(p.wait("%s === %s" % (APPLIED, json.dumps(self.rev_of("255,0,0"))), 10))
        import test_page_static as S
        root = stylesheet_root()
        fixed = [k for k in root if k.startswith("--c-") and k not in self.want("0,0,255")]
        self.assertEqual(len(fixed), 30, "14, and the terminal's sixteen named colors (stage 4b-D)")
        got = self.colors(fixed)
        self.assertEqual(got, {k: css_color(S.halves(root[k])[1]) for k in fixed}, "the dark look: a pair's dark half")
        self.assertEqual(self.colors(list(self.want("255,0,0"))), self.want("255,0,0"))


# ---------------------------------------------------------------- the light look (stage S1)

# The page's EventSource with every state message passed through window.__edit (a function of the
# parsed message, or null) before the page sees it: a test puts an alert of a tone, a passing
# joystick list or a red feed line on the page that the sample log does not have.
EDIT = r"""
(() => {
  const Real = window.EventSource;
  window.__edit = null;
  const W = function (url) {
    const es = new Real(url);
    const add = es.addEventListener.bind(es);
    es.addEventListener = (type, fn, opt) => add(type, (e) => {
      if (type !== "state" || !window.__edit) return fn(e);
      fn({ data: JSON.stringify(window.__edit(JSON.parse(e.data))) });
    }, opt);
    return es;
  };
  W.CLOSED = Real.CLOSED; W.OPEN = Real.OPEN; W.CONNECTING = Real.CONNECTING;
  window.EventSource = W;
})();
"""

# The box one pixel inside an element's edge, in whole pixels: a box on a half pixel blends its
# edge with the page's ground, which differs between the looks.
INNER_BOX = r"""
((sel) => {
  const e = document.querySelector(sel);
  if (!e || !e.getClientRects().length) return null;
  const r = e.getBoundingClientRect();
  const x = Math.ceil(r.left) + 1, y = Math.ceil(r.top) + 1;
  return { x: x, y: y, width: Math.floor(r.right) - 1 - x, height: Math.floor(r.bottom) - 1 - y };
})(%s)
"""

# The computed colors of the page's ground, a pane and a label.
GROUNDS = r"""
(() => {
  const cs = (sel) => getComputedStyle(document.querySelector(sel));
  return { body_bg: cs("body").backgroundColor, body: cs("body").color, pane: cs(".strip").backgroundColor,
           label: cs(".si--loc .si__k").color };
})()
"""

# Every drawn element of the page, with each color it computes (the review T049's probe p_page.py,
# made a test for its F1): its path (tag, id or classes, four levels), whether it is inside a
# signal surface (the selector list given, the design's, not read from the stylesheet), whether it
# holds text of its own, its color, ground, background image, border colors, shadow, an SVG's
# stroke and fill, outline, color-scheme, the first ground under it (and whether an image lies on
# the way), whether it is masked, and its ::before and ::after colors when they draw.
WALK = r"""
((SURF) => {
  const out = [];
  const path = (el) => { const p = []; for (let e = el; e && e !== document.documentElement && p.length < 4; e = e.parentElement) {
      let s = e.tagName.toLowerCase(); if (e.id) s += "#" + e.id;
      else if (typeof e.className === "string" && e.className.trim()) s += "." + e.className.trim().split(/\s+/).join(".");
      p.unshift(s); } return p.join(">"); };
  const clear = (c) => c === "rgba(0, 0, 0, 0)" || c === "transparent";
  const ground = (el) => { let img = false; for (let e = el; e; e = e.parentElement) { const cs = getComputedStyle(e);
      if (cs.backgroundImage !== "none") img = true; if (!clear(cs.backgroundColor)) return [cs.backgroundColor, img]; }
      return ["none", img]; };
  for (const el of document.querySelectorAll("body, body *")) {
    if (!el.getClientRects().length) continue;
    const cs = getComputedStyle(el);
    if (cs.visibility === "hidden") continue;
    const own = Array.from(el.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim());
    const g = ground(el);
    const b = (side) => parseFloat(cs["border" + side + "Width"]) > 0 && cs["border" + side + "Style"] !== "none" ? cs["border" + side + "Color"] : "";
    const svg = !!el.closest("svg");
    const rec = { p: path(el), s: !!el.closest(SURF), own: own, c: cs.color, bg: cs.backgroundColor,
                  bi: cs.backgroundImage === "none" ? "" : cs.backgroundImage,
                  bd: [b("Top"), b("Right"), b("Bottom"), b("Left")].join("|"), sh: cs.boxShadow === "none" ? "" : cs.boxShadow,
                  st: svg ? cs.stroke : "", fi: svg ? cs.fill : "", ol: cs.outlineStyle !== "none" ? cs.outlineColor : "",
                  sc: cs.colorScheme, g: g[0], gi: g[1], tx: own ? el.textContent.trim().slice(0, 30) : "",
                  mk: cs.maskImage && cs.maskImage !== "none" ? 1 : 0 };
    for (const pse of ["::before", "::after"]) {
      const ps = getComputedStyle(el, pse);
      if (ps.content && ps.content !== "none" && ps.content !== "normal")
        rec[pse] = [ps.color, ps.backgroundColor, ps.backgroundImage === "none" ? "" : ps.backgroundImage].join("|");
    }
    out.push(rec);
  }
  return out;
})(%s)
"""
WALK_COLORS = ("c", "bg", "bi", "bd", "sh", "st", "fi", "ol", "::before", "::after")


def rgb_of(value):
    """(r, g, b) of a computed rgb() or rgba() color, else None (alpha left out, as the probe did)."""
    m = re.fullmatch(r"rgba?\(([^)]*)\)", value or "")
    if not m:
        return None
    v = [float(x) for x in m.group(1).replace("/", ",").split(",")]
    return int(v[0]), int(v[1]), int(v[2])


def png_pixels(data):
    """A screenshot PNG decoded with the standard library: (width, height, the pixels' bytes as
    RGBA). Only what the browser writes: 8-bit RGB or RGBA, not interlaced."""
    import struct
    import zlib
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    pos, idat, head = 8, [], None
    while pos < len(data):
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        body = data[pos + 8:pos + 8 + n]
        if kind == b"IHDR":
            head = struct.unpack(">IIBBBBB", body)
        elif kind == b"IDAT":
            idat.append(body)
        pos += 12 + n
    w, h, depth, ctype, _, _, interlace = head
    assert depth == 8 and ctype in (2, 6) and not interlace, head
    bpp = 4 if ctype == 6 else 3
    raw, stride, prev, out = zlib.decompress(b"".join(idat)), w * bpp, bytearray(w * bpp), bytearray()
    for y in range(h):
        f, cur = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            a = cur[i - bpp] if i >= bpp else 0
            b, c = prev[i], (prev[i - bpp] if i >= bpp else 0)
            if f == 1:
                cur[i] = (cur[i] + a) & 255
            elif f == 2:
                cur[i] = (cur[i] + b) & 255
            elif f == 3:
                cur[i] = (cur[i] + (a + b) // 2) & 255
            elif f == 4:
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                cur[i] = (cur[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        out += cur if bpp == 4 else bytes(v for k in range(w) for v in (*cur[k * 3:k * 3 + 3], 255))
        prev = cur
    return w, h, bytes(out)


# How far a channel may differ between two paints of the same pixels and still count as the same:
# the red hatching's repeating gradient is rasterized a little differently from one paint to the
# next, by 1 of 255 on a lattice along its stripes [seen 2026-11-28: the review T049 once on the
# failed preflight's view, 20,396 pixels; the lead twice on the red alert, 12,784 of 1838x127, every
# one off by exactly 1 on #2E1212 or #1A0B0B, text, icon and border equal]. A look difference is
# tens of units (the light ink on a dark fill, a light ground through a surface).
PIXEL_NOISE = 1

# The time the test's own alerts carry, one fixed instant for every look (the red feed line's `t`).
# The page writes an alert's `t_ms` beside its kind as a clock time (app.js `timeText`), so a time
# read from the clock for each look changed that text when a minute ended between the dark and the
# light shot [seen 2026-11-28, T050: the amber alert differed on 69 pixels, all in its kind and time
# line]. `LightLookHarness` checks it with no browser.
ALERT_T_MS = int(datetime(2026, 11, 28, 12, 0, tzinfo=timezone.utc).timestamp() * 1000)

# The strip's text, read just before and just after each shot of the pixel test. The strip's clock
# has proportional digits, so its block changes width each minute and every block after it moves by
# a fraction of a pixel [seen 2026-11-29, T050's probe: the clock's block 277.22, 277.53, 277.72 and
# 275.61 px wide at 5:23 to 5:26 AM; the joystick cell 146 px wide after the rounding of
# `INNER_BOX`, then 147]. A pair whose shots were not taken under the same strip text is taken
# again, both shots back to back, at most RETAKES times.
STRIP_TEXT = "document.querySelector('.strip').textContent"
RETAKES = 3

# How many more pairs a surface that differs gets (the lead's choice, 2026-11-29): the renderer
# paints a small icon's edge in one of two states, either look in either [seen 2026-11-29, T050: the
# failed preflight feed's first icon, four corner pixels 13 units apart, and once both pairs
# mismatched with the states swapped]. The surface passes when any dark shot of it matches any
# light shot; a look difference is the same at every paint and never matches.
DIFF_PAIRS = 3


def differing(a, b, tolerance=0):
    """How many pixels of two decoded screenshots of one size differ ((w, h, rgba, ...) each) by
    more than `tolerance` in a channel."""
    assert a[:2] == b[:2], (a[:2], b[:2])
    pa, pb = a[2], b[2]
    if not tolerance:
        return sum(1 for i in range(0, len(pa), 4) if pa[i:i + 4] != pb[i:i + 4])
    return sum(1 for i in range(0, len(pa), 4) if pa[i:i + 4] != pb[i:i + 4]
               and max(abs(pa[i + k] - pb[i + k]) for k in range(4)) > tolerance)


@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class LightLookInTheBrowser(unittest.TestCase):
    """theme.appearance on the page (stage S1): the look's tokens on the
    ground, a pane and a label for each appearance under each emulated scheme; the signal surfaces
    the same in both looks to the pixel, and the toast's shadow the page's (the desk panel's) in
    each look (the user's answer of 2026-12-02); a status mark on the ground takes the ink and keeps the
    fixed color inside an alert; "system" follows the scheme with no message; no type under 18 px
    in the light look; every drawn element of every view walked in both looks (the light page
    outside the surfaces, the dark look inside them); and the ring on a changed number of the rig
    diagram, in both looks.

    One service on samples/preflight_fail.log (the stick base missing: the failed preflight, the
    strip's red cell and the red alert are real), with a stand-in game so the live look runs once a
    second; alerts of the other tones, a passing joystick list and a red feed line are put on the
    page by EDIT."""

    BASE = "0,0,255"

    @classmethod
    def setUpClass(cls):
        from scdash import theme
        cls.theme = theme
        cls.scene = Scene("preflight_fail.log", plan=RUN_A_PLAN, settings={"theme": {"base": cls.BASE}})
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = Edge(find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(EDIT, HUSH))
        cls.addClassCleanup(cls.page.close)
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
            raise AssertionError("the page drew nothing")

    def tearDown(self):
        p = self.page
        p.js("window.__edit = null; window.__es.hush = null;"
             " if (!document.getElementById('toast').hidden) document.getElementById('toast').click();"
             " if (!document.getElementById('panel').hidden) document.getElementById('sw-more').click();")
        p.call("Emulation.setEmulatedMedia", {"features": []})
        p.call("Fetch.disable")
        p.size(1920, 1080)
        p.js("document.documentElement.dataset.terminal = 'off'")
        self.appearance("dark")
        self.post("/api/view/live", {})

    # helpers
    def post(self, path, body):
        return self.page.js("window.scdash.post(%s, %s)" % (json.dumps(path), json.dumps(body)))

    def rev(self, appearance):
        rgb = self.theme.parse_base(self.BASE)
        return self.theme.sheet(self.theme.derive(rgb)["tokens"], self.theme.derive(rgb, self.theme.LIGHT)["tokens"],
                                appearance)[0]

    def appearance(self, word):
        """config.json's theme.appearance set, and the page waited for until it applied the sheet."""
        conf = {"terminal": {"enabled": False}, "theme": {"base": self.BASE, "appearance": word}}
        (self.scene.inst.data / "config.json").write_text(json.dumps(conf), encoding="utf-8")
        self.assertTrue(self.page.wait("%s === %s" % (APPLIED, json.dumps(self.rev(word))), 15),
                        "the page did not take %s" % word)

    def scheme(self, value):
        self.page.call("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": value}]})
        time.sleep(0.1)

    def look(self, light):
        rgb = self.theme.parse_base(self.BASE)
        return {k: css_color(v) for k, v in self.theme.derive(rgb, self.theme.LIGHT if light else self.theme.DARK)["tokens"].items()}

    def redraw(self):
        """A change, so a message goes out (and passes through EDIT); then it is undone."""
        a = self.post("/api/timers/add", {"label": "Redraw", "minutes": 30})
        self.assertTrue(a.get("ok"), a)
        self.post("/api/timers/remove", {"id": a["timer"]["id"]})
        time.sleep(0.4)

    def pick(self, name):
        a = self.post("/api/view", {"view": name})
        self.assertTrue(a.get("ok"), a)
        # the view's own class, whatever else the host carries (Crafting with nothing picked adds v--table: AC3 part V, c5)
        self.assertTrue(self.page.wait("document.getElementById('view-host').classList.contains('v--%s')" % name, 10), name)
        time.sleep(0.3)

    def shot(self, selector):
        """The element's inner box, once no animation runs (the failed preflight's head fades in
        when it is drawn again, reduced motion or not)."""
        self.assertTrue(self.page.wait("document.getAnimations().every((a) => a.playState !== 'running')", 5))
        box = self.page.js(INNER_BOX % json.dumps(selector))
        self.assertTrue(box and box["width"] > 4 and box["height"] > 4, "nothing drawn at %s: %s" % (selector, box))
        data = base64.b64decode(self.page.call("Page.captureScreenshot", {"format": "png", "clip": dict(box, scale=1)},
                                               timeout=60)["data"])
        return png_pixels(data) + (data,)

    def show_alert(self, level):
        alert = {"id": "test-" + level, "level": level, "kind": "Test " + level, "title": "A %s alert" % level,
                 "text": "Its text, in the secondary color", "do": "Do this now", "t_ms": ALERT_T_MS}
        self.page.js("window.__edit = (p) => { p.board.alerts = [%s]; return p; }" % json.dumps(alert))
        self.redraw()
        self.assertTrue(self.page.wait("!!document.querySelector('#alerts .alert--%s:not(.alert--line)')" % level, 5))

    def show_toast(self):
        p = self.page
        p.call("Fetch.enable", {"patterns": [{"urlPattern": "*/api/view*", "requestStage": "Request"}]})
        p.click("#sw-more")
        p.wait("!document.getElementById('panel').hidden", 5)
        p.click('#picks .pick[data-view="combat"]')
        end, rid = time.monotonic() + 10, None
        while rid is None and time.monotonic() < end:
            p.pump(0.1)
            ev = p.take_events("Fetch.requestPaused")
            rid = ev[0]["params"]["requestId"] if ev else None
        self.assertIsNotNone(rid, "the pick was not sent")
        body = base64.b64encode(b'{"error": "still reading the log: pick again in a moment"}').decode()
        p.call("Fetch.fulfillRequest", {"requestId": rid, "responseCode": 503, "body": body,
                                        "responseHeaders": [{"name": "Content-Type", "value": "application/json"}]})
        p.call("Fetch.disable")
        self.assertTrue(p.wait("!document.getElementById('toast').hidden", 5))
        time.sleep(0.3)                                # the toast is above the panel (z-index 30 over 20)

    def hide_toast_and_panel(self):
        p = self.page
        p.js("if (!document.getElementById('toast').hidden) document.getElementById('toast').click();"
             " if (!document.getElementById('panel').hidden) document.getElementById('sw-more').click();")
        self.assertTrue(p.wait("document.getElementById('toast').hidden && document.getElementById('panel').hidden", 5))
        time.sleep(SETTLE)

    # the checks
    def test_each_appearance_under_each_scheme_colors_the_ground_a_pane_and_a_label(self):
        p = self.page
        for word in ("dark", "light", "system"):
            self.appearance(word)
            for scheme in ("dark", "light"):
                self.scheme(scheme)
                light = word == "light" or (word == "system" and scheme == "light")
                want = self.look(light)
                got = p.js(GROUNDS)
                self.assertEqual(got, {"body_bg": want["--c-bg"], "body": want["--c-text"], "pane": want["--c-pane"],
                                       "label": want["--c-text-3"]}, "%s under a %s scheme" % (word, scheme))
                self.assertEqual(p.js("getComputedStyle(document.documentElement).colorScheme"),
                                 {"dark": "dark", "light": "light", "system": "light dark"}[word])

    def test_system_follows_the_scheme_with_no_reload_and_no_message(self):
        p = self.page
        self.appearance("system")
        self.scheme("dark")
        p.js("window.__marker = 'kept'; window.__es.hush = 'all'")    # from here on no message reaches the page
        dark = p.js(GROUNDS)["body_bg"]
        self.scheme("light")
        self.assertEqual(p.js(GROUNDS)["body_bg"], self.look(True)["--c-bg"])
        self.assertNotEqual(dark, self.look(True)["--c-bg"])
        self.scheme("dark")
        self.assertEqual(p.js(GROUNDS)["body_bg"], dark)
        self.assertEqual(p.js("window.__marker"), "kept", "no reload")
        p.js("window.__es.hush = null")

    def capture(self, word, view, extra, sel):
        """One surface in the look `word` (already applied): its shot, and the strip's text around
        it, or None when the strip changed during the shot."""
        p = self.page
        p.js("window.__edit = null")
        self.pick(view) if view != "preflight" else self.post("/api/view/live", {})
        if view == "preflight":
            self.assertTrue(p.wait("document.getElementById('app').classList.contains('is-fail')", 10))
        if extra in ("warn", "ok", "bad"):
            self.show_alert(extra)
        elif extra == "toast":
            self.show_toast()
        before = p.js(STRIP_TEXT)
        shot = self.shot(sel)
        after = p.js(STRIP_TEXT)
        if extra == "toast":
            self.hide_toast_and_panel()
        return shot, (before if before == after else None)

    def test_a_signal_surface_is_the_same_in_both_looks_to_the_pixel(self):
        """Each surface captured one pixel inside its box under dark and under light: the failed
        preflight's view and feed, a warn, a bad and an ok alert, the strip's red cell, the toast.
        A capture of the page's own ground is taken too: it must differ, or the check proves nothing.
        A pair is compared only when both shots were taken under the same strip text: the strip's
        clock changes width each minute and moves the blocks after it by a fraction of a pixel, so
        a pair the clock moved between is taken again, back to back (`RETAKES`). A surface that
        differs gets up to `DIFF_PAIRS` more pairs, each back to back, and passes when any dark
        shot matches any light shot: the renderer paints a small icon's edge in one of two states
        from one paint to the next, while a look difference is the same at every paint. Every
        differing pair is written to stderr with its shots."""
        cases = (("preflight", None, "#view"), ("preflight", None, ".feed"), ("now", None, "#alerts .alert--bad"),
                 ("now", "warn", "#alerts .alert--warn"), ("now", "ok", "#alerts .alert--ok"),
                 ("now", "bad", "#alerts .alert--bad"), ("now", None, "#b-sticks"), ("now", "toast", "#toast"),
                 ("now", None, ".si--loc"))
        shots = {}
        for word in ("dark", "light"):
            self.appearance(word)
            for view, extra, sel in cases:
                shots[(word, sel, extra)] = self.capture(word, view, extra, sel)

        def again():
            for word in ("dark", "light"):
                self.appearance(word)
                shots[(word, sel, extra)] = self.capture(word, view, extra, sel)

        def pair():
            """The pair of this case, taken under one strip text."""
            for retake in range(RETAKES + 1):
                (a, ta), (b, tb) = shots[("dark", sel, extra)], shots[("light", sel, extra)]
                if ta is not None and ta == tb:
                    return a, b
                if retake == RETAKES:
                    self.fail("%s (%s): the strip changed between the shots of every pair (%r, %r)" % (sel, extra, ta, tb))
                again()

        def kept(a, b, prefix):
            where = Path(tempfile.mkdtemp(prefix=prefix))
            for word, s in (("dark", a), ("light", b)):
                (where / ("%s_%s.png" % (re.sub(r"\W+", "_", sel).strip("_"), word))).write_bytes(s[3])
            return where

        def count(a, b):
            return differing(a, b, PIXEL_NOISE) if a[:2] == b[:2] else a[0] * a[1]

        for view, extra, sel in cases:
            a, b = pair()
            n = count(a, b)
            if sel == ".si--loc":
                self.assertGreater(n, 1000, "the page's own ground changes with the look")
                continue
            darks, lights = [a], [b]
            while n:
                sys.stderr.write("\n%s (%s) differed on %d pixels between the looks in pair %d (%sx%s and %sx%s), both"
                                 " in %s\n" % (sel, extra, count(a, b), len(darks), a[0], a[1], b[0], b[1],
                                                kept(a, b, "scdash-shots-first-")))
                if len(darks) > DIFF_PAIRS:
                    self.fail("%s (%s) differs on %d pixels between the looks in every one of %d pairs, no dark shot"
                              " matching a light one; the last pair is in %s"
                              % (sel, extra, n, len(darks), kept(a, b, "scdash-shots-")))
                again()
                a, b = pair()
                darks.append(a)
                lights.append(b)
                n = min(count(d, l) for d in darks for l in lights)

    def test_the_toast_s_shadow_follows_the_look(self):
        """The refused-change toast's shadow falls on the page, so it is the page's (the user's
        answer of 2026-12-02, DECISIONS.md ST-9; review T049's F6): the desk panel's shadow in both
        looks, which is --c-shadow's light half, rgba(24, 32, 48, .22), in the light one, and its
        dark half, black at 55 %, in the dark one as before; under "system" it follows the emulated
        scheme. The toast itself stays a signal surface: its color-scheme is dark, and its text, fill
        and borders are the same in every case (the pixel test above holds its inside). So the toast's
        shadow is the one color of a signal surface that is not the dark look's: the walk of every
        drawn element stages no toast."""
        import test_page_static as S
        lt, dk = S.halves(stylesheet_root()["--c-shadow"])
        want = {True: css_color(lt) + " 0px 18px 48px 0px", False: css_color(dk) + " 0px 18px 48px 0px"}
        self.assertNotEqual(want[True], want[False], "the two halves differ, or this proves nothing")
        read = ("(() => { const t = getComputedStyle(document.getElementById('toast')),"
                " q = getComputedStyle(document.getElementById('panel'));"
                " return { toast: t.boxShadow, panel: q.boxShadow, scheme: t.colorScheme,"
                " own: [t.color, t.backgroundColor, t.borderTopColor, t.borderLeftColor].join(' | ') }; })()")
        first_layer = re.compile(r"rgba?\([^)]*\) [^,]*")
        own = set()
        for word, scheme, light in (("light", None, True), ("dark", None, False),
                                    ("system", "light", True), ("system", "dark", False)):
            self.appearance(word)
            if scheme:
                self.scheme(scheme)
            self.show_toast()
            got = self.page.js(read)
            self.hide_toast_and_panel()
            case = "%s%s" % (word, " under a %s scheme" % scheme if scheme else "")
            self.assertEqual(got["toast"], want[light], "%s: the toast's shadow" % case)
            self.assertEqual(got["toast"], first_layer.match(got["panel"]).group(0).strip(),
                             "%s: the toast's shadow is the desk panel's (%s)" % (case, got["panel"]))
            self.assertEqual(got["scheme"], "dark", "%s: the toast stays a signal surface" % case)
            own.add(got["own"])
        self.assertEqual(len(own), 1, "the toast's own colors are the same in both looks: %s" % own)

    def test_a_status_mark_takes_the_ink_on_the_ground_and_the_fixed_color_in_an_alert(self):
        p = self.page
        self.appearance("light")
        self.pick("now")
        line = {"id": "red-line", "rev": 1, "t": "2026-11-28T12:00:00.000Z", "session": "x", "offset": 0,
                "kind": "test", "level": "alert", "text": "A red feed line"}
        p.js("window.__edit = (p) => { p.state.preflight = Object.assign({}, p.state.preflight, {ok: true, order: 'usual', missing: []});"
             " p.state.feed = (p.state.feed || []).concat([%s]); p.board.alerts = [%s]; return p; }"
             % (json.dumps(line), json.dumps({"id": "w", "level": "warn", "kind": "Test", "title": "Amber"})))
        self.redraw()
        self.assertTrue(p.wait("document.getElementById('s-sticks').classList.contains('sticks--ok')", 5))
        got = p.js("({pass: getComputedStyle(document.getElementById('s-sticks')).color,"
                   " line: getComputedStyle(document.querySelector('.feed .ev--bad')).color,"
                   " kind: getComputedStyle(document.querySelector('#alerts .alert--warn .alert__kind')).color,"
                   " title: getComputedStyle(document.querySelector('#alerts .alert--warn .alert__title')).color})")
        ink = {k: css_color(v) for k, v in self.theme.LIGHT.status.items()}
        fixed = {k: css_color(v) for k, v in self.theme.DARK.status.items()}
        self.assertEqual(got["pass"], ink["ok"], "the strip's PASS on the light ground: the ink")
        self.assertEqual(got["line"], ink["bad"], "a red feed line on the light ground: the ink")
        self.assertEqual(got["kind"], fixed["warn"], "inside an alert: the fixed amber")
        self.assertEqual(got["title"], self.look(False)["--c-text"], "an alert's title in the dark look's text")

    def test_no_text_under_18_px_in_the_light_look(self):
        p = self.page
        self.appearance("light")
        problems = []
        p.js("document.getElementById('sw-more').click()")
        for name in view_names():
            self.pick(name)
            for w, h in TARGETS:
                for term in ("on", "off"):
                    p.size(w, h)
                    p.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
                    time.sleep(0.1)
                    problems += ["%s %dx%d terminal %s: %s" % (name, w, h, term, x) for x in p.js(SMALL_TYPE)]
        p.js("document.getElementById('sw-more').click()")
        self.assertEqual(problems, [])

    def stage(self, view, extra=None, failing=True):
        """A view drawn for the walk, with `extra` on it: three alerts and a red feed line, the desk
        panel, the "no connection" banner, or the rig reference under Salvage. `failing`: the
        scene's Live view is the failed preflight (this class's own scene)."""
        p = self.page
        p.js("window.__edit = null")
        if view == "preflight" and failing:
            self.post("/api/view/live", {})
            self.assertTrue(p.wait("document.getElementById('app').classList.contains('is-fail')", 10))
        else:
            self.pick(view)
        if view == "reference":                        # the same page in both looks
            self.assertTrue(p.wait("!!document.querySelector('.rig .tab[data-page=\"grip_front\"]')", 10), "rig.json drawn")
            time.sleep(SETTLE)
            p.click('.rig .tab[data-page="grip_front"]')
            self.assertTrue(p.wait("window.scdash.rig().state.page === 'grip_front'", 5))
        if extra == "alerts":
            alerts = [{"id": "t-" + lv, "level": lv, "kind": "Test " + lv, "title": "A %s alert" % lv,
                       "text": "Its text, in the secondary color", "do": "Do this now", "t_ms": ALERT_T_MS}
                      for lv in ("bad", "warn", "ok")]
            line = {"id": "red-line", "rev": 1, "t": "2026-11-28T12:00:00.000Z", "session": "x", "offset": 0,
                    "kind": "test", "level": "alert", "text": "A red feed line"}
            p.js("window.__edit = (p) => { p.board.alerts = %s; p.state.feed = (p.state.feed || []).concat([%s]); return p; }"
                 % (json.dumps(alerts), json.dumps(line)))
            self.redraw()
            self.assertTrue(p.wait("document.querySelectorAll('#alerts .alert').length >= 3", 5))
        elif extra == "panel":
            p.click("#sw-more")
            self.assertTrue(p.wait("!document.getElementById('panel').hidden", 5))
            time.sleep(0.3)
        elif extra == "offline":
            p.js("document.body.classList.add('is-offline'); document.getElementById('offline').hidden = false")
        elif extra == "salvage":
            self.assertTrue(p.wait("!!document.querySelector('.rig .mode[data-mode=\"salvage\"]')", 10))
            time.sleep(SETTLE)
            if p.js("window.scdash.rig().state.mode") != "salvage":
                p.click('.rig .mode[data-mode="salvage"]')
            self.assertTrue(p.wait("window.scdash.rig().state.mode === 'salvage'", 5))
            time.sleep(SETTLE)
        # The pointer away from everything that lights when pointed at (a number, a row, a button).
        p.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": 5, "y": 5, "button": "none", "buttons": 0})
        time.sleep(0.1)
        self.assertTrue(p.wait("document.getAnimations().every((a) => a.playState !== 'running')", 5))

    def unstage(self, extra):
        p = self.page
        if extra == "panel":
            p.js("if (!document.getElementById('panel').hidden) document.getElementById('sw-more').click()")
            self.assertTrue(p.wait("document.getElementById('panel').hidden", 5))
            time.sleep(0.3)
        elif extra == "offline":
            p.js("document.body.classList.remove('is-offline'); document.getElementById('offline').hidden = true")

    @staticmethod
    def moves(view, path):
        """The Daylight section's rows follow the real sun: between the two walks, minutes apart, a bar gets another tick or
        slope and a row another place. So these are not matched one by one with the dark look's; each is still judged by
        what the light look asks of it alone."""
        return view == "daylight" and (".ds__" in path or ".day__" in path)        # a path is an element and its three nearest parents

    def walk_both_looks(self, scenes, failing, surfaces):
        """{(look, size, view, extra): the walk} for each scene in the dark and the light look."""
        p, walks = self.page, {}
        for word in ("dark", "light"):
            self.appearance(word)
            for size in TARGETS:
                p.size(*size)
                for view, extra in scenes:
                    self.stage(view, extra, failing)
                    walks[(word, size, view, extra)] = p.js(WALK % json.dumps(surfaces), timeout=120)
                    self.unstage(extra)
        p.size(1920, 1080)
        return walks

    def test_every_drawn_element_in_the_light_look(self):
        """Every drawn element of every view, both ways up, with three alerts and a red feed line,
        the desk panel, the "no connection" banner and the rig reference under Salvage, walked in
        the dark look and in the light one, on this class's scene (the failed preflight) and on a
        second one with data, so that the views draw their figures, tables and lists (the whole of
        samples/run_a.log with its plan, in a second tab of the same browser: its Cargo and Salvage
        views draw a figure with a unit, which the first scene and run_a stopped at MIC-L2 draw in no
        view; T050's probe). The review T049's F1: the browser tests read a few colors, so a
        page part wrongly given `color-scheme: dark` passed. In the light look:
        - outside a signal surface, `color-scheme` is light, no color is one the dark look alone
          has (a derived token, a status color, a fixed fill, the shadow and the scrim), and text of
          its own is 4.5:1 or better on the first ground under it (not where an image lies on the
          way or the element is masked: a diagram's numbers, the hatching);
        - inside one (the design's five, not the stylesheet's list), every color equals the dark
          look's, and `color-scheme` is dark.
        The page draws the same elements in both looks, or the comparison would mean nothing."""
        import test_page_static as S
        rgb = self.theme.parse_base(self.BASE)
        dark = [css_color(v) for v in self.theme.derive(rgb)["tokens"].values()]
        light = [css_color(v) for v in self.theme.derive(rgb, self.theme.LIGHT)["tokens"].values()]
        dark += [css_color(v) for v in self.theme.DARK.status.values()]
        light += [css_color(v) for v in self.theme.LIGHT.status.values()]
        for name, value in stylesheet_root().items():
            lt, dk = S.halves(value)
            if lt is not None:                         # a pair: the status colors, the shadow, the scrim
                dark.append(css_color(dk))
                light.append(css_color(lt))
            elif S.FIXED_FILL.search("var(%s)" % name):
                dark.append(css_color(dk))
        dark_only = sorted(set(dark) - set(light))
        self.assertGreaterEqual(len(dark_only), 20, dark_only)
        surfaces = ", ".join(S.SURFACES)
        scenes = [(v, None) for v in view_names()] + [("now", "alerts"), ("now", "panel"), ("now", "offline"),
                                                      ("reference", "salvage")]
        walks = {("preflight_fail",) + k: w for k, w in self.walk_both_looks(scenes, True, surfaces).items()}
        scene = Scene("run_a.log", plan=RUN_A_PLAN, settings={"theme": {"base": self.BASE}})
        self.addCleanup(scene.stop)
        scene.start()
        page = self.edge.new_page(scene.url, before=(EDIT, HUSH))
        try:
            self.assertTrue(page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20))
            self.page, self.scene = page, scene            # the helpers on the second scene, until the walk is done
            try:
                walks.update({("run_a",) + k: w for k, w in
                              self.walk_both_looks([(v, None) for v in view_names()], False, surfaces).items()})
            finally:
                del self.page, self.scene                  # the class's own again, for tearDown
        finally:
            # The tab closed, not only its connection, and the class's tab brought back to the
            # front: a tab opened later takes the foreground, and one left behind it gets no pointer
            # hit-testing (the ring test's hover failed after this test in the whole suite).
            page.close()
            self.edge.browser.call("Target.closeTarget", {"targetId": page.target_id})
            self.page.call("Page.bringToFront")
            self.assertTrue(self.page.wait("document.visibilityState === 'visible'", 5), "the class's tab in front again")
        figures = sum(1 for k, w in walks.items() if k[0] == "run_a" for e in w if "fig__unit" in e["p"])
        self.assertGreater(figures, 0, "the second scene drew no figure's unit: the walk would miss them")
        problems, inside, outside = [], 0, 0
        for (where_from, word, size, view, extra), w in walks.items():
            if word != "light":
                continue
            where = "%s: %s%s %dx%d" % (where_from, view, " " + extra if extra else "", size[0], size[1])
            d = walks[(where_from, "dark", size, view, extra)]
            sun = [e for e in w if self.moves(view, e["p"])]
            self.assertFalse([e["p"] for e in sun if e["s"]], "%s: a signal surface in a row that moves is matched with nothing" % where)
            d, w = ([e for e in x if not self.moves(view, e["p"])] for x in (d, w))
            self.assertEqual([e["p"] for e in w], [e["p"] for e in d], "%s: the looks drew other elements" % where)
            for a, b in list(zip(d, w)) + [(e, e) for e in sun]:
                if b["s"]:
                    inside += 1
                    diff = [k for k in WALK_COLORS if a.get(k) != b.get(k)]
                    if diff or b["sc"] != "dark":
                        problems.append("%s %s: inside a signal surface, %s differs from the dark look (%s); scheme %s"
                                        % (where, b["p"], diff, [(a.get(k), b.get(k)) for k in diff][:2], b["sc"]))
                    continue
                outside += 1
                if b["sc"] != "light":
                    problems.append("%s %s: color-scheme %s outside a signal surface" % (where, b["p"], b["sc"]))
                for k in WALK_COLORS:
                    hit = [c for c in dark_only if c in (b.get(k) or "")]
                    if hit:
                        problems.append("%s %s: %s holds the dark look's %s" % (where, b["p"], k, hit))
                fg, ground = rgb_of(b["c"]), rgb_of(b["g"])
                if b["own"] and not b["mk"] and not b["gi"] and fg and ground:
                    ratio = self.theme.contrast(fg, ground)
                    if ratio < 4.5:
                        problems.append("%s %s: %r at %.2f:1 (%s on %s)" % (where, b["p"], b["tx"], ratio, b["c"], b["g"]))
        self.assertGreater(inside, 100, "the walk saw the signal surfaces")
        self.assertGreater(outside, 1000, "the walk saw the page")
        self.assertEqual(problems[:25], [], "%d problems in all" % len(problems))

    def test_the_ring_on_a_changed_number_in_both_looks(self):
        """A number whose job changes in the chosen mode has a 2 px ring of the accent, 2 px off the
        disc, and 4 px pointed at; a plain number has none, and pointed at its 3 px; an axis word
        keeps its box. The user's yes, 2026-11-28 (both looks)."""
        p = self.page
        for word in ("dark", "light"):
            self.appearance(word)
            self.pick("reference")
            self.assertTrue(p.wait("!!document.querySelector('.rig .tab[data-page=\"grip_front\"]')", 10), "rig.json drawn")
            time.sleep(SETTLE)
            p.click('.rig .tab[data-page="grip_front"]')
            self.assertTrue(p.wait("window.scdash.rig().state.page === 'grip_front'", 5))
            time.sleep(SETTLE)
            if p.js("window.scdash.rig().state.mode") != "salvage":
                p.click('.rig .mode[data-mode="salvage"]')
            self.assertTrue(p.wait("window.scdash.rig().state.mode === 'salvage'", 5))
            time.sleep(SETTLE)
            want = self.look(word == "light")
            pane, accent = want["--c-pane"], want["--c-accent"]
            shadow = "(el) => getComputedStyle(el).boxShadow"
            p.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": 5, "y": 5, "button": "none", "buttons": 0})
            time.sleep(0.1)
            em = p.js("[...document.querySelectorAll('.rig .dn.dn--em:not(.dn--axis):not(.is-hot):not(.is-sel)')].map(%s)" % shadow)
            self.assertTrue(em, "no changed number on the grip's front page under Salvage")
            ring = "%s 0px 0px 0px 2px, %s 0px 0px 0px 4px" % (pane, accent)
            self.assertEqual(set(em), {ring}, word)
            plain = p.js("[...document.querySelectorAll('.rig .dn:not(.dn--em):not(.dn--quiet):not(.dn--axis):not(.is-hot):not(.is-sel)')].map(%s)" % shadow)
            self.assertTrue(plain)
            self.assertEqual(set(plain), {"none"}, word)
            key = p.js("document.querySelector('.rig .dn.dn--em:not(.dn--axis)').dataset.key")
            x, y = p.center('.rig .dn[data-key="%s"]' % key)
            p.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y, "button": "none", "buttons": 0})
            self.assertTrue(p.wait("document.querySelector('.rig .dn[data-key=\"%s\"]').classList.contains('is-hot')" % key, 5))
            self.assertEqual(p.js("getComputedStyle(document.querySelector('.rig .dn[data-key=\"%s\"]')).boxShadow" % key),
                             "%s 0px 0px 0px 2px, %s 0px 0px 0px 6px" % (pane, accent), "pointed at: 4 px")
            key = p.js("document.querySelector('.rig .dn:not(.dn--em):not(.dn--quiet):not(.dn--axis):not(.dn--off)').dataset.key")
            x, y = p.center('.rig .dn[data-key="%s"]' % key)
            p.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y, "button": "none", "buttons": 0})
            self.assertTrue(p.wait("document.querySelector('.rig .dn[data-key=\"%s\"]').classList.contains('is-hot')" % key, 5))
            self.assertEqual(p.js("getComputedStyle(document.querySelector('.rig .dn[data-key=\"%s\"]')).boxShadow" % key),
                             "%s 0px 0px 0px 2px, %s 0px 0px 0px 5px" % (pane, accent), "a plain number: 3 px, as before")
            p.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": 5, "y": 5, "button": "none", "buttons": 0})
            # An axis word keeps its box: on the levers page, where one changes job under Salvage
            # ("Dial", the SPEEDBRAKE axis); the grip's front page has none, and the check passed
            # on an empty list there (the review T049's F4).
            p.click('.rig .tab[data-page="levers"]')
            self.assertTrue(p.wait("window.scdash.rig().state.page === 'levers'", 5))
            self.assertTrue(p.wait("window.scdash.rig().state.mode === 'salvage'", 5))
            time.sleep(SETTLE)
            p.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": 5, "y": 5, "button": "none", "buttons": 0})
            time.sleep(0.1)
            axis = p.js("[...document.querySelectorAll('.rig .dn--axis.dn--em:not(.is-hot):not(.is-sel)')].map(%s)" % shadow)
            self.assertTrue(axis, "no axis word changes job on the levers page under Salvage: the check would prove nothing")
            self.assertEqual(set(axis), {"%s 0px 0px 0px 2px inset" % accent}, (word, axis))


# ---------------------------------------------------------------- the harness itself, with no browser

# ---------------------------------------------------------------- the frame (stage S2)

# The page's Date.now, frozen while `window.__freezeAt` holds a time (the proof of S2's first "done
# when" froze it the same way): the clock's texts and the countdowns stay put between two shots, so
# two layouts of one page can be compared box for box.
FREEZE = r"""
(() => {
  const real = Date.now.bind(Date);
  window.__freezeAt = null;
  Date.now = () => (window.__freezeAt === null ? real() : window.__freezeAt);
})();
"""

# The frame: its box on the screen, its layout size, its transform, the window, the zoom, the note.
FRAME = r"""
(() => {
  const f = document.getElementById("stage"), r = f.getBoundingClientRect(), n = document.getElementById("fitnote");
  const nr = n.getBoundingClientRect(), shown = getComputedStyle(n).display !== "none";
  return { x: r.x, y: r.y, w: r.width, h: r.height, lw: f.offsetWidth, lh: f.offsetHeight,
           transform: getComputedStyle(f).transform, iw: innerWidth, ih: innerHeight,
           zoom: parseFloat(getComputedStyle(document.documentElement).zoom) || 1,
           orient: document.documentElement.dataset.orient,
           note: shown ? { x: nr.x, y: nr.y, w: nr.width, h: nr.height, text: n.textContent } : null };
})()
"""

# Every element drawn in the page's regions, in document order, with its box on the screen.
BOXES = r"""
(() => [...document.querySelectorAll("#app, #app *")].filter((e) => e.getClientRects().length).map((e) => {
  const r = e.getBoundingClientRect();
  return [e.id || String(e.className.baseVal !== undefined ? e.className.baseVal : e.className) || e.tagName, r.x, r.y, r.width, r.height];
}))()
"""

# SMALL_TYPE in the frame's own layout: the size an element would be drawn at with the frame at its
# full size. Inside the frame an element's box on the screen is first divided by the frame's scale,
# then read as SMALL_TYPE reads it (a gap of half a pixel against offsetWidth is its rounding);
# outside the frame (the note) it is the drawn size itself.
SMALL_LAYOUT = SMALL_TYPE.replace(
    "  for (const el of document.querySelectorAll(\"body *\")) {",
    "  const frame = document.getElementById(\"stage\");\n"
    "  const fk = frame.getBoundingClientRect().width / frame.offsetWidth / (parseFloat(getComputedStyle(document.documentElement).zoom) || 1);\n"
    "  const drawnIn = (el) => {\n"
    "    if (!frame.contains(el)) return drawn(el);\n"
    "    const r = el.getBoundingClientRect(), w = el.offsetWidth, h = el.offsetHeight;\n"
    "    if (!(w > 0 || h > 0)) return 1;\n"
    "    const [a, n] = w >= h ? [r.width / fk, w] : [r.height / fk, h];\n"
    "    if (Math.abs(a - n) <= 0.51) return 1;\n"
    "    const k = a / n;\n"
    "    return Math.abs(k - 1) < 0.02 ? 1 : k;\n"
    "  };\n"
    "  for (const el of document.querySelectorAll(\"body *\")) {").replace("* drawn(el)", "* drawnIn(el)")


def inside(a, b, slack=0.5):
    """Is box a = (x, y, w, h) inside box b, to `slack` px?"""
    return (a[0] >= b[0] - slack and a[1] >= b[1] - slack and a[0] + a[2] <= b[0] + b[2] + slack
            and a[1] + a[3] <= b[1] + b[3] + slack)


@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class FrameInTheBrowser(unittest.TestCase):
    """page.orientation on the page (stage S2): a forced layout
    that fits is the window; one that does not is the side monitor's page that way up, drawn as large
    as fits and centered, and is the same page smaller, box for box; the desk panel and the toast stay
    inside the frame, under real pointer events at the drawn places; the floor holds in the layout's
    own sizes and the note gives the percentage; the very large window's zoom is counted; no first
    frame is drawn at full size; and a change of config.json re-fits an open page with no reload and
    is served to a page opened afterwards. The setting is changed the user's way: config.json, read
    live by the running instance (its stand-in game makes the loop turn every second)."""

    @classmethod
    def setUpClass(cls):
        cls.settings = {}
        cls.scene = Scene("run_a.log", until="2026-11-27T00:03:10.000Z", plan=RUN_A_PLAN, terminal=True).start()
        cls.edge = None
        try:
            cls.edge = Edge(find_edge())
            cls.page = cls.edge.new_page(cls.scene.url, before=(FREEZE, EDIT))
            if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
                raise AssertionError("the page drew nothing")
        except Exception:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            if getattr(cls, "page", None):
                cls.page.close()
            if cls.edge:
                cls.edge.close()
        finally:
            cls.scene.stop()

    def tearDown(self):
        self.page.call("Fetch.disable")
        self.page.js("window.__freezeAt = null; window.__edit = null")
        self.page.js("(() => { if (!document.getElementById('toast').hidden) document.getElementById('toast').click(); })()")
        self.page.js("(() => { if (!document.getElementById('panel').hidden) document.getElementById('sw-more').click(); })()")
        self.page.js("document.documentElement.dataset.terminal = 'on'")
        self.orient("auto")
        self.page.size(1920, 1080)
        time.sleep(SETTLE)

    # helpers
    def orient(self, word):
        """page.orientation in the instance's config.json, and the page following it."""
        conf = {"terminal": {"enabled": True}, "page": {"orientation": word}}
        path = self.scene.inst.data / "config.json"
        tmp = path.with_name("config.json.edit")
        tmp.write_text(json.dumps(conf), encoding="utf-8")
        os.replace(tmp, path)                          # whole, as an editor saves it: no half-written look
        self.assertTrue(self.page.wait("document.documentElement.dataset.orient === %s" % json.dumps(word), 15),
                        "the page did not take page.orientation %s" % word)
        time.sleep(0.3)

    def at(self, w, h, term="on"):
        self.page.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
        self.page.size(w, h)
        time.sleep(0.5)                                # the view region's ResizeObserver, the fit

    def pick(self, name):
        a = self.page.js("window.scdash.post('/api/view', %s)" % json.dumps({"view": name}))
        self.assertTrue(a.get("ok"), a)
        # the view's own class, whatever else the host carries (Crafting with nothing picked adds v--table: AC3 part V, c5)
        self.assertTrue(self.page.wait("document.getElementById('view-host').classList.contains('v--%s')" % name, 10))
        time.sleep(SETTLE)

    def frame(self):
        return self.page.js(FRAME)

    # the checks
    def test_a_forced_layout_that_fits_is_the_window(self):
        for word, (w, h) in (("landscape", (1920, 1080)), ("portrait", (1080, 1920)), ("portrait", (1080, 1080))):
            self.orient(word)
            self.at(w, h)
            f = self.frame()
            self.assertEqual((f["x"], f["y"], f["w"], f["h"]), (0, 0, w, h), (word, w, h))
            self.assertEqual((f["lw"], f["lh"]), (w, h))
            self.assertEqual(f["transform"], "none", "no transform when it fits")
            self.assertIsNone(f["note"], "no note")

    def test_a_forced_layout_that_does_not_fit_is_the_side_monitor_s_page_drawn_smaller(self):
        cases = (("portrait", 1920, 1080, 56), ("landscape", 1080, 1920, 56), ("portrait", 2560, 1300, 68),
                 ("landscape", 1280, 1281, 67), ("landscape", 820, 1000, 43))
        for word, w, h, pct in cases:
            self.orient(word)
            self.at(w, h)
            f = self.frame()
            fw, fh = (1080, 1920) if word == "portrait" else (1920, 1080)
            self.assertEqual((f["lw"], f["lh"]), (fw, fh), "exactly the side monitor's size: %s %dx%d" % (word, w, h))
            s = min(w / fw, h / fh)
            self.assertAlmostEqual(f["w"], fw * s, delta=0.5)
            self.assertAlmostEqual(f["h"], fh * s, delta=0.5)
            self.assertTrue(inside((f["x"], f["y"], f["w"], f["h"]), (0, 0, w, h)), f)
            self.assertAlmostEqual(f["x"], (w - f["w"]) / 2, delta=0.5, msg="centered")
            self.assertAlmostEqual(f["y"], (h - f["h"]) / 2, delta=0.5, msg="centered")
            touches = (abs(f["y"]) <= 0.5 and abs(f["y"] + f["h"] - h) <= 0.5) or (abs(f["x"]) <= 0.5 and abs(f["x"] + f["w"] - w) <= 0.5)
            self.assertTrue(touches, "touches two opposite edges: %s" % f)
            self.assertRegex(f["transform"], r"^matrix\(")
            n = f["note"]
            self.assertIsNotNone(n, "the note is drawn")
            self.assertIn("%s layout" % word.capitalize(), n["text"])
            self.assertIn("%d %%" % pct, n["text"])
            self.assertIn("of full size, to fit this window", n["text"])
            self.assertTrue(inside((n["x"], n["y"], n["w"], n["h"]), (0, 0, w, h)), "the note is in the window: %s" % n)
            fx0, fy0, fx1, fy1 = f["x"], f["y"], f["x"] + f["w"], f["y"] + f["h"]
            over = not (n["x"] >= fx1 - 0.5 or n["x"] + n["w"] <= fx0 + 0.5 or n["y"] >= fy1 - 0.5 or n["y"] + n["h"] <= fy0 + 0.5)
            self.assertFalse(over, "the note never goes over the frame: %s %s" % (n, f))

    def same_page_smaller(self, view, forced, small, full, term):
        """The boxes of every element under `forced` in a window of size `small`, moved to the
        frame's corner and divided by its scale, against those in a window of size `full` under
        `auto`: equal to half a pixel. Both shots under one frozen time; taken again when the strip
        changed between them (a message came)."""
        for attempt in range(RETAKES):
            self.page.js("window.__freezeAt = Math.floor(Date.now() / 1000) * 1000 + 300")
            self.orient("auto")
            self.at(*full, term=term)
            self.page.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": 1, "y": 1, "button": "none", "buttons": 0})
            time.sleep(1.2)                                   # nothing pointed at; a tick draws the frozen time
            s0, a = self.page.js(STRIP_TEXT), self.page.js(BOXES)
            self.orient(forced)
            self.at(*small, term=term)
            self.page.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": 1, "y": 1, "button": "none", "buttons": 0})
            time.sleep(0.6)
            s1, b, f = self.page.js(STRIP_TEXT), self.page.js(BOXES), self.frame()
            self.page.js("window.__freezeAt = null")
            if s0 == s1:
                break
        self.assertEqual(s0, s1, "the strip changed on every try")
        k = f["w"] / f["lw"]
        self.assertLess(k, 0.99, "drawn smaller")
        self.assertEqual([x[0] for x in a], [x[0] for x in b], "the same elements are drawn (%s, %s)" % (view, term))
        moved = []
        for x, y in zip(a, b):
            mapped = ((y[1] - f["x"]) / k, (y[2] - f["y"]) / k, y[3] / k, y[4] / k)
            d = max(abs(p - q) for p, q in zip(x[1:], mapped))
            if d > 0.5:
                moved.append("%s by %.2f" % (x[0], d))
        self.assertEqual(moved, [], "%s under %s, terminal %s: boxes that are not the same page smaller" % (view, forced, term))
        return len(a)

    def test_the_same_page_smaller(self):
        self.pick("mining")
        for term in ("on", "off"):
            n = self.same_page_smaller("mining", "portrait", (1920, 1080), (1080, 1920), term)
            self.assertGreater(n, 100, "the check sees the page's elements")
            self.same_page_smaller("mining", "landscape", (1080, 1920), (1920, 1080), term)
        self.post_live()

    def post_live(self):
        self.page.js("window.scdash.post('/api/view/live', {})")
        time.sleep(SETTLE)

    def btn_and_panel(self):
        return self.page.js("(() => { const b = document.getElementById('sw-more').getBoundingClientRect(),"
                            " p = document.getElementById('panel').getBoundingClientRect(),"
                            " f = document.getElementById('stage').getBoundingClientRect();"
                            " return [[b.x, b.y, b.width, b.height], [p.x, p.y, p.width, p.height], [f.x, f.y, f.width, f.height]]; })()")

    def test_the_desk_panel_opens_under_its_button_inside_the_frame(self):
        """With real pointer events at the drawn places, in every shape: under auto (the very large
        window's zoom included) and under a forced layout drawn smaller or larger."""
        p = self.page
        for word, w, h in (("auto", 1920, 1080), ("auto", 3840, 2000), ("auto", 1280, 720), ("portrait", 1920, 1080),
                           ("landscape", 1080, 1920), ("portrait", 3840, 2000), ("landscape", 2160, 3840)):
            self.orient(word)
            self.at(w, h)
            p.click("#sw-more")
            self.assertTrue(p.wait("!document.getElementById('panel').hidden", 5), (word, w, h))
            time.sleep(0.2)
            b, pn, f = self.btn_and_panel()
            k = f[2] / p.js("document.getElementById('stage').offsetWidth")
            self.assertTrue(inside(pn, f, 1), "the panel is inside the frame: %s %dx%d %s %s" % (word, w, h, pn, f))
            self.assertAlmostEqual(pn[1], b[1] + b[3] + 6 * k, delta=1.5 * max(k, 1), msg="under its button: %s %dx%d" % (word, w, h))
            self.assertAlmostEqual(pn[0] + pn[2], b[0] + b[2], delta=1.5 * max(k, 1), msg="its right edge is the button's: %s %dx%d" % (word, w, h))
            p.click("#sw-more")
            self.assertTrue(p.wait("document.getElementById('panel').hidden", 5))
            time.sleep(SETTLE)

    def test_a_refused_change_s_toast_is_inside_the_frame(self):
        p = self.page
        self.orient("portrait")
        self.at(1920, 1080)
        self.refused_pick()
        t, f = p.js("(() => { const t = document.getElementById('toast').getBoundingClientRect(),"
                    " f = document.getElementById('stage').getBoundingClientRect();"
                    " return [[t.x, t.y, t.width, t.height], [f.x, f.y, f.width, f.height]]; })()")
        self.assertTrue(inside(t, f, 1), "the toast is inside the frame: %s %s" % (t, f))
        self.assertLess(t[0] + t[2], f[0] + f[2] - 1, "and not at the window's edge")
        b, k = p.js("(() => { const b = document.getElementById('sw-more').getBoundingClientRect(), s = document.getElementById('stage');"
                    " return [[b.x, b.y, b.width, b.height], s.getBoundingClientRect().width / s.offsetWidth]; })()")
        self.assertLess(k, 0.99, "drawn smaller")
        self.assertAlmostEqual(t[0] + t[2], b[0] + b[2], delta=1.5 * max(k, 1),
                               msg="its right edge is the menu button's, as at full size (review T076, nit j5)")
        p.click("#toast")
        self.assertTrue(p.wait("document.getElementById('toast').hidden", 5))

    def refused_pick(self):
        """The desk panel opened and a pick of Combat sent, which the service is made to refuse (a
        503 put in through the Fetch domain): the toast is shown and the panel left open."""
        p = self.page
        p.call("Fetch.enable", {"patterns": [{"urlPattern": "*/api/view*", "requestStage": "Request"}]})
        if p.js("document.getElementById('panel').hidden"):
            p.click("#sw-more")
        p.wait("!document.getElementById('panel').hidden", 5)
        time.sleep(0.2)
        p.click('#picks .pick[data-view="combat"]')
        paused = None
        end = time.monotonic() + 10
        while paused is None and time.monotonic() < end:
            p.pump(0.1)
            got = p.take_events("Fetch.requestPaused")
            paused = got[0]["params"]["requestId"] if got else None
        self.assertIsNotNone(paused, "the pick was sent")
        body = base64.b64encode(b'{"error": "still reading the log: pick again in a moment"}').decode()
        p.call("Fetch.fulfillRequest", {"requestId": paused, "responseCode": 503, "body": body,
                                        "responseHeaders": [{"name": "Content-Type", "value": "application/json"}]})
        self.assertTrue(p.wait("!document.getElementById('toast').hidden", 5))
        p.call("Fetch.disable")
        self.assertTrue(p.wait("!document.querySelector('#panel [aria-busy]')", 5), "the controls are free again")
        time.sleep(SETTLE)

    def test_the_floor_in_the_layout_s_own_sizes(self):
        """Under a forced layout that fits, no drawn type under 18 px (the existing check); under one
        that does not, the layout's own sizes are all 18 or more, every view, and the note says by
        how much the page is drawn smaller."""
        problems = []
        for word, w, h, check in (("landscape", 1920, 1080, SMALL_TYPE), ("portrait", 1080, 1920, SMALL_TYPE),
                                  ("portrait", 1920, 1080, SMALL_LAYOUT), ("landscape", 1080, 1920, SMALL_LAYOUT)):
            self.orient(word)
            self.at(w, h)
            for name in view_names():
                self.pick(name)
                problems += ["%s %s %dx%d: %s" % (name, word, w, h, x) for x in self.page.js(check)]
        self.post_live()
        self.assertEqual(problems, [])
        self.orient("portrait")
        self.at(1920, 1080)
        self.assertIn("56 %", self.frame()["note"]["text"])
        # the layout check sees a size under the floor inside the frame drawn smaller
        self.page.js("(() => { const s = document.createElement('span'); s.id = 'probe16'; s.textContent = 'probe';"
                     " s.style.setProperty('font-size', '16px'); document.getElementById('view-host').append(s); })()")
        try:
            self.assertTrue([x for x in self.page.js(SMALL_LAYOUT) if "probe" in x], "a 16 px text in the frame")
        finally:
            self.page.js("document.getElementById('probe16').remove()")
        self.assertTrue(self.page.js(SMALL_TYPE), "drawn smaller, the page's type is under the floor on the screen")

    def test_the_very_large_window_s_zoom_is_counted(self):
        self.orient("portrait")
        self.at(3840, 2000)
        f = self.frame()
        self.assertEqual(f["zoom"], 1.5)
        self.assertEqual((f["lw"], f["lh"]), (1080, 1920))
        self.assertAlmostEqual(f["h"], 2000, delta=0.5, msg="its drawn height is the window's")
        self.assertAlmostEqual(f["x"], (3840 - f["w"]) / 2, delta=0.5)
        self.assertTrue(inside((f["x"], f["y"], f["w"], f["h"]), (0, 0, 3840, 2000)))
        self.assertIn("69 %", f["note"]["text"], "2000 / 1.5 / 1920 of full size")

    def test_no_first_frame_at_full_size(self):
        """Ten loads under portrait in a 1920 x 1080 window: the frame's box at the first animation
        frame in which it exists is the fitted box every time (the fit is the stylesheet's)."""
        first = r"""
        (() => {
          const go = () => { const s = document.getElementById("stage");
            if (!s) { requestAnimationFrame(go); return; }
            const r = s.getBoundingClientRect(); window.__first = [r.x, r.y, r.width, r.height]; };
          requestAnimationFrame(go);
        })();
        """
        self.orient("portrait")
        page = self.edge.new_page(self.scene.url, before=(first,))
        try:
            page.size(1920, 1080)
            seen = []
            for _ in range(10):
                page.call("Page.reload", {"ignoreCache": True})
                self.assertTrue(page.wait("Array.isArray(window.__first)", 15))
                seen.append([round(v, 1) for v in page.js("window.__first")])
            want = [round(v, 1) for v in ((1920 - 1080 * 1080 / 1920) / 2, 0, 1080 * 1080 / 1920, 1080)]
            self.assertEqual(seen, [want] * 10)
        finally:
            self.edge.browser.call("Target.closeTarget", {"targetId": page.target_id})
            page.close()

    def test_a_change_of_the_file_refits_the_open_page_and_is_served_to_the_next(self):
        p = self.page
        self.at(1920, 1080)
        p.js("window.__mark = 'still the same page'")
        self.orient("portrait")
        f = self.frame()
        self.assertEqual((f["lw"], f["lh"]), (1080, 1920))
        self.assertEqual(p.js("window.__mark"), "still the same page", "no reload")
        served = p.js("fetch('/', { cache: 'no-store' }).then((r) => r.text()).then((t) => (t.match(/data-orient=\"([a-z]*)\"/) || [])[1])")
        self.assertEqual(served, "portrait", "a page opened afterwards starts in the layout")
        self.orient("auto")
        f = self.frame()
        self.assertEqual((f["x"], f["y"], f["w"], f["h"], f["transform"]), (0, 0, 1920, 1080, "none"))
        self.assertEqual(p.js("window.__mark"), "still the same page")

    # ---- the review T076's fix round

    def test_a_page_opened_in_a_forced_layout_says_so_before_any_resize(self):
        """A page opened while the file already forces a layout (served as data-orient, so no message
        changes it) gives the layout's name and the percentage at once, with no resize in it: the
        words are written when the script starts (review T076, F1: without that the note read only
        "of full size, to fit this window" until the window was resized)."""
        count = "(() => { window.__resized = 0; window.addEventListener('resize', () => { window.__resized += 1; }); })();"
        self.orient("portrait")
        page = self.edge.new_page(self.scene.url, before=(count,))      # 1920 x 1080 before it loads
        try:
            self.assertTrue(page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20))
            time.sleep(0.5)
            n = page.js(FRAME)["note"]
            self.assertIsNotNone(n, "the note is drawn")
            self.assertIn("Portrait layout", n["text"])
            self.assertIn("56 %", n["text"])
            self.assertEqual(page.js("window.__resized"), 0, "no resize wrote them")
        finally:
            self.edge.browser.call("Target.closeTarget", {"targetId": page.target_id})
            page.close()

    def test_a_change_of_the_setting_puts_the_open_panel_under_its_button_and_takes_the_toast(self):
        """The desk panel left open across a change of page.orientation is put under its button in
        the new layout, inside the frame, and a toast about a change made in the old layout goes
        (review T076, F3: the panel kept the old layout's place, 4 px off at the side monitor's sizes
        and 36 px at 700 x 900)."""
        p = self.page
        for w, h, before, after in ((1920, 1080, "auto", "portrait"), (700, 900, "auto", "landscape"),
                                    (1920, 1080, "portrait", "auto"), (1080, 1920, "landscape", "auto")):
            self.orient(before)
            self.at(w, h)
            self.refused_pick()
            self.orient(after)
            time.sleep(0.2)
            self.assertFalse(p.js("document.getElementById('panel').hidden"), "still open: %s -> %s" % (before, after))
            self.assertTrue(p.js("document.getElementById('toast').hidden"), "the toast went: %s -> %s" % (before, after))
            b, pn, f = self.btn_and_panel()
            k = f[2] / p.js("document.getElementById('stage').offsetWidth")
            where = "%dx%d %s -> %s" % (w, h, before, after)
            self.assertTrue(inside(pn, f, 1), "the panel is inside the frame: %s %s %s" % (where, pn, f))
            self.assertAlmostEqual(pn[1], b[1] + b[3] + 6 * k, delta=1.5 * max(k, 1), msg="under its button: " + where)
            self.assertAlmostEqual(pn[0] + pn[2], b[0] + b[2], delta=1.5 * max(k, 1), msg="its right edge is the button's: " + where)
            p.click("#sw-more")
            self.assertTrue(p.wait("document.getElementById('panel').hidden", 5))
            time.sleep(SETTLE)

    def test_the_frame_s_edge_is_one_full_pixel_at_any_scale(self):
        """Along the whole of each edge of a frame drawn smaller or larger that lies inside the
        window, every row (or column) has one whole pixel of --c-line-2 just outside the frame, with
        the ground beyond it: at 56 %, 37.5 %, 47 %, 68 %, drawn larger, with the terminal on, and in
        the very large window's zoom (review T076, F4: an outline of the frame was scaled with it:
        (15,20,27) on a ground of (7,10,15) at 56 %, next to invisible at 37 %. Its round 2: the
        frame's panes were painted over the line wherever its pixel was also the frame's last one:
        no full line pixel on 1099 of the 1999 rows of the right edge at 3840 x 2000 and 496 of 900
        at 1600 x 900 with the terminal on, 158 of 900 with it off; this test looked at one row in
        the view, where the frame was clear, and passed). The frame's own last pixel is not checked row by row: where a
        pane's line-colored border or head meets the edge it is the line's color too (the
        terminal's, 16 rows at 1920 x 1080); off the line on most of the edge, the line is not two
        pixels thick."""
        p = self.page
        line = rgb_of(p.js("(() => { const d = document.createElement('div'); d.style.setProperty('color', 'var(--c-line-2)');"
                           " document.body.append(d); const c = getComputedStyle(d).color; d.remove(); return c; })()"))
        off = lambda px: max(abs(a - b) for a, b in zip(px, line))

        def spans(points):
            out = []
            for q in points:
                if out and q == out[-1][1] + 1:
                    out[-1][1] = q
                else:
                    out.append([q, q])
            return ", ".join("%d-%d" % (a, b) if a != b else "%d" % a for a, b in out[:8]) + (" ..." if len(out) > 8 else "")

        for word, w, h, term in (("portrait", 1920, 1080, "off"), ("portrait", 1280, 720, "off"), ("portrait", 1600, 900, "off"),
                                 ("portrait", 2560, 1300, "off"), ("landscape", 1080, 1920, "off"), ("landscape", 2160, 3840, "off"),
                                 ("portrait", 1600, 900, "on"), ("portrait", 3840, 2000, "on"),
                                 # T076 round 3: the one landscape shape whose bottom edge was half under
                                 # the frame without the landscape rule's z-index (0 / 100 / 0).
                                 ("landscape", 3000, 3300, "on")):
            self.orient(word)
            self.at(w, h, term=term)
            f = self.frame()
            where = "%s %dx%d, terminal %s" % (word, w, h, term)
            if w >= 3000:
                self.assertGreater(f["zoom"], 1, "the very large window's zoom is on: " + where)
            shot = Path(self.scene.inst.dir) / "edge.png"
            p.screenshot(shot)
            pw, ph, px = png_pixels(shot.read_bytes())
            at = lambda x, y: tuple(px[(y * pw + x) * 4:(y * pw + x) * 4 + 3])
            sides = []                                   # the sides whose line is inside the window
            if f["x"] >= 1 and f["x"] + f["w"] + 1 <= pw:
                rows = range(max(0, math.ceil(f["y"])), min(ph, math.floor(f["y"] + f["h"])))
                sides += [("left", f["x"], rows, lambda i, q: at(i, q)), ("right", f["x"] + f["w"], rows, lambda i, q: at(i, q))]
            if f["y"] >= 1 and f["y"] + f["h"] + 1 <= ph:
                cols = range(max(0, math.ceil(f["x"])), min(pw, math.floor(f["x"] + f["w"])))
                sides += [("top", f["y"], cols, lambda i, q: at(q, i)), ("bottom", f["y"] + f["h"], cols, lambda i, q: at(q, i))]
            self.assertEqual(len(sides), 2, "a frame drawn smaller has two edges inside the window: %s %s" % (where, f))
            for side, edge, points, get in sides:
                outward = -1 if side in ("left", "top") else 1
                across = range(int(edge) - 3, int(edge) + 4)
                count = {i: sum(1 for q in points if off(get(i, q)) <= 3) for i in across}
                i = max(across, key=lambda k: count[k])  # the line's own column (row)
                self.assertLessEqual(abs(i + 0.5 - (edge + 0.5 * outward)), 1.0,
                                     "the line just outside the %s edge (%s), %s: %s" % (side, edge, where, count))
                missing = [q for q in points if off(get(i, q)) > 3]
                self.assertEqual(missing, [], "the %s edge has no full line pixel at %d of %d points (%s), %s"
                                 % (side, len(missing), len(points), spans(missing), where))
                spilt = [q for q in points if off(get(i + outward, q)) <= 12]
                self.assertEqual(spilt, [], "the ground beyond the %s edge's line, %s: the line at %s" % (side, where, spans(spilt)))
                inner = sum(1 for q in points if off(get(i - outward, q)) <= 12)
                self.assertLess(inner, len(points) / 2, "a line one pixel thick at the %s edge, %s" % (side, where))

    def nudge(self):
        """A new message, through a quick timer added and removed."""
        n = self.page.js("window.__n || 0")
        a = self.page.js("window.scdash.post('/api/timers/add', {label: 'Redraw', minutes: 30})")
        self.page.js("window.scdash.post('/api/timers/remove', %s)" % json.dumps({"id": a["timer"]["id"]}))
        self.assertTrue(self.page.wait("(window.__n || 0) > %d" % n, 10), "a message came")
        time.sleep(0.3)

    def test_a_word_the_page_does_not_know_changes_nothing(self):
        """service.page.orientation is taken only when it is one of the three words: anything else in
        a message (the service never sends one) leaves the layout as it is (review T076, nit j6)."""
        p = self.page
        self.orient("portrait")
        self.at(1920, 1080)
        for bad in ('"sideways"', '"Landscape"', '"auto "', '""', "null", "3", '["landscape"]', '{"orientation": "landscape"}'):
            p.js("window.__edit = (m) => { window.__n = (window.__n || 0) + 1; m.service.page = { orientation: %s }; return m; }" % bad)
            self.nudge()
            self.assertEqual(p.js("document.documentElement.dataset.orient"), "portrait", bad)
            self.assertIn("56 %", self.frame()["note"]["text"])
        p.js("window.__edit = (m) => { window.__n = (window.__n || 0) + 1; m.service.page = { orientation: 'landscape' }; return m; }")
        self.nudge()
        self.assertEqual(p.js("document.documentElement.dataset.orient"), "landscape", "a word it knows is taken")
        p.js("window.__edit = null")

    LENGTHS = r"""
    (() => {
      const q = (s) => document.querySelector(s), cs = (e) => getComputedStyle(e), term = q('#terminal');
      const strip = q('.strip'), panel = q('#panel');
      const tops = new Set([...strip.children].filter((e) => e.getClientRects().length).map((e) => Math.round(e.offsetTop)));
      return { term_w: term.offsetWidth, term_h: term.offsetHeight, pad: cs(q('#app')).getPropertyValue('--pad').trim(),
               strip_rows: tops.size, feed: [...document.querySelectorAll('#feed-list .ev')].filter((e) => cs(e).display !== 'none').length,
               term_left: cs(term).borderLeftWidth, term_top: cs(term).borderTopWidth,
               panel_w: panel.offsetWidth, panel_room: parseFloat(cs(panel).maxHeight) + parseFloat(cs(panel).getPropertyValue('--top')) + 8,
               frame: [q('#stage').offsetWidth, q('#stage').offsetHeight] };
    })()
    """

    def test_the_page_s_own_breakpoints_and_lengths(self):
        """The page's layout at a few window sizes, read in the frame's own lengths, pinned to what it
        was before S2 (the proofs' old page): the terminal's column (780 of 1920, 41 % of a narrower
        frame) and band (a quarter of the frame's height since T108, 2026-11-30: 480 of 1920; it was
        720, 37.5 %), the portrait padding, the strip's rows, the feed's lines, which side of
        the terminal has its border, and the desk panel's room, which is the frame's height. Under a
        forced layout the frame's size decides, not the window's (review T076, F7: six changes made
        together passed the whole suite)."""
        p = self.page
        self.pick("mining")                                # an activity view: 3 lines in landscape, 6 in portrait
        landscape = {"term_left": "1px", "term_top": "0px", "pad": "40px"}
        portrait = {"term_left": "0px", "term_top": "1px", "pad": "36px", "term_h": 480}
        cases = (("auto", 1920, 1080, dict(landscape, term_w=780, strip_rows=1, feed=3, panel_w=620, panel_room=1080)),
                 ("auto", 1280, 720, dict(landscape, term_w=525, strip_rows=2, feed=3, panel_w=620, panel_room=720)),
                 ("auto", 900, 700, dict(landscape, term_w=369, strip_rows=3, feed=3, panel_w=620, panel_room=700)),
                 ("auto", 1080, 1920, dict(portrait, strip_rows=2, feed=6, panel_w=620, panel_room=1920)),
                 ("auto", 1080, 1300, dict(portrait, term_h=325, strip_rows=2, feed=3, panel_w=620, panel_room=1300)),
                 ("portrait", 1920, 1080, dict(portrait, strip_rows=2, feed=6, panel_w=620, panel_room=1920)),
                 ("landscape", 1080, 1920, dict(landscape, term_w=780, strip_rows=1, feed=3, panel_w=620, panel_room=1080)))
        seen = []
        for word, w, h, want in cases:
            self.orient(word)
            self.at(w, h)
            p.click("#sw-more")
            self.assertTrue(p.wait("!document.getElementById('panel').hidden", 5))
            time.sleep(0.2)
            got = p.js(self.LENGTHS)
            p.click("#sw-more")
            self.assertTrue(p.wait("document.getElementById('panel').hidden", 5))
            time.sleep(SETTLE)
            seen.append((word, w, h, {k: got[k] for k in want}, got["frame"]))
        self.post_live()
        self.assertEqual([s[:4] for s in seen], [(word, w, h, want) for word, w, h, want in cases], seen)

    def test_in_a_tiny_window_the_note_stays_inside_it_and_nothing_scrolls(self):
        """With no room beside or below the frame for the note (400 x 300, 300 x 400) the note wraps,
        then is cut, inside the window, so the page has nothing to scroll by (review T076, nits: it went
        8 px past the window, and a focus could move the page by that)."""
        p = self.page
        for word, w, h in (("portrait", 400, 300), ("landscape", 300, 400), ("portrait", 600, 599), ("landscape", 820, 1000)):
            self.orient(word)
            self.at(w, h)
            n = self.frame()["note"]
            self.assertIsNotNone(n, (word, w, h))
            self.assertTrue(inside((n["x"], n["y"], n["w"], n["h"]), (0, 0, w, h)), "the note is in the window: %s %dx%d %s" % (word, w, h, n))
            moved = p.js("(() => { const out = []; for (const e of [document.scrollingElement, document.body]) {"
                         " e.scrollLeft = 500; e.scrollTop = 500; out.push([e.scrollLeft, e.scrollTop]); e.scrollLeft = 0; e.scrollTop = 0; }"
                         " return out; })()")
            self.assertEqual(moved, [[0, 0], [0, 0]], "nothing to scroll: %s %dx%d" % (word, w, h))


class _Recorder:
    """A page that records the scripts it is given and says yes to every wait."""

    def __init__(self):
        self.scripts = []

    def js(self, script, timeout=None):
        self.scripts.append(script)

    def wait(self, script, seconds=None):
        return True

    def call(self, method, params=None, timeout=None):
        return {}


class LightLookHarness(unittest.TestCase):
    """The three things that make `LightLookInTheBrowser`'s pixel test hold from one paint to the
    next, with no browser: the comparison lets a channel move by `PIXEL_NOISE` (1 of 255, the
    hatching's raster) and no further; the test's own alerts carry one time in both looks
    (`ALERT_T_MS`), so a minute that ends between the dark and the light shot changes nothing
    (`show_alert` and `stage()` themselves are run, on a page that records their scripts); and a
    pair is compared only when both shots were taken under the same strip text, else taken again
    (`RETAKES`; the test method itself is run, with its `capture` scripted), while a difference
    under one strip text still fails."""

    @staticmethod
    def pixels(w, h, rgba=(0x2E, 0x12, 0x12, 255)):
        return [w, h, bytearray(bytes(rgba) * (w * h))]

    def test_a_lattice_off_by_one_is_the_same_and_two_is_not(self):
        a = self.pixels(4, 4)
        b = self.pixels(4, 4)
        for i in range(0, 16, 2):                      # every other pixel: #2E1212 painted as #2F1313
            b[2][i * 4] += 1
            b[2][i * 4 + 1] += 1
        self.assertEqual(differing(a, b), 8, "the lattice is there")
        self.assertEqual(differing(a, b, PIXEL_NOISE), 0, "a raster's 1 of 255 is the same pixel")
        c = self.pixels(4, 4)
        c[2][5 * 4 + 2] += 2                           # one channel of one pixel moved by 2
        self.assertEqual(differing(a, c, PIXEL_NOISE), 1, "2 of 255 counts")
        d = self.pixels(4, 4)
        d[2][0:4] = bytes((0x5E, 0x42, 0x42, 255))     # a look difference: tens of units
        self.assertEqual(differing(a, d, PIXEL_NOISE), 1)

    def scripts_at(self, clock, run):
        """The alert scripts `run(fake self)` gives the page with the clock reading `clock`."""
        from types import SimpleNamespace
        page = _Recorder()
        me = SimpleNamespace(page=page, redraw=lambda: None, pick=lambda view: None, assertTrue=self.assertTrue)
        with mock.patch.object(time, "time", return_value=clock):
            run(me)
        scripts = [s for s in page.scripts if "p.board.alerts" in s]
        self.assertEqual(len(scripts), 1, page.scripts)
        return scripts[0]

    def test_the_tests_own_alerts_carry_one_time_across_a_minute(self):
        """A dark shot just before a minute ends and a light one just after: the same alerts,
        to the byte, each with `ALERT_T_MS` (T050: the amber alert's time line differed)."""
        edge = (time.time() // 60 + 1) * 60
        for name, run in (("show_alert", lambda me: LightLookInTheBrowser.show_alert(me, "warn")),
                          ("stage", lambda me: LightLookInTheBrowser.stage(me, "now", "alerts"))):
            before, after = self.scripts_at(edge - 0.5, run), self.scripts_at(edge + 0.5, run)
            self.assertEqual(before, after, "%s: the alerts changed with the clock" % name)
            times = re.findall(r'"t_ms": (\d+)', before)
            self.assertTrue(times, name)
            self.assertEqual(set(times), {str(ALERT_T_MS)}, name)

    @staticmethod
    def shot(w, h, rgba=(0x2E, 0x12, 0x12, 255)):
        return (w, h, bytes(rgba) * (w * h), b"")

    def pixel_test(self, script):
        """`LightLookInTheBrowser`'s pixel test run with `capture` replaced: `script(word, sel, n)`
        gives the n-th shot of `sel` in the look `word` and the strip text around it. Returns how
        many shots each (look, selector, extra) took, also kept as `self.counts` (with what went to
        stderr as `self.err`) for a test that expects a failure; the shots kept go to a folder
        removed after."""
        import contextlib
        import io
        from types import SimpleNamespace
        counts, err = {}, io.StringIO()
        self.counts, self.err = counts, err

        def capture(word, view, extra, sel):
            key = (word, sel, extra)
            counts[key] = counts.get(key, 0) + 1
            return script(word, sel, counts[key])

        me = SimpleNamespace(appearance=lambda word: None, capture=capture, assertGreater=self.assertGreater,
                             fail=self.fail)
        where = tempfile.TemporaryDirectory()
        self.addCleanup(where.cleanup)
        with mock.patch.object(tempfile, "mkdtemp", return_value=where.name), contextlib.redirect_stderr(err):
            LightLookInTheBrowser.test_a_signal_surface_is_the_same_in_both_looks_to_the_pixel(me)
        return counts

    def ground(self, word):
        """The page's own ground, which must differ between the looks."""
        return self.shot(40, 30, (0x10, 0x14, 0x24, 255) if word == "dark" else (0xF0, 0xF2, 0xF8, 255))

    def test_a_pair_the_strip_moved_between_is_taken_again(self):
        """The joystick cell shot at 5:19 in the dark look and at 5:20 in the light one (one pixel
        wider, as seen); the view with the strip changing during its dark shot; the toast with the
        strip changing during every shot of its first two pairs, each pair unlike (so a pair shot
        while the strip changed, if compared, fails even after the one retake a difference gets).
        Each pair is taken again until the strip holds, and the retakes match."""
        def script(word, sel, n):
            if sel == ".si--loc":
                return self.ground(word), "5:19 AM"
            if n == 1 and sel == "#b-sticks":
                return (self.shot(146, 81), "5:19 AM") if word == "dark" else (self.shot(147, 81), "5:20 AM")
            if n == 1 and sel == "#view" and word == "dark":
                return self.shot(4, 4, (0, 0, 0, 255)), None
            if n <= 2 and sel == "#toast":
                return (self.shot(5, 5) if word == "dark" else self.shot(4, 4)), None
            return self.shot(4, 4), "5:20 AM"
        counts = self.pixel_test(script)
        for sel, times in (("#b-sticks", 2), ("#view", 2), ("#toast", 3)):
            extra = "toast" if sel == "#toast" else None
            self.assertEqual((counts[("dark", sel, extra)], counts[("light", sel, extra)]), (times, times), sel)
        self.assertEqual(self.err.getvalue(), "", "no pair differed once the strip held")
        self.assertEqual(counts[("dark", ".feed", None)], 1, "a pair under one strip text is not taken again")

    def test_a_difference_under_one_strip_text_still_fails(self):
        def script(word, sel, n):
            if sel == ".si--loc":
                return self.ground(word), "5:19 AM"
            if sel == "#b-sticks" and word == "light":
                return self.shot(4, 4, (0x30, 0x12, 0x12, 255)), "5:19 AM"
            return self.shot(4, 4), "5:19 AM"
        with self.assertRaisesRegex(AssertionError, r"#b-sticks \(None\) differs on 16 pixels between the looks in"
                                                    r" every one of 4 pairs"):
            self.pixel_test(script)
        self.assertEqual((self.counts[("dark", "#b-sticks", None)], self.counts[("light", "#b-sticks", None)]),
                         (DIFF_PAIRS + 1, DIFF_PAIRS + 1), "every pair taken, both looks")
        self.assertEqual(self.err.getvalue().count("#b-sticks (None) differed on 16 pixels"), DIFF_PAIRS + 1,
                         "every difference is said")

    def test_two_states_swapped_pass_by_a_cross_match(self):
        """The feed icon's two states, A and B: dark A with light B, then dark B with light A (as
        seen). No pair matches, but a dark shot matches a light one: two pairs, and a pass."""
        a_state, b_state = (0x7D, 0x83, 0x93, 255), (0x73, 0x78, 0x86, 255)

        def script(word, sel, n):
            if sel == ".si--loc":
                return self.ground(word), "5:19 AM"
            if sel == ".feed":
                first = (word == "dark") == (n % 2 == 1)
                return self.shot(4, 4, a_state if first else b_state), "5:19 AM"
            return self.shot(4, 4), "5:19 AM"
        counts = self.pixel_test(script)
        self.assertEqual((counts[("dark", ".feed", None)], counts[("light", ".feed", None)]), (2, 2))

    def test_a_difference_for_two_pairs_passes_on_the_third(self):
        def script(word, sel, n):
            if sel == ".si--loc":
                return self.ground(word), "5:19 AM"
            if sel == ".feed" and word == "light" and n <= 2:
                return self.shot(4, 4, (0x73, 0x78, 0x86, 255)), "5:19 AM"
            return self.shot(4, 4), "5:19 AM"
        counts = self.pixel_test(script)
        self.assertEqual((counts[("dark", ".feed", None)], counts[("light", ".feed", None)]), (3, 3))
        self.assertEqual(self.err.getvalue().count(".feed (None) differed"), 2)

    def test_a_difference_once_is_taken_again_and_passes(self):
        """The light shot of the feed differs once (a repaint's edge), the retake matches."""
        def script(word, sel, n):
            if sel == ".si--loc":
                return self.ground(word), "5:19 AM"
            if sel == ".feed" and word == "light" and n == 1:
                return self.shot(4, 4, (0x73, 0x78, 0x86, 255)), "5:19 AM"
            return self.shot(4, 4), "5:19 AM"
        counts = self.pixel_test(script)
        self.assertEqual((counts[("dark", ".feed", None)], counts[("light", ".feed", None)]), (2, 2))
        self.assertEqual(counts[("dark", "#view", None)], 1, "a pair that matches is not taken again")
        self.assertIn(".feed (None) differed on 16 pixels", self.err.getvalue())

    def test_capture_says_when_the_strip_changed_during_its_shot(self):
        """`capture` itself, on a page whose strip reads "5:19 AM" until the shot and "5:20 AM"
        from the shot on (a minute ending during it), and on one that holds still."""
        from types import SimpleNamespace
        for during, want in (("5:20 AM", None), ("5:19 AM", "5:19 AM")):
            strip = {"text": "5:19 AM"}
            page = _Recorder()
            page.js = lambda script, timeout=None: strip["text"] if script == STRIP_TEXT else None

            def shot(sel):
                strip["text"] = during
                return "the shot"
            noop = lambda *a, **k: None                 # noqa: E731
            me = SimpleNamespace(page=page, pick=noop, post=noop, show_alert=noop, show_toast=noop,
                                 hide_toast_and_panel=noop, shot=shot, assertTrue=self.assertTrue)
            for view, extra in (("now", None), ("preflight", None), ("now", "toast"), ("now", "warn")):
                strip["text"] = "5:19 AM"
                self.assertEqual(LightLookInTheBrowser.capture(me, "dark", view, extra, "#b-sticks"),
                                 ("the shot", want), (during, view, extra))

    def test_a_strip_that_never_holds_still_fails(self):
        def script(word, sel, n):
            return self.shot(4, 4), "%s %d" % (word, n)
        with self.assertRaisesRegex(AssertionError, r"#view \(None\): the strip changed between the shots of every pair"):
            self.pixel_test(script)


PORT_TEXT ="9333\n/devtools/browser/0b7c1d2e-3f40-4a5b-8c6d-7e8f90a1b2c3"


class EdgeHarness(unittest.TestCase):
    """`Edge` with a real, idle Python process standing in for the browser (Popen replaced in
    this module's view of subprocess) and the protocol client replaced: the wait reads through a
    port file Edge holds while writing it, and a launch that fails after Popen leaves no process
    and no profile folder behind (the review, T034: a PermissionError there left a headless Edge
    running)."""

    def setUp(self):
        self.procs, self.profs, self.urls, self.args, self.seeded = [], [], [], [], []
        self.write = None                              # writes the port file at the launch, or not
        real = subprocess.Popen
        # The guard of tools/headless.py (R14, T350): a fake account read (count 0), a state folder of
        # the test's own and no canary hold; the real account and state folder are never read.
        g = tempfile.TemporaryDirectory(prefix="scdash-guard-")
        self.addCleanup(g.cleanup)
        self.reads = []
        for p in (mock.patch.dict(os.environ, {headless.STATE_ENV: g.name}),
                  mock.patch.object(headless, "ACCOUNT_READER",
                                    lambda: self.reads.append(1) or {"bad": 0, "locked": False, "age_s": 1000}),
                  mock.patch.object(headless, "CANARY_S", 0.0)):
            p.start()
            self.addCleanup(p.stop)

        def popen(args, **kw):
            self.args.append(list(args))
            prof = Path(next(a for a in args if a.startswith("--user-data-dir=")).split("=", 1)[1])
            self.profs.append(prof)
            self.seeded.append(headless.seed_ok(prof)[0])
            if self.write:
                (prof / "DevToolsActivePort").write_text(self.write, encoding="ascii")
            p = real([sys.executable, "-c", "import time; time.sleep(120)"], **kw)
            self.procs.append(p)
            return p

        test = self

        class FakeTarget:
            def __init__(self, url):
                test.urls.append(url)
                if test.refuse:
                    raise ConnectionRefusedError("the protocol does not answer")

            def call(self, method, params=None, timeout=None):
                if method == "Browser.close":
                    test.procs[-1].kill()              # as Edge ends itself on Browser.close

        self.refuse = False
        self.real_target = Target                      # before it is replaced below
        for p in (mock.patch.object(subprocess, "Popen", popen),
                  mock.patch.object(sys.modules[__name__], "Target", FakeTarget)):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.leave_nothing)

    def leave_nothing(self):
        for p in self.procs:                           # only the stand-ins this test started
            if p.poll() is None:
                p.kill()
                p.wait(10)
        for prof in self.profs:
            H.remove_tree(prof)

    def assertNothingLeft(self):
        self.assertEqual(len(self.procs), 1)
        self.assertIsNotNone(self.procs[0].poll(), "the stand-in Edge was ended")
        self.assertFalse(self.profs[0].exists(), "its profile folder was removed")

    def test_a_port_file_held_while_edge_writes_it_is_waited_for(self):
        self.write = PORT_TEXT
        refused = []
        real_read = Path.read_text

        def read_text(path, *a, **kw):
            if path.name == "DevToolsActivePort" and len(refused) < 2:
                refused.append(path)
                raise PermissionError(13, "The process cannot access the file because it is being used")
            return real_read(path, *a, **kw)

        with mock.patch.object(Path, "read_text", read_text):
            edge = Edge("msedge.exe")
        self.assertEqual(len(refused), 2, "read while held, twice, then whole")
        self.assertEqual(edge.port, 9333)
        self.assertEqual(self.urls, ["ws://127.0.0.1:9333/devtools/browser/0b7c1d2e-3f40-4a5b-8c6d-7e8f90a1b2c3"])
        edge.close()
        self.assertNothingLeft()

    @unittest.skipUnless(os.name == "nt", "the lockfile is delete-on-close on Windows only")
    def test_a_browser_left_running_on_the_profile_fails_the_test_and_keeps_its_folder(self):
        # T475: under __COMPAT_LAYER Edge relaunched itself: the process started ended and its child, the
        # browser, kept the profile's lockfile open. Here the lockfile stays after the stand-in is killed.
        self.write = PORT_TEXT
        edge = Edge("msedge.exe")
        (self.profs[0] / "lockfile").write_bytes(b"")
        reads = len(self.reads)
        with mock.patch.object(Edge, "LOCK_GONE", 0.3, create=True), self.assertRaises(RuntimeError) as cm:
            edge._end()
        self.assertIn(str(self.profs[0]), str(cm.exception))
        self.assertIsNotNone(self.procs[0].poll(), "the process started was ended")
        self.assertTrue(self.profs[0].exists(), "the folder is left to the browser still on it")
        self.assertGreater(len(self.reads), reads, "the account was read once more all the same")

    def test_a_launch_that_writes_no_port_file_leaves_nothing_behind(self):
        with mock.patch.object(Edge, "PORT_WAIT", 0.5):
            with self.assertRaises(RuntimeError) as cm:
                Edge("msedge.exe")
        self.assertIn("DevToolsActivePort", str(cm.exception))
        self.assertNothingLeft()

    def test_a_protocol_that_does_not_answer_leaves_nothing_behind(self):
        self.write, self.refuse = PORT_TEXT, True
        with self.assertRaises(ConnectionRefusedError):
            Edge("msedge.exe")
        self.assertNothingLeft()

    def test_a_port_file_that_is_not_whole_is_not_read_yet(self):
        with lib.TempDir() as d:
            f = d / "DevToolsActivePort"
            self.assertIsNone(devtools_port(f), "not there")
            for text in ("", "9333", "9333\n", "9333\n/devtools/browser/0b7c1d2e-3f40", "x\n" + PORT_TEXT.split("\n")[1]):
                f.write_text(text, encoding="ascii")
                self.assertIsNone(devtools_port(f), repr(text))
            f.write_text(PORT_TEXT + "\n", encoding="ascii")
            self.assertEqual(devtools_port(f), (9333, PORT_TEXT.split("\n")[1]))

    def test_pump_ends_at_its_time_under_a_flood(self):
        """A page asking for a sheet in a loop floods the protocol with events; pump(0.2) must
        still return after about 0.2 s (it read until the first quiet gap, and the review's
        mutation run hung there for good, T039). The stand-in floods for 3 s, then goes quiet."""
        class Flood:
            def __init__(self):
                self.end = time.monotonic() + 3.0
                self.s = self

            def settimeout(self, t):
                pass

            def recv(self):
                if time.monotonic() >= self.end:
                    raise socket.timeout()
                return '{"method": "Network.requestWillBeSent"}'

        t = self.real_target.__new__(self.real_target)
        t.ws, t.events = Flood(), []
        t0 = time.monotonic()
        t.pump(0.2)
        self.assertLess(time.monotonic() - t0, 1.0)
        self.assertTrue(t.events, "what came in that time is kept")

    def switches(self, name):
        """Every `name=` switch on the one command line the stand-in was started with."""
        self.assertEqual(len(self.args), 1)
        return [a for a in self.args[0] if a.startswith(name + "=")]

    def test_every_test_edge_keeps_its_tabs_out_of_alt_tab(self):
        """T114: the feature that registers Edge's tabs with Windows' tab manager (the Alt+Tab list)
        is switched off on the command line, so a killed Edge leaves no dead entry there."""
        self.write = PORT_TEXT
        edge = Edge("msedge.exe")
        edge.close()
        self.assertEqual(self.switches("--disable-features"), ["--disable-features=msWindowTabManagerPublic"])
        self.assertEqual(self.args[0][-1], "about:blank")
        self.assertNothingLeft()
        # Started through tools/headless.py (T350): its command line, a seeded profile, the guard read.
        self.assertEqual(Edge.NO_SHELL_TABS, headless.ALWAYS_OFF[0])
        self.assertEqual(self.args[0], Edge.command("msedge.exe", self.profs[0]))
        self.assertIn("--disable-gpu", self.args[0])
        self.assertEqual(self.seeded, [True] if headless._WINDOWS else self.seeded)
        self.assertTrue(self.profs[0].name.startswith("scdash-edge-"))
        if headless._WINDOWS:
            self.assertGreaterEqual(len(self.reads), 3, "a read before the start, at the canary's end, in ended()")

    def test_a_guard_that_refuses_leaves_nothing_behind(self):
        """T034 with the helper: the guard refusing before the launch, or tripping in ended() after
        the browser is gone, leaves no process and no profile, and the error goes on."""
        if not headless._WINDOWS:
            self.skipTest("the guard exists only on Windows")
        self.write = PORT_TEXT
        made = []
        real_new = headless.new_profile
        with mock.patch.object(headless, "new_profile", lambda prefix: made.append(real_new(prefix)) or made[-1]), \
                mock.patch.object(headless, "ACCOUNT_READER", lambda: None):
            with self.assertRaises(headless.GuardUnavailable):
                Edge("msedge.exe")
        self.assertEqual(self.procs, [], "nothing was started")
        self.assertEqual(len(made), 1)
        self.assertFalse(made[0].exists(), "its profile folder was removed")
        edge = Edge("msedge.exe")
        with mock.patch.object(headless, "ACCOUNT_READER", lambda: {"bad": 1, "locked": False, "age_s": 1000}):
            with self.assertRaises(headless.GuardTripped):
                edge.close()
        self.assertNothingLeft()
        self.assertTrue((Path(os.environ[headless.STATE_ENV]) / "TRIPPED.json").exists(), "in the test's own folder")

    def test_a_disable_features_of_the_caller_is_merged_not_doubled(self):
        """Chromium keeps only the last copy of a switch: a second --disable-features from `extra`
        would turn the tab manager back on, so the caller's features join the one switch."""
        self.write = PORT_TEXT
        edge = Edge("msedge.exe", extra=("--mute-audio", "--disable-features=Foo,,Bar,msWindowTabManagerPublic"))
        edge.close()
        offs = self.switches("--disable-features")
        self.assertEqual(len(offs), 1, offs)
        self.assertEqual(offs[0].split("=", 1)[1].split(","), ["msWindowTabManagerPublic", "Foo", "Bar"])
        self.assertIn("--mute-audio", self.args[0], "the caller's other switches are kept")
        self.assertEqual(self.args[0][-1], "about:blank")
        self.assertNothingLeft()

    def test_edge_command_passes_the_merged_features(self):
        """Edge.command, the class's command line through tools/headless.py: one --disable-features with
        NO_SHELL_TABS first and the caller's names after it, the caller's other switches kept (T114, T350)."""
        cmd = Edge.command("msedge.exe", "P", extra=("--mute-audio", "--disable-features=Foo,,Bar,msWindowTabManagerPublic"))
        self.assertEqual([a for a in cmd if a.startswith("--disable-features=")],
                         ["--disable-features=msWindowTabManagerPublic,Foo,Bar"])
        self.assertIn("--mute-audio", cmd)
        self.assertEqual(cmd[:3], ["msedge.exe", "--headless=new", "--user-data-dir=P"])
        self.assertEqual(cmd[-1], "about:blank")

    def test_every_class_that_starts_an_edge_skips_without_one(self):
        """The repo is public: on a PC with no Edge the browser classes skip, never error."""
        import inspect
        starts = [c for c in globals().values() if isinstance(c, type) and issubclass(c, unittest.TestCase)
                  and c is not EdgeHarness and "Edge(find_edge()" in inspect.getsource(c)]
        self.assertGreaterEqual(len(starts), 5)
        for c in starts:
            self.assertIn('@unittest.skipUnless(find_edge() and sys.platform == "win32"',
                          inspect.getsource(c).split("\n", 1)[0], c.__name__)


@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class EdgeTabsStayOutOfAltTab(unittest.TestCase):
    """T114: a test Edge registers no tab with Windows' tab manager, the list Alt+Tab shows, so no
    way it ends, a kill included, can leave a dead entry there. Read from Edge's own verbose log of
    the files that register them (`browser_collection_observer`, `wtm_*`): with Edge.NO_SHELL_TABS
    off the log says so and nothing follows; without it the same log shows the tab manager made and
    the page's tab tracked under its title [seen, Edge 158, 2026-11-30]. Skipped when this Edge build
    writes none of those lines, since then the log cannot tell."""

    LOGGED = "WTM BrowserCollectionObserver::MaybeInitialize start"
    OFF = "msWindowTabManagerPublic is not enabled."
    ON = ("WTMInterfaceImpl ctr start", "StartTrackingTab start", "CreateWindowTabManager start")
    TITLE = "T114 tab probe"

    def test_a_test_edge_registers_no_tab_with_windows(self):
        d = Path(tempfile.mkdtemp(prefix="scdash-test-"))
        self.addCleanup(H.remove_tree, d)                # an Edge child may hold the log a moment longer
        log = d / "edge.log"
        edge = Edge(find_edge(), extra=("--enable-logging", "--v=0", "--vmodule=browser_collection_observer=5,wtm_*=5",
                                        "--log-file=%s" % log))
        try:
            page = edge.new_page("data:text/html,<title>%s</title>" % self.TITLE.replace(" ", "%20"))
            try:
                self.assertTrue(page.wait("document.title === %s" % json.dumps(self.TITLE)), "the page loaded")
                time.sleep(1.5)                          # Edge registers a tab 500 ms after it changes
            finally:
                edge.browser.call("Target.closeTarget", {"targetId": page.target_id})
                page.close()
        finally:
            edge.close()
            edge.browser.close()                         # the protocol's socket
        text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
        if self.LOGGED not in text:
            self.skipTest("this Edge build logs nothing of its tab manager (%d bytes of log), so whether it "
                          "registers tabs cannot be read here" % len(text))
        on = [line for line in self.ON if line in text]
        self.assertTrue(self.OFF in text and not on, "the test Edge's tab manager is on, so its tabs go to Windows' "
                        "Alt+Tab list: its log %s %r and shows %s" % ("has" if self.OFF in text else "lacks", self.OFF,
                                                                    on or "none of the tab manager's start lines"))


# ---------------------------------------------------------------- the settings pop-up (stage S3)

KEYS = {"Tab": 9, "Escape": 27, "Enter": 13, "ArrowRight": 39, "ArrowLeft": 37}
# The pop-up's state, read in one go.
SET_STATE = r"""
(() => {
  const d = document.getElementById("settings"), a = document.activeElement;
  const radios = (n) => [...d.querySelectorAll('input[name="' + n + '"]')].map((r) => [r.value, r.checked, r.disabled]);
  const line = (id) => { const e = document.getElementById(id); return e.hidden ? null : e.textContent; };
  return { open: d.open, focus: a ? a.id || a.tagName : null, inside: d.contains(a), w: d.offsetWidth,
           field: document.getElementById("set-base").value, invalid: document.getElementById("set-base").getAttribute("aria-invalid"),
           fieldOff: document.getElementById("set-base").disabled, applyOff: document.getElementById("set-apply").disabled,
           app: radios("appearance"), lay: radios("orientation"),
           busy: [...d.querySelectorAll("[aria-busy=true]")].map((e) => e.id || e.textContent.trim()),
           gone: line("set-gone"), base: line("set-base-msg"), appMsg: line("set-app-msg"), layErr: line("set-lay-err"),
           layMsg: line("set-lay-msg"), layHelp: document.getElementById("set-lay-help").textContent,
           appHelp: document.getElementById("set-app-help").textContent, made: document.getElementById("set-made-t").textContent,
           fixed: line("set-base-fixed"), expanded: document.getElementById("sw-gear").getAttribute("aria-expanded") };
})()
"""


@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class SettingsInTheBrowser(unittest.TestCase):
    """The gear and the settings pop-up (stage S3),
    on a real instance whose config.json the pop-up writes: opened by a real pointer
    click, a real modal (Tab stays inside, Escape and the dimmed page close it, the focus goes back),
    each of the three settings changed from it and found in the file and on the page, a refusal
    worded in it as text, a change on its way and one saved and not read back, a second page
    following, and the 18 px floor inside it. Every test leaves config.json as it found it."""

    BASE_CONF = {"terminal": {"enabled": True}}

    @classmethod
    def setUpClass(cls):
        from scdash import theme
        cls.theme = theme
        cls.scene = Scene("run_a.log", until="2026-11-27T00:03:10.000Z", plan=RUN_A_PLAN, terminal=True).start()
        cls.edge = None
        try:
            cls.edge = Edge(find_edge())
            cls.page = cls.edge.new_page(cls.scene.url, before=(FREEZE,))
            if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
                raise AssertionError("the page drew nothing")
        except Exception:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            if getattr(cls, "page", None):
                cls.page.close()
            if cls.edge:
                cls.edge.close()
        finally:
            cls.scene.stop()

    def tearDown(self):
        self.page.call("Fetch.disable")
        self.page.js("(() => { const d = document.getElementById('settings'); if (d.open) d.close(); })()")
        self.page.size(1920, 1080)
        self.write_conf(self.BASE_CONF)
        self.wait_settings(BLUE_DARK_AUTO)
        time.sleep(SETTLE)

    # helpers
    @property
    def conf_path(self):
        return self.scene.inst.data / "config.json"

    def conf(self):
        return json.loads(self.conf_path.read_text(encoding="utf-8"))

    def write_conf(self, obj):
        tmp = self.conf_path.with_name("config.json.edit")
        tmp.write_text(json.dumps(obj), encoding="utf-8")
        os.replace(tmp, self.conf_path)

    def wait_settings(self, want, timeout=15):
        """Until the last message says the service runs with `want` (base, appearance, orientation)."""
        def now():
            s = (H.state(self.scene.port) or {}).get("service") or {}
            return (s.get("theme", {}).get("base"), s.get("theme", {}).get("appearance"), s.get("page", {}).get("orientation"))
        ok = H.wait_until(lambda: now() == want, timeout)
        self.assertTrue(ok, "the service runs with %r, not %r" % (now(), want))
        self.assertTrue(self.page.wait("document.documentElement.dataset.orient === %s" % json.dumps(want[2]), 10))

    def state(self):
        return self.page.js(SET_STATE)

    def key(self, name, target=None, shift=False):
        for kind in ("rawKeyDown", "keyUp"):
            self.page.call("Input.dispatchKeyEvent", {"type": kind, "key": name, "code": name, "modifiers": 8 if shift else 0,
                                                      "windowsVirtualKeyCode": KEYS[name]})
            if kind == "rawKeyDown" and name == "Enter":
                self.page.call("Input.dispatchKeyEvent", {"type": "char", "text": "\r", "key": "Enter"})

    def click_done(self):
        """Done as a user reaches it: scrolled into view, then a real click. Since stage F3's sixth part,
        Frame rate capture (DECISIONS ST-14), the pop-up scrolls inside itself at 1920 x 1080 even with no
        notice, and Done sits below the fold (its center at y 1218 in a 1080 px window, T629's probe), so a
        click at its center reached nothing. In portrait it is in sight and the scroll moves nothing."""
        self.page.js("document.getElementById('set-done').scrollIntoView({block: 'nearest'})")
        self.page.click("#set-done")

    def mouse_at(self, x, y, kinds=("mouseMoved", "mousePressed", "mouseReleased")):
        for kind in kinds:
            self.page.call("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "button": "left",
                                                        "buttons": 1 if kind == "mousePressed" else 0, "clickCount": 1})

    def open_by_gear(self):
        self.page.click("#sw-gear")
        self.assertTrue(self.page.wait("document.getElementById('settings').open", 5), "the gear opened nothing")
        time.sleep(0.2)

    def accent(self):
        return self.page.js(PROBE % json.dumps(["--c-accent"]))["--c-accent"]

    def accent_of(self, base):
        return css_color(self.theme.derive(self.theme.parse_base(base))["tokens"]["--c-accent"])

    def type_base(self, text):
        self.page.click("#set-base")
        self.page.js("document.getElementById('set-base').select()")
        self.page.type_text(text)
        self.key("Enter")

    # the checks
    def test_the_gear_opens_a_real_modal(self):
        self.assertEqual(self.state()["expanded"], "false")
        self.open_by_gear()
        s = self.state()
        self.assertTrue(s["inside"], "the focus starts inside the pop-up: %s" % s["focus"])
        self.assertEqual(s["focus"], "set-h", "on its heading, so a stray key changes nothing")
        self.assertEqual(s["expanded"], "true")
        seen = []
        for _ in range(12):
            self.key("Tab")
            s = self.state()
            self.assertTrue(s["inside"], "Tab left the pop-up for %s" % s["focus"])
            seen.append(s["focus"])
        self.assertEqual(seen[:2], ["set-x", "set-base"], "Close first, then the color field")
        self.key("Escape")
        self.assertTrue(self.page.wait("!document.getElementById('settings').open", 3), "Escape did not close it")
        self.page.wait("document.getElementById('sw-gear').getAttribute('aria-expanded') === 'false'", 2)   # the close event's task
        s = self.state()
        self.assertEqual((s["focus"], s["expanded"]), ("sw-gear", "false"), "the focus is back on the gear")
        self.open_by_gear()
        self.mouse_at(30, 30)                                       # the dimmed page, around the pop-up
        self.assertTrue(self.page.wait("!document.getElementById('settings').open", 3), "a click on the dimmed page")
        self.open_by_gear()
        self.click_done()
        self.assertFalse(self.state()["open"])
        self.open_by_gear()
        self.page.click("#set-x")
        self.assertFalse(self.state()["open"])

    def test_the_desk_panel_closes_and_the_page_behind_is_inert(self):
        self.page.click("#sw-more")
        self.assertTrue(self.page.wait("!document.getElementById('panel').hidden", 3))
        # from the keyboard (a pointer press outside the panel would close it anyway)
        self.page.js("document.getElementById('sw-gear').focus()")
        self.key("Enter")
        self.assertTrue(self.page.wait("document.getElementById('settings').open", 5), "Enter on the gear opened nothing")
        self.assertTrue(self.page.js("document.getElementById('panel').hidden"), "opening it closes the desk panel")
        self.assertEqual(self.page.js("document.getElementById('sw-more').getAttribute('aria-expanded')"), "false")
        self.mouse_at(*self.page.center("#sw-rig"))                 # under the dimmed page: closes it, picks nothing
        time.sleep(SETTLE)
        self.assertEqual(H.state(self.scene.port)["board"]["view"]["name"] != "reference", True)

    def test_a_new_base_typed_and_enter(self):
        self.open_by_gear()
        before = self.accent()
        self.assertEqual(before, self.accent_of("0,0,255"))
        self.type_base("rgb(0, 255, 0)")
        self.assertTrue(self.page.wait("getComputedStyle(document.querySelector('.set__chip')).backgroundColor === %s"
                                       % json.dumps(self.accent_of("0,255,0")), 10), self.state())
        self.assertEqual(self.accent(), self.accent_of("0,255,0"), "the page's accent")
        s = self.state()
        self.assertTrue(s["open"], "the pop-up stays open")
        self.assertEqual(s["field"], "0,255,0", "the field shows the base in use, canonical")
        self.assertIsNone(s["base"])
        self.assertEqual(self.conf(), {"terminal": {"enabled": True}, "theme": {"base": "0,255,0"}}, "the file holds it")
        self.assertTrue(s["applyOff"], "Apply is disabled while the field holds the color in use")

    def test_a_color_that_is_not_one(self):
        self.open_by_gear()
        before = self.accent()
        self.type_base("0,300,0")
        self.assertTrue(self.page.wait("!document.getElementById('set-base-msg').hidden", 10), self.state())
        s = self.state()
        self.assertEqual(s["base"], "Not taken: three whole numbers from 0 to 255, like 0,0,255. The color is unchanged.")
        self.assertEqual(s["invalid"], "true")
        self.assertTrue(self.page.js("document.getElementById('set-sw').classList.contains('set__sw--none')"), "hatched")
        self.assertEqual(self.accent(), before)
        self.assertEqual(self.conf(), self.BASE_CONF, "the file unchanged")
        self.assertEqual(s["busy"], [], "the controls are free again")

    def test_light_and_portrait_from_the_pop_up(self):
        self.open_by_gear()
        light = css_color(self.theme.derive(self.theme.parse_base("0,0,255"), self.theme.LIGHT)["tokens"]["--c-bg"])
        self.page.click('label.seg__b:has(input[value="light"])')
        self.assertTrue(self.page.wait("getComputedStyle(document.body).backgroundColor === %s" % json.dumps(light), 10),
                        self.state())
        self.page.click('label.seg__b:has(input[value="portrait"])')
        self.assertTrue(self.page.wait("document.documentElement.dataset.orient === 'portrait'", 10), self.state())
        time.sleep(0.5)
        fr = self.page.js(FRAME)
        self.assertEqual((fr["lw"], fr["lh"]), (1080, 1920), "the frame's layout size")
        self.assertIsNotNone(fr["note"], "the note is drawn")
        s = self.state()
        self.assertEqual(s["w"], 680, "the pop-up's own size does not follow the frame")
        self.assertTrue(s["open"])
        self.assertEqual(s["layMsg"], "This window is landscape (1920 x 1080): the portrait layout is drawn at 56 % "
                                      "to fit it, so its text is smaller than usual.")
        self.assertEqual(s["layHelp"], "Follow the window draws the layout that fits this window at full size.")
        self.assertIn("56 %", fr["note"]["text"], "the same percentage as the note's")
        self.assertEqual(self.conf(), {"terminal": {"enabled": True}, "theme": {"appearance": "light"},
                                       "page": {"orientation": "portrait"}})
        self.assertEqual([r for r in s["app"] if r[1]], [["light", True, False]])
        self.assertEqual([r for r in s["lay"] if r[1]], [["portrait", True, False]])

    def test_the_note_s_button_opens_it(self):
        self.write_conf(dict(self.BASE_CONF, page={"orientation": "portrait"}))
        self.wait_settings(("0,0,255", "dark", "portrait"))
        time.sleep(0.5)
        self.page.click("#fitnote-set")
        self.assertTrue(self.page.wait("document.getElementById('settings').open", 5), "the note's button opened nothing")
        self.assertEqual(self.state()["expanded"], "true")
        self.key("Escape")
        self.assertTrue(self.page.wait("document.activeElement.id === 'fitnote-set'", 3), "the focus back on the button")

    def test_a_press_in_the_field_let_go_outside_is_a_selection(self):
        self.open_by_gear()
        x, y = self.page.center("#set-base")
        self.mouse_at(x, y, ("mouseMoved", "mousePressed"))
        for step in range(1, 6):
            self.page.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x - 120 * step, "y": y - 80 * step,
                                                        "button": "left", "buttons": 1})
        self.mouse_at(max(5, x - 600), max(5, y - 400), ("mouseReleased",))
        time.sleep(0.3)
        self.assertTrue(self.state()["open"], "a press in the field let go on the dimmed page leaves it open")
        self.mouse_at(30, 30)
        self.assertTrue(self.page.wait("!document.getElementById('settings').open", 3))

    def held(self, seconds=10):
        end = time.monotonic() + seconds
        while True:
            self.page.pump(0.1)
            got = self.page.take_events("Fetch.requestPaused")
            if got or time.monotonic() >= end:
                return got

    def test_a_change_on_its_way_and_one_saved_not_picked_up(self):
        self.open_by_gear()
        self.page.call("Fetch.enable", {"patterns": [{"urlPattern": "*/api/settings*"}]})
        self.page.click('label.seg__b:has(input[value="light"])')
        got = self.held()
        self.assertEqual(len(got), 1)
        s = self.state()
        self.assertEqual([r[2] for r in s["app"]], [True, True, True], "the group's radio buttons are disabled")
        self.assertEqual(s["busy"], ["Light"], "the clicked cell is busy")
        self.page.js("document.querySelector('input[value=light]').focus()")
        self.key("ArrowRight")
        time.sleep(0.3)
        self.assertEqual(self.page.take_events("Fetch.requestPaused"), [], "an arrow key sends nothing")
        self.assertEqual([r for r in self.state()["app"] if r[1]], [["light", True, True]], "and changes nothing")
        # answered: saved, and not read back yet
        body = {"ok": True, "value": "light", "changed": True, "applied": False,
                "settings": {"theme.base": "0,0,255", "theme.appearance": "dark", "page.orientation": "auto"},
                "theme": {}, "page": {}, "view": {}}
        import base64 as b64
        self.page.call("Fetch.fulfillRequest", {"requestId": got[0]["params"]["requestId"], "responseCode": 200,
                                                "responseHeaders": [{"name": "Content-Type", "value": "application/json"}],
                                                "body": b64.b64encode(json.dumps(body).encode()).decode()})
        self.assertTrue(self.page.wait("!document.getElementById('set-app-msg').hidden", 5))
        time.sleep(1.5)                                             # messages that do not carry it come and go
        s = self.state()
        self.assertEqual(s["appMsg"], "Saved. The service has not picked it up yet.")
        self.assertEqual(s["busy"], ["Light"], "still busy until a message carries the value")
        self.assertEqual(self.page.js("document.getElementById('set-app-msg').className"), "set__msg set__msg--warn")
        self.write_conf(dict(self.BASE_CONF, theme={"appearance": "light"}))   # the service picks it up
        self.assertTrue(self.page.wait("document.querySelectorAll('#settings [aria-busy=true]').length === 0", 10), self.state())
        s = self.state()
        self.assertIsNone(s["appMsg"], "the line goes with the message that carries it")
        self.assertEqual([r for r in s["app"] if r[1]], [["light", True, False]], "free again")

    def test_a_reason_from_the_service_is_text(self):
        self.open_by_gear()
        self.page.call("Fetch.enable", {"patterns": [{"urlPattern": "*/api/settings*"}]})
        self.page.click('label.seg__b:has(input[value="system"])')
        got = self.held()
        reason = 'data/config.json is <b id="x">not</b> <img src=x onerror="window.__pwned=1">'
        import base64 as b64
        self.page.call("Fetch.fulfillRequest", {"requestId": got[0]["params"]["requestId"], "responseCode": 409,
                                                "responseHeaders": [{"name": "Content-Type", "value": "application/json"}],
                                                "body": b64.b64encode(json.dumps({"error": reason}).encode()).decode()})
        self.assertTrue(self.page.wait("!document.getElementById('set-app-msg').hidden", 5))
        s = self.state()
        self.assertEqual(s["appMsg"], "Not saved: " + reason + ".")
        self.assertEqual(self.page.js("document.querySelectorAll('#set-app-msg b, #set-app-msg img').length"), 0)
        self.assertIsNone(self.page.js("window.__pwned || null"))
        self.assertEqual([r for r in s["app"] if r[1]], [["dark", True, False]], "the refused choice is put back")
        self.assertEqual(self.conf(), self.BASE_CONF)

    def test_a_second_page_follows(self):
        other = self.edge.new_page(self.scene.url, before=(FREEZE,))
        try:
            self.assertTrue(other.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20))
            other.click("#sw-gear")
            self.assertTrue(other.wait("document.getElementById('settings').open", 5))
            self.open_by_gear()
            self.page.click('label.seg__b:has(input[value="landscape"])')
            self.assertTrue(other.wait("document.querySelector('#settings input[value=landscape]').checked", 10),
                            "the other page's open pop-up follows")
            self.assertEqual(other.js("document.documentElement.dataset.orient"), "landscape")
        finally:
            self.edge.browser.call("Target.closeTarget", {"targetId": other.target_id})
            other.close()

    def test_no_text_under_18_px_inside_it(self):
        # T674: drawn smaller to fit, under the step's size and never under 12 px (SMALL_TYPE's .set[data-step])
        problems = []
        self.open_by_gear()
        for w, h in ((1920, 1080), (1080, 1920), (1280, 720)):
            self.page.size(w, h)
            time.sleep(0.3)
            for x in self.page.js(SMALL_TYPE):
                problems.append("%dx%d: %s" % (w, h, x))
        self.assertEqual(problems, [])
        self.assertGreater(self.page.js("document.querySelectorAll('#settings *').length"), 40, "the walk sees the pop-up")

    # the fix round of review T081 (F2 to F4, and its uncaught mutations)
    def fulfill(self, request, status, body):
        import base64 as b64
        self.page.call("Fetch.fulfillRequest", {"requestId": request["params"]["requestId"], "responseCode": status,
                                                "responseHeaders": [{"name": "Content-Type", "value": "application/json"}],
                                                "body": b64.b64encode(json.dumps(body).encode()).decode()})

    def test_the_gear_keeps_its_size_and_the_names_stay_whole(self):
        # F2: the gear was the one thing in the strip's last cell that shrank (to 24 px), and from 1500
        # to 1553 px its 54 px cut the place and the ship that fit without it
        gear = """(() => { const g = document.getElementById('sw-gear').getBoundingClientRect(),
            r = document.getElementById('sw-rig').getBoundingClientRect(), sw = document.querySelector('.strip > .sw').getBoundingClientRect(),
            l = document.getElementById('s-loc'), s = document.getElementById('s-ship');
          return { w: Math.round(g.width * 10) / 10, h: Math.round(g.height * 10) / 10, gap: Math.round((g.left - r.right) * 10) / 10,
                   loc: l.textContent, ship: s.textContent, loc_cut: l.scrollWidth > l.clientWidth + 1,
                   ship_cut: s.scrollWidth > s.clientWidth + 1, two_rows: l.getBoundingClientRect().top >= sw.bottom - 1 }; })()"""
        seen = {}
        for w, two_rows in ((1500, True), (1530, True), (1553, True), (1554, False), (1600, False), (1920, False)):
            self.page.size(w, 900)
            time.sleep(0.4)
            g = seen[w] = self.page.js(gear)
            self.assertEqual((g["w"], g["h"], g["gap"]), (44, 44, 10), (w, g))
            self.assertEqual(g["two_rows"], two_rows, (w, g))
            if w == 1554:
                # Not at the first one-row width: there this scene's place gets the room it had at
                # 1500 before the gear, and that room is short by 0 to 4 px or not, as the strip's clock
                # digits and weekday change with the time of day (seen 2026-11-30 with the page clock
                # frozen: 0 at 11:11 AM, 2 at 8:45 AM, 4 at 10:00 AM, and the same at 1500 on b0d3d11).
                # The gear's box and the row count above are what F2 is about.
                continue
            self.assertFalse(g["loc_cut"] or g["ship_cut"], "the place and the ship whole at %d: %s" % (w, g))
        self.assertNotEqual(seen[1500]["loc"], "–", "the scene names a place")
        self.page.size(1920, 1080)
        time.sleep(0.3)
        self.page.js("""(() => { document.getElementById('s-loc').textContent = 'Rayari Deltana Research Outpost, microTech, Stanton';
                          document.getElementById('s-ship').textContent = 'Anvil Liberator carrying a Drake Golem OX'; })()""")
        time.sleep(0.3)
        g = self.page.js(gear)
        self.assertEqual((g["w"], g["gap"]), (44, 10), "with a long place and ship at 1920 x 1080: %s" % g)
        self.assertTrue(g["loc_cut"], "the long place is the one cut: %s" % g)

    def test_shift_tab_stays_inside(self):
        # the trap (its mutation was uncaught), and F4: from the <dialog> after a click on its text,
        # and from <body>, Shift+Tab left the pop-up
        self.open_by_gear()
        self.key("Tab", shift=True)
        self.assertEqual(self.state()["focus"], "set-done", "from the heading, where the focus starts")
        self.page.js("document.getElementById('set-x').focus()")
        self.key("Tab", shift=True)
        self.assertEqual(self.state()["focus"], "set-done", "from Close")
        self.mouse_at(*self.page.center("#set-app-help"))
        self.assertEqual(self.state()["focus"], "settings", "a click on a help line puts the focus on the <dialog>")
        self.key("Tab", shift=True)
        self.assertEqual(self.state()["focus"], "set-done", "from the <dialog> itself")
        self.page.js("document.activeElement.blur()")
        self.assertEqual(self.state()["focus"], "BODY")
        self.key("Tab", shift=True)
        s = self.state()
        self.assertEqual((s["focus"], s["open"]), ("set-done", True), "from <body>")

    def test_the_focus_goes_back_after_a_choice(self):
        # F4: the group's radios are disabled while its choice is on its way, which dropped the focus to
        # <body>, so a second arrow key did nothing
        self.open_by_gear()
        self.page.js("document.querySelector('#settings input[name=appearance]:checked').focus()")
        for want in ("light", "system"):
            self.key("ArrowRight")
            self.wait_settings(("0,0,255", want, "auto"))
            self.assertTrue(self.page.wait("document.querySelectorAll('#settings [aria-busy=true]').length === 0", 5))
            self.assertTrue(self.page.wait("document.activeElement.name === 'appearance' && document.activeElement.checked", 3),
                            self.state())
            self.assertEqual(self.page.js("document.activeElement.value"), want)
        self.assertEqual(self.conf(), dict(self.BASE_CONF, theme={"appearance": "system"}))

    def test_a_refusal_after_the_pop_up_closed_is_in_the_toast(self):
        # F3: the line was written into the closed pop-up and nothing said it; reopened, old lines go
        self.open_by_gear()
        self.page.call("Fetch.enable", {"patterns": [{"urlPattern": "*/api/settings*"}]})
        self.page.click('label.seg__b:has(input[value="light"])')
        got = self.held()
        self.assertEqual(len(got), 1)
        self.click_done()
        self.assertFalse(self.state()["open"])
        reason = "data/config.json changed while it was being written: nothing was changed, try again"
        self.fulfill(got[0], 503, {"error": reason})
        self.assertTrue(self.page.wait("!document.getElementById('toast').hidden", 5), "the refusal is said in the toast")
        self.assertEqual(self.page.js("document.getElementById('toast').textContent"),
                         "Settings, appearance: Not saved: " + reason + ".")
        self.assertEqual(self.page.js(SMALL_TYPE), [], "the toast keeps the floor")
        self.open_by_gear()
        s = self.state()
        self.assertIsNone(s["appMsg"], "opened again: the old line is gone")
        self.assertEqual([r for r in s["app"] if r[1]], [["dark", True, False]])
        self.assertEqual(self.conf(), self.BASE_CONF)

    def test_no_answer_a_403_and_a_timeout_are_worded(self):
        self.open_by_gear()
        self.page.call("Fetch.enable", {"patterns": [{"urlPattern": "*/api/settings*"}]})
        for how, want in (("403", "This page is out of date. Reload it."),
                          ("failed", "The dashboard service did not answer. Nothing was changed."),
                          ("held", "The dashboard service did not answer within 8 s, so whether it was saved is not "
                                   "known. What is shown is what the service runs with.")):
            self.page.click('label.seg__b:has(input[value="light"])')
            got = self.held()
            self.assertEqual(len(got), 1, how)
            if how == "403":
                self.fulfill(got[0], 403, {"error": "forbidden"})
            elif how == "failed":
                self.page.call("Fetch.failRequest", {"requestId": got[0]["params"]["requestId"], "errorReason": "ConnectionRefused"})
            self.assertTrue(self.page.wait("!document.getElementById('set-app-msg').hidden", 12), how)
            s = self.state()
            self.assertEqual(s["appMsg"], want, how)
            self.assertEqual(([r for r in s["app"] if r[1]], s["busy"]), ([["dark", True, False]], []), how)
        self.assertEqual(self.conf(), self.BASE_CONF)

    def test_a_second_change_while_one_is_on_its_way(self):
        self.open_by_gear()
        self.page.call("Fetch.enable", {"patterns": [{"urlPattern": "*/api/settings*"}]})
        self.page.click('label.seg__b:has(input[value="light"])')
        got = self.held()
        self.assertEqual(len(got), 1)
        self.page.click('label.seg__b:has(input[value="portrait"])')
        self.type_base("0,255,0")
        self.assertEqual(self.held(1), [], "neither the layout nor the color went out")
        s = self.state()
        held = "Not sent: another setting is still on its way. Try again in a moment."
        self.assertEqual((s["layErr"], s["base"]), (held, held), "each says why")
        self.assertEqual([r for r in s["lay"] if r[1]], [["auto", True, False]], "the layout shows what is in force")
        self.fulfill(got[0], 409, {"error": "no"})
        self.assertTrue(self.page.wait("!document.getElementById('set-app-msg').hidden", 5))
        s = self.state()
        self.assertEqual((s["layErr"], s["base"], s["busy"]), (None, None, []), "free again: the lines go")
        self.assertEqual(self.conf(), self.BASE_CONF)

    def test_a_forced_layout_that_matches_the_window_is_not_drawn_to_fit(self):
        for w, h, want in ((1080, 1920, "portrait"), (1920, 1080, "landscape")):
            self.page.size(w, h)
            self.write_conf(dict(self.BASE_CONF, page={"orientation": want}))
            self.wait_settings(("0,0,255", "dark", want))
            self.open_by_gear()
            s = self.state()
            self.assertIsNone(s["layMsg"], want)
            self.assertEqual(s["layHelp"], "Always %s. This window is %s (%d x %d), so the layout is at full size."
                             % (want, want, w, h))
            self.click_done()

    def test_short_and_narrow_windows_and_the_page_behind(self):
        box = """(() => { const d = document.getElementById('settings'), b = d.querySelector('.set__box'), r = d.getBoundingClientRect();
          return { top: r.top, bottom: r.bottom, left: r.left, right: r.right, w: d.offsetWidth, iw: innerWidth, ih: innerHeight,
                   scrolls: b.scrollHeight > b.clientHeight + 1, overflow: getComputedStyle(b).overflowY,
                   backdrop: getComputedStyle(d, '::backdrop').backgroundColor }; })()"""
        self.open_by_gear()
        scrim = self.page.js(PROBE % json.dumps(["--c-scrim"]))["--c-scrim"]
        g = self.page.js(box)
        self.assertEqual(g["backdrop"], scrim, "the page behind is dimmed with the scrim")
        self.assertNotIn(g["backdrop"], ("rgba(0, 0, 0, 0)", "transparent"))
        self.page.size(1280, 480)
        time.sleep(0.3)
        g = self.page.js(box)
        self.assertTrue(g["scrolls"] and g["overflow"] == "auto", "its box scrolls in a short window: %s" % g)
        self.assertTrue(g["top"] >= 0 and g["bottom"] <= g["ih"], "inside the window: %s" % g)
        self.page.size(600, 900)
        time.sleep(0.3)
        g = self.page.js(box)
        self.assertEqual(g["w"], g["iw"] - 32, "16 px from each side of a narrow window: %s" % g)
        self.assertTrue(g["left"] >= 0 and g["right"] <= g["iw"], g)


BLUE_DARK_AUTO = ("0,0,255", "dark", "auto")


@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class SettingsWithoutTheService(unittest.TestCase):
    """The pop-up with the service stopped: its notice, and every setting's control disabled; and
    with --base, the base fixed in it."""

    def test_the_service_stopped(self):
        scene = Scene("run_a.log", until="2026-11-27T00:03:10.000Z", plan=RUN_A_PLAN).start()
        self.addCleanup(scene.stop)
        edge = Edge(find_edge())
        self.addCleanup(edge.close)
        page = edge.new_page(scene.url, before=(FREEZE,))
        self.assertTrue(page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20))
        page.click("#sw-gear")
        self.assertTrue(page.wait("document.getElementById('settings').open", 5))
        self.assertTrue(page.js("document.getElementById('set-gone').hidden"), "connected: no notice")
        H.end_instance(scene.inst.data, scene.inst.procs)
        self.assertTrue(page.wait("!document.getElementById('set-gone').hidden", 15), "the notice")
        s = page.js(SET_STATE)
        self.assertEqual(s["gone"], "No connection: the dashboard service is not answering. Settings cannot be "
                                    "changed until it is back.")
        self.assertTrue(s["fieldOff"] and s["applyOff"])
        self.assertEqual({r[2] for r in s["app"] + s["lay"]}, {True}, "every radio disabled")
        self.assertTrue(s["open"])
        # at 1920 x 1080 with the notice the pop-up scrolls inside itself since plan DX's fifth part (stage
        # DX-P1): Done is scrolled to, as a user would, before the click
        page.js("document.getElementById('set-done').scrollIntoView({block: 'nearest'})")
        page.click("#set-done")
        self.assertFalse(page.js("document.getElementById('settings').open"), "Done still closes it")

    def test_the_base_fixed_by_the_flag(self):
        scene = Scene("run_a.log", until="2026-11-27T00:03:10.000Z", plan=RUN_A_PLAN)
        self.addCleanup(scene.stop)
        if scene.with_game:
            scene.game.start()
        cmd = [sys.executable, str(H.SCRIPT), "run", "--background", "--base", "0,255,0"] + \
            [str(a) for a in scene.inst.args(process=scene.game.name)]
        proc = subprocess.Popen(cmd, cwd=str(H.REPO), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, creationflags=subprocess.CREATE_NO_WINDOW,
                                env=dict(os.environ, **{H.ACTIONS_ENV: "off"}))
        scene.inst.procs.append(proc)
        paths = H.service.Paths(scene.inst.data)
        self.assertTrue(H.wait_until(lambda: proc.poll() is not None or H.service.instance_info(paths, scene.inst.port)["healthy"], 20))
        self.assertIsNone(proc.poll(), "the instance with --base came up")
        self.assertTrue(H.wait_until(lambda: H.state(scene.inst.port) is not None, 20))
        edge = Edge(find_edge())
        self.addCleanup(edge.close)
        page = edge.new_page(scene.url, before=(FREEZE,))
        self.assertTrue(page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20))
        page.click("#sw-gear")
        self.assertTrue(page.wait("document.getElementById('settings').open", 5))
        s = page.js(SET_STATE)
        self.assertTrue(s["fieldOff"] and s["applyOff"], s)
        self.assertEqual(s["field"], "0,255,0")
        self.assertEqual(s["fixed"], "This service was started with --base 0,255,0: the color is fixed until it is started "
                                     "without it.")
        self.assertEqual({r[2] for r in s["app"] + s["lay"]}, {False}, "the other two can still be changed")



# ---------------------------------------------------------------- the ship band and the balance (stage 6b-C)

# What the page shows of board.readouts: the band (null when it has no box) cell by cell, the
# balance cell, the key, and the strip's ship. A cell, a value or an icon counts only with a box.
READ_BAND = r"""
(() => {
  const box = (n) => !!n && n.getClientRects().length > 0;
  const bal = document.getElementById('b-bal'), band = document.getElementById('band');
  const out = { bal: box(bal) ? { text: document.getElementById('s-bal').textContent, stale: bal.classList.contains('is-stale'),
                                  none: document.getElementById('s-bal').classList.contains('rd__v--none') } : null,
                ship: document.getElementById('s-ship').textContent, band: null };
  if (!box(band)) return out;
  const r = band.getBoundingClientRect();
  const cells = {}, order = [];
  let key = null;
  for (const c of band.children) {
    if (!box(c)) continue;
    if (c.classList.contains('rd--key')) {
      const ic = Array.from(c.querySelectorAll('svg')).filter(box).map((s) => s.querySelector('use').getAttribute('href'));
      key = { text: c.querySelector('.rd__k').textContent, icons: ic, cut: c.querySelector('.rd__k').scrollWidth > c.querySelector('.rd__k').clientWidth + 1,
              ell: getComputedStyle(c.querySelector('.rd__k')).textOverflow };
      continue;
    }
    // 5.0's two cells (plan T1009 stage B4): the shields and the hull, two rows with no word of the cell's
    // own, and Decoy over Noise, two keys with their values. Each row is listed by its key, with the cell's
    // class and `cut`, and `row_of` null.
    const two = c.classList.contains('rd--fight') ? Array.from(c.querySelectorAll(':scope > .rd__row')).map((w) => [w.querySelector('.rd__k'), w.querySelector('.rd__v'), w])
              : c.classList.contains('rd--cm') ? Array.from(c.querySelectorAll(':scope > .rd__k')).map((w) => [w, w.nextElementSibling, c]) : null;
    if (two) {
      const wide = c.scrollWidth > c.clientWidth + 1 ||
        Array.from(c.querySelectorAll('.rd__v, .rd__k')).some((t) => t.getClientRects().length > 0 && t.scrollWidth > t.clientWidth + 1);
      for (const [rk, rv, of] of two) {
        if (!box(rk)) continue;
        order.push(rk.textContent);
        cells[rk.textContent] = { cls: of.className, none: rv.classList.contains('rd__v--none'), icon: false, cut: wide, v: rv.textContent, row_of: null };
      }
      continue;
    }
    const k = c.querySelector(':scope > .rd__k').textContent;
    // the cell's own value (a direct child: a row's under it is the row's)
    const v = Array.from(c.querySelectorAll(':scope > .rd__v')).filter(box)[0] || null;
    // cut: the cell's own box, or any value or label drawn inside it (a row's too), wider than its box
    // (review T187, finding 1: a word clipped inside its own value box left the cell's box whole)
    const cut = c.scrollWidth > c.clientWidth + 1 ||
      Array.from(c.querySelectorAll('.rd__v, .rd__k')).some((t) => t.getClientRects().length > 0 && t.scrollWidth > t.clientWidth + 1);
    const d = { cls: c.className, none: !!v && v.classList.contains('rd__v--none'),
                icon: !!v && Array.from(v.querySelectorAll('svg')).some(box), cut: cut };
    const n = c.querySelector('.rd__n'), u = c.querySelector('.rd__u');
    if (n) { d.v = n.textContent; d.unit = box(u) ? u.textContent : null; }
    else if (v) d.v = (v.querySelector('.rd__t') || v).textContent;
    const m = c.querySelector('.meter');
    if (m) d.fill = m.style.getPropertyValue('--v');
    const lamps = Array.from(c.querySelectorAll(':scope > .lamps > .lamp')).filter(box);     // Pwr's own four, not its IFCS row's
    if (c.classList.contains('rd--pwr')) d.lamps = lamps.map((l) => [l.textContent, l.className]);
    // QT's row in the H2 cell (T135): its parts, or null while it is hidden (its own box is display: contents)
    const q = c.querySelector('.rd__qt');
    if (q) d.qt = q.hidden || !box(q.querySelector('.rd__v')) ? null :
      { k: q.querySelector('.rd__k').textContent, v: q.querySelector('.rd__v').textContent, cls: q.className,
        none: q.querySelector('.rd__v').classList.contains('rd__v--none'), fill: q.querySelector('.meter').style.getPropertyValue('--v') };
    cells[k] = d;
    // the cell's label and a word's rows in it (M3's rework: Flight under MODE, VTOL under Gear), in
    // document order; a row is keyed by its label like a cell, its value, icon and none its own, its
    // class the row's, `cut` its cell's (a row has no box of its own: display: contents), `row_of` the
    // cell's label; hidden, it is not listed
    for (const w of c.children) {
      if (w.matches('.rd__k')) { order.push(k); continue; }
      if (!w.matches('.rd__row')) continue;
      // IFCS under Pwr (plan T1049 stage EP2): a row of lamps with no word, its value the lamps'
      if (w.matches('.rd--ifcs')) {
        if (!w.hidden && box(w.querySelector('.rd__k'))) {
          order.push('IFCS');
          cells.IFCS = { cls: w.className, cut: d.cut, row_of: k, lamps: Array.from(w.querySelectorAll('.lamp')).filter(box).map((l) => [l.textContent, l.className]) };
        }
        continue;
      }
      const wv = w.querySelector(':scope > .rd__v');
      if (w.hidden || !box(wv)) continue;
      const wk = w.querySelector(':scope > .rd__k').textContent;
      order.push(wk);
      cells[wk] = { cls: w.className, none: wv.classList.contains('rd__v--none'), icon: Array.from(wv.querySelectorAll('svg')).some(box),
                    cut: d.cut, v: (wv.querySelector('.rd__t') || wv).textContent, row_of: k };
    }
  }
  out.band = { height: r.height, stale: band.classList.contains('is-stale'),
               order: order, cells: cells, key: key, children: band.children.length };
  return out;
})()
"""

# The band's lines (T135): how many distinct tops its shown cells have, the key's top and the top of
# the last shown cell before it, rounded to whole pixels.
BAND_LINES = r"""
(() => {
  const band = document.getElementById('band');
  const cells = Array.from(band.children).filter((c) => c.getClientRects().length);
  const top = (c) => Math.round(c.getBoundingClientRect().top);
  const key = cells.find((c) => c.classList.contains('rd--key'));
  const rest = cells.filter((c) => c !== key);
  const br = band.getBoundingClientRect(), k = key && key.querySelector('.rd__k');
  const words = !!k && getComputedStyle(k).display !== 'none';
  return { tops: new Set(cells.map(top)).size, key: key ? top(key) : null, last: rest.length ? top(rest[rest.length - 1]) : null,
           key_w: key ? key.getBoundingClientRect().width : null, words: words, words_w: words ? k.clientWidth : 0,
           icon: !!key && Array.from(key.querySelectorAll('svg')).some((s) => getComputedStyle(s).display !== 'none'),
           first_left: rest.length ? Math.round(rest[0].querySelector('.rd__k').getBoundingClientRect().left - br.left) : null,
           text_right: words ? Math.round(br.right - k.getBoundingClientRect().right) : null };
})()
"""

# The strip's cells in the order they are drawn, row by row (top, then left), each by its class.
STRIP_ORDER = r"""
(() => Array.from(document.querySelectorAll('.strip > *')).filter((n) => n.getClientRects().length)
  .map((n) => { const r = n.getBoundingClientRect(); return [Math.round(r.top), Math.round(r.left), n.className.split(' ').filter((c) => c !== 'si')[0]]; })
  .sort((a, b) => a[0] - b[0] || a[1] - b[1]))()
"""

# The order of the strip's cells on the page as it was before stage 6b-C (recorded from that page,
# run_a.log at the arrival at MIC-L2, 2026-11-30): rows of cells.
STRIP_BEFORE = {
    (1920, 1080): [["strip__time", "si--state", "si--sticks", "si--session", "si--loc", "si--ship", "sw"]],
    (1080, 1920): [["strip__time", "si--state", "si--sticks", "sw"], ["si--loc", "si--session", "si--ship"]],
}

# The strip's faults as drawn: "cut" (a value or label of a cell other than the place cut short),
# "paint" (text wider than its box and not clipped: it is drawn over the next cell; or a label whose
# box leaves its cell) and "overlap" (two cells' boxes).
STRIP_FAULTS = r"""
(() => {
  const cells = Array.from(document.querySelectorAll('.strip > .si')).filter((n) => n.getClientRects().length);
  const out = [];
  for (const c of cells) {
    const cr = c.getBoundingClientRect();
    for (const t of c.querySelectorAll('.si__k, b')) {
      if (!(t.scrollWidth > t.clientWidth + 1)) continue;
      if (getComputedStyle(t).overflowX === 'visible') out.push('paint ' + c.className + ': ' + t.textContent);
      else if (!c.classList.contains('si--loc')) out.push('cut ' + c.className + ': ' + t.textContent);
    }
    const k = c.querySelector('.si__k');
    if (k && k.getBoundingClientRect().right > cr.right + 1) out.push('paint label out of its cell ' + c.className);
  }
  for (let i = 0; i < cells.length; i++) for (let j = i + 1; j < cells.length; j++) {
    const a = cells[i].getBoundingClientRect(), b = cells[j].getBoundingClientRect();
    if (a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1) out.push('overlap ' + cells[i].className + ' / ' + cells[j].className);
  }
  return out;
})()
"""

# Every element of the strip that paints past its box (T142, item 3), the clock's and the switcher's
# cells included: "paint", text wider than a box that does not clip it; "out", an element outside its
# cell with nothing between them clipping it; "over", a cell whose content is wider than it and not
# clipped; "overlap", two cells' boxes. "untitled": a text cut short whose title is not the whole text.
# The argument, when not null, is written into the clock first (its widest minute, say).
STRIP_PAINT = r"""
((clock) => {
  if (clock) document.getElementById('s-clock').textContent = clock;
  const cells = Array.from(document.querySelectorAll('.strip > *')).filter((n) => n.getClientRects().length);
  const out = [], untitled = [];
  const clips = (el, stop) => { for (let n = el; n && n !== stop.parentElement; n = n.parentElement) if (getComputedStyle(n).overflowX !== 'visible') return true; return false; };
  const name = (el) => el.id ? '#' + el.id : el.tagName.toLowerCase() + '.' + String(el.getAttribute('class') || '').split(' ')[0];
  for (const c of cells) {
    const cr = c.getBoundingClientRect();
    for (const el of c.querySelectorAll('*')) {
      if (el.closest('svg') && el.tagName.toLowerCase() !== 'svg') continue;
      if (!el.getClientRects().length) continue;
      const own = Array.from(el.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim());
      const cs = getComputedStyle(el);
      if (own && el.scrollWidth > el.clientWidth + 1 && el.clientWidth > 1 && cs.display !== 'inline') {   // 1 px or less: a name for screen readers only
        if (cs.overflowX === 'visible') out.push('paint ' + name(el) + ': ' + el.textContent.trim().slice(0, 40));
        else if (el.title !== el.textContent) untitled.push(name(el) + ': ' + el.textContent.trim().slice(0, 40));
      }
      const r = el.getBoundingClientRect();
      if ((r.right > cr.right + 1 || r.left < cr.left - 1) && !clips(el.parentElement, c))
        out.push('out ' + name(el) + ' of ' + name(c) + ' by ' + Math.round(Math.max(r.right - cr.right, cr.left - r.left)));
    }
    if (c.scrollWidth > c.clientWidth + 1 && getComputedStyle(c).overflowX === 'visible') out.push('over ' + name(c) + ' by ' + (c.scrollWidth - c.clientWidth));
  }
  for (let i = 0; i < cells.length; i++) for (let j = i + 1; j < cells.length; j++) {
    const a = cells[i].getBoundingClientRect(), b = cells[j].getBoundingClientRect();
    if (a.left < b.right - 1 && b.left < a.right - 1 && a.top < b.bottom - 1 && b.top < a.bottom - 1) out.push('overlap ' + name(cells[i]) + ' / ' + name(cells[j]));
  }
  return { faults: Array.from(new Set(out)), untitled: untitled };
})(%s)
"""
# How many rows the strip's drawn cells take (each row by its cells' top).
STRIP_ROWS = r"""
(() => new Set(Array.from(document.querySelectorAll('.strip > *')).filter((n) => n.getClientRects().length)
  .map((n) => Math.round(n.getBoundingClientRect().top))).size)()
"""
STRIP_PLACE_43 = "Abcdefghij Klmnopqrst Uvwxyzabcd Efghijk Lm"            # made-up place names of review T100's lengths
STRIP_PLACE_53 = "Abcdefghij Klmnopqrst Uvwxyzabcd Efghijk Lmnopqrstuvw"
STRIP_SHIP_43 = "Drake Caterpillar 2949 Best In Show Edition"            # a 43-character name (the longest of the 4.10 ship table)
STRIP_WIDTHS = ((1048, 900), (1300, 900), (1554, 900), (1600, 900), (1700, 900), (1799, 900), (1800, 900), (1840, 900),
                (1890, 900), (1920, 1080), (2000, 1080), (1080, 1920), (980, 1300))

# The strip's order with the balance shown (stage 6b-C): one row from 1800 px, two below it (and in
# portrait), three under 1000 px; the balance between the place (or the session) and the ship.
STRIP_WITH_BALANCE = {
    (1920, 1080): [["strip__time", "si--state", "si--sticks", "si--session", "si--loc", "si--bal", "si--ship", "sw"]],
    (1700, 900): [["strip__time", "si--state", "si--sticks", "sw"], ["si--loc", "si--session", "si--bal", "si--ship"]],
    (1080, 1920): [["strip__time", "si--state", "si--sticks", "sw"], ["si--loc", "si--session", "si--bal", "si--ship"]],
    (980, 1300): [["strip__time", "sw"], ["si--state", "si--sticks", "si--session"], ["si--loc", "si--bal", "si--ship"]],
}

# The effective contrast of the band's key against the band: its text color with every opacity on the
# way up to the page applied, over the band's own ground (WCAG's formula).
KEY_CONTRAST = r"""
(() => {
  const k = document.querySelector('#band .rd--key .rd__k');
  const rgb = (c) => c.match(/[\d.]+/g).map(Number);
  const lin = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
  const lum = (c) => 0.2126 * lin(c[0]) + 0.7152 * lin(c[1]) + 0.0722 * lin(c[2]);
  let a = 1;
  for (let n = k; n && n !== document.documentElement; n = n.parentElement) a *= parseFloat(getComputedStyle(n).opacity);
  const fg = rgb(getComputedStyle(k).color), bg = rgb(getComputedStyle(document.getElementById('band')).backgroundColor);
  a *= fg.length > 3 ? fg[3] : 1;
  const eff = [0, 1, 2].map((i) => bg[i] + (fg[i] - bg[i]) * a);
  const l1 = lum(eff), l2 = lum(bg);
  return { ratio: (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05), alpha: a };
})()
"""

# The longest values, with wide digits (review T136, F2: the speed and the counts used proportional figures).
# Not the widest proportional ones: in this face "4" is (10.72 px against 10.43 for "8"; "1" the narrowest),
# so the band's line test also draws 1,444 m/s and 444 / 444 (review T187, finding 3). Since T202 the
# band's figures are tabular, every digit 10.00 px, and these hold the line counts should they go back.
LONGEST = dict(balance=999999999999, cls="DRAK_Ironclad_Assault", entity="TEST_Ironclad_9", speed=1888.0, fuel=1.0,
               gear="RETRACTING", vtol="RETRACTING", coupled=False, cm=(188, 188), qt=1.0, lights=False, lamp=False)
FOUR_SHAPES = ((1920, 1080, "on"), (1920, 1080, "off"), (1080, 1920, "on"), (1080, 1920, "off"))


def _power_all():
    import test_readouts as rd
    return rd.POWER_ALL


@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class ReadoutsWithoutAStream(unittest.TestCase):
    """No stream: the band and the balance cell have no box, and the strip's cells are in the order
    they had before stage 6b-C, in the four shapes."""

    @classmethod
    def setUpClass(cls):
        cls.scene = Scene("run_a.log", until="2026-11-27T00:03:10.000Z", plan=RUN_A_PLAN, terminal=True)
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = Edge(find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url)
        cls.addClassCleanup(cls.page.close)
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
            raise AssertionError("the page drew nothing")

    def test_no_band_no_balance_and_the_strip_as_it_was(self):
        p = self.page
        for w, h, term in FOUR_SHAPES:
            p.size(w, h)
            p.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
            time.sleep(0.3)
            got = p.js(READ_BAND)
            self.assertIsNone(got["band"], "%dx%d %s" % (w, h, term))
            self.assertIsNone(got["bal"], "%dx%d %s" % (w, h, term))
            rows = p.js(STRIP_ORDER)
            tops = sorted({r[0] for r in rows})
            self.assertEqual([[r[2] for r in rows if r[0] == t] for t in tops], STRIP_BEFORE[(w, h)], "%dx%d %s" % (w, h, term))


class _StreamPage:
    """The helpers of the classes with a played stream."""

    def band(self):
        return self.page.js(READ_BAND)

    def until(self, expr, what, seconds=20):
        self.assertTrue(self.page.wait(expr, seconds), "%s: the page shows %s" % (what, self.band()))

    def seat_until(self, speed, **kw):
        """In a seat with `speed` (whole m/s, unique to the call), and the page showing it."""
        kw.setdefault("power", _power_all())
        self.scene.stream.seat(speed=float(speed), **kw)
        self.until("(() => { const n = document.querySelector('#band .rd__n'); return !!n && n.textContent === %s"
                   " && document.getElementById('band').getClientRects().length > 0; })()" % json.dumps("{:,}".format(speed)),
                   "speed %d" % speed)
        return self.band()

    def vtol_out_first(self, speed, **kw):
        """`seat_until(speed, **kw)` with the VTOL out, so the caller's next seat of that vehicle with
        another VTOL word is a change within the stay, which draws the VTOL row whatever ran before
        (DECISIONS.md TM-19: a reading that never changes in a stay draws none)."""
        return self.seat_until(speed, **dict(kw, vtol="DEPLOYED"))

    def shape(self, w, h, term):
        self.page.size(w, h)
        self.page.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
        time.sleep(0.3)


@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class ReadoutsInTheBrowser(_StreamPage, unittest.TestCase):
    """board.readouts on the page (stage 6b-C): one service on run_a.log at the arrival at MIC-L2
    with a played stream (`Scene(stream=True)`), keepalives every 2 s (so the banner comes within
    7 s), the markup guard, EDIT (a message rewritten before the page sees it) and HUSH. Each test
    plays the state it needs and waits for the page to show it, never for a fixed time."""

    @classmethod
    def setUpClass(cls):
        cls.scene = Scene("run_a.log", until="2026-11-27T00:03:10.000Z", plan=RUN_A_PLAN, terminal=True, stream=True,
                          settings={"keepalive_seconds": 2})
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = Edge(find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(GUARD, EDIT, HUSH))
        cls.addClassCleanup(cls.page.close)
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
            raise AssertionError("the page drew nothing")

    def tearDown(self):
        self.page.js("window.__edit = null; window.__es.hush = null")
        self.scene.stream.resume()
        self.page.size(1920, 1080)
        self.page.js("document.documentElement.dataset.terminal = 'on'")
        self.page.js("window.scdash.post('/api/view/live', {})")

    def pick(self, name):
        a = self.page.js("window.scdash.post('/api/view', %s)" % json.dumps({"view": name}))
        self.assertTrue(a.get("ok"), a)
        self.until("document.getElementById('view-host').className === 'v v--%s'" % name, "the %s view" % name, 10)
        time.sleep(0.3)

    def flowing(self, base):
        """A stream whose speed changes every few messages, so the service sends a message each
        second: a rewrite (EDIT) then reaches the page within about a second."""
        st = self.scene.stream
        # 14 at 15 a second: the service's one sample a turn moves one message on each second (15 did not:
        # the sample kept landing on the same speed, review T100)
        st.play([st.seated_message(speed=float(base + i % 3), fuel=0.9964, gear="RETRACTED", power=_power_all())
                 for i in range(14)])
        self.until("(() => { const n = document.querySelector('#band .rd__n'); return !!n && [%s].includes(n.textContent); })()"
                   % ", ".join(json.dumps("{:,}".format(base + i)) for i in range(3)), "a flowing stream")

    def edited(self, js_fn, expr, what):
        self.page.js("window.__edit = %s" % js_fn)
        self.until(expr, what, 5)

    # 3. seated
    def test_seated_every_cell_with_the_played_value(self):
        # The M80: a class whose VTOL no test here moves, so no VTOL row in any order of the tests (the
        # service remembers every class whose VTOL moved, DECISIONS.md TM-17; review T271, F2)
        b = self.seat_until(187, cls="ORIG_m80", entity="TEST_M80_cells_1", fuel=0.9964, gear="RETRACTED")
        self.assertEqual(b["bal"], {"text": "918,273,645,546", "stale": False, "none": False})
        self.assertEqual(b["ship"], "Origin M80")
        band = b["band"]
        # IFCS: LIMIT alone, the played ship's limiter switched on and no word of G-safe (T1083)
        self.assertEqual(band["order"], ["Mode", "Flight", "Hull", "H2", "Speed", "Gear", "Lights", "LAMP", "Pwr", "IFCS", "Decoy", "Noise"],
                         "Flight a row under MODE in the first cell (M3's rework); no VTOL row before it moved; QT is never"
                         " a cell of its own (a row of H2's, none sent here); the hull alone in 5.0's fight cell (no shields sent)")
        c = band["cells"]
        # the played frames send no hull (test_readouts.ship_msg): "?", in the two-row form; the shields' and the
        # hull's own states are test_page_band_fields'
        self.assertEqual((c["Hull"]["v"], c["Hull"]["none"], c["Hull"]["cls"]), ("?", True, "rd__row"))
        self.assertEqual((c["Decoy"]["cls"], c["Noise"]["cls"]), ("rd rd--cm", "rd rd--cm"), "the two counts share one cell beside it")
        self.assertEqual((c["H2"]["v"], c["H2"]["fill"], c["H2"]["cls"], c["H2"]["qt"]), ("99%", "0.9964", "rd rd--h2", None))
        self.assertEqual((c["Speed"]["v"], c["Speed"]["unit"], c["Speed"]["none"]), ("187", "m/s", False))
        self.assertEqual((c["Gear"]["v"], c["Gear"]["cls"], c["Gear"]["icon"]), ("Up", "rd rd--gear", False))
        self.assertEqual((c["Flight"]["v"], c["Flight"]["cls"], c["Flight"]["icon"], c["Flight"]["row_of"]),
                         ("Coupled", "rd__row rd--flight", False, "Mode"))
        # not sent: proto3's false, so both read off
        self.assertEqual((c["Lights"]["v"], c["Lights"]["cls"], c["Lights"]["none"]), ("Off", "rd rd--lights", False))
        self.assertEqual((c["LAMP"]["v"], c["LAMP"]["cls"], c["LAMP"]["none"]), ("Off", "rd rd--lamp", False))
        self.assertEqual(c["Pwr"]["lamps"], [["Main", "lamp"], ["Wpn", "lamp"], ["Thr", "lamp"], ["Shd", "lamp"]])
        self.assertEqual((c["Decoy"]["v"], c["Noise"]["v"]), ("48", "5"))
        # fresh: no key, whatever `verified` says (T221: "Not yet checked in a ship" and its ring went;
        # the key is only "No new readings", test_stale_dimmed_with_its_words_then_gone;
        # ChecksAreNotDrawn holds that the data still says not checked here)
        self.assertIsNone(band["key"])
        self.assertFalse(band["stale"])
        # the shield toggle off (generators and emitters off), the rest on
        b = self.seat_until(188, fuel=0.9964, gear="RETRACTED", power=("powerplants", "engines", "weapons"))
        self.assertEqual(b["band"]["cells"]["Pwr"]["lamps"], [["Main", "lamp"], ["Wpn", "lamp"], ["Thr", "lamp"], ["Shd", "lamp lamp--off"]])

    # 4. each state
    def test_unpowered_an_empty_meter_and_dashes(self):
        b = self.seat_until(1, fuel=None, power=())
        c = b["band"]["cells"]
        self.assertEqual((c["H2"]["v"], c["H2"]["none"], c["H2"]["fill"]), ("–", True, "0"))
        self.assertEqual([lamp[1] for lamp in c["Pwr"]["lamps"]], ["lamp lamp--off"] * 4)

    def test_a_jump_a_dash_for_speed_and_no_unit(self):
        import test_readouts as rd
        self.seat_until(203)
        # readouts.JUMP_RULE (T292): the pair with the quantum light lit, the engines on, the shields off
        self.scene.stream.seat(speed=204.0, limiter=True, esp=False, power=("powerplants", "engines", "weapons"),
                               annun=rd.lights(qdrv="NOMINAL"))
        self.until("document.querySelector('#band .rd__n').textContent === '–'", "the jump")
        c = self.band()["band"]["cells"]["Speed"]
        self.assertEqual((c["v"], c["unit"], c["none"]), ("–", None, True))

    def test_decoupled_and_gear_moving_amber_the_flight_with_the_triangle(self):
        c = self.seat_until(279, coupled=False, gear="RETRACTING")["band"]["cells"]
        self.assertEqual((c["Flight"]["v"], c["Flight"]["cls"], c["Flight"]["icon"]), ("Decoupled", "rd__row rd--flight rd--warn", True))
        self.assertEqual((c["Gear"]["v"], c["Gear"]["cls"], c["Gear"]["icon"]), ("Moving", "rd rd--gear rd--warn", False))
        self.assertEqual(c["Mode"]["cls"], "rd rd--mode", "Flight's tone is its row's, never its cell's")

    def test_low_fuel_amber_then_red(self):
        c = self.seat_until(321, fuel=0.15)["band"]["cells"]["H2"]
        self.assertEqual((c["v"], c["cls"], c["fill"]), ("15%", "rd rd--h2 rd--warn", "0.15"))
        c = self.seat_until(322, fuel=0.08)["band"]["cells"]["H2"]
        self.assertEqual((c["v"], c["cls"], c["fill"]), ("8%", "rd rd--h2 rd--bad", "0.08"))

    def test_vtol_absent_until_it_moved_then_it_stays(self):
        # A class of its own: the service remembers, for its run, every class whose VTOL has moved
        # (DECISIONS.md TM-17), and other tests here move the default Golem's.
        e, c = "TEST_Golem_vtol_%d" % int(time.time()), "TEST_Vtol_Probe"
        b = self.seat_until(12, entity=e, cls=c, vtol="DEPLOYED", gear="DEPLOYED")
        self.assertNotIn("VTOL", b["band"]["order"])
        b = self.seat_until(13, entity=e, cls=c, vtol="RETRACTING", gear="DEPLOYED")
        self.assertEqual(b["band"]["order"], ["Mode", "Flight", "Hull", "H2", "Speed", "Gear", "VTOL", "Lights", "LAMP", "Pwr", "IFCS", "Decoy", "Noise"])
        v = b["band"]["cells"]["VTOL"]
        self.assertEqual((v["v"], v["cls"], v["row_of"]), ("Moving", "rd__row rd--vtol rd--warn", "Gear"), "a row under Gear (design AB)")
        self.assertEqual(b["band"]["cells"]["Gear"]["cls"], "rd rd--gear", "VTOL's amber is its row's, not Gear's")
        b = self.seat_until(14, entity=e, cls=c, vtol="DEPLOYED", gear="DEPLOYED")
        self.assertEqual((b["band"]["cells"]["VTOL"]["v"], b["band"]["cells"]["VTOL"]["cls"]), ("Out", "rd__row rd--vtol"))
        # The seat left and taken again with VTOL still out (TM-17): the row comes back with the band.
        self.scene.stream.foot()
        self.until("document.getElementById('band').getClientRects().length === 0", "on foot", 10)
        b = self.seat_until(15, entity=e, cls=c, vtol="DEPLOYED", gear="DEPLOYED")
        self.assertEqual(b["band"]["cells"]["VTOL"]["v"], "Out", "the row survives a seat change")

    # T135 (stage 6b-D): the lights and LAMP, as Flight is drawn, with no tone either way
    def test_lights_and_lamp_on_and_off(self):
        for speed, lights, lamp in ((141, True, False), (142, False, True), (143, True, True), (144, False, False)):
            c = self.seat_until(speed, lights=lights, lamp=lamp)["band"]["cells"]
            for key, on, base in (("Lights", lights, "rd rd--lights"), ("LAMP", lamp, "rd rd--lamp")):
                self.assertEqual((c[key]["v"], c[key]["cls"], c[key]["icon"], c[key]["none"]),
                                 ("On" if on else "Off", base, False, False), "%s at %d" % (key, speed))

    # T135: the quantum fuel, a row under H2 in the same cell (the user's choice, 2026-12-01, before noon),
    # only while the game sends it above 0
    def test_quantum_fuel_a_row_under_h2_only_above_zero(self):
        box = r"""(() => { const R = (n) => { if (!n || !n.getClientRects().length) return null; const b = n.getBoundingClientRect();
                     return [Math.round(b.left), Math.round(b.top), Math.round(b.width), Math.round(b.height)]; };
                   const q = (s) => R(document.querySelector('#band ' + s));
                   const color = (s) => { const n = document.querySelector('#band ' + s); return n ? getComputedStyle(n).color : null; };
                   return { h2: q('.rd--h2'), speed: q('.rd--speed'), height: document.getElementById('band').getBoundingClientRect().height,
                            h2k: q('.rd--h2 > .rd__k'), h2m: q('.rd--h2 > .meter'), h2v: q('.rd--h2 > .rd__v'),
                            qtk: q('.rd__qt > .rd__k'), qtm: q('.rd__qt > .meter'), qtv: q('.rd__qt > .rd__v'),
                            c_h2: color('.rd--h2 > .rd__v'), c_qt: color('.rd__qt > .rd__v'), c_speed: color('.rd--speed .rd__v') }; })()"""
        self.shape(1920, 1080, "on")
        b = self.seat_until(161, fuel=0.9964)
        self.assertIsNone(b["band"]["cells"]["H2"]["qt"], "not sent (as in every recording): no row")
        self.assertNotIn("QT", b["band"]["order"], "never a cell of its own")
        before = {sz: None for sz in ((1920, 1080), (1080, 1920))}
        for w, h in before:
            self.shape(w, h, "on")
            before[(w, h)] = self.page.js(box)
        self.shape(1920, 1080, "on")
        b = self.seat_until(162, fuel=0.9964, qt=0.0)
        self.assertIsNone(b["band"]["cells"]["H2"]["qt"], "sent as 0 (4.10's value): no row, never 0%")
        b = self.seat_until(163, fuel=0.9964, qt=0.42)
        h2 = b["band"]["cells"]["H2"]
        self.assertEqual(h2["qt"], {"k": "QT", "v": "42%", "cls": "rd__qt", "none": False, "fill": "0.42"})
        self.assertEqual((h2["v"], h2["fill"], h2["cls"], h2["cut"]), ("99%", "0.9964", "rd rd--h2", False), "H2 as it was")
        self.assertNotIn("QT", b["band"]["order"])
        for w, h in before:
            self.shape(w, h, "on")
            got, was = self.page.js(box), before[(w, h)]
            tag = "%dx%d: %s" % (w, h, got)
            self.assertEqual(got["h2"], was["h2"], "the H2 cell stays put, its height too: " + tag)
            self.assertEqual(got["speed"][:2], was["speed"][:2], "nothing after it moves: " + tag)
            self.assertEqual(got["height"], was["height"], "the band keeps its height: " + tag)
            # under H2, in the same three columns
            self.assertEqual([got["qtk"][0], got["qtm"][0], got["qtv"][0]], [got["h2k"][0], got["h2m"][0], got["h2v"][0]], tag)
            self.assertGreaterEqual(got["qtv"][1], got["h2v"][1] + got["h2v"][3], "QT below H2: " + tag)
            self.assertLessEqual(got["qtv"][1] + got["qtv"][3], got["h2"][1] + got["h2"][3], "inside the cell: " + tag)
        self.shape(1920, 1080, "on")
        # each row's tone is its own: QT red with H2 plain, then H2 red with QT plain
        c = self.seat_until(164, fuel=0.9964, qt=0.08)["band"]["cells"]["H2"]
        self.assertEqual((c["qt"]["v"], c["qt"]["cls"], c["cls"]), ("8%", "rd__qt rd--bad", "rd rd--h2"), "red under 10%, as H2")
        k = self.page.js(box)
        self.assertEqual(k["c_h2"], k["c_speed"], "H2's value keeps the plain ink")
        self.assertNotEqual(k["c_qt"], k["c_speed"], "QT's value is red")
        c = self.seat_until(166, fuel=0.08, qt=0.42)["band"]["cells"]["H2"]
        self.assertEqual((c["v"], c["cls"], c["qt"]["cls"]), ("8%", "rd rd--h2 rd--bad", "rd__qt"))
        k = self.page.js(box)
        self.assertEqual(k["c_qt"], k["c_speed"], "H2's red does not reach QT's row")
        self.assertNotEqual(k["c_h2"], k["c_speed"])
        b = self.seat_until(165, fuel=0.9964)
        self.assertIsNone(b["band"]["cells"]["H2"]["qt"], "gone again when the field is no longer sent")
        after = self.page.js(box)
        self.assertEqual((after["h2"], after["speed"][:2], after["qtv"], after["height"]),
                         (before[(1920, 1080)]["h2"], before[(1920, 1080)]["speed"][:2], None, before[(1920, 1080)]["height"]),
                         "and every cell back where it was")

    def test_stale_dimmed_with_its_words_then_gone(self):
        self.seat_until(431)
        self.scene.stream.silent()
        self.until("document.getElementById('band').classList.contains('is-stale')", "stale", 10)
        b = self.band()
        self.assertTrue(b["band"]["stale"])
        self.assertEqual(b["band"]["key"]["text"], "No new readings")
        self.assertEqual(b["band"]["key"]["icons"], ["#i-warn"])
        self.assertEqual(b["band"]["cells"]["Speed"]["v"], "431", "the values stay")
        self.assertTrue(b["bal"]["stale"])
        self.assertTrue(self.page.wait("getComputedStyle(document.querySelector('#band .rd--speed')).opacity === '0.45'", 2),
                        "the readings dimmed as the page dims under the banner (reduced motion: no fade)")
        self.assertEqual(self.page.js("getComputedStyle(document.getElementById('b-bal')).opacity"), "0.45", "the balance dimmed too")
        k = self.page.js(KEY_CONTRAST)
        self.assertEqual(k["alpha"], 1, "the key's words are not dimmed: %s" % k)
        self.assertGreaterEqual(k["ratio"], 3, "the key's words readable: %s" % k)
        self.until("document.getElementById('band').getClientRects().length === 0 && document.getElementById('b-bal').getClientRects().length === 0",
                   "gone", 16)
        self.scene.stream.resume()
        self.until("document.getElementById('band').getClientRects().length > 0", "back", 10)

    # 2. on foot
    def test_on_foot_the_balance_no_band(self):
        self.seat_until(52)
        self.scene.stream.foot()
        self.until("document.getElementById('band').getClientRects().length === 0", "on foot", 10)
        b = self.band()
        self.assertEqual(b["bal"]["text"], "918,273,645,546")
        self.assertEqual(b["ship"], "On foot")

    # 6. the band's lines: every value measured one line at 1920 wide and two at 1080, a VTOL ship's too,
    # the longest included, with MODE's widest word as with its dash. Review T136, F1 found a VTOL ship's
    # everyday states taking a second line that held the key alone, until the cells' padding went to 20
    # px at 1920 and the key's base to 0 (the user's choices, 2026-12-01); stage M3's MODE cell then cost
    # a VTOL ship a line, and its rework (the user's choice AB, 2026-12-02)
    # put Flight under MODE and VTOL under Gear, so the longest values (decoupled, gear and VTOL moving,
    # 1,888 m/s, 188 / 188), which took two lines at 1920 and three at 1080 from stage 6b-D (review T136,
    # F2), take one and two as well, and so do they at 1,444 m/s, 444 / 444 ("4" is this face's widest
    # proportional digit, not "8": review T187, finding 3), with the band's figures tabular since T202
    # (2026-12-02). QT, under H2, adds no line. Each state is drawn four times: with MODE's
    # dash (the played stream sends no warning lights, so no master word) and with FRACTURE, the widest
    # word measured, written into each message through EDIT (a test instance has no rig; a new message
    # comes by moving the balance, which is in the strip), each stale and fresh. Cells wrap whole,
    # nothing is cut; fresh, no key is drawn (T221: "Not yet checked in a ship" and its ring went, the
    # user's choice, 2026-12-03); stale, the key never takes a line of its own, and its words show at
    # least "NO NEW..." or give way to the triangle alone (F3, measured with "NOT YET..." and the
    # ring), or to nothing.
    def test_the_band_s_lines_at_1920_and_1080_nothing_cut(self):
        # the widest MODE word as measured, then the dash: each state's last message carries its
        # own balance
        words = ("FRACTURE", None)
        typical = dict(fuel=0.9964, gear="RETRACTED")
        v = dict(entity="TEST_Liberator_%d" % int(time.time()), fuel=0.9964, cm=(96, 96))
        no_qt = {k: x for k, x in LONGEST.items() if k not in ("speed", "qt")}
        states = (("typical", 186, typical, {1920: 1, 1080: 2}),
                  ("VTOL shown (it moved)", 11, dict(v, gear="DEPLOYED", vtol="RETRACTING"), None),
                  ("VTOL In, gear up, coupled, 1,236 m/s", 1236, dict(v, gear="RETRACTED", vtol="RETRACTED"), {1920: 1, 1080: 2}),
                  ("VTOL Out, gear down, landing", 12, dict(v, gear="DEPLOYED", vtol="DEPLOYED"), {1920: 1, 1080: 2}),
                  ("VTOL In, gear moving", 88, dict(v, gear="RETRACTING", vtol="RETRACTED"), {1920: 1, 1080: 2}),
                  ("gear and VTOL moving, coupled", 187, dict(v, gear="RETRACTING", vtol="RETRACTING"), {1920: 1, 1080: 2}),
                  ("gear and VTOL moving, coupled, 1,237 m/s", 1237, dict(v, gear="RETRACTING", vtol="RETRACTING"), {1920: 1, 1080: 2}),
                  ("VTOL Out, gear down, decoupled, 16 m/s", 16, dict(v, gear="DEPLOYED", vtol="DEPLOYED", coupled=False), {1920: 1, 1080: 2}),
                  ("VTOL In, gear moving, decoupled, 89 m/s", 89, dict(v, gear="RETRACTING", vtol="RETRACTED", coupled=False), {1920: 1, 1080: 2}),
                  ("the longest at 1,444 m/s, 444 / 444 (the widest digit)", 1444,
                   dict({k: x for k, x in LONGEST.items() if k != "speed"}, cm=(444, 444)), {1920: 1, 1080: 2}),
                  ("the longest, no QT", int(LONGEST["speed"]), no_qt, {1920: 1, 1080: 2}),
                  ("the longest", int(LONGEST["speed"]), {k: x for k, x in LONGEST.items() if k != "speed"}, {1920: 1, 1080: 2}))
        def edit(word, stale):
            parts = (["if (p.board.readouts.ship) p.board.readouts.ship.mode = {text: %s};" % json.dumps(word)] if word else []) \
                + (["p.board.readouts.stale = true;"] if stale else [])
            return "(p) => { if (p.board && p.board.readouts) { %s } return p; }" % " ".join(parts) if parts else "null"
        # LONGEST's ship moves its VTOL within one stay first, so its states draw the VTOL row (TM-19)
        ironclad = {k: x for k, x in LONGEST.items() if k not in ("speed", "balance")}
        self.vtol_out_first(2091, **ironclad)
        self.assertIn("VTOL", self.seat_until(2092, **ironclad)["band"]["order"])
        drawn, gave = [], set()
        for what, speed, kw, want in states:
            for word in words:
                for stale in (True, False):          # fresh last: the state's own balance is the last drawn
                    self.shape(1920, 1080, "on")
                    self.page.js("window.__edit = %s" % edit(word, stale))
                    # a new message for each pass: the balance one lower than the state's own for FRACTURE, two for stale
                    balance = kw.get("balance", H.STREAM_BALANCE) - (1 if word else 0) - (2 if stale else 0)
                    self.scene.stream.seat(speed=float(speed), power=_power_all(), **dict(kw, balance=balance))
                    mode = ("document.querySelector('#band .rd--mode > .rd__v').classList.contains('rd__v--none')" if word is None else
                            "document.querySelector('#band .rd--mode .rd__t').textContent === %s" % json.dumps(word))
                    qt = "!document.querySelector('#band .rd__qt').hidden" if "qt" in kw else "document.querySelector('#band .rd__qt').hidden"
                    self.until("(() => { const n = document.querySelector('#band .rd__n'); return !!n && n.textContent === %s"
                               " && document.getElementById('s-bal').textContent === %s && %s && %s"
                               " && document.getElementById('band').classList.contains('is-stale') === %s; })()"
                               % (json.dumps("{:,}".format(speed)), json.dumps("{:,}".format(balance)), mode, qt, json.dumps(stale)),
                               "%s, %s, %s" % (what, word, "stale" if stale else "fresh"))
                    if want is None:
                        continue
                    drawn.append((what, word, stale))
                    for w, h, term in FOUR_SHAPES:
                        self.shape(w, h, term)
                        b = self.band()["band"]
                        lines = self.page.js(BAND_LINES)
                        tag = "%s, MODE %s, %s, %dx%d %s: %s" % (what, word or "the dash", "stale" if stale else "fresh", w, h, term, lines)
                        per = 52 if w == 1920 else 48
                        self.assertEqual(b["cells"]["Mode"]["v"], word or "–", tag)
                        self.assertEqual(lines["tops"], want[w], tag)
                        self.assertLessEqual(abs(b["height"] - (want[w] * per + 1)), 1.5, tag)
                        self.assertEqual([k for k, c in b["cells"].items() if c["cut"]], [], tag)
                        self.assertEqual(lines["first_left"], 40 if w == 1920 else 36, "the first cell's words line up with the strip's: %s" % tag)
                        if not stale:
                            self.assertIsNone(b["key"], "fresh: no key at all (T221): %s" % tag)
                            continue
                        self.assertEqual((b["key"]["text"], b["key"]["icons"]), ("No new readings", ["#i-warn"]), tag)
                        self.assertEqual(lines["key"], lines["last"], "the key never takes a line of its own: %s" % tag)
                        if b["key"]["cut"]:
                            self.assertEqual(b["key"]["ell"], "ellipsis", tag)
                        # F3: words only with room for at least "NO NEW..."; else the triangle alone, or nothing
                        if lines["key_w"] > 142:
                            self.assertTrue(lines["words"] and lines["words_w"] >= 87, "the key's words: %s" % tag)
                            gave.add("words")
                        else:
                            self.assertFalse(lines["words"], "no lone letter: the triangle alone: %s" % tag)
                            self.assertEqual(lines["icon"], lines["key_w"] > 44, "the triangle, or nothing at all: %s" % tag)
                            gave.add("triangle" if lines["icon"] else "nothing")
                        if lines["words"]:
                            self.assertEqual(lines["text_right"], 40 if w == 1920 else 36, "the key's words end at --pad: %s" % tag)
        self.assertEqual((len(drawn), {w for _, w, _ in drawn}, {s for _, _, s in drawn}), (2 * 2 * 11, {None, "FRACTURE"}, {True, False}),
                         "every pinned state with the dash and with FRACTURE, stale and fresh: %s" % drawn)
        # words and the triangle alone each seen (T221's run: no pinned state leaves the stale key 44 px or
        # less any more, so "nothing" is checked when it comes; its rule is held as text, ShipBand)
        self.assertLessEqual({"words", "triangle"}, gave, "the stale key's widths: the checks prove something")
        self.page.js("window.__edit = null")
        b = self.band()
        self.assertEqual(b["bal"]["text"], "999,999,999,999")
        self.assertEqual(b["ship"], "Drake Ironclad Assault")
        self.assertEqual((b["band"]["cells"]["Speed"]["v"], b["band"]["cells"]["Decoy"]["v"], b["band"]["cells"]["Noise"]["v"]),
                         ("1,888", "188", "188"), "LONGEST's digits (review T136, F2)")
        self.assertEqual(b["band"]["order"], ["Mode", "Flight", "Hull", "H2", "Speed", "Gear", "VTOL", "Lights", "LAMP", "Pwr", "IFCS", "Decoy", "Noise"])
        self.assertEqual((b["band"]["cells"]["H2"]["qt"]["v"], b["band"]["cells"]["Lights"]["v"], b["band"]["cells"]["LAMP"]["v"]),
                         ("100%", "Off", "Off"), "the longest words of the three cells")
        for w, h, term in FOUR_SHAPES:
            self.shape(w, h, term)
            rows = self.page.js(STRIP_ORDER)
            tops = sorted({r[0] for r in rows})
            self.assertEqual([[r[2] for r in rows if r[0] == t] for t in tops], STRIP_WITH_BALANCE[(w, h)], "%dx%d %s" % (w, h, term))
            self.assertEqual(self.page.js(STRIP_FAULTS), [], "%dx%d %s" % (w, h, term))
        for w, h, term in ((1554, 900, "off"), (1700, 900, "off"), (1799, 900, "off"), (1800, 900, "off"), (1919, 900, "off"),
                           (1280, 720, "on"), (980, 1300, "off")):
            self.shape(w, h, term)
            self.assertEqual(self.page.js(STRIP_FAULTS), [], "%dx%d %s" % (w, h, term))
            if (w, h) in STRIP_WITH_BALANCE:
                rows = self.page.js(STRIP_ORDER)
                tops = sorted({r[0] for r in rows})
                self.assertEqual([[r[2] for r in rows if r[0] == t] for t in tops], STRIP_WITH_BALANCE[(w, h)], "%dx%d %s" % (w, h, term))
        # the service's largest balance (16 digits): at 1800 to 1840 px the fixed cells overflow; nothing is
        # drawn over another cell and the balance is never cut (review T100)
        self.seat_until(1237, **dict({k: v for k, v in LONGEST.items() if k != "speed"}, balance=10 ** 15))
        self.assertEqual(self.band()["bal"]["text"], "1,000,000,000,000,000")
        for w in range(1800, 1841, 10):
            self.shape(w, 900, "off")
            faults = self.page.js(STRIP_FAULTS)
            self.assertEqual([f for f in faults if not f.startswith("cut si si--state") and not f.startswith("cut si si--session")
                              and not f.startswith("cut si si--ship")], [], "%d wide: %s" % (w, faults))

    # T202 (the lead's decision, 2026-12-02, under DECISIONS TM-8): the band's figures are tabular, so
    # the cells after Speed hold still while the speed's digits change within one length, as they do
    # every second in flight, and the counts' cell while the counts change. Proportional (44208af)
    # they moved up to 10.08 px from 1,000 to 1,111 m/s, 7.25 px from 100 to 111, and 14.5 px (the key)
    # from 100 / 100 to 111 / 111 counts (T202's shift probe). A change of length (999 -> 1,000) still
    # moves them, figures of either kind. Portrait first; each step waits on its own balance and counts.
    def test_the_cells_after_speed_hold_still_as_its_digits_change(self):
        cells = r"""(() => { const band = document.getElementById('band'), br = band.getBoundingClientRect();
          return Array.from(band.children).filter((c) => c.getClientRects().length).map((c) => {
            const r = c.getBoundingClientRect();
            return [c.classList.contains('rd--key') ? 'key' : c.querySelector('.rd--fight > .rd__row:not([hidden]) > .rd__k, :scope > .rd__k').textContent,
                    r.left - br.left, r.top - br.top, r.width]; }); })()"""
        figs = ("Array.from(document.querySelectorAll('#band .rd__v--num')).filter((n) => n.getClientRects().length > 0)"
                ".map((n) => [n.textContent, getComputedStyle(n).fontVariantNumeric])")
        kw = dict(entity="TEST_Golem_202", fuel=0.9964, gear="RETRACTED", qt=0.42)
        series = (("speed", "Speed", [(s, 96) for s in (100, 111, 144, 188, 999)]),
                  ("speed", "Speed", [(s, 96) for s in (1000, 1111, 1444, 1888)]),
                  ("counts", "Pwr", [(1887, c) for c in (100, 111, 144, 188)]))
        balance = [H.STREAM_BALANCE + 2020000]
        seen = {}
        for kind, anchor, steps in series:
            for speed, count in steps:
                self.shape(1080, 1920, "on")
                balance[0] += 1
                self.scene.stream.seat(speed=float(speed), power=_power_all(), balance=balance[0], cm=(count, count), **kw)
                self.until("(() => { const n = document.querySelector('#band .rd__n'), d = document.querySelector('#band .rd--cm > .rd__v');"
                           " return !!n && n.textContent === %s && !!d && d.textContent === %s"
                           " && document.getElementById('s-bal').textContent === %s; })()"
                           % (json.dumps("{:,}".format(speed)), json.dumps(str(count)), json.dumps("{:,}".format(balance[0]))),
                           "%d m/s, %d / %d" % (speed, count, count))
                for w, h in ((1080, 1920), (1920, 1080)):
                    self.shape(w, h, "on")
                    tag = "%d m/s, %d / %d, %dx%d" % (speed, count, count, w, h)
                    shown = self.page.js(figs)
                    self.assertEqual(len(shown), 6, "speed, the hull, H2, QT and the two counts: %s: %s" % (tag, shown))
                    self.assertEqual({f for _, f in shown}, {"tabular-nums"}, "%s: %s" % (tag, shown))
                    got = self.page.js(cells)
                    names = [c[0] for c in got]
                    after = {c[0]: (round(c[1], 2), round(c[2])) for c in got[names.index(anchor) + 1:]}
                    # after Pwr, the counts' one cell alone (its place and its width): the fresh band draws no key since T221
                    self.assertGreaterEqual(len(after), 2 if anchor == "Speed" else 1, tag)
                    self.assertNotIn("key", after, tag)
                    first = seen.setdefault((kind, len("{:,}".format(speed)), w), (tag, after))
                    self.assertEqual(after, first[1], "the cells after %s moved: %s against %s" % (anchor, tag, first[0]))
        self.assertEqual(len(seen), 6, "three series in two shapes")

    # 5. nothing under 18 px with the band shown
    def test_nothing_under_18_px_with_the_band(self):
        self.vtol_out_first(2093, **{k: v for k, v in LONGEST.items() if k != "speed"})
        b = self.seat_until(int(LONGEST["speed"]), **{k: v for k, v in LONGEST.items() if k != "speed"})
        self.assertIn("VTOL", b["band"]["order"], "the longest band, its VTOL row included (TM-19)")
        problems = []
        for w, h, term in FOUR_SHAPES + ((1280, 720, "on"), (1280, 720, "off"), (980, 1300, "on"), (980, 1300, "off")):
            self.shape(w, h, term)
            problems += ["%dx%d %s: %s" % (w, h, term, x) for x in self.page.js(SMALL_TYPE)]
        self.assertEqual(problems, [])
        self.assertGreater(self.page.js("document.querySelectorAll('#band .rd').length"), 8, "the walk saw the band")

    # 8. the views still fit with the band
    def test_mining_combat_and_now_still_fit_with_the_band(self):
        self.vtol_out_first(2094, **{k: v for k, v in LONGEST.items() if k != "speed"})
        b = self.seat_until(int(LONGEST["speed"]), **{k: v for k, v in LONGEST.items() if k != "speed"})
        self.assertIn("VTOL", b["band"]["order"], "the longest band, its VTOL row included (TM-19)")
        for name in ("mining", "combat", "now"):
            self.pick(name)
            for w, h, term in FOUR_SHAPES:
                self.shape(w, h, term)
                over = self.page.js("(() => { const v = document.getElementById('view'); return [v.classList.contains('is-over'),"
                                    " v.scrollHeight - v.clientHeight, v.scrollWidth - v.clientWidth]; })()")
                self.assertEqual(over[0], False, "%s %dx%d %s: is-over" % (name, w, h, term))
                self.assertLessEqual(max(over[1:]), 1, "%s %dx%d %s overflows: %s" % (name, w, h, term, over))

    def test_the_band_takes_its_room_from_the_view(self):
        """The band appearing and going changes the view region's height by the band's (the region's
        ResizeObserver then fits it again), and the alerts' place and the feed stay where they are."""
        self.seat_until(611)
        view_h = "document.getElementById('view').getBoundingClientRect().height"
        with_band = self.page.js(view_h)
        band_h = self.band()["band"]["height"]
        self.scene.stream.foot()
        self.until("document.getElementById('band').getClientRects().length === 0", "on foot", 10)
        time.sleep(0.3)
        without = self.page.js(view_h)
        self.assertAlmostEqual(without - with_band, band_h, delta=1.5)

    # 9. both looks
    def test_each_color_is_its_token_s_in_both_looks(self):
        from scdash import theme
        self.seat_until(733, fuel=0.08, coupled=False, power=("powerplants",), qt=0.08, lights=True)
        colors = r"""(() => {
          const c = (sel, pse) => getComputedStyle(document.querySelector(sel), pse || null);
          return { label: c('#band .rd--speed .rd__k').color, value: c('#band .rd--speed .rd__v').color,
                   amber: c('#band .rd--flight .rd__v').color, red: c('#band .rd--h2 .rd__v').color,
                   lamp: c('#band .lamp:not(.lamp--off)', '::before').backgroundColor,
                   off: c('#band .lamp--off', '::before').backgroundColor,
                   qt_red: c('#band .rd__qt .rd__v').color, lights: c('#band .rd--lights .rd__v').color,
                   lights_label: c('#band .rd--lamp .rd__k').color }; })()"""
        tokens = {"label": "--c-text-3", "value": "--c-text", "amber": "--c-warn", "red": "--c-bad", "lamp": "--c-accent",
                  "qt_red": "--c-bad", "lights": "--c-text", "lights_label": "--c-text-3"}
        seen = {}
        try:
            for look in ("dark", "light"):
                conf = {"keepalive_seconds": 2, "terminal": {"enabled": True}, "theme": {"base": "0,0,255", "appearance": look}}
                (self.scene.inst.data / "config.json").write_text(json.dumps(conf), encoding="utf-8")
                rgb = theme.parse_base("0,0,255")
                rev = theme.sheet(theme.derive(rgb)["tokens"], theme.derive(rgb, theme.LIGHT)["tokens"], look)[0]
                self.until("%s === %s" % (APPLIED, json.dumps(rev)), "the %s look" % look, 15)
                time.sleep(0.2)
                got = self.page.js(colors)
                want = self.page.js(PROBE % json.dumps(sorted(set(tokens.values()))))
                for part, tok in tokens.items():
                    self.assertEqual(got[part], want[tok], "%s look: %s is not %s" % (look, part, tok))
                self.assertEqual(got["off"], "rgba(0, 0, 0, 0)", "an off lamp's square is empty")
                seen[look] = got
                # stale: the key's words keep at least 3:1 against the band (review T100: 2.35 and 2.11 when dimmed)
                self.scene.stream.silent()
                self.until("document.getElementById('band').classList.contains('is-stale')", "stale in the %s look" % look, 10)
                k = self.page.js(KEY_CONTRAST)
                self.assertGreaterEqual(k["ratio"], 3, "%s look: the stale key's contrast %s" % (look, k))
                self.scene.stream.resume()
                self.until("!document.getElementById('band').classList.contains('is-stale')", "fresh again", 10)
        finally:
            conf = {"keepalive_seconds": 2, "terminal": {"enabled": True}}
            (self.scene.inst.data / "config.json").write_text(json.dumps(conf), encoding="utf-8")
        for part in tokens:
            self.assertNotEqual(seen["dark"][part], seen["light"][part], "%s is the same in both looks" % part)

    # 10. a speed that changes every second: the same nodes, the row not rebuilt
    def test_a_speed_that_changes_every_second_rebuilds_nothing(self):
        self.seat_until(901)
        self.page.js(r"""(() => {
          const band = document.getElementById('band');
          window.__marks = Array.from(band.querySelectorAll('*')).filter((n) => !(n instanceof SVGElement && n.tagName !== 'svg'));
          window.__marks.forEach((n) => { n.__mark = 1; });
          window.__speeds = new Set();
          window.__rows = 0;
          new MutationObserver((rs) => { window.__rows += rs.reduce((k, r) => k + r.addedNodes.length + r.removedNodes.length, 0); })
            .observe(band, { childList: true });
          window.__speedWatch = setInterval(() => window.__speeds.add(document.querySelector('#band .rd__n').textContent), 100);
        })()""")
        st = self.scene.stream
        t0 = time.monotonic()
        k = 0
        while time.monotonic() - t0 < 5:
            st.seat(speed=float(910 + k), power=_power_all())
            k += 1
            time.sleep(1.0)
        time.sleep(1.5)
        got = self.page.js("(() => { clearInterval(window.__speedWatch); const band = document.getElementById('band');"
                           " const now = Array.from(band.querySelectorAll('*')).filter((n) => !(n instanceof SVGElement && n.tagName !== 'svg'));"
                           " return { speeds: window.__speeds.size, rows: window.__rows, kept: window.__marks.every((n) => n.__mark === 1 && band.contains(n)),"
                           " same: now.length === window.__marks.length && now.every((n) => n.__mark === 1) }; })()")
        self.assertGreaterEqual(got["speeds"], 4, "the speed changed on the page: %s" % got)
        self.assertEqual(got["rows"], 0, "cells added or removed: %s" % got)
        self.assertTrue(got["kept"] and got["same"], "the band's nodes were replaced: %s" % got)

    # 11. the banner and the rig reference
    def test_the_banner_hides_the_band_and_the_rig_reference_keeps_it(self):
        self.seat_until(1101)
        self.page.js("window.__es.hush = 'all'")
        self.until("!document.getElementById('offline').hidden", "the banner", 15)
        self.assertEqual(self.page.js("document.getElementById('band').getClientRects().length"), 0, "the band under the banner")
        self.page.js("window.__es.hush = null")
        self.until("document.getElementById('offline').hidden && document.getElementById('band').getClientRects().length > 0",
                   "the banner down", 20)
        self.pick("reference")
        self.assertIsNotNone(self.band()["band"], "the band with the rig reference open")

    # 12. a block the service would never send
    def test_a_block_the_service_would_never_send(self):
        self.flowing(1201)
        # back: the band drawn again with a fresh speed (a case that hid it must not leave the next case
        # passing on its state before the edited message arrives)
        fresh = ("(() => { const n = document.querySelector('#band .rd__n'); return !!n && /^1,20[123]$/.test(n.textContent)"
                 " && document.getElementById('band').getClientRects().length > 0 && !document.querySelector('#band .rd--pwr .rd__v--none:not([hidden])'); })()")
        cases = [
            ("a string", "(p) => { p.board.readouts = 'x'; return p; }", "no band", None),
            ("an array", "(p) => { p.board.readouts = [1, 2]; return p; }", "no band", None),
            ("ship a number", "(p) => { p.board.readouts = Object.assign({}, p.board.readouts, { ship: 5 }); return p; }", "no band", "918,273,645,546"),
            ("ship an array", "(p) => { p.board.readouts.ship = [p.board.readouts.ship]; return p; }", "no band", "918,273,645,546"),
            ("no balance", "(p) => { p.board.readouts.balance = null; return p; }", "band", None),
            ("a balance of 2,000 characters", "(p) => { p.board.readouts.balance = '9'.repeat(2000); return p; }", "band", "–"),
            ("a balance that is a number", "(p) => { p.board.readouts.balance = 5; return p; }", "band", "–"),
        ]
        for what, fn, band, bal in cases:
            self.page.js("window.__edit = %s" % fn)
            want_band = "> 0" if band == "band" else "=== 0"
            want_bal = ("document.getElementById('b-bal').getClientRects().length === 0" if bal is None else
                        "document.getElementById('s-bal').textContent === %s" % json.dumps(bal))
            self.until("document.getElementById('band').getClientRects().length %s && %s" % (want_band, want_bal), what, 5)
            self.assertTrue(self.page.js("document.querySelectorAll('#view-host > .blk').length > 0"), "%s: the view" % what)
            self.assertEqual(self.page.js("document.getElementById('s-state').textContent"), "In game", "%s: the strip" % what)
            self.page.js("window.__edit = null")
            self.until(fresh + " && document.getElementById('s-bal').textContent === '918,273,645,546'", "back from %s" % what, 5)
        # inside the ship part: fuel.fill a text, power an object, a figure that is not one, a word too long, VTOL a number
        self.edited("(p) => { const s = p.board.readouts.ship; s.fuel = { text: '99%', fill: '0.5', tone: null }; s.power = { main: true };"
                    " s.decoys = '<b>9</b>'; s.noise = 7; s.gear = { text: 'x'.repeat(400), tone: 'warn' }; s.vtol = 3;"
                    " s.speed = { text: '1236', unit: 'm/s' }; s.flight = 'Coupled'; return p; }",
                    "document.querySelector('#band .rd--pwr .rd__v--none') && document.querySelector('#band .rd--pwr .rd__v--none').getClientRects().length > 0",
                    "a ship part the service would never send")
        c = self.band()["band"]["cells"]
        self.assertEqual(c["H2"]["fill"], "0", "a fill that is a text")
        self.assertEqual(c["H2"]["v"], "99%")
        self.assertEqual(c["Pwr"]["lamps"], [], "power an object: no lamps")
        self.assertEqual(c["Pwr"]["v"], "–")
        self.assertEqual((c["Decoy"]["v"], c["Noise"]["v"], c["Gear"]["v"], c["Flight"]["v"]), ("–", "–", "–", "–"))
        self.assertEqual((c["Gear"]["cls"], c["VTOL"]["v"]), ("rd rd--gear", "–"))
        self.assertEqual(c["Speed"]["v"], "–", "a figure without its separator is not the payload's")
        # no fuel text: an empty meter whatever the fill, and no tone
        self.edited("(p) => { p.board.readouts.ship.fuel = { text: null, fill: 0.7, tone: 'bad' }; return p; }",
                    "document.querySelector('#band .rd--h2 .rd__v').textContent === '–'", "a fill with no fuel text")
        c = self.band()["band"]["cells"]["H2"]
        self.assertEqual((c["fill"], c["cls"], c["none"]), ("0", "rd rd--h2", True))
        # a fill over 1 is held to 1; a power list of five is not four lamps
        self.edited("(p) => { const s = p.board.readouts.ship; s.fuel = { text: '99%', fill: 7, tone: null };"
                    " s.power = s.power.concat([{ label: 'Aux', on: true }]); return p; }",
                    "document.querySelector('#band .rd--h2 .meter').style.getPropertyValue('--v') === '1'", "a fill of 7")
        c = self.band()["band"]["cells"]
        self.assertEqual((c["Pwr"]["lamps"], c["Pwr"]["v"]), ([], "–"), "five lamps: a dash")
        # T135: lights and LAMP not a word object, a QT block of the wrong type, and a QT "0%" (an empty tank)
        self.edited("(p) => { const s = p.board.readouts.ship; s.lights = 'On'; s.lamp = { text: 'x'.repeat(400), tone: 'warn' };"
                    " s.qt_fuel = 5; return p; }",
                    "!document.querySelector('#band .rd__qt').hidden && document.querySelector('#band .rd--lights .rd__v').textContent === '–'",
                    "lights, LAMP and QT the service would never send")
        c = self.band()["band"]["cells"]
        self.assertEqual((c["Lights"]["v"], c["Lights"]["none"], c["LAMP"]["v"], c["LAMP"]["cls"]), ("–", True, "–", "rd rd--lamp"))
        q = c["H2"]["qt"]
        self.assertEqual((q["v"], q["none"], q["fill"]), ("–", True, "0"), "a QT that is a number: a dash")
        self.edited("(p) => { p.board.readouts.ship.qt_fuel = { text: '1%', fill: 0.004, tone: 'bad' }; return p; }",
                    "document.querySelector('#band .rd__qt .rd__v').textContent === '1%'", "a QT of 1%")
        c = self.band()["band"]["cells"]["H2"]["qt"]
        self.assertEqual((c["cls"], c["fill"]), ("rd__qt rd--bad", "0.004"))
        # cut again on Dec 19, 2026 (T1056): a 0 % was a dash with no tone while a 0 was "not sent"; by plan
        # T1049's ruling a fuel of exactly 0 with the engines on is an empty tank, so QT draws it as H2 does
        self.edited("(p) => { p.board.readouts.ship.qt_fuel = { text: '0%', fill: 0, tone: 'bad' }; return p; }",
                    "document.querySelector('#band .rd__qt .rd__v').textContent === '0%'", "a QT of 0%")
        c = self.band()["band"]["cells"]["H2"]["qt"]
        self.assertEqual((c["v"], c["none"], c["fill"], c["cls"]), ("0%", False, "0", "rd__qt rd--bad"), "an empty tank: 0% in red, an empty meter")
        self.edited("(p) => { p.board.readouts.ship.qt_fuel = null; return p; }",
                    "document.querySelector('#band .rd__qt').hidden", "QT null: no row")
        self.assertEqual(self.page.js("window.__guard"), {"markup": [], "csp": []})

    def test_no_strip_cell_paints_over_another(self):
        """The reference table's longest name (53 characters on 5.0), with "Quantum travel" and "other order" put
        in by EDIT: the fixed cells take the place's room at 1920 px, and its label is cut, not drawn
        over the balance's (review T100). Cells cut short here were cut before the balance too, and the
        session's label, squeezed with them, is drawn past its cell at 1920 (seen 2026-11-30, T032's fix
        round; not this fix's: the lead's)."""
        st = self.scene.stream
        st.play([st.seated_message(balance=10 ** 15, speed=float(1501 + i % 3), cls="CRUS_Starfighter_Inferno_Collector_Military", entity="TEST_Cat_1", fuel=0.9964,
                                   power=_power_all()) for i in range(14)])
        self.until("document.getElementById('s-ship').textContent === 'Crusader Ares Star Fighter Inferno Wikelo War Special'"
                   " && document.getElementById('band').getClientRects().length > 0", "the long name")
        self.edited("(p) => { p.board.strip.state = 'Quantum travel'; p.board.strip.tone = 'quantum';"
                    " if (p.state.preflight) p.state.preflight.order = 'differs'; return p; }",
                    "document.getElementById('s-state').textContent === 'Quantum travel'"
                    " && !document.getElementById('s-sticks-note').hidden", "Quantum travel, other order")
        for w, h, term in ((1920, 1080, "off"), (1920, 1080, "on"), (1840, 900, "off"), (1800, 900, "off")):
            self.shape(w, h, term)
            faults = self.page.js(STRIP_FAULTS)
            mine = [f for f in faults if f.startswith(("paint si si--loc", "paint label out of its cell si si--loc", "cut si si--bal", "overlap"))]
            self.assertEqual(mine, [], "%dx%d %s: %s" % (w, h, term, faults))

    def test_no_strip_text_paints_past_its_box(self):
        """Every element of the strip, in every cell (the clock's and the switcher's too): no text wider
        than a box that does not clip it, nothing outside its cell with nothing on the way clipping it,
        no two cells overlapping (T142, item 3). The texts: "Quantum travel", "other order", a place of
        43 and of 53 characters, the table's longest ship (43), and the widest clock ("12:58 PM"), with
        the balance and without it, from 1048 px (two rows) through the one-row widths. Found by review
        T100: the session's label painted past its cell at 1800 to 1890 px (43 characters) and at 1920
        (53), and at 1048 px the clock painted over the state; without the balance, from 1554 px the
        switcher's buttons and the joysticks' note left their cells. A text cut short ends in an
        ellipsis and keeps its whole text as its title."""
        st = self.scene.stream
        st.play([st.seated_message(balance=10 ** 11, speed=float(1501 + i % 3), fuel=0.9964, power=_power_all()) for i in range(14)])
        self.until("document.getElementById('b-bal').getClientRects().length > 0", "the balance")
        long_texts = ("p.board.strip.state = 'Quantum travel'; p.board.strip.tone = 'quantum';"
                      " if (p.state.preflight) p.state.preflight.order = 'differs';"
                      " p.board.strip.where = { text: %s }; p.board.strip.ship = { text: %s };")
        for place in (STRIP_PLACE_43, STRIP_PLACE_53):
            for bal in (True, False):
                fn = "(p) => { %s %s return p; }" % (long_texts % (json.dumps(place), json.dumps(STRIP_SHIP_43)),
                                                     "" if bal else "p.board.readouts = null;")
                self.edited(fn, "document.getElementById('s-loc').textContent === %s && document.getElementById('b-bal')"
                                ".getClientRects().length %s" % (json.dumps(place), "> 0" if bal else "=== 0"),
                            "%d characters, balance %s" % (len(place), bal))
                for w, h in STRIP_WIDTHS:
                    self.shape(w, h, "off")
                    got = self.page.js(STRIP_PAINT % json.dumps("12:58 PM"))
                    tag = "%d characters, balance %s, %dx%d" % (len(place), bal, w, h)
                    self.assertEqual(got["faults"], [], tag)
                    self.assertEqual(got["untitled"], [], "cut short without its whole text as the title: " + tag)
        self.assertEqual(self.page.js("document.getElementById('s-state').title"), "Quantum travel")

    def test_the_strip_keeps_two_rows_from_1000_px(self):
        """From 1000 px the strip is two rows, with the balance, a long state and "other order": the state
        and the joysticks take the rest of row one up to their own width (`flex: 100 1 96px; max-width:
        max-content`), so the row never wraps. Without that rule it wrapped to three rows at 1000 to
        1090 px in 65 of 106 shapes, and no test saw it (T149, review T147 F4)."""
        st = self.scene.stream
        st.play([st.seated_message(balance=10 ** 11, speed=float(1501 + i % 3), fuel=0.9964, power=_power_all()) for i in range(14)])
        self.until("document.getElementById('b-bal').getClientRects().length > 0", "the balance")
        for state, tone in (("Quantum travel", "quantum"), ("Preflight failed", "bad")):
            fn = ("(p) => { p.board.strip.state = %s; p.board.strip.tone = %s; if (p.state.preflight) p.state.preflight.order = 'differs';"
                  " p.board.strip.where = { text: %s }; p.board.strip.ship = { text: %s }; return p; }"
                  % (json.dumps(state), json.dumps(tone), json.dumps(STRIP_PLACE_53), json.dumps(STRIP_SHIP_43)))
            self.edited(fn, "document.getElementById('s-state').textContent === %s && !document.getElementById('s-sticks-note').hidden"
                            " && document.getElementById('b-bal').getClientRects().length > 0" % json.dumps(state), state)
            for w, h in [(w, 900) for w in range(1000, 1104, 8)] + [(1000, 1600), (1048, 1600)]:
                self.shape(w, h, "off")
                rows = self.page.js(STRIP_ROWS)
                self.assertEqual(rows, 2, "%s, %dx%d: the strip in %d rows" % (state, w, h, rows))

    def test_the_key_only_when_stale_checked_or_not(self):
        """T221 (the user, 2026-12-03): the key is "No new readings" while stale and nothing while fresh,
        whatever `verified` says; until then a fresh block not verified drew "Not yet checked in a ship"
        with a ring."""
        self.flowing(1301)
        for verified in (False, True, False):
            v = json.dumps(verified)
            self.edited("(p) => { p.board.readouts.verified = %s; return p; }" % v,
                        "!!document.querySelector('#band .rd--key') && document.querySelector('#band .rd--key').getClientRects().length === 0"
                        " && !document.getElementById('band').classList.contains('is-stale')", "verified %s and fresh" % v)
            self.assertIsNone(self.band()["band"]["key"], "verified %s and fresh" % v)
            self.edited("(p) => { p.board.readouts.verified = %s; p.board.readouts.stale = true; return p; }" % v,
                        "document.getElementById('band').classList.contains('is-stale')", "verified %s and stale" % v)
            key = self.band()["band"]["key"]
            self.assertEqual((key["text"], key["icons"]), ("No new readings", ["#i-warn"]), "verified %s and stale" % v)

    # Stage M3: the MODE cell, the band's first. Its master part comes from the stream; the operator
    # part from the rig, which a test instance never reads (riginput is fenced and off), so the
    # operator's words reach the page through EDIT, as the service would send them.
    def test_the_mode_cell(self):
        import test_readouts as rd
        mode = "document.querySelector('#band .rd--mode > .rd__v .rd__t').textContent === %s"
        c = self.seat_until(611)["band"]["cells"]["Mode"]
        self.assertEqual((c["v"], c["none"], c["cls"], c["icon"], c["cut"]), ("–", True, "rd rd--mode", False, False),
                         "no warning lights sent: no master word, the band's dimmed dash")
        self.scene.stream.seat(speed=612.0, power=_power_all(), annun=rd.lights(qdrv="OFF"))
        self.until(mode % json.dumps("SCM"), "SCM: the quantum drive's light off, the shields powered")
        self.scene.stream.seat(speed=613.0, power=("powerplants", "engines"), annun=rd.lights(qdrv="NOMINAL"))
        self.until(mode % json.dumps("NAV"), "NAV: the light lit, the shields off, the engines on")
        b = self.band()["band"]
        self.assertEqual((b["order"][0], b["cells"]["Mode"]["none"], b["cells"]["Mode"]["cls"]), ("Mode", False, "rd rd--mode"))
        self.flowing(1501)
        # T218's words too (NAV/QTM, SCM/?, NAV/?, "?", QTM): each fits where FRACTURE, the widest, fits
        for text in ("SCM/GUN", "SCM/MSL", "NAV/SCN", "MINING", "FRACTURE", "EXTRACT", "SALVAGE", "GUN", "NAV",
                     "NAV/QTM", "SCM/?", "NAV/?", "?", "QTM"):
            self.edited("(p) => { p.board.readouts.ship.mode = {text: %s, master: null, operator: null}; return p; }" % json.dumps(text),
                        mode % json.dumps(text), text)
            c = self.band()["band"]["cells"]["Mode"]
            self.assertEqual((c["v"], c["none"], c["cls"], c["icon"], c["cut"]), (text, False, "rd rd--mode", False, False), text)
        # never a tone, never the triangle, whatever the block says; Flight's amber, on the row under it in
        # the same cell (M3's rework), stays Flight's: MODE's word keeps the plain ink
        self.edited("(p) => { p.board.readouts.ship.mode = {text: 'SCM/GUN', tone: 'warn'}; p.board.readouts.ship.flight.tone = 'warn'; return p; }",
                    "document.querySelector('#band .rd--flight').classList.contains('rd--warn')", "a tone in the block")
        b = self.band()["band"]
        c = b["cells"]["Mode"]
        self.assertEqual((c["v"], c["cls"], c["icon"]), ("SCM/GUN", "rd rd--mode", False))
        self.assertEqual((b["order"][:2], b["cells"]["Flight"]["cls"], b["cells"]["Flight"]["row_of"]),
                         (["Mode", "Flight"], "rd__row rd--flight rd--warn", "Mode"), "MODE's row first, Flight's under it")
        ink = self.page.js("(() => { const c = (s) => getComputedStyle(document.querySelector('#band ' + s)).color;"
                           " return { mode: c('.rd--mode > .rd__v'), flight: c('.rd--flight > .rd__v'), speed: c('.rd--speed > .rd__v') }; })()")
        self.assertEqual(ink["mode"], ink["speed"], "MODE's word in the plain ink beside Flight's amber: %s" % ink)
        self.assertNotEqual(ink["flight"], ink["speed"], "Flight's word amber: %s" % ink)
        # a value the page does not take is the dimmed dash, and a null mode too
        for bad in ("x" * 25, 7, None, "", ["SCM"]):
            self.edited("(p) => { p.board.readouts.ship.mode = {text: %s}; return p; }" % json.dumps(bad),
                        "document.querySelector('#band .rd--mode > .rd__v').classList.contains('rd__v--none')", repr(bad))
            self.assertEqual(self.band()["band"]["cells"]["Mode"]["v"], "–", repr(bad))
            self.edited("(p) => { p.board.readouts.ship.mode = {text: 'NAV'}; return p; }", mode % json.dumps("NAV"), "back")
        for bad in ("null", "'SCM'", "[]"):
            self.edited("(p) => { p.board.readouts.ship.mode = %s; return p; }" % bad,
                        "document.querySelector('#band .rd--mode > .rd__v').classList.contains('rd__v--none')", bad)
            self.edited("(p) => { p.board.readouts.ship.mode = {text: 'NAV'}; return p; }", mode % json.dumps("NAV"), "back")
        # stale: dimmed with the band
        self.edited("(p) => { p.board.readouts.ship.mode = {text: 'SCM/GUN'}; p.board.readouts.stale = true; return p; }",
                    "document.getElementById('band').classList.contains('is-stale')", "stale")
        self.assertTrue(self.page.wait("getComputedStyle(document.querySelector('#band .rd--mode')).opacity === '0.45'", 2))

    # M3's rework (the user's choice AB): two cells of two rows in the H2 cell's
    # form. In each, the labels share a column and so do the words, the second row is under the first
    # inside the cell, and each row's tone is its own. With VTOL's row hidden the Gear cell is exactly as
    # wide as Gear alone in the flex form every word cell has ("How it will be attacked", 5).
    def test_the_two_row_cells(self):
        rows = r"""(() => { const R = (s) => { const n = document.querySelector('#band ' + s);
                       if (!n || !n.getClientRects().length) return null; const b = n.getBoundingClientRect();
                       return { l: b.left, t: b.top, r: b.right, b: b.bottom, w: b.width, h: b.height }; };
                     const ink = (s) => getComputedStyle(document.querySelector('#band ' + s)).color;
                     const gear = document.querySelector('#band .rd--gear');
                     const grid = gear.getBoundingClientRect().width;
                     gear.style.setProperty('display', 'flex');
                     const flex = gear.getBoundingClientRect().width;
                     gear.style.removeProperty('display');
                     return { mode: R('.rd--mode'), mode_k: R('.rd--mode > .rd__k'), mode_v: R('.rd--mode > .rd__v'),
                              flight_k: R('.rd--flight > .rd__k'), flight_v: R('.rd--flight > .rd__v'),
                              gear: R('.rd--gear'), gear_k: R('.rd--gear > .rd__k'), gear_v: R('.rd--gear > .rd__v'),
                              vtol_k: R('.rd--vtol > .rd__k'), vtol_v: R('.rd--vtol > .rd__v'), speed: R('.rd--speed'),
                              grid: grid, flex: flex,
                              ink: { mode: ink('.rd--mode > .rd__v'), flight: ink('.rd--flight > .rd__v'), gear: ink('.rd--gear > .rd__v'),
                                     vtol: ink('.rd--vtol > .rd__v'), speed: ink('.rd--speed > .rd__v') } }; })()"""

        def stacked(top, k, v, cell, tag):
            g = self.page.js(rows)
            self.assertAlmostEqual(g[k[1]]["l"], g[k[0]]["l"], delta=0.5, msg="the labels share a column: %s %s" % (tag, g))
            self.assertAlmostEqual(g[v[1]]["l"], g[v[0]]["l"], delta=0.5, msg="the words start at the same x: %s %s" % (tag, g))
            self.assertGreaterEqual(g[v[1]]["t"], g[v[0]]["b"] - 0.5, "the second row under the first: %s %s" % (tag, g))
            self.assertLessEqual(g[v[1]]["b"], g[cell]["b"] + 0.5, "inside the cell: %s %s" % (tag, g))
            self.assertGreaterEqual(g[v[0]]["t"], g[cell]["t"] - 0.5, "inside the cell: %s %s" % (tag, g))
            self.assertAlmostEqual(g[cell]["t"], g[top]["t"], delta=0.5, msg="on the line of the cell beside it: %s %s" % (tag, g))
            return g

        # a ship without VTOL: Gear one row, as wide as in the flex form (the M80: a class whose VTOL no
        # test here moves, as the service remembers every class whose VTOL moved, DECISIONS.md TM-17)
        b = self.seat_until(751, cls="ORIG_m80", entity="TEST_M80_rows_%d" % int(time.time()), gear="RETRACTED")
        self.assertNotIn("VTOL", b["band"]["order"])
        for w, h, term in FOUR_SHAPES:
            self.shape(w, h, term)
            g = stacked("speed", ("mode_k", "flight_k"), ("mode_v", "flight_v"), "mode", "no VTOL, %dx%d %s" % (w, h, term))
            self.assertAlmostEqual(g["grid"], g["flex"], delta=0.5, msg="the Gear cell as wide as Gear alone: %dx%d %s %s" % (w, h, term, g))
            self.assertIsNone(g["vtol_v"])
        # a VTOL ship: VTOL's row under Gear, each row's tone its own; its VTOL moves within the stay, so
        # the row is this test's own whatever ran before (DECISIONS.md TM-19)
        e = "TEST_Liberator_rows_%d" % int(time.time())
        self.vtol_out_first(7520, entity=e, gear="RETRACTED")
        self.assertIn("VTOL", self.seat_until(752, entity=e, vtol="RETRACTING", gear="RETRACTED")["band"]["order"])
        for w, h, term in FOUR_SHAPES:
            self.shape(w, h, term)
            stacked("speed", ("gear_k", "vtol_k"), ("gear_v", "vtol_v"), "gear", "VTOL, %dx%d %s" % (w, h, term))
        self.shape(1920, 1080, "on")
        g = self.page.js(rows)
        self.assertEqual((g["ink"]["gear"], g["ink"]["flight"]), (g["ink"]["speed"],) * 2, "VTOL amber alone: %s" % g)
        self.assertNotEqual(g["ink"]["vtol"], g["ink"]["speed"], "VTOL moving is amber: %s" % g)
        self.seat_until(753, entity=e, vtol="RETRACTED", gear="RETRACTING", coupled=False)
        g = self.page.js(rows)
        self.assertEqual(g["ink"]["vtol"], g["ink"]["speed"], "Gear's amber stays Gear's: %s" % g)
        self.assertNotEqual(g["ink"]["mode"], g["ink"]["flight"], "Flight's amber stays Flight's (MODE's dash dimmed, not amber): %s" % g)
        self.assertNotEqual(g["ink"]["gear"], g["ink"]["speed"])
        self.assertNotEqual(g["ink"]["flight"], g["ink"]["speed"])

    def test_nothing_drawn_outside_the_game_world(self):
        """At the main menu and while the game starts (view.rule "menu") and with no game (no_game)
        the block is left-over data (review T048): neither the band nor the balance."""
        self.flowing(1401)
        for rule in ("menu", "no_game"):
            self.edited("(p) => { p.board.view.rule = %s; return p; }" % json.dumps(rule),
                        "document.getElementById('band').getClientRects().length === 0"
                        " && document.getElementById('b-bal').getClientRects().length === 0", rule)
            self.page.js("window.__edit = null")
            self.until("document.getElementById('band').getClientRects().length > 0", "back from %s" % rule, 5)


@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class ReadoutsOnCombat(_StreamPage, unittest.TestCase):
    """7. samples/built_bounty.log (Combat with a bounty contract) with a played stream: with the band
    shown the hero holds the figures it holds without one, and no caption is cut, in the four shapes."""

    HERO = r"""Array.from(document.querySelectorAll('#view-host .act__hero .fig')).filter((f) => f.getClientRects().length)
      .map((f) => { const c = f.querySelector('.cap'); return [c ? c.textContent : null, (f.querySelector('.fig__num, .fig__name') || {}).textContent || null,
                    !!c && c.scrollWidth > c.clientWidth + 1]; })"""

    @classmethod
    def setUpClass(cls):
        cls.scene = Scene("built_bounty.log", terminal=True, stream=True, settings=CONTROLS_SHOWN)
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = Edge(find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url)
        cls.addClassCleanup(cls.page.close)
        if not cls.page.wait("document.getElementById('view-host').className === 'v v--combat'", 20):
            raise AssertionError("not the Combat view")

    def test_the_hero_keeps_its_figures_and_no_caption_is_cut(self):
        """In all four shapes. Until T108 (2026-11-30), in portrait with the terminal's region on (a band
        720 px high then), the ship band's 97 px were the room the tally needed: the fit dropped it
        (data-cut 4, before the controls' 3, the view's own order under a contract), a question for the
        user in T032's report. With the terminal's band a quarter of the page the tally keeps its place
        there too, and the view does not scroll."""
        self.assertIsNone(self.band()["band"], "no readings yet: the stream is silent")
        before = {}
        for w, h, term in FOUR_SHAPES:
            self.shape(w, h, term)
            before[(w, h, term)] = self.page.js(self.HERO)
        self.page.size(1920, 1080)
        self.seat_until(214, cls="ORIG_m80", entity="TEST_M80_1")
        self.assertEqual(self.page.js("document.getElementById('view-host').className"), "v v--combat")
        for w, h, term in FOUR_SHAPES:
            self.shape(w, h, term)
            got = self.page.js(self.HERO)
            st = self.page.js("(() => { const n = document.querySelector('#view-host > .act__hero');"
                              " const r = document.querySelector('#view-host .cbr');"
                              " return [n.classList.contains('is-cut'), n.dataset.cut,"
                              " document.getElementById('view').classList.contains('is-over'), !!r && !r.closest('.is-cut')]; })()")
            if st[0]:
                # stage CB2 part A: beside a contract the game's records stand (2.7), and the design gives
                # the tally way before them (4 in the design's order of giving way)
                self.assertEqual(st[1:], ["4", False, True], "%dx%d %s: the tally gave way for the records pane" % (w, h, term))
                continue
            self.assertEqual(st[:3], [False, "4", False], "%dx%d %s: the tally is kept and the view fits" % (w, h, term))
            self.assertTrue(got, "%dx%d %s: no hero" % (w, h, term))
            self.assertEqual([g[:2] for g in got], [g[:2] for g in before[(w, h, term)]], "%dx%d %s" % (w, h, term))
            self.assertEqual([g[0] for g in got if g[2]], [], "%dx%d %s: captions cut" % (w, h, term))
            self.assertNotIn("Decoys", [g[0] for g in got], "Combat draws no countermeasure figures")


# T221 (the user, 2026-12-03): the page shows what things do, never whether they were checked in a
# ship. What would draw such a marking anywhere on the page: the ring icon, the elements the old keys
# and marks were made of, and their words. The rig reference's Trial mark stays (a fact about the
# profile, the user's choice); its Flown and Unverified marks went.
CHECK_MARKS = r"""
(() => {
  const box = (n) => !!n && n.getClientRects().length > 0;
  const out = [];
  for (const u of document.querySelectorAll('svg use')) {
    const s = u.closest('svg');
    if ((u.getAttribute('href') || '') === '#i-ring' && box(s)) out.push('a ring in ' + (s.parentElement ? s.parentElement.className : '?'));
  }
  for (const sel of ['.ctl__key', '.ctl--unv', '.ctl__mark', '.unverified', '.fig__mark', '.unv', '.rmk--flown', '.rmk--unverified'])
    for (const n of document.querySelectorAll(sel)) out.push('an element ' + sel + (box(n) ? ', drawn' : ''));
  const words = ['not yet checked', 'not yet confirmed', 'not yet tested', 'not yet tried', 'unverified', 'flown',
                 "the project's record", 'checked in a ship', 'confirmed in a ship', 'checked against a real'];
  const regions = [['the band', document.getElementById('band')], ['the view', document.getElementById('view-host')],
                   ['the strip', document.querySelector('.strip')], ['the rig reference', document.querySelector('.rig')]];
  for (const [name, n] of regions) {
    const text = n && box(n) ? n.innerText.toLowerCase() : '';
    for (const w of words) if (text.includes(w)) out.push(name + ' says "' + w + '"');
  }
  return out;
})()
"""

# T221 (faults the README review T219 saw in the published images): a control's name and job, and
# Idle's figures' labels, are drawn whole: no text cut by a clamp or an ellipsis, none drawn out of its
# row, and a row's name never runs into its job. A row the view's fit dropped (and counted) is not drawn.
CUT_WORDS = r"""
(() => {
  const host = document.getElementById('view-host'), out = [];
  const shown = (n) => n.getClientRects().length > 0 && !n.closest('.is-cut');
  for (const n of host.querySelectorAll('.ctl__list dt, .ctl__list dd, .facts .fig__sub')) {
    if (!shown(n)) continue;
    if (n.scrollHeight > n.clientHeight + 1 || n.scrollWidth > n.clientWidth + 1) out.push('cut: ' + n.textContent);
    const cs = getComputedStyle(n);
    if (cs.textOverflow === 'ellipsis' && cs.whiteSpace === 'nowrap') out.push('one line with an ellipsis: ' + n.textContent);
  }
  for (const r of host.querySelectorAll('.ctl__item')) {
    if (!shown(r)) continue;
    const rb = r.getBoundingClientRect(), t = r.querySelector('dt').getBoundingClientRect(), d = r.querySelector('dd').getBoundingClientRect();
    if (t.left < rb.left - 1 || d.right > rb.right + 1 || t.bottom > rb.bottom + 1 || d.bottom > rb.bottom + 1) out.push('out of its row: ' + r.textContent);
    if (t.right > d.left + 1) out.push('its name runs into its job: ' + r.textContent);
  }
  return { cut: out, rows: Array.from(host.querySelectorAll('.ctl__item')).filter(shown).length,
           facts: Array.from(host.querySelectorAll('.facts .fig__sub')).filter(shown).length };
})()
"""


@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class ChecksAreNotDrawn(unittest.TestCase):
    """T221: no "not yet checked" marking anywhere on the page, in portrait 1080x1920 and landscape
    1920x1080, the terminal on and off, while the data behind each one still says "not checked" (so a
    marking drawn again shows); and every activity view's controls, and Idle's figures, drawn whole.
    Scenes: the band (run_a at MIC-L2 with a played stream, seated: `verified` false, MAIN unchecked),
    Mining, Salvage and (for the whole-words test, since review T231) Travel picked there; Combat (built_bounty: unverified rows, `kills_verified` false);
    Cargo (built_hauling: drop-offs `verified` false, the hauling note, the AP key's tap and the
    tractor row's trial); Idle (run_a after the quit, no game)."""

    SEEN = "(p) => { window.__seen = p; return p; }"

    @classmethod
    def setUpClass(cls):
        cls.edge = Edge(find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.scenes = {}

    def scene(self, key):
        """A scene and its page, made once for the class."""
        if key in self.scenes:
            return self.scenes[key]
        args = {"band": (("run_a.log",), dict(until="2026-11-27T00:03:10.000Z", plan=RUN_A_PLAN, stream=True,
                                              settings={"keepalive_seconds": 2})),
                "combat": (("built_bounty.log",), dict(until="2026-11-28T03:10:00.000Z")),
                "cargo": (("built_hauling.log",), dict(until="2026-11-28T02:20:00.000Z")),
                "idle": (("run_a.log",), dict(game=False))}[key]
        kw = dict(args[1], settings=dict(CONTROLS_SHOWN, **args[1].get("settings", {})))   # the views' controls drawn
        sc = Scene(*args[0], terminal=True, **kw)
        type(self).addClassCleanup(sc.stop)
        sc.start()
        # every message the page draws kept as window.__seen, from the first (EDIT, then this, before the page's script)
        page = self.edge.new_page(sc.url, before=(GUARD, EDIT, "window.__edit = %s;" % self.SEEN))
        type(self).addClassCleanup(page.close)
        self.assertTrue(page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__seen", 20), key)
        self.scenes[key] = (sc, page)
        return sc, page

    def shape(self, page, w, h, term):
        page.size(w, h)
        page.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
        time.sleep(0.3)

    def seated(self):
        sc, page = self.scene("band")
        sc.stream.seat(speed=611.0, fuel=0.9964, gear="RETRACTED", power=_power_all())
        self.assertTrue(page.wait("(() => { const n = document.querySelector('#band .rd__n'); return !!n && n.textContent === '611'; })()", 20),
                        "seated")
        return page

    def view(self, page, name, pick=True):
        if pick:
            a = page.js("window.scdash.post('/api/view', %s)" % json.dumps({"view": name}))
            self.assertTrue(a.get("ok"), a)
        self.assertTrue(page.wait("document.getElementById('view-host').className === 'v v--%s' && window.__seen.board.view.name === %s"
                                  % (name, json.dumps(name)), 15), "the %s view" % name)
        time.sleep(0.4)

    def test_no_check_marking_anywhere(self):
        page = self.seated()
        self.assertIs(page.js("window.__seen.board.readouts.verified"), False, "the data still says not checked (MAIN)")
        for name in ("mining", "salvage", "combat"):
            self.view(page, name)
            unv = page.js("(window.__seen.board.model.controls || {items: []}).items"
                          ".filter((x) => x.status === 'unverified' || x.status === 'trial').length")
            self.assertGreater(unv, 0, "%s: rows the data calls not confirmed" % name)
            for w, h, term in FOUR_SHAPES:
                self.shape(page, w, h, term)
                self.assertTrue(page.js("document.getElementById('band').getClientRects().length > 0"), "%s: the band drawn" % name)
                with self.subTest(view=name, shape="%dx%d %s" % (w, h, term)):
                    self.assertEqual(page.js(CHECK_MARKS), [])
        page.js("window.scdash.post('/api/view/live', {})")
        # the rig reference: its Trial mark and that one key entry stay, nothing else
        page.click("#sw-rig")
        self.assertTrue(page.wait("!!document.querySelector('.rig .legend .rmk')", 20), "the rig reference drawn")
        for w, h, term in FOUR_SHAPES:
            self.shape(page, w, h, term)
            with self.subTest(view="the rig reference", shape="%dx%d %s" % (w, h, term)):
                self.assertEqual(page.js(CHECK_MARKS), [])
            self.assertEqual(page.js("Array.from(document.querySelectorAll('.rig .legend .rmk')).map((n) => n.textContent.trim())"), ["Trial"])
        page.js("window.scdash.post('/api/view/live', {})")
        # Combat and Cargo from their own logs: the tally's and the stops' data say not checked
        _, cpage = self.scene("combat")
        self.view(cpage, "combat", pick=False)
        self.assertIs(cpage.js("window.__seen.board.model.tally.kills_verified"), False)
        _, gpage = self.scene("cargo")
        self.view(gpage, "cargo", pick=False)
        self.assertTrue(gpage.js("window.__seen.board.model.stops.some((s) => s.verified === false)"))
        self.assertGreater(gpage.js("window.__seen.board.model.unverified.length"), 0, "the hauling note is in the data")
        for p, name in ((cpage, "combat"), (gpage, "cargo")):
            for w, h, term in FOUR_SHAPES:
                self.shape(p, w, h, term)
                with self.subTest(view=name, shape="%dx%d %s" % (w, h, term)):
                    self.assertEqual(p.js(CHECK_MARKS), [])

    # Mining's model as an older service sends it: no picks block, no line over the cards, no card's new
    # lines (plan T277 stage P4a: the page then draws the cards as before the stage).
    OLDER_MINING = ("(p) => { window.__seen = p; const b = p.board, m = b && b.model;"
                    " if (m && m.view === 'mining') { delete b.picks; delete m.ores_line;"
                    " for (const o of m.ores || []) for (const k of ['sell', 'crafts', 'found', 'found_more', 'best_spots', 'modules']) delete o[k]; }"
                    " return p; }")

    def test_every_control_and_idle_figure_drawn_whole(self):
        page = self.seated()
        page.call("Page.bringToFront")                      # a tab behind another runs no fit (T343 fix2)
        for name in ("mining", "salvage", "travel"):         # Travel since review T231
            self.view(page, name)
            self.check_whole(name, page)
            if name == "mining":
                # Since PG-14 (stage P4a) Mining's controls step their text down before they give way,
                # so in this scene Mining as served draws them in all four shapes (review T343c: all
                # eight, at 12 px). The walk also sees Mining with the model as an older service sends
                # it, which the page draws as before the stage.
                self.check_whole(name + " (older service)", page, edit=self.OLDER_MINING)
        page.js("window.scdash.post('/api/view/live', {})")
        for key in ("combat", "cargo", "idle"):
            _, p = self.scene(key)
            p.call("Page.bringToFront")
            self.view(p, key, pick=False)
            self.check_whole(key, p)

    def check_whole(self, name, page, need=True, edit=None):
        """Every control row and idle figure drawn in the four shapes is whole; `need`: the walk saw
        some. `edit`: the band's messages rewritten by it during the walk (a new message brings it in)."""
        if edit:
            page.js("window.__edit = %s" % edit)
            self.scene("band")[0].stream.seat(speed=612.0, fuel=0.9964, gear="RETRACTED", power=_power_all())
            self.assertTrue(page.wait("(() => { const n = document.querySelector('#band .rd__n'); return !!n && n.textContent === '612'"
                                      " && !document.querySelector('#view-host .ores__top, #view-host .ofacts'); })()", 20), name)
        try:
            drawn = 0
            for w, h, term in FOUR_SHAPES:
                self.shape(page, w, h, term)
                got = page.js(CUT_WORDS)
                with self.subTest(view=name, shape="%dx%d %s" % (w, h, term)):     # every view and shape reported
                    self.assertEqual(got["cut"], [])
                drawn += got["rows"] + got["facts"]
            if need:
                self.assertGreater(drawn, 0, "%s: the walk saw rows" % name)
        finally:
            if edit:
                page.js("window.__edit = %s" % self.SEEN)
                self.seated()


# The controls block's type steps (DECISIONS PG-13, PG-14),
# read in one synchronous call so no fit runs between a change and its measure, and everything put back.
# CTL_FIT: the block's step, level and the view's levels, and the design review's checks after a fit
# (T385): (a) with the block drawn, a dropped unit (a kind at the head of its run, a list's row next to
# its drawn rows, any other block) overflows the view when put back with the text at the least step;
# (b) with the block drawn, one step larger overflows (at its own size: the view does not overflow);
# (c) a dropped block still overflows at the least step with every unit above its level dropped.
CTL_FIT = r"""
(() => {
  const v = document.getElementById("view"), host = document.getElementById("view-host");
  const over = () => v.scrollHeight > v.clientHeight + 1 || v.scrollWidth > v.clientWidth + 1;
  const shown = (n) => !!n && !n.closest(".is-cut") && n.getClientRects().length > 0;
  const ctl = host.querySelector(":scope > .blk.ctl");
  const out = { view: host.className, ctl: !!ctl, problems: [] };
  if (!ctl) return out;
  const all = Array.from(host.querySelectorAll("[data-cut]"));
  const lvl = (n) => +n.dataset.cut;
  const steps = (ctl.dataset.steps || "").split(/\s+/).filter(Boolean), least = steps[steps.length - 1];
  const now = ctl.dataset.step || "full";
  Object.assign(out, { step: now, kept: shown(ctl), cut: ctl.dataset.cut || null, shrink: ctl.dataset.shrink || null,
                       steps: ctl.dataset.steps || null, levels: Array.from(new Set(all.filter((n) => !n.closest(".ctl__extra")).map(lvl))).sort((a, b) => b - a),   // the keyboard-only list's rows stand above the steps (stage P1, PG-30)
                       isOver: v.classList.contains("is-over"),
                       dropped: all.filter((n) => n.classList.contains("is-cut") && !n.parentElement.closest(".is-cut"))
                                   .map((n) => n.dataset.group || n.dataset.key || n.className.replace(" is-cut", "")) });
  if (!(+ctl.dataset.shrink > Math.max(...out.levels))) out.problems.push("level: data-shrink " + ctl.dataset.shrink + " not above " + Math.max(...out.levels));
  const setStep = (s) => { if (!s || s === "full") delete ctl.dataset.step; else ctl.dataset.step = s; };
  const name = (n) => n.dataset.group || n.dataset.key || n.className.replace(" is-cut", "");
  const runOf = (n) => {
    const nw = n.parentNode.querySelector(":scope > .obj--now");
    return !nw ? "all" : n.compareDocumentPosition(nw) & Node.DOCUMENT_POSITION_FOLLOWING ? "above" : "below";
  };
  const dropped = all.filter((n) => n.classList.contains("is-cut") && !n.parentElement.closest(".is-cut"));
  // a block of the view left with nothing drawn takes no room (app.js hollow(), T524): its mark is worked
  // out again the same way after each try, and put back with the rest
  const blocks = Array.from(host.children), hol = blocks.map((b) => b.classList.contains("is-hollow"));
  const ownText = (n) => Array.from(n.childNodes).some((x) => x.nodeType === 3 && x.textContent.trim());
  const emptied = (n) => n.classList.contains("is-cut") || (n.children.length > 0 && !ownText(n) && Array.from(n.children).every(emptied));
  const rehollow = () => { for (const b of blocks) b.classList.toggle("is-hollow", b.children.length > 0 && !ownText(b) && Array.from(b.children).every(emptied)); };
  const unhollow = () => blocks.forEach((b, i) => b.classList.toggle("is-hollow", hol[i]));
  if (out.kept && !out.isOver) {
    const kinds = dropped.filter((n) => n.dataset.group !== undefined);
    const minKind = kinds.length ? Math.min(...kinds.map(lvl)) : null;
    const near = new Map();                          // a list's run -> its cut row next to the drawn ones
    for (const r of dropped) {
      if (r.dataset.row === undefined) continue;
      const k = r.parentNode, run = runOf(r);
      if (!near.has(k)) near.set(k, {});
      const m = near.get(k);
      if (run === "above") m[run] = r; else if (!m[run]) m[run] = r;
    }
    const nearRows = new Set([].concat(...Array.from(near.values()).map((m) => Object.values(m))));
    const units = [];
    for (const n of dropped) {
      if (n.dataset.group !== undefined) {
        if (lvl(n) === minKind && !units.some((u) => u[0].dataset.group === n.dataset.group)) units.push(dropped.filter((g) => g.dataset.group === n.dataset.group));
      } else if (n.dataset.row !== undefined) {
        if (nearRows.has(n)) units.push([n]);
      } else units.push([n]);
    }
    for (const u of units) {
      setStep(least); u.forEach((n) => n.classList.remove("is-cut")); rehollow();
      const o = over();
      u.forEach((n) => n.classList.add("is-cut")); unhollow(); setStep(now);
      if (!o) out.problems.push("(a) fits back with the text at " + least + " px: " + name(u[0]) + " (step " + now + ")");
    }
    if (now !== "full") {
      const k = steps.indexOf(now), bigger = k > 0 ? steps[k - 1] : "full";
      setStep(bigger); const o = over(); setStep(now);
      if (!o) out.problems.push("(b) one step larger fits: " + now + " -> " + bigger);
    } else if (over()) out.problems.push("(b) at its own size and the view overflows");
  }
  if (!out.kept && ctl.classList.contains("is-cut")) {
    const extra = all.filter((n) => lvl(n) > lvl(ctl) && !n.classList.contains("is-cut"));
    extra.forEach((n) => n.classList.add("is-cut")); ctl.classList.remove("is-cut"); setStep(least); rehollow();
    const o = over();
    setStep(now); ctl.classList.add("is-cut"); extra.forEach((n) => n.classList.remove("is-cut")); unhollow();
    if (!o) out.problems.push("(c) dropped, yet fits at " + least + " px with every unit above " + ctl.dataset.cut + " dropped");
  }
  // (vi) a view left over (review T343c S1): nothing with a data-cut still drawn, the block's text at its least step
  if (out.isOver) {
    const left = all.filter((n) => !n.closest(".is-cut")).map(name);
    if (left.length) out.problems.push("(vi) left over with " + left.join(", ") + " drawn");
    if (now !== least) out.problems.push("(vi) left over with the controls at " + now + ", not " + least);
  }
  return out;
})()
"""
# CTL_FORCE % N: the block (and its rows) drawn at step N: every text in it is N px and paints inside its
# row (a control) or the title, and inside the block; everything put back.
CTL_FORCE = r"""
(() => {
  const host = document.getElementById("view-host"), ctl = host.querySelector(":scope > .blk.ctl");
  if (!ctl) return null;
  const N = %s, was = ctl.dataset.step;
  const cut = Array.from(ctl.querySelectorAll(".is-cut")).concat(ctl.classList.contains("is-cut") ? [ctl] : []);
  cut.forEach((n) => n.classList.remove("is-cut"));
  ctl.dataset.step = String(N);
  const out = { n: N, texts: 0, sizes: [], bad: [] };
  const br = ctl.getBoundingClientRect();
  const outside = (b, r) => b.left < r.left - 0.5 || b.right > r.right + 0.5 || b.top < r.top - 0.5 || b.bottom > r.bottom + 0.5;
  for (const el of ctl.querySelectorAll("*")) {
    if (el.closest("svg") || !el.getClientRects().length) continue;
    const own = Array.from(el.childNodes).filter((t) => t.nodeType === 3 && t.textContent.trim());
    if (!own.length) continue;
    out.texts++;
    const px = parseFloat(getComputedStyle(el).fontSize);
    if (!out.sizes.includes(px)) out.sizes.push(px);
    const what = el.tagName + "." + el.className + " " + el.textContent.trim().slice(0, 24);
    if (Math.abs(px - N) > 0.01) out.bad.push(px + "px: " + what);
    const row = (el.closest(".ctl__item") || el.closest(".ctl__title") || ctl).getBoundingClientRect();
    for (const t of own) {
      const r = document.createRange(); r.selectNodeContents(t);
      for (const b of r.getClientRects()) {
        if (b.width < 0.5) continue;
        if (outside(b, row)) out.bad.push("past its row: " + what);
        if (outside(b, br)) out.bad.push("past the block: " + what);
      }
    }
  }
  if (was === undefined) delete ctl.dataset.step; else ctl.dataset.step = was;
  cut.forEach((n) => n.classList.add("is-cut"));
  return out;
})()
"""
CTL_VIEWS = ("mining", "salvage", "travel", "combat", "cargo")      # every view with a controls block


@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class ControlsStepsInTheBrowser(unittest.TestCase):
    """The controls block's type steps in the five views that draw one (DECISIONS PG-14):
    Mining, Salvage and Travel picked by hand in the band scene (seated,
    with the hand-pick bar), Combat (built_bounty) and Cargo (built_hauling) as live views, in the four
    shapes. ChecksAreNotDrawn's scenes and helpers."""

    SEEN = ChecksAreNotDrawn.SEEN
    setUpClass = ChecksAreNotDrawn.__dict__["setUpClass"]
    scene = ChecksAreNotDrawn.scene
    shape = ChecksAreNotDrawn.shape
    seated = ChecksAreNotDrawn.seated
    view = ChecksAreNotDrawn.view

    def front(self, page):
        """The page's tab brought to the front. A tab opened later (Combat's, Cargo's) takes the
        foreground, and a tab behind it runs no rendering step: no ResizeObserver delivers, so the
        page's fit never runs for a new shape and the checks read the last shape's fit (T343 fix2:
        "(a) crafts fits back at 12 px" at Mining 1920x1080 on was that, seen with a probe)."""
        page.call("Page.bringToFront")
        self.assertTrue(page.wait("document.visibilityState === 'visible'", 5), "the tab in front")

    def pages(self):
        """(name, page) for each view with a controls block, the page showing it, in front."""
        page = self.seated()
        self.front(page)
        for name in CTL_VIEWS[:3]:
            self.view(page, name)
            yield name, page
        page.js("window.scdash.post('/api/view/live', {})")
        for name in CTL_VIEWS[3:]:
            _, p = self.scene(name)
            self.front(p)
            self.view(p, name, pick=False)
            yield name, p

    def test_each_step_forced_draws_every_text_at_its_size_inside_its_row(self):
        """The review's F3: a step drawn at the wrong size fails, whether or not a fit reaches it."""
        for name, page in self.pages():
            steps = [int(s) for s in page.js("document.querySelector('#view-host > .blk.ctl').dataset.steps").split()]
            self.assertEqual(steps, [18, 16, 14, 12], name)
            for w, h, term in FOUR_SHAPES:
                self.shape(page, w, h, term)
                for n in steps:
                    f = page.js(CTL_FORCE % n)
                    what = "%s, %dx%d %s, step %d: %s" % (name, w, h, term, n, f)
                    self.assertGreater(f["texts"], 2, what)
                    self.assertEqual(f["bad"], [], what)
                    self.assertEqual(f["sizes"], [float(n)], what)

    def test_the_steps_go_first_and_mining_s_block_at_2_15(self):
        """In each view the steps' level is above every data-cut but the keyboard-only list's (its rows go
        first, at 8.5: stage P1, DECISIONS PG-30); Mining's block gives way at 2.15."""
        for name, page in self.pages():
            for w, h, term in FOUR_SHAPES:
                self.shape(page, w, h, term)
                s = page.js(CTL_FIT)
                what = "%s, %dx%d %s: %s" % (name, w, h, term, s)
                self.assertTrue(s["ctl"], what)
                self.assertEqual((s["shrink"], s["steps"]), ("8", "18 16 14 12"), what)
                self.assertGreater(float(s["shrink"]), max(s["levels"]), what)
                if name == "mining":
                    self.assertEqual(s["cut"], "2.15", what)

    def test_the_fit_takes_the_largest_step_that_fits(self):
        """The review's (a), (b) and (c) after every fit, walking each shape down by 60 px for 600 px in
        each view, with the floor held (text under 18 px only in the stepped block, at its step)."""
        seen = {}
        for name, page in self.pages():
            for w, h, term in FOUR_SHAPES:
                for k in range(11):
                    self.shape(page, w, h - 60 * k, term)
                    s = page.js(CTL_FIT)
                    what = "%s, %dx%d %s: %s" % (name, w, h - 60 * k, term, s)
                    self.assertEqual(s["problems"], [], what)
                    self.assertEqual(page.js(SMALL_TYPE), [], what)
                    seen.setdefault(name, set()).add(s["step"] if s["kept"] else "dropped")
        for name in CTL_VIEWS:
            self.assertTrue(seen.get(name, set()) - {"full"}, "%s: no step taken at any height: %s" % (name, seen))
        print("\nsteps seen per view:", {k: sorted(v) for k, v in seen.items()})


# Installed before the page's script: whenever the view region's scrollHeight is read (only the fit
# reads it, through overflows()), the elements in the view that have no child and no text at that
# moment become window.__fitEmpty, in place of the last measure's. One of them that holds text a
# moment later was written after the view's last measure, so nothing fitted the view with it.
# Each measure replaces the set (T365): a text the fit writes itself between its measures (a list's
# "+ N more" once it cuts a row: empty at the first measure, written before the next) was counted as
# late while the set only grew, and Selling's line failed whenever the view overflowed.
FIT_WATCH = r"""
(() => {
  window.__fitEmpty = new Set();
  const d = Object.getOwnPropertyDescriptor(Element.prototype, "scrollHeight");
  Object.defineProperty(Element.prototype, "scrollHeight", { configurable: true, get() {
    if (this.id === "view") {
      const host = document.getElementById("view-host"), empty = new Set();
      if (host) for (const n of host.querySelectorAll("*")) if (!n.children.length && !n.textContent && !(n instanceof SVGElement)) empty.add(n);
      window.__fitEmpty = empty;
    }
    return d.get.call(this);
  } });
})();
"""
LATE_TEXT = """Array.from(window.__fitEmpty).filter((n) => n.isConnected && n.textContent.trim()).map((n) => n.className)"""


# Installed before the page's script (with EDIT): reads of the view region's scrollHeight, which the
# fit's every measure makes, are counted in window.__reads; the ResizeObserver's reports of the view
# region (each one asks for a fit at the next frame) in window.__ro.
FIT_COUNT = r"""
(() => {
  window.__reads = 0;
  window.__ro = 0;
  const d = Object.getOwnPropertyDescriptor(Element.prototype, "scrollHeight");
  Object.defineProperty(Element.prototype, "scrollHeight", { configurable: true, get() {
    if (this.id === "view") window.__reads++;
    return d.get.call(this);
  } });
  const RO = window.ResizeObserver;
  if (RO) window.ResizeObserver = class extends RO {
    constructor(cb) { super((entries, obs) => { if (entries.some((e) => e.target.id === "view")) window.__ro++; return cb(entries, obs); }); }
  };
})();
"""


@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class TickRefit(unittest.TestCase):
    """A tick that changes the length of a live text in the view (a countdown going from "10:00:00" to
    "9:59:59", a count-up gaining a digit) fits the view again; a tick that changes no length fits
    nothing (T142, item 5). Before, such a change altered the view's content but not its region, and
    nothing fitted it until the next message or resize (left by the fit fix, 48f769a). The fit is seen
    by its measures of the view region (FIT_COUNT), with no message from the service in between."""

    @classmethod
    def setUpClass(cls):
        cls.scene = Scene("run_a.log", until="2026-11-27T00:03:10.000Z", plan=RUN_A_PLAN, terminal=True).start()
        cls.edge = None
        try:
            cls.edge = Edge(find_edge())
            cls.page = cls.edge.new_page(cls.scene.url, before=(EDIT, FIT_COUNT))
            if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
                raise AssertionError("the page drew nothing")
        except Exception:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            if getattr(cls, "page", None):
                cls.page.close()
            if cls.edge:
                cls.edge.close()
        finally:
            cls.scene.stop()

    def test_a_countdown_that_loses_a_digit_fits_the_view_again(self):
        p = self.page
        # the Now view's countdown, 10 h and 9 s away when the first edited message arrives
        p.js("window.__states = 0; window.__ready = null; window.__edit = (p) => { window.__states++;"
             " if (window.__ready === null) window.__ready = p.clock.virtual + (Date.now() - p.clock.real) * p.clock.rate + 36009500;"
             " if (p.board && p.board.view && p.board.view.name === 'now') p.board.model.timer = { id: 'tick-test', kind: 'quick',"
             " source: 'quick', label: 'Tea', state: 'running', ready_ms: window.__ready, started_ms: window.__ready - 40000000,"
             " text: 'A test timer', where_short: null }; return p; }")
        a = p.js("window.scdash.post('/api/view', {view: 'now'})")
        self.assertTrue(a.get("ok"), a)
        self.assertTrue(p.wait("(() => { const f = document.querySelector('#view-host .count__fig'); return !!f && /^10:00:0[1-9]$/.test(f.textContent); })()", 10),
                        "the countdown never showed 10:00:0x")
        # The switch to Now is fitted more than once (the feed holds another number of lines on Now, so
        # the view region is resized after the view is drawn), and under load such a fit came after the
        # sampling had started and read as a fit on a tick: 3 of 10 runs beside 17 other test processes
        # (review T147 F6). The observer's report itself can come seconds late when frames are starved
        # (seen once with none for 8 s after the switch, then one at 10:00:01), so waiting for the count
        # to stay still for a second was not enough (3 of 10 again, T149). The sampling starts once it
        # has, and a fit the view region's ResizeObserver asked for (window.__ro) is not counted against
        # the tick: each rise of the count in the window needs a report of its own.
        still, last, ro_from = None, None, None
        end = time.monotonic() + 8
        while time.monotonic() < end:
            reads, ro, fig = p.js("[window.__reads, window.__ro, document.querySelector('#view-host .count__fig').textContent]")
            self.assertTrue(fig.startswith("10:00:0") and fig != "10:00:00", "the countdown reached %s before the view settled" % fig)
            if reads != last:
                still, last, ro_from = time.monotonic(), reads, ro
            elif time.monotonic() - still >= 1.0:
                break
            time.sleep(0.1)
        else:
            self.fail("the view kept being fitted for 8 s with no length changing")
        samples = []
        end = time.monotonic() + 12
        while time.monotonic() < end:
            samples.append(p.js("[document.querySelector('#view-host .count__fig').textContent, window.__reads, window.__states, window.__ro]"))
            if samples[-1][0].startswith("9:59:5") and len(samples) > 1 and not samples[-2][0].startswith("10:"):
                break
            time.sleep(0.1)
        p.js("window.__edit = null")
        p.js("window.scdash.post('/api/view/live', {})")
        cross = next((i for i, s in enumerate(samples) if s[0].startswith("9:")), None)
        self.assertIsNotNone(cross, "the countdown never crossed: %s" % samples[-3:])
        self.assertEqual(samples[0][2], samples[-1][2], "a message came during the check: %s" % samples)
        # no fit while the countdown kept its length, but for one the ResizeObserver asked for; a fit once
        # it lost a digit
        before = [s for s in samples[:cross] if s[0].startswith("10:")]
        self.assertGreater(len(before), 5, samples)
        rises = sum(1 for a, b in zip(before, before[1:]) if b[1] > a[1])
        self.assertLessEqual(rises, before[-1][3] - ro_from,
                             "the view was fitted on a tick that changed no length (reports from %d): %s" % (ro_from, samples))
        self.assertGreater(samples[-1][1], before[-1][1], "the view was not fitted after 10:00:00 became 9:59:59: %s" % samples)


@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class NoLogInTheBrowser(unittest.TestCase):
    """service.log_found (T142, item 6): with no game log found, the feed's empty line says so, in two
    ways for the game running or not; with a log it says "No events yet" as before. EDIT writes the
    message the page sees."""

    @classmethod
    def setUpClass(cls):
        cls.scene = Scene("run_a.log", until="2026-11-27T00:03:10.000Z", plan=RUN_A_PLAN, terminal=True).start()
        cls.edge = None
        try:
            cls.edge = Edge(find_edge())
            cls.page = cls.edge.new_page(cls.scene.url, before=(EDIT,))
            if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
                raise AssertionError("the page drew nothing")
        except Exception:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            if getattr(cls, "page", None):
                cls.page.close()
            if cls.edge:
                cls.edge.close()
        finally:
            cls.scene.stop()

    def test_the_feed_says_when_no_game_log_was_found(self):
        p = self.page
        empty = "(() => { const e = document.getElementById('feed-empty'); return e.hidden ? null : e.textContent; })()"
        cases = (("false", "false", "No game log yet: the game makes one when it starts"),
                 ("false", "true", "The game is running, but its log has not been found"),
                 ("true", "true", "No events yet"))
        try:
            for found, running, want in cases:
                p.js("window.__edit = (p) => { p.state.feed = []; p.service.log_found = %s; p.service.game_running = %s; return p; }" % (found, running))
                p.js("window.scdash.post('/api/view', {view: 'idle'})")
                self.assertTrue(p.wait("%s === %s" % (empty, json.dumps(want)), 10), "log_found %s, game running %s: %r" % (found, running, p.js(empty)))
                p.js("window.scdash.post('/api/view/live', {})")
                time.sleep(0.5)
            # the log's own lines come back: no empty line at all
            p.js("window.__edit = (p) => { p.service.log_found = false; return p; }")
            p.js("window.scdash.post('/api/view', {view: 'now'})")
            self.assertTrue(p.wait("%s === null && document.querySelectorAll('#feed-list .ev').length > 0" % empty, 10))
            self.assertEqual(p.js(SMALL_TYPE), [])
        finally:
            p.js("window.__edit = null")
            p.js("window.scdash.post('/api/view/live', {})")

    def test_the_feed_and_the_plan_notice_are_drawn(self):
        """The log's lines in the feed, newest first, and the plan's notice above them with its whole text
        as the title, and gone again when the plan is well (T142, item 7: the review's mutations
        `no-feed` and `no-plan-note`, the feed or the notice never drawn, were caught by no test)."""
        p = self.page
        lines = "Array.from(document.querySelectorAll('#feed-list .ev span')).map((n) => n.textContent)"
        self.assertTrue(p.wait("%s.length > 0" % lines, 10), "no feed line")
        st = p.js("fetch('/api/state').then((r) => r.json()).then((s) => s.state.feed)")
        want = [x["text"] for x in reversed(st) if x.get("level") != "minor"]
        self.assertEqual(p.js(lines), want, "the feed's lines, newest first")
        note = "plan.json is not valid JSON (line 3); showing the last good copy"
        note_js = "(() => { const n = document.getElementById('plan-note'); return n.hidden ? null : [n.textContent, n.title]; })()"
        try:
            p.js("window.__edit = (p) => { p.board.plan.notice = %s; p.board.plan.notice_shown = true; return p; }" % json.dumps(note))   # the service says notice_shown false with no notice (plan DX)
            p.js("window.scdash.post('/api/view', {view: 'idle'})")
            self.assertTrue(p.wait("((r) => !!r && r[0] === %s && r[1] === %s)(%s)" % (json.dumps(note), json.dumps(note), note_js), 10), p.js(note_js))
            p.js("window.__edit = (p) => { p.board.plan.notice = null; return p; }")
            p.js("window.scdash.post('/api/view/live', {})")
            self.assertTrue(p.wait("%s === null" % note_js, 10), "the notice stays after the plan is well")
        finally:
            p.js("window.__edit = null")
            p.js("window.scdash.post('/api/view/live', {})")


@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class CargoNextStepInTheBrowser(unittest.TestCase):
    """The Cargo view with no stop under way leads with the plan leg's `do` (T142, item 7; the service's
    `views.cargo_view` sends it as `next` since T141, as `salvage_view` does): run_a.log stopped at MIC-L2,
    with a plan whose leg there has a `do`, and the Cargo view picked by hand."""

    DO = "Haul the Beryl lots home"

    @classmethod
    def setUpClass(cls):
        plan = json.loads(json.dumps(RUN_A_PLAN))
        plan["runs"][0]["legs"][1]["do"] = cls.DO
        cls.scene = Scene("run_a.log", until="2026-11-27T00:03:10.000Z", plan=plan, terminal=True).start()
        cls.edge = None
        try:
            cls.edge = Edge(find_edge())
            cls.page = cls.edge.new_page(cls.scene.url)
            if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
                raise AssertionError("the page drew nothing")
        except Exception:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            if getattr(cls, "page", None):
                cls.page.close()
            if cls.edge:
                cls.edge.close()
        finally:
            cls.scene.stop()

    def test_the_cargo_view_leads_with_the_leg_s_next_step(self):
        p = self.page
        a = p.js("window.scdash.post('/api/view', {view: 'cargo'})")
        self.assertTrue(a.get("ok"), a)
        try:
            self.assertTrue(p.wait("document.getElementById('view-host').className === 'v v--cargo'", 10))
            lead = "(() => { const n = document.querySelector('#view-host .cargo__next'); return n && n.getClientRects().length ?" \
                   " [n.querySelector('.cap').textContent, (n.querySelector('.next') || {}).textContent || null] : null; })()"
            self.assertTrue(p.wait("JSON.stringify(%s) === %s" % (lead, json.dumps(json.dumps(["Next step", self.DO], separators=(",", ":")))), 10),
                            "the Cargo view's lead: %r" % p.js(lead))
            self.assertEqual(p.js("fetch('/api/state').then((r) => r.json()).then((s) => s.board.model.next)"), self.DO,
                             "the service's model carries the leg's do")
        finally:
            p.js("window.scdash.post('/api/view/live', {})")


# What the fit dropped from each list on the view, and what its "+N more" line says (T142, item 1),
# read from the drawn page alone: the lists' rows by their classes, never by the page's own marks.
COUNTED = r"""
(() => {
  const vis = (n) => !!n && n.getClientRects().length > 0 && !n.closest('.is-cut');
  const txt = (n) => vis(n) ? n.textContent.trim() : null;
  const v = document.getElementById('view');
  const out = { objs: [], ctl: [], ores: [], others: [], sell: [], notes: [], over: v.classList.contains('is-over'),
                overflow: v.scrollHeight > v.clientHeight + 1 || v.scrollWidth > v.clientWidth + 1,
                now: (() => { const n = document.querySelector('#view-host .obj--now'); return !!n && vis(n); })() };
  for (const ol of document.querySelectorAll('#view-host ol.objs')) {
    if (ol.closest('.is-cut')) continue;
    const kids = Array.from(ol.children), now = kids.findIndex((k) => k.classList.contains('obj--now'));
    const rows = kids.map((k, i) => [k, i]).filter(([k]) => !k.classList.contains('obj--cut'));
    const lines = kids.map((k, i) => [k, i]).filter(([k]) => k.classList.contains('obj--cut') && vis(k));
    out.objs.push({ order_above: rows.filter(([k, i]) => i < now).map(([k]) => k.classList.contains('is-cut')),
                    order_below: rows.filter(([k, i]) => i > now).map(([k]) => k.classList.contains('is-cut')),
                    cut_above: rows.filter(([k, i]) => i < now && k.classList.contains('is-cut')).length,
                    cut_below: rows.filter(([k, i]) => i > now && k.classList.contains('is-cut')).length,
                    above: (lines.find(([k, i]) => i < now) || [null])[0] ? lines.find(([k, i]) => i < now)[0].textContent.trim() : null,
                    below: (lines.find(([k, i]) => i > now) || [null])[0] ? lines.find(([k, i]) => i > now)[0].textContent.trim() : null });
  }
  for (const c of document.querySelectorAll('#view-host .ctl')) {
    if (!vis(c)) continue;
    out.ctl.push({ cut: c.querySelectorAll('.ctl__item.is-cut').length, text: txt(c.querySelector('.ctl__more')) });
  }
  for (const o of document.querySelectorAll('#view-host .ores')) {
    if (!vis(o)) continue;
    out.ores.push({ cut: Array.from(o.querySelectorAll('.ore.is-cut .ore__name')).map((n) => n.textContent), text: txt(o.querySelector('.ores__more')) });
  }
  for (const u of document.querySelectorAll('#view-host ul.others')) {
    if (!vis(u)) continue;
    out.others.push({ cut: u.querySelectorAll('.other.is-cut').length, rows: u.querySelectorAll('.other:not(.other--more)').length,
                      text: txt(u.querySelector('.other--more')) });
  }
  for (const s of document.querySelectorAll('#view-host .selltab')) {
    if (!vis(s)) continue;
    out.sell.push({ cut: s.querySelectorAll('.sr.is-cut').length, text: txt(s.querySelector('.sr__more')) });
  }
  for (const s of document.querySelectorAll('#view-host .idle__next')) {
    if (!vis(s)) continue;
    out.notes.push({ cut: s.querySelectorAll('.note.is-cut').length, text: txt(s.querySelector('.note__more')) });
  }
  return out;
})()
"""


def _objectives(before, after, n, now):
    return [{"text": "Objective %d of the made-up contract, with words enough to take two lines in a narrow pane" % (before + i + 1),
             "state": "done" if i < now else "now" if i == now else "later", "optional": False, "stop": None} for i in range(n)]


# The models the test writes over the picked view's (EDIT), each with lists long enough to be cut.
COUNTED_MODELS = {
    "mission": {"view": "mission", "go_next": {"place": "Go to the made-up marker", "sub": None},
                "contract": {"id": "c1", "title": "A made-up contract with a long list", "giver": "Test Giver", "kind": "unknown",
                             "kind_name": "Mercenary", "setting": None, "status": "active", "reward": None,
                             "objectives": _objectives(2, 3, 8, 3), "before": 2, "after": 3, "more": 5,
                             "count": "Objective 6 of 13", "current": None, "unmapped": False},
                "others": {"count": 6, "items": [{"title": "Other contract %d" % i, "giver": "Giver %d" % i,
                                                  "objective": "Its own objective, long enough to wrap in a narrow side pane"} for i in range(4)]}},
    "selling": {"view": "selling", "where": "A made-up station", "total": "1,234,567 aUEC", "prices_from": None, "sold": [], "unverified": [],
                "rows": [{"what": "Commodity %d" % i, "scu": "%d" % (10 + i), "quality": None, "price": "1,000", "uex": None,
                          "value": "10,000", "note": None} for i in range(12)]},
    "idle": {"view": "idle", "title": "Nothing running", "last": "Last session Thu, Nov 26 · 3:11 PM to 4:37 PM",
             "facts": [{"value": "1:26", "label": "played"}, {"value": "4", "label": "places"}],
             "next": "The made-up plan's next step, in words enough to take a line or two",
             "notes": ["A made-up note %d, long enough to wrap in a narrow column of the view" % i for i in range(8)],
             "lists": [{"label": "Places", "text": "A, B, C", "ok": False}]},
    "mining": {"view": "mining", "where": "A made-up field", "ores_from": "plan",
               "ores": [{"name": "Ore%s" % c, "known": True, "tier_text": "Rare", "take": "600+", "skip": "600",
                         "reads": [{"rocks": 1, "rocks_text": "1 rock", "scan": "%d,480" % (10 + i), "chance": 0.5, "chance_text": "50%", "top": i == 0}
                                   for i in range(3)]} for c in "ABCDE"],
               "controls": {"mode": "mining", "title": "Mining controls",
                            "items": [{"where": "Control %d" % i, "what": "What control %d does" % i, "status": "unverified" if i > 7 else None}
                                      for i in range(12)]}},
}
COUNTED_SHAPES = ((1920, 1080, "on"), (1920, 1080, "off"), (1080, 1920, "on"), (1080, 1920, "off"), (1920, 950, "on"),
                  (1280, 720, "on"), (1280, 720, "off"), (1080, 1300, "on"), (980, 1300, "on"), (1500, 700, "off"))
# Mining's controls step down to 12 px before one of them is cut (DECISIONS PG-14), so COUNTED_SHAPES no
# longer cut a control in this scene: in these shapes the fit does (probed in fix round 2 of T343).
COUNTED_CTL_SHAPES = ((1920, 1000, "on"), (1080, 1800, "on"), (1080, 1280, "off"), (1500, 840, "off"))


def _contract(objectives, now, kind_name):
    return {"id": "c1", "title": "A made-up contract with a long list", "giver": "Test Giver", "kind": "unknown",
            "kind_name": kind_name, "setting": None, "status": "active", "reward": None, "objectives": objectives,
            "before": 0, "after": 0, "more": 0, "count": "Objective %d of %d" % (now + 1, len(objectives)), "current": None, "unmapped": False}


# T149 (review T147 F1): views whose contract sits inside a pane the fit may drop (`act__main`, cut at
# 2): Salvage, and Cargo with a contract and no stops. Four objectives done, the current one, three
# later, each of two lines; the controls after the pane. (Combat's pane holds a contract only with a
# lead, and then it is never dropped.)
_EIGHT = [{"text": "Objective with words enough to take two full lines in a narrow pane of the view, and some more %d" % i,
           "state": "done" if i < 4 else "now" if i == 4 else "later", "optional": False, "stop": None} for i in range(8)]
_CONTROLS = {"title": "Controls", "items": [{"where": "Control %d" % i, "what": "What control %d does" % i, "status": None} for i in range(8)]}
COUNTED_MODELS["salvage"] = {
    "view": "salvage", "where": "A made-up wreck field",
    "goal": {"title": "RMC goal", "held": "12", "need": "96", "unit": "SCU", "sub": "a made-up goal", "fill": 0.12},
    "hold": {"title": "Hold", "scu": "12", "sub": "of 64 SCU"},
    "next": "Scrape the made-up hull and fill the hold, in words enough for a line",
    "contract": _contract(_EIGHT, 4, "Salvage"), "sell": None, "controls": dict(_CONTROLS, mode="salvage")}
COUNTED_MODELS["cargo"] = {
    "view": "cargo", "head": "A made-up haul", "next": "Haul the made-up cargo to the made-up station, in words enough for a line",
    "grid": {"title": "Cargo grid", "big": "64", "unit": "SCU", "sub": "a made-up ship"},
    "contract": _contract(_EIGHT, 4, "Hauling"), "stops": [], "controls": dict(_CONTROLS, mode="cargo")}
# Shapes in which the view has room for its head, hero, next step and the pane with the current
# objective once the other objectives and the controls are dropped (seen with every objective at the
# pane's value in the page's order, the order before T142, by T147's and T149's probes over 180 shapes),
# and in which T142's order dropped the pane, the current objective with it (15 Salvage shapes and 14
# Cargo ones; these from both ends of each run).
KEEP_NOW = {"salvage": ((1920, 1080, "on"), (1920, 1020, "on"), (1920, 1080, "off"), (1920, 1000, "off"), (1080, 1080, "off"),
                        (1080, 1160, "off")),
            "cargo": ((1920, 1000, "on"), (1920, 1060, "on"), (1920, 900, "off"), (1920, 980, "off"), (1080, 1060, "off"),
                      (1080, 1140, "off"))}

# T149 (review T147 F2): objectives of mixed lengths, short and long, so a short row can come back
# above a taller cut one (the put-back step left a gap, "N more above" over a drawn row).
_SHORT = "Go to the marker"
_LONG = "Objective with words enough to take two full lines in a narrow pane of the view, and some more words still"
MIXED = {"above_SL": ([_SHORT, _LONG, _SHORT, _LONG, _SHORT, _LONG, _LONG, _SHORT, _LONG], 6),
         "above_LS": ([_LONG, _SHORT, _LONG, _SHORT, _LONG, _SHORT, _SHORT, _LONG, _SHORT, _LONG], 6),
         "below_mix": ([_SHORT, _LONG, _SHORT, _LONG, _SHORT, _LONG, _SHORT, _LONG], 1)}
for _k, (_texts, _now) in MIXED.items():
    COUNTED_MODELS["mission_" + _k] = {
        "view": "mission", "go_next": {"place": "Go to the made-up marker", "sub": None},
        "contract": _contract([{"text": t, "state": "done" if i < _now else "now" if i == _now else "later",
                                "optional": False, "stop": None} for i, t in enumerate(_texts)], _now, "Mercenary"),
        "others": {"count": 0, "items": []}}
# The shapes the mixed lists are read in: where T142's put-back left a gap in one of them (T149's probe
# of 600 shapes per list found 44, 56 and 33).
MIXED_SHAPES = ((1920, 820, "on"), (1920, 1012, "on"), (1280, 1148, "on"), (1080, 1188, "on"), (1280, 900, "off"), (1080, 988, "off"),
                (1920, 788, "on"), (1920, 996, "on"), (1280, 1068, "on"), (1080, 1260, "on"), (1280, 860, "off"),
                (1920, 852, "on"), (1920, 948, "on"), (1280, 1100, "on"), (1080, 1228, "on"), (1280, 932, "off"), (1080, 1020, "off"))


@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class CountedRowsInTheBrowser(unittest.TestCase):
    """A list the fit cuts says how many rows it left out (T142, item 1; "a view picked by hand cuts
    objectives without saying how many it cut", the page review's follow-up). The objectives' "+ N
    more" and "N more above" count the service's own and the fit's together; the controls' head, the
    other contracts, the sell lines and the Idle notes say "+ N more"; an ore the fit drops is named
    on the "Also:" line. Models written over the picked view's (EDIT) with lists long enough to be
    cut, in ten shapes; each list must be cut in one shape at least, or the check proves nothing."""

    @classmethod
    def setUpClass(cls):
        cls.scene = Scene("run_a.log", until="2026-11-27T00:03:10.000Z", plan=RUN_A_PLAN, terminal=True,
                          settings=CONTROLS_SHOWN).start()
        cls.edge = None
        try:
            cls.edge = Edge(find_edge())
            cls.page = cls.edge.new_page(cls.scene.url, before=(EDIT,))
            if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
                raise AssertionError("the page drew nothing")
        except Exception:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        try:
            if getattr(cls, "page", None):
                cls.page.close()
            if cls.edge:
                cls.edge.close()
        finally:
            cls.scene.stop()

    def tearDown(self):
        self.page.js("window.__edit = null")
        self.page.js("window.scdash.post('/api/view/live', {})")
        self.page.size(1920, 1080)
        self.page.js("document.documentElement.dataset.terminal = 'on'")

    def show(self, name):
        model = COUNTED_MODELS[name]
        view = model["view"]
        # another view first: the same view picked again sends no message, and the new model would not be drawn
        other = "idle" if view != "idle" else "now"
        self.page.js("window.scdash.post('/api/view', %s)" % json.dumps({"view": other}))
        self.assertTrue(self.page.wait("document.getElementById('view-host').className === 'v v--%s'" % other, 10), "the %s view" % other)
        self.page.js("window.__edit = (p) => { if (p.board && p.board.view && p.board.view.name === %s) p.board.model = %s; return p; }"
                     % (json.dumps(view), json.dumps(model)))
        a = self.page.js("window.scdash.post('/api/view', %s)" % json.dumps({"view": view}))
        self.assertTrue(a.get("ok"), a)
        mark = {"mission": "Test Giver", "selling": "Commodity 11", "idle": "A made-up note 7", "mining": "OreC",
                "salvage": "Control 7", "cargo": "Control 7"}.get(name) or model["contract"]["objectives"][-1]["text"]
        self.assertTrue(self.page.wait("document.getElementById('view-host').className === 'v v--%s'"
                                       " && document.getElementById('view-host').textContent.includes(%s)" % (view, json.dumps(mark)), 10),
                        "the %s model was not drawn" % name)

    def readings(self, name, shapes=COUNTED_SHAPES, pause=0.3):
        got = {}
        for w, h, term in shapes:
            self.page.size(w, h)
            self.page.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
            time.sleep(pause)
            r = got[(w, h, term)] = self.page.js(COUNTED)
            # The lines take room: a view that overflows its region with them drawn has to say so (it
            # scrolls, is-over). A fit that wrote them after its last measure left it overflowing
            # unsaid (T149, review T147 F3: no test looked).
            self.assertTrue(r["over"] or not r["overflow"], "%s %dx%d %s: the view overflows with its lines drawn: %s" % ((name, w, h, term, r)))
        return got

    def objectives(self, r, tag, before=0, after=0):
        """The checks of one contract's list: each line counts its side's rows (the service's own and
        the fit's), and the cut rows are a run at the end beside the line. Returns the rows cut."""
        cut = 0
        for o in r["objs"]:
            self.assertEqual(o["above"], "%d more above" % (before + o["cut_above"]) if before + o["cut_above"] else None, tag)
            self.assertEqual(o["below"], self.plus(after + o["cut_below"]), tag)
            # the lines count runs at the ends, never a gap beside the current objective
            self.assertEqual(o["order_above"], sorted(o["order_above"], reverse=True), "cut above: from the top: " + tag)
            self.assertEqual(o["order_below"], sorted(o["order_below"]), "cut below: from the bottom: " + tag)
            cut += o["cut_above"] + o["cut_below"]
        return cut

    @staticmethod
    def plus(n):
        return "+ %d more" % n if n else None

    def test_the_objectives_and_the_other_contracts(self):
        self.show("mission")
        cut_objs = cut_others = 0
        for shape, r in self.readings("mission").items():
            tag = "%dx%d %s: %s" % (shape + (r,))
            self.assertEqual(len(r["objs"]), 1, tag)
            cut_objs += self.objectives(r, tag, before=2, after=3)
            for x in r["others"]:
                # every listed one dropped: the head's "6 more" says it all, and the line says nothing
                self.assertEqual(x["text"], None if x["cut"] == x["rows"] else self.plus(2 + x["cut"]), tag)
                cut_others += x["cut"] if x["cut"] < x["rows"] else 0
        self.assertGreater(cut_objs, 0, "no shape cut an objective: the check proves nothing")
        self.assertGreater(cut_others, 0, "no shape cut another contract: the check proves nothing")

    def test_the_sell_lines_and_the_idle_notes(self):
        for name, key in (("selling", "sell"), ("idle", "notes")):
            self.show(name)
            seen = 0
            for shape, r in self.readings(name).items():
                tag = "%s %dx%d %s: %s" % ((name,) + shape + (r,))
                for x in r[key]:
                    self.assertEqual(x["text"], self.plus(x["cut"]), tag)
                    seen += x["cut"]
            self.assertGreater(seen, 0, "%s: no shape cut a row: the check proves nothing" % name)

    def test_the_controls_and_the_ores(self):
        self.show("mining")
        cut_ctl = cut_ores = 0
        for shape, r in self.readings("mining", COUNTED_SHAPES + COUNTED_CTL_SHAPES).items():
            tag = "%dx%d %s: %s" % (shape + (r,))
            for x in r["ctl"]:
                self.assertEqual(x["text"], self.plus(x["cut"]), tag)
                cut_ctl += x["cut"]
            self.assertEqual(len(r["ores"]), 1, tag)
            x = r["ores"][0]
            self.assertEqual(x["text"], "Also: " + ", ".join(x["cut"] + ["OreD", "OreE"]), tag)
            cut_ores += len(x["cut"])
        self.assertGreater(cut_ctl, 0, "no shape cut a control: the check proves nothing")
        self.assertGreater(cut_ores, 0, "no shape cut an ore: the check proves nothing")

    def test_the_current_objective_outlasts_the_others_in_a_pane(self):
        """Salvage and Cargo put the contract inside a pane the fit may drop (`act__main`, at 2). The other
        objectives go before that pane, never after it: T142 gave those above the current one a value
        below the pane's, so the fit dropped the pane, the current objective and its whole contract
        with it, before it tried them (T149, review T147 F1: 15 of 180 Salvage shapes, 1920 x 1080 with
        the terminal on among them). In the KEEP_NOW shapes the view has room for the current objective
        once the others go; in every shape the lines count what is cut, as runs at the ends."""
        for name in ("salvage", "cargo"):
            self.show(name)
            keep = KEEP_NOW[name]
            cut = 0
            for shape, r in self.readings(name, COUNTED_SHAPES + tuple(s for s in keep if s not in COUNTED_SHAPES)).items():
                tag = "%s %dx%d %s: %s" % ((name,) + shape + (r,))
                cut += self.objectives(r, tag)
                if shape in keep:
                    self.assertTrue(r["now"], "the current objective was dropped with its pane: " + tag)
            self.assertGreater(cut, 0, "%s: no shape cut an objective: the check proves nothing" % name)

    def test_cut_objectives_of_mixed_lengths_stay_runs(self):
        """Short and long objectives mixed: after the fit puts back what it can, the cut rows above the
        current one are still a run at the top under "N more above", and those below a run at the
        bottom over "+ N more". T142's put-back brought a short row back above a taller cut one, leaving
        a gap, with "1 more above" over a drawn row (T149, review T147 F2: 44 of 600 shapes)."""
        cut = 0
        for k in MIXED:
            self.show("mission_" + k)
            for shape, r in self.readings("mission_" + k, MIXED_SHAPES, pause=0.15).items():
                cut += self.objectives(r, "%s %dx%d %s: %s" % ((k,) + shape + (r,)))
        self.assertGreater(cut, 0, "no shape cut an objective: the check proves nothing")


# RUN_A_PLAN with twelve lots to sell at MIC-L2, where run_a.log stops at 00:03:10 (LiveTextsBeforeTheFit).
LONG_SELL_PLAN = dict(RUN_A_PLAN, sell=[
    {"what": w, "where": "MIC-L2", "scu": 1.0 + i / 4, "price": 4000 + 250 * i, "quality": 600 + 20 * i}
    for i, w in enumerate(("Tungsten", "Beryl", "Agricium", "Taranite", "Bexalite", "Gold", "Laranite",
                           "Titanium", "Copper", "Corundum", "Quartz", "Aluminum"))])


@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class LiveTextsBeforeTheFit(unittest.TestCase):
    """A view's live texts (countdowns, count-ups) are written before the view is fitted. Travel's
    count-up figure was written after the fit, so the view could overflow by 15 px with nothing to fit
    it again: PageInTheBrowser's every-view check failed now and then, on main too (T032, 2026-11-30).
    This sees the order itself, so it fails at any time of day.

    The plan sells twelve lots at MIC-L2, where the scene stops, so Selling's list is longer than the
    view in every checkout and the fit cuts rows and writes the list's "+ N more" itself (T365: the
    list came from the git-ignored prices.json, so only a checkout that has one drew it, and the watch
    then counted the fit's own line as late)."""

    @classmethod
    def setUpClass(cls):
        cls.scene = Scene("run_a.log", until="2026-11-27T00:03:10.000Z", plan=LONG_SELL_PLAN, terminal=True)
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = Edge(find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(FIT_WATCH,))
        cls.addClassCleanup(cls.page.close)
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
            raise AssertionError("the page drew nothing")

    def test_no_live_text_is_written_after_the_fit(self):
        p = self.page
        late = {}
        for name in [v for v in view_names() if v != "reference"] + ["travel", "now", "travel"]:
            p.js("window.__fitEmpty.clear()")
            a = p.js("window.scdash.post('/api/view', %s)" % json.dumps({"view": name}))
            self.assertTrue(a.get("ok"), a)
            # the view's own class, whatever else the host carries (Crafting with nothing picked adds v--table: AC3 part V, c5)
            self.assertTrue(p.wait("document.getElementById('view-host').classList.contains('v--%s')" % name, 10), name)
            time.sleep(1.2)
            # A table in the view's place (Crafting with nothing picked, AC3 part V c5; Mining's ore table, stage P4b) is
            # the picker's home: renderPicker fills it after the view's fit, at its catalog's arrival and at every
            # keystroke, and its rows scroll inside a box the view's height bounds (.v--table, .otab). So it is left out
            # of the late texts, and the view is held to the rule this watch stands for: it does not overflow.
            got = p.js("Array.from(window.__fitEmpty).filter((n) => n.isConnected && n.textContent.trim()"
                       " && !n.closest('#view-host.v--table > .otab')).map((n) => n.className)")
            if p.js("document.getElementById('view-host').classList.contains('v--table')"):
                self.assertFalse(p.js("(() => { const v = document.getElementById('view');"
                                      " return v.scrollHeight > v.clientHeight + 1 || v.scrollWidth > v.clientWidth + 1; })()"),
                                 "%s: the view overflows with its table drawn" % name)
            if got:
                late[name] = got
            if name == "selling":
                more = p.js("(document.querySelector('#view-host .sr__more') || {}).textContent || ''")
                self.assertRegex(more, r"^\+ \d+ more$", "the fit cut Selling's rows and wrote its line")
        p.js("window.scdash.post('/api/view/live', {})")
        self.assertEqual(late, {}, "texts written after the view was fitted")

    def test_the_watch_counts_a_text_written_after_the_last_measure_only(self):
        """The watch itself, on a probe in the view: written after a measure, it is late; measured
        again once written (as the fit does after it writes a "+ N more"), it is not.

        The steps run in one evaluation, so nothing of the page's own runs between them (T436). As
        separate calls, a fit of the page's own (a message drawn, the view region resized, a live
        text that changed its length) could measure the view between the write and the read, or a
        render could take the probe out, and the probe read as not late: once in a whole-suite run
        at -j 10, the test running right after the previous test's post of the live view."""
        r = self.page.js("""(() => {
          const probe = document.getElementById('view-host').appendChild(document.createElement('span'));
          probe.className = 'fitwatch-probe';
          try {
            document.getElementById('view').scrollHeight;
            probe.textContent = 'written';
            const late = %s;
            document.getElementById('view').scrollHeight;
            return {late, measured: %s};
          } finally { probe.remove(); }
        })()""" % (LATE_TEXT, LATE_TEXT))
        self.assertIn("fitwatch-probe", r["late"], "written after the last measure")
        self.assertNotIn("fitwatch-probe", r["measured"], "measured with its text")


# ---------------------------------------------------------------- the scan readings list (T063)
SCAN_UNTIL = "2026-11-26T23:23:00.000Z"      # run_a.log: arrived at ARC-L4 in the Golem


def scan_plan(targets, spot=None, name="Scan A"):
    """RUN_A_PLAN with its targets (ore, min quality) and, when given, the mining leg's spot; the
    run's name tells the scenes apart on the page ("plan: <name>" in the head)."""
    p = json.loads(json.dumps(RUN_A_PLAN))
    run = p["runs"][0]
    run["name"] = name
    run["targets"] = [{"ore": o, "min_quality": q} for o, q in targets]
    p["objectives"][0]["materials"] = [{"name": o, "need_scu": 2.22, "held_scu": 0.4 + 0.3 * i, "min_quality": q}
                                       for i, (o, q) in enumerate(targets)]
    if spot:
        run["legs"][0]["spot"] = spot
    return p


def scan_salvage_plan(to, spot=None):
    """A salvage run whose first leg is `to`, at `spot` when given (a key the tables lack: the
    any-field list; else the leg's place, ARC-L4)."""
    p = json.loads(json.dumps(RUN_A_PLAN))
    run = p["runs"][0]
    run.update(name="Scrap run", kind="salvage", targets=[])
    run["salvage"] = {"goal": {"name": "RMC", "for": "repairs", "need_scu": 12, "held_scu": 4.5},
                      "next": "Scrape the hull pieces, then tractor the scrap.", "sell_at": "MIC-L2",
                      "keep": ["RMC"], "sell": ["Construction Materials"]}
    run["legs"][0].update(to=to, view="salvage", do="Find hull pieces")
    if spot:
        run["legs"][0]["spot"] = spot
    return p


SCAN_SCENES = {
    "m1": scan_plan([("Tungsten", 600)], name="Scan one"),
    "m2": scan_plan([("Tungsten", 600), ("Taranite", 700)], name="Scan two"),
    "m3": scan_plan([("Tungsten", 600), ("Taranite", 700), ("Corundum", 500)], name="Scan three"),
    "yela": scan_plan([("Agricium", 600)], spot="yela", name="Scan Yela"),
    "bases": scan_plan([("Aluminum", 500)], spot="stanton-asteroid-mining-bases", name="Scan bases"),
    "terminus": scan_plan([("Agricium", 600)], spot="terminus", name="Scan Terminus"),
    "unknown": scan_plan([("Tungsten", 600)], spot="an-unlisted-rock", name="Scan nowhere"),
    "fairo2": scan_plan([("Gold", 600), ("Bexalite", 600)], spot="fairo", name="Scan Fairo two"),
    "terminus2": scan_plan([("Agricium", 600), ("Titanium", 600)], spot="terminus", name="Scan Terminus two"),
    "s_pyro": scan_salvage_plan("A Pyro field", spot="pyr1-l1-field"),
    "s_here": scan_salvage_plan("ARC-L4 field"),
    "s_any": scan_salvage_plan("A wreck off nowhere", spot="an-unlisted-wreck"),
}
SCAN_TOKEN = {k: (v["runs"][0]["legs"][0]["to"] if k.startswith("s_") else "plan: " + v["runs"][0]["name"])
              for k, v in SCAN_SCENES.items()}

# The model as it arrives, changed on the way when a test asks: `__scanName` replaces the first
# row's name, `__scanMore` sets `more`, `__scanDrop` takes `scan` and `scan_note` out (a model from
# an older service).
SCAN_REWRITE = r"""
(() => {
  const Real = window.EventSource;
  window.__scanName = null; window.__scanMore = null; window.__scanDrop = false; window.__scanSeen = 0;
  const W = function (url) {
    const es = new Real(url);
    const add = es.addEventListener.bind(es);
    es.addEventListener = (type, fn, opt) => add(type, (e) => {
      if (type === "state") window.__scanSeen++;
      if (type !== "state" || (window.__scanName === null && window.__scanMore === null && !window.__scanDrop
                               && !window.__scanPairs)) return fn(e);
      const p = JSON.parse(e.data);
      const m = (p.board && p.board.model) || {};
      if (window.__scanDrop) { delete m.scan; delete m.scan_note; }
      else if (m.scan && m.scan.groups && m.scan.groups.length) {
        if (window.__scanName !== null) m.scan.groups[0].rows[0].name = window.__scanName;
        if (window.__scanMore !== null) m.scan.more = window.__scanMore;
        if (window.__scanPairs) m.scan.pairs = window.__scanPairs;
      }
      fn({ data: JSON.stringify(p) });
    }, opt);
    return es;
  };
  W.CLOSED = Real.CLOSED; W.OPEN = Real.OPEN; W.CONNECTING = Real.CONNECTING;
  window.EventSource = W;
})();
"""

# What the scan block shows and what the fit dropped.
SCAN_INFO = r"""
(() => {
  const host = document.getElementById("view-host");
  const blk = host.querySelector(":scope > .blk.scan, :scope > .blk.scan--none");
  const rows = blk ? Array.from(blk.querySelectorAll(".scan__row")) : [];
  return {
    block: blk ? blk.className : null, cut: blk ? blk.dataset.cut || null : null,
    shown: !!(blk && !blk.classList.contains("is-cut") && blk.getClientRects().length),
    rows: rows.length, targets: rows.filter((r) => r.classList.contains("scan__row--target")).length,
    near: rows.filter((r) => r.classList.contains("scan__row--near")).length,
    ones: rows.filter((r) => (r.querySelector(".scan__x") || {}).textContent === "×1").length,
    numbers: rows.map((r) => r.querySelector(".scan__n").textContent),
    names: rows.map((r) => r.querySelector(".scan__what").textContent),
    subs: blk ? Array.from(blk.querySelectorAll(".scan__list > .scan__sub")).map((n) => n.textContent) : [],
    lists: blk ? blk.querySelectorAll(".scan__list").length : 0,
    key: blk ? Array.from(blk.querySelectorAll(".scan__key > .scan__k")).map((n) => n.textContent) : [],
    foot: blk ? (blk.querySelector(".scan__foot") || {}).textContent || null : null,
    footCut: blk && blk.querySelector(".scan__foot") ? blk.querySelector(".scan__foot").dataset.cut || null : null,
    clipped: rows.map((r) => r.querySelector(".scan__what")).filter((n) => n.getClientRects().length && n.scrollWidth > n.clientWidth + 1).map((n) => n.textContent),
    alikePane: Array.from(host.querySelectorAll(".cap")).some((n) => n.textContent === "Look-alikes here"),
    mainCut: !!host.querySelector(':scope > .blk[data-key="main"].is-cut'),
    // the row under the list draws nothing: cut itself, or each pane in it cut (the goal pane and the
    // refine pane give way on their own levels, 2.3 and 4, before the row at 2.2: plan T277 §4.6)
    mainEmpty: (() => { const r = host.querySelector(':scope > .blk[data-key="main"]');
      return !!r && (r.classList.contains("is-cut") || Array.from(r.children).every((c) => c.classList.contains("is-cut"))); })(),
    oresCut: Array.from(host.querySelectorAll(".ores .ore")).map((n) => n.classList.contains("is-cut")),
    anyCut: Array.from(host.querySelectorAll(".is-cut")).map((n) => n.dataset.key || n.className.replace(" is-cut", "")),
    over: document.getElementById("view").classList.contains("is-over"),
  };
})()
"""
SHAPES = ((1920, 1080, "on"), (1920, 1080, "off"), (1080, 1920, "on"), (1080, 1920, "off"))


@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class ScanReadingsInTheBrowser(unittest.TestCase):
    """The scan readings list on the Mining and Salvage views:
    one service following run_a.log to the arrival at ARC-L4, one browser, and the plan.json
    rewritten for each scene (the service rereads it), as the design's mockup drew them."""

    @classmethod
    def setUpClass(cls):
        cls.scene = Scene("run_a.log", until=SCAN_UNTIL, plan=SCAN_SCENES["m1"], terminal=True, settings=CONTROLS_SHOWN)
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = Edge(find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(GUARD, SCAN_REWRITE))
        cls.addClassCleanup(cls.page.close)
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
            raise AssertionError("the page drew nothing")
        cls.at = "m1"

    def tearDown(self):
        self.page.js("window.__scanName = null; window.__scanMore = null; window.__scanDrop = false; window.__scanPairs = null")
        self.page.js("document.documentElement.dataset.terminal = 'on'")
        self.page.size(1920, 1080)

    def load(self, name, force=False):
        """Write the scene's plan and wait until the page draws it."""
        if name != self.at or force:
            plan = SCAN_SCENES[name]
            if force:                         # the same scene again, its goal moved: a new model, so a new message
                plan = json.loads(json.dumps(plan))
                plan["objectives"][0]["materials"][0]["held_scu"] = round(0.1 + (time.time() % 1), 3)
            path = self.scene.inst.data / "plan.json"
            tmp = path.with_name("plan.json.tmp")
            tmp.write_text(json.dumps(shift_plan(plan, self.scene.delta)), encoding="utf-8")
            os.replace(tmp, path)
            type(self).at = name
        tok = SCAN_TOKEN[name]
        view = "salvage" if name.startswith("s_") else "mining"
        self.assertTrue(self.page.wait("document.getElementById('view-host').className === 'v v--%s' && "
                                       "document.getElementById('view-host').textContent.includes(%s)"
                                       % (view, json.dumps(tok)), 20), "the page did not draw scene %s" % name)

    def shape(self, w, h, term):
        self.page.size(w, h)
        self.page.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
        time.sleep(0.4)
        return self.page.js(SCAN_INFO)

    def test_two_targets_keep_the_list_and_drop_the_pair(self):
        self.load("m2")
        i = self.shape(1920, 1080, "on")
        self.assertEqual((i["rows"], i["targets"], i["lists"]), (15, 6, 1), i)
        self.assertEqual(i["block"], "blk scan frame")
        self.assertEqual(i["cut"], "2")
        self.assertEqual(i["footCut"], "5")
        self.assertTrue(i["shown"], i)
        self.assertEqual(i["clipped"], [])
        self.assertFalse(i["alikePane"], "the list replaces the look-alike sentence")
        self.assertTrue(i["mainEmpty"], "with two targets the Goal and Refine pair goes first: %s" % i)
        self.assertEqual(i["oresCut"], [False, False])
        self.assertEqual(i["key"], ["plan target", "none within 1%"])
        nums = [int(x.replace(",", "")) for x in i["numbers"]]
        self.assertEqual(nums, sorted(nums), "ascending as numbers")
        self.assertFalse(i["over"])
        i = self.shape(1080, 1920, "off")
        # The tall shape keeps the controls, the list and the row under it: each card carries its CRAFTS,
        # QUALITY and MOST lines (plan T277 stage P4a), and those kinds (2.9 to 2.5) and the list's foot (5)
        # give way before the controls (2.15, their text stepped down first), the list (2) and the row
        # (2.2) (DECISIONS PG-13, PG-14). Before PG-13 the controls went first.
        self.assertNotIn("ctl", i["anyCut"], "the tall shape keeps the controls: %s" % i)
        self.assertEqual(set(i["anyCut"]) - {"ofact", "ofact omod", "bsl", "scan__foot clamp2"}, set(),   # bsl: a card's spot list (T536); ofact omod: its MODULES line (T552)
                         "only the cards' lines and the list's foot give way in the tall shape: %s" % i)
        self.assertTrue(i["shown"], i)
        self.assertFalse(i["mainEmpty"], i)
        self.assertFalse(i["over"])

    def test_three_targets_cut_the_list_and_no_ore(self):
        self.load("m3")
        i = self.shape(1920, 1080, "on")
        self.assertEqual(i["oresCut"], [False, False, False], i)
        self.assertFalse(i["shown"], "the list goes before any ore: %s" % i)
        self.assertTrue(i["mainEmpty"], i)
        self.assertFalse(i["over"])

    def test_a_spot_of_two_places_has_two_captions_in_one_list(self):
        self.load("yela")
        i = self.shape(1920, 1080, "off")
        self.assertEqual((i["subs"], i["lists"], i["rows"]), (["Surface", "Asteroids"], 1, 29), i)
        self.assertTrue(i["shown"])
        self.load("terminus")
        i = self.shape(1920, 1080, "off")
        self.assertEqual((i["rows"], i["subs"], i["ones"]), (35, ["Surface", "Asteroids"], 3), i)
        self.assertEqual(i["clipped"], [])
        self.assertTrue(i["shown"], i)
        # a caption never ends a column: the row after it starts at the same left edge
        bad = self.page.js("""Array.from(document.querySelectorAll('.scan__sub')).filter((s) => {
            const n = s.nextElementSibling; return !n || Math.round(n.getBoundingClientRect().left) !== Math.round(s.getBoundingClientRect().left);
          }).map((s) => s.textContent)""")
        self.assertEqual(bad, [])

    def test_look_alikes_are_marked_and_keyed(self):
        self.load("bases")
        i = self.shape(1920, 1080, "off")
        self.assertEqual((i["targets"], i["near"]), (3, 9), i)
        self.assertEqual(i["key"], ["plan target", "within 1% of a target"])

    def test_salvage_any_field_lists_nine_rows(self):
        self.load("s_any")
        i = self.shape(1920, 1080, "on")
        self.assertEqual(i["block"], "blk scan frame scan--words")
        self.assertEqual(i["cut"], "3")
        self.assertEqual(i["rows"], 9, i)
        self.assertEqual(i["numbers"].count("2,000"), 2)
        k = i["numbers"].index("2,000")
        self.assertEqual(i["names"][k:k + 2], ["Derelict · Redeemer", "Hull piece"])
        self.assertEqual(i["key"], [], "no target, no rows left out: no key")
        self.assertIn("reading ÷ 2,000 = pieces", i["foot"] or "")
        self.assertFalse(i["over"])
        self.load("s_here")
        i = self.shape(1920, 1080, "on")
        self.assertEqual((i["rows"], i["numbers"]), (5, ["2,000", "3,000", "4,000", "6,000", "6,000+"]), i)
        self.assertEqual(self.page.js("document.querySelector('.scan__name').textContent"), "Scan readings at ARC L4")

    def test_spot_not_in_the_table_gives_one_line(self):
        self.load("unknown")
        i = self.shape(1920, 1080, "on")
        self.assertEqual(i["block"], "blk scan--none", i)
        self.assertFalse(i["alikePane"])
        text = self.page.js("document.querySelector('.blk.scan--none').textContent")
        self.assertTrue(text.startswith("Readings here") and "Spot not in the ore table" in text, text)

    def test_a_hostile_name_is_text_and_the_key_counts_what_was_left_out(self):
        self.load("m1")
        self.page.js("window.__scanName = '<img src=x id=pwnscan onerror=\"document.title=1\">'; window.__scanMore = 6")
        self.load("m1", force=True)
        self.assertTrue(self.page.wait("(document.querySelector('.scan__what') || {}).textContent === '<img src=x id=pwnscan onerror=\"document.title=1\">'", 10))
        self.assertIsNone(self.page.js("document.getElementById('pwnscan') && 'img'"))
        i = self.page.js(SCAN_INFO)
        self.assertEqual(i["key"][-1], "and 6 more", i)
        self.assertEqual(self.page.js("window.__guard"), {"markup": [], "csp": []})

    def test_a_model_from_an_older_service_draws_the_view_as_before(self):
        self.load("m1")
        self.page.js("window.__scanDrop = true")
        self.load("m1", force=True)
        self.assertTrue(self.page.wait("!document.querySelector('#view-host > .blk.scan')", 10))
        self.page.size(1920, 1080)
        self.page.js("document.documentElement.dataset.terminal = 'off'")
        time.sleep(0.4)
        self.assertTrue(self.page.js(SCAN_INFO)["alikePane"], "the look-alike pane is back")

    def test_the_list_is_not_rebuilt_on_the_tick(self):
        self.load("m1")
        self.shape(1920, 1080, "off")
        self.page.js("document.querySelector('#view-host > .blk.scan').__mark = 7")
        time.sleep(2.5)
        self.assertEqual(self.page.js("(document.querySelector('#view-host > .blk.scan') || {}).__mark || null"), 7)

    def test_the_list_is_not_rebuilt_by_a_message_that_leaves_it_alone(self):
        """A new message (the goal moved) redraws what changed, not the list (review T134's W4)."""
        self.load("m1")
        self.shape(1920, 1080, "off")
        self.page.js("document.querySelector('#view-host > .blk.scan').__mark = 8")
        for _ in range(2):
            seen = self.page.js("window.__scanSeen")
            self.load("m1", force=True)
            self.assertTrue(self.page.wait("window.__scanSeen > %d" % seen, 10), "no new message came")
            time.sleep(0.3)
            self.assertEqual(self.page.js("(document.querySelector('#view-host > .blk.scan') || {}).__mark || null"), 8)

    def test_two_targets_that_read_alike_keep_their_marks_and_the_key_names_them(self):
        """The user's choice (2026-12-01): both diamonds stay, and the key names the pair."""
        for name, key, n in (("fairo2", "Gold, Bexalite within 1%", 6), ("terminus2", "Titanium, Agricium within 1%", 9)):
            self.load(name)
            i = self.shape(1920, 1080, "off")
            self.assertEqual(i["key"], ["plan target", key], i)
            self.assertEqual((i["targets"], i["near"]), (n, 0), i)
            both = self.page.js("document.querySelectorAll('.scan__row--target.scan__row--near').length")
            self.assertEqual(both, 0)

    def test_a_full_key_wraps_inside_its_pane_and_the_title_keeps_its_width(self):
        """Six key entries (a target, a look-alike, three pairs, "and 6 more": not reachable with
        today's data) stay inside the list's pane, and the title is not squeezed (review T134: the
        key never wrapped, ran 223 px past its pane and took the title's width)."""
        self.load("bases")
        self.page.js("window.__scanMore = 6; window.__scanPairs = ['Silicon, Iron', 'Silicon, Aluminum', 'Ice, Iron']")
        self.load("bases", force=True)
        self.assertTrue(self.page.wait("document.querySelectorAll('.blk.scan .scan__key > .scan__k').length === 6", 10))
        probe = """(() => { const b = document.querySelector('#view-host > .blk.scan'), k = b.querySelector('.scan__key'),
            n = b.querySelector('.scan__name'), bb = b.getBoundingClientRect(), kb = k.getBoundingClientRect(), nb = n.getBoundingClientRect();
            return {keyOut: Math.round(kb.right - bb.right), overlap: Math.round(nb.right - kb.left),
                    nameW: Math.round(nb.width), clipped: n.scrollWidth > n.clientWidth + 1,
                    out: Array.from(k.children).filter((c) => c.getBoundingClientRect().right > bb.right + 0.5).length}; })()"""
        for w, h, term in SHAPES:
            self.shape(w, h, term)
            p = self.page.js(probe)
            with self.subTest(shape="%dx%d %s" % (w, h, term)):
                self.assertLessEqual(p["keyOut"], 0, p)
                self.assertEqual(p["out"], 0, p)
                self.assertLessEqual(p["overlap"], 0, p)
                self.assertFalse(p["clipped"], "the title keeps its width: %s" % p)
                self.assertGreater(p["nameW"], 200, p)

    def test_a_pyro_scrap_number_stays_in_its_column(self):
        """"10,000+" on a Pyro field fits the Salvage list's number column in every shape (review
        T134: it was 3 to 4 px wider than 3.3em and ran into its name)."""
        self.load("s_pyro")
        for w, h, term in SHAPES:
            i = self.shape(w, h, term)
            self.assertIn("10,000+", i["numbers"], i)
            wide = self.page.js("Array.from(document.querySelectorAll('.blk.scan .scan__n')).filter((n) => "
                                "n.getClientRects().length && (n.scrollWidth > n.clientWidth || "
                                "n.getBoundingClientRect().right > n.nextElementSibling.getBoundingClientRect().left + 0.5))"
                                ".map((n) => n.textContent)")
            self.assertEqual(wide, [], "%dx%d %s" % (w, h, term))

    def test_no_small_type_on_either_view_in_the_four_shapes(self):
        problems = []
        for name in ("m2", "bases", "terminus", "s_any", "s_here", "unknown"):
            self.load(name)
            for w, h, term in SHAPES:
                self.shape(w, h, term)
                problems += ["%s %dx%d %s: %s" % (name, w, h, term, x) for x in self.page.js(SMALL_TYPE)]
                over = self.page.js("document.getElementById('view').classList.contains('is-over')")
                if over:
                    problems.append("%s %dx%d %s: the view overflows" % (name, w, h, term))
        self.assertEqual(problems, [])


# Plan T277 stage P4a: Mining's picked ores as the design's cards.
# Ore and place names are the game's own; every figure is invented. A scene's service reads the
# tracked test price table, tests/prices_fixture.json (T368: until then the checkout's git-ignored
# prices.json, so a scene could not be given a table of its own); every message is still rewritten
# (SELLS), each card's `sell` from this table, so the cards' checks rest on these figures alone.
PICK_ORES = ["Laranite", "Titanium", "Agricium", "Beryl", "Gold", "Taranite"]   # Taranite is in ARC-L4's mix
PICK_SELL = {name: {"price": price, "date": "Nov 26", "at": "Area 18"}
             for name, price in (("Laranite", "31,000"), ("Titanium", "9,400"), ("Agricium", "27,500"), ("Beryl", "4,250"),
                                 ("Gold", "6,100"), ("Taranite", "11,800"), ("Hadanite", "8,500"), ("Tungsten", "4,400"))}
SELLS = r"""
(() => {
  window.__sells = %s;
  window.__more = null;
  window.__edit = (p) => {
    const m = p.board && p.board.model;
    if (m && m.view === "mining" && Array.isArray(m.ores)) for (const o of m.ores) o.sell = window.__sells[o.name] || null;
    return window.__more ? window.__more(p) : p;
  };
})()
""" % json.dumps(PICK_SELL)
PICK_PLAN = scan_plan([("Tungsten", 600)], name="Pick plan")
PICK_FIVE = scan_plan([("Tungsten", 600), ("Taranite", 600), ("Corundum", 600), ("Aluminum", 600), ("Hephaestanite", 600)],
                      name="Plan five")
# No run and no objective with materials: no plan key, so no plan targets (Mining then comes from the
# Golem's one job, the `ship` rule).
PICK_NO_PLAN = {"updated": "2026-11-26T15:00:00-08:00", "objectives": [], "runs": []}
PICK_TOKEN = {"plan": "plan: Pick plan", "five": "plan: Plan five", "none": "ARC L4"}
PICK_PLANS = {"plan": PICK_PLAN, "five": PICK_FIVE, "none": PICK_NO_PLAN}
KIND_ORDER = ["sell", "crafts", "found", "quality", "most"]          # the order the kinds stay in (NP-R46)

# What Mining's cards show, read off the page: each drawn card with the kinds of new line its markup has
# (`has`: what its model gave) and the kinds it shows, what is painted past it, whether a sell line's
# date is cut; the line over the cards, the switch, "Also:", the blocks under the cards.
PICKS_INFO = r"""
(() => {
  const host = document.getElementById("view-host"), v = document.getElementById("view");
  const vr = v.getBoundingClientRect();
  const drawn = (n) => !!n && !n.closest(".is-cut") && n.getClientRects().length > 0;
  const all = Array.from(host.querySelectorAll(".ores__cards > .ore"));
  const cards = all.filter(drawn);
  const info = cards.map((c) => {
    const r = c.getBoundingClientRect();
    const fig = c.querySelector(".read__fig");
    const facts = Array.from(c.querySelectorAll(".ofact[data-group]"));
    const past = Array.from(c.querySelectorAll("*")).filter((n) => !n.closest("svg") && drawn(n)).filter((n) => {
      const b = n.getBoundingClientRect();
      return b.width > 0 && (b.left < r.left - 0.5 || b.right > r.right + 0.5 || b.top < r.top - 0.5 || b.bottom > r.bottom + 0.5);
    }).map((n) => n.className + ": " + n.textContent.slice(0, 30));
    const date = c.querySelector('.ofact[data-group="sell"] .fdate');
    let dateCut = false;
    if (date && drawn(date)) {
      const box = date.closest(".clamp1").getBoundingClientRect(), d = date.getBoundingClientRect();
      dateCut = d.right > box.right + 0.5;
    }
    return { name: c.querySelector(".ore__name").textContent, half: c.classList.contains("ore--half"),
             top: Math.round(r.top), left: Math.round(r.left), width: r.width,
             figTop: fig ? fig.getBoundingClientRect().top : null, figPx: fig ? parseFloat(getComputedStyle(fig).fontSize) : null,
             figsPx: Array.from(c.querySelectorAll(".read__fig")).map((n) => parseFloat(getComputedStyle(n).fontSize)),
             figsFit: Array.from(c.querySelectorAll(".read__fig")).every((n) => n.scrollWidth <= n.clientWidth + 0.5),
             has: facts.map((n) => n.dataset.group), shows: facts.filter(drawn).map((n) => n.dataset.group),
             cuts: facts.map((n) => n.dataset.cut), past: past, dateCut: dateCut,
             one: !!c.querySelector(".reads--one"), meters: c.querySelectorAll(".meter").length,
             sub: Array.from(c.querySelectorAll(".read__sub")).map((n) => n.textContent),
             tier: (c.querySelector(".ore__tier") || {}).textContent || null,
             sell: (c.querySelector('.ofact[data-group="sell"] dd > span') || {}).title || null,
             found: (c.querySelector('.ofact[data-group="found"] dd > span') || {}).textContent || null,
             ofacts: !!c.querySelector(".ofacts"), rule: !!c.querySelector(".ore__rule") };
  });
  let other = 0;
  for (const el of host.querySelectorAll("*")) {
    if (el.closest("svg") || !drawn(el) || el.classList.contains("read__fig")) continue;
    if (!Array.from(el.childNodes).some((n) => n.nodeType === 3 && n.textContent.trim())) continue;
    other = Math.max(other, parseFloat(getComputedStyle(el).fontSize));
  }
  const more = host.querySelector(".ores__more");
  const np = host.querySelector(":scope > .blk.noplace");
  return {
    view: host.className, region: [Math.round(vr.width), Math.round(vr.height)],
    count: all.length, drawn: cards.length, cards: info,
    halfBox: !!host.querySelector(".ores__cards.ores--half"), grid: !!host.querySelector(".ores__cards.ores--grid"),
    cardsW: host.querySelector(".ores__cards") ? host.querySelector(".ores__cards").getBoundingClientRect().width : null,
    from: (host.querySelector(".ores__top .ores__from") || {}).textContent || null,
    sw: (host.querySelector(".ores__top .swl .pick__t") || {}).textContent || null,
    swDrawn: drawn(host.querySelector(".ores__top .swl")), topDrawn: drawn(host.querySelector(".ores__top")),
    also: more && !more.hidden ? more.textContent : "",
    over: v.classList.contains("is-over"), scrolls: v.scrollHeight > v.clientHeight + 1 || v.scrollWidth > v.clientWidth + 1,
    pastView: cards.filter((c) => { const r = c.getBoundingClientRect(); return r.right > vr.right + 0.5 || r.bottom > vr.bottom + 0.5 || r.left < vr.left - 0.5; }).length,
    list: drawn(host.querySelector(":scope > .blk.scan")),
    noplace: np ? { cut: np.dataset.cut || null, drawn: drawn(np), line: drawn(np.querySelector(".oreline")),
                    alike: drawn(np.querySelector(".alike")), lineText: np.querySelector(".oreline p").textContent,
                    pick: (np.querySelector(".oreline button") || {}).textContent || null,
                    alikeText: (np.querySelector(".alike") || {}).textContent || null } : null,
    scanNote: !!host.querySelector(":scope > .blk.scan--none"),
    contract: drawn(host.querySelector(".contract--compact")),
    pickbar: !document.getElementById("pickbar").hidden,
    other: other,
  };
})()
"""

# The goal pane and what stands around it (review T343 M14): its level, whether it, the row that holds
# it and the readings list are drawn.
PICKS_GOAL = r"""
(() => {
  const host = document.getElementById("view-host");
  const drawn = (n) => !!n && !n.closest(".is-cut") && n.getClientRects().length > 0;
  const g = host.querySelector(".goal");
  return { goal: !!g, cut: g ? g.dataset.cut || null : null, drawn: drawn(g),
           // the row (2.2): not given way. A row whose panes are all dropped draws nothing (app.js hollow(), T524)
           row: ((r) => !!r && !r.classList.contains("is-cut"))(host.querySelector(":scope > .blk.act__main")),
           list: drawn(host.querySelector(":scope > .blk.scan")) };
})()
"""
# The switch on the line over the cards (review T343 M19): its width against the line's, whether its
# label is cut by an ellipsis, whether it is painted past the line or over the words beside it.
PICKS_SWITCH = r"""
(() => {
  const top = document.querySelector("#view-host .ores__top"), sw = top && top.querySelector(".swl");
  if (!sw) return null;
  const from = top.querySelector(".ores__from"), pt = sw.querySelector(".pick__t");
  const tr = top.getBoundingClientRect(), s = sw.getBoundingClientRect(), f = from ? from.getBoundingClientRect() : null;
  return { lineW: tr.width, swW: s.width, ellipsis: pt.scrollWidth > pt.clientWidth + 0.5,
           drawn: sw.getClientRects().length > 0 && !sw.closest(".is-cut"),
           past: s.left < tr.left - 0.5 || s.right > tr.right + 0.5,
           over: !!f && f.width > 0 && f.left < s.right - 0.5 && s.left < f.right - 0.5 && f.top < s.bottom - 0.5 && s.top < f.bottom - 0.5 };
})()
"""

# The line over the cards (PG-13: short with no switch) and the cards' labels (review T343 F-dt): the line's
# height, its words' height, and each drawn label's text against its column and its value.
PICKS_LINE = r"""
(() => {
  const host = document.getElementById("view-host");
  const top = host.querySelector(".ores__top"), from = top && top.querySelector(".ores__from");
  const drawn = (n) => !!n && !n.closest(".is-cut") && n.getClientRects().length > 0;
  const text = (el) => {
    const r = document.createRange(); r.selectNodeContents(el);
    const rs = Array.from(r.getClientRects()).filter((x) => x.width > 0);
    return rs.length ? { left: Math.min(...rs.map((x) => x.left)), right: Math.max(...rs.map((x) => x.right)) } : null;
  };
  const labels = Array.from(host.querySelectorAll(".ofact > dt")).filter(drawn).map((dt) => {
    const t = text(dt), b = dt.getBoundingClientRect(), v = text(dt.nextElementSibling);
    return { k: dt.textContent, past: t ? t.right - b.right : null, gap: t && v ? v.left - t.right : null };
  });
  return { sw: !!(top && top.querySelector(".swl")), topH: top ? top.getBoundingClientRect().height : null,
           fromH: from ? from.getBoundingClientRect().height : null, labels: labels };
})()
"""

# The four frames; the regions of a seat with and without the bar.
PICK_FRAMES = ((1080, 1920, "on"), (1080, 1920, "off"), (1920, 1080, "on"), (1920, 1080, "off"))
PICK_REGIONS = {(1080, 1920, "on"): (1080, 1006), (1080, 1920, "off"): (1080, 1486),
                (1920, 1080, "on"): (1140, 838), (1920, 1080, "off"): (1920, 838)}
PICK_BAR = 86                       # px the hand-pick bar takes from the region


@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class PicksOnMiningInTheBrowser(_StreamPage, unittest.TestCase):
    """Mining's cards without a plan (plan T277 §4.6, stage P4a): one service on
    run_a.log at the arrival at ARC-L4 in the Golem with a played stream (in a seat: the band drawn),
    the picks made through the routes, and EDIT only for what the service cannot be brought to here:
    the cards' prices (SELLS, on every message), the longest values, no place, a missing key, a contract."""

    @classmethod
    def setUpClass(cls):
        cls.scene = Scene("run_a.log", until=SCAN_UNTIL, plan=PICK_PLAN, terminal=True, stream=True,
                          settings=dict(CONTROLS_SHOWN, keepalive_seconds=2))
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = Edge(find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(GUARD, EDIT))
        cls.addClassCleanup(cls.page.close)
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
            raise AssertionError("the page drew nothing")
        cls.at = "plan"
        cls.speed = 200

    def setUp(self):
        self.page.js(SELLS)
        self.seat()

    def tearDown(self):
        self.page.js("window.__more = null")
        self.page.js("window.scdash.post('/api/view/live', {})")
        if self.at != "plan":
            self.load("plan")
        self.page.js("window.scdash.post('/api/picks/place', {spot: null})")
        self.page.size(1920, 1080)
        self.page.js("document.documentElement.dataset.terminal = 'on'")

    # --- helpers
    def seat(self):
        """In a seat at a speed no other call used: also a new message, so an edit reaches the page."""
        type(self).speed += 1
        self.seat_until(self.speed)

    def load(self, name):
        """Write one of the plans and wait until the page's head names it (the service rereads it)."""
        path = self.scene.inst.data / "plan.json"
        tmp = path.with_name("plan.json.tmp")
        tmp.write_text(json.dumps(shift_plan(PICK_PLANS[name], self.scene.delta)), encoding="utf-8")
        os.replace(tmp, path)
        type(self).at = name
        self.until("(() => { const w = document.querySelector('.act__where'); return document.getElementById('view-host')"
                   ".className === 'v v--mining' && !!w && w.textContent.includes(%s) && (%s || !w.textContent.includes('plan:')); })()"
                   % (json.dumps(PICK_TOKEN[name]), json.dumps(name != "none")), "the plan %s" % name)

    def post(self, path, body):
        a = self.page.js("window.scdash.post(%s, %s)" % (json.dumps(path), json.dumps(body)))
        self.assertTrue(a and a.get("ok"), "%s: %s" % (path, a))
        return a

    def pick(self, names, quality=600):
        """Pick `names` (the first with a lowest quality) and wait until the cards show them."""
        self.post("/api/picks/ores", {"ores": [{"ore": n, "min_quality": quality if i == 0 else None} for i, n in enumerate(names)]})
        self.until("Array.from(document.querySelectorAll('#view-host .ores__cards > .ore .ore__name')).map((n) => n.textContent)"
                   ".join('|') === %s" % json.dumps("|".join(names)), "the picks %s" % names)

    def info(self, w, h, term, bar=False, js=PICKS_INFO):
        self.page.size(w, h - (PICK_BAR if bar else 0))
        self.page.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
        time.sleep(0.3)
        return self.page.js(js)

    def unpick(self):
        """No picks: the plan's one target (Tungsten) on one card."""
        self.post("/api/picks/ores", {"ores": []})
        self.until("Array.from(document.querySelectorAll('#view-host .ores__cards > .ore .ore__name')).map((n) => n.textContent)"
                   ".join('|') === 'Tungsten'", "the plan's card")

    def edit(self, fn, expr, what):
        """Rewrite the next messages with `fn` (a function of the message, after SELLS), and wait until
        `expr` holds."""
        self.page.js("window.__more = %s" % fn)
        self.seat()
        self.until(expr, what, 10)

    def kinds_hold(self, i, what):
        """No drawn card lacks a kind another drawn card shows while its own markup has it, and the kinds
        shown are a leading part of SELL, CRAFTS, FOUND, QUALITY, MOST (counting the kinds a drawn card has)."""
        cards = i["cards"]
        shown = {k for c in cards for k in c["shows"]}
        present = [k for k in KIND_ORDER if any(k in c["has"] for c in cards)]
        for c in cards:
            self.assertEqual([k for k in KIND_ORDER if k in shown and k in c["has"] and k not in c["shows"]], [],
                             "%s: %s keeps fewer kinds than its neighbours: %s" % (what, c["name"], cards))
        kept = [k for k in present if k in shown]
        self.assertEqual(kept, present[:len(kept)], "%s: the kinds shown are not a leading part: %s" % (what, cards))

    def sound(self, i, what):
        """What holds in every frame and region: no scroll, nothing past its card or the view, no date cut,
        the figures the largest type and not under the floor, the cards of one row lined up."""
        self.assertFalse(i["scrolls"], "%s: the view scrolls" % what)
        self.assertFalse(i["over"], "%s: the view is over" % what)
        self.assertEqual(i["pastView"], 0, "%s: a card past the view" % what)
        for c in i["cards"]:
            self.assertEqual(c["past"], [], "%s: painted past the card %s" % (what, c["name"]))
            self.assertFalse(c["dateCut"], "%s: a date cut on %s" % (what, c["name"]))
            self.assertTrue(c["figsFit"], "%s: a figure of %s wider than its column: %s" % (what, c["name"], c["figsPx"]))
            if c["figPx"] is not None:
                self.assertGreaterEqual(c["figPx"], FLOOR_PX, what)
                self.assertGreaterEqual(c["figPx"], i["other"], "%s: the scan figures are not the largest type" % what)
        rows = {}
        for c in i["cards"]:
            rows.setdefault(c["top"], []).append(c)
        for top, row in rows.items():
            tops = [c["figTop"] for c in row if c["figTop"] is not None]
            if len(tops) > 1:
                self.assertLessEqual(max(tops) - min(tops), 1.0, "%s: the first figures of a row: %s" % (what, row))
            # the figures of a row step down together (plan T277 §7 item 13; review T343 F-figs): one size
            sizes = [px for c in row for px in c["figsPx"]]
            if sizes:
                self.assertLessEqual(max(sizes) - min(sizes), 1.0, "%s: the figure sizes of a row: %s"
                                     % (what, [(c["name"], c["figsPx"]) for c in row]))
        self.assertEqual(self.page.js(SMALL_TYPE), [], what)
        self.kinds_hold(i, what)

    def first_row(self, i):
        return len([c for c in i["cards"] if c["top"] == i["cards"][0]["top"]])

    def bar(self, on):
        """The hand-pick bar: Mining picked by hand (the tightest region), or Live again."""
        if on:
            self.post("/api/view", {"view": "mining"})
            self.until("!document.getElementById('pickbar').hidden", "the hand-pick bar")
        else:
            self.post("/api/view/live", {})
            self.until("document.getElementById('pickbar').hidden", "no hand-pick bar")

    # --- NP-R45, R19, R21, R37, R46: 1 to 6 picks in the four frames, governing and tightest
    def test_one_to_six_picks_in_every_frame_and_region(self):
        for n in range(1, 7):
            self.pick(PICK_ORES[:n])
            for bar in (False, True):
                self.bar(bar)
                for w, h, term in PICK_FRAMES:
                    i = self.info(w, h, term)
                    what = "%d picks, %dx%d %s%s" % (n, w, h, term, " + bar" if bar else "")
                    self.assertTrue(i["pickbar"] == bar, what)
                    rw, rh = PICK_REGIONS[(w, h, term)]
                    self.assertEqual(i["region"], [rw, rh - (PICK_BAR if bar else 0)], what)
                    self.assertEqual(i["count"], n, what)
                    self.assertEqual(i["halfBox"], n > 3, what)
                    self.assertEqual([c["half"] for c in i["cards"]], [n > 3] * i["drawn"], what)
                    self.assertTrue(i["cards"] and i["cards"][0]["name"] == PICK_ORES[0], "%s: the first card stays" % what)
                    gone = PICK_ORES[i["drawn"]:n]
                    self.assertEqual(i["also"], "Also: " + ", ".join(gone) if gone else "", what)
                    for c in i["cards"]:
                        if c["half"]:
                            self.assertNotIn("quality", c["has"], what)
                            self.assertNotIn("most", c["has"], what)
                    wide = rw >= 1500
                    if i["drawn"] > 1:
                        self.assertEqual(self.first_row(i), min(i["drawn"], (3 if wide else 2) if n > 3 else (2 if wide else 1)), what)
                    self.assertTrue((i["from"] or "").startswith("Your picks · "), what)
                    self.assertEqual(i["sw"], "Back to the plan: Tungsten", what)
                    self.sound(i, what)
            self.bar(False)

    def test_two_full_cards_side_by_side_keep_the_portrait_figure_size(self):
        self.pick(PICK_ORES[:2])
        p = self.info(1080, 1920, "on")
        wide = self.info(1920, 1080, "off")
        self.assertEqual(self.first_row(wide), 2, wide)
        self.assertEqual(self.first_row(p), 1, p)
        self.assertGreaterEqual(min(c["figPx"] for c in wide["cards"]), max(c["figPx"] for c in p["cards"]), (wide, p))
        lon = self.info(1920, 1080, "on")
        self.assertEqual(self.first_row(lon), 1, "the column on: the region is 1140 px wide")

    def test_the_kinds_hold_at_every_height(self):
        for n in range(1, 7):
            self.pick(PICK_ORES[:n])
            for w, h, term in PICK_FRAMES:
                for k in range(31):
                    i = self.info(w, h - 20 * k, term)
                    self.kinds_hold(i, "%d picks, %dx%d %s" % (n, w, h - 20 * k, term))

    def test_a_plan_of_five_and_a_place_of_eight_draw_three_full_cards(self):
        self.post("/api/picks/ores", {"ores": []})
        self.load("five")
        self.until("document.querySelectorAll('#view-host .ores__cards > .ore').length === 3", "the plan's three cards")
        i = self.info(1080, 1920, "off")
        self.assertEqual((i["count"], i["halfBox"]), (3, False), i)
        self.assertTrue(i["also"].startswith("Also: ") and i["also"].count(", ") >= 1, i["also"])
        self.assertIsNone(i["sw"], "no picks: no switch")
        self.assertTrue(i["from"].startswith("Plan: Plan five"), i["from"])
        self.sound(i, "plan of five")
        self.load("none")
        self.post("/api/picks/place", {"spot": "lyria"})
        self.until("(document.querySelector('.ores__from') || {}).textContent === 'Nothing picked: the ores of this place, the rarest first'"
                   " && document.querySelector('.act__where').textContent.startsWith('Lyria')", "Lyria's own ores")
        i = self.info(1080, 1920, "on")
        self.assertEqual((i["count"], i["halfBox"]), (3, False), i)
        self.assertGreaterEqual(len(i["also"][len("Also: "):].split(", ")) + 3, 8, "Lyria's ores, eight and more: %s" % i["also"])
        self.assertIsNone(i["sw"])
        self.sound(i, "place of eight")

    def test_the_switch(self):
        self.pick(PICK_ORES[:2])
        self.page.js("window.__shows = 0; if (!window.__realFetch) { window.__realFetch = window.fetch;"
                     " window.fetch = (u, o) => { if (String(u).includes('/api/picks/show')) window.__shows++; return window.__realFetch(u, o); }; }")
        self.assertEqual(self.page.js("document.querySelector('.swl .pick__t').textContent"), "Back to the plan: Tungsten")
        self.page.click(".swl")
        self.assertEqual(self.page.js("document.querySelector('.swl .pick__t').textContent"), "Back to the plan: Tungsten",
                         "nothing changes before the message")
        self.page.click(".swl")                       # within the busy span
        self.until("(document.querySelector('.swl .pick__t') || {}).textContent === 'Show my picks: Laranite, Titanium'", "the plan shown")
        self.assertEqual(self.page.js("window.__shows"), 1, "one click, one request")
        names = self.page.js("Array.from(document.querySelectorAll('.ores__cards > .ore .ore__name')).map((n) => n.textContent)")
        self.assertEqual(names, ["Tungsten"], "the plan's cards")
        time.sleep(SETTLE)
        self.page.click(".swl")
        self.until("(document.querySelector('.swl .pick__t') || {}).textContent === 'Back to the plan: Tungsten'", "the picks again")
        self.assertEqual(self.page.js("window.__shows"), 2)
        # no plan key: no switch
        self.load("none")
        self.until("!document.querySelector('.swl') && document.querySelectorAll('.ores__cards > .ore').length === 2", "no switch")
        # a message with no picks block (an older service): no switch over the plan's picks either
        self.load("plan")
        self.edit("(p) => { delete p.board.picks; return p; }", "!document.querySelector('.swl')", "no picks block")
        self.assertEqual(self.page.js("document.querySelectorAll('.ores__cards > .ore').length"), 2, "the cards as before")

    def test_lines_follow_the_model(self):
        self.pick(PICK_ORES[:3])
        i = self.info(1080, 1920, "off")
        self.assertTrue(all("sell" in c["has"] for c in i["cards"]), i)
        self.assertEqual(i["cards"][0]["sell"], "31,000 (Nov 26) at Area 18", i)
        levels = {"most": "2.9", "quality": "2.8", "modules": "2.75", "found": "2.7", "crafts": "2.6", "sell": "2.5"}  # MODULES T552, T559
        for c in i["cards"]:
            self.assertEqual([levels[k] for k in c["has"]], c["cuts"], c)
        # one card without sell: the others keep theirs
        self.edit("(p) => { p.board.model.ores[1].sell = null; return p; }",
                  "document.querySelectorAll('.ores__cards > .ore')[1] && !document.querySelectorAll('.ores__cards > .ore')[1].querySelector('[data-group=sell]')",
                  "one card without sell")
        # a window with room for every kind: at 1080x1920 the three cards' kinds give way before the
        # controls (DECISIONS PG-13; P-off keeps none)
        i = self.info(1080, 2520, "off")
        self.assertEqual(["sell" in c["shows"] for c in i["cards"]], [True, False, True], i)
        # no crafting table: no CRAFTS, QUALITY or MOST; no price table: no SELL
        self.edit("(p) => { for (const o of p.board.model.ores) { o.crafts = null; o.sell = null; } return p; }",
                  "!document.querySelector('.ores__cards [data-group=crafts], .ores__cards [data-group=sell]')", "no crafts, no sell")
        i = self.info(1080, 1920, "on")
        self.assertEqual({k for c in i["cards"] for k in c["has"]} & {"crafts", "quality", "most", "sell"}, set(), i)
        # a card with none of the new keys (T552's `modules` among them): the built card
        self.edit("(p) => { for (const o of p.board.model.ores) { delete o.crafts; delete o.sell; delete o.found; delete o.found_more; delete o.mode; delete o.best_spots; delete o.modules; } return p; }",
                  "!document.querySelector('.ores__cards .ofacts')", "no new keys")
        i = self.info(1080, 1920, "on")
        self.assertFalse(any(c["ofacts"] for c in i["cards"]), i)

    def test_a_sell_line_with_no_place_words_no_at(self):
        """A price with no place (`sell.at` null or empty: the service can give one since stage T379): the
        SELL line, its text and its title, is the price and its date, with no " at " and no "null"."""
        self.pick(PICK_ORES[:2])
        self.info(1080, 1920, "off")
        lines = ("Array.from(document.querySelectorAll('#view-host .ores__cards > .ore')).map((c) => {"
                 " const s = c.querySelector('.ofact[data-group=sell] dd > span');"
                 " return [c.querySelector('.ore__name').textContent, s ? s.textContent : null, s ? s.title : null]; })")
        for at in (None, ""):
            self.edit("(p) => { for (const o of p.board.model.ores) if (o.sell) o.sell = Object.assign({}, o.sell, {at: %s}); return p; }"
                      % json.dumps(at),
                      "(() => { const s = document.querySelectorAll('#view-host .ores__cards .ofact[data-group=sell] dd > span');"
                      " return s.length === 2 && Array.from(s).every((n) => !n.textContent.includes('Area 18')); })()",
                      "the SELL lines with at %r" % (at,))
            got = self.page.js(lines)
            self.assertEqual(len(got), 2, got)
            for name, text, title in got:
                want = "%s (Nov 26)" % PICK_SELL[name]["price"]
                self.assertEqual((text, title), (want, want), "at %r: %s" % (at, got))

    def test_longest_values(self):
        long = ("(p) => { const m = p.board.model; m.where = 'Asteroid mining bases in Stanton (51) · place picked by hand';"
                " for (const o of m.ores) { o.name = 'Hephaestanite'; o.tier_text = 'Uncommon · not in this spot\\'s rock mix';"
                " o.sell = {price: '1,800,000', date: 'Nov 26', at: 'MIC-L1 Shallow Frontier Station'};"
                " o.found = [{name: 'Asteroid mining bases in Stanton (51)', share: '28%'}, {name: 'Lyria', share: '5%'}, {name: 'Wala', share: '5%'}];"
                " o.found_more = 9; o.crafts = {line: '128 blueprints: ship components 61, armor 40, ship weapons 17, personal weapons 10',"
                " quality: 'moves Integrity, Cooling, Power draw, Heat, Distortion', most: 'Omnisky XII Cannon and its many variants, 2.08 SCU'}; }"
                " return p; }")
        for n in (3, 6):
            self.pick(PICK_ORES[:n])
            self.edit(long, "Array.from(document.querySelectorAll('.ores__cards .ore__name')).every((x) => x.textContent === 'Hephaestanite')",
                      "the longest values")
            for bar in (False, True):
                self.bar(bar)
                for w, h, term in PICK_FRAMES:
                    i = self.info(w, h, term)
                    what = "longest, %d picks, %dx%d %s%s" % (n, w, h, term, " + bar" if bar else "")
                    self.sound(i, what)
                    for c in i["cards"]:
                        if c["sell"]:
                            self.assertEqual(c["sell"], "1,800,000 (Nov 26) at MIC-L1 Shallow Frontier Station", what)
            self.bar(False)
            self.page.js("window.__more = null")

    def test_no_place_draws_the_line_and_the_look_alikes_together(self):
        self.pick(PICK_ORES[:2])
        self.edit("(p) => { const m = p.board.model; m.spot = null; m.scan = null;"
                  " m.scan_note = 'Place not known: pick a place for the list of readings there.';"
                  " m.alike = 'Within 1% anywhere: Torite 11,700 reads like Laranite at 3 rocks.'; return p; }",
                  "!!document.querySelector('#view-host > .blk.noplace')", "no place")
        i = self.info(1080, 1920, "off")
        self.assertEqual(i["noplace"]["cut"], "2", i)
        self.assertTrue(i["noplace"]["line"] and i["noplace"]["alike"], i)
        self.assertEqual(i["noplace"]["lineText"], "Place not known: pick a place for the list of readings there.")
        self.assertEqual(i["noplace"]["pick"], "Pick a place", "the line's button (stage P4b)")
        self.assertFalse(i["scanNote"], "the built note is not drawn as well")
        # where the fit takes it, both go: the two are one block
        for w, h, term in PICK_FRAMES:
            self.sound(self.info(w, h, term), "no place, %dx%d %s" % (w, h, term))
            for k in range(0, 31, 3):
                i = self.info(w, h - 20 * k, term)
                self.assertEqual(i["noplace"]["line"], i["noplace"]["alike"], i)

    def test_a_hand_ore_has_one_reading(self):
        self.pick(["Laranite", "Hadanite"])
        i = self.info(1080, 1920, "off")
        hand = i["cards"][1]
        self.assertEqual((hand["tier"], hand["one"], hand["meters"], hand["sub"]), ("Hand-mined", True, 0, ["each deposit"]), hand)
        self.assertFalse(hand["rule"], "no Take / Skip with no quality: no room kept for one")
        self.assertFalse(i["cards"][0]["one"])

    def test_with_a_contract(self):
        self.pick(PICK_ORES[:1])
        self.edit("(p) => { p.board.model.contract = {giver: 'Shubin Interstellar', kind_name: 'Mining', reward: '48,500',"
                  " title: 'Deliver Laranite to the refinery', before: 0, objectives: [{state: 'now', text: 'Mine 2 SCU of Laranite'}]}; return p; }",
                  "!!document.querySelector('.contract--compact')", "a contract")
        # the compact contract outlasts the cards' new lines (2.4 under SELL's 2.5) and goes before the goal pane
        self.assertEqual(self.page.js("document.querySelector('.contract--compact').dataset.cut"), "2.4")
        for w, h, term in PICK_FRAMES:
            self.sound(self.info(w, h, term), "a contract, %dx%d %s" % (w, h, term))

    # --- review T343: the faults its first tests let through
    def test_one_card_spans_the_region(self):
        """F-single: one card (one pick, or the plan's one target) is as wide as the cards' box in every
        frame, as the built card was; at 1920x1080 with the column off it is not the left half of a grid
        of two with the right half empty. Two cards there stand in a grid of two."""
        for picks in (PICK_ORES[:1], None):
            if picks:
                self.pick(picks)
            else:
                self.unpick()
            for w, h, term in PICK_FRAMES:
                i = self.info(w, h, term)
                what = "%s, %dx%d %s" % ("one pick" if picks else "the plan's one target", w, h, term)
                self.assertEqual(i["drawn"], 1, what)
                self.assertFalse(i["grid"], "%s: one card in a grid of two" % what)
                self.assertAlmostEqual(i["cards"][0]["width"], i["cardsW"], delta=1, msg="%s: the card is not as wide as its box: %s" % (what, i))
                rw = PICK_REGIONS[(w, h, term)][0]
                self.assertLessEqual(rw - i["cards"][0]["width"], 130, "%s: the card does not span the region (%d px): %s" % (what, rw, i))
                self.sound(i, what)
        self.pick(PICK_ORES[:2])
        i = self.info(1920, 1080, "off")
        self.assertTrue(i["grid"] and self.first_row(i) == 2, "two cards: a grid of two, one row: %s" % i)

    def test_the_figures_of_a_row_step_down_together(self):
        """F-figs: cards side by side whose figures need different room draw them at one size, the size the
        widest needs; a card alone in its row keeps its own (plan T277 §7 item 13)."""
        wide = ("(p) => { const o = p.board.model.ores; for (const r of o[0].reads || []) r.scan = '188,750';"
                " for (const c of o.slice(1)) for (const r of c.reads || []) r.scan = '3,400'; return p; }")
        rows = 0
        for n in (2, 3, 6):
            self.pick(PICK_ORES[:n])
            self.edit(wide, "(document.querySelector('#view-host .read__fig') || {}).textContent === '188,750'", "one card's wide figures")
            for w, h, term in PICK_FRAMES:
                i = self.info(w, h, term)
                what = "%d picks, one card's figures wide, %dx%d %s" % (n, w, h, term)
                self.sound(i, what)                  # one size in each row, every figure inside its column
                row = [c for c in i["cards"] if c["top"] == i["cards"][0]["top"]]
                if len(row) > 1:
                    rows += 1
                    # the short figures stepped down with the wide one (their own room would have kept them larger)
                    self.assertEqual({px for c in row for px in c["figsPx"]}, {row[0]["figsPx"][0]}, what)
            self.page.js("window.__more = null")
        self.assertGreaterEqual(rows, 4, "cards side by side in too few frames: %d" % rows)

    def test_the_goal_pane_gives_way_at_its_level(self):
        """M14: the goal pane gives way at its own level, 2.3: on the way down it goes before the row that
        holds it (2.2) and the readings list (2), so where it first goes, both still stand."""
        self.unpick()
        self.until("!!document.querySelector('#view-host .goal')", "the plan's goal pane")
        seen = []
        for w, h, term in PICK_FRAMES:
            was = None
            for k in range(31):
                s = self.info(w, h - 20 * k, term, js=PICKS_GOAL)
                what = "the goal pane, %dx%d %s" % (w, h - 20 * k, term)
                self.assertTrue(s["goal"], what)
                self.assertEqual(s["cut"], "2.3", what)
                if was and not s["drawn"]:
                    self.assertTrue(s["row"], "%s: went with its row, not before it: %s" % (what, s))
                    self.assertTrue(s["list"], "%s: went after the readings list: %s" % (what, s))
                    seen.append(what)
                    break
                was = s["drawn"]
        self.assertTrue(seen, "the goal pane went at no height of any frame")

    def test_the_scan_key_follows_the_model(self):
        """M15: the readings list's target key is the model's `scan.target_word` ("picked" with picks,
        "plan target" with the plan), and "plan target" when the key is missing."""
        key = ("Array.from(document.querySelectorAll('#view-host .scan__k--target')).map((n) => n.textContent).join('|') === %s")
        self.pick(["Taranite", "Laranite"])                  # Taranite is in ARC-L4's mix: a target row in the list
        self.until(key % json.dumps("picked"), "the key with picks")
        self.unpick()
        self.until(key % json.dumps("plan target"), "the key with the plan")
        self.pick(["Taranite", "Laranite"])
        self.until(key % json.dumps("picked"), "the key with picks again")
        self.edit("(p) => { p.board.model.scan.target_word = 'hand pick'; return p; }", key % json.dumps("hand pick"), "the model's own word")
        self.edit("(p) => { delete p.board.model.scan.target_word; return p; }", key % json.dumps("plan target"), "no word in the model")

    def test_a_long_switch_label_is_capped(self):
        """M19: the switch takes at most 62 % of the line over the cards; a longer label is cut by an
        ellipsis, never painted past the line or over the words beside it."""
        self.pick(PICK_ORES[:2])
        names = ["Hephaestanite", "Quantainium", "Aslarite", "Corundum", "Taranite", "Stileron"]
        text = "Back to the plan: " + ", ".join(names)
        self.edit("(p) => { p.board.picks.plan_targets = %s; return p; }" % json.dumps(names),
                  "(document.querySelector('.swl .pick__t') || {}).textContent === %s" % json.dumps(text), "a long switch label")
        cut = 0
        for w, h, term in PICK_FRAMES:
            s = self.info(w, h, term, js=PICKS_SWITCH)
            what = "a long switch label, %dx%d %s: %s" % (w, h, term, s)
            self.assertTrue(s and s["drawn"], what)
            self.assertLessEqual(s["swW"], 0.62 * s["lineW"] + 1, what)
            self.assertFalse(s["past"], what)
            self.assertFalse(s["over"], what)
            cut += s["ellipsis"]
        self.assertGreater(cut, 0, "the label was cut in no frame: the test proves nothing")

    # --- round 2: the amended design (DECISIONS PG-13)
    def test_the_line_over_the_cards_is_short_without_the_switch(self):
        """PG-13: with no switch the line over the cards is only its words; with the switch it keeps the
        button's 48 px row. F-dt: every drawn label paints inside its column, at least 12 px before its
        value, in every frame (at the frame's height, and 600 px taller where every kind is drawn)."""
        labels = 0
        for picks in (PICK_ORES[:3], None):
            if picks:
                self.pick(picks)
            else:
                self.unpick()
            for w, h, term in PICK_FRAMES:
                for extra in (0, 600):
                    s = self.info(w, h + extra, term, js=PICKS_LINE)
                    what = "%s, %dx%d %s: %s" % ("three picks" if picks else "the plan's one target", w, h + extra, term, s)
                    self.assertEqual(s["sw"], bool(picks), what)
                    if picks:
                        self.assertGreaterEqual(s["topH"], 47.5, what)
                    else:
                        self.assertLessEqual(s["topH"], s["fromH"] + 0.5, "%s: the short line is only its words" % what)
                    for lb in s["labels"]:
                        labels += 1
                        self.assertLessEqual(lb["past"], 0.5, "%s: %s past its column" % (what, lb["k"]))
                        self.assertGreaterEqual(lb["gap"], 11.5, "%s: %s too near its value" % (what, lb["k"]))
        self.assertGreater(labels, 20, "too few labels drawn to prove anything")

    def test_one_card_left_by_the_fit_spans_the_region(self):
        """Round 1's open question: when the fit drops the second of two cards at 1920x1080 with the column
        off, the first does not stay in the left half of the grid of two."""
        self.pick(PICK_ORES[:2])
        alone = 0
        for bar in (False, True):
            self.bar(bar)
            for k in range(41):
                i = self.info(1920, 1080 - 15 * k, "off", bar=bar)
                if i["drawn"] == 1:
                    alone += 1
                    self.assertAlmostEqual(i["cards"][0]["width"], i["cardsW"], delta=1,
                                           msg="1920x%d off%s: one card left in half the grid: %s" % (1080 - 15 * k, " + bar" if bar else "", i))
        self.bar(False)
        print("\none card left by the fit at L-off: %d heights" % alone)


# ---------------------------------------------------------------- plan T277 stage P4b: the picker
# The page's fetch, seen and steered from the test (installed before the page's script, so on every
# load): each GET of /api/catalog counted (`cat`), held back until `release()` (`hold`), answered by
# the hook with a failure (`fail`: {status, body}) or rewritten (`catEdit`, a function of the answer);
# each POST to a picks route recorded as the page sent it (`posts`: {path, body}), its body rewritten
# by `reqEdit` before it leaves, or answered once by the hook (`reqFail`). The catalog's real requests
# are also counted through the browser's network events (NP-R48).
PICKER_HOOK = r"""
(() => {
  const real = window.fetch.bind(window);
  const g = window.__pk = { cat: 0, posts: [], hold: false, held: [], fail: null, catEdit: null, reqEdit: null, reqFail: null };
  const json = (status, body) => new Response(JSON.stringify(body), { status: status, headers: { "Content-Type": "application/json" } });
  g.release = () => { const h = g.held; g.held = []; h.forEach((f) => f()); };
  window.fetch = function (url, opt) {
    const u = String(url && url.url ? url.url : url).replace(/^https?:\/\/[^/]+/, "");
    if (u === "/api/catalog") {
      g.cat++;
      if (g.fail) return Promise.resolve(json(g.fail.status, g.fail.body));
      const go = () => real(url, opt).then((r) => (!g.catEdit ? r : r.json().then((a) => json(r.status, g.catEdit(a)))));
      if (g.hold) return new Promise((res, rej) => { g.held.push(() => (g.fail ? Promise.resolve(json(g.fail.status, g.fail.body)) : go()).then(res, rej)); });
      return go();
    }
    if (opt && opt.method === "POST" && (u.startsWith("/api/picks/") || u.startsWith("/api/view"))) {
      let body = null;
      try { body = JSON.parse(opt.body); } catch (e) { body = opt.body; }
      g.posts.push({ path: u, body: body });
      if (g.reqFail) { const f = g.reqFail; g.reqFail = null; return Promise.resolve(json(f.status, f.body)); }
      if (g.reqEdit) opt = Object.assign({}, opt, { body: JSON.stringify(g.reqEdit(u, body)) });
    }
    return real(url, opt);
  };
  // `hush`: the stream's states dropped before the page hears them (no message arrives at all)
  const Prev = window.EventSource;
  const W2 = function (url) {
    const es = new Prev(url), add = es.addEventListener.bind(es);
    es.addEventListener = (type, fn, o) => add(type, (e) => { if (type === "state" && g.hush) return; fn(e); }, o);
    return es;
  };
  W2.CLOSED = Prev.CLOSED; W2.OPEN = Prev.OPEN; W2.CONNECTING = Prev.CONNECTING;
  window.EventSource = W2;
  // the messages: the last one drawn kept (as edited); while frozen, that one is drawn again, so the
  // page sees nothing new (a request's answer arrives, the message carrying it does not)
  window.__more = null; window.__frozen = null; window.__last = null;
  window.__edit = (p) => {
    if (window.__frozen) return JSON.parse(window.__frozen);
    const q = window.__more ? window.__more(p) : p;
    window.__last = JSON.stringify(q);
    return q;
  };
  // a button or a label found by its words inside `scope`, tagged for a real pointer click
  window.__tag = (scope, sel, words) => {
    const b = Array.from(document.querySelectorAll(scope + " " + sel)).find((x) => x.getClientRects().length && x.textContent.trim() === words);
    if (!b) return null;
    b.scrollIntoView({ block: "nearest" });
    b.dataset.t = "t" + (++window.__tagN);
    return "[data-t=" + b.dataset.t + "]";
  };
  window.__tagN = 0;
})();
"""
# Invented prices for the table's Best price (NP-R33's other case uses none): a scene's service reads the
# test price table (tests/prices_fixture.json since T368; PICK_ORES's note), and the catalog's answer is
# still rewritten on its way in, so the table's checks rest on these figures alone.
PICKER_PRICES = {"Laranite": 31000, "Quartz": 1550, "Iron": 1200, "Beryl": 4300, "Titanium": 9400, "Agricium": 27100,
                 "Torite": 3100, "Hadanite": 8500, "Quantainium": 88000, "Taranite": 11800}
PICKER_SELL = r"""
(a) => { a.prices_from = "An invented table";
  for (const r of a.ores) { const v = %s[r.ore]; r.sell = v ? { price: v.toLocaleString("en-US"), date: "Nov 26", at: "Area 18", value: v } : null; }
  return a; }
""" % json.dumps(PICKER_PRICES)
# What a home of the table (the layer when open, else the view's place) shows: its rows' ids in order,
# which are ticked, the heads, the count, the send button, the first line, the lines under the heads.
PICKER_READ = r"""
(() => {
  const L = document.getElementById("layer");
  const root = L && !L.hidden ? L : document.getElementById("view-host");
  const drawn = (n) => !!n && n.getClientRects().length > 0;
  const q = (s) => root.querySelector(s), t = (s) => (drawn(q(s)) ? q(s).textContent : null);
  const send = q(".otab__send");
  return {
    layer: !!L && !L.hidden, home: root.id, table: !!q(".otab"), places: !!q(".places"),
    rows: Array.from(root.querySelectorAll(".otab__rows > .orow")).filter(drawn).map((r) => r.dataset.id),
    ticked: Array.from(root.querySelectorAll(".otab__rows > .orow")).filter((r) => r.querySelector(".tick input").checked).map((r) => r.dataset.id),
    refused: Array.from(root.querySelectorAll(".orow--refused")).map((r) => r.dataset.id),
    refuse: t(".orow__refuse"),
    heads: Array.from(root.querySelectorAll(".otab__cols button.colh")).filter(drawn).map((b) => b.textContent),
    sorted: Array.from(root.querySelectorAll(".otab__cols [aria-sort]")).filter(drawn).map((b) => [b.textContent, b.getAttribute("aria-sort")]),
    hereOff: !!Array.from(root.querySelectorAll(".otab__cols button.colh")).find((b) => b.textContent === "Here" && b.disabled),
    hereFilterOff: !!Array.from(root.querySelectorAll(".otab__bar .seg__b")).find((b) => b.textContent === "Here" && b.querySelector("input").disabled),
    hereCells: Array.from(root.querySelectorAll(".otab__rows .orow__here")).map((c) => c.textContent).filter(Boolean).length,
    count: t(".otab__count"), countWarn: drawn(q(".otab__count")) && getComputedStyle(q(".otab__count")).color === getComputedStyle(document.querySelector(".tick--refused") || document.body).borderTopColor,
    send: send && drawn(send) ? { words: send.textContent, off: send.disabled, busy: send.getAttribute("aria-busy") } : null,
    first: t(".otab__first"), why: t(".otab__why"), place: t(".otab__place"), suggest: t(".suggest"),
    state: t(".otab__state"), filters: root.querySelectorAll(".otab__bar .seg, .places__bar .seg").length,
    back: !!Array.from(root.querySelectorAll("button")).find((b) => drawn(b) && b.textContent.trim() === "Back"),
    crafts: root.querySelectorAll(".orow__crafts1, .orow__f--crafts").length,
    scroll: (q(".otab__rows") || {}).scrollTop || 0,
    filterOn: Array.from(root.querySelectorAll(".otab__bar .seg__b")).filter((b) => b.querySelector("input").checked).map((b) => b.textContent),
  };
})()
"""
# What the fit leaves (NP-R21, R39): the region, small type, what is painted past its box or sideways,
# a cut date, what scrolls, and the rows wholly inside the rows' scroll box.
PICKER_FIT = r"""
(() => {
  const L = document.getElementById("layer"), v = document.getElementById("view");
  const root = L && !L.hidden ? L : document.getElementById("view-host");
  const drawn = (n) => !!n && n.getClientRects().length > 0;
  const vr = v.getBoundingClientRect(), rr = root.getBoundingClientRect(), out = [];
  for (const el of root.querySelectorAll("*")) {
    if (el.closest("svg") || !drawn(el)) continue;
    const b = el.getBoundingClientRect();
    if (b.width && (b.right > rr.right + 0.5 || b.left < rr.left - 0.5)) out.push("sideways " + el.className + ": " + el.textContent.slice(0, 30));
  }
  for (const n of root.querySelectorAll(".orow__ore, .spot b, .pgroup__h")) {
    if (!drawn(n)) continue;
    const box = n.closest(".orow, .spot, .pgroup").getBoundingClientRect(), b = n.getBoundingClientRect();
    if (n.scrollWidth > n.clientWidth + 0.5 || b.right > box.right + 0.5) out.push("past its box: " + n.textContent);
  }
  for (const d of root.querySelectorAll(".fdate")) {
    if (!drawn(d)) continue;
    const c = d.closest(".clamp1");
    if (c && d.getBoundingClientRect().right > c.getBoundingClientRect().right + 0.5) out.push("date cut: " + c.textContent);
  }
  const box = root.querySelector(".otab__rows"), br = box ? box.getBoundingClientRect() : null;
  const rows = Array.from(root.querySelectorAll(".otab__rows > .orow")).filter(drawn);
  const scrolls = (n) => !!n && (n.scrollHeight > n.clientHeight + 1);
  const side = (n) => !!n && n.scrollWidth > n.clientWidth + 1;
  return {
    region: [Math.round(vr.width), Math.round(vr.height)], problems: out,
    whole: br ? rows.filter((r) => { const b = r.getBoundingClientRect(); return b.top >= br.top - 0.5 && b.bottom <= br.bottom + 0.5; }).length : null,
    viewScrolls: scrolls(v) || side(v), rootScrolls: scrolls(root) || side(root),
    rowsSide: side(box), bodySide: side(root.querySelector(".pgroups")), bodyScrolls: scrolls(root.querySelector(".pgroups")),
    pastView: !!(L && !L.hidden) && (rr.bottom > vr.bottom + 0.5 || rr.top < vr.top - 0.5 || rr.right > vr.right + 0.5),
  };
})()
"""
# Table rows wholly in sight as it opens (in a seat | in a seat + bar), and Now's regions there.
PICKER_SIGHT = {"place": {(1080, 1920, "on"): (9, 8), (1080, 1920, "off"): (14, 13), (1920, 1080, "on"): (7, 6), (1920, 1080, "off"): (11, 9)},
                "two": {(1080, 1920, "on"): (8, 7), (1080, 1920, "off"): (14, 13), (1920, 1080, "on"): (5, 4), (1920, 1080, "off"): (9, 7)},
                "six": {(1080, 1920, "on"): (6, 5), (1080, 1920, "off"): (11, 10), (1920, 1080, "on"): (4, 4), (1920, 1080, "off"): (6, 5)}}
NOW_REGIONS = {(1080, 1920, "on"): (1080, 1006), (1080, 1920, "off"): (1080, 1486), (1920, 1080, "on"): (1140, 811), (1920, 1080, "off"): (1920, 811)}
PICKER_SIX = ["Laranite", "Titanium", "Agricium", "Beryl", "Gold", "Taranite"]
PICKER_SIX_DESIGN = ["Laranite", "Beryl", "Quantainium", "Hephaestanite", "Gold", "Taranite"]   # s2-six-refused's four, and two
LONGEST_SPOT = "stanton-asteroid-mining-bases"           # "Asteroid mining bases in Stanton (51)", the longest Stanton name


def _num(s):
    try:
        return float(str(s).replace(",", "")) if s not in (None, "") else None
    except ValueError:
        return None


# Each head's own direction and the value it sorts by (plan §4.6 "How a column sorts"), from the catalog row.
PICKER_SORTS = {
    "Ore": (1, lambda r, s: r["ore"]),
    "Mode": (1, lambda r, s: {"Ship": 0, "ROC": 1, "Hand": 2}.get(r.get("mode"))),
    "Tier": (-1, lambda r, s: r.get("tier_rank") if r.get("tier") else None),
    "One rock": (1, lambda r, s: _num(r.get("rock"))),
    "Likeliest": (1, lambda r, s: _num(r.get("top"))),
    "Here": (-1, lambda r, s: ((r.get("at") or {}).get(s) or {}).get("share")),
    "Best price": (-1, lambda r, s: (r.get("sell") or {}).get("value")),
    "Crafts": (-1, lambda r, s: (r.get("crafts") or {}).get("value")),
    "Found": (1, lambda r, s: r.get("spots")),
    "Best refinery": (-1, lambda r, s: (r.get("refine") or {}).get("value")),
}


def picker_sorted(ores, head, d, spot):
    """The rows in the order a head gives them: by its value in direction `d`, rows with no value after
    the rest both ways, ties by name A to Z."""
    f = PICKER_SORTS[head][1]
    have = [r for r in ores if f(r, spot) is not None]
    none = sorted([r for r in ores if f(r, spot) is None], key=lambda r: r["ore"])
    have.sort(key=lambda r: r["ore"])
    have.sort(key=lambda r: f(r, spot), reverse=d < 0)                 # stable: ties keep the name order
    return [r["ore"] for r in have + none]


def picker_open(ores, spot):
    """The opening order (plan §4.6): with a place, its ship ores and then
    its ROC and hand ores, each by share, the largest first; then every other ore, the rarest tier first
    and an ore with no tier after those with one; the rows that cannot be picked last; ties by name."""
    def key(r):
        if r.get("pickable") is not True:
            return (3, 0, r["ore"])
        x = ((r.get("at") or {}).get(spot) or {}) if spot else {}
        if x:
            return (0 if r.get("mode") == "Ship" else 1, -x["share"], r["ore"])
        return (2, -(r["tier_rank"] if r.get("tier") and r.get("tier_rank") is not None else -1), r["ore"])
    return [r["ore"] for r in sorted(ores, key=key)]


@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class PickerInTheBrowser(_StreamPage, unittest.TestCase):
    """The ore table, the place chooser and the desk panel's Picked part (plan T277 §4.6, stage P4b):
    one service on run_a.log at the arrival at ARC-L4 in the Golem (ARC L4 the
    place, from the log; no plan, so Mining draws the place's ores and the table opens as a layer from
    "Ores") with a played stream (in a seat), real pointer clicks, the requests counted by PICKER_HOOK
    and the browser's network events. The page is reloaded before each test (the table's filters and
    sort last for a page load), in 1080x1920 with the terminal's band on. EDIT (through the hook's
    `__more`) only for what the service cannot be brought to here: no place, a `last_seen`, the table in
    Mining's place with a place known, an older service, another catalog revision."""

    @classmethod
    def setUpClass(cls):
        cls.scene = Scene("run_a.log", until=SCAN_UNTIL, plan=PICK_NO_PLAN, terminal=True, stream=True,
                          settings={"keepalive_seconds": 2})
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = Edge(find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page("about:blank", before=(GUARD, EDIT, PICKER_HOOK))
        cls.addClassCleanup(cls.page.close)
        cls.page.call("Network.enable")
        cls.net = 0
        cls.page.call("Page.navigate", {"url": cls.scene.url})
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
            raise AssertionError("the page drew nothing")
        cls.speed = 300
        cls.sight = {}
        import urllib.request
        cls.catalog = json.loads(urllib.request.urlopen(cls.scene.url + "api/catalog", timeout=30).read())
        for r in cls.catalog["ores"]:
            v = PICKER_PRICES.get(r["ore"])
            r["sell"] = {"value": v} if v else None

    @classmethod
    def tearDownClass(cls):
        if cls.sight:
            print("\nrows wholly in sight as the table opens (page | the design), in a seat / + bar:")
            for (case, frame), got in sorted(cls.sight.items()):
                print("  %-6s %-16s %s | %s" % (case, frame, tuple(got), PICKER_SIGHT[case][tuple(int(x) if x.isdigit() else x for x in frame.replace("x", " ").split())]))

    def setUp(self):
        p = self.page
        p.js("window.__more = null; window.__frozen = null")
        p.js("window.scdash.post('/api/view/live', {})")
        p.js("window.scdash.post('/api/picks/ores', {ores: []})")
        p.js("window.scdash.post('/api/picks/place', {spot: null})")
        p.call("Page.bringToFront")
        self.shape(1080, 1920, "on")
        p.call("Page.reload")
        time.sleep(0.5)
        self.assertTrue(p.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__pk", 20))
        p.js("window.__pk.catEdit = %s" % PICKER_SELL)
        self.msg()
        self.until("document.getElementById('view-host').className === 'v v--mining'", "Mining")
        self.nets()

    # --- helpers
    def msg(self):
        """A new message (in a seat at a speed no other call used), drawn."""
        type(self).speed += 1
        self.seat_until(self.speed)

    def js(self, expr):
        return self.page.js(expr)

    def read(self):
        return self.js(PICKER_READ)

    def nets(self):
        """The GETs of /api/catalog the browser sent so far (network events), since the class began."""
        self.page.pump(0.3)
        type(self).net += len([e for e in self.page.take_events("Network.requestWillBeSent")
                               if e["params"]["request"]["url"].endswith("/api/catalog")])
        self.page.events = [e for e in self.page.events if not str(e.get("method", "")).startswith("Network.")]
        return self.net

    def posts(self, clear=False):
        out = self.js("window.__pk.posts")
        if clear:
            self.js("window.__pk.posts = []")
        return out

    def click_words(self, scope, sel, words):
        s = self.js("window.__tag(%s, %s, %s)" % (json.dumps(scope), json.dumps(sel), json.dumps(words)))
        self.assertTrue(s, "no %s %r in %s: %s" % (sel, words, scope, self.read()))
        self.page.click(s)
        time.sleep(0.15)

    def open_table(self):
        """The layer from Mining's "Ores", its rows drawn."""
        self.page.click("#view-host .act__tools .pbtn--sm")
        self.until("!document.getElementById('layer').hidden && !!document.querySelector('#layer .otab__rows .orow')", "the table")
        time.sleep(SETTLE)

    def back(self):
        self.click_words("#layer", "button", "Back")
        time.sleep(SETTLE)

    def tick(self, ore, root="#layer"):
        sel = '%s .orow[data-id="%s"] .tick' % (root, ore)
        self.js("document.querySelector(%s).scrollIntoView({block: 'nearest'})" % json.dumps(sel))
        time.sleep(0.1)
        self.page.click(sel)
        time.sleep(0.15)

    def edit(self, fn, expr, what):
        self.js("window.__more = %s" % fn)
        self.msg()
        self.until(expr, what, 10)

    def picks_of(self):
        return self.js("JSON.parse(window.__last).board.picks")

    def panel(self, on=True):
        self.page.click("#sw-more")
        self.assertTrue(self.page.wait("document.getElementById('panel').hidden === %s" % json.dumps(not on), 5))
        time.sleep(0.2)

    # --- NP-R48: the catalog's requests
    def test_the_catalog_is_fetched_when_a_home_shows_and_after_another_revision(self):
        self.msg()
        self.msg()
        self.assertEqual(self.js("window.__pk.cat"), 0, "a GET with no home on screen")
        n0 = self.nets()
        self.open_table()
        self.assertEqual(self.nets() - n0, 1, "one GET as the table first shows")
        self.back()
        self.open_table()
        self.msg()
        self.assertEqual(self.nets() - n0, 1, "no second GET for the same revision")
        # another revision while the table is closed: none until it opens again
        self.back()
        self.js("window.__fake = 'aaaaaaaaaaaa'; window.__pk.catEdit = ((f) => (a) => { a = f(a); a.rev = window.__fake; return a; })(window.__pk.catEdit)")
        self.edit("(p) => { p.board.picks.catalog_rev = window.__fake; return p; }",
                  "JSON.parse(window.__last).board.picks.catalog_rev === 'aaaaaaaaaaaa'", "another revision")
        self.msg()
        self.assertEqual(self.nets() - n0, 1, "a GET while no home is on screen")
        self.open_table()
        self.assertEqual(self.nets() - n0, 2, "one GET when the table next opens")
        # another revision while it is on screen: at once
        self.js("window.__fake = 'bbbbbbbbbbbb'")
        self.msg()
        self.until("window.__pk.cat === 3", "a GET at once")
        self.assertEqual(self.nets() - n0, 3)
        # a failure: no GET by itself after it, one on Try again
        self.js("window.__pk.fail = {status: 503, body: {ok: false, error: 'the catalog is not built yet'}}; window.__fake = 'cccccccccccc'")
        self.msg()
        self.until("!!document.querySelector('#layer .vfail')", "the failure")
        for _ in range(3):
            self.msg()
        self.assertEqual(self.js("window.__pk.cat"), 4, "a GET after a failure before Try again")
        self.js("window.__pk.fail = null")
        self.click_words("#layer", "button", "Try again")
        self.until("window.__pk.cat === 5 && !!document.querySelector('#layer .otab__rows .orow')", "Try again's GET")

    def test_a_catalog_of_another_revision_is_fetched_once_per_revision(self):
        # the service names a revision its answer never carries (T533): before, each answer's draw fetched
        # again, back to back, with no message, for as long as the table stayed open
        self.js("window.__pk.catEdit = ((f) => (a) => { a = f(a); a.rev = 'never-named'; return a; })(window.__pk.catEdit)")
        self.page.click("#view-host .act__tools .pbtn--sm")
        self.assertTrue(self.page.wait("!document.getElementById('layer').hidden && !!document.querySelector('#layer .otab__rows .orow')", 10),
                        "the rows of the catalog held (%s GETs)" % self.js("window.__pk.cat"))
        time.sleep(1.5)
        self.assertEqual(self.js("window.__pk.cat"), 1, "one GET for the revision the message names")
        self.msg()
        self.msg()
        self.assertEqual(self.js("window.__pk.cat"), 1, "messages of the same revision: none")
        # a message of another revision: one GET more, and again no more
        self.edit("(p) => { p.board.picks.catalog_rev = 'dddddddddddd'; return p; }",
                  "JSON.parse(window.__last).board.picks.catalog_rev === 'dddddddddddd'", "another revision")
        time.sleep(1.5)
        self.assertEqual(self.js("window.__pk.cat"), 2, "one GET for the next revision")
        self.assertTrue(self.read()["rows"], "the rows stay drawn")

    # --- NP-R42: loading and error, in each home and in the chooser
    def assert_state(self, what, loading):
        r = self.read()
        if loading:
            self.assertEqual(r["state"], "Loading the ore table…", "%s: %s" % (what, r))
        else:
            self.assertTrue(self.js("!!document.querySelector('%s .vfail')" % ("#layer" if r["layer"] else "#view-host")), "%s: %s" % (what, r))
            self.assertIn("the catalog is not built yet", r["state"] or "", "%s: %s" % (what, r))
        self.assertEqual((r["filters"], r["count"], r["heads"], r["send"], r["rows"]), (0, None, [], None, []), "%s: %s" % (what, r))
        self.assertEqual(r["back"], r["layer"], "%s: Back only in a layer: %s" % (what, r))

    def test_loading_and_a_failure_show_the_frame_and_one_line(self):
        self.js("window.__pk.hold = true")
        self.page.click("#view-host .act__tools .pbtn--sm")
        self.until("!document.getElementById('layer').hidden", "the layer")
        self.assert_state("the layer, loading", True)
        self.js("window.__pk.hold = false; window.__pk.release()")
        self.until("!!document.querySelector('#layer .otab__rows .orow')", "the rows")
        # the chooser, while a new revision loads and then fails
        time.sleep(SETTLE)
        self.click_words("#layer", "button", "Pick a place")
        self.until("!!document.querySelector('#layer .places .spot')", "the chooser")
        self.js("window.__pk.hold = true; window.__pk.catEdit = ((f) => (a) => { a = f(a); a.rev = 'dddddddddddd'; return a; })(window.__pk.catEdit)")
        self.edit("(p) => { p.board.picks.catalog_rev = 'dddddddddddd'; return p; }", "!!document.querySelector('#layer .otab__state')", "the chooser loading")
        self.assert_state("the chooser, loading", True)
        self.assertEqual(self.js("document.querySelectorAll('#layer .seg__n, #layer .spot').length"), 0, "no system count while loading")
        self.js("window.__pk.fail = {status: 503, body: {ok: false, error: 'the catalog is not built yet'}}; window.__pk.release()")
        self.until("!!document.querySelector('#layer .vfail')", "the chooser's failure")
        self.assert_state("the chooser, failed", False)
        n = self.js("window.__pk.cat")
        self.js("window.__pk.fail = null; window.__pk.hold = false")
        self.click_words("#layer", "button", "Try again")
        self.until("window.__pk.cat === %d && !!document.querySelector('#layer .places .spot')" % (n + 1), "the chooser again")
        # the table in Mining's place (a fresh page load: no catalog held), held back and then failing
        self.page.call("Page.reload")
        self.assertTrue(self.page.wait("!!window.__pk && !!document.getElementById('view-host')", 20))
        self.js("window.__pk.hold = true")
        self.edit("(p) => { p.board.picks.showing = null; return p; }", "!!document.querySelector('#view-host .otab__state')", "the home in Mining's place")
        self.assert_state("Mining's place, loading", True)
        self.js("window.__pk.fail = {status: 503, body: {ok: false, error: 'the catalog is not built yet'}}; window.__pk.release()")
        self.until("!!document.querySelector('#view-host .vfail')", "its failure")
        self.assert_state("Mining's place, failed", False)

    # --- NP-R17: nothing picked, no plan, no place: the table in Mining's place, never an empty block
    def test_mining_with_nothing_to_show_draws_the_table(self):
        scene = Scene("run_a.log", until="2026-11-26T23:20:00.000Z", plan=PICK_NO_PLAN, terminal=True, stream=True,
                      settings={"keepalive_seconds": 2}).start()
        page = None
        try:
            page = self.edge.new_page(scene.url, before=(GUARD, EDIT, PICKER_HOOK))
            self.assertTrue(page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20))
            scene.stream.seat(speed=201.0, power=_power_all())
            page.call("Page.bringToFront")
            a = page.js("window.scdash.post('/api/view', {view: 'mining'})")
            self.assertTrue(a and a.get("ok"), a)
            self.assertTrue(page.wait("document.getElementById('view-host').className.includes('v--mining')"
                                      " && !!document.querySelector('#view-host .otab .otab__rows .orow')", 20),
                            page.js("document.getElementById('view-host').textContent.slice(0, 300)"))
            r = page.js(PICKER_READ)
            self.assertFalse(r["layer"])
            self.assertEqual(len(r["rows"]), 39, r)
            self.assertFalse(r["back"], "no Back in Mining's place")
            self.assertIn("Place not known", r["place"], r)
            self.assertNotIn("No ores to show", page.js("document.getElementById('view-host').textContent"))
            self.assertEqual(page.js("JSON.parse(window.__last).board.picks.showing"), None, "the service's own state")
            self.assertEqual(page.js(SMALL_TYPE), [])
        finally:
            if page is not None:
                page.close()
            scene.stop()
            self.page.call("Page.bringToFront")

    # --- NP-R18, R49: the draft
    def test_the_draft_is_page_state_until_one_send(self):
        self.open_table()
        r = self.read()
        self.assertEqual((r["send"]["words"], r["send"]["off"]), ("Show ores", True), "nothing ticked: %s" % r)
        self.assertIn("Tick up to six ores", r["first"] or "", r)
        self.posts(clear=True)
        a, b = r["rows"][0], r["rows"][2]
        self.tick(a)
        self.tick(b)
        self.click_words('#layer .orow[data-id="%s"]' % a, ".seg__b", "600")
        r = self.read()
        self.assertEqual(r["ticked"], [a, b] if r["rows"].index(a) < r["rows"].index(b) else [b, a], r)
        self.assertEqual(r["count"], "2 of 6 picked", r)
        self.assertEqual(r["send"]["words"], "Show 2 ores", r)
        self.assertIsNone(r["first"], "the first-time line goes once a row is ticked")
        self.assertEqual(self.posts(), [], "a tick or a quality sends nothing")
        # the request's answer alone changes nothing: the message carrying it does
        self.js("window.__frozen = window.__last")
        self.page.click("#layer .otab__send")
        self.until("window.__pk.posts.length === 1", "one request")
        self.page.click("#layer .otab__send")                      # a second click in the busy span
        time.sleep(1.0)
        self.assertEqual(self.posts(), [{"path": "/api/picks/ores", "body": {"ores": [{"ore": a, "min_quality": 600}, {"ore": b, "min_quality": None}]}}])
        r = self.read()
        self.assertTrue(r["layer"] and r["ticked"] == [a, b], "the answer alone closed nothing: %s" % r)
        self.assertEqual(r["send"]["words"], "Showing 2 ores…", r)
        self.js("window.__frozen = null")
        self.msg()
        self.until("document.getElementById('layer').hidden && Array.from(document.querySelectorAll('#view-host .ores__cards .ore__name'))"
                   ".map((n) => n.textContent).join('|') === %s" % json.dumps(a + "|" + b), "the cards")
        # the draft starts from the message's picks; a picked row shows LOWEST with the payload's steps
        self.open_table()
        r = self.read()
        self.assertEqual(r["ticked"], [a, b], r)
        q = self.js("Array.from(document.querySelectorAll('#layer .orow[data-id=\"%s\"] .orow__q .seg__b')).map((l) => [l.textContent, l.querySelector('input').checked])" % a)
        self.assertEqual([w for w, _ in q], ["Any"] + [str(s) for s in self.picks_of()["quality_steps"]])
        self.assertEqual([w for w, c in q if c], ["600"])

    def test_a_seventh_tick_is_refused_in_place(self):
        self.post_ores(PICKER_SIX)
        self.open_table()
        self.posts(clear=True)
        other = [x for x in self.read()["rows"] if x not in PICKER_SIX][0]
        self.tick(other)
        r = self.read()
        self.assertEqual((r["refused"], r["count"]), ([other], "6 of 6 picked"), r)
        self.assertEqual(sorted(r["ticked"]), sorted(PICKER_SIX), "the draft still has six")
        self.assertEqual(r["refuse"], "Six at most: untick one to pick %s." % other, r)
        warn = self.js("getComputedStyle(document.querySelector('#layer .tick--refused')).borderTopColor")
        self.assertEqual(self.js("getComputedStyle(document.querySelector('#layer .otab__count')).color"), warn)
        self.assertEqual(self.posts(), [])
        self.tick(PICKER_SIX[0])                                       # the draft changes: the mark goes
        r = self.read()
        self.assertEqual((r["refused"], r["refuse"], r["count"]), ([], None, "5 of 6 picked"), r)
        self.assertNotEqual(self.js("getComputedStyle(document.querySelector('#layer .otab__count')).color"), warn)

    def post_ores(self, names, q=600):
        a = self.js("window.scdash.post('/api/picks/ores', %s)" % json.dumps({"ores": [{"ore": n, "min_quality": q if i == 0 else None} for i, n in enumerate(names)]}))
        self.assertTrue(a and a.get("ok"), a)
        self.msg()
        self.until("JSON.parse(window.__last).board.picks.ores.length === %d" % len(names), "the picks")

    def test_a_refusal_keeps_the_draft_and_back_drops_it(self):
        self.open_table()
        rows = self.read()["rows"]
        self.tick(rows[0])
        self.tick(rows[1])
        # the service refuses the list (a page hook sends the first ore twice): the toast, the draft kept
        self.js("window.__pk.reqEdit = (u, b) => { b.ores.push(b.ores[0]); return b; }")
        self.page.click("#layer .otab__send")
        self.until("!document.getElementById('toast').hidden", "the toast")
        self.assertTrue(self.js("document.getElementById('toast').textContent").startswith("Not taken: "))
        time.sleep(SETTLE)
        r = self.read()
        self.assertTrue(r["layer"] and r["ticked"] == rows[:2] and r["count"] == "2 of 6 picked", r)
        # the send's words were set by hand at the click, and the top's key still matches after the
        # refusal, so nothing redraws them: they are set back (T533, as ctSend's after B1)
        self.assertEqual((r["send"]["words"], r["send"]["off"]), ("Show 2 ores", False), r)
        self.assertEqual(self.picks_of()["ores"], [], "nothing changed on the service")
        self.js("window.__pk.reqEdit = null")
        # the filters and a sort, then Back: the draft goes, the filters and the sort stay
        self.click_words("#layer .otab__bar", ".seg__b", "Ship")
        self.click_words("#layer .otab__cols", "button.colh", "Ore")
        time.sleep(SETTLE)
        self.back()
        self.assertTrue(self.js("document.getElementById('layer').hidden"))
        self.open_table()
        r = self.read()
        self.assertEqual(r["ticked"], [], "Back dropped the draft")
        self.assertEqual(r["filterOn"], ["All", "Ship"], r)
        self.assertEqual(r["sorted"], [["Ore", "ascending"]], r)
        # gone after a reload
        self.page.call("Page.reload")
        self.assertTrue(self.page.wait("!!window.__pk && !!document.querySelector('#view-host .act__tools .pbtn--sm')", 20))
        self.js("window.__pk.catEdit = %s" % PICKER_SELL)
        self.open_table()
        r = self.read()
        self.assertEqual((r["filterOn"], r["sorted"]), (["All", "All"], [["Here", "descending"]]), r)

    def test_a_draft_survives_messages_and_a_change_of_view_under_the_layer(self):
        self.posts(clear=True)
        self.open_table()
        rows = self.read()["rows"]
        self.tick(rows[1])
        self.tick(rows[3])
        self.js("(() => { const b = document.querySelector('#layer .otab__rows'); b.scrollTop = 150; window.__row = b.querySelector('.orow'); })()")
        for _ in range(10):
            self.msg()
        self.a_view("now")
        self.msg()
        r = self.read()
        self.assertTrue(r["layer"], "the layer stays over the new view")
        self.assertEqual((r["ticked"], r["count"]), ([rows[1], rows[3]], "2 of 6 picked"), r)
        self.assertEqual(r["scroll"], 150, "the scroll is not reset")
        self.assertTrue(self.js("window.__row === document.querySelector('#layer .otab__rows .orow')"), "the rows were rebuilt")
        self.assertEqual(self.posts(), [{"path": "/api/view", "body": {"view": "now"}}], "the layer sent nothing; the test's own hand pick only")

    def a_view(self, name):
        a = self.js("window.scdash.post('/api/view', %s)" % json.dumps({"view": name}))
        self.assertTrue(a and a.get("ok"), a)
        self.until("document.getElementById('view-host').classList.contains('v--%s') && JSON.parse(window.__last).board.view.name === %s"
                   % (name, json.dumps(name)), "the %s view" % name)

    def test_an_untouched_draft_follows_the_picks(self):
        """Seen in the captures (T392-A): the table in Mining's place started an empty draft; picks made
        elsewhere then turned Mining to the cards, and the layer opened on that stale empty draft ("0 of 6
        picked" with two picked). A draft the user has not changed is the message's picks."""
        self.edit("(p) => { p.board.picks.showing = null; return p; }", "!!document.querySelector('#view-host .otab__rows .orow')", "in place")
        self.assertEqual(self.read()["ticked"], [])
        self.js("window.__more = null")
        self.post_ores(["Laranite", "Titanium"])
        self.until("!!document.querySelector('#view-host .ores__cards .ore')", "the cards")
        self.open_table()
        r = self.read()
        self.assertEqual((sorted(r["ticked"]), r["count"]), (["Laranite", "Titanium"], "2 of 6 picked"), r)
        # on screen and untouched, it follows a change made elsewhere; touched, it stays the user's
        self.post_ores(["Laranite"])
        self.until("document.querySelector('#layer .otab__count').textContent === '1 of 6 picked'", "followed")
        self.tick("Titanium")
        self.post_ores(["Beryl"])
        time.sleep(0.5)
        self.assertEqual(sorted(self.read()["ticked"]), ["Laranite", "Titanium"], "a touched draft survives the message")

    # --- review P4b (READY AFTER FIXES): each with a test seen to fail first
    def checked_system(self):
        return self.js("(Array.from(document.querySelectorAll('#layer .places__bar .seg__b')).find((b) => b.querySelector('input').checked) || {}).textContent || null")

    def test_the_chooser_opens_on_the_place_s_system_each_time(self):
        self.open_table()
        self.click_words("#layer", "button", "Pick a place")
        self.until("!!document.querySelector('#layer .places .spot')", "the chooser")
        self.assertEqual(self.checked_system(), "Stanton36")
        self.click_words("#layer .places__bar", ".seg__b", "Pyro38")
        self.assertEqual(self.checked_system(), "Pyro38")
        self.back()                                       # chose a system, picked nothing
        self.click_words("#layer", "button", "Pick a place")
        self.until("!!document.querySelector('#layer .places .spot')", "the chooser again")
        self.assertEqual(self.checked_system(), "Stanton36", "opens on ARC L4's system, not the last one chosen")

    def test_a_tick_on_rows_just_redrawn_is_not_taken(self):
        """A tick redraws the rows: a second click at the same point within MOVED_MS is not taken
        (notTaken(), PLAN §7 items 7 and 13); once they held still it is. One ore is picked first, so no
        first-time line goes with the first tick and the tick stays under the pointer (checked)."""
        self.post_ores(["Laranite"])
        self.open_table()
        rows = self.read()["rows"]
        k = [i for i, x in enumerate(rows) if x != "Laranite"][1]
        sel = '#layer .otab__rows > .orow:nth-child(%d) .tick' % (k + 1)
        x, y = self.page.center(sel)

        def at():
            for kind in ("mouseMoved", "mousePressed", "mouseReleased"):
                self.page.call("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "button": "left",
                                                            "buttons": 1 if kind == "mousePressed" else 0, "clickCount": 1})
        at()
        at()                                              # at once, at the same point: the rows were just redrawn
        time.sleep(SETTLE)
        self.assertEqual(self.page.center(sel), [x, y], "the tick moved: the test proves nothing")
        self.assertEqual(sorted(self.read()["ticked"]), sorted(["Laranite", rows[k]]), "the second click on rows just redrawn was taken")
        at()                                              # once they held still: taken
        time.sleep(0.2)
        self.assertEqual(self.read()["ticked"], ["Laranite"], "the same click once the rows held still")

    def test_an_unchanged_list_sent_again_closes_only_on_a_message(self):
        self.post_ores(["Laranite"])
        self.open_table()
        self.posts(clear=True)
        self.js("window.__pk.hush = true")
        self.page.click("#layer .otab__send")
        self.until("window.__pk.posts.length === 1", "the request")
        time.sleep(1.0)
        self.assertEqual(self.posts(), [{"path": "/api/picks/ores", "body": {"ores": [{"ore": "Laranite", "min_quality": 600}]}}])
        self.assertTrue(self.read()["layer"], "closed on the request's answer alone")
        self.js("window.__pk.hush = false")
        self.msg()
        self.until("document.getElementById('layer').hidden", "closed by the message")

    def test_use_in_the_chooser_closes_it_once_the_message_carries_the_pick(self):
        self.edit("(p) => { p.board.picks.place = null; p.board.picks.last_seen = {spot: 'lyria', text: 'Last seen: Lyria, Nov 30, 7:56 AM'}; return p; }",
                  "JSON.parse(window.__last).board.picks.place === null", "a last-seen place")
        self.open_table()
        self.click_words("#layer", "button", "Pick a place")
        self.until("!!document.querySelector('#layer .places .suggest')", "the chooser with the suggestion")
        time.sleep(SETTLE)
        self.js("window.__pk.hush = true")
        self.click_words("#layer .suggest", "button", "Use")
        self.until("window.__pk.posts.some((p) => p.path === '/api/picks/place')", "Use's request")
        time.sleep(0.6)
        self.assertTrue(self.read()["places"], "closed on the answer alone")
        self.js("window.__more = null; window.__pk.hush = false")
        self.msg()
        self.until("!document.querySelector('#layer .places') && !!document.querySelector('#layer .otab__rows .orow')", "back to the table")
        self.assertIn("Lyria", self.read()["place"])

    def test_nyx_i_opens_its_towns_by_the_maps_names(self):
        """T1081: the planet's button opens a second level: its regions, their towns by the name the star map shows, a search
        over the towns and every site; a click picks the town with the planet."""
        towns = r"""Array.from(document.querySelectorAll('#layer .gtowns .spot')).map((b) => [b.querySelector('.spot__n b').textContent,
                    b.querySelector('.spot__t').textContent, b.classList.contains('spot--unnamed')])"""
        self.open_table()
        self.click_words("#layer", "button", "Pick a place")
        self.until("!!document.querySelector('#layer .places .seg')", "the chooser")
        self.js("Array.from(document.querySelectorAll('#layer .seg__b')).find((b) => b.textContent.startsWith('Nyx')).click()")
        time.sleep(SETTLE)
        self.click_words("#layer .pgroups", ".spot b", "Nyx I")
        self.until("!!document.querySelector('#layer .gtowns')", "its towns")
        self.assertEqual(self.posts(), [], "opening it picks nothing")
        self.assertEqual(self.js("document.querySelectorAll('#layer .seg--wrap .seg__b').length"), 8)
        self.js("Array.from(document.querySelectorAll('#layer .seg--wrap .seg__b')).find((b) => b.textContent.startsWith('Planters Claim')).click()")
        rows = self.js(towns)
        self.assertEqual((len(rows), rows[0]), (14, ["Burchard's Main Site", "Liar's Ford", False]))
        self.assertEqual(rows[-1][1:], ["no name on the map", True])
        self.assertIn(["Moraine Lab of Fortitude-V?", "Bloody Crest", False], rows)
        find = "((q) => { const n = document.querySelector('#layer .find__in'); n.focus(); n.value = q; n.dispatchEvent(new Event('input')); })(%s)"
        for q, want in (("liar", ["Burchard's Main Site", "Liar's Ford, Planters Claim", False]),         # the town's name
                        ("burchard's main", ["Burchard's Main Site", "Liar's Ford, Planters Claim", False]),   # the map's
                        ("burchard's constr", ["Burchard's Construction Site", "Crystal Rock, Planters Claim", False])):   # any site
            self.js(find % json.dumps(q))
            self.assertEqual(self.js(towns), [want], q)
        self.js(find % json.dumps("a"))
        self.assertEqual(len(self.js(towns)), 24)
        self.assertRegex(self.js("document.querySelector('#layer .gtowns').firstChild.textContent"), r"^\+[0-9]+ more: type more of the name$")
        self.msg()                                         # a message that changes nothing leaves the field and its cursor
        time.sleep(0.4)
        self.assertEqual(self.js("[document.activeElement.className, document.activeElement.value]"), ["find__in", "a"])
        self.js(find % json.dumps("qqq"))
        self.assertIn("No town or site on Nyx I", self.js("document.querySelector('#layer .gtowns').textContent"))
        self.js(find % json.dumps("liar"))
        time.sleep(SETTLE)
        self.js("document.querySelector('#layer .gtowns .spot').click()")
        self.until("window.__pk.posts.some((p) => p.path === '/api/picks/place')", "the pick's request")
        self.assertEqual(self.posts(), [{"path": "/api/picks/place", "body": {"spot": "nyx-i", "town": "liar-s-ford"}}])
        self.msg()
        self.until("!document.querySelector('#layer .places')", "closed by the message that carries it")
        self.assertIn("Burchard's Main Site", self.read()["place"])
        self.assertIn("Liar's Ford, Nyx I", self.read()["place"])

    def test_nyx_i_s_towns_stand_whole_in_every_frame(self):
        """T1081: the planet's regions wrap inside the view (they ran past its edge and the page went sideways), every town's
        three lines stand whole in its button, and the region with the most towns needs no scrolling."""
        cut = """Array.from(document.querySelectorAll('#layer .gtowns .spot > *, #layer .spot--whole > *, #layer .places__foot'))
                 .filter((n) => n.scrollWidth > n.clientWidth).map((n) => n.textContent)"""
        self.open_table()
        self.click_words("#layer", "button", "Pick a place")
        self.until("!!document.querySelector('#layer .places .seg')", "the chooser")
        self.js("Array.from(document.querySelectorAll('#layer .seg__b')).find((b) => b.textContent.startsWith('Nyx')).click()")
        time.sleep(SETTLE)
        self.click_words("#layer .pgroups", ".spot b", "Nyx I")
        self.until("!!document.querySelector('#layer .gtowns')", "its towns")
        for w, h, term in FOUR_SHAPES:
            self.shape(w, h, term)
            for i in range(8):
                self.js("document.querySelectorAll('#layer .seg--wrap .seg__b')[%d].click()" % i)
                with self.subTest(shape=(w, h, term), region=i):
                    fit = self.js(PICKER_FIT)
                    self.assertEqual((fit["problems"], fit["rootScrolls"], fit["bodyScrolls"], fit["bodySide"], fit["pastView"]), ([], False, False, False, False))
                    self.assertEqual(self.js(cut), [])
                    self.assertEqual(self.js("new Set(Array.from(document.querySelectorAll('#layer .seg--wrap .seg__b')).map((n) => n.offsetLeft).filter((x, i, a) => i === 0 || x < a[i - 1])).size"), 1, "the rows of regions start at one edge")
                    self.assertEqual(self.js("[document.documentElement.scrollLeft, document.documentElement.scrollWidth - innerWidth]"), [0, 0])

    def test_a_sort_on_here_goes_with_the_place(self):
        self.open_table()
        self.click_words("#layer .otab__cols", "button.colh", "Likeliest")
        self.click_words("#layer .otab__cols", "button.colh", "Here")
        time.sleep(SETTLE)
        self.assertEqual(self.read()["sorted"], [["Here", "descending"]])
        self.edit("(p) => { p.board.picks.place = null; p.board.picks.last_seen = null; return p; }",
                  "JSON.parse(window.__last).board.picks.place === null", "no place")
        time.sleep(SETTLE)
        r = self.read()
        self.assertEqual(r["sorted"], [["Tier", "descending"]], r)
        self.assertEqual(r["rows"], picker_open(self.catalog["ores"], None))

    # --- NP-R38, R47: the opening order, the filters, the sort, the component
    def test_the_opening_order_with_a_place_and_without(self):
        ores = self.catalog["ores"]
        self.open_table()
        r = self.read()
        self.assertEqual(r["rows"], picker_open(ores, "arc-l4-field"), "ARC L4 from the log")
        self.assertEqual(r["sorted"], [["Here", "descending"]])
        self.assertIn("ARC L4", r["place"])
        self.back()
        # a place picked by hand (the design's own example, Lyria)
        self.post_place("lyria")
        self.open_table()
        r = self.read()
        self.assertEqual(r["rows"], picker_open(ores, "lyria"), "Lyria")
        self.assertEqual(r["rows"][:3], [x for x in picker_open(ores, "lyria") if (self.ore(x).get("at") or {}).get("lyria")][:3])
        self.back()
        # no place: Here cannot be chosen, its column is empty, the head marks Tier
        self.edit("(p) => { p.board.picks.place = null; p.board.picks.last_seen = null; return p; }",
                  "JSON.parse(window.__last).board.picks.place === null", "no place")
        self.open_table()
        r = self.read()
        self.assertEqual(r["rows"], picker_open(ores, None), "no place")
        self.assertEqual(r["sorted"], [["Tier", "descending"]])
        self.assertTrue(r["hereOff"] and r["hereFilterOff"], r)
        self.assertEqual(r["hereCells"], 0)
        self.assertIn("Place not known", r["place"])

    def ore(self, name):
        return [r for r in self.catalog["ores"] if r["ore"] == name][0]

    def post_place(self, spot):
        a = self.js("window.scdash.post('/api/picks/place', %s)" % json.dumps({"spot": spot}))
        self.assertTrue(a and a.get("ok"), a)
        self.msg()
        self.until("(JSON.parse(window.__last).board.picks.place || {}).spot === %s" % json.dumps(spot), "the place %s" % spot)

    def test_a_ticked_row_is_shown_under_every_filter(self):
        ores = self.catalog["ores"]
        here = {r["ore"] for r in ores if (r.get("at") or {}).get("arc-l4-field")}
        hand = [r["ore"] for r in ores if r.get("mode") == "Hand" and r["ore"] not in here][0]
        self.open_table()
        self.tick(hand)
        for f, keep in (("Here", lambda r: r["ore"] in here), ("Ship", lambda r: r.get("mode") == "Ship"),
                        ("ROC", lambda r: r.get("mode") == "ROC")):
            self.click_words("#layer .otab__bar", ".seg__b", f)
            time.sleep(SETTLE)
            rows = self.read()["rows"]
            self.assertIn(hand, rows, "%s hides the ticked row" % f)
            self.assertEqual(sorted(rows), sorted({r["ore"] for r in ores if keep(r)} | {hand}), f)
            if f == "Here":
                self.click_words("#layer .otab__bar .seg:first-child", ".seg__b", "All")
        self.assertEqual(self.read()["count"], "1 of 6 picked")

    def test_each_column_sorts_both_ways_with_empty_values_last(self):
        self.shape(1920, 1080, "off")                    # from a region of 1700 px every column is on line 1
        self.open_table()
        heads = self.read()["heads"]
        self.assertEqual(sorted(heads), sorted(PICKER_SORTS), heads)
        for head in heads:
            d = PICKER_SORTS[head][0]
            for n, want in ((1, d), (2, -d)):
                self.click_words("#layer .otab__cols", "button.colh", head)
                time.sleep(SETTLE)
                r = self.read()
                self.assertEqual(r["sorted"], [[head, "ascending" if want > 0 else "descending"]], (head, n))
                self.assertEqual(r["rows"], picker_sorted(self.catalog["ores"], head, want, "arc-l4-field"), "%s, click %d" % (head, n))

    def test_the_component_draws_from_a_column_list(self):
        got = self.js(r"""(() => {
          const spec = { columns: [
              { key: "a", head: "Alpha", dir: 1, from: 0, hcls: "", ccls: "x", sort: (r) => r.a, cell: (r) => r.a },
              { key: "b", head: "Beta", dir: -1, from: 0, hcls: "", ccls: "y", sort: (r) => r.b, cell: (r) => String(r.b) } ],
            id: (r) => r.a, name: (r) => r.a, can: (r) => r.b > 1, open: (rows) => rows.slice().reverse(), marked: () => "b" };
          const n = window.scdash.otab(spec, [{ a: "one", b: 1 }, { a: "two", b: 2 }, { a: "three", b: 3 }], {});
          return { heads: Array.from(n.querySelectorAll(".otab__cols .colh")).map((b) => [b.textContent, b.getAttribute("aria-sort")]),
                   rows: Array.from(n.querySelectorAll(".orow")).map((r) => [r.dataset.id, Array.from(r.querySelectorAll(".x, .y")).map((c) => c.textContent),
                                                                     r.querySelector(".tick input").disabled]) };
        })()""")
        self.assertEqual(got["heads"], [["Alpha", None], ["Beta", "descending"]])
        self.assertEqual(got["rows"], [["three", ["three", "3"], False], ["two", ["two", "2"], False], ["one", ["one", "1"], True]])

    # --- NP-R33: no crafts column with crafts null in every row; no price table: the line, the column kept
    def test_no_crafts_and_no_price_table(self):
        self.js("window.__pk.catEdit = (a) => { a.prices_from = null; for (const r of a.ores) { r.crafts = null; r.sell = null; } return a; }")
        for w, h, term in PICK_FRAMES:
            self.shape(w, h, term)
            self.open_table()
            r = self.read()
            self.assertNotIn("Crafts", r["heads"], (w, h))
            self.assertEqual(r["crafts"], 0)
            self.assertIn("Best price", r["heads"])
            self.assertEqual(r["why"], "Best price: no price table on this PC yet.")
            self.back()

    # --- NP-R20, R32: the place
    def test_a_place_is_picked_and_cleared_through_the_messages(self):
        self.open_table()
        self.click_words("#layer", "button", "Pick a place")
        self.until("!!document.querySelector('#layer .places .spot')", "the chooser")
        time.sleep(SETTLE)
        heads = self.js("Array.from(document.querySelectorAll('#layer .pgroup__h')).map((n) => n.textContent)")
        self.assertEqual(heads[-1], "Belts and bases")
        self.assertEqual(heads, [g["body"] or "Belts and bases" for g in self.catalog["places"][0]["groups"]], "the catalog's order")
        self.posts(clear=True)
        self.js("window.__frozen = window.__last")
        self.js("document.querySelectorAll('#layer .spot').forEach((b) => { if (b.querySelector('b').textContent === 'Lyria') b.dataset.t = 'lyria'; })")
        self.page.click("#layer .spot[data-t=lyria]")
        self.until("window.__pk.posts.length === 1", "the request")
        time.sleep(1.0)
        self.assertEqual(self.posts(), [{"path": "/api/picks/place", "body": {"spot": "lyria"}}])
        self.assertEqual(self.js("Array.from(document.querySelectorAll('#layer .spot')).find((b) => b.querySelector('b').textContent === 'Lyria').getAttribute('aria-pressed')"), "false",
                         "not shown as picked on the answer alone")
        self.js("window.__frozen = null")
        self.msg()
        self.until("!document.querySelector('#layer .places') && !!document.querySelector('#layer .otab')", "back to the table")
        r = self.read()
        self.assertIn("Lyria", r["place"])
        self.assertIn("picked by hand", r["place"])
        self.posts(clear=True)
        self.click_words("#layer .otab__top", "button", "Clear")
        self.until("window.__pk.posts.length === 1", "the clear")
        self.assertEqual(self.posts(), [{"path": "/api/picks/place", "body": {"spot": None}}])
        self.msg()
        self.until("document.querySelector('#layer .otab__place').textContent.includes('from the log')", "the log's place again")
        # a 503 from the service is said in the toast, and nothing changes
        self.click_words("#layer", "button", "Pick a place")
        self.until("!!document.querySelector('#layer .places .spot')", "the chooser")
        time.sleep(SETTLE)
        self.js("window.__pk.reqFail = {status: 503, body: {ok: false, error: 'still reading the log'}}")
        self.js("document.querySelectorAll('#layer .spot').forEach((b) => { if (b.querySelector('b').textContent === 'Lyria') b.dataset.t = 'lyria2'; })")
        self.page.click("#layer .spot[data-t=lyria2]")
        self.until("!document.getElementById('toast').hidden", "the toast")
        self.assertIn("busy reading the game log", self.js("document.getElementById('toast').textContent"))
        self.assertEqual(self.picks_of()["place"]["from"], "log")

    def test_the_suggestion_only_while_no_place_is_known(self):
        self.open_table()
        self.assertIsNone(self.read()["suggest"], "a place is known")
        self.back()
        self.edit("(p) => { p.board.picks.place = null; p.board.picks.last_seen = {spot: 'lyria', text: 'Last seen: Lyria, Nov 30, 7:56 AM'}; return p; }",
                  "JSON.parse(window.__last).board.picks.place === null", "a last-seen place")
        self.open_table()
        self.assertEqual(self.read()["suggest"].replace("Use", "").strip(), "Last seen: Lyria, Nov 30, 7:56 AM")
        self.posts(clear=True)
        self.click_words("#layer .suggest", "button", "Use")
        self.until("window.__pk.posts.length === 1", "Use")
        self.assertEqual(self.posts(), [{"path": "/api/picks/place", "body": {"spot": "lyria"}}])
        self.js("window.__more = null")
        self.msg()
        self.until("(JSON.parse(window.__last).board.picks.place || {}).from === 'pick'", "the pick")
        self.assertIsNone(self.read()["suggest"])
        self.edit("(p) => { p.board.picks.place = null; p.board.picks.last_seen = null; return p; }",
                  "JSON.parse(window.__last).board.picks.place === null", "no place and none last seen")
        self.assertIsNone(self.read()["suggest"])

    def test_the_chooser_draws_the_catalog_s_order_and_sorts_nothing(self):
        spot = lambda k, n: {"spot": k, "name": n, "kind": "field", "ores": "Iron"}
        self.js("window.__pk.catEdit = (a) => { a.places = %s; return a; }" % json.dumps([
            {"system": "Zulu", "groups": [{"body": "Yankee", "spots": [spot("y2", "Yb"), spot("y1", "Ya")]},
                                          {"body": "Alpha", "spots": [spot("a1", "Aa")]},
                                          {"body": "Mike", "spots": [spot("m1", "Ma")]},
                                          {"body": None, "spots": [spot("n1", "Na"), spot("n0", "Nb")]}]},
            {"system": "Bravo", "groups": [{"body": None, "spots": [spot("b1", "Ba")]}]}]))
        self.open_table()
        self.click_words("#layer", "button", "Pick a place")
        self.until("!!document.querySelector('#layer .places .spot')", "the chooser")
        got = self.js("({sys: Array.from(document.querySelectorAll('#layer .places__bar .seg__b')).map((b) => b.textContent),"
                      " heads: Array.from(document.querySelectorAll('#layer .pgroup__h')).map((n) => n.textContent),"
                      " spots: Array.from(document.querySelectorAll('#layer .spot b')).map((n) => n.textContent)})")
        self.assertEqual(got, {"sys": ["Zulu6", "Bravo1"], "heads": ["Yankee", "Alpha", "Mike", "Belts and bases"],
                               "spots": ["Yb", "Ya", "Aa", "Ma", "Na", "Nb"]})

    # --- S5: the desk panel's Picked part
    PANEL_READ = r"""
(() => {
  const p = document.getElementById("panel-picked"), drawn = (n) => !!n && n.getClientRects().length > 0;
  const pr = document.getElementById("panel").getBoundingClientRect();
  const dds = Array.from(p.querySelectorAll(".ppick__grp dd"));
  return { shown: drawn(p), groups: Array.from(p.querySelectorAll(".ppick__grp")).map((g) => [g.querySelector("dt").textContent, g.querySelector("dd").textContent]),
           bold: (p.querySelector(".ppick__grp:nth-child(2) dd b") || {}).textContent || null,
           buttons: Array.from(p.querySelectorAll(".ppick__do button")).filter(drawn).map((b) => [b.textContent.trim(), b.disabled]),
           busy: drawn(p.querySelector(".ppick__busy")) ? p.querySelector(".ppick__busy").textContent : null,
           inside: pr.left >= -0.5 && pr.top >= -0.5 && pr.right <= innerWidth + 0.5 && pr.bottom <= innerHeight + 0.5,
           // the panel is built to scroll (overflow: auto; T569 met it with the goods group, T590 with the blueprints group
           // at 1920x1080 with the terminal on): each group's line is scrolled into the panel's view before it is measured,
           // and the panel's scroll is put back after
           pscroll: getComputedStyle(document.getElementById("panel")).overflowY,
           past: (() => {
             const pn = document.getElementById("panel"), top0 = pn.scrollTop;
             const n = dds.filter((d) => {
               d.scrollIntoView({ block: "nearest" });
               const pb = pn.getBoundingClientRect(), b = d.getBoundingClientRect(), q = d.closest(".ppick__list").getBoundingClientRect();
               return b.right > q.right + 0.5 || b.left < q.left - 0.5 || b.bottom > pb.bottom + 0.5 || b.top < pb.top - 0.5; }).length;
             pn.scrollTop = top0;
             return n; })() };
})()
"""

    def test_the_desk_panel_s_picked_part(self):
        # nothing picked, the place from the log
        self.panel()
        r = self.js(self.PANEL_READ)
        self.assertEqual(r["groups"], [["Ores", "Nothing picked"], ["Place", "ARC L4 · from the log"], ["Contracts", "Nothing pickedContract table"],
                                       ["Goods", "Nothing pickedGoods table"], SHOPS_GROUP, ["Blueprints", "Nothing pickedBlueprint table"]], r)
        # CG2 part B2: the goods group, empty: its line and its door; AC3 part T: the blueprints group after it, the same
        self.assertEqual(r["buttons"], [["Pick ores", False]], r)
        self.assertTrue(r["inside"])
        self.panel(False)
        # two ores and a place picked
        self.post_ores(["Laranite", "Titanium"])
        self.post_place("lyria")
        text = self.picks_of()["place"]["text"]
        self.panel()
        r = self.js(self.PANEL_READ)
        self.assertEqual(r["groups"], [["Ores", "Laranite 600+, Titanium"], ["Place", "Lyria · " + text], ["Contracts", "Nothing pickedContract table"],
                                       ["Goods", "Nothing pickedGoods table"], SHOPS_GROUP, ["Blueprints", "Nothing pickedBlueprint table"]], r)
        self.assertEqual(r["bold"], "Lyria")
        self.assertEqual([b for b, _ in r["buttons"]], ["Ore table", "Clear"], r)
        # "Ore table" opens the layer and closes the panel
        self.click_words("#panel-picked", "button", "Ore table")
        self.until("document.getElementById('panel').hidden && !document.getElementById('layer').hidden", "the layer from the panel")
        time.sleep(SETTLE)
        self.back()
        # six ores with the longest place, in every frame: inside the frame, nothing past its box
        self.post_ores(PICKER_SIX)
        self.post_place(LONGEST_SPOT)
        for w, h, term in PICK_FRAMES:
            self.shape(w, h, term)
            self.panel()
            r = self.js(self.PANEL_READ)
            self.assertTrue(r["inside"] and r["past"] == 0, (w, h, term, r))
            self.assertIn(r["pscroll"], ("auto", "scroll"), "the panel scrolls what it cannot hold")
            self.assertEqual(self.js(SMALL_TYPE), [], (w, h, term))
            self.panel(False)
        self.shape(1080, 1920, "on")
        # "Clear": the ores and then the place (a pick stands), in one busy span, "Clearing…" meanwhile
        self.panel()
        self.posts(clear=True)
        self.js("window.__frozen = window.__last")
        self.click_words("#panel-picked", "button", "Clear")
        self.until("window.__pk.posts.length === 2", "two requests")
        r = self.js(self.PANEL_READ)
        self.assertEqual(r["busy"], "Clearing…", r)
        self.assertEqual(self.posts(), [{"path": "/api/picks/ores", "body": {"ores": []}}, {"path": "/api/picks/place", "body": {"spot": None}}])
        self.js("window.__frozen = null")
        self.msg()
        self.until("JSON.parse(window.__last).board.picks.ores.length === 0 && JSON.parse(window.__last).board.picks.place.from === 'log'", "cleared")
        self.until("document.getElementById('panel-picked').textContent.includes('Nothing picked')", "the part redrawn")
        self.assertIsNone(self.js(self.PANEL_READ)["busy"])
        self.panel(False)
        # the place from the log: only the ores are sent; a refusal of the first sends no second
        self.post_ores(["Laranite"])
        self.panel()
        self.posts(clear=True)
        self.click_words("#panel-picked", "button", "Clear")
        self.until("window.__pk.posts.length === 1", "one request")
        time.sleep(1.0)
        self.assertEqual(self.posts(), [{"path": "/api/picks/ores", "body": {"ores": []}}])
        self.panel(False)
        self.post_ores(["Laranite"])
        self.post_place("lyria")
        self.panel()
        self.posts(clear=True)
        self.js("window.__pk.reqFail = {status: 400, body: {ok: false, error: 'refused here'}}")
        self.click_words("#panel-picked", "button", "Clear")
        self.until("!document.getElementById('toast').hidden", "the toast")
        time.sleep(1.0)
        self.assertEqual(len(self.posts()), 1, "a refusal of the first sends no second")
        self.assertEqual(self.picks_of()["place"]["from"], "pick")

    def test_ore_table_from_the_panel_on_mining_with_the_table_in_place_only_closes_the_panel(self):
        self.edit("(p) => { p.board.picks.showing = null; return p; }", "!!document.querySelector('#view-host .otab__rows .orow')", "the home in place")
        self.panel()
        self.click_words("#panel-picked", "button", "Pick ores")
        self.until("document.getElementById('panel').hidden", "the panel closed")
        time.sleep(0.3)
        self.assertTrue(self.js("document.getElementById('layer').hidden"), "one table on screen at a time")

    # --- older service: no picks block
    def test_an_older_service_has_no_ores_button_and_no_picked_part(self):
        self.edit("(p) => { delete p.board.picks; return p; }", "!document.querySelector('#view-host .act__tools .pbtn--sm')", "no picks block")
        self.assertTrue(self.js("!!document.querySelector('#view-host .ores__cards .ore')"), "Mining as before")
        self.panel()
        self.assertFalse(self.js("document.getElementById('panel-picked').getClientRects().length > 0"))
        self.panel(False)

    # --- NP-R21, R39: the four frames, governing and tightest; the rows in sight as the table opens
    def fit_ok(self, what, chooser=False, landscape_tight=False):
        f = self.js(PICKER_FIT)
        self.assertEqual(self.js(SMALL_TYPE), [], what)
        self.assertEqual(f["problems"], [], what)
        self.assertFalse(f["viewScrolls"] or f["rootScrolls"] or f["rowsSide"] or f["bodySide"] or f["pastView"], "%s: %s" % (what, f))
        if chooser and not landscape_tight:
            self.assertFalse(f["bodyScrolls"], "%s: the chooser's body scrolls" % what)
        return f

    def region_to(self, w, h, term, want):
        """The window `w` wide and as tall as gives a view region `want` px high (the feed's lines follow
        the window, so a window 86 px taller is not always a region 86 px taller); its region."""
        self.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
        for _ in range(6):
            self.page.size(w, h)
            time.sleep(0.35)
            got = self.js(PICKER_FIT)["region"]
            if got[1] == want:
                return got
            h += want - got[1]
        return got

    def test_the_four_frames_governing_and_tightest(self):
        # (1) in Mining's place, the place from the log, nothing picked: Mining live in a seat, then picked
        # by hand (the hand-pick bar drawn: the tightest region), each in the frame's own window
        self.edit("(p) => { p.board.picks.showing = null; return p; }", "!!document.querySelector('#view-host .otab__rows .orow')", "in place")
        for bar in (False, True):
            if bar:
                self.a_view("mining")
                self.until("!document.getElementById('pickbar').hidden", "the bar")
            for (w, h, term) in PICK_FRAMES:
                self.page.size(w, h)
                self.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
                time.sleep(0.4)
                f = self.fit_ok("in place %dx%d %s bar=%s" % (w, h, term, bar))
                rw, rh = PICK_REGIONS[(w, h, term)]
                self.assertEqual(f["region"], [rw, rh - (PICK_BAR if bar else 0)], (w, h, term, bar))
                type(self).sight.setdefault(("place", "%dx%d %s" % (w, h, term)), [None, None])[bar] = f["whole"]
        self.js("window.__more = null")
        self.js("window.scdash.post('/api/view/live', {})")
        self.msg()
        # (2), (3) a layer over Now (picked by hand, the bar drawn) with two picked, then six picked and a
        # seventh refused, in Now's regions: the seat's from a window as much taller as it takes
        # like the design's screens: Lyria picked by hand, its two and its six picks, Quartz the seventh
        self.post_place("lyria")
        for case, names in (("two", ["Laranite", "Titanium"]), ("six", PICKER_SIX_DESIGN)):
            self.post_ores(names)
            self.a_view("now")
            for (w, h, term) in PICK_FRAMES:
                got = []
                for bar in (False, True):
                    rw, rh = NOW_REGIONS[(w, h, term)]
                    if bar:
                        self.page.size(w, h)
                        self.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
                        time.sleep(0.35)
                    else:
                        self.region_to(w, h + PICK_BAR, term, rh)
                    self.panel()
                    self.click_words("#panel-picked", "button", "Ore table")
                    self.until("!document.getElementById('layer').hidden && !!document.querySelector('#layer .otab__rows .orow')", "the layer")
                    time.sleep(SETTLE)
                    if case == "six":
                        self.tick("Quartz")
                        self.assertTrue(self.read()["refused"])
                        self.js("document.querySelector('#layer .otab__rows').scrollTop = 0")
                        time.sleep(0.2)
                    f = self.fit_ok("%s %dx%d %s bar=%s" % (case, w, h, term, bar))
                    self.assertEqual(f["region"], [rw, rh - (PICK_BAR if bar else 0)], (case, w, h, term, bar))
                    got.append(f["whole"])
                    # the chooser over Now in the same region: every system, Pyro (38) scrolls only in
                    # landscape's tightest region
                    if case == "two":
                        self.click_words("#layer", "button", "Pick a place")
                        self.until("!!document.querySelector('#layer .places .spot')", "the chooser")
                        for s in self.catalog["places"]:
                            self.click_words("#layer .places__bar", ".seg__b", "%s%d" % (s["system"], sum(len(g["spots"]) for g in s["groups"])))
                            time.sleep(0.3)
                            self.fit_ok("chooser %s %dx%d %s bar=%s" % (s["system"], w, h, term, bar), chooser=True,
                                        landscape_tight=bar and w > h)
                        self.back()
                    self.back()
                type(self).sight[(case, "%dx%d %s" % (w, h, term))] = got
            self.js("window.scdash.post('/api/view/live', {})")
        for key, got in self.sight.items():
            self.assertGreaterEqual(min(got), 3, "rows in sight %s: %s" % (key, got))


# ---------------------------------------------------------------- the leads (plan T390, stage W1)

# The corpus (plan T390 §4): the game's own place names, each in dashboard/reference/locations.json
# (the 46-character one two of them joined, as the game joins a pair), and the 76-character one,
# which may end cut and marked.
LEAD_NAMES = ("Levski", "Mission beacon", "Nyx Gateway (Stanton)", "Stanton Gateway (Pyro)", "Transit Point Glaciem Alpha",
              "People's Service Station Alpha", "Stanton-Pyro Jump Point Wreck Site", "Greycat Stanton IV Production Complex-A",
              "Stanton Gateway (Nyx) / Stanton Gateway (Pyro)")
LEAD_LONGEST = "Brio's Breaker Yard / Samson & Son's Salvage Center / Devlin Scrap & Salvage"
LEAD_TOKENS = ("4xl", "3xl", "2xl", "xl", "l", "m")       # app.js LEAD_TOKENS ("5xl" gone, "l" and "m" for a cell: stage W3)
LEAD_FLOOR = "2xl"                                         # a name's floor (app.js LEADS.name)
ROLE_FLOORS = {"name": "2xl", "sentence": "xl", "cell": "m"}   # each role's floor (app.js LEADS)
LEAD_MAX_LINES = {"1": 2, "2": 2}                          # a name's lines it may reach, by its built lines
# A name at its limit beside Travel's count-up (TY-R8): whole at its own size with "9:59:59" (painted 811.7 px in
# an 816.4 px line at 92 px), not with "10:00:00" (788.4 px), under the clock label LEAD_CLOCK_LABEL [seen, W3's
# probe; until W3 it was "Mission beacon" at 136 px, 809 px in the same line, T399's probe].
# With the service's label ("Since the target was set", 263 px here, 292 in P-off) the label sets the clock's
# width and a figure up to "100:00:05" (220 px, 264) moves nothing, so the test takes a label narrower than
# the figure: there the figure sets the width, and the tick's refit has something to do.
LEAD_AT_LIMIT = ("Nyx Gateway (Stanton)", (1920, 1080, "on"))
LEAD_CLOCK_LABEL = "Since"

# The page's EventSource with the last state message kept as it came, and the page's own handler, so a
# test draws a model of its own at once: `__feed.show(model, picked)` writes `model` over the view the
# message names (picked by hand or not, with the seat's readouts once `__feed.seat` holds them) in this
# message and every later one, then waits two frames, so the fit the region's resize asks for has run.
# A string "NOW+n" or "NOW-n" in the model is the page's clock plus or minus n ms, read when it is shown.
LEAD_FEED = r"""
(() => {
  const Real = window.EventSource;
  const g = window.__feed = { last: null, fn: null, edit: null, seat: null };
  const W = function (url) {
    const es = new Real(url);
    const add = es.addEventListener.bind(es);
    es.addEventListener = (type, fn, opt) => {
      if (type !== "state") return add(type, fn, opt);
      g.fn = fn;
      return add(type, (e) => { g.last = e.data; fn({ data: g.edit ? JSON.stringify(g.edit(JSON.parse(e.data))) : e.data }); }, opt);
    };
    return es;
  };
  W.CLOSED = Real.CLOSED; W.OPEN = Real.OPEN; W.CONNECTING = Real.CONNECTING;
  window.EventSource = W;
  g.frames = () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
  g.now = () => {
    const c = (g.last && JSON.parse(g.last).clock) || {};
    return typeof c.virtual === "number" ? c.virtual + (Date.now() - c.real) * (c.rate || 1) : Date.now();
  };
  g.show = async (model, picked) => {
    const now = g.now();
    const m = JSON.parse(JSON.stringify(model), (k, v) => typeof v === "string" && /^NOW[+-]\d+$/.test(v) ? now + Number(v.slice(3)) : v);
    g.edit = (p) => {
      if (p.board) {
        p.board.view = Object.assign({}, p.board.view, { name: m.view, picked: !!picked, auto: picked ? "now" : m.view });
        p.board.model = m;
        if (g.seat) p.board.readouts = g.seat;
      }
      return p;
    };
    if (g.last && g.fn) g.fn({ data: JSON.stringify(g.edit(JSON.parse(g.last))) });
    await g.frames();
  };
})();
"""

# The one measure of "whole" (plan T390 §5; the expression of app.js wholeLead(), whose boxes are also
# divided by the drawn scale, 1 here): on one line the painted width of the text, a Range over the
# lead's contents, against the lead's own box; under a clamp, less than half a line hidden.
LEAD_WHOLE = r"""((n) => {
  if (n.dataset.lines === "1") {
    const r = document.createRange(); r.selectNodeContents(n);
    return r.getBoundingClientRect().width <= n.getBoundingClientRect().width;
  }
  const cs = getComputedStyle(n), lh = parseFloat(cs.lineHeight) || parseFloat(cs.fontSize) * 1.2;
  return n.scrollHeight - n.clientHeight < lh / 2;
})"""

# Every lead in the view: its size, its stylesheet size (read with the inline size cleared for a moment),
# the scale's tokens in its own scope, its lines, its marks, whether it is whole by the one measure and
# whether every rectangle of its painted text lies across its box; and whether the view overflows.
LEAD_READ = r"""
(() => {
  const whole = WHOLE;
  const v = document.getElementById("view");
  return { over: v.classList.contains("is-over"), overflow: v.scrollHeight > v.clientHeight + 1 || v.scrollWidth > v.clientWidth + 1,
    leads: Array.from(document.querySelectorAll("#view-host .lead")).map((n) => {
      const size = parseFloat(getComputedStyle(n).fontSize), was = n.style.fontSize;
      n.style.fontSize = "";
      const own = parseFloat(getComputedStyle(n).fontSize);
      n.style.fontSize = was;
      const cs = getComputedStyle(n), tokens = {};
      for (const k of TOKENS) tokens[k] = parseFloat(cs.getPropertyValue("--t-" + k));
      const r = document.createRange(); r.selectNodeContents(n);
      const box = n.getBoundingClientRect(), rects = Array.from(r.getClientRects());
      return { cls: Array.from(n.classList).filter((c) => c !== "lead").join(" "), text: n.textContent, title: n.title,
               role: n.dataset.lead, size: size, own: own, tokens: tokens, lines: n.dataset.lines, built: n.dataset.built, ladder: n.dataset.ladder || "",
               cut: n.dataset.cutText !== undefined, drawn: !!n.offsetParent, whole: n.offsetParent ? whole(n) : null, inline: was,
               height: box.height, top: box.top, bottom: box.bottom, left: box.left, right: box.right,
               across: rects.every((q) => q.left >= box.left - 0.5 && q.right <= box.right + 0.5),
               line: Math.round(box.width), painted: Math.round(r.getBoundingClientRect().width) };
    }) };
})()
""".replace("WHOLE", LEAD_WHOLE).replace("TOKENS", json.dumps(list(LEAD_TOKENS)))

# TY-R4: each lead under its stylesheet size put on the next larger step of its ladder (the ladder read
# here, not the page's `data-ladder`), on its built lines: [cls, size tried, whole, the view overflows];
# then put back as the fit left it. A lead PG-15 capped below the objective (Combat, stage CB2 part A:
# `data-capped`) is under its size on purpose, not for want of room, and is not tried.
LEAD_LARGER = r"""
(() => {
  const whole = WHOLE;
  const v = document.getElementById("view"), out = [];
  for (const n of document.querySelectorAll("#view-host .lead")) {
    if (!n.offsetParent || !n.style.fontSize || n.dataset.capped !== undefined) continue;
    const was = n.style.fontSize, lines = n.dataset.lines, size = parseFloat(getComputedStyle(n).fontSize);
    n.style.fontSize = "";
    const cs = getComputedStyle(n), own = parseFloat(cs.fontSize);
    const floor = parseFloat(cs.getPropertyValue("--t-" + FLOORS[n.dataset.lead])) || own;
    const ladder = [own].concat(TOKENS.map((k) => parseFloat(cs.getPropertyValue("--t-" + k))).filter((x) => x < own && x >= floor))
      .sort((a, b) => b - a);
    const i = ladder.indexOf(size);
    if (i > 0) {
      n.style.fontSize = ladder[i - 1] + "px";
      n.dataset.lines = n.dataset.built;
      out.push([Array.from(n.classList).filter((c) => c !== "lead").join(" "), ladder[i - 1], whole(n),
                v.scrollHeight > v.clientHeight + 1 || v.scrollWidth > v.clientWidth + 1]);
    } else out.push([n.className, size, "not on its ladder", ladder]);
    n.style.fontSize = was; n.dataset.lines = lines;
  }
  return out;
})()
""".replace("WHOLE", LEAD_WHOLE).replace("TOKENS", json.dumps(list(LEAD_TOKENS))).replace("FLOORS", json.dumps(ROLE_FLOORS))


def lead_travel(name, ago=20000, full=False):
    """Travel's model with `name` the destination: the count-up started `ago` ms before it is shown; with
    `full`, legs, an arrival list, a refinery timer and the controls too (plan T390 TY-R8)."""
    m = {"view": "travel", "dest": {"name": name, "short": name, "sub": "Stanton"}, "since_ms": "NOW-%d" % ago,
         "since_text": "since 2:04 PM", "clock_label": None, "from": "Port Tressler", "fuel": "62%", "obstructed": False,
         "legs": [], "arrive": [], "run": None}
    if full:
        m.update(run="Made-up run", legs=[
            {"state": "done", "place": "Port Tressler", "gm": None, "why": "Refuel and restock before the run"},
            {"state": "now", "place": name, "gm": "21.4", "why": "Collect the refined lots at the made-up order"},
            {"state": "later", "place": "Levski", "gm": "38.0", "why": "Sell the low lots at the trade terminal"}],
            arrive=["Request landing and take the assigned pad", "Collect the order at the refinery deck",
                    "Load the lots into the cargo grid before leaving"],
            timer={"id": "t1", "kind": "refinery", "label": "Refinery order", "where_short": "ARC-L1", "text": "ready at 6:40 PM",
                   "state": "running", "started_ms": "NOW-600000", "ready_ms": "NOW+5400000", "source": "log"},
            controls={"mode": "travel", "title": "Travel controls",
                      "items": [{"where": "Control %d" % i, "what": "What control %d does" % i, "status": None} for i in range(8)]})
    return m


def lead_refinery(name, full=False):
    m = {"view": "refinery", "station": {"name": name, "short": name}, "method": None, "timers": [], "refine": [], "leave": [],
         "done_here": [], "sold_ore": False, "note": None}
    if full:
        m.update(method={"name": "Pyrometric Chromalysis", "detail": "fast, high yield"},
                 timers=[{"id": "t2", "kind": "refinery", "label": "Refinery order", "where": name, "where_short": "here",
                          "text": "ready at 6:40 PM", "state": "running", "started_ms": "NOW-600000", "ready_ms": "NOW+5400000",
                          "source": "log"}],
                 refine=[{"ore": "Borase", "date": None, "bonus": "+7%", "positive": True},
                         {"ore": "Iron", "date": None, "bonus": "-3%", "positive": False}],
                 leave=[{"ore": "Quartz", "why": "worth less refined"}], note="Refine every line, keep the target-quality lots.")
    return m


def lead_now(name, full=False):
    m = {"view": "now", "next": None, "steps": [], "location": {"name": name, "short": name, "body": "Crusader"},
         "timer": None, "here": None, "materials": None, "contract": None, "notes": []}
    if full:
        m.update(timer={"id": "t3", "kind": "refinery", "label": "Refinery order", "where": name, "where_short": "here",
                        "text": "ready at 6:40 PM", "state": "running", "started_ms": "NOW-600000", "ready_ms": "NOW+5400000",
                        "source": "log"},
                 notes=["A made-up note %d, long enough to wrap in a narrow column of the view" % i for i in range(3)])
    return m


LEAD_MODELS = {"dest__name": lead_travel, "refhero__name": lead_refinery, "place__name": lead_now}

# ---- the sentence leads (plan T390 stage W2)

# The corpus's sentences and objectives (plan T390 §4; invented, none from a real plan or session).
S_SHORT = "Refuel at the station, then go"
S_MID = "Mine six Iron rocks in the belt by the station, refine every line there, and carry the best lots back to base."
S_LONG = "Mine six Iron rocks in the belt by the station, refine every line there, carry the best lots back to base, and sell the low lots at the trade terminal."
S_OVER = " ".join([S_LONG] * 3)
OBJ_SHORT = "Scan And Mine Asteroids"
OBJ_MID = "Deliver the recovered cargo to the drop-off point at the hub"
OBJ_LONG = "Travel to the distress beacon, find the stranded pilot, and bring them safely to the nearest station's clinic."
SENTENCE_FLOOR = "xl"                                      # a sentence's floor (app.js LEADS.sentence)
# For the net (TY-R6): the game's longest ship name [game, reference/ships.json] and the corpus's 46-character place.
NET_SHIP = "Crusader Ares Star Fighter Inferno Wikelo War Special"
NET_PLACE = LEAD_NAMES[-1]
# Elements the net (TY-R6) lets be cut without a mark: each entry needs the Architect's ruling. Empty.
CUT_BY_DESIGN = ()
# The net's own corpus cut today: none. In W2 (T402, review T409) Combat's ship (`.fig__name`, two lines) cut the
# 53-character ship name in six of the eight scenes; since W3 it is a lead of the role `cell` (TY-R15, ruling
# T417), drawn smaller and whole. Mission's "Go next" holds the 46-character place in all four. A cut here is
# news for the Architect: the test fails when the set changes.
NET_CORPUS_CUTS = set()
# Classes whose elements may carry an inline font size (TY-R5): the leads (fitText), the scan figures
# (fitFigures), and the rig reference's number discs (`dn`), sized to the drawing's scale by the rig code
# (app.js, `k.fontSize`, floored at 18 px), which the type plan does not touch.
SIZED_BY_SCRIPT = ("lead", "read__fig", "dn")


def sent_contract(current, kind_name="Mercenary"):
    """A made-up contract: one objective done, `current` the current one, two later."""
    objs = [{"text": OBJ_SHORT, "state": "done", "optional": False, "stop": None},
            {"text": current, "state": "now", "optional": False, "stop": None},
            {"text": OBJ_MID, "state": "later", "optional": False, "stop": None},
            {"text": "Return to the made-up station", "state": "later", "optional": False, "stop": None}]
    return {"id": "c1", "title": "A made-up contract", "giver": "Test Giver", "kind": "unknown", "kind_name": kind_name,
            "setting": None, "status": "active", "reward": "45,000", "objectives": objs, "before": 0, "after": 0, "more": 0,
            "count": "Objective 2 of 4", "current": None, "unmapped": False}


def sent_now(text=None, objective=None, here=None):
    """Now with `text` the plan's next step, `objective` the current objective of its compact card, `here`
    the "Here" line's instruction."""
    m = lead_now("Levski")
    m.update(next=text, contract=sent_contract(objective) if objective else None,
             here={"do": here, "run": None} if here else None)
    return m


def sent_idle(text):
    return {"view": "idle", "title": "Nothing running", "last": "Last session Thu, Nov 26 · 3:11 PM to 4:37 PM",
            "facts": [{"value": "1:26", "label": "played"}, {"value": "4", "label": "places"}], "next": text, "notes": [],
            "lists": []}


def sent_cargo(text):
    return {"view": "cargo", "head": "A made-up haul", "next": text, "grid": {"title": "Cargo grid", "big": "64", "unit": "SCU",
            "sub": "a made-up ship"}, "contract": None, "stops": [], "controls": None}


def sent_mission(objective):
    return {"view": "mission", "go_next": {"place": "Go to the made-up marker", "sub": None}, "contract": sent_contract(objective),
            "others": {"count": 0, "items": []}}


def sent_combat(objective):
    return {"view": "combat", "on_foot": False, "downed": False, "where": "A made-up field",
            "ship": {"name": "M80", "note": None}, "tally": {"destroyed": 2, "lost": 0, "downed": 0, "crippled": 0},
            "contract": sent_contract(objective, "Bounty"), "law": None, "ship_left": None, "health": None, "controls": None}


def sent_foot(objective):
    return {"view": "combat", "on_foot": True, "downed": False, "where": "A made-up outpost", "ship": None, "tally": None,
            "contract": sent_contract(objective, "Mercenary"), "law": None,
            "ship_left": {"name": "M80", "where": "A made-up pad", "when": "2:04 PM"}, "health": None, "controls": None}


# Each sentence lead: (where, the lead's classes as LEAD_READ reports them, a model of the view with `text` in it).
SENTENCE_NEXT = (("now", "next", lambda s: sent_now(text=s)), ("idle", "next", sent_idle), ("cargo", "next", sent_cargo))
SENTENCE_OBJ = (("mission", "obj__t", sent_mission), ("combat", "obj__t", sent_combat), ("foot", "obj__t", sent_foot),
                ("now compact", "obj__t", lambda s: sent_now(objective=s)))

# The sentences W1's ladder and step tests (TY-R3, R4) read in every sentence lead.
SENTENCE_TEXTS = (S_MID, S_LONG, S_OVER, OBJ_LONG)

# TY-R6, the net: every element of the view with text of its own (a text node of its own that is not
# blank), drawn (it has a box and no dropped block holds it) at 32 px or more, that is cut: wider than its
# box (`scrollWidth > clientWidth`) or, under a line clamp, a hidden line (`scrollHeight - clientHeight` at
# least half its line height); and whether it carries `data-cut-text`.
NET_CUTS = r"""
(() => {
  const out = [];
  for (const n of document.querySelectorAll("#view-host *")) {
    if (!n.getClientRects().length || n.closest(".is-cut")) continue;
    if (!Array.from(n.childNodes).some((c) => c.nodeType === 3 && c.textContent.trim())) continue;
    const cs = getComputedStyle(n), fs = parseFloat(cs.fontSize);
    if (fs < 32) continue;
    const lh = parseFloat(cs.lineHeight) || fs * 1.2;
    const clamp = cs.webkitLineClamp && cs.webkitLineClamp !== "none";
    const wide = n.scrollWidth > n.clientWidth, tall = !!clamp && n.scrollHeight - n.clientHeight >= lh / 2;
    if (!wide && !tall) continue;
    const r = n.getBoundingClientRect();
    out.push({ cls: n.getAttribute("class") || n.tagName.toLowerCase(), text: n.textContent.slice(0, 90), size: fs, wide: wide, tall: tall,
               marked: n.dataset.cutText !== undefined, box: [Math.round(r.width), Math.round(r.height)],
               scroll: [n.scrollWidth, n.scrollHeight], client: [n.clientWidth, n.clientHeight] });
  }
  return out;
})()
"""

# TY-R5: every element outside the terminal region with a font size of its own (an inline one).
INLINE_SIZES = r"""
Array.from(document.querySelectorAll("body *")).filter((n) => n.style && n.style.fontSize && !n.closest("#terminal"))
  .map((n) => (n.getAttribute("class") || n.tagName.toLowerCase()) + " " + n.style.fontSize)
"""

# One element's fit, by the net's measure: [drawn, size, line height, its height, hidden height, its text].
FIT_OF = r"""((n) => {
  if (!n || !n.getClientRects().length || n.closest(".is-cut")) return null;
  const cs = getComputedStyle(n), fs = parseFloat(cs.fontSize), lh = parseFloat(cs.lineHeight) || fs * 1.2;
  return { size: fs, lh: lh, height: n.clientHeight, hidden: n.scrollHeight - n.clientHeight, wide: n.scrollWidth > n.clientWidth,
           text: n.textContent, cls: n.getAttribute("class"), box: [Math.round(n.getBoundingClientRect().width), Math.round(n.getBoundingClientRect().height)] };
})"""

# TY-R4: the current objective's size as fitText() gives it in the half-width card: the pane the height
# pass dropped from beside the card is drawn again for a moment, the largest step of the objective's
# ladder that is whole on its built lines found (else its floor on built + 1 lines, and whether it is whole
# there), then all put back. Null when no pane beside the card is dropped.
HALF_CARD = r"""
(() => {
  const whole = WHOLE;
  const n = document.querySelector("#view-host .obj__t.lead");
  const main = n && n.closest(".act__main"), ref = main && main.querySelector(":scope > .act__ref");
  if (!ref || !ref.classList.contains("is-cut")) return null;
  const was = n.style.fontSize, lines = n.dataset.lines, sizes = n.dataset.ladder.split(" ").map(Number);
  ref.classList.remove("is-cut");
  let got = null;
  for (const s of sizes) { n.style.fontSize = s + "px"; n.dataset.lines = n.dataset.built; if (whole(n)) { got = s; break; } }
  let ok = got !== null;
  if (!ok) { got = sizes[sizes.length - 1]; n.style.fontSize = got + "px"; n.dataset.lines = String(+n.dataset.built + 1); ok = whole(n); }
  const half = Math.round(n.getBoundingClientRect().width);
  ref.classList.add("is-cut");
  n.style.fontSize = was; n.dataset.lines = lines;
  return { size: got, line: half, whole: ok };
})()
""".replace("WHOLE", LEAD_WHOLE)


def grow_combat(controls, objective=OBJ_LONG):
    """Combat with `objective` in the contract card and, beside it, a law pane of 24 marks tall enough that
    the height pass drops it (the card then spans the row), with `controls` controls."""
    m = sent_combat(objective)
    m.update(health="Minor injury: left arm, tier 3",
             law={"jurisdiction": "A made-up jurisdiction",
                  "marks": [{"icon": "eye", "on": i % 2 == 0, "text": "A made-up mark %d, in words enough to wrap" % i} for i in range(24)]},
             controls={"mode": "combat", "title": "Combat controls",
                       "items": [{"where": "Control %d" % i, "what": "What control %d does" % i, "status": None} for i in range(controls)]}
             if controls else None)
    return m


def grow_cargo(objective=OBJ_LONG, controls=8):
    """Cargo with `objective` in the contract card beside the trade pane, and `controls` controls: with eight,
    the height pass drops the trade pane in L-on."""
    said = "Sell the made-up lots at the made-up terminal, in words enough to take a line or more of the pane"
    m = sent_cargo(S_SHORT)
    m.update(contract=sent_contract(objective, "Hauling"), trade={"bought": said + " (bought)", "sell": said},
             earned={"big": "123,456", "unit": "aUEC"},
             controls={"mode": "cargo", "title": "Cargo controls",
                       "items": [{"where": "Control %d" % i, "what": "What control %d does" % i, "status": None} for i in range(controls)]})
    return m


def grow_salvage(objective, controls=8):
    """Salvage with `objective` in the contract card beside a sell pane of six lots, and `controls` controls:
    with eight, in P-on with the pick bar, the height pass drops the sell pane."""
    return {"view": "salvage", "where": "A made-up wreck", "goal": {"title": "Goal", "held": "120", "need": "400", "unit": "RMC",
            "sub": "a made-up goal", "fill": 0.3}, "hold": {"title": "Hold", "scu": "12", "sub": "a made-up hold"},
            "next": "Scrape the made-up hull, then fill the hold", "scan": None, "contract": sent_contract(objective, "Salvage"),
            "sell": {"title": "Sell", "rows": [{"what": "Made-up lot %d" % i, "note": "at a made-up terminal", "price": "1,234"}
                                                for i in range(6)], "foot": "Prices are made up."},
            "controls": {"mode": "salvage", "title": "Salvage controls",
                         "items": [{"where": "Control %d" % i, "what": "What control %d does" % i, "status": None} for i in range(controls)]}}


# The grow-back's scenes (TY-R4): (what, what the objective does, model, shape, picked by hand). Combat's
# objective (the combat lead's, at `--t-2xl`) has a step above the floor in P-on and L-on; Cargo's and
# Salvage's (`.obj--now` at `--t-xl`, the floor) have none, so there no drop can grow it.
# - "grows": it takes the larger step back, on its built lines (P-on: 32 px on 4 lines in the half card,
#   44 on 3 after; S-long in L-on: 44 on 3, where a step tried on the lines it had would leave it on 4);
# - "held": the larger step is whole but would make the view overflow, so it stays (review T409 F2: L-on with
#   8 controls);
# - "floor": Cargo's, for the rule's other half only;
# - "unmarked": at its own size (the floor), cut and marked in the half card on its four lines, whole once the
#   pane is gone: the grow-back takes the mark off (review T409 F3: S-long, P-on with the pick bar).
GROW_SCENES = (("combat", "grows", grow_combat(8), (1080, 1920, "on"), False),
               ("combat", "grows", grow_combat(0), (1920, 1080, "on"), False),
               ("combat S-long", "grows", grow_combat(0, S_LONG), (1920, 1080, "on"), False),
               ("combat", "held", grow_combat(8), (1920, 1080, "on"), False),
               ("cargo", "floor", grow_cargo(), (1920, 1080, "on"), False),
               ("salvage S-long", "unmarked", grow_salvage(S_LONG), (1080, 1920, "on"), True))



@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class LeadsWhole(_StreamPage, unittest.TestCase):
    """A view's main name is never cut (plan T390 §4 TY-R1 to R4, R8, R10; DECISIONS PG-15; stage W1).
    One service on run_a.log with a played stream, seated (the ship band drawn), the page fed models of
    the test's own through LEAD_FEED: the corpus's names (the game's place names) in Travel's destination,
    Refinery's station and Now's place, in the four shapes, the hand-pick bar off and on."""

    @classmethod
    def setUpClass(cls):
        cls.scene = Scene("run_a.log", until="2026-11-27T00:03:10.000Z", plan=RUN_A_PLAN, terminal=True, stream=True,
                          settings=dict(CONTROLS_SHOWN, keepalive_seconds=2))
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = Edge(find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(LEAD_FEED,))
        cls.addClassCleanup(cls.page.close)
        # a tab in the background gets no rendering step: no frame, so no fit the region's resize asks for
        cls.page.call("Page.bringToFront")
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__feed.last", 20):
            raise AssertionError("the page drew nothing")
        cls.scene.stream.seat(speed=144.0, cls="ORIG_m80", entity="TEST_M80_leads_1", fuel=0.9964, gear="RETRACTED",
                              power=_power_all())
        if not cls.page.wait("(() => { const p = JSON.parse(window.__feed.last).board; return !!(p.readouts && p.readouts.ship); })()", 20):
            raise AssertionError("no seat in the state")
        cls.page.js("window.__feed.seat = JSON.parse(window.__feed.last).board.readouts")

    def tearDown(self):
        self.page.js("window.__feed.edit = null")
        self.page.size(1920, 1080)
        self.page.js("document.documentElement.dataset.terminal = 'on'")

    def shape(self, w, h, term):
        self.page.size(w, h)
        self.page.js("(async () => { document.documentElement.dataset.terminal = %s; await window.__feed.frames();"
                     " await window.__feed.frames(); })()" % json.dumps(term))

    def show(self, model, picked=False):
        self.page.js("window.__feed.show(%s, %s)" % (json.dumps(model), json.dumps(picked)))
        got = self.page.js(LEAD_READ)
        self.assertTrue(got["leads"], "no lead drawn: %s" % model["view"])
        return got

    def one(self, got, cls):
        mine = [x for x in got["leads"] if x["cls"] == cls]
        self.assertEqual(len(mine), 1, "%s in %s" % (cls, [x["cls"] for x in got["leads"]]))
        return mine[0]

    def corpus(self, names, picks=(False, True)):
        """(cls, name, shape, picked, the lead's reading, the view's) for each lead, name and shape."""
        out = []
        for w, h, term in SHAPES:
            self.shape(w, h, term)
            for picked in picks:
                for cls, model in LEAD_MODELS.items():
                    for name in names:
                        got = self.show(model(name), picked)
                        out.append((cls, name, "%dx%d %s" % (w, h, term), picked, self.one(got, cls), got))
        return out

    @staticmethod
    def tag(cls, name, shape, picked, x):
        return "%s %r %s bar=%s: %s px on %s lines, painted %s of %s px" % (cls, name, shape, picked, x["size"], x["lines"], x["painted"], x["line"])

    # TY-R1: the user's case (T389's capture: "Mission ..." at 168 px in a 636 px line, P-off, in a seat; since W3
    # the name starts at 112 px with the clock under it, and is whole there at its own size: TY-R12 to R14 below)
    def test_the_user_s_case_mission_beacon_is_whole(self):
        for term in ("off", "on"):
            self.shape(1080, 1920, term)
            got = self.show(lead_travel("Mission beacon"))
            self.assertTrue(self.page.js("document.getElementById('band').getClientRects().length > 0"), "in a seat")
            x = self.one(got, "dest__name")
            tag = "P-%s: %s" % (term, x)
            self.assertEqual(x["text"], "Mission beacon", tag)
            self.assertEqual(x["title"], "Mission beacon", tag)
            self.assertTrue(x["whole"] and x["across"], tag)
            self.assertFalse(x["cut"], tag)
            self.assertEqual(x["lines"], "1", tag)
            # until W3 it stepped down from 168 (136) px; since W3 it starts at 112 (92) and is whole there (TY-R14)
            self.assertEqual(x["size"], x["own"], "whole at its own size: " + tag)
            self.assertEqual(x["size"], 112 if term == "off" else 92, tag)
            rep = self.page.js("window.scdash.leads()")
            self.assertFalse(rep[0]["cut"], rep)

    # TY-R1: every corpus name up to 46 characters, every name lead, the four shapes, the pick bar off and on
    def test_every_corpus_name_is_whole_in_every_name_lead(self):
        bad, stepped = [], 0
        for cls, name, shape, picked, x, got in self.corpus(LEAD_NAMES):
            if x["text"] != name or not x["drawn"] or not x["whole"] or not x["across"] or x["cut"]:
                bad.append(self.tag(cls, name, shape, picked, x) + (" (cut)" if x["cut"] else ""))
            stepped += x["size"] < x["own"]
        self.assertEqual(bad, [])
        self.assertGreater(stepped, 0, "no name stepped down: the check proves nothing")

    # TY-R2: the 76-character name is whole, or at its floor on its last line and marked
    def test_the_longest_name_is_whole_or_marked(self):
        bad, marked = [], 0
        for cls, name, shape, picked, x, got in self.corpus((LEAD_LONGEST,)):
            tag = self.tag(cls, name, shape, picked, x)
            self.assertEqual(x["title"], LEAD_LONGEST, tag)
            if x["whole"] and x["across"]:
                if x["cut"]:
                    bad.append("whole yet marked: " + tag)
                continue
            marked += 1
            floor = x["tokens"][LEAD_FLOOR] if x["own"] > x["tokens"][LEAD_FLOOR] else x["own"]
            if not (x["cut"] and x["size"] == floor and int(x["lines"]) == LEAD_MAX_LINES[x["built"]]):
                bad.append("cut without its floor, its last line and the mark: " + tag)
        self.assertEqual(bad, [])

    # TY-R3: a lead's size is its stylesheet size or a token of its scope, never under its floor or 18 px
    def test_a_lead_s_size_is_on_its_ladder(self):
        bad = []
        for cls, name, shape, picked, x, got in self.corpus(LEAD_NAMES + (LEAD_LONGEST,), picks=(False,)) + self.sentences(
                SENTENCE_TEXTS, SHAPES, picks=(False,)):
            floor = x["tokens"][ROLE_FLOORS[x["role"]]]
            ok = x["size"] == x["own"] or (x["size"] in x["tokens"].values() and x["size"] >= floor)
            if not ok or x["size"] < 18:
                bad.append(self.tag(cls, name, shape, picked, x) + " (own %s, tokens %s)" % (x["own"], x["tokens"]))
        self.assertEqual(bad, [])

    # TY-R4: a lead under its stylesheet size has the largest step that fits
    def test_a_lead_has_the_largest_step_that_fits(self):
        bad, tried = [], 0
        for w, h, term in SHAPES:
            self.shape(w, h, term)
            for picked in (False, True):
                for cls, model in LEAD_MODELS.items():
                    for name in LEAD_NAMES + (LEAD_LONGEST,):
                        self.show(model(name), picked)
                        for row in self.page.js(LEAD_LARGER):
                            tried += 1
                            if row[2] == "not on its ladder" or (row[2] and not row[3]):
                                bad.append("%s %r %dx%d %s bar=%s: %s" % (cls, name, w, h, term, picked, row))
                        after = self.page.js(LEAD_READ)
                        self.assertTrue(all(x["whole"] or x["cut"] for x in after["leads"] if x["drawn"]), "put back as it was")
        # stage W2: the sentence leads, each corpus sentence, the four shapes
        tried_names = tried
        for w, h, term in SHAPES:
            self.shape(w, h, term)
            for where, cls, model in SENTENCE_NEXT + SENTENCE_OBJ:
                for text in SENTENCE_TEXTS:
                    self.show(model(text))
                    for row in self.page.js(LEAD_LARGER):
                        tried += 1
                        if row[2] == "not on its ladder" or (row[2] and not row[3]):
                            bad.append("%s %r %dx%d %s: %s" % (where, text[:30], w, h, term, row))
        self.assertEqual(bad, [])
        self.assertGreater(tried_names, 20, "too few names under their size: the check proves nothing")
        self.assertGreater(tried - tried_names, 20, "too few sentences under their size: the check proves nothing")

    # TY-R8: the tick's refit when the count-up gains a digit beside a name at its limit
    def test_a_count_up_that_gains_a_digit_refits_the_name(self):
        name, (w, h, term) = LEAD_AT_LIMIT
        self.shape(w, h, term)
        # 9:59:57 when shown: "10:00:00" within three seconds
        model = dict(lead_travel(name, ago=36000000 - 2600), clock_label=LEAD_CLOCK_LABEL)
        self.page.js("window.__feed.show(%s, false)" % json.dumps(model))
        before = self.one(self.page.js(LEAD_READ), "dest__name")
        fig = "document.querySelector('#view-host .dest__fig').textContent"
        self.assertRegex(self.page.js(fig), r"^9:59:5\d$")
        self.assertTrue(before["whole"], before)
        self.assertTrue(self.page.wait("%s === '10:00:00'" % fig, 6), self.page.js(fig))
        self.page.js("window.__feed.frames()")
        after = self.one(self.page.js(LEAD_READ), "dest__name")
        self.assertTrue(after["whole"] and after["across"] and not after["cut"], after)
        self.assertLess(after["size"], before["size"], "the name was at its limit: the longer clock steps it down (%s, %s)" % (before, after))

    # TY-R8: after the height pass, in the tight shapes with the pick bar and full views, no lead is cut
    def test_no_lead_is_cut_after_the_height_pass(self):
        bad, dropped = [], 0
        for w, h, term in ((1080, 1920, "on"), (1920, 1080, "on")):
            self.shape(w, h, term)
            for cls, model in LEAD_MODELS.items():
                for name in LEAD_NAMES:
                    got = self.show(model(name, full=True), True)
                    dropped += self.page.js("document.querySelectorAll('#view-host .is-cut').length")
                    tag = "%s %r %dx%d %s" % (cls, name, w, h, term)
                    if got["over"] or got["overflow"]:
                        bad.append("the view overflows: " + tag)
                    for x in got["leads"]:
                        if x["drawn"] and (not x["whole"] or not x["across"] or x["cut"]):
                            bad.append(self.tag(x["cls"], name, "%dx%d %s" % (w, h, term), True, x))
        self.assertEqual(bad, [])
        self.assertGreater(dropped, 0, "the height pass dropped nothing: the check proves nothing")

    # TY-R10: the page's own report of its leads
    def test_the_page_reports_its_leads(self):
        self.shape(1080, 1920, "off")
        for model, cls, name, lines in ((lead_travel("Mission beacon"), "dest__name", "Mission beacon", 1),
                                        (lead_now("Levski"), "place__name", "Levski", 2)):
            self.page.js("window.__feed.show(%s, false)" % json.dumps(model))
            rep = self.page.js("window.scdash.leads()")
            size = self.page.js("parseFloat(getComputedStyle(document.querySelector('#view-host .%s')).fontSize)" % cls)
            self.assertEqual(rep, [{"cls": cls, "role": "name", "text": name, "size": size, "lines": lines, "cut": False, "drawn": True}])
        # a lead in a dropped block has no box
        self.assertFalse(self.page.js("(() => { const b = document.querySelector('#view-host .now__top'); b.classList.add('is-cut');"
                                      " const d = window.scdash.leads()[0].drawn; b.classList.remove('is-cut'); return d; })()"))

    def refit_same(self, w, h, term):
        """The destination after a resize with no new message: (its reading, whether it is the element
        drawn before, so the fit the resize asked for refitted it and no new draw made it afresh)."""
        self.page.js("document.querySelector('#view-host .dest__name').__before = true")
        self.shape(w, h, term)
        self.page.js("window.__feed.frames()")
        same = self.page.js("document.querySelector('#view-host .dest__name').__before === true")
        return self.one(self.page.js(LEAD_READ), "dest__name"), same

    # TY-R2 (W1's review, F1): every fit starts from the stylesheet (no inline size, the built lines, no
    # mark), so a name a narrow line stepped down, put on two lines or marked takes the wider line's size.
    # Since W3 no corpus name is cut in portrait (the clock under the name), so the narrow line is a landscape
    # tab's, 1600x1080 with the terminal (a 521 px line [seen, W3's probe]); until W3 it was P-on's.
    def test_a_fit_starts_from_the_stylesheet(self):
        for name, before, after in ((LEAD_NAMES[-1], (44, "1"), (60, "1", False)),
                                    (LEAD_LONGEST, (44, "1"), (44, "1", False))):
            self.shape(1600, 1080, "on")
            x = self.one(self.show(lead_travel(name)), "dest__name")
            self.assertEqual((x["size"], x["built"]), before, x)
            self.assertEqual(x["lines"], "2", "1600x1080: on its second line: %s" % x)
            self.assertEqual(x["cut"], name == LEAD_LONGEST, "1600x1080: marked only when cut: %s" % x)
            y, same = self.refit_same(1920, 1080, "off")
            self.assertTrue(same, "L-off: the same element, refitted by the resize")
            self.assertEqual((y["size"], y["lines"], y["cut"]), after, "L-off: %s" % y)
            self.assertTrue(y["whole"] and y["across"], "L-off: %s" % y)

    # TY-R1 (W1's review, F2): the borderline. Since W3 (the clock under the name in portrait) "Nyx Gateway
    # (Stanton)" paints 988.09 px at 112 px [seen, W3's probe], so a portrait page 1109 px wide (a 989 px line)
    # holds it at its own size; a page one pixel narrower leaves the line under the painted text by 0.09 px,
    # and only the Range measure sees it (scrollWidth is rounded): the name steps to 72 px. Until W3 it was
    # 72 px in P-off's 636 px line (635 px painted) against 1079 px.
    def test_the_borderline_name_steps_when_its_line_is_a_pixel_narrower(self):
        self.shape(1109, 1920, "off")
        x = self.one(self.show(lead_travel("Nyx Gateway (Stanton)")), "dest__name")
        self.assertEqual((x["size"], x["lines"], x["cut"]), (112, "1", False), x)
        self.assertTrue(x["whole"] and x["across"], x)
        y, same = self.refit_same(1108, 1920, "off")
        self.assertTrue(same, "1108 px: the same element, refitted by the resize")
        self.assertEqual((y["size"], y["lines"], y["cut"]), (72, "1", False), "1108 px: %s" % y)
        self.assertTrue(y["whole"] and y["across"], "1108 px: %s" % y)

    # ---- stage W2: the sentence leads, the grow-back, the two row texts with more lines, the net

    def sentences(self, texts, shapes, picks=(False, True), leads=SENTENCE_NEXT + SENTENCE_OBJ):
        """(where, text, shape, picked, the lead's reading, the view's) for each sentence lead, text and shape;
        `texts` a tuple, or a function of the lead's classes giving one."""
        out = []
        for w, h, term in shapes:
            self.shape(w, h, term)
            for picked in picks:
                for where, cls, model in leads:
                    for text in (texts(cls) if callable(texts) else texts):
                        got = self.show(model(text), picked)
                        out.append((where, text, "%dx%d %s" % (w, h, term), picked, self.one(got, cls), got))
        return out

    @staticmethod
    def stag(where, text, shape, picked, x):
        return "%s %r %s bar=%s: %s px on %s lines (built %s), line %s px" % (where, text[:40], shape, picked, x["size"], x["lines"],
                                                                                x["built"], x["line"])

    def all_whole(self, rows):
        bad = []
        for where, text, shape, picked, x, got in rows:
            if x["text"] != text or not x["drawn"] or not x["whole"] or not x["across"] or x["cut"]:
                bad.append(self.stag(where, text, shape, picked, x) + (" (cut)" if x["cut"] else ""))
        return bad

    # TY-R1: S-mid in the next step, the 110-character objective in every contract card, four shapes, both bars
    def test_the_mid_sentence_is_whole_in_every_sentence_lead(self):
        rows = self.sentences(lambda cls: (S_MID,) if cls == "next" else (OBJ_LONG,), SHAPES)
        self.assertEqual(self.all_whole(rows), [])
        self.assertEqual(len(rows), 4 * 2 * 7)
        self.assertGreater(sum(x["size"] < x["own"] for *_, x, got in rows), 0, "no sentence stepped down: the check proves nothing")

    # TY-R1: S-long in the user's frame and in L-off
    def test_the_long_sentence_is_whole_in_the_user_s_frame(self):
        rows = self.sentences((S_LONG,), ((1080, 1920, "off"), (1920, 1080, "off")))
        self.assertEqual(self.all_whole(rows), [])
        self.assertGreater(sum(x["size"] < x["own"] for *_, x, got in rows), 0, "no sentence stepped down: the check proves nothing")

    # TY-R2: S-over is cut at its floor on built + 1 lines and marked, wherever it is not whole (in L-off
    # the next step's 1840 px line holds it on three lines at 32 px, and the cards' on four [seen, W2])
    def test_a_sentence_past_its_lines_is_cut_and_marked(self):
        bad, marked = [], 0
        for where, text, shape, picked, x, got in self.sentences((S_OVER,), SHAPES, picks=(False,)):
            tag = self.stag(where, text, shape, picked, x)
            self.assertEqual((x["text"], x["title"]), (S_OVER, S_OVER), tag)
            if x["whole"] and x["across"]:
                if x["cut"]:
                    bad.append("whole yet marked: " + tag)
                continue
            marked += 1
            floor = min(x["own"], x["tokens"][SENTENCE_FLOOR])
            if not (x["cut"] and x["size"] == floor and int(x["lines"]) == int(x["built"]) + 1):
                bad.append("cut without its floor, its extra line and the mark: " + tag)
        self.assertEqual(bad, [])
        self.assertGreaterEqual(marked, 3 * 7, "S-over cut in three shapes at least, in every sentence lead")
        rep = [r for r in self.page.js("window.scdash.leads()") if r["role"] == "sentence"]
        self.assertEqual([(r["text"], r["cut"]) for r in rep], [(S_OVER, True)], "the page's report: %s" % rep)

    # TY-R4: the grow-back, when the height pass drops the pane beside the contract card
    def test_a_lead_grows_back_when_a_drop_widens_its_pane(self):
        seen = []
        for what, expect, model, (w, h, term), picked in GROW_SCENES:
            self.shape(w, h, term)
            got = self.show(model, picked)
            tag = "%s %dx%d %s bar=%s" % (what, w, h, term, picked)
            x = self.one(got, "obj__t")
            self.assertTrue(x["drawn"] and x["whole"] and x["across"] and not x["cut"], "%s: %s" % (tag, x))
            self.assertFalse(got["over"] or got["overflow"], "%s: the view overflows" % tag)
            half = self.page.js(HALF_CARD)
            self.assertIsNotNone(half, "%s: the pane beside the card was not dropped: the scene proves nothing" % tag)
            self.assertGreater(x["line"], half["line"] * 1.5, "%s: the drop widened the line (%s, %s)" % (tag, x, half))
            larger = self.page.js(LEAD_LARGER)
            for row in larger:
                self.assertTrue(row[2] != "not on its ladder" and (not row[2] or row[3]),
                                "%s: a lead fits on its next larger step: %s" % (tag, row))
            if expect == "grows":
                self.assertGreater(x["size"], half["size"], "%s: it grew back from the half-width card's size (%s, %s)" % (tag, x, half))
                self.assertEqual(x["lines"], x["built"], "%s: a larger step is taken on the built lines: %s" % (tag, x))
            elif expect == "held":
                self.assertEqual(x["size"], half["size"], "%s: %s, %s" % (tag, x, half))
                mine = [r for r in larger if r[0] == "obj__t"]
                self.assertEqual([r[2:] for r in mine], [[True, True]], "%s: the larger step is whole and overflows: %s" % (tag, mine))
            else:
                self.assertEqual(x["ladder"], str(int(x["own"])), "%s: the objective has no step above its floor: %s" % (tag, x))
                if expect == "unmarked":
                    self.assertFalse(half["whole"], "%s: cut in the half card, on its extra line: %s" % (tag, half))
            seen.append(expect)
        self.assertEqual(sorted(set(seen)), ["floor", "grows", "held", "unmarked"])

    # TY-R11: Now's "Here" line takes four lines, never steps, and S-long is whole there
    def test_now_s_here_line_takes_four_lines(self):
        bad, sizes, past_two = [], set(), 0
        for w, h, term in SHAPES:
            self.shape(w, h, term)
            # a full Now (a timer, notes, the compact contract) narrows the line, as the service's does
            self.show(dict(lead_now("Levski", full=True), next=S_SHORT, here={"do": S_LONG, "run": "Made-up run"},
                           contract=sent_contract(OBJ_MID)))
            x = self.page.js("%s(document.querySelector('#view-host [data-key=\"here\"] .cap + span'))" % FIT_OF)
            tag = "%dx%d %s: %s" % (w, h, term, x)
            if not x or x["text"] != S_LONG or x["hidden"] >= x["lh"] / 2:
                bad.append(tag)
                continue
            sizes.add((w, h, term, x["size"], x["cls"]))
            past_two += x["height"] > 2.5 * x["lh"]
            self.assertIsNone(self.page.js("document.querySelector('#view-host [data-key=\"here\"] [style*=\"font-size\"]')"), tag)
        self.assertEqual(bad, [])
        self.assertGreater(past_two, 0, "S-long took more than two lines nowhere: the check proves nothing")
        self.assertEqual({x[4] for x in sizes}, {"clamp4"}, sizes)

    # TY-R9: a leg's reason takes two lines: the 110-character reason is whole in P-off and P-on, on one line
    # in P-off (the leg's line about 920 px at 21 px) and on two in P-on (18 px) [seen, W2]
    def test_a_leg_s_reason_takes_two_lines(self):
        two, classes = [], set()
        for term in ("off", "on"):
            self.shape(1080, 1920, term)
            m = lead_travel("Levski", full=True)
            m["legs"][1]["why"] = S_MID
            self.show(m)
            got = self.page.js("Array.from(document.querySelectorAll('#view-host .leg__why')).map(%s)" % FIT_OF)
            self.assertEqual(len(got), 3, "P-%s: %s" % (term, got))
            x = next(g for g in got if g and g["text"] == S_MID)
            tag = "P-%s: %s" % (term, x)
            self.assertLess(x["hidden"], x["lh"] / 2, "no hidden line: " + tag)
            self.assertFalse(x["wide"], "not cut on one line: " + tag)
            classes.add(x["cls"])
            self.assertLess(x["height"], 2.5 * x["lh"], "two lines at most: " + tag)
            if x["height"] > 1.5 * x["lh"]:
                two.append(term)
        self.assertEqual(two, ["on"], "on two lines in P-on: the second line is in use")
        self.assertEqual(classes, {"leg__why clamp2"})

    def fixtures(self):
        """Each view the service can send, picked by hand with the service's own model (no edit), in the
        four shapes: yields (view, shape)."""
        try:
            for name in view_names():
                a = self.page.js("window.scdash.post('/api/view', %s)" % json.dumps({"view": name}))
                self.assertTrue(a.get("ok"), a)
                # the view's own class, whatever else the host carries: Crafting with nothing picked draws the blueprint
                # table in the view's place, and the host then carries `v--table` too (AC3 part V, c5), as Mining's does
                self.assertTrue(self.page.wait("document.getElementById('view-host').classList.contains('v--%s')" % name, 10), name)
                for w, h, term in SHAPES:
                    self.shape(w, h, term)
                    yield name, "%dx%d %s" % (w, h, term)
            # Crafting with its cards, still the service's own model (picked through its own routes): the catalog's four
            # longest names (half cards), then its longest alone (a full card). With nothing picked, as above, Crafting
            # draws only the blueprint table (AC3 part V, c5), so the cards would go unchecked.
            rows = self.page.js("fetch('/api/catalog/blueprints', { cache: 'no-store' }).then((r) => r.json())"
                                ".then((c) => c.rows.map((r) => [r.key, r.name]))")
            rows.sort(key=lambda r: (-len(r[1]), r[0]))
            self.assertGreaterEqual(len(rows), 4, "the service's blueprint table")
            for n in (4, 1):
                a = self.page.js("window.scdash.post('/api/picks/group', %s)"
                                 % json.dumps({"group": "crafts", "items": [{"key": k} for k, _ in rows[:n]]}))
                self.assertTrue(a.get("ok"), a)
                a = self.page.js("window.scdash.post('/api/view', %s)" % json.dumps({"view": "crafting"}))
                self.assertTrue(a.get("ok"), a)
                self.assertTrue(self.page.wait("document.querySelectorAll('#view-host .bpc').length === %d" % n, 10),
                                "crafting with %d cards" % n)
                for w, h, term in SHAPES:
                    self.shape(w, h, term)
                    yield "crafting+%d" % n, "%dx%d %s" % (w, h, term)
        finally:
            self.page.js("window.scdash.post('/api/picks/group', {group: 'crafts', items: []})")
            self.page.js("window.scdash.post('/api/view/live', {})")

    # TY-R5: only the leads and the scan figures are sized by script
    def test_only_leads_and_scan_figures_are_sized_by_script(self):
        bad, seen = [], 0
        for name, shape in self.fixtures():
            for x in self.page.js(INLINE_SIZES):
                seen += 1
                if not set(x.rsplit(" ", 1)[0].split()) & set(SIZED_BY_SCRIPT):
                    bad.append("%s %s: %s" % (name, shape, x))
        self.assertEqual(bad, [])
        # and with sentences stepped down: the leads carry their sizes
        self.shape(1080, 1920, "off")
        self.show(sent_mission(S_LONG))
        self.assertTrue(any(x.startswith("obj__t lead") for x in self.page.js(INLINE_SIZES)), "a stepped objective has its size")

    # ---- stage W3: the chosen look (TY-R12 to R14) and Combat's ship name (TY-R15)

    # The four shapes by their names in the design and the plan.
    W3_SHAPES = {"P-off": (1080, 1920, "off"), "P-on": (1080, 1920, "on"), "L-on": (1920, 1080, "on"), "L-off": (1920, 1080, "off")}

    # TY-R12: no name starts above `--t-4xl`: 112 px in P-off, 92 in the other three (Refinery in L-off, a region
    # 700 px high or more, was 136 before W3)
    def test_no_name_starts_above_4xl(self):
        for frame, (w, h, term) in self.W3_SHAPES.items():
            self.shape(w, h, term)
            want = 112 if frame == "P-off" else 92
            for cls, model in (("dest__name", lead_travel), ("refhero__name", lead_refinery)):
                got = self.show(model("Levski"))
                x = self.one(got, cls)
                tag = "%s %s: %s" % (cls, frame, x)
                self.assertEqual(x["own"], want, tag)
                self.assertEqual(x["size"], want, tag)
                self.assertEqual(x["inline"], "", tag)
                self.assertTrue(x["whole"] and not x["cut"], tag)
                if cls == "refhero__name" and frame == "L-off":
                    self.assertGreaterEqual(self.page.js("document.getElementById('view').clientHeight"), 700,
                                            "the region where Refinery's name was 5xl: " + tag)

    # Travel's pane, read: the name's, the sub lines', the clock's and its three parts' boxes, the pane's content edge.
    DEST_BOXES = r"""
(() => {
  const q = (s) => document.querySelector("#view-host " + s), box = (n) => { const r = n.getBoundingClientRect();
    return { top: r.top, bottom: r.bottom, left: r.left, right: r.right }; };
  const dest = q(".dest"), cs = getComputedStyle(dest), clock = q(".dest__clock");
  return { name: box(q(".dest__name")), subs: Array.from(document.querySelectorAll("#view-host .dest__sub, #view-host .dest__via")).map(box),
           clock: box(clock), parts: Array.from(clock.children).map((n) => Object.assign(box(n), { cls: n.className })),
           edge: dest.getBoundingClientRect().left + parseFloat(cs.paddingLeft) + parseFloat(cs.borderLeftWidth),
           fig: parseFloat(getComputedStyle(q(".dest__fig")).fontSize), t3xl: parseFloat(getComputedStyle(q(".dest__fig")).getPropertyValue("--t-3xl")) };
})()
"""

    # TY-R13: in portrait (by the page's orientation: P-on's view is wider than tall) the clock is under the name
    # and its sub lines, at the pane's content edge, its label, figure and "since" on one row; in landscape beside
    def test_travel_s_clock_is_under_the_name_in_portrait(self):
        for frame, (w, h, term) in self.W3_SHAPES.items():
            self.shape(w, h, term)
            for picked in (False, True):
                self.show(lead_travel("Mission beacon"), picked)
                b = self.page.js(self.DEST_BOXES)
                tag = "%s bar=%s: %s" % (frame, picked, b)
                self.assertEqual(len(b["parts"]), 3, "label, figure, since: " + tag)
                self.assertEqual(b["fig"], b["t3xl"], "the clock's figure keeps its size: " + tag)
                if frame.startswith("P"):
                    self.assertGreaterEqual(b["clock"]["top"], b["name"]["bottom"] - 0.5, tag)
                    self.assertTrue(b["subs"], tag)
                    for sub in b["subs"]:
                        self.assertGreaterEqual(b["clock"]["top"], sub["bottom"] - 0.5, tag)
                    self.assertAlmostEqual(b["clock"]["left"], b["edge"], delta=0.5, msg=tag)
                    self.assertAlmostEqual(b["parts"][0]["left"], b["edge"], delta=0.5, msg=tag)
                    for a, c in zip(b["parts"], b["parts"][1:]):   # one row: each part right of the one before, the rows overlapping
                        self.assertGreater(c["left"], a["right"] - 0.5, tag)
                        self.assertLess(max(a["top"], c["top"]), min(a["bottom"], c["bottom"]), tag)
                else:
                    self.assertGreaterEqual(b["clock"]["left"], b["name"]["right"] - 0.5, tag)

    # TY-R4 for the role `cell` (review T430 F1): Combat's ship name takes the largest step of its ladder that
    # fits: tried one step up on its built lines (LEAD_LARGER), it is not whole there, or the view would overflow
    def test_combat_s_ship_name_takes_the_largest_step_that_fits(self):
        bad, tried = [], 0
        for name in (NET_SHIP, "Drake Ironclad Assault", "Anvil F8C Lightning Executive Edition",
                     "Aegis Sabre Peregrine Wikelo Speedy Special"):
            for frame, (w, h, term) in self.W3_SHAPES.items():
                self.shape(w, h, term)
                for contract in (True, False):
                    m = dict(sent_combat(OBJ_SHORT), ship={"name": name, "note": None})
                    self.show(m if contract else dict(m, contract=None))
                    for row in self.page.js(LEAD_LARGER):
                        if not row[0].startswith("fig__name"):
                            continue
                        tried += 1
                        if row[2] is not False and not (row[2] is True and row[3]):
                            bad.append("%r %s contract=%s: %s" % (name, frame, contract, row))
        self.assertEqual(bad, [])
        self.assertGreater(tried, 0, "no ship name stepped: the check proves nothing")

    # Travel's pane in P-off as the design measured it (review T430 F2): 351, 314, 295 px with a one-line name at
    # 112, 72, 52 px and 354 with two lines at 52, within 1 px; the clock row under a hairline, its parts with no
    # top margin, wrapping, and the pane's column gap `--s-4`
    def test_travel_s_pane_in_p_off_is_as_picked(self):
        self.shape(*self.W3_SHAPES["P-off"])
        for name, size, lines, height in (("Levski", 112, "1", 351), ("Nyx Gateway (Stanton)", 72, "1", 314),
                                          (LEAD_NAMES[-3], 52, "1", 295), (LEAD_NAMES[-1], 52, "2", 354)):
            x = self.one(self.show(lead_travel(name)), "dest__name")
            got = self.page.js(r"""(() => { const q = (s) => document.querySelector('#view-host ' + s);
              const d = q('.dest'), c = q('.dest__clock'), cs = getComputedStyle(c);
              return { h: d.getBoundingClientRect().height, gap: getComputedStyle(d).rowGap, s4: getComputedStyle(d).getPropertyValue('--s-4').trim(),
                       border: [cs.borderTopStyle, cs.borderTopWidth], wrap: cs.flexWrap, margins: Array.from(c.children).map((n) => getComputedStyle(n).marginTop) }; })()""")
            tag = "%r: %s px on %s lines; %s" % (name, x["size"], x["lines"], got)
            self.assertEqual((x["size"], x["lines"]), (size, lines), tag)
            self.assertAlmostEqual(got["h"], height, delta=1, msg=tag)
            self.assertEqual(got["gap"], got["s4"], tag)
            self.assertEqual(got["border"], ["solid", "1px"], tag)
            self.assertEqual(got["wrap"], "wrap", tag)
            self.assertEqual(got["margins"], ["0px", "0px", "0px"], tag)

    # TY-R14: the sizes the design's mockup gave [seen there], each name on one line and whole (the bar off)
    PICKED = {"Levski": {"P-off": 112, "P-on": 92, "L-on": 92, "L-off": 92},
              "Mission beacon": {"P-off": 112, "P-on": 92, "L-on": 92, "L-off": 92},
              "Nyx Gateway (Stanton)": {"P-off": 72, "P-on": 92, "L-on": 60, "L-off": 92},
              "People's Service Station Alpha": {"P-off": 72, "P-on": 60, "L-on": 60, "L-off": 92}}

    def test_the_picked_sizes(self):
        bad = []
        for frame, (w, h, term) in self.W3_SHAPES.items():
            self.shape(w, h, term)
            for name, sizes in self.PICKED.items():
                x = self.one(self.show(lead_travel(name)), "dest__name")
                tag = self.tag("dest__name", name, frame, False, x)
                if x["size"] != sizes[frame] or x["lines"] != "1" or not x["whole"] or not x["across"] or x["cut"]:
                    bad.append("%s (the design: %s px)" % (tag, sizes[frame]))
        self.assertEqual(bad, [])

    # TY-R14: in portrait no name the game has is cut: the 34-, 39-, 46- and 76-character names whole, unmarked
    def test_no_name_the_game_has_is_cut_in_portrait(self):
        bad = []
        names = LEAD_NAMES[-3:] + (LEAD_LONGEST,)
        self.assertEqual([len(n) for n in names], [34, 39, 46, 76])
        for frame in ("P-off", "P-on"):
            self.shape(*self.W3_SHAPES[frame])
            for picked in (False, True):
                for name in names:
                    x = self.one(self.show(lead_travel(name), picked), "dest__name")
                    if x["text"] != name or not x["whole"] or not x["across"] or x["cut"]:
                        bad.append(self.tag("dest__name", name, frame, picked, x))
        self.assertEqual(bad, [])

    def ship_scenes(self, name, picks=(False, True)):
        """(scene, Combat's ship name read as a lead) for `name` as the ship's, in the four shapes, with and
        without a contract, the hand-pick bar as `picks`."""
        out = []
        for frame, (w, h, term) in self.W3_SHAPES.items():
            self.shape(w, h, term)
            for picked in picks:
                for contract in (True, False):
                    m = dict(sent_combat(OBJ_SHORT), ship={"name": name, "note": None})
                    if not contract:
                        m = dict(m, contract=None)
                    x = self.one(self.show(m, picked), "fig__name")
                    out.append(("%s %s bar=%s" % (frame, "contract" if contract else "no contract", picked), x))
        return out

    # TY-R15: the game's longest ship name (53 characters) is whole in Combat's tally in all 16 scenes, on its
    # ladder down to `--t-m`, on two lines or three only at `--t-m`, and never taller than two lines at its
    # stylesheet size. On W2's build `.fig__name` was no lead, and the name was cut in L-on, P-on and P-off both ways.
    def test_combat_s_longest_ship_name_is_whole(self):
        bad, stepped = [], 0
        for scene, x in self.ship_scenes(NET_SHIP):
            tag = "%s: %s px on %s lines, box %.1f px high, own %s, ladder %r, line %s, painted %s" % (
                scene, x["size"], x["lines"], x["height"], x["own"], x["ladder"], x["line"], x["painted"])
            ladder = [float(v) for v in x["ladder"].split()] if x["ladder"] else []
            ok = (x["role"] == "cell" and x["text"] == NET_SHIP and x["drawn"] and x["whole"] and x["across"] and not x["cut"]
                  and x["size"] in ladder and x["size"] >= x["tokens"]["m"]
                  and (x["lines"] == "2" or (x["lines"] == "3" and x["size"] == x["tokens"]["m"]))
                  and x["height"] <= 2 * x["own"] * 1.05 + 1)
            if not ok:
                bad.append(tag)
            stepped += x["size"] < x["own"]
            print("\nTY-R15 " + tag, file=sys.stderr)
        self.assertEqual(bad, [])
        self.assertGreater(stepped, 0, "the name stepped nowhere: the check proves nothing")

    # TY-R15: a ship name that fits as built keeps its size, its lines and its box (no inline size)
    def test_a_ship_name_that_fits_keeps_its_size(self):
        bad = []
        for scene, x in self.ship_scenes("Drake Corsair", picks=(False,)):
            if not (x["role"] == "cell" and x["size"] == x["own"] and x["inline"] == "" and x["lines"] == "2" and x["whole"]
                    and not x["cut"] and x["height"] <= 2 * x["own"] * 1.05 + 1):
                bad.append("%s: %s" % (scene, x))
        self.assertEqual(bad, [])

    # TY-R6: no large text is cut without a mark, in every view's fixture and the four shapes; then the
    # game's longest ship name in Combat's ship and the 46-character place in Mission's "Go next"
    def test_no_large_text_is_cut_without_a_mark(self):
        bad, looked = [], 0
        for name, shape in self.fixtures():
            looked += self.page.js("document.querySelectorAll('#view-host *').length")
            for x in self.page.js(NET_CUTS):
                if not x["marked"] and x["cls"] not in CUT_BY_DESIGN:
                    bad.append("%s %s: %s" % (name, shape, x))
        # stage TR2: the Contracts view at the design's longest values (trk_screens' a4-fullest), the four shapes
        fullest = trk_screens()["a4-fullest"][0]
        for w, h, term in SHAPES:
            self.shape(w, h, term)
            self.show(fullest)
            looked += self.page.js("document.querySelectorAll('#view-host .trk__lead *').length")
            for x in self.page.js(NET_CUTS):
                if not x["marked"] and x["cls"] not in CUT_BY_DESIGN:
                    bad.append("contracts a4-fullest %dx%d %s: %s" % (w, h, term, x))
        self.assertEqual(bad, [])
        self.assertGreater(looked, 0)
        # the net's own corpus: a cut here is a finding for the Architect (the element, shape, box, size)
        found = []
        for w, h, term in SHAPES:
            self.shape(w, h, term)
            ship = dict(sent_combat(OBJ_SHORT), ship={"name": NET_SHIP, "note": None})
            for what, model, sel in (("combat+contract", ship, ".fig__name"), ("combat", dict(ship, contract=None), ".fig__name"),
                                     ("mission", dict(sent_mission(OBJ_SHORT), go_next={"place": NET_PLACE, "sub": None}),
                                      ".where__place .clamp2")):
                self.show(model)   # each has a lead: Combat's ship name (stage W3) and Mission's current objective
                x = self.page.js("%s(document.querySelector('#view-host %s'))" % (FIT_OF, sel))
                tag = "%s %s %dx%d %s: %s" % (what, sel, w, h, term, x)
                self.assertIsNotNone(x, "drawn: " + tag)
                self.assertIn(x["text"], (NET_SHIP, NET_PLACE), tag)
                if x["wide"] or x["hidden"] >= x["lh"] / 2:
                    found.append((what, "%dx%d %s" % (w, h, term)))
                    print("\nTY-R6 net, for the Architect: " + tag, file=sys.stderr)
        self.assertEqual(set(found), NET_CORPUS_CUTS, "the net's corpus: none cut since W3 (a change is news for the Architect)")


# Plan T277 stage P5: the other views' small blocks without a plan.
# A scene's service reads the test price table (tests/prices_fixture.json since T368; PICK_ORES's note),
# and every key that carries a price or a refinery bonus is still written by the page
# hook P5_HOOK with invented figures; what the service gives whatever the price table (the view picked by
# hand, the picks posted, the place pick, Now's `picked`, Idle's "Picked" line) is the real service's.
# The hook records each new key it writes that the real model did not send (`__p5miss`), and every test
# fails on one: the hook can never stand in for a model that stopped sending a key. Keys it writes, per
# view: Now `here` (and `location` for no place); Travel `arrive`, `arrive_from`, `arrive_parts`, `dest`;
# Refinery `refine`, `refine_from`, `station`; Selling `rows`, `rows_from`, `prices_note`, `where`, `sold`;
# Salvage `sell`; Cargo `trade`, `next`; Idle none; plus, for the order of giving way only, the blocks the
# view drew before (`contract`, `controls`, `timer`, `keys`, `notes`, `lists`), which are not checked. The
# keys inside `trade` and `sell` (`trade.best`, `sell.lines`) are checked without a browser against the
# real models made with an invented price table, class SmallBlocksModelKeys (T435 FX-4); until T368 the
# scene had no price table in a worktree, and its real `trade` and `sell` were null there.
P5_HOOK = r"""
(() => {
  window.__p5 = null; window.__p5miss = []; window.__p5n = 0;
  // where a cell's text is painted, left to right (T435 fix round 2, N1): the union of its text nodes' boxes,
  // each clipped by the elements between it and the cell (the cell too) that clip what overflows them; null
  // when nothing is painted. A cell's own box can sit in its column while its text paints past it.
  window.__p5paint = (cell) => {
    let L = Infinity, R = -Infinity;
    const w = document.createTreeWalker(cell, NodeFilter.SHOW_TEXT);
    for (let n = w.nextNode(); n; n = w.nextNode()) {
      if (!n.textContent.trim()) continue;
      const rg = document.createRange();
      rg.selectNodeContents(n);
      const r = rg.getBoundingClientRect();
      if (!r.width) continue;
      let l = r.left, rt = r.right;
      for (let a = n.parentElement; a && cell.contains(a); a = a.parentElement) {
        if (getComputedStyle(a).overflowX === "visible") continue;
        const b = a.getBoundingClientRect();
        l = Math.max(l, b.left); rt = Math.min(rt, b.right);
      }
      if (rt > l) { L = Math.min(L, l); R = Math.max(R, rt); }
    }
    return L < R ? [L, R] : null;
  };
  window.__edit = (p) => {
    const e = window.__p5, bd = p && p.board;
    if (!e || !bd) return p;
    const m = bd.model;
    if (!m || m.view !== e.view) return p;
    for (const k of e.check || []) if (!(k in m) && !window.__p5miss.includes(e.view + "." + k)) window.__p5miss.push(e.view + "." + k);
    Object.assign(m, JSON.parse(JSON.stringify(e.keys || {})));
    for (const k of e.drop || []) delete m[k];
    window.__p5pl = bd.picks ? JSON.parse(JSON.stringify(bd.picks.place || null)) : undefined;   // the real service's place
    if (e.nopicks) delete bd.picks;
    else if (e.place !== undefined && bd.picks) bd.picks.place = e.place;      // a place the service cannot be brought to
    else if (e.noplace && bd.picks) {
      // no place: none in the picks block and none in the model's Picked (T435 ruling 3b: one state, not two)
      bd.picks.place = null;
      if (m.picked && typeof m.picked === "object") {
        m.picked.place = null;
        if (m.picked.ores === null || m.picked.ores === undefined) m.picked = null;
      }
    }
    if (e.board) Object.assign(bd, JSON.parse(JSON.stringify(e.board)));
    if (!e.bar && bd.view) bd.view.picked = false;          // as if the view came by itself: no hand-pick bar
    if (e.bare && bd.readouts) bd.readouts.ship = null;     // no ship band: the bare region
    window.__p5n++;
    return p;
  };
})();
"""
# The page's new blocks read back: each block's head, its words at the right, and its lines as drawn.
P5_READ = r"""
(() => {
  const host = document.getElementById("view-host");
  const vis = (n) => !!n && n.getClientRects().length > 0 && !n.closest(".is-cut");
  const txt = (n) => (n ? n.textContent.replace(/\s+/g, " ").trim() : null);
  const blocks = Array.from(host.querySelectorAll(".hblk, .refpick, .selltab")).filter(vis).map((b) => ({
    head: txt(b.querySelector(".cap")), asof: txt(b.querySelector(".asof")),
    lines: Array.from(b.querySelectorAll(".hlist > li > span, .hlist > li > .dl")).filter(vis).map(txt),
    titles: Array.from(b.querySelectorAll(".hlist > li > span")).filter(vis).map((n) => n.title || null),
    clamp: Array.from(b.querySelectorAll(".hlist > li > span")).filter(vis).map((n) => n.className),
    rows: Array.from(b.querySelectorAll(".prow, .sr--p:not(.sr--head)")).filter(vis).map((r) => Array.from(r.children).map(txt)),
    heads: Array.from(b.querySelectorAll(".sr--head > *")).map(txt), none: txt(b.querySelector(".hblk__none")) }));
  return { cls: host.className, blocks: blocks, text: txt(host), place: txt(host.querySelector(".place__name")),
           station: txt(host.querySelector(".refhero__name")), where: txt(document.querySelector("#view-host .act__where")),
           best: Array.from(host.querySelectorAll(".cargo__best > li")).filter(vis).map(txt),
           idle: Array.from(host.querySelectorAll(".idle__last .list li")).filter(vis).map((li) => [txt(li.querySelector("b")), txt(li.querySelector("span span")),
                                                                                                    li.querySelector("span span").className]),
           pick: Array.from(host.querySelectorAll(".now__place button")).filter(vis).map(txt),
           empty: [txt(host.querySelector(".empty__t")), txt(host.querySelector(".empty__sub"))],
           caption: txt(host.querySelector(".now__place > .cap")), sub: txt(host.querySelector(".now__place > .place__sub")),
           subcls: (host.querySelector(".now__place > .place__sub") || {}).className || null,
           icons: Array.from(host.querySelectorAll(".hlist > li")).filter(vis).map((li) => [txt(li),
                    (li.querySelector(":scope > svg use") || { getAttribute: () => null }).getAttribute("href")]),
           duo: (() => { const n = host.querySelector(".now__duo"); return n ? n.getClientRects().length > 0 : null; })(),
           arrive: Array.from(host.querySelectorAll(".arrive ol li")).filter(vis).map(txt),
           panes: Array.from(host.querySelectorAll(".act__ref .cap, .ref > .cap")).filter(vis).map(txt) };
})()
"""
# The NP-R39 and date checks in a region: text past its box, a date cut, a piece cut through, the view
# scrolling. A date is "in sight" when its box ends inside the box of the line that holds it; in a whole
# worded line (one span, cut with an ellipsis), when the date's text ends an ellipsis' width short of the
# span's right edge.
P5_FIT = r"""
(() => {
  const v = document.getElementById("view"), host = document.getElementById("view-host");
  const drawn = (n) => !!n && n.getClientRects().length > 0;
  const hr = host.getBoundingClientRect(), out = [], dates = [];
  for (const el of host.querySelectorAll("*")) {
    if (el.closest("svg") || !drawn(el)) continue;
    const b = el.getBoundingClientRect();
    if (b.width && (b.right > hr.right + 0.5 || b.left < hr.left - 0.5)) out.push("sideways " + el.className + ": " + el.textContent.slice(0, 40));
  }
  for (const d of host.querySelectorAll(".fdate")) {
    if (!drawn(d)) continue;
    const box = d.closest(".dl, .prow__better, .prow__fig, .sr__here, .clamp1, .hlist li, .prow");
    const r = d.getBoundingClientRect(), br = box.getBoundingClientRect();
    dates.push(d.textContent);
    if (r.right > br.right + 0.5 || r.left < br.left - 0.5) out.push("date cut: " + box.textContent);
    const at = d.closest(".dl") && d.closest(".dl").querySelector(".dl__at");
    if (at && at.getBoundingClientRect().left < r.right - 0.5) out.push("place before its date: " + box.textContent);
  }
  for (const k of host.querySelectorAll(".dl__keep, .pb__fig, .prow__fig")) {
    if (!drawn(k)) continue;
    const box = k.closest(".dl, .prow__better, .prow").getBoundingClientRect(), r = k.getBoundingClientRect();
    if (r.right > box.right + 0.5) out.push("figure cut: " + k.textContent);
  }
  const DATE = /\((Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d+\)/g;
  for (const s of host.querySelectorAll(".hlist > li > span.clamp1")) {
    if (!drawn(s) || !s.firstChild) continue;
    const text = s.textContent, sr = s.getBoundingClientRect(), cutAt = s.scrollWidth > s.clientWidth + 0.5;
    const em = parseFloat(getComputedStyle(s).fontSize);
    let m;
    while ((m = DATE.exec(text))) {
      const rg = document.createRange();
      rg.setStart(s.firstChild, m.index); rg.setEnd(s.firstChild, m.index + m[0].length);
      const r = rg.getBoundingClientRect();
      dates.push(m[0]);
      if (r.right > sr.right - (cutAt ? em : 0) + 0.5) out.push("date under the ellipsis: " + text);
    }
  }
  for (const p of host.querySelectorAll(".pieces")) {
    if (!drawn(p)) continue;
    const pr = p.getBoundingClientRect();
    for (const k of p.children) {
      const r = k.getBoundingClientRect();
      const inside = r.top >= pr.top - 0.5 && r.bottom <= pr.bottom + 0.5 && r.right <= pr.right + 0.5 && r.left >= pr.left - 0.5;
      const gone = r.top >= pr.bottom - 0.5;
      // a piece in sight is whole: inside its line's box, and its own text not wider than its box (T435 FX-6)
      if (!gone && (!inside || k.scrollWidth > k.clientWidth + 1)) out.push("piece cut through: " + k.textContent);
    }
  }
  // Selling's table rows (T435 FX-5): the three cells of a row do not overlap, and each lies inside the row,
  // both as boxes and as painted text (fix round 2, N1: a box can fit its column while its text paints past it)
  for (const row of host.querySelectorAll(".sr--p")) {
    if (!drawn(row)) continue;
    const rr = row.getBoundingClientRect(), cells = Array.from(row.children).map((c) => c.getBoundingClientRect());
    cells.forEach((c, i) => {
      if (c.left < rr.left - 0.5 || c.right > rr.right + 0.5) out.push("cell past its row: " + row.children[i].textContent);
      if (c.width && cells.slice(0, i).some((e) => e.width && c.left < e.right - 0.5)) out.push("cells overlap: " + row.textContent);
    });
    const ink = Array.from(row.children).map((c) => window.__p5paint(c));
    ink.forEach((p, i) => {
      if (!p) return;
      if (p[0] < rr.left - 0.5 || p[1] > rr.right + 0.5) out.push("text painted past its row: " + row.children[i].textContent);
      if (p[0] < cells[i].left - 0.5 || p[1] > cells[i].right + 0.5) out.push("text painted past its cell: " + row.children[i].textContent);
      if (cells.some((c, j) => j !== i && c.width && p[0] < c.right - 0.5 && c.left < p[1] - 0.5)) out.push("text painted into another cell: " + row.textContent);
    });
  }
  const scrolls = v.scrollHeight > v.clientHeight + 1 || v.scrollWidth > v.clientWidth + 1;
  const vr = v.getBoundingClientRect();
  return { problems: out, dates: dates, scrolls: scrolls, region: [Math.round(vr.width), Math.round(vr.height)],
           band: drawn(document.getElementById("band")), bar: drawn(document.getElementById("pickbar")) };
})()
"""
# The pieces of a line, each: wholly in sight, or wholly out of it (wrapped under the line's box).
P5_PIECES = r"""
(() => Array.from(document.querySelectorAll("#view-host .pieces")).filter((p) => p.getClientRects().length).map((p) => {
  const pr = p.getBoundingClientRect();
  return { title: p.title, box: pr.width, pieces: Array.from(p.children).map((k) => {
    const r = k.getBoundingClientRect();
    return { text: k.textContent, width: r.width, seen: r.top >= pr.top - 0.5 && r.bottom <= pr.bottom + 0.5 && r.right <= pr.right + 0.5,
             gone: r.top >= pr.bottom - 0.5 };
  }) };
}))()
"""
# The order of giving way (NP-R22): which of the view's new blocks and of what it drew before are cut.
P5_CUTS = r"""
((sel) => {
  const host = document.getElementById("view-host");
  const all = Array.from(host.querySelectorAll("[data-cut]"));
  const isNew = (n) => n.matches(sel);
  const cutNow = (n) => n.classList.contains("is-cut") || !!n.parentElement.closest(".is-cut");
  return { fresh: all.filter(isNew).map((n) => [n.className, cutNow(n)]),
           old: all.filter((n) => !isNew(n) && !n.closest(sel)).map((n) => [n.className + " @" + n.dataset.cut, cutNow(n)]),
           here: (() => { const n = host.querySelector(".hblk--here"); return n ? cutNow(n) : null; })(),
           picked: (() => { const n = host.querySelector(".hblk--picked"); return n ? cutNow(n) : null; })(),
           over: document.getElementById("view").classList.contains("is-over") };
})
"""
# Refinery's table rows (T435 FX-1): each row's state and where it ends, the "+N more" line, the region.
P5_ROWS = r"""
(() => {
  const v = document.getElementById("view"), vr = v.getBoundingClientRect(), host = document.getElementById("view-host");
  const pane = host.querySelector(".refpick");
  if (!pane) return null;
  const more = pane.querySelector(".prow__more");
  return { over: v.classList.contains("is-over"), sh: v.scrollHeight, ch: v.clientHeight, bottom: vr.bottom, height: vr.height,
           rows: Array.from(pane.querySelectorAll(".prow")).map((r) => ({ drawn: r.getClientRects().length > 0,
                   bottom: r.getBoundingClientRect().bottom, counted: r.dataset.row !== undefined, two: !!r.querySelector(".prow__better") })),
           more: more ? { text: more.textContent.trim(), box: more.getClientRects().length > 0, parent: more.parentNode === pane.querySelector(".prow").parentNode } : null,
           better: Array.from(pane.querySelectorAll(".prow__better")).map((n) => n.textContent.replace(/\s+/g, " ").trim()),
           old: Array.from(host.querySelectorAll("[data-cut]")).filter((n) => !n.closest(".refpick")).map((n) => [n.className + " @" + n.dataset.cut, n.classList.contains("is-cut")]) };
})()
"""
# Selling's table (T435 FX-5): each drawn row's three cells' boxes, the row's box, the heads.
P5_COLS = r"""
(() => {
  const host = document.getElementById("view-host"), box = (n) => { const r = n.getBoundingClientRect(); return [r.left, r.right]; };
  const rows = Array.from(host.querySelectorAll(".sr--p")).filter((r) => r.getClientRects().length > 0);
  return rows.map((r) => ({ head: r.classList.contains("sr--head"), row: box(r), cells: Array.from(r.children).map(box),
                            paint: Array.from(r.children).map((c) => window.__p5paint(c)),       // fix round 2, N1
                            text: r.textContent.replace(/\s+/g, " ").trim() }));
})()
"""
# a running refinery order for the hero (T435 FX-1): the model's timer shape, ready in 90 minutes
def p5_order(n=0):
    now = int(time.time() * 1000)
    return {"id": "p5-%d" % n, "kind": "refinery", "label": "Refinery order %d" % n, "where": "here", "where_short": "here",
            "text": "ready at 6:40 PM", "state": "running", "started_ms": now - 600000, "ready_ms": now + 5400000 + n * 60000, "source": "log"}


P5_LONG = "MIC-L1 Shallow Frontier Station"
P5_REF = ("Refinery: Laranite +3% (Oct 24)", ", Titanium -2% (Nov 2)")
P5_HERE = {"place": "Lyria", "from": "pick",
           "lines": ["Rocks here: Iron, Quartz, Laranite", "".join(P5_REF), "Buys Titanium at 9,400 (Nov 26)", "Buys Laranite at 30,200 (Nov 26)"],
           "parts": [None, list(P5_REF), None, None]}
P5_PIECES_LINE = ("Refinery best: Hephaestanite +12% (Oct 24)", ", Recycled Material Composite -12% (Nov 22)", ", Laranite +1% (Nov 5)")
# T435 FX-6: a line too long for Here's line box in every frame (763 px at most), so that its last pieces wrap out of
# sight there: a piece that shrinks instead (the review's M5b) is caught in the four frames too
P5_PIECES_LONG = P5_PIECES_LINE + (", Quantainium -3% (Nov 9)", ", Taranite +2% (Nov 12)", ", Bexalite -1% (Nov 14)")
# two pieces that fit Here's line in portrait (763 px in the frame's layout, measured) and not in a narrower
# landscape window (672 px at 1400x900 with the terminal's column on); invented names, long on purpose
P5_TWO_PIECES = ("Refinery best: Hephaestanite +12% (Oct 24)", ", Recycled Material Composite Hull Plating -12% (Nov 22)")
P5_ARRIVE = ["Titanium: 10% of rocks here", "Laranite: 28% of rocks here", "Hephaestanite: not in this spot's rock mix",
             "Refinery: Laranite +3%, Titanium -2% (Oct 24)", "Buys Titanium at 9,400 (Nov 26)"]
P5_DEST = {"short": "Lyria", "name": "Lyria", "sub": "ArcCorp · Stanton"}
P5_REFINE = [{"ore": "Laranite", "bonus": "+3%", "date": "Oct 24", "positive": True, "better": {"at": "ARC-L2", "bonus": "+7%", "date": "Nov 17"}},
             {"ore": "Titanium", "bonus": None, "date": None, "positive": None, "better": {"at": "ARC-L2", "bonus": "+5%", "date": "Nov 17"}}]
P5_EIGHT = [{"ore": o, "bonus": "+%d%%" % (9 - i), "date": "Nov %d" % (10 + i), "positive": True, "better": None}
            for i, o in enumerate(["Hephaestanite", "Quantainium", "Bexalite", "Taranite", "Borase", "Laranite", "Agricium", "Titanium"])]
P5_STATION = {"short": "ARC-L1", "name": "ARC-L1 Wide Forest Station"}
P5_FLAT = "flat price at any quality"
# T435 FX-1, FX-2: six picked ores (picks.max_ores), each with a better station of the longest name, and the
# eight best bonuses here (MAX_PLACE_ROWS), every one carrying `better` as the service sends it
P5_SIX = [{"ore": o, "bonus": "+%d%%" % (6 - i), "date": "Oct %d" % (20 + i), "positive": True,
           "better": {"at": P5_LONG, "bonus": "+%d%%" % (12 - i), "date": "Nov %d" % (10 + i)}}
          for i, o in enumerate(["Hephaestanite", "Quantainium", "Bexalite", "Taranite", "Borase", "Laranite"])]
P5_EIGHT_BETTER = [dict(x, better={"at": "ARC-L2", "bonus": "+12%", "date": "Nov 17"}) for x in P5_EIGHT]
P5_DONE = [{"text": "Collected the Laranite order", "count": 1}, {"text": "Collected the Titanium order", "count": 2}]
P5_PRICES_NOTE = "No price table on this PC: prices here and elsewhere are not known."


def p5_sell_row(what, here, here_date, best, best_date, at):
    return {"what": what, "scu": None, "quality": None, "price": None, "uex": here, "uex_date": here_date, "value": None,
            "best": {"price": best, "at": at, "date": best_date} if best else None, "note": P5_FLAT if here else None}


P5_SELL_PICKS = [p5_sell_row("Laranite", "30,200", "Nov 26", "31,000", "Nov 26", "Area 18"),
                 p5_sell_row("Titanium", "9,400", "Nov 24", "11,200", "Nov 26", "Area 18")]
P5_SELL_PLACE = [p5_sell_row(w, "{:,}".format(30000 - 3000 * i), "Nov %d" % (20 + i), "{:,}".format(31000 - 3000 * i), "Nov 26", P5_LONG)
                 for i, w in enumerate(["Hephaestanite", "Quantainium", "Bexalite", "Taranite", "Borase", "Laranite", "Agricium", "Titanium"])]
P5_SOLD = [{"text": "Laranite · 3.4 SCU", "time": "4:10 PM"}]
P5_SALVAGE = {"title": "Sell", "asof": "best in Stanton", "rows": [], "foot": None,
              "lines": ["Recycled Material Composite 7,700 (Nov 26) at Area 18", "Construction Materials 12,000 (Nov 25) at " + P5_LONG]}
P5_BOUGHT = "Bought 24 SCU of Agricium at 1,200 (4:02 PM)"
P5_BEST = [{"at": "Area 18", "price": "1,650", "date": "Nov 26", "gain": "+10,800"}, {"at": "ARC-L1", "price": "1,610", "date": "Nov 25", "gain": "+9,800"},
           {"at": P5_LONG, "price": "1,590", "date": "Nov 26", "gain": "+9,400"}]
P5_TRADE = {"bought": P5_BOUGHT, "sell": None, "best": P5_BEST}     # Cargo's `trade`, checked by SmallBlocksModelKeys
P5_NOTES = ["A note from the plan with words enough to fill its line %d" % i for i in range(4)]
P5_CHECK = {"now": ["here", "picked"], "travel": ["arrive", "arrive_from", "arrive_parts"], "refinery": ["refine", "refine_from", "station"],
            "selling": ["rows", "rows_from", "prices_note"], "salvage": ["sell"], "cargo": ["trade"], "idle": ["lists"]}
# Frames and regions: the region each screen is met in (governing) and its tightest
P5_GOVERN = {"now": (False, False), "travel": (False, False), "salvage": (False, False), "cargo": (False, False),
             "refinery": (True, False), "selling": (True, False), "idle": (True, False)}        # (bare, bar)
P5_TIGHT = {k: (bare, True) for k, (bare, bar) in P5_GOVERN.items()}


@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class SmallBlocksInTheBrowser(_StreamPage, unittest.TestCase):
    """The small blocks of Now, Travel, Refinery, Selling, Salvage, Cargo and Idle (plan T277 §4.5 and
    §4.6, stage P5): one service on run_a.log at the arrival at ARC-L4 in the Golem, with no
    plan, a played stream, Laranite 600+ and Titanium picked and Lyria picked as the place. Each view is
    picked by hand and drawn as if it came by itself (no hand-pick bar) unless a test asks for the bar;
    P5_HOOK writes the keys the service cannot give here (the top of this section)."""

    @classmethod
    def setUpClass(cls):
        cls.scene = Scene("run_a.log", until=SCAN_UNTIL, plan=PICK_NO_PLAN, terminal=True, stream=True, settings=CONTROLS_SHOWN)
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = Edge(find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page("about:blank", before=(GUARD, EDIT, P5_HOOK))
        cls.addClassCleanup(cls.page.close)
        cls.page.call("Page.navigate", {"url": cls.scene.url})
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait')", 20):
            raise AssertionError("the page drew nothing")
        cls.speed = 500
        cls.shown = None
        cls.page.js("window.scdash.post('/api/picks/ores', %s)" % json.dumps({"ores": [{"ore": "Laranite", "min_quality": 600},
                                                                                       {"ore": "Titanium", "min_quality": None}]}))
        cls.page.js("window.scdash.post('/api/picks/place', {spot: 'lyria'})")

    @classmethod
    def tearDownClass(cls):
        try:
            cls.page.js("window.__p5 = null; window.scdash.post('/api/view/live', {})")
        except Exception:
            pass

    def tearDown(self):
        self.assertEqual(self.page.js("window.__p5miss"), [], "a key the hook writes is missing from the real model")

    # --- helpers
    def draw(self, view, keys=None, govern=None, bar=None, bare=None, **opt):
        """The view drawn from the real model with `keys` written over it, in its governing region (else
        `bare` and `bar` as given); returns P5_READ."""
        if view == "now":                   # the sample's place has services (T1079): test_page_shops.py's matter, not these blocks'
            keys = dict({"site": None}, **(keys or {}))
        g_bare, g_bar = govern or P5_GOVERN[view]
        spec = dict(view=view, keys=keys or {}, check=[k for k in (keys or {}) if k in P5_CHECK[view]],
                    bar=g_bar if bar is None else bar, bare=g_bare if bare is None else bare, **opt)
        self.page.js("window.__p5 = %s" % json.dumps(spec))
        if type(self).shown != view:
            self.page.js("window.scdash.post('/api/view', {view: %s})" % json.dumps(view))
            type(self).shown = view
        band = "(document.getElementById('band').getClientRects().length > 0) === %s" % json.dumps(not spec["bare"])
        for _ in range(3):                  # the band can need a second message of the stream to show
            n = self.page.js("window.__p5n")
            type(self).speed += 1
            self.scene.stream.seat(speed=float(self.speed), power=_power_all())
            self.assertTrue(self.page.wait("window.__p5n > %d && document.getElementById('view-host').className === 'v v--%s'" % (n, view), 20),
                            "the view %s drawn" % view)
            if self.page.wait(band, 3):
                break
        time.sleep(0.5)
        return self.page.js(P5_READ)

    def block(self, read, head):
        got = [b for b in read["blocks"] if b["head"] == head]
        self.assertEqual(len(got), 1, "one block %r in %s" % (head, [b["head"] for b in read["blocks"]]))
        return got[0]

    def heads(self, read):
        return [b["head"] for b in read["blocks"]]

    # --- the design's states, view by view, read back
    def test_now(self):
        r = self.draw("now", {"here": P5_HERE})
        here, picked = self.block(r, "Here"), self.block(r, "Picked")
        self.assertEqual(here["asof"], "Lyria · picked by hand")
        self.assertEqual(here["lines"], P5_HERE["lines"], "all four lines, the one with pieces too")
        self.assertEqual(here["titles"][1], P5_HERE["lines"][1])
        self.assertEqual(picked["lines"][0], "Laranite 600+, Titanium", "the real service's picks")
        self.assertTrue(picked["lines"][1].startswith("Place: Lyria (picked "), picked)
        self.assertEqual(picked["clamp"], ["clamp2", "clamp1"])
        self.assertTrue(picked["asof"], "Picked's time")
        self.assertEqual(self.heads(r)[:2], ["Here", "Picked"])
        self.assertNotIn("No plan loaded", r["text"])
        # no place known: "Place not known" and a way to pick one, which opens the chooser
        r = self.draw("now", {"here": None, "location": None}, noplace=True)
        self.assertEqual((r["caption"], r["place"], r["pick"]), ("Place", "Place not known", ["Pick a place"]))
        self.assertEqual(self.heads(r), ["Picked"])
        # T435 ruling 3b: no place in the picks block is no place in Picked either: the ores line alone
        lines = self.block(r, "Picked")["lines"]
        self.assertFalse([x for x in lines if x.startswith("Place:")], "no line starting \"Place:\": %s" % lines)
        self.assertEqual(lines, ["Laranite 600+, Titanium"])
        self.page.js("document.querySelector('#view-host .now__place button').click()")
        self.assertTrue(self.page.wait("!document.getElementById('layer').hidden && document.getElementById('layer').textContent.includes('Pick a place')", 10),
                        "the chooser opens")
        self.page.js("Array.from(document.querySelectorAll('#layer button')).find((b) => b.textContent.trim() === 'Back').click()")
        self.assertTrue(self.page.wait("document.getElementById('layer').hidden", 10), "Back closes it")
        # a place with nothing to say, nothing picked: the place alone
        r = self.draw("now", {"here": None, "picked": None})
        self.assertEqual(self.heads(r), [])
        self.assertTrue(r["place"])
        self.assertNotIn("No plan loaded", r["text"])
        # nothing picked: no Picked block
        r = self.draw("now", {"here": P5_HERE, "picked": None})
        self.assertEqual(self.heads(r), ["Here"])
        # the plan's `here` is drawn as built, with its own shape
        r = self.draw("now", {"here": {"place": "Lyria", "do": "Mine the Laranite rocks by the station", "run": "Run B"}})
        self.assertNotIn("Here", self.heads(r))
        self.assertIn("Mine the Laranite rocks by the station", r["text"])
        # an older service (no `picks`, none of the new keys) and nothing else on the view: "No plan loaded"
        r = self.draw("now", {"contract": None, "timer": None, "materials": None, "next": None, "steps": []}, drop=["here", "picked"],
                      nopicks=True, board={"plan": {"loaded": False}, "timers": []})
        self.assertIn("No plan loaded", r["text"])
        self.assertEqual(self.heads(r), [])

    def test_now_lead(self):
        """T435 ruling P1: Now's lead with no plan, read back row by row (caption, name, the line under it)."""
        lead = lambda r: (r["caption"], r["place"], r["sub"])
        # the log names the place: "You are at", as built
        r = self.draw("now", {"here": None, "location": {"name": "Lyria", "short": "Lyria", "body": "ArcCorp"}})
        self.assertEqual(lead(r), ("You are at", "Lyria", "Near ArcCorp"))
        # no place from the log; the place picked by hand through the real service (setUpClass): its name, then
        # its system and "picked by hand"
        r = self.draw("now", {"here": None, "location": None})
        pl = self.page.js("window.__p5pl")
        self.assertEqual((pl["from"], pl["name"], pl["system"]), ("pick", "Lyria", "Stanton"), "the real service's place pick")
        self.assertEqual(lead(r), ("Place", "Lyria", "Stanton · picked by hand"))
        self.assertIn("clamp1", r["subcls"])
        self.assertEqual(r["pick"], [], "no button with a place")
        # one of the two alone, and neither: no line under the name
        some = {"spot": "somewhere", "name": "Somewhere", "system": None, "from": "plan", "text": None}
        r = self.draw("now", {"here": None, "location": None}, place=some)
        self.assertEqual(lead(r), ("Place", "Somewhere", "from the plan"))
        r = self.draw("now", {"here": None, "location": None}, place=dict(some, system="Pyro", **{"from": None}))
        self.assertEqual(lead(r), ("Place", "Somewhere", "Pyro"))
        r = self.draw("now", {"here": None, "location": None}, place=dict(some, **{"from": None}))
        self.assertEqual(lead(r), ("Place", "Somewhere", None))
        # a spot with no name, and no place at all: "Place not known" and the button
        r = self.draw("now", {"here": None, "location": None}, place=dict(some, name=None))
        self.assertEqual((lead(r), r["pick"]), (("Place", "Place not known", "Pick a place"), ["Pick a place"]))
        r = self.draw("now", {"here": None, "location": None}, noplace=True)
        self.assertEqual((lead(r), r["pick"]), (("Place", "Place not known", "Pick a place"), ["Pick a place"]))
        # an older service (no `picks`): as built, "Where" and the strip's words or "Not known yet"
        r = self.draw("now", {"here": None, "location": None}, drop=["picked"], nopicks=True)
        self.assertEqual(r["caption"], "Where")
        self.assertTrue(r["place"])
        self.assertIsNone(r["sub"])

    def test_travel(self):
        r = self.draw("travel", {"arrive": P5_ARRIVE, "arrive_from": "place", "arrive_parts": [None] * 5, "dest": P5_DEST, "legs": []})
        b = self.block(r, "On arrival")
        self.assertEqual((b["asof"], b["lines"]), ("Lyria", P5_ARRIVE))
        self.assertEqual(r["arrive"], [], "not the plan's list")
        r = self.draw("travel", {"arrive": [], "arrive_from": None, "arrive_parts": [], "dest": P5_DEST, "legs": []})
        self.assertEqual(self.heads(r), [])
        r = self.draw("travel", {"arrive": ["Refuel at the station"], "arrive_from": "plan", "arrive_parts": [None], "dest": P5_DEST, "legs": []})
        self.assertEqual((self.heads(r), r["arrive"]), ([], ["Refuel at the station"]), "the plan's list as built")

    def test_refinery(self):
        r = self.draw("refinery", {"refine": P5_REFINE, "refine_from": "picks", "station": P5_STATION})
        b = self.block(r, "Your picked ores")
        self.assertEqual(b["asof"], "bonuses crowd-reported")
        self.assertEqual(b["rows"], [["Laranite", "+3% (Oct 24)", "better: ARC-L2 +7% (Nov 17)"], ["Titanium", "", "best: ARC-L2 +5% (Nov 17)"]])
        self.assertEqual(r["station"], "ARC-L1")
        for bad in ("+0%", "no report", "–"):
            self.assertNotIn(bad, " ".join(" ".join(x) for x in b["rows"]))
        r = self.draw("refinery", {"refine": P5_EIGHT, "refine_from": "place", "station": P5_STATION})
        b = self.block(r, "Best bonuses here")
        self.assertEqual([x[:2] for x in b["rows"]], [[x["ore"], "%s (%s)" % (x["bonus"], x["date"])] for x in P5_EIGHT])
        noplace = [dict(x, bonus=None, date=None) for x in P5_REFINE]
        r = self.draw("refinery", {"refine": noplace, "refine_from": "picks", "station": {}}, govern=(True, True))
        self.assertEqual(r["station"], "?")
        self.assertEqual([x[2] for x in self.block(r, "Your picked ores")["rows"]], ["best: ARC-L2 +7% (Nov 17)", "best: ARC-L2 +5% (Nov 17)"])
        r = self.draw("refinery", {"refine": [{"ore": "Laranite", "bonus": "+3%", "date": "2026-10-24", "positive": True}], "refine_from": "plan",
                                   "station": P5_STATION})
        self.assertEqual(self.heads(r), [])
        self.assertIn("Refine here", r["panes"], "the plan's list as built")

    def test_selling(self):
        r = self.draw("selling", {"rows": P5_SELL_PICKS, "rows_from": "picks", "prices_note": None, "sold": P5_SOLD, "total": None})
        b = self.block(r, "Your picked ores")
        self.assertEqual((b["asof"], b["heads"]), (P5_FLAT, ["What", "Here", "Best elsewhere"]))
        self.assertEqual(b["rows"], [["Laranite", "30,200 (Nov 26)", "best 31,000 (Nov 26) at Area 18"],
                                     ["Titanium", "9,400 (Nov 24)", "best 11,200 (Nov 26) at Area 18"]])
        self.assertIn("Sold here this session", r["panes"], "the logged sale under the picks' rows")
        self.assertLess(r["text"].index("Your picked ores"), r["text"].index("Sold here this session"))
        r = self.draw("selling", {"rows": P5_SELL_PLACE, "rows_from": "place", "prices_note": None, "sold": P5_SOLD, "total": None})
        b = self.block(r, "This terminal pays most for")
        self.assertEqual([x[0] for x in b["rows"]], [x["what"] for x in P5_SELL_PLACE][:len(b["rows"])])
        self.assertGreaterEqual(len(b["rows"]), 4)
        r = self.draw("selling", {"rows": P5_SELL_PICKS, "rows_from": "picks", "sold": P5_SOLD, "total": None,
                                  "prices_note": "No price table on this PC: prices here and elsewhere are not known."})
        b = self.block(r, "Your picked ores")
        self.assertEqual((b["none"], b["rows"], b["asof"]), ("No price table on this PC: prices here and elsewhere are not known.", [], None))
        nowhere = [dict(x, uex=None, uex_date=None, note=None) for x in P5_SELL_PICKS]
        r = self.draw("selling", {"rows": nowhere, "rows_from": "picks", "prices_note": None, "sold": [], "total": None, "where": None})
        self.assertEqual(r["where"], "?")
        self.assertEqual([x[1] for x in self.block(r, "Your picked ores")["rows"]], ["", ""], "no price here: the cell is empty")
        r = self.draw("selling", {"rows": [dict(P5_SELL_PICKS[0], scu="3", price="30,000", value="90,000")], "rows_from": "plan",
                                  "prices_note": None, "sold": [], "total": "90,000 aUEC"})
        self.assertNotIn("Your picked ores", self.heads(r))
        self.assertIn("The plan's sell list here", r["text"], "the plan's rows as built")

    # T368 (from T365's run of Dec 5, before P5): Selling's hero, "The plan's sell list here" with "N lines at the
    # plan's prices", is drawn for `rows_from` "plan" alone. Rows from the price table ("picks", "place") are
    # headed by their table (PLAN T277 §4.5) and nothing on the view speaks of the plan; with
    # `rows_from` null (no rows) there is no hero and no table. One case per value of `rows_from` (STATE.md).
    def test_sellings_hero_by_rows_from(self):
        hero = "(() => { const n = document.querySelector('#view-host .sellhero'); return n ? n.textContent : null; })()"
        plan = [dict(x, scu="3", price="30,000", value="90,000") for x in P5_SELL_PICKS]
        for rows_from, rows, total, head in (("plan", plan, "180,000 aUEC", None),
                                             ("picks", P5_SELL_PICKS, None, "Your picked ores"),
                                             ("place", P5_SELL_PLACE, None, "This terminal pays most for"),
                                             (None, [], None, None)):
            with self.subTest(rows_from=rows_from):
                r = self.draw("selling", {"rows": rows, "rows_from": rows_from, "prices_note": None, "sold": P5_SOLD,
                                          "total": total})
                got = self.page.js(hero)
                tables = [h for h in ("Your picked ores", "This terminal pays most for") if h in self.heads(r)]
                if rows_from == "plan":
                    self.assertIsNotNone(got, "the plan's hero")
                    self.assertIn("The plan's sell list here", got)
                    self.assertIn("2 lines at the plan's prices", got)
                    self.assertIn("180,000", got)
                    self.assertEqual(tables, [])
                else:
                    self.assertIsNone(got, "no hero for rows that are not the plan's")
                    self.assertNotIn("plan's", r["text"], "nothing speaks of the plan")
                    self.assertEqual(tables, [head] if head else [])

    def test_salvage(self):
        r = self.draw("salvage", {"sell": P5_SALVAGE})
        b = self.block(r, "Sell")
        self.assertEqual((b["asof"], b["lines"]), ("best in Stanton", P5_SALVAGE["lines"]))
        r = self.draw("salvage", {"sell": None})
        self.assertEqual(self.heads(r), [])
        r = self.draw("salvage", {"sell": {"title": "Sell at", "rows": [{"what": "RMC", "note": "Area 18", "price": "7,700"}], "foot": None}})
        self.assertEqual(self.heads(r), [])
        self.assertIn("Sell at", r["panes"], "the plan's pane as built")

    def test_cargo(self):
        trade = P5_TRADE
        r = self.draw("cargo", {"trade": trade, "next": None, "this_stop": None})
        self.assertEqual(r["best"], ["Sells best: 1,650 (Nov 26), about +10,800 at Area 18", "1,610 (Nov 25), about +9,800 at ARC-L1",
                                     "1,590 (Nov 26), about +9,400 at " + P5_LONG])
        self.assertIn(P5_BOUGHT, r["text"])
        self.assertLess(r["text"].index(P5_BOUGHT), r["text"].index("Sells best:"), "under the Bought line")
        r = self.draw("cargo", {"trade": dict(trade, best=[dict(x, gain=None) for x in P5_BEST]), "next": None, "this_stop": None})
        self.assertEqual(r["best"][0], "Sells best: 1,650 (Nov 26) at Area 18")
        self.assertFalse(any("about" in x for x in r["best"]))
        r = self.draw("cargo", {"trade": dict(trade, best=None), "next": None, "this_stop": None})
        self.assertEqual(r["best"], [])
        # the Bought line in the Trade pane (a next step leads): the lines under it there
        r = self.draw("cargo", {"trade": trade, "next": "Fly to Area 18 and sell the Agricium", "this_stop": None})
        self.assertEqual(len(r["best"]), 3)
        self.assertLess(r["text"].index(P5_BOUGHT), r["text"].index("Sells best:"))

    def test_idle(self):
        r = self.draw("idle")
        picked = [x for x in r["idle"] if x[0] == "Picked"]
        self.assertEqual(len(picked), 1, r["idle"])
        self.assertTrue(picked[0][1].startswith("Laranite 600+, Titanium · place: Lyria (picked "), picked)
        self.assertIn("clamp2", picked[0][2])
        try:
            self.page.js("window.scdash.post('/api/picks/ores', {ores: []})")
            self.page.js("window.scdash.post('/api/picks/place', {spot: null})")
            time.sleep(0.5)
            r = self.draw("idle")
            self.assertEqual([x for x in r["idle"] if x[0] == "Picked"], [], "nothing picked: no line")
        finally:
            self.page.js("window.scdash.post('/api/picks/ores', %s)" % json.dumps({"ores": [{"ore": "Laranite", "min_quality": 600},
                                                                                             {"ore": "Titanium", "min_quality": None}]}))
            self.page.js("window.scdash.post('/api/picks/place', {spot: 'lyria'})")
            time.sleep(0.5)

    # --- T435 fix round 1
    def ref_rows(self, rows, frm, station=P5_STATION, extra=None, bar=True):
        """Refinery from the tables with a running order in the hero, bare (with the bar unless told);
        returns (P5_READ, P5_ROWS)."""
        keys = dict({"refine": rows, "refine_from": frm, "station": station, "timers": [p5_order()], "leave": [], "done_here": [],
                     "note": None, "sold_ore": False}, **(extra or {}))
        r = self.draw("refinery", keys, bare=True, bar=bar)
        return r, self.page.js(P5_ROWS)

    def rows_hold(self, g, tag):
        """FX-1's checks on one drawing of Refinery's table rows; returns (problems, how many rows are cut)."""
        bad = []
        if g["over"]:
            bad.append(tag + ": the view is over")
        if g["sh"] > g["ch"] + 1:
            bad.append("%s: the view scrolls (%d > %d)" % (tag, g["sh"], g["ch"]))
        drawn = [x["drawn"] for x in g["rows"]]
        bad += ["%s: row %d ends past the region (%.1f > %.1f)" % (tag, i + 1, x["bottom"], g["bottom"])
                for i, x in enumerate(g["rows"]) if x["drawn"] and x["bottom"] > g["bottom"] + 0.5]
        if not all(drawn[:3]):
            bad.append("%s: rows one to three not all drawn: %s" % (tag, drawn))
        k = drawn.index(False) if False in drawn else len(drawn)
        if any(drawn[k:]):
            bad.append("%s: a row drawn after a cut one: %s" % (tag, drawn))
        n = len(drawn) - k
        more = g["more"] or {}
        if not more.get("parent"):
            bad.append(tag + ": no \"+N more\" line beside the rows")
        elif n and (more["text"], more["box"]) != ("+ %d more" % n, True):
            bad.append("%s: %d cut, the line reads %r" % (tag, n, more))
        elif not n and more["box"]:
            bad.append("%s: none cut, the line has a box (%r)" % (tag, more["text"]))
        return bad, n

    def test_refinery_rows_give_way(self):
        """T435 FX-1 (ruling 1a): the table's rows after the third are counted rows, the last first, each whole."""
        bad, seen = [], {}
        nobonus = [dict(x, bonus=None, date=None, positive=None) for x in P5_SIX]
        try:
            for w, hh, term in FOUR_SHAPES:
                self.shape(w, hh, term)
                for name, rows, frm, st, bars in (("six", P5_SIX, "picks", P5_STATION, (False, True)),
                                                  ("eight", P5_EIGHT_BETTER, "place", P5_STATION, (False, True)),
                                                  ("nostation", nobonus, "picks", {}, (True,))):
                    for bar in bars:
                        tag = "%s %s %dx%d %s" % (name, "bare+bar" if bar else "bare", w, hh, term)
                        r, g = self.ref_rows(rows, frm, st, bar=bar)
                        self.assertEqual(len(g["rows"]), len(rows), tag)
                        if name == "nostation":
                            self.assertEqual(r["station"], "?", tag)
                            self.assertTrue(all(x.startswith("best: ") for x in g["better"]), g["better"])
                        got, n = self.rows_hold(g, tag)
                        bad += got
                        seen[tag] = (round(g["height"]), n)
        finally:
            self.shape(1080, 1920, "on")
        self.assertEqual(bad, [], seen)

    def test_refinery_rows_go_before_the_panes(self):
        """T435 FX-1: with two other orders and two "Completed here" lines, from the frame's region down to its
        tightest in 20 px steps, the rows hold at every step; in portrait, where the panes stand in one column,
        at the largest height where anything is cut only counted rows are cut."""
        extra = {"timers": [p5_order(0), p5_order(1), p5_order(2)], "done_here": P5_DONE}
        bad, seen, cut_seen = [], {}, set()
        try:
            for w, hh, term in FOUR_SHAPES:
                for name, rows, frm in (("six", P5_SIX, "picks"), ("eight", P5_EIGHT_BETTER, "place")):
                    self.shape(w, hh, term)
                    g = self.ref_rows(rows, frm, extra=extra, bar=True)[1]
                    tight = g["height"]
                    bad += self.rows_hold(g, "%s %dx%d %s, the tightest region (%d)" % (name, w, hh, term, round(tight)))[0]
                    self.ref_rows(rows, frm, extra=extra, bar=False)
                    steps, hgt = [], hh
                    while True:
                        self.shape(w, hgt, term)
                        g = self.page.js(P5_ROWS)
                        if g["height"] < tight - 0.5:
                            break
                        tag = "%s %dx%d %s at %d (region %d)" % (name, w, hh, term, hgt, round(g["height"]))
                        got, n = self.rows_hold(g, tag)
                        bad += got
                        steps.append((hgt, round(g["height"]), n, [x[0] for x in g["old"] if x[1]]))
                        hgt -= 20
                    seen["%s %dx%d %s" % (name, w, hh, term)] = (round(tight), steps)
                    first = next((s for s in steps if s[2] or s[3]), None)
                    if w == 1080 and first is not None:
                        cut_seen.add(term)
                        if first[3]:
                            bad.append("%s %s at %d: a pane went with the rows (%d cut): %s" % (name, term, first[0], first[2], first[3]))
            # the portrait check is not empty: in each portrait frame something was cut at some step (eight
            # one-line rows can all fit with the band on; six two-line rows cannot)
            self.assertEqual(cut_seen, {"on", "off"}, seen)
            # fix round 2, N2: the rows are counted, not fresh (ruling 1a): in the fit's second pass a counted row
            # comes back while the level-5 pane stays cut. Six rows, landscape with the column on (at 1060 px) and
            # portrait with the band off (at 1900 px): a step where the pane is cut and fewer rows are cut than at
            # the first step that cut any (a fresh row would stay cut while anything older stays dropped)
            for key in ("six 1920x1080 on", "six 1080x1920 off"):
                steps = seen[key][1]
                first = next((s for s in steps if s[2] or s[3]), None)
                self.assertTrue(first and any(any(o.endswith("@5") for o in s[3]) and s[2] < first[2] for s in steps),
                                "%s: a counted row comes back while the pane stays cut: %s" % (key, steps))
        finally:
            self.shape(1080, 1920, "on")
            if os.environ.get("SCDASH_P5_LOG"):
                with open(os.environ["SCDASH_P5_LOG"], "a", encoding="utf-8") as fh:
                    fh.write(json.dumps({"test": "rows_go_before_the_panes", "seen": seen}) + "\n")
        self.assertEqual(bad, [], seen)

    def test_refinery_better_only_on_picks(self):
        """T435 FX-2 (ruling 1b): no "better" line on "Best bonuses here", whatever the rows carry."""
        self.ref_rows(P5_EIGHT_BETTER, "place", bar=False)
        self.assertEqual(self.page.js(P5_ROWS)["better"], [], "no better line on the place rows")
        self.ref_rows(P5_REFINE, "picks", bar=False)
        self.assertEqual(self.page.js(P5_ROWS)["better"], ["better: ARC-L2 +7% (Nov 17)", "best: ARC-L2 +5% (Nov 17)"])

    def test_cargo_s_empty_list_takes_no_room(self):
        """T435 FX-3: with all three "Sells best" lines cut, the lead block is as high as with no `best`; and at
        1080x1460 with the band on, in a seat, the review's case keeps its contract card."""
        hgt = lambda: self.page.js("document.querySelector('#view-host .cargo__lead').getBoundingClientRect().height")
        crowd = self.crowded("cargo")
        try:
            self.shape(1080, 1920, "on")
            self.draw("cargo", crowd)
            at = None
            for hh in range(1920, 1139, -20):
                self.shape(1080, hh, "on")
                if self.page.js("Array.from(document.querySelectorAll('#view-host .cargo__best > li')).every((n) => n.classList.contains('is-cut'))"):
                    at = hh
                    break
            self.assertIsNotNone(at, "a height where all three lines are cut")
            with_best = hgt()
            self.draw("cargo", dict(crowd, trade=dict(P5_TRADE, best=None)))
            self.assertAlmostEqual(with_best, hgt(), delta=0.5, msg="the lead block at 1080x%d" % at)
            self.shape(1080, 1460, "on")
            self.draw("cargo", crowd)
            self.assertTrue(self.page.js("(() => { const n = document.querySelector('#view-host .act__main'); "
                                         "return !!n && n.getClientRects().length > 0 && !!n.querySelector('.contract__head'); })()"),
                            "the contract card is drawn at 1080x1460")
        finally:
            self.shape(1080, 1920, "on")

    def test_selling_s_here_column(self):
        """T435 FX-5: the Here column is as wide as its widest cell, for the whole table."""
        bad = []
        try:
            for w, hh, term in FOUR_SHAPES:
                self.shape(w, hh, term)
                for bar in (False, True):
                    tag = "%dx%d %s %s" % (w, hh, term, "bare+bar" if bar else "bare")
                    self.draw("selling", self.longest("selling"), bare=True, bar=bar)
                    rows = self.page.js(P5_COLS)
                    data = [x for x in rows if not x["head"]]
                    if not data:
                        bad.append(tag + ": no row drawn")
                        continue
                    for x in data:
                        (l0, r0), (l1, r1), (l2, r2) = x["cells"]
                        if not (l1 >= r0 - 0.5 and l2 >= r1 - 0.5):
                            bad.append("%s: cells overlap: %s %s" % (tag, x["text"], x["cells"]))
                        if any(c[0] < x["row"][0] - 0.5 or c[1] > x["row"][1] + 0.5 for c in x["cells"]):
                            bad.append("%s: a cell past its row: %s" % (tag, x["text"]))
                    for x in rows:
                        # fix round 2, N1: where each cell's text is painted, not only its box: inside its own cell,
                        # and clear of the other cells' boxes and painted text
                        for i, p in enumerate(x["paint"]):
                            if p is None:
                                continue
                            if p[0] < x["cells"][i][0] - 0.5 or p[1] > x["cells"][i][1] + 0.5:
                                bad.append("%s: cell %d's text painted past its cell (%.1f-%.1f in %.1f-%.1f): %s"
                                           % (tag, i, p[0], p[1], x["cells"][i][0], x["cells"][i][1], x["text"]))
                            for j, c in enumerate(x["cells"]):
                                q = x["paint"][j]
                                if j != i and ((c[1] > c[0] and p[0] < c[1] - 0.5 and c[0] < p[1] - 0.5)
                                               or (q and p[0] < q[1] - 0.5 and q[0] < p[1] - 0.5)):
                                    bad.append("%s: cell %d's text painted into cell %d: %s" % (tag, i, j, x["text"]))
                    lefts, rights = [x["cells"][1][0] for x in data], [x["cells"][1][1] for x in data]
                    if max(lefts) - min(lefts) > 1 or max(rights) - min(rights) > 1:
                        bad.append("%s: the Here cells' edges differ: %s %s" % (tag, lefts, rights))
                    head = [x for x in rows if x["head"]]
                    if len(head) != 1:
                        bad.append(tag + ": no head line")
                        continue
                    for i, (hl, hr_) in enumerate(head[0]["cells"]):
                        col = [x["cells"][i] for x in data]
                        if i == 1 and (abs(hl - min(lefts)) > 1 or abs(hr_ - max(rights)) > 1):
                            bad.append("%s: the head Here is not over its column" % tag)
                        if i != 1 and abs(hl - col[0][0]) > 1:
                            bad.append("%s: the head %d is not over its column" % (tag, i))
                    f = self.page.js(P5_FIT)
                    bad += ["%s: %s" % (tag, p) for p in f["problems"]]
        finally:
            self.shape(1080, 1920, "on")
        self.assertEqual(bad, [])

    def test_selling_with_nothing_to_list(self):
        """T435 FX-10 (the user's words): no plan and nothing to list reads "No sell list here", with only the
        model's no-price-table line under it; with a plan loaded, the plan's words as today."""
        empty = {"rows": [], "rows_from": None, "sold": [], "total": None}
        r = self.draw("selling", dict(empty, prices_note=P5_PRICES_NOTE), board={"plan": {"loaded": False}})
        self.assertEqual(r["empty"], ["No sell list here", P5_PRICES_NOTE])
        self.assertNotIn("The plan has no sell list for this place.", r["text"])
        r = self.draw("selling", dict(empty, prices_note=None), board={"plan": {"loaded": False}})
        self.assertEqual(r["empty"], ["No sell list here", None])
        self.assertNotIn("The plan has no sell list for this place.", r["text"])
        r = self.draw("selling", dict(empty, prices_note=None), board={"plan": {"loaded": True}})
        self.assertEqual(r["empty"], ["Nothing to sell here", "The plan has no sell list for this place."])
        r = self.draw("selling", dict(empty, prices_note=P5_PRICES_NOTE), board={"plan": {"loaded": True}})
        self.assertEqual(r["empty"], ["Nothing to sell here", "The plan has no sell list for this place."])

    def test_line_icons(self):
        """T435 FX-6 (ruling P2, pinned): each line form of PLAN §4.5 draws its icon."""
        here = dict(P5_HERE, lines=["Rocks here: Iron, Quartz, Laranite", "Refinery: Laranite +3% (Oct 24)",
                                    "Refinery best: Hephaestanite +12% (Oct 24)", "Buys Titanium at 9,400 (Nov 26)"], parts=None)
        r = self.draw("now", {"here": here})
        self.assertEqual(r["icons"], [[x, ic] for x, ic in zip(here["lines"], ("#i-pick", "#i-flask", "#i-flask", "#i-sell"))]
                         + [[r["icons"][4][0], "#i-pick"], [r["icons"][5][0], "#i-pin"]], "Here's lines, then Picked's ores and place")
        r = self.draw("travel", {"arrive": P5_ARRIVE, "arrive_from": "place", "arrive_parts": [None] * 5, "dest": P5_DEST, "legs": []})
        self.assertEqual([x[1] for x in r["icons"]], ["#i-pick", "#i-pick", "#i-pick", "#i-flask", "#i-sell"])
        r = self.draw("salvage", {"sell": P5_SALVAGE})
        self.assertEqual([x[1] for x in r["icons"]], ["#i-sell", "#i-sell"])
        r = self.draw("cargo", {"trade": P5_TRADE, "next": None, "this_stop": None})
        self.assertEqual([x[1] for x in r["icons"]], ["#i-sell"] * 3)

    def test_the_caps(self):
        """T435 FX-6: six `here.lines` draw four, seven `arrive` lines five, five `best` entries three."""
        n = lambda sel: self.page.js("document.querySelectorAll(%s).length" % json.dumps(sel))
        six = ["Rocks here: Iron %d" % i for i in range(6)]
        self.draw("now", {"here": dict(P5_HERE, lines=six, parts=None)})
        self.assertEqual(n("#view-host .hblk--here .hlist > li"), 4)
        seven = ["Titanium: %d%% of rocks here" % (10 + i) for i in range(7)]
        self.draw("travel", {"arrive": seven, "arrive_from": "place", "arrive_parts": [None] * 7, "dest": P5_DEST, "legs": []})
        self.assertEqual(n("#view-host .hblk .hlist > li"), 5)
        five = P5_BEST + [dict(P5_BEST[0], at="Lorville"), dict(P5_BEST[1], at="Orison")]
        self.draw("cargo", {"trade": dict(P5_TRADE, best=five), "next": None, "this_stop": None})
        self.assertEqual(n("#view-host .cargo__best > li"), 3)

    def test_now_duo_leaves_no_box(self):
        """T435 FX-6: at a height where Here and Picked are both cut, the `.now__duo` block has no box."""
        try:
            self.shape(1080, 1920, "on")
            self.draw("now", self.crowded("now"))
            at = None
            for hh in range(1920, 1139, -20):
                self.shape(1080, hh, "on")
                c = self.page.js("(%s)(%s)" % (P5_CUTS, json.dumps(".hblk")))
                if c["here"] and c["picked"]:
                    at = hh
                    break
            self.assertIsNotNone(at, "a height where Here and Picked are both cut")
            self.assertEqual(self.page.js("document.querySelector('#view-host .now__duo').getClientRects().length"), 0,
                             "the empty duo at 1080x%d" % at)
        finally:
            self.shape(1080, 1920, "on")

    # --- a line with pieces: a piece that does not fit whole is not shown at all
    def test_pieces(self):
        # Here is narrowest in landscape with the terminal's column on, where it stands beside Picked; the
        # window is narrowed until the second piece does not fit (a frame drawn smaller is a frame too)
        line = "".join(P5_TWO_PIECES)
        here = dict(P5_HERE, lines=[P5_HERE["lines"][0], line], parts=[None, list(P5_TWO_PIECES)])
        seen = {}
        try:
            for w, hgt, term in ((1080, 1920, "on"), (1920, 1080, "on"), (1700, 1000, "on"), (1554, 900, "on"), (1400, 900, "on"), (1280, 800, "on")):
                self.shape(w, hgt, term)
                self.draw("now", {"here": here})
                got = self.page.js(P5_PIECES)
                tag = "%dx%d %s" % (w, hgt, term)
                if not got and w != 1080:
                    seen[tag] = "Here gave way"         # a smaller frame: the block went first (NP-R22)
                    continue
                self.assertEqual(len(got), 1, got)
                g = got[0]
                self.assertEqual(g["title"], line, tag)
                self.assertEqual([p["text"] for p in g["pieces"]], list(P5_TWO_PIECES), tag)
                self.assertTrue(all(p["seen"] or p["gone"] for p in g["pieces"]), "no piece cut through: %s %s" % (tag, g))
                self.assertTrue(g["pieces"][0]["seen"], tag)
                k = next((i for i, p in enumerate(g["pieces"]) if p["gone"]), None)
                if k is not None:
                    self.assertTrue(all(p["gone"] for p in g["pieces"][k:]), "what follows a hidden piece is hidden: " + tag)
                    self.assertGreater(sum(p["width"] for p in g["pieces"][:k + 1]), g["box"], "it really would not fit: " + tag)
                seen[tag] = (k, round(g["box"]), [round(p["width"]) for p in g["pieces"]])
                if k == 1:
                    break
            self.assertIsNone(seen["1080x1920 on"][0], "every piece fits in portrait: %s" % seen)
            self.assertIn(1, [x[0] for x in seen.values() if isinstance(x, tuple)], "a width where the second piece does not fit: %s" % seen)
        finally:
            self.shape(1080, 1920, "on")

    # --- NP-R22: every new block or line is gone before the first thing the view drew before goes
    P5_NEW = {"now": ".hblk", "travel": ".hblk", "salvage": ".hblk", "cargo": ".cargo__best > li", "idle": ".idle__last li[data-cut]"}

    def crowded(self, view):
        con = _contract(_EIGHT, 4, "Mining")
        return {"now": {"here": P5_HERE, "contract": con, "notes": P5_NOTES},
                "travel": {"arrive": P5_ARRIVE, "arrive_from": "place", "arrive_parts": [None] * 5, "dest": P5_DEST, "legs": [],
                           "controls": _CONTROLS},
                "salvage": {"sell": P5_SALVAGE, "contract": con, "controls": _CONTROLS},
                "cargo": {"trade": P5_TRADE, "next": None, "this_stop": None, "contract": con,
                          "controls": _CONTROLS, "keys": [{"where": "F", "what": "Open the cargo grid"}]},
                "idle": {"next": "Mine six Iron rocks in the belt by the station, then refine every line", "notes": P5_NOTES}}[view]

    def test_order_of_giving_way(self):
        sweeps = [((1080, hh, term)) for term in ("on", "off") for hh in range(1920, 1139, -60)] + \
                 [((1920, hh, term)) for term in ("on", "off") for hh in range(1080, 599, -40)]
        bad = []
        try:
            for view, sel in self.P5_NEW.items():
                self.shape(1080, 1920, "on")
                self.draw(view, self.crowded(view))
                drawn_new, gone_new = False, False
                for w, hh, term in sweeps:
                    self.shape(w, hh, term)
                    c = self.page.js("(%s)(%s)" % (P5_CUTS, json.dumps(sel)))
                    tag = "%s %dx%d %s" % (view, w, hh, term)
                    self.assertTrue(c["fresh"], "the new blocks are there: " + tag)
                    fresh_cut = [x[1] for x in c["fresh"]]
                    drawn_new = drawn_new or not all(fresh_cut)
                    gone_new = gone_new or all(fresh_cut)
                    old_cut = [x[0] for x in c["old"] if x[1]]
                    if old_cut and not all(fresh_cut):
                        bad.append("%s: %s went while %s stayed" % (tag, old_cut[:2], [x[0] for x in c["fresh"] if not x[1]]))
                    if c["picked"] and c["here"] is False:
                        bad.append("%s: Picked went before Here" % tag)
                self.assertTrue(drawn_new and gone_new, "%s: the sweep saw the new blocks drawn and gone" % view)
        finally:
            self.shape(1080, 1920, "on")
        self.assertEqual(bad, [])

    # --- NP-R39 and "a date is never the part that is cut", at the longest values, in the governing and
    # the tightest region of each of the four frames
    def longest(self, view):
        long_here = dict(P5_HERE, place="Asteroid mining bases in Stanton (51)",
                         lines=[P5_HERE["lines"][0], "".join(P5_PIECES_LONG), "Buys Hephaestanite at 1,800,000 (Nov 26)", P5_HERE["lines"][3]],
                         parts=[None, list(P5_PIECES_LONG), None, None])
        refine = [dict(P5_REFINE[0], ore="Hephaestanite", better=dict(P5_REFINE[0]["better"], at=P5_LONG)),
                  dict(P5_REFINE[1], better=dict(P5_REFINE[1]["better"], at=P5_LONG))]
        rows = [dict(x, uex="1,800,000", best=dict(x["best"], price="1,800,000")) for x in P5_SELL_PLACE]
        best = [dict(x, at=P5_LONG, price="1,800,000", gain="+43,180,000") for x in P5_BEST]
        dest = {"short": P5_LONG, "name": P5_LONG, "sub": "ArcCorp · Stanton"}
        return {"now": {"here": long_here},
                "travel": {"arrive": P5_ARRIVE, "arrive_from": "place", "arrive_parts": [None] * 5, "dest": dest, "legs": []},
                "refinery": {"refine": refine, "refine_from": "picks", "station": {"short": P5_LONG, "name": P5_LONG}},
                "selling": {"rows": rows, "rows_from": "place", "prices_note": None, "sold": P5_SOLD, "total": None, "where": P5_LONG},
                "salvage": {"sell": P5_SALVAGE},
                "cargo": {"trade": {"bought": P5_BOUGHT, "sell": None, "best": best}, "next": None, "this_stop": None},
                "idle": {}}[view]

    def test_dates_and_boxes(self):
        bad = []
        try:
            for w, hh, term in FOUR_SHAPES:
                self.shape(w, hh, term)
                for view in P5_GOVERN:
                    for which, (bare, bar) in (("governing", P5_GOVERN[view]), ("tightest", P5_TIGHT[view])):
                        self.draw(view, self.longest(view), bare=bare, bar=bar)
                        tag = "%s %s %dx%d %s" % (view, which, w, hh, term)
                        f = self.page.js(P5_FIT)
                        self.assertEqual((f["band"], f["bar"]), (not bare, bar), "the region: " + tag)
                        bad += ["%s: %s" % (tag, x) for x in f["problems"]]
                        bad += ["%s: under %d px: %s" % (tag, FLOOR_PX, x) for x in self.page.js(SMALL_TYPE)]
                        if f["scrolls"]:
                            bad.append(tag + ": the view scrolls")
                        if view not in ("idle",) and not f["dates"]:
                            bad.append(tag + ": no date drawn")
        finally:
            self.shape(1080, 1920, "on")
        self.assertEqual(bad, [])

    # --- the captures of S6's states (1080x1920, the band on, the governing region): only with SCDASH_P5_SHOTS
    # set to a folder outside the repository's tracked files (they are looked at beside the mockup's screens)
    def test_captures(self):
        folder = os.environ.get("SCDASH_P5_SHOTS")
        if not folder:
            self.skipTest("set SCDASH_P5_SHOTS to a folder to write the captures")
        out = Path(folder)
        out.mkdir(parents=True, exist_ok=True)
        con = _contract(_EIGHT[3:6], 1, "Mining")
        states = [
            ("now", "all", {"here": P5_HERE, "contract": con}, {}), ("now", "noplace", {"here": None, "location": None}, {"noplace": True}),
            ("now", "quiet", {"here": None, "picked": None}, {}), ("now", "nopicked", {"here": P5_HERE, "picked": None}, {}),
            ("travel", "five", {"arrive": P5_ARRIVE, "arrive_from": "place", "arrive_parts": [None] * 5, "dest": P5_DEST, "legs": []}, {}),
            ("travel", "none", {"arrive": [], "arrive_from": None, "arrive_parts": [], "dest": P5_DEST, "legs": []}, {}),
            ("refinery", "picks", {"refine": P5_REFINE, "refine_from": "picks", "station": P5_STATION}, {}),
            ("refinery", "nopicks", {"refine": P5_EIGHT, "refine_from": "place", "station": P5_STATION}, {}),
            ("refinery", "noplace", {"refine": [dict(x, bonus=None, date=None) for x in P5_REFINE], "refine_from": "picks", "station": {}},
             {"govern": (True, True)}),
            ("selling", "picks", {"rows": P5_SELL_PICKS, "rows_from": "picks", "prices_note": None, "sold": P5_SOLD, "total": None}, {}),
            ("selling", "nopicks", {"rows": P5_SELL_PLACE, "rows_from": "place", "prices_note": None, "sold": P5_SOLD, "total": None}, {}),
            ("selling", "noprice", {"rows": P5_SELL_PICKS, "rows_from": "picks", "sold": P5_SOLD, "total": None,
                                    "prices_note": "No price table on this PC: prices here and elsewhere are not known."}, {}),
            ("salvage", "two", {"sell": P5_SALVAGE}, {}), ("salvage", "noprice", {"sell": None}, {}),
            ("cargo", "three", {"trade": P5_TRADE, "next": None, "this_stop": None}, {}),
            ("cargo", "noqty", {"trade": {"bought": P5_BOUGHT, "sell": None, "best": [dict(x, gain=None) for x in P5_BEST]}, "next": None,
                                "this_stop": None}, {}),
            ("cargo", "noprice", {"trade": {"bought": P5_BOUGHT, "sell": None, "best": None}, "next": None, "this_stop": None}, {}),
            ("idle", "picked", {}, {}),
        ]
        self.shape(1080, 1920, "on")
        for view, state, keys, opt in states:
            self.draw(view, keys, **opt)
            self.page.screenshot(out / ("%s-%s.png" % (view, state)))
        # T435 FX-9: Refinery's table rows at the tight cases (bare + bar), portrait with the band on, landscape with
        # the column on
        try:
            for name, rows, frm, shape in (("six-tight-P", P5_SIX, "picks", (1080, 1920, "on")), ("six-tight-L", P5_SIX, "picks", (1920, 1080, "on")),
                                           ("eight-tight-L", P5_EIGHT_BETTER, "place", (1920, 1080, "on"))):
                self.shape(*shape)
                self.ref_rows(rows, frm, bar=True)
                self.page.screenshot(out / ("refinery-%s.png" % name))
        finally:
            self.shape(1080, 1920, "on")


import test_views as _TV            # its invented price table and its plan-free case; as a module, so its tests are not collected here


class SmallBlocksModelKeys(_TV.PlanFreeCase):
    """T435 FX-4: the keys the browser tests write inside Cargo's `trade` and Salvage's `sell` are the keys
    of the real models, made without a browser with test_views' invented price table (the scene has none,
    so there its `trade` and `sell` are null and nothing could be checked). PlanFreeCase has no tests of
    its own, so none is run twice."""

    def test_cargo_trade_keys(self):
        log = self.log("RR_ARC_L1")
        log.st.trade.append({"kind": "commodity_buy", "result": None, "commodity": "Alpha Bar", "scu": 2, "per_scu": 4000,
                             "price": 8000, "at": None, "t": log.t, "shop": None})
        m, _ = self.model(log, "cargo")
        trade = m["trade"]
        self.assertIsInstance(trade, dict, "the real cargo model has a trade block")
        self.assertEqual(set(P5_TRADE) - set(trade), set(), "every key of the invented trade is the real one's")
        self.assertTrue(trade["best"], "the real trade has best entries")
        self.assertEqual(set(P5_BEST[0]), set(trade["best"][0]), "an invented best entry has the real entry's keys")
        self.assertEqual(set(trade["best"][0]), {"at", "price", "date", "gain"})
        # a buy the log names no commodity for: the block's other shape, `best` null but sent
        log = self.log("RR_ARC_L1")
        log.st.trade.append({"kind": "commodity_buy", "result": None, "commodity": None, "scu": 2, "per_scu": 4000,
                             "price": 8000, "at": None, "t": log.t, "shop": None})
        m, _ = self.model(log, "cargo")
        self.assertIsInstance(m["trade"], dict, "the real cargo model has a trade block")
        self.assertEqual(set(P5_TRADE) - set(m["trade"]), set(), "every key of the invented trade is the real one's, with no best")

    def test_salvage_sell_keys(self):
        m, _ = self.model(self.log("RR_ARC_L1"), "salvage")
        sell = m["sell"]
        self.assertIsInstance(sell, dict, "the real salvage model has a sell block")
        self.assertIn("lines", sell)
        self.assertEqual(set(P5_SALVAGE) - set(sell), set(), "every key of the invented sell is the real one's")


# ---------------------------------------------------------------------------- stage TR2: the contract tracker

# The page fed boards of the test's own (as LEAD_FEED), its three changing routes of the tracker answered
# here and recorded (`reqs`; `answer` is what they get back), and every warning, error and unhandled
# rejection the page logs kept in `errs` (a view that throws is logged by guarded() with console.warn).
# For a page served with an older commit's app.js and style.css (the OldAndNewMeet classes of test_page_cargo,
# test_page_cargo_trade and test_page_combat): the tree's index.html has #feed inside the bottom row (#botrow,
# T658 stage S3), which an older style.css does not know. Put the feed back in the row's place and drop the row
# (and #stats in it), as the older index.html had it (T673). True when the page has a feed.
OLD_PAGE_ROW = """(() => { const r = document.getElementById('botrow'), f = document.getElementById('feed');
  if (r && f) r.replaceWith(f); return !!f && !document.getElementById('botrow'); })()"""

TRK_FEED = r"""
(() => {
  const g = window.__trk = { last: null, fn: null, edit: null, reqs: [], errs: [],
                             answer: { status: 200, body: { ok: true } } };
  for (const k of ["warn", "error"]) {
    const f = console[k].bind(console);
    console[k] = (...a) => { g.errs.push(k + ": " + a.map(String).join(" ")); return f(...a); };
  }
  window.addEventListener("error", (e) => g.errs.push("error: " + e.message));
  window.addEventListener("unhandledrejection", (e) => g.errs.push("rejection: " + String(e.reason)));
  const realFetch = window.fetch.bind(window);
  window.fetch = (url, opt) => {
    const u = String(url);
    if (opt && opt.method === "POST" && /^\/api\/(view|picks\/pin|contracts\/dismiss)$/.test(u)) {
      g.reqs.push({ path: u, body: JSON.parse(opt.body) });
      return Promise.resolve(new Response(JSON.stringify(g.answer.body),
                                          { status: g.answer.status, headers: { "Content-Type": "application/json" } }));
    }
    return realFetch(url, opt);
  };
  const Real = window.EventSource;
  const W = function (url) {
    const es = new Real(url);
    const add = es.addEventListener.bind(es);
    es.addEventListener = (type, fn, opt) => {
      if (type !== "state") return add(type, fn, opt);
      g.fn = fn;
      return add(type, (e) => { g.last = e.data; fn({ data: g.edit ? JSON.stringify(g.edit(JSON.parse(e.data))) : e.data }); }, opt);
    };
    return es;
  };
  W.CLOSED = Real.CLOSED; W.OPEN = Real.OPEN; W.CONNECTING = Real.CONNECTING;
  window.EventSource = W;
  const frames = () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
  // the view `view` drawn from `model` as if it came by itself; `picks` (when given) over the board's picks
  g.show = async (view, model, picks) => {
    g.edit = (p) => {
      if (p.board) {
        p.board.view = Object.assign({}, p.board.view, { name: view, picked: false, auto: view });
        p.board.model = JSON.parse(JSON.stringify(model));
        if (picks) p.board.picks = Object.assign({}, p.board.picks || {}, picks);
      }
      return p;
    };
    if (g.last && g.fn) g.fn({ data: JSON.stringify(g.edit(JSON.parse(g.last))) });
    await frames();
    await frames();
  };
})();
"""

TRK_SIX = ("now", "mission", "mining", "salvage", "combat", "cargo")
TRK_NEW_KEYS = ("n", "of", "pinned", "leads", "time", "payout", "brief", "line", "est_from", "obj_n", "obj_of", "progress")


@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class ContractsInTheBrowser(unittest.TestCase):
    """Stage TR2 (rulings U65, U70, U74,
    U75): the Contracts view and the contract block on the six views with one, from models that
    views.contracts_view and views.model make over an invented state (test_views_tracker's `Play`, its
    invented brief and pay tables); the pin, Dismiss and the block's line send exactly their requests
    (answered by TRK_FEED, never by the service); the desk panel's pin row. One service on run_a.log."""

    @classmethod
    def setUpClass(cls):
        import types
        import test_catalogs as TC              # imported here: their tests are not collected with this file's
        import test_views_tracker as TVT
        holder = types.SimpleNamespace(addCleanup=cls.addClassCleanup)
        ref = TVT.tables(holder, pay=TC.PAY)
        cls.TVT, cls.TC, cls.holder, cls.ref = TVT, TC, holder, ref
        VR = TVT.VR
        two = TVT.Play(ref).accept(VR.B, VR.BOUNTY).set(VR.B, internal="Guild_Bounty_Easy_01") \
            .accept(VR.H, VR.HAUL, 300).objective(VR.B, TVT.WORK).marker(VR.H, 30)
        cls.two = TVT.tracker(two.st)
        cls.six = TVT.models(two.st)
        one = TVT.Play(ref).accept(VR.B, VR.BOUNTY).set(VR.B, internal="Guild_Bounty_Easy_01").objective(VR.B, TVT.WORK)
        cls.six_one = TVT.models(one.st)
        cls.scene = Scene("run_a.log", until="2026-11-27T00:03:10.000Z")
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = Edge(find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(GUARD, TRK_FEED))
        cls.addClassCleanup(cls.page.close)
        cls.page.call("Page.bringToFront")
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__trk.last", 20):
            raise AssertionError("the page drew nothing")
        cls.page.size(1080, 1920)
        cls.page.js("document.documentElement.dataset.terminal = 'off'")

    def setUp(self):
        self.page.js("window.__trk.answer = {status: 200, body: {ok: true}}")

    def show(self, view, model, picks=None):
        self.page.js("window.__trk.show(%s, %s, %s)" % (json.dumps(view), json.dumps(model), json.dumps(picks)))
        self.assertTrue(self.page.wait("document.getElementById('view-host').className === 'v v--%s'" % view, 10), view)
        time.sleep(0.6)                 # past MOVED_MS: a control redrawn just now takes no click
        self.page.js("window.__trk.errs = []; window.__trk.reqs = []")

    def click(self, sel):
        self.assertTrue(self.page.js("(() => { const b = document.querySelector(%s); if (!b) return false; b.click(); return true; })()"
                                     % json.dumps(sel)), "no %s" % sel)
        return self.page.js("window.__trk.reqs")

    def text(self, sel, all=False):
        return self.page.js("Array.from(document.querySelectorAll(%s)).map((n) => n.textContent)" % json.dumps(sel)) if all \
            else self.page.js("(document.querySelector(%s) || {}).textContent || null" % json.dumps(sel))

    def no_errors(self):
        self.assertEqual(self.page.js("window.__trk.errs"), [])
        self.assertFalse(self.page.js("!!document.querySelector('.vfail')"), "the view could not be drawn")
        self.assertEqual(self.page.js("window.__guard.markup"), [], "no markup from text")

    # --- the view, its card and its rows
    def test_the_view_draws_the_leading_card_and_the_rows(self):
        m = self.two
        self.show("contracts", m)
        self.no_errors()
        lead, row = m["held"][0], m["held"][1]
        self.assertEqual(self.page.js("document.querySelectorAll('.trk__lead').length"), 1)
        self.assertEqual(self.text(".trk__lead .contract__title"), lead["title"])
        self.assertEqual(self.text(".trk__lead .obj__t"), lead["objective"]["text"])
        self.assertEqual(self.text(".trk__lead .contract__pay"), lead["payout"]["pay"])
        self.assertEqual(self.text(".trk__count"), m["head"]["text"])
        self.assertEqual(self.page.js("document.querySelector('.trk__head .trk__count').dataset.lead || null"), "name",
                         "the head's count is a main word, a lead of role name (PG-15; review T453, finding 2)")
        self.assertEqual(self.text(".trk__src", True), ["est.: " + m["est_from"]], "the source once")
        self.assertEqual(self.text(".trk-trow__title", True), [row["title"]])
        self.assertEqual(self.text(".trk-trow .trk-trow__obj--none"), row["no_objective"], "U76: the model's words")
        self.assertIsNone(row["brief"])
        self.assertIsNone(self.text(".trk-trow__brief"), "a null brief draws no line")
        b = lead["brief"]
        self.assertEqual(self.text(".trk__lead .trk__brief"),
                         " · ".join(x for x in (b["law"], b["shape"], b["solo"], b["group"], b["risk"], b["needs"], b["marks"]) if x))

    # --- item 1: the contract block on the six views (U65, the pay estimate)
    def test_the_block_on_each_view(self):
        blk = self.six["now"]["contract"]
        self.assertEqual(blk["line"], "Contract 1 of 2")
        b = blk["brief"]
        brief = " · ".join(x for x in (b["law"], b["shape"], b["solo"], b["group"], b["risk"], b["needs"], b["marks"]) if x)
        for view in TRK_SIX:
            with self.subTest(view):
                m = dict(self.six[view], contract=blk)
                self.show(view, m)
                self.no_errors()
                self.assertEqual(self.text(".contract__line", True), [blk["line"]])
                self.assertEqual(self.text(".contract__pay", True), [blk["payout"]["pay"]], "the pay as worded")
                self.assertEqual(self.page.js("document.querySelectorAll('.contract__reward').length"), 0)
                self.assertEqual(self.text(".contract__src", True), ["est.: " + blk["est_from"]], "the source once")
                self.assertEqual(self.text(".contract__count .contract__done", True), [blk["progress"]["text"]],
                                 "the block's progress on its count line (T456)")
                self.assertEqual(self.text(".contract__brief", True), [brief], "the card's parts, in order")
                self.assertEqual(self.page.js("document.querySelector('.contract__brief').dataset.cut"),
                                 "3.2" if view == "now" else "2.5")
                self.assertEqual(self.click(".contract__line"), [{"path": "/api/view", "body": {"view": "contracts"}}])
                # one held: no line
                one = dict(self.six_one[view], contract=self.six_one["now"]["contract"])
                self.assertIsNone(one["contract"]["line"])
                self.show(view, one)
                self.assertEqual(self.page.js("document.querySelectorAll('.contract__line').length"), 0)

    def test_the_card_s_objective_number_and_the_block_s_progress(self):
        # T456's keys: the leading card's objective number is the model's `obj_n` ("•" while it is null, as the
        # design draws a contract with no count); the block's count line carries `progress.text`, none when null
        m = json.loads(json.dumps(self.two))
        self.assertIsNotNone(self.six["now"]["contract"]["progress"]["text"])
        m["held"][0]["objective"].update(count="Objective 4 of 5", obj_n=4, obj_of=5)
        self.show("contracts", m)
        self.no_errors()
        self.assertEqual(self.text(".trk__lead .obj--now .obj__n"), "04")
        m["held"][0]["objective"].update(count=None, obj_n=None, obj_of=None)
        self.show("contracts", m)
        self.assertEqual(self.text(".trk__lead .obj--now .obj__n"), "•")
        blk = json.loads(json.dumps(self.six["mission"]["contract"]))
        blk["progress"]["text"] = None
        self.show("mission", dict(self.six["mission"], contract=blk))
        self.no_errors()
        self.assertEqual(self.page.js("document.querySelectorAll('.contract__done').length"), 0, "a null progress draws nothing")

    # --- the tracker's states: each model from views.contracts_view over an invented state
    def state_models(self):
        TVT, TC, VR = self.TVT, self.TC, self.TVT.VR
        led = TVT.LEDGER
        play = lambda ref=None: TVT.Play(ref or self.ref)
        two = play().accept(VR.B, VR.BOUNTY).set(VR.B, internal="Guild_Bounty_Easy_01").accept(VR.H, VR.HAUL, 300) \
            .objective(VR.B, TVT.WORK)
        out = [("nothing held", TVT.tracker(play().st), None),
               ("nothing held, a history", TVT.tracker(play().st, ledger=dict(led, carried=None)), None),
               ("held", TVT.tracker(two.st, ledger=led), None),
               ("only carried", TVT.tracker(play().st, ledger=led), None)]
        nob = play(TVT.tables(self.holder, briefs=False)).accept(VR.B, VR.BOUNTY).set(VR.B, internal="Guild_Bounty_Easy_01")
        nob.obj(VR.B, "Go to Example Yard", "o1", TVT.WORK)
        out.append(("the brief table missing", TVT.tracker(nob.st), None))
        out.append(("catching up", TVT.tracker(two.st, caught_up=False), None))
        last = TVT.tracker(two.st, live=False, ledger=led)
        last["last"]["rows"][0]["pinned"] = True                # a pin that stands on a row of `last` (U74)
        out.append(("no game running", last, {"mission": last["last"]["rows"][0]["id"], "title": last["last"]["rows"][0]["title"],
                                              "text": "Pinned 4:20 PM", "waiting": False, "dropped": False}))
        with mock.patch.object(TVT.views, "_history", side_effect=ValueError), \
                mock.patch.object(TVT.views, "_carried", side_effect=KeyError), \
                mock.patch.object(TVT.views, "_payout", side_effect=RuntimeError):
            out.append(("a part failed", TVT.tracker(two.st, ledger=led), None))
        doc = TC.briefs_doc()
        doc["contracts"]["Gang_Eliminate_Agree"]["deadline"] = 300
        doc["sites"]["Example_Cave_002"]["where"] = "open"
        unk = play(TVT.tables(self.holder, briefs=doc)).accept(VR.B, VR.BOUNTY).set(VR.B, internal="Gang_Eliminate_Agree", setting="foot",
                                                                                     reward=None)
        out.append(("unknown", TVT.tracker(unk.st), None))
        return out

    def drawn_faults(self, m):
        """What of model `m` the view does not draw (its own words), and what it draws of a null key."""
        host = self.page.js("document.getElementById('view-host').textContent")
        hd = m["head"]
        want = [hd["text"]] + [x for x in (hd["kinds"], m["note"]) if x] + (["est.: " + m["est_from"]] if m["est_from"] else [])
        for c in m["held"]:
            want += [c["title"], c["objective"]["text"] if c["objective"] else c["no_objective"]]
            want += [x for x in ((c["payout"] or {}).get("pay"), (c["progress"] or {}).get("text"), (c["time"] or {}).get("text")) if x]
        for g in (m["carried"], m["last"]):
            if g:
                want += [g["text"]] + [r["title"] for r in g["rows"]]
        if m["ended"]:
            want += [r["title"] for r in m["ended"]["rows"]]
        if m["history"]:
            want.append(m["history"]["text"])
        bad = ["not drawn: %r" % w for w in want if w not in host]
        nulls = {".trk__note": m["note"], ".trk__carried": m["carried"] or m["last"], ".trk__ended": m["ended"],
                 ".trk__hist": m["history"], ".trk__src": m["est_from"], ".trk__kinds": hd["kinds"], ".trk__lead": m["held"],
                 ".trk-trow": m["held"][1:]}
        bad += ["drawn for a null: %s" % sel for sel, v in nulls.items()
                if not v and self.page.js("document.querySelectorAll(%s).length" % json.dumps(sel))]
        bad += ["a stray word: %s" % w for w in ("null", "undefined", "NaN", "[object") if w in host]
        return bad

    def test_each_state_of_6_6(self):
        seen = set()
        for name, m, pin in self.state_models():
            with self.subTest(name):
                seen.add(name)
                self.show("contracts", m, {"pin": pin})
                self.no_errors()
                self.assertEqual(self.drawn_faults(m), [])
                empty = self.page.js("document.querySelectorAll('.trk__empty').length")
                self.assertEqual(empty, int(not (m["held"] or m["carried"] or m["last"] or m["ended"])), "the empty block")
                pins = self.page.js("Array.from(document.querySelectorAll('.trk__pin')).map((b) => b.disabled)")
                self.assertEqual(pins, [r["can_pin"] is not True for r in m["held"]], "a pin control per held row, disabled by can_pin")
                if name == "the brief table missing":
                    self.assertIsNotNone(m["note"])
                    self.assertEqual(self.page.js("document.querySelectorAll('.trk__brief, .trk-trow__brief').length"), 0)
                if name == "catching up":
                    self.assertTrue(pins and all(pins), pins)
                if name == "no game running":
                    self.assertEqual(m["head"]["text"], "No game running")
                    self.assertEqual(self.page.js("document.querySelectorAll('.trk__carried .pbtn').length"), 0, "no Dismiss")
                    self.assertEqual(self.text(".trk__carried .trk__tag", True), ["Pinned"], "the pinned mark and no more (U74)")
                    self.assertFalse(self.page.js("/waiting/i.test(document.body.textContent)"), "no waiting word on the page")
                if name == "a part failed":
                    self.assertEqual((m["carried"], m["history"], m["held"][0]["payout"]), (None, None, None))
                    self.assertEqual(self.text(".trk__lead .contract__pay"), "?", "an unknown pay has its fixed place")
                if name == "unknown":
                    self.assertIsNone(m["held"][0]["payout"]["pay"])
                    self.assertEqual(self.text(".trk__lead .contract__pay"), "?")
                    self.assertIn("Delivery window: ?", self.text(".trk__lead .contract__count"))
                    self.assertTrue(self.text(".trk__lead .trk__site").startswith("Site?"), self.text(".trk__lead .trk__site"))
        self.assertEqual(len(seen), 9)

    def test_a_block_from_before_the_tracker_draws_as_before(self):
        # Without the nine keys the block is today's: the reward with "aUEC", no line, pay,
        # source or brief
        old = {k: v for k, v in self.six["now"]["contract"].items() if k not in TRK_NEW_KEYS}
        old["reward"] = "48,500"
        for view in ("now", "mission"):
            with self.subTest(view):
                self.show(view, dict(self.six[view], contract=old))
                self.no_errors()
                self.assertEqual(self.text(".contract__reward"), "48,500aUEC")
                for sel in (".contract__line", ".contract__pay", ".contract__src", ".contract__brief"):
                    self.assertEqual(self.page.js("document.querySelectorAll(%s).length" % json.dumps(sel)), 0, sel)

    # --- the pin and Dismiss
    def test_the_pin_sends_one_request_each_way(self):
        m = json.loads(json.dumps(self.two))
        self.show("contracts", m)
        lead = m["held"][0]
        self.assertEqual(self.click(".trk__lead .trk__pin"), [{"path": "/api/picks/pin", "body": {"mission": lead["id"]}}])
        self.assertEqual(self.click(".trk__lead .trk__pin"), [{"path": "/api/picks/pin", "body": {"mission": lead["id"]}}],
                         "a click while a change is under way sends nothing")
        row = m["held"][1]
        self.show("contracts", m)
        self.assertEqual(self.click(".trk-trow .trk__pin"), [{"path": "/api/picks/pin", "body": {"mission": row["id"]}}])
        m["held"][0]["pinned"] = True
        self.show("contracts", m)
        self.assertEqual(self.text(".trk__lead .trk__pin"), "Unpin", "the row shows pinned when the message says so")
        self.assertEqual(self.click(".trk__lead .trk__pin"), [{"path": "/api/picks/pin", "body": {"mission": None}}])
        m["held"][1]["can_pin"] = False
        self.show("contracts", m)
        self.assertTrue(self.page.js("document.querySelector('.trk-trow .trk__pin').disabled"))
        self.assertEqual(self.click(".trk-trow .trk__pin"), [], "with can_pin false it cannot be clicked")

    # T453 fix round 1 (review finding 5, the lead's ruling): `pinnable` false, a contract held without a mission id,
    # draws no Pin on the card or on a row (U70: nothing drawn that opens nothing); a pinnable row's Pin is as before;
    # `can_pin` alone draws the busy mark
    def test_a_row_that_cannot_be_pinned_has_no_pin(self):
        TVT, VR = self.TVT, self.TVT.VR
        p = TVT.Play(self.ref).ev(TVT.E.ContractAccepted, 1.0, title="Example Title Only Contract", mission_id=None) \
            .accept(VR.B, VR.BOUNTY, 300).set(VR.B, internal="Guild_Bounty_Easy_01").objective(VR.B, TVT.WORK)
        m = TVT.tracker(p.st)
        self.assertEqual([(r["id"], r["pinnable"]) for r in m["held"]],
                         [(VR.B, True), ("title:Example Title Only Contract", False)], "the model's rows (the case is not empty)")
        pins = "[...document.querySelectorAll(%s)].map((b) => [b.textContent, b.disabled, b.getAttribute('aria-busy')])"
        self.show("contracts", m)
        self.no_errors()
        self.assertEqual(self.text(".trk-trow__title", True), ["Example Title Only Contract"], "the row is drawn")
        self.assertEqual(self.page.js(pins % json.dumps(".trk-trow .trk__pin")), [], "no Pin on a row that cannot be pinned")
        self.assertEqual(self.page.js(pins % json.dumps(".trk__lead .trk__pin")), [["Pin", False, None]], "the card's Pin as before")
        self.assertEqual(self.click(".trk__lead .trk__pin"), [{"path": "/api/picks/pin", "body": {"mission": VR.B}}])
        # the same on the card: a row after it keeps its Pin
        m = json.loads(json.dumps(self.two))
        m["held"][0]["pinnable"] = m["held"][0]["can_pin"] = False
        self.show("contracts", m)
        self.assertEqual(self.page.js(pins % json.dumps(".trk__lead .trk__pin")), [], "no Pin on the card")
        self.assertEqual(self.page.js(pins % json.dumps(".trk-trow .trk__pin")), [["Pin", False, None]])
        # catching up: pinnable, can_pin false: the Pin drawn, disabled, with its busy mark
        m = json.loads(json.dumps(self.two))
        m["held"][1]["can_pin"] = False
        self.show("contracts", m)
        self.assertEqual(self.page.js(pins % json.dumps(".trk-trow .trk__pin")), [["Pin", True, "true"]])

    # T465 (from TR2's confirming review): only `pinnable` false takes the Pin away. A row or a card with no
    # `pinnable` key at all (a model from before T453, or one that leaves the key out) keeps its Pin, as before T453;
    # the mutant `c.pinnable !== true` survived every test until this one
    def test_a_row_without_the_pinnable_key_keeps_its_pin(self):
        m = json.loads(json.dumps(self.two))
        self.assertEqual([r.get("pinnable") for r in m["held"]], [True, True], "the model's rows (the case is not empty)")
        for r in m["held"]:
            del r["pinnable"]
        pins = "[...document.querySelectorAll(%s)].map((b) => [b.textContent, b.disabled, b.getAttribute('aria-busy')])"
        self.show("contracts", m)
        self.no_errors()
        self.assertEqual(self.page.js(pins % json.dumps(".trk__lead .trk__pin")), [["Pin", False, None]], "the card's Pin")
        self.assertEqual(self.page.js(pins % json.dumps(".trk-trow .trk__pin")), [["Pin", False, None]], "the row's Pin")
        self.assertEqual(self.click(".trk-trow .trk__pin"), [{"path": "/api/picks/pin", "body": {"mission": m["held"][1]["id"]}}])

    # T453 fix round 1 (review finding 4): Pin and Dismiss take a click through notTaken(), as every other list with
    # row buttons does: a second click at the same point just after a redraw that slid a row under the pointer sends
    # nothing; the same click once the rows held still is taken
    def real_click(self, x, y):
        for kind in ("mouseMoved", "mousePressed", "mouseReleased"):
            self.page.call("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "button": "left",
                                                        "buttons": 1 if kind == "mousePressed" else 0, "clickCount": 1})

    def slid(self, m1, m2, sel):
        """`sel`, a button of m2 that is not in m1's place: m1 drawn and held still, a click at the button's point
        (nothing there); m2 drawn and at once a second click at the point; then, held still, a third. The
        requests after the second click and after the third."""
        self.show("contracts", m2)
        x, y = self.page.center(sel)
        self.show("contracts", m1)
        self.assertFalse(self.page.js("(() => { const n = document.elementFromPoint(%s, %s); return !!n && !!n.closest('button'); })()"
                                      % (x, y)), "a button under the point before the redraw: the test proves nothing")
        self.real_click(x, y)
        self.assertEqual(self.page.js("window.__trk.reqs"), [], "the first click hit nothing")
        t0 = time.monotonic()
        self.page.js("window.__trk.show('contracts', %s, null)" % json.dumps(m2))
        self.real_click(x, y)
        took = time.monotonic() - t0
        self.assertLess(took, 0.35, "the second click came %.2f s after the redraw, near MOVED_MS: the test proves nothing" % took)
        self.assertEqual(self.page.center(sel), [x, y], "the button is not under the point")
        time.sleep(0.2)
        second = self.page.js("window.__trk.reqs")
        time.sleep(0.6)                 # past MOVED_MS
        self.real_click(x, y)
        time.sleep(0.2)
        return second, self.page.js("window.__trk.reqs")

    def test_a_click_on_rows_just_redrawn_is_not_taken(self):
        m1 = json.loads(json.dumps(self.two))
        m2 = json.loads(json.dumps(self.two))
        row = m2["held"][1]
        new = dict(json.loads(json.dumps(row)), id="e0000009-0000-4000-8000-000000000009", title="Example Inserted Contract", n=2)
        m2["held"] = [m2["held"][0], new, dict(row, n=3)]
        m2["head"] = dict(m2["head"], held=3, text="3 contracts held")
        pin = {"path": "/api/picks/pin", "body": {"mission": row["id"]}}
        self.assertEqual(self.slid(m1, m2, ".trk-trows > li:nth-child(2) .trk__pin"), ([], [pin]), "the Pin")
        carried = {"text": "Held when the last session ended, Dec 1, 8:14 PM. Not seen in this one.", "more": 0,
                   "rows": [{"id": "c100000%d-0000-4000-8000-00000000000%d" % (i, i), "title": "Invented Carried Run %d" % i,
                             "giver": "Example Shipping", "kind_name": "Hauling", "progress": "0 of 2 done", "pinned": False}
                            for i in (1, 2)]}
        m1["carried"] = dict(carried, rows=carried["rows"][1:])
        m2 = json.loads(json.dumps(self.two))
        m2["carried"] = carried
        dismiss = {"path": "/api/contracts/dismiss", "body": {"mission": carried["rows"][1]["id"]}}
        self.assertEqual(self.slid(m1, m2, ".trk-crows > li:nth-child(2) .pbtn"), ([], [dismiss]), "Dismiss")

    def test_a_refused_pin_shows_the_toast_and_changes_nothing(self):
        self.show("contracts", self.two)
        self.page.js("window.__trk.answer = {status: 409, body: {ok: false, error: 'invented refusal'}}")
        before = self.page.js("document.getElementById('view-host').textContent")
        self.assertEqual(len(self.click(".trk__lead .trk__pin")), 1)
        self.assertTrue(self.page.wait("!document.getElementById('toast').hidden", 5), "the toast")
        self.assertEqual(self.page.js("document.getElementById('view-host').textContent"), before)

    def test_dismiss_and_the_waiting_word(self):
        m = json.loads(json.dumps(self.two))
        m["carried"] = {"text": "Held when the last session ended, Dec 1, 8:14 PM. Not seen in this one.", "more": 0,
                        "rows": [{"id": "c1000001-0000-4000-8000-000000000001", "title": "Invented Carried Haul", "giver": "Example Shipping",
                                  "kind_name": "Hauling", "progress": "0 of 2 done", "pinned": True},
                                 {"id": "c1000002-0000-4000-8000-000000000002", "title": "Invented Courier Run", "giver": "Example Courier",
                                  "kind_name": "Delivery", "progress": "1 of 3 done", "pinned": False}]}
        pin = {"mission": "c1000001-0000-4000-8000-000000000001", "title": None, "text": "Pinned 4:20 PM", "waiting": True, "dropped": False}
        self.show("contracts", m, {"pin": pin})
        self.no_errors()
        self.assertEqual(self.text(".trk__carried .trk__tag", True), ["Pinned · waiting"], "U74: on the pin's carried row")
        self.assertEqual(self.click(".trk-crow:nth-child(2) .pbtn"),
                         [{"path": "/api/contracts/dismiss", "body": {"mission": "c1000002-0000-4000-8000-000000000002"}}])
        self.show("contracts", m, {"pin": dict(pin, waiting=False)})
        self.assertEqual(self.text(".trk__carried .trk__tag", True), ["Pinned"], "waiting only from picks.pin.waiting")
        self.assertFalse(self.page.js("/waiting/i.test(document.getElementById('view-host').textContent"
                                      " + document.getElementById('panel').textContent)"), "no waiting word anywhere")

    # --- item 2: the desk panel's pin row (U70, U74)
    def test_the_desk_panel_s_pin_row(self):
        pin = {"mission": self.two["held"][0]["id"], "title": self.two["held"][0]["title"], "text": "Pinned 4:20 PM",
               "waiting": False, "dropped": False}
        self.show("contracts", self.two, {"pin": pin})
        grp = "#panel .ppick__grp[data-group=pin]"
        self.assertEqual(self.text(grp + " b"), pin["title"])
        self.assertEqual(self.text(grp + " .ppick__when"), "Pinned 4:20 PM")
        self.assertEqual(self.text(grp + " .ppick__acts .pbtn", True), ["Contracts", "Clear"])
        self.assertEqual(self.page.js("Array.from(document.querySelectorAll('#panel .ppick__grp')).map((g) => g.dataset.group)"),
                         ["ores", "place", "contracts", "goods", "shops", "blueprints", "pin"])      # shops: T1079
        # the goods group since CG2 part B2; the blueprints group since AC3 part T, after the goods group and before the
        # pin's, drawn exactly when picks.crafts is an object (the service's picks carry it)
        self.assertEqual(self.click(grp + " .ppick__acts .pbtn:first-child"), [{"path": "/api/view", "body": {"view": "contracts"}}])
        self.show("contracts", self.two, {"pin": dict(pin, waiting=True, title="Invented Carried Haul")})
        self.assertEqual(self.text(grp + " .ppick__when"), "Waiting: not held in this session")
        self.assertEqual(self.text(grp + " b"), "Invented Carried Haul", "a waiting pin's title, from the ledger (T456)")
        self.assertEqual(self.click(grp + " .ppick__acts .pbtn:last-child"), [{"path": "/api/picks/pin", "body": {"mission": None}}])
        self.show("contracts", self.two, {"pin": None})
        self.assertEqual(self.page.js("document.querySelectorAll(%s).length" % json.dumps(grp)), 0, "no pin, no row")

    # --- VW-19: one card, held[0]; the rows carry no place, payout part or site
    def three(self):
        m = json.loads(json.dumps(self.two))
        third = json.loads(json.dumps(m["held"][0]))
        third.update(id="a3000003-0000-4000-8000-000000000003", n=3, leads=False, title="Invented Third Contract",
                     objective={"text": "Reach Invented Yard", "count": None})
        m["held"].append(third)
        m["head"] = dict(m["head"], held=3, text="3 contracts held")
        for c in m["held"]:
            c["where"] = {"text": "Invented Station Cargo Deck", "from": "objective", "current": True}
        return m

    def test_vw19_one_card_and_its_objective_the_largest_text(self):
        m = self.three()
        self.show("contracts", m)
        self.no_errors()
        self.assertEqual(self.text(".trk__lead .contract__title", True), [m["held"][0]["title"]], "exactly one card, held[0]")
        self.assertEqual(self.text(".trk-trow__title", True), [m["held"][1]["title"], m["held"][2]["title"]])
        self.assertEqual(self.page.js("document.querySelectorAll('.trk-trow .trk__where, .trk-trow .trk__pay, .trk-trow .trk__site,"
                                      " .trk-trow .contract__count').length"), 0, "no place, payout part or site on a row")
        self.assertEqual(self.text(".trk__lead .trk__where"), m["held"][0]["where"]["text"])
        sizes = self.page.js("""(() => {
          const px = (n) => parseFloat(getComputedStyle(n).fontSize);
          const obj = document.querySelector('.trk__lead .obj__t');
          const texts = Array.from(document.querySelectorAll('#view-host *')).filter((n) => n !== obj && n.getClientRects().length
            && Array.from(n.childNodes).some((c) => c.nodeType === 3 && c.textContent.trim()));
          return { obj: px(obj), others: Math.max(...texts.map(px)),
                   rows: Math.max(...Array.from(document.querySelectorAll('.trk-trow__obj')).map(px)) };
        })()""")
        self.assertGreaterEqual(sizes["obj"], sizes["others"], sizes)
        self.assertGreater(sizes["obj"], sizes["rows"], sizes)

    # --- VW-20, U81, U80: the two forms of the brief, strong words by key, the end word's color by tone
    def test_vw20_u80_the_brief_and_the_strong_words(self):
        m = self.three()
        row = {"law": "Lawful", "unlawful": False, "shape": "Hauling", "solo": "Manageable alone", "risk": None,
               "group": None, "needs": None, "marks": None, "site": None}
        m["held"][1]["brief"] = row
        m["held"][2]["brief"] = dict(row, group="Invented group word")
        m["ended"] = {"more": 0, "rows": [{"title": "Invented Ended %d" % i, "giver": "Example", "end": "Invented end %d" % i,
                                           "tone": tone, "text": "4:5%d PM" % i, "pay": None} for i, tone in enumerate(("ok", "bad", None))]}
        for unlawful in (False, True):
            m["held"][0]["brief"]["unlawful"] = unlawful
            m["held"][1]["brief"]["unlawful"] = unlawful
            self.show("contracts", m)
            self.no_errors()
            rows = self.text(".trk-trow__brief", True)
            self.assertEqual(rows, ["Lawful · Hauling · Manageable alone", "Lawful · Hauling · Invented group word"])
            strong = self.text(".trk-trow__brief b", True)
            self.assertEqual(strong, (["Lawful"] if unlawful else []) + ["Invented group word"], "U80: by the keys")
            self.assertEqual("Lawful" in self.text(".trk__lead .trk__brief b", True), unlawful)
        colors = self.page.js("""(() => {
          const probe = (v) => { const s = document.createElement('span'); s.style.color = 'var(' + v + ')';
            document.getElementById('view-host').appendChild(s); const c = getComputedStyle(s).color; s.remove(); return c; };
          return { got: Array.from(document.querySelectorAll('.trk-erow__end')).map((n) => getComputedStyle(n).color),
                   want: [probe('--c-ok'), probe('--c-bad'), probe('--c-text-3')] };
        })()""")
        self.assertEqual(colors["got"], colors["want"], "ok, bad and muted, by the tone")

    # --- two columns from the view region's width (1500 px), not the window's
    def test_two_columns_in_l_off_one_in_l_on(self):
        self.addCleanup(lambda: (self.page.size(1080, 1920), self.page.js("document.documentElement.dataset.terminal = 'off'")))
        cols = "getComputedStyle(document.querySelector('.trk__cols')).gridTemplateColumns.split(' ').length"
        for term, want in (("off", 2), ("on", 1)):
            self.page.size(1920, 1080)
            self.page.js("document.documentElement.dataset.terminal = %s" % json.dumps(term))
            self.show("contracts", self.three())
            self.assertEqual(self.page.js(cols), want, "L-%s" % term)
        self.page.size(1080, 1920)
        self.page.js("document.documentElement.dataset.terminal = 'off'")
        self.show("contracts", self.three())
        self.assertEqual(self.page.js(cols), 1, "P-off")

    # --- U75: "Contracts" in the desk panel's "Show a view", after Mission
    def test_the_view_in_show_a_view(self):
        self.show("now", self.six["now"])
        views = self.page.js("Array.from(document.querySelectorAll('#picks .pick')).map((b) => b.dataset.view)")
        self.assertEqual(views[views.index("mission") + 1], "contracts")
        self.assertEqual(self.click("#picks .pick[data-view=contracts]"), [{"path": "/api/view", "body": {"view": "contracts"}}])


# ---------------------------------------------------------------- the design's screens, in the model's shape
# The tracker mockup's screens (their data is the mockup's build.py,
# in the main checkout's git-ignored dashboard/data/design/updates/tracker/), written as views.contracts_view
# sends them (STATE.md, "`contracts`"). Every word and figure is the mockup's, every name invented; a "?" of the
# mockup is the model's null, which the page draws as "?". The objective's numbers are the model's `obj_n`, `obj_of`.
def _trk_cut300(s):
    while len(s) < 300:
        s = s + " " + s
    return s[:300].rstrip()


TRK_T_LONG = "Verified Bounty: Example Target With A Long Name at Example Mining Facility Tertiary Yard"
TRK_T300 = _trk_cut300(TRK_T_LONG + ", then Example Second Target With A Long Name at Example Outpost Delta Ring, and Example Third "
                       "Target at Example Relay")
TRK_O300 = _trk_cut300("Neutralize Example Target With A Long Name and every escort ship that answers its call near Example Mining "
                       "Facility Tertiary Yard, then return to the contract's drop point")
TRK_PLACE60 = "Example Mining Facility Tertiary Yard, Example Outer Rim Sec"
TRK_G32 = "Highpoint Wilderness Specialists"
TRK_EST = "SCMDB, Dec 5"
TRK_NOOBJ = {"yet": "No objective in the log yet", "open": "No open objective in the log"}
TRK_B_BOUNTY = dict(law="Lawful", shape="Ship bounty", solo="Manageable alone", risk="Ship could be lost", needs="Journeyman or higher",
                    marks="From the start")
TRK_B_HAUL = dict(law="Lawful", shape="Hauling", solo="Manageable alone")
TRK_B_LONG = dict(law="Unlawful", shape="Courier with a ship fight", solo="Extremely hard to manage alone", group="Not soloable",
                  risk="Without help Player and Ship die", needs="Junior Contractor to Senior Contractor",
                  marks="From the start; at 34% left")
TRK_SITE_LONG = {"where": "In the open", "own": "The site's own people, if any, are hostile by default", "candidates": "37 sites"}
TRK_SITE_Q = {"where": "?", "own": "?", "candidates": "?"}
assert (len(TRK_T300), len(TRK_O300), len(TRK_PLACE60), len(TRK_G32)) == (300, 300, 60, 32)


def trk_c(n=1, title="Courier Run", giver="FTL Courier", kind="Delivery", setting="Ship", leads=False, pinned=False, can_pin=True,
          accepted="Accepted 4:30 PM", obj=None, count=None, done=None, where=None, window=None, pay=None, rep=None, bp=None,
          partial=None, brief=None, site=None, noobj=None):
    """A held row as views.contract_row makes it, from the mockup's C() (its `time` is `window` here)."""
    b = None
    if brief:
        b = dict(dict.fromkeys(("law", "shape", "solo", "group", "risk", "needs", "marks")), **brief)
        b.update(unlawful=None if b["law"] is None else b["law"] == "Unlawful", site=site)
    known = pay not in (None, "?")
    return {"id": "e%07d-0000-4000-8000-%012d" % (n, n), "n": n, "title": title, "giver": giver, "kind_name": kind,
            "view": {"Bounty": "combat", "Hauling": "cargo"}.get(kind, "mission"), "setting": setting, "status": "active",
            "leads": leads, "pinned": pinned, "can_pin": can_pin,
            "accepted": {"text": accepted, "ms": 1795738200000} if accepted else None,
            "objective": {"text": obj, "count": count, "obj_n": int(count.split()[1]) if count else None,
                          "obj_of": int(count.split()[3]) if count else None} if obj else None,
            "no_objective": None if obj else TRK_NOOBJ[noobj or "yet"],
            "progress": {"done": 0, "open": 1, "failed": 0, "text": done},
            "where": {"text": where, "from": "objective", "current": True} if where else None,
            "time": {"window": True, "text": window, "ends_ms": None} if window else None,
            "payout": {"pay": pay if known else None, "pay_from": ("estimate" if pay.startswith("est.") else "log") if known else None,
                       "rep": rep, "blueprints": bp, "partial": partial},
            "brief": b, "unmapped": False}


TRK_BOUNTY = dict(title=TRK_T_LONG, giver="Bounty Hunters Guild", kind="Bounty", obj="Neutralize Example Target", count="Objective 2 of 3",
                  done="1 of 3 done", where="Example Yard", pay="est. 15,000 aUEC", rep="+100 with Bounty Hunters Guild",
                  bp="25%: one of 12 in Example Pool", brief=TRK_B_BOUNTY)
TRK_HAUL_NOOBJ = dict(title="Direct Bulk Cargo Haul", giver="Covalex Shipping", kind="Hauling", accepted="Accepted 4:41 PM",
                      window="Delivery window: ?", pay="50,250 aUEC", rep="+40 with Covalex Shipping", brief=TRK_B_HAUL)
TRK_HAUL_PIN = dict(title="Direct Bulk Cargo Haul", giver="Covalex Shipping", kind="Hauling", accepted="Accepted 4:12 PM",
                    obj="Go to Example Station Cargo Deck", count="Objective 1 of 2", done="0 of 2 done", where="Example Station Cargo Deck",
                    window="Delivery window: ?", pay="50,250 aUEC", rep="+40 with Covalex Shipping", brief=TRK_B_HAUL, leads=True,
                    pinned=True)
TRK_COURIER = dict(title="Courier Run", giver="FTL Courier", kind="Delivery", accepted="Accepted 4:38 PM",
                   obj="Pick up the parcel at Example Outpost", count="Objective 1 of 3", done="0 of 3 done", pay="15,250 aUEC",
                   brief=dict(law="Lawful", shape="Delivery", solo="Manageable alone"))
TRK_CARRY_T = "Held when the last session ended, Dec 1, 8:14 PM. Not seen in this one."
TRK_LAST_T = "As the last session ended, Dec 1, 8:14 PM"
TRK_HIST = ("Last 7 days: 14 completed, 1 failed, 2 abandoned", [("Covalex Shipping", 8), ("Bounty Hunters Guild", 4)],
            "61,000 aUEC printed by the log")
TRK_HIST_LONG = ("Last 7 days, at least: 114 completed, 12 failed, 21 abandoned, 3 withdrawn",
                 [("Covalex Shipping", 48), (TRK_G32, 31), ("Bounty Hunters Guild", 22), ("FTL Courier", 13)],
                 "1,234,500 aUEC printed by the log")
TRK_ENDED_2 = [("Courier Run", "FTL Courier", "Complete", "4:52 PM", "15,250 aUEC"),
               ("Box Delivery To Example Station", "Covalex Shipping", "Abandoned", "4:21 PM", None)]


def trk_nn(base, n, **k):
    return trk_c(**dict(base, n=n, **k))


def trk_group(text, rows, more=0):
    return {"text": text, "more": more,
            "rows": [{"id": "c%07d-0000-4000-8000-%012d" % (i + 1, i + 1), "title": r["title"], "giver": r["giver"],
                      "kind_name": r["kind"], "progress": r.get("done"), "pinned": bool(r.get("pinned"))} for i, r in enumerate(rows)]}


def trk_ended(rows, more=0):
    return {"more": more, "rows": [{"title": a, "giver": b, "end": w, "tone": "ok" if w == "Complete" else "bad" if w == "Failed" else None,
                                    "text": tm, "pay": p} for a, b, w, tm, p in rows]}


def trk_model(n, text, kinds=None, held=(), more=0, carried=None, last=None, ended=None, history=None, note=None, est=None):
    held = list(held)
    hist = None
    if history:
        hist = {"text": history[0], "at_least": "at least" in history[0], "by_giver": [{"giver": g, "done": d} for g, d in history[1]],
                "pay": history[2]}
    return {"view": "contracts", "head": {"held": n, "text": text, "kinds": kinds, "pinned": any(c["pinned"] for c in held)},
            "held": held, "more_held": more, "est_from": est, "note": note, "carried": carried, "last": last, "ended": ended,
            "history": hist}


def trk_pin(row, waiting=False):
    """The board's picks.pin for a held or carried row (a waiting pin's title from the ledger's carried row, T456)."""
    return {"mission": row["id"], "title": row["title"], "text": "Pinned 4:20 PM", "waiting": waiting, "dropped": False}


def trk_screens():
    """The mockup's screens this stage builds, by the design's names: {name: (model, the board's picks.pin, bare)}.
    `bare`: no game running, no ship band (the mockup's shell "bare")."""
    S = {}
    a2 = dict(n=2, text="2 contracts held", kinds="1 bounty, 1 hauling", est=TRK_EST)
    S["a1-empty-tr2"] = (trk_model(0, "No contract held", history=TRK_HIST), None, False)
    S["a1-empty-nohist"] = (trk_model(0, "No contract held"), None, False)
    S["a2-two"] = (trk_model(held=[trk_nn(TRK_BOUNTY, 1, leads=True), trk_nn(TRK_HAUL_NOOBJ, 2)], **a2), None, False)
    S["a2-haul-leads"] = (trk_model(held=[trk_nn(TRK_HAUL_NOOBJ, 1, leads=True), trk_nn(TRK_BOUNTY, 2)], **a2), None, False)
    a3 = dict(n=3, text="3 contracts held", kinds="1 bounty, 1 delivery, 1 hauling", est=TRK_EST,
              held=[trk_nn(TRK_HAUL_PIN, 1), trk_nn(TRK_BOUNTY, 2), trk_nn(TRK_COURIER, 3)], ended=trk_ended(TRK_ENDED_2),
              history=TRK_HIST)
    S["a3-three"] = (trk_model(**a3), trk_pin(a3["held"][0]), False)
    ended6 = TRK_ENDED_2 + [("Verified Bounty: Example Target", "Bounty Hunters Guild", "Withdrawn", "3:58 PM", None),
                            ("Direct Bulk Cargo Haul", "Covalex Shipping", "Failed", "3:31 PM", None),
                            ("Courier Run", "FTL Courier", "Complete", "3:02 PM", "9,800 aUEC"),
                            ("Assassination: Example Target", "Bounty Hunters Guild", "Complete", "2:47 PM", "31,000 aUEC")]
    S["a3-three-ended6"] = (trk_model(**dict(a3, ended=trk_ended(ended6))), trk_pin(a3["held"][0]), False)
    S["a9-partfailed"] = (trk_model(**dict(a3, ended=None)), trk_pin(a3["held"][0]), False)
    lead4 = trk_c(n=1, title=TRK_T300, giver=TRK_G32, kind="Bounty", setting="On foot", leads=True, pinned=True, accepted="Accepted 11:58 AM",
                  obj=TRK_O300, count="Objective 12 of 14", done="11 of 14 done", where=TRK_PLACE60, window="Delivery window: ?",
                  pay="est. 1,234,500 aUEC", rep="+1,250 with " + TRK_G32, bp="100%: 5 pools: Example Pool (12), Other Pool (4), +3 more",
                  partial="Pays 76% at 76 to 99% done, 45% at 51 to 75%, 15% at 26 to 50%", brief=TRK_B_LONG, site=TRK_SITE_LONG)
    rows4 = [trk_nn(TRK_BOUNTY, 2, title=TRK_T300, giver=TRK_G32, obj=TRK_O300, count="Objective 12 of 14", done="11 of 14 done",
                    pay="est. 1,234,500 aUEC", brief=TRK_B_LONG, window="Delivery window: ?"),
             trk_nn(TRK_HAUL_NOOBJ, 3), trk_nn(TRK_COURIER, 4), trk_nn(TRK_BOUNTY, 5, pay="1,234,500 aUEC"),
             trk_nn(TRK_HAUL_PIN, 6, leads=False, pinned=False, obj=None, noobj="open", count=None, done="2 of 2 done", where=None),
             trk_nn(TRK_COURIER, 7, pay=None, brief=None),
             trk_nn(TRK_BOUNTY, 8, title="Assassination: Example Target", obj="Eliminate Example Target", pay="?")]
    carry6 = [dict(title="Direct Bulk Cargo Haul", giver="Covalex Shipping", kind="Hauling", done="0 of 2 done"),
              dict(title=TRK_T300, giver=TRK_G32, kind="Bounty", done="11 of 14 done"),
              dict(title="Courier Run", giver="FTL Courier", kind="Delivery", done="1 of 3 done"),
              dict(title="Verified Bounty: Example Target", giver="Bounty Hunters Guild", kind="Bounty", done=None),
              dict(title="Box Delivery To Example Station", giver="Covalex Shipping", kind="Delivery", done="0 of 1 done"),
              dict(title="Salvage Contract: Example Wreck", giver="Example Salvage Co", kind="Salvage", done="0 of 2 done")]
    ended6l = [("Courier Run", "FTL Courier", "Complete", "4:52 PM", "15,250 aUEC"), (TRK_T300, TRK_G32, "Failed", "4:40 PM", None),
               ("Box Delivery To Example Station", "Covalex Shipping", "Abandoned", "4:21 PM", None),
               ("Verified Bounty: Example Target", "Bounty Hunters Guild", "Withdrawn", "3:58 PM", None),
               ("Direct Bulk Cargo Haul", "Covalex Shipping", "Complete", "3:31 PM", "1,234,500 aUEC"),
               ("Courier Run", "FTL Courier", "Complete", "3:02 PM", "9,800 aUEC")]
    S["a4-fullest"] = (trk_model(12, "12 contracts held", "5 hauling, 4 bounty, 2 delivery, 1 other", held=[lead4] + rows4, more=4,
                                 carried=trk_group(TRK_CARRY_T, carry6, 1), ended=trk_ended(ended6l, 2), history=TRK_HIST_LONG,
                                 est=TRK_EST), trk_pin(lead4), False)
    c5 = [dict(title="Direct Bulk Cargo Haul", giver="Covalex Shipping", kind="Hauling", done="0 of 2 done", pinned=True),
          dict(title="Courier Run", giver="FTL Courier", kind="Delivery", done="1 of 3 done")]
    g5 = trk_group(TRK_CARRY_T, c5)
    S["a5-carried"] = (trk_model(0, "No contract held", carried=g5, history=TRK_HIST), trk_pin(g5["rows"][0], True), False)
    nb = dict(brief=None, rep=None, bp=None, partial=None, window=None)
    S["a6-nobriefs"] = (trk_model(3, "3 contracts held", "1 bounty, 1 delivery, 1 hauling",
                                  held=[trk_nn(TRK_HAUL_PIN, 1, pay="?", **nb), trk_nn(TRK_BOUNTY, 2, pay="?", **nb), trk_nn(TRK_COURIER, 3, **nb)],
                                  ended=trk_ended(TRK_ENDED_2), history=TRK_HIST, note="The contract table is missing: no briefs."),
                        trk_pin(trk_nn(TRK_HAUL_PIN, 1)), False)
    S["a7-catching"] = (trk_model(held=[trk_nn(TRK_BOUNTY, 1, leads=True, can_pin=False), trk_nn(TRK_HAUL_NOOBJ, 2, can_pin=False)], **a2),
                        None, False)
    last3 = [dict(title="Direct Bulk Cargo Haul", giver="Covalex Shipping", kind="Hauling", done="1 of 2 done", pinned=True),
             dict(title=TRK_T_LONG, giver="Bounty Hunters Guild", kind="Bounty", done="1 of 3 done"),
             dict(title="Courier Run", giver="FTL Courier", kind="Delivery", done=None)]
    g8 = trk_group(TRK_LAST_T, last3)
    S["a8-nogame"] = (trk_model(0, "No game running", last=g8, ended=trk_ended(TRK_ENDED_2), history=TRK_HIST), trk_pin(g8["rows"][0]), True)
    foot = trk_c(n=1, title="Clear Out Example Outpost", giver="Example Security", kind="Bounty", setting="On foot", leads=True,
                 accepted="Accepted 5:02 PM", obj="Defeat the hostiles at the site", count="Objective 1 of 2", done="0 of 2 done",
                 window="Delivery window: ?", pay="?", brief=dict(law="Lawful", shape="Ground bounty", solo="Manageable alone"), site=TRK_SITE_Q)
    S["a10-unknown"] = (trk_model(2, "2 contracts held", "1 bounty, 1 hauling", held=[foot, trk_nn(TRK_HAUL_NOOBJ, 2, pay="?")]), None, False)
    c11 = c5[1:] + [dict(title="Box Delivery To Example Station", giver="Covalex Shipping", kind="Delivery", done="0 of 1 done")]
    S["a11-change"] = (trk_model(held=[trk_nn(TRK_BOUNTY, 1, leads=True), trk_nn(TRK_HAUL_NOOBJ, 2)], carried=trk_group(TRK_CARRY_T, c11), **a2),
                       None, False)
    lead12 = trk_nn(TRK_HAUL_PIN, 1, rep="+40 with Covalex Shipping")
    rows12 = [trk_nn(TRK_BOUNTY, 2, bp=None), trk_nn(TRK_HAUL_NOOBJ, 3), trk_nn(TRK_COURIER, 4),
              trk_nn(TRK_BOUNTY, 5, obj="Eliminate Example Target near the yard's eastern pad", count="Objective 1 of 2", done="0 of 2 done",
                     pay="est. 22,000 aUEC"),
              trk_nn(TRK_HAUL_PIN, 6, leads=False, pinned=False, title="Stellar Cargo Run To Example Port", obj="Go to Example Port Freight Elevator",
                     where="Example Port Freight Elevator", pay="38,900 aUEC", accepted="Accepted 3:55 PM"),
              trk_nn(TRK_COURIER, 7, title="Box Delivery To Example Station", obj="Collect the box at Example Outpost Delta",
                     count="Objective 1 of 2", done="0 of 2 done", pay="9,800 aUEC", accepted="Accepted 3:40 PM"),
              trk_nn(TRK_BOUNTY, 8, title="Assassination: Example Target", obj="Eliminate Example Target", count="Objective 1 of 1",
                     done="0 of 1 done", pay="est. 31,000 aUEC", accepted="Accepted 3:21 PM")]
    S["a12-eight-usual"] = (trk_model(8, "8 contracts held", "3 hauling, 3 bounty, 2 delivery", held=[lead12] + rows12,
                                      ended=trk_ended(TRK_ENDED_2), history=TRK_HIST, est=TRK_EST), trk_pin(lead12), False)
    cl = dict(title=TRK_T300, giver=TRK_G32, kind="Bounty", done="11 of 14 done")
    carry_long = [dict(cl, pinned=True)] + [dict(cl) for _ in range(5)]
    ended_long = [(TRK_T300, TRK_G32, w, tm, "1,234,500 aUEC" if w == "Complete" else None)
                  for w, tm in zip(("Complete", "Failed", "Abandoned", "Withdrawn", "Complete", "Complete"),
                                   ("4:52 PM", "4:40 PM", "4:21 PM", "3:58 PM", "3:31 PM", "3:02 PM"))]
    g5f = trk_group(TRK_CARRY_T, carry_long, 1)
    S["a5-carried-fullest"] = (trk_model(0, "No contract held", carried=g5f, history=TRK_HIST_LONG), trk_pin(g5f["rows"][0], True), False)
    g8f = trk_group(TRK_LAST_T, carry_long, 1)
    S["a8-nogame-fullest"] = (trk_model(0, "No game running", last=g8f, ended=trk_ended(ended_long, 2), history=TRK_HIST_LONG),
                              trk_pin(g8f["rows"][0]), True)
    S["a13-ended-fullest"] = (trk_model(0, "No contract held", ended=trk_ended(ended_long, 2), history=TRK_HIST_LONG), None, False)
    return S


# The design's table, "How many rows fit": held rows drawn of the model's 8, longest (a4-fullest) and usual
# (a12-eight-usual), by region: (width, height, terminal, the hand-pick bar) -> (longest, usual).
TRK_REGIONS = (("P-off", 1080, 1920, "off", False), ("L-off", 1920, 1080, "off", False), ("P-on", 1080, 1920, "on", False),
               ("L-on", 1920, 1080, "on", False), ("P-off", 1080, 1920, "off", True), ("L-off", 1920, 1080, "off", True),
               ("P-on", 1080, 1920, "on", True), ("L-on", 1920, 1080, "on", True))
TRK_DESIGN_HELD = {("P-off", False): (8, 8), ("L-off", False): (8, 8), ("P-on", False): (7, 8), ("L-on", False): (5, 6),
                   ("P-off", True): (8, 8), ("L-off", True): (8, 8), ("P-on", True): (6, 8), ("L-on", True): (3, 5)}
# The built page's figures below the design's, as measured on Dec 7, 2026 (T453): one row each, in L-on. A
# measurement the design states that the built page cannot meet: it went to the lead with what takes the room
# (L-on in a seat 1140x811, with the bar 1140x725; the leading card 419 px at the longest values, 333 at usual
# lengths; a held row 68 to 69 px; the "+N more held" line 31 px; the first row counted away does not fit even with
# every other unit hidden, TRK_U73). The test fails when the set changes, better or worse: either is news.
TRK_BELOW_DESIGN = {("L-on", False, "a4-fullest"): 4, ("L-on", True, "a12-eight-usual"): 4}
# Each pinned with its figure, held rows drawn (review T453, finding 3): a further drop fails as a change of the set does.

# U79 (review T453, finding 1): a group's first row is never counted away on its own: no `data-cut` and no `data-drop`
# on the first row of a carried, `last` or ended group
TRK_FIRST_ROWS = r"""
(() => Array.from(document.querySelectorAll('#view-host .trk-crows, #view-host .trk-erows'))
  .filter((ul) => { const f = ul.firstElementChild; return !!f && (f.hasAttribute('data-cut') || f.hasAttribute('data-drop')); })
  .map((ul) => "the " + ul.className + " group's first row can be counted away by itself (U79)"))()
"""

# LEAD_FEED with the board's picks.pin of the test's own (`__feed.pin`, when not undefined)
TRK_SEAT_FEED = LEAD_FEED.replace("        if (g.seat) p.board.readouts = g.seat;\n",
                                  "        if (g.seat) p.board.readouts = g.seat;\n"
                                  "        if (g.pin !== undefined) p.board.picks = Object.assign({}, p.board.picks || {}, { pin: g.pin });\n")
assert TRK_SEAT_FEED != LEAD_FEED

# What the fit left in the Contracts view: the held rows drawn (the leading card counted), their numbers, whether
# each drawn row shows its title and objective line, the "+N more held" line; each group (carried or `last`, the
# ended group): drawn, its rows drawn, its first row drawn, its "+N more" line; the leading objective's size; a
# row's short brief cut on its line; text painted sideways past its box or the view, an element past the view;
# anything that scrolls; whether the ship band and the hand-pick bar are drawn.
TRK_FIT = r"""
(() => {
  const host = document.getElementById("view-host"), v = document.getElementById("view");
  const vis = (n) => !!n && n.getClientRects().length > 0 && !n.closest(".is-cut");
  const lead = host.querySelector(".trk__lead"), rows = Array.from(host.querySelectorAll(".trk-trow")).filter(vis);
  const mh = host.querySelector(".trk__more[data-word=held]");
  const grp = (sec) => {
    if (!sec) return null;
    const rs = Array.from(sec.querySelectorAll(".trk-crow, .trk-erow")), mo = sec.querySelector(":scope > .trk__more");
    return { drawn: vis(sec), rows: rs.filter(vis).length, all: rs.length, first: vis(rs[0]),
             more: vis(mo) && !mo.hidden && mo.textContent.trim() ? mo.textContent.trim() : null };
  };
  const hr = host.getBoundingClientRect(), past = [];
  for (const el of host.querySelectorAll("*")) {
    if (el.closest("svg") || !vis(el)) continue;
    const b = el.getBoundingClientRect();
    if (b.width && (b.left < hr.left - 0.5 || b.right > hr.right + 0.5 || b.bottom > hr.bottom + 0.5))
      past.push("past the view: " + (el.getAttribute("class") || el.tagName) + ": " + el.textContent.trim().slice(0, 40));
  }
  const w = document.createTreeWalker(host, NodeFilter.SHOW_TEXT);
  for (let t = w.nextNode(); t; t = w.nextNode()) {
    const el = t.parentElement;
    if (!t.textContent.trim() || !vis(el) || el.closest("svg")) continue;
    let box = el;
    while (box !== host && /^(inline|contents)$/.test(getComputedStyle(box).display)) box = box.parentElement;
    const br = box.getBoundingClientRect(), rg = document.createRange();
    rg.selectNodeContents(t);
    for (const r of rg.getClientRects()) {
      if (!r.width) continue;
      let l = r.left, rt = r.right;
      for (let a = el; a && host.contains(a); a = a.parentElement) {
        if (getComputedStyle(a).overflowX === "visible") continue;
        const b = a.getBoundingClientRect();
        l = Math.max(l, b.left); rt = Math.min(rt, b.right);
      }
      if (rt > l && (l < br.left - 0.5 || rt > br.right + 0.5))
        past.push("text past its box: " + (box.getAttribute("class") || box.tagName) + ": " + t.textContent.trim().slice(0, 40));
    }
  }
  const scrolls = [v, host].concat(Array.from(host.querySelectorAll("*")).filter((n) => /auto|scroll/.test(getComputedStyle(n).overflowY)))
    .filter((n) => n.scrollHeight > n.clientHeight + 1 || n.scrollWidth > n.clientWidth + 1).map((n) => n.id || n.getAttribute("class"));
  const obj = host.querySelector(".trk__lead .obj__t");
  const band = document.getElementById("band"), bar = document.getElementById("pickbar");
  return {
    region: [Math.round(v.getBoundingClientRect().width), Math.round(v.getBoundingClientRect().height)],
    lead: vis(lead), held: (vis(lead) ? 1 : 0) + rows.length,
    ns: rows.map((r) => r.querySelector(".trk-trow__n").textContent),
    whole: rows.filter((r) => !(vis(r.querySelector(".trk-trow__title")) && vis(r.querySelector(".trk-trow__obj")))).length === 0,
    more: vis(mh) && !mh.hidden && mh.textContent.trim() ? mh.textContent.trim() : null,
    carried: grp(host.querySelector(".trk__carried")), ended: grp(host.querySelector(".trk__ended")),
    objPx: vis(obj) ? parseFloat(getComputedStyle(obj).fontSize) : null,
    briefs: Array.from(host.querySelectorAll(".trk-trow__brief")).filter(vis).map((n) => n.scrollWidth > n.clientWidth ? "cut" : "whole"),
    past: past, scrolls: scrolls,
    band: !!band && band.getClientRects().length > 0, bar: !!bar && bar.getClientRects().length > 0 && !bar.hidden,
  };
})()
"""

# U73: with every other unit that may give way hidden, the first held row the fit counted away put back: does the
# view still overflow? Everything is put back as it was, in the same evaluation. Null when no held row is counted.
TRK_U73 = r"""
(() => {
  const host = document.getElementById("view-host"), v = document.getElementById("view");
  const counted = Array.from(host.querySelectorAll(".trk-trow")).filter((r) => r.classList.contains("is-cut"));
  if (!counted.length) return null;
  const first = counted[0], others = Array.from(host.querySelectorAll("[data-cut]")).filter((n) => !n.classList.contains("trk-trow"));
  const was = others.map((n) => n.classList.contains("is-cut")), more = host.querySelector(".trk__more[data-word=held]");
  const moreWas = more.hidden;
  for (const n of others) n.classList.add("is-cut");
  first.classList.remove("is-cut");
  if (counted.length === 1 && more.dataset.base === "0") more.hidden = true;
  const over = v.scrollHeight > v.clientHeight + 1;
  first.classList.add("is-cut");
  others.forEach((n, i) => n.classList.toggle("is-cut", was[i]));
  more.hidden = moreWas;
  return { over: over, n: first.querySelector(".trk-trow__n").textContent, hidden: others.length };
})()
"""


@unittest.skipUnless(find_edge() and sys.platform == "win32", "needs Edge on Windows (set SCDASH_EDGE)")
@browser_gate.real_browser
class ContractsFitInTheBrowser(_StreamPage, unittest.TestCase):
    """Stage TR2's frames, the held rows' fit (U73), the groups' first rows (U79), the row's short brief
    never cut (VW-20), against the design's table "How many rows fit": the mockup's screens in the
    model's shape (trk_screens), in the eight regions (P-on, P-off, L-on, L-off; in a seat, and in a seat with
    the hand-pick bar), and the screens of no game running bare (no ship band). One service on run_a.log with a
    played stream, seated; the page fed through TRK_SEAT_FEED. The figures go to stderr for the stage's report."""

    @classmethod
    def setUpClass(cls):
        cls.S = trk_screens()
        cls.scene = Scene("run_a.log", until="2026-11-27T00:03:10.000Z", plan=RUN_A_PLAN, terminal=True, stream=True,
                          settings={"keepalive_seconds": 2})
        cls.addClassCleanup(cls.scene.stop)
        cls.scene.start()
        cls.edge = Edge(find_edge())
        cls.addClassCleanup(cls.edge.close)
        cls.page = cls.edge.new_page(cls.scene.url, before=(TRK_SEAT_FEED,))
        cls.addClassCleanup(cls.page.close)
        cls.page.call("Page.bringToFront")
        if not cls.page.wait("document.getElementById('view-host') && !document.getElementById('view-wait') && !!window.__feed.last", 20):
            raise AssertionError("the page drew nothing")
        cls.page.js("window.__feed.bare = Object.assign({}, JSON.parse(window.__feed.last).board.readouts || {}, {ship: null})")
        cls.scene.stream.seat(speed=144.0, cls="ORIG_m80", entity="TEST_M80_trk_1", fuel=0.9964, gear="RETRACTED", power=_power_all())
        if not cls.page.wait("(() => { const p = JSON.parse(window.__feed.last).board; return !!(p.readouts && p.readouts.ship); })()", 20):
            raise AssertionError("no seat in the state")
        cls.page.js("window.__feed.seated = JSON.parse(window.__feed.last).board.readouts")

    def tearDown(self):
        self.page.js("window.__feed.edit = null; window.__feed.pin = undefined")

    def shape(self, w, h, term):
        self.page.size(w, h)
        self.page.js("(async () => { document.documentElement.dataset.terminal = %s; await window.__feed.frames();"
                     " await window.__feed.frames(); })()" % json.dumps(term))

    def show(self, name, picked=False, edit=None):
        """The screen `name` (its model passed through `edit` when given), drawn and fitted; what TRK_FIT reads."""
        model, pin, bare = self.S[name]
        if edit:
            model = edit(json.loads(json.dumps(model)))
        self.page.js("window.__feed.seat = window.__feed.%s; window.__feed.pin = %s" % ("bare" if bare else "seated", json.dumps(pin)))
        self.page.js("window.__feed.show(%s, %s)" % (json.dumps(model), json.dumps(picked)))
        self.assertTrue(self.page.wait("document.getElementById('view-host').className === 'v v--contracts'", 10), name)
        self.page.js("(async () => { await window.__feed.frames(); await window.__feed.frames(); })()")
        got = self.page.js(TRK_FIT)
        self.assertEqual(got["band"], not bare, "%s: the ship band %s" % (name, "absent" if bare else "drawn"))
        return got

    def frame_faults(self, tag, got):
        """The frames in a region: no type under the floor, nothing painted past its box, nothing scrolls."""
        bad = ["%s: %s" % (tag, x) for x in self.page.js(SMALL_TYPE)]
        bad += ["%s: %s" % (tag, x) for x in got["past"]]
        bad += ["%s: scrolls: %s" % (tag, x) for x in got["scrolls"]]
        return bad

    @staticmethod
    def more_n(text):
        return int(re.search(r"\d+", text).group()) if text else 0

    def group_faults(self, tag, g, key):
        """U79: a group drawn draws its first row; its "+N more" line never shows without a row of it above."""
        if g is None or not g["drawn"]:
            return []
        bad = []
        if not g["first"]:
            bad.append("%s: the %s group drawn without its first row" % (tag, key))
        if g["more"] and not g["rows"]:
            bad.append("%s: the %s group's %r over no row" % (tag, key, g["more"]))
        return bad

    def first_row_faults(self, tag):
        return ["%s: %s" % (tag, x) for x in self.page.js(TRK_FIRST_ROWS)]

    # The frames, U73 (the fit), U79, VW-20: the 16 figures of the design's table
    def test_held_rows_in_the_eight_regions(self):
        figures, bad, below = {}, [], {}
        for region, w, h, term, picked in TRK_REGIONS:
            self.shape(w, h, term)
            for k, name in enumerate(("a4-fullest", "a12-eight-usual")):
                model = self.S[name][0]
                got = self.show(name, picked)
                tag = "%s %s%s" % (name, region, " + bar" if picked else ", in a seat")
                self.assertEqual(got["bar"], picked, tag)
                figures[(region, picked, name)] = (got["held"], got["objPx"])
                bad += self.frame_faults(tag, got)
                bad += self.group_faults(tag, got["carried"], "carried") + self.group_faults(tag, got["ended"], "ended")
                bad += self.first_row_faults(tag)
                if not got["lead"]:
                    bad.append("%s: the leading card not drawn" % tag)
                if not got["whole"]:
                    bad.append("%s: a drawn row without its title or objective line" % tag)
                if got["ns"] != ["%02d" % i for i in range(2, got["held"] + 1)]:
                    bad.append("%s: the rows drawn are not the first of the model's order: %s" % (tag, got["ns"]))
                if got["held"] + self.more_n(got["more"]) != model["head"]["held"]:
                    bad.append("%s: %d drawn and %r is not the head's %d" % (tag, got["held"], got["more"], model["head"]["held"]))
                if "cut" in got["briefs"]:
                    bad.append("%s: a row's short brief cut on its line (VW-20)" % tag)
                u73 = self.page.js(TRK_U73)
                if u73 is not None and not u73["over"]:
                    bad.append("%s: row %s counted away though it fits with every other unit hidden (U73)" % (tag, u73["n"]))
                if got["held"] < TRK_DESIGN_HELD[(region, picked)][k]:
                    below[(region, picked, name)] = got["held"]
                    print("\nTR2 below the design: %s: %d held rows drawn, the design's %d"
                          % (tag, got["held"], TRK_DESIGN_HELD[(region, picked)][k]), file=sys.stderr)
        print("\nTR2 held rows drawn (built / design), leading objective px:", file=sys.stderr)
        for region, w, h, term, picked in TRK_REGIONS:
            a, u = figures[(region, picked, "a4-fullest")], figures[(region, picked, "a12-eight-usual")]
            d = TRK_DESIGN_HELD[(region, picked)]
            print("  %-6s %-9s longest %d / %d (%s px)  usual %d / %d (%s px)" % (region, "+ bar" if picked else "in a seat",
                  a[0], d[0], a[1], u[0], d[1], u[1]), file=sys.stderr)
        self.assertEqual(bad, [])
        self.assertEqual(below, TRK_BELOW_DESIGN, "the figures below the design's table, each with its figure (the lead's question, T453)")

    # the carried, `last` and ended groups at their limits (the design's second table): 6 rows and the model's
    # "+N more" in every frame; U79 in each
    def test_the_groups_at_their_limits(self):
        bad, seen = [], []
        cases = [("a5-carried-fullest", "carried", "+1"), ("a13-ended-fullest", "ended", "+2")]
        for region, w, h, term, picked in TRK_REGIONS:
            self.shape(w, h, term)
            for name, key, more in cases:
                got = self.show(name, picked)
                tag = "%s %s%s" % (name, region, " + bar" if picked else ", in a seat")
                g = got[key]
                seen.append("%s: %d %s" % (tag, g["rows"], g["more"]))
                bad += self.frame_faults(tag, got) + self.group_faults(tag, got["carried"], "carried") + self.group_faults(tag, got["ended"], "ended")
                bad += self.first_row_faults(tag)
                if (g["rows"], self.more_n(g["more"])) != (6, int(more[1:])):
                    bad.append("%s: %d rows and %r, the design's 6 and %s" % (tag, g["rows"], g["more"], more))
        for region, w, h, term, picked in TRK_REGIONS[:4]:
            self.shape(w, h, term)
            got = self.show("a8-nogame-fullest")
            tag = "a8-nogame-fullest %s, bare" % region
            seen.append("%s: last %d %s, ended %d %s" % (tag, got["carried"]["rows"], got["carried"]["more"], got["ended"]["rows"],
                                                      got["ended"]["more"]))
            bad += self.frame_faults(tag, got) + self.group_faults(tag, got["carried"], "last") + self.group_faults(tag, got["ended"], "ended")
            bad += self.first_row_faults(tag)
            for key, more in (("carried", 1), ("ended", 2)):
                if (got[key]["rows"], self.more_n(got[key]["more"])) != (6, more):
                    bad.append("%s: the %s group %d and %r, the design's 6 and +%d" % (tag, key, got[key]["rows"], got[key]["more"], more))
        print("\nTR2 groups at their limits:\n  " + "\n  ".join(seen), file=sys.stderr)
        self.assertEqual(bad, [])

    # U79 at the region the review found it unguarded (T453 fix round 1, finding 1): 1920x1040 with the terminal off
    # (region 1920x771, 40 px shorter than L-off), a4-fullest in a seat: the carried group gives way whole or keeps its
    # first row; never its caption and "+N more" over no row
    def test_u79_the_carried_group_s_first_row_in_a_short_landscape(self):
        self.shape(1920, 1040, "off")
        got = self.show("a4-fullest")
        tag = "a4-fullest 1920x1040, terminal off, in a seat"
        self.assertTrue(got["carried"] is not None, "the screen has a carried group (the case is not empty)")
        self.assertEqual(self.group_faults(tag, got["carried"], "carried") + self.group_faults(tag, got["ended"], "ended")
                         + self.first_row_faults(tag), [])

    # U79's last clause: a carried group with the pin's row stays, with that row, in L-on with the bar
    def test_a_carried_group_with_the_pin_s_row_stays(self):
        def pinned(m):
            m["carried"]["rows"][0]["pinned"] = True
            return m
        self.shape(1920, 1080, "on")
        got = self.show("a4-fullest", True, pinned)
        self.assertTrue(got["carried"]["drawn"] and got["carried"]["first"], got["carried"])
        self.assertTrue(self.page.js("(() => { const r = document.querySelector('#view-host .trk__carried .trk-crow');"
                                     " return !!r && r.getClientRects().length > 0 && !!r.querySelector('.trk__tag'); })()"),
                        "the pin's row drawn, with its mark")
        # without the pin, the same region lets the group go (the case is not empty)
        got = self.show("a4-fullest", True)
        self.assertFalse(got["carried"]["drawn"], "without a pinned row the carried group gives way in L-on with the bar")

    # U73: with 3 held in P-on in a seat every row is drawn and the "+N more held" line is absent
    def test_three_held_no_more_line(self):
        self.shape(1080, 1920, "on")
        got = self.show("a3-three")
        self.assertEqual((got["held"], got["more"]), (3, None))
        self.assertFalse(self.page.js("(() => { const n = document.querySelector('#view-host .trk__more[data-word=held]');"
                                      " return !!n && !n.hidden && n.getClientRects().length > 0; })()"))


if __name__ == "__main__":
    unittest.main()

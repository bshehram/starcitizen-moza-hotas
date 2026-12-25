"""Makes the SC Dashboard's screenshots again: the images in this folder, from `shots.json`.

    python dashboard/screenshots/capture.py --list
    python dashboard/screenshots/capture.py --find <session name or log path>
    python dashboard/screenshots/capture.py --session <slot>=<session name or log path>@<ISO time> ...
                                            [--only <id>,...] [--out <folder>] [--live <LIVE folder>]
    python dashboard/screenshots/capture.py --install --out <folder> [--only <id>,...]

Each shot is a real instance of the dashboard's service in a temporary folder, on a free port, with a
stand-in game process and a log moved to just before now (`tests/test_page_browser.Scene`), drawn by a
headless Edge (`tests/test_page_browser.Edge`, kept out of Windows' Alt+Tab) and captured over the
DevTools protocol. A shot's log is either a real session of the person running this script (a slot of
the manifest, given on the command line by `--session`, never named in a tracked file) or a sanitized
sample from `tests/samples/`. The plan is the invented `plan.screens.json`, never a player's own. The
Claude panel, where a shot shows it, runs the tests' stand-in in its `screen` mode, which prints
`terminal-screen.txt`: the real Claude Code is never started. The force feedback service, where a shot
shows it (`ffb`), is a folder of the shot's own with the invented settings of `ffb.screens.json` and a
status this script writes as the service does: the real one is never read, written or started.

Every shot is checked before anything is written for it (README.md and CLAUDE.md in this folder):
the view the rules chose (from `/api/state`), the image's size, its chunks (IHDR, PLTE, IDAT and IEND
only, after the re-encode to 256 colors), its budget, and the page's text (every visible text, every
`title`, the terminal's rows) against the personal values `tests/test_privacy.py` learns from the local
game logs. Each shot's page text is kept beside its image as `<id>.txt`, and `run.json` records every
shot; a shot that fails any check leaves nothing of its own in the folder, and the run exits with 1.
Nothing is written in the repo but by `--install`, which copies the checked images of a run into this
folder (never the texts or the record).

`--find` reads a log through the board in this process, with the screens plan, and prints the times
(the log's own, UTC) at which each view is chosen: for picking a slot's minute.

The game must be closed: the script stops before a scene when StarCitizen.exe is running (a scene
starts a service, a browser and, for one shot, the actions list's builder, which reads Data.p4k).
Windows only (Edge, the stand-in game); standard library and Pillow."""
import argparse
import json
import re
import shutil
import struct
import sys
import tempfile
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
DASH = HERE.parent
TESTS = DASH / "tests"
REPO = DASH.parent
MANIFEST = HERE / "shots.json"
PLAN_FILE = HERE / "plan.screens.json"
SCREEN_FILE = HERE / "terminal-screen.txt"
FFB_FILE = HERE / "ffb.screens.json"
GAME = "StarCitizen.exe"
# The real log's own announcement of the game's telemetry stream: taken out of every scene's log, so
# no scene ever looks for the real game's stream (a staged stream announces its own port).
STREAM_ANNOUNCEMENT = b"GameTelemetryService]: 127.0.0.1:"
PNG_SIG = b"\x89PNG\r\n\x1a\n"
CHUNKS = (b"IHDR", b"PLTE", b"IDAT", b"IEND")
BUILD_RE = re.compile(rb'\A([^\n]*BackupNameAttachment="[^\n]*?Build\()\d+\)')     # the first line's change number
LEAD = 20.0                          # s: a scene's last log line is this long before the capture
READY = "document.getElementById('view-host') && !document.getElementById('view-wait')"
SETTLE = 1.2                         # s after the last step, before the screenshot (fades, the fit)
# The page's text for the privacy check: every visible text, every title, the terminal's rows.
PAGE_TEXT = r"""
(() => {
  const t = [document.body.innerText];
  for (const e of document.querySelectorAll('[title]')) t.push('title: ' + e.getAttribute('title'));
  for (const e of document.querySelectorAll('[aria-label]')) t.push('label: ' + e.getAttribute('aria-label'));
  for (const r of document.querySelectorAll('#term-screen .xterm-rows > div')) t.push('term: ' + r.textContent);
  return t.join('\n');
})()
"""
# The boxes a crop takes, [x0, y0, x1, y1] in the page's pixels.
CROPS = {
    # the strip's top to the ship band's bottom, and 8 px more (T187's box)
    "band": "(() => { const s = document.querySelector('.strip').getBoundingClientRect(), b = document.getElementById('band')"
            ".getBoundingClientRect(); return [0, Math.floor(s.top), Math.ceil(window.innerWidth), Math.ceil(b.bottom) + 8]; })()",
    # the alerts region, with 8 px of the page around it
    "alerts": "(() => { const a = document.getElementById('alerts').getBoundingClientRect();"
              " return [0, Math.max(0, Math.floor(a.top) - 8), Math.ceil(window.innerWidth), Math.ceil(a.bottom) + 8]; })()",
    # the red banner in the strip's place, with 8 px of the page around it
    "offline": "(() => { const a = document.getElementById('offline').getBoundingClientRect();"
               " return [0, Math.max(0, Math.floor(a.top) - 8), Math.ceil(window.innerWidth), Math.ceil(a.bottom) + 8]; })()",
    # the open window's own box and nothing beside it: these two are narrower than their page
    "window": "(() => { const w = [...document.querySelectorAll('dialog[open]')].pop().getBoundingClientRect();"
              " return [Math.ceil(w.left), Math.ceil(w.top), Math.floor(w.right), Math.floor(w.bottom)]; })()",
    # the same, down to its tenth effect: short enough to be read at the width a README gives it
    "window-top": "(() => { const d = [...document.querySelectorAll('dialog[open]')].pop(), w = d.getBoundingClientRect(),"
                  " r = [...d.querySelectorAll('.lim__r[data-key]')][10]; const y = Math.max(...[...r.children].map((e) =>"
                  " e.getBoundingClientRect().bottom)); return [Math.ceil(w.left), Math.ceil(w.top), Math.floor(w.right), Math.ceil(y) + 6]; })()",
}
WINDOW_CROPS = ("window", "window-top")
TERM_STATE = "window.scdash && window.scdash.term ? window.scdash.term() : null"


# ---------------------------------------------------------------------------- the manifest and the plan

def load_manifest(path=MANIFEST):
    with open(path, encoding="utf-8") as f:
        m = json.load(f)
    shots = m["shots"]
    ids = [s["id"] for s in shots]
    if len(set(ids)) != len(ids):
        raise SystemExit("shots.json: an id is there twice")
    return m


def iso_ms(t):
    """An epoch time as the log writes one: 2026-11-28T01:50:00.000Z."""
    ms = int(round(t * 1000))
    return datetime.fromtimestamp(ms // 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + "%03dZ" % (ms % 1000)


def parse_time(s):
    """An ISO time (with Z or an offset; a time without one is taken as UTC) as epoch seconds."""
    d = datetime.fromisoformat(s.strip().replace("Z", "+00:00"))
    if d.tzinfo is None:
        d = d.replace(tzinfo=timezone.utc)
    return d.timestamp()


def move_times(v, delta):
    """`v` with every ISO time in it (a text with a date and a time) moved by `delta` seconds."""
    if isinstance(v, str) and len(v) >= 19 and v[4] == "-" and v[10] == "T":
        try:
            t = parse_time(v) + delta
        except ValueError:
            return v
        return datetime.fromtimestamp(t, timezone.utc).isoformat().replace("+00:00", "Z")
    if isinstance(v, dict):
        return {k: move_times(x, delta) for k, x in v.items()}
    if isinstance(v, list):
        return [move_times(x, delta) for x in v]
    return v


def screens_plan(spec, cut):
    """The screens plan for a shot cut at `cut` (epoch, the log's own time): every time moved so that
    its `_cut` falls on the cut; `spec` is the manifest's "plan" ("screens", or {"name": "screens",
    "current_run": <id>}). None for no plan."""
    if not spec:
        return None
    spec = {"name": spec} if isinstance(spec, str) else dict(spec)
    if spec.get("name") != "screens":
        raise SystemExit("unknown plan %r" % spec.get("name"))
    raw = json.loads(PLAN_FILE.read_text(encoding="utf-8"))
    plan = move_times(raw, cut - parse_time(raw["_cut"]))
    if spec.get("current_run"):
        if spec["current_run"] not in [r["id"] for r in plan["runs"]]:
            raise SystemExit("plan.screens.json has no run %r" % spec["current_run"])
        plan["current_run"] = spec["current_run"]
    return plan


def merge(into, more):
    """`more`'s values put into the nested dict `into`, a key at a time."""
    for k, v in more.items():
        if isinstance(v, dict) and isinstance(into.get(k), dict):
            merge(into[k], v)
        else:
            into[k] = v


def without_stream(raw):
    """The log without the line that announces the game's telemetry stream."""
    return b"\n".join(ln for ln in raw.split(b"\n") if STREAM_ANNOUNCEMENT not in ln)


# ---------------------------------------------------------------------------- force feedback

class StagedFfb:
    """The force feedback service's data folder as a playing service keeps it, invented: `lock`, the
    settings of `ffb.screens.json`, and a status written again every two seconds until `close()`. The
    names and the cap are the service's own (`ffb/scffb/settings.py`, `limits.py`), so an effect it gains
    is in the next picture. A scene is given the folder by name (`env`), never `ffb/data/`."""

    def __init__(self):
        if str(REPO / "ffb") not in sys.path:
            sys.path.insert(0, str(REPO / "ffb"))
        from scffb import __version__, limits, settings
        given = json.loads(FFB_FILE.read_text(encoding="utf-8"))["settings"]
        unknown = sorted(set(given.get("effects", {})) - set(settings.NAMES))
        if unknown:
            raise SystemExit("ffb.screens.json names effects the service does not have: %s" % ", ".join(unknown))
        obj = settings.to_obj(settings.from_obj(given))
        self.folder = Path(tempfile.mkdtemp(prefix="scdash-shot-ffb-"))
        self.env = {"SCDASH_TEST_FFB": str(self.folder)}
        self.status = {"schema": 1, "version": __version__, "state": "active", "why": "", "dry": False,
                       "cap": limits.HARD_CAP_PCT, "master": obj["master"], "effects": obj["effects"]}
        (self.folder / "lock").write_bytes(b"")
        (self.folder / "settings.json").write_text(json.dumps(obj), encoding="utf-8")
        self._write()
        self._end = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _write(self):
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        tmp = self.folder / "status.tmp"
        tmp.write_text(json.dumps(dict(self.status, written=now)), encoding="utf-8")
        try:
            tmp.replace(self.folder / "status.json")
        except OSError:                               # the instance has it open: the next one goes through
            pass

    def _run(self):
        while not self._end.wait(2.0):
            self._write()

    def close(self):
        self._end.set()
        self._thread.join(10)
        shutil.rmtree(self.folder, ignore_errors=True)


# ---------------------------------------------------------------------------- the game

def game_running():
    if str(DASH) not in sys.path:
        sys.path.insert(0, str(DASH))
    from scdash import winutil
    return winutil.process_running(GAME)


def guard(what):
    if game_running():
        raise SystemExit("%s is running: stopping before %s (no scene, browser or game-file read while the game runs)"
                         % (GAME, what))


# ---------------------------------------------------------------------------- --find

def find(arg, live, plan_spec):
    """Read a log through the board in this process and print, per view, the log times (UTC) at
    which it is chosen, with the screens plan (`plan_spec`) moved to the log's first line."""
    sys.path.insert(0, str(DASH))
    from scdash import board, pipeline, timeline
    from scdash import plan as P
    from scdash.state import State
    path = timeline.find_log(arg, live)
    names = timeline.load_names()
    reader = pipeline.read_whole(path, names, keep_events=True)
    events = reader.events
    if not events:
        raise SystemExit("no events in that log")
    plan = None
    if plan_spec:
        plan, skipped = P.normalize(screens_plan(plan_spec, events[0].t))
        if skipped:
            print("plan: left out or changed on the way: %s" % skipped)
    st = State(names)
    spans, last = [], None
    for ev in events:
        st.apply(ev)
        p = board.build(st, plan, {}, ev.t, game_running=True)
        key = (p["view"]["name"], p["view"].get("rule"))
        if key != last:
            if spans:
                spans[-1][3] = ev.t
            spans.append([key[0], key[1], ev.t, None, p["view"].get("why")])
            last = key
    if spans:
        spans[-1][3] = events[-1].t
    p = board.build(st, plan, {}, events[-1].t + 1, game_running=False)
    print("Changes (the log's times, UTC):")
    for v, rule, a, b, why in spans:
        print("  %s to %s  %-10s rule=%-9s %s" % (iso_ms(a)[:19], iso_ms(b)[11:19], v, rule, why or ""))
    print("After the session (no game): %s" % p["view"]["name"])
    print("By view:")
    for v in sorted({s[0] for s in spans}):
        print("  %-10s %s" % (v, ", ".join("%s-%s (%s)" % (iso_ms(a)[11:19], iso_ms(b)[11:19], rule)
                                            for vv, rule, a, b, _ in spans if vv == v)))


# ---------------------------------------------------------------------------- the images

def png_chunks(data):
    """The chunk types of a PNG, in order. Raises ValueError for a file that is not one whole PNG."""
    if not data.startswith(PNG_SIG):
        raise ValueError("not a PNG")
    pos, out = len(PNG_SIG), []
    while pos < len(data):
        if pos + 12 > len(data):
            raise ValueError("a chunk runs past the end")
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        pos += 12 + n
        if pos > len(data):
            raise ValueError("a chunk runs past the end")
        out.append(kind)
        if kind == b"IEND":
            break
    if pos != len(data):
        raise ValueError("bytes after IEND")
    return out


def png_size(data):
    w, h = struct.unpack(">II", data[16:24])
    return w, h


def reencode(src, dst, box=None):
    """The screenshot `src`, cropped to `box`, as a 256-color PNG at `dst` with no chunk but IHDR,
    PLTE, IDAT and IEND."""
    from PIL import Image
    with Image.open(src) as im:
        im.load()
        rgb = im.convert("RGB")
    if box is not None:
        x0, y0, x1, y1 = box
        x0, y0 = max(0, int(x0)), max(0, int(y0))
        x1, y1 = min(rgb.width, int(x1)), min(rgb.height, int(y1))
        rgb = rgb.crop((x0, y0, x1, y1))
    q = rgb.quantize(256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    q.info.clear()
    q.save(dst, format="PNG", optimize=True)


def check_image(path, shot, folder_budget=None):
    """The problems of an image against its manifest entry: size, chunks, budget."""
    data = Path(path).read_bytes()
    problems = []
    try:
        chunks = png_chunks(data)
    except ValueError as e:
        return ["not a whole PNG: %s" % e]
    if chunks[0] != b"IHDR" or chunks[-1] != b"IEND" or any(c not in CHUNKS for c in chunks) or b"PLTE" not in chunks:
        problems.append("chunks %s (only IHDR, PLTE, IDAT and IEND)" % [c.decode("latin-1") for c in chunks])
    w, h = png_size(data)
    sw, sh = shot["size"]
    if shot.get("crop") in WINDOW_CROPS:
        if not (1 <= w <= sw and 1 <= h <= sh):
            problems.append("size %dx%d: a window is no larger than its page, %dx%d" % (w, h, sw, sh))
    elif shot.get("crop"):
        if w != sw or h > sh or h < 1:
            problems.append("size %dx%d: a crop is %d wide and at most %d high" % (w, h, sw, sh))
    elif (w, h) != (sw, sh):
        problems.append("size %dx%d, not %dx%d" % (w, h, sw, sh))
    if len(data) > shot["budget_kb"] * 1024:
        problems.append("%d bytes, over its budget of %d KB" % (len(data), shot["budget_kb"]))
    return problems


# ---------------------------------------------------------------------------- privacy

class Privacy:
    """The personal values tests/test_privacy.py learns from the local game logs, and its matchers."""

    def __init__(self):
        import test_privacy as TP
        self.ids = TP.identifiers()
        if self.ids is None:
            raise SystemExit("no local game log to learn personal values from: the text check would be blind")
        self.checks = [(kind, TP.matcher(kind, vs)) for kind, vs in self.ids.items() if vs]
        self.logs = getattr(TP.identifiers, "logs_read", None)

    def hits(self, text):
        data = text.encode("utf-8")
        return sorted({kind for kind, rx in self.checks if rx.search(data)})


# ---------------------------------------------------------------------------- a scene

def declare_5_0(stream):
    """The staged stream's layout with the messages of 5.0 that the ship band reads and the tests' own
    leaves out (names and numbers as scsdk/proto/sc/game/telemetry/v1/types.proto has them): the
    master mode, the shields and the hull."""
    import stream_lib as fake
    from scdash import telemetry_layout as TL
    line = json.loads(json.dumps(stream.schema.line))
    pkg = line["schema"] + "."
    name, values = fake._enum("VehicleMasterMode", "VEHICLE_MASTER_MODE_", ("UNSPECIFIED", "NAVIGATION", "SCM", "STEALTH"))
    line["enums"][pkg + name] = values
    messages = line["messages"]
    messages[pkg + "VehicleShields"] = [fake.fdesc("level", 1, TL.T_FLOAT), fake.fdesc("faces", 2, TL.T_FLOAT, repeated=True)]
    messages[pkg + "VehicleMasterModeState"] = [fake.fdesc("mode", 1, TL.T_ENUM, "VehicleMasterMode"),
                                                fake.fdesc("spooled", 2, TL.T_BOOL)]
    messages[pkg + "VehicleState"] += [fake.fdesc("shields", 10, TL.T_MESSAGE, "VehicleShields"),
                                       fake.fdesc("health", 11, TL.T_FLOAT),
                                       fake.fdesc("master_mode", 12, TL.T_MESSAGE, "VehicleMasterModeState")]
    got = fake.SchemaLayout.from_line(line)
    if got is None:
        raise SystemExit("the staged stream's layout is not a layout")
    got.line = line
    stream.schema = got
    stream.bridge.set(layout=line)


def scene_class():
    import test_page_browser as T
    import test_service_helpers as H

    class ShotScene(T.Scene):
        """A Scene that can start the actions list's real builder (`actions=""`) or none (`off`)."""

        def start(self, actions="off"):
            if self.with_game:
                self.game.start()
            self.proc = self.inst.spawn(process=self.game.name, actions=actions, terminal=self.term_lead, env=self.env)
            H.wait_until(lambda: H.state(self.inst.port) is not None, 20)
            self.stopped = False
            return self

        def stop(self):
            if getattr(self, "stopped", False):
                return
            self.stopped = True
            super().stop()

    return ShotScene


class Shooter:
    def __init__(self, args, manifest):
        sys.path.insert(0, str(TESTS))
        sys.path.insert(0, str(DASH))
        import test_page_browser as T            # also puts this run in its job object (test_service_helpers)
        import test_service_helpers as H
        import test_readouts as RD
        self.T, self.H, self.RD = T, H, RD
        self.Scene = scene_class()
        self.args = args
        self.manifest = manifest
        self.sessions = args.sessions
        self.live = args.live
        self.privacy = Privacy()
        edge = T.find_edge()
        if not edge:
            raise SystemExit("no Edge found (set SCDASH_EDGE to its path)")
        guard("the browser")
        self.edge = T.Edge(edge)

    def close(self):
        self.edge.close()

    # -- the source

    def source(self, shot):
        """(log bytes, until, game) for a shot."""
        src = shot["source"]
        kind = src["kind"]
        game = src.get("game", True)
        if kind == "session":
            slot = src["slot"]
            if slot not in self.sessions:
                raise ShotError("no --session for slot %r" % slot)
            path, at = self.sessions[slot]
            raw = path.read_bytes()
            until = "all" if src.get("cut") == "end" else at
            return raw, until, game
        if kind == "sample":
            raw = (TESTS / "samples" / src["file"]).read_bytes()
            if src.get("build"):                         # an invented log; a real session's build is never changed
                raw, n = BUILD_RE.subn(lambda m: m.group(1) + src["build"].encode("ascii") + b")", raw, count=1)
                if not n:
                    raise ShotError("the sample's first line names no build")
            until = iso_ms(parse_time(src["until"])) if src.get("until") else None
            return raw, until, game
        raise ShotError("unknown source kind %r" % kind)

    # -- one shot

    def shoot(self, shot, out):
        T = self.T
        raw, until, game = self.source(shot)
        raw = without_stream(raw)
        _, d = T.shift_log(raw, 0.0, until)
        cut = -d                                         # the last kept line's time, the log's own
        plan = screens_plan(shot.get("plan"), cut)
        steps = shot.get("steps", [])
        settings = json.loads(json.dumps(shot.get("settings") or {}))
        settings["telemetry"] = {"enabled": bool(shot.get("telemetry"))}
        if any(s["do"] == "actions" for s in steps):
            if not self.live:
                raise ShotError("the actions list needs the game's LIVE folder (--live)")
            settings["live"] = str(self.live)
        # The trade desk is On, as it is by default: a fenced instance has one only with a script named. No shot
        # presses its button, so the tests' stand-in named here is never run.
        env = {"SCDASH_TEST_TRADE": str(TESTS / "tradedesk_standin.py")}
        terminal = False
        if shot.get("terminal"):
            terminal = "screen"
            env["SCDASH_STANDIN_SCREEN"] = str(SCREEN_FILE)
        guard("the scene for %s" % shot["id"])
        ffb = StagedFfb() if any(s["do"] == "ffb" for s in steps) else None
        if ffb is not None:
            env.update(ffb.env)
        sc = self.Scene(raw, until=until, plan=plan, terminal=terminal, settings=settings, env=env,
                        stream=bool(shot.get("telemetry")), game=game, lead=LEAD)
        if sc.stream is not None:
            declare_5_0(sc.stream)
        page = None
        try:
            sc.start(actions="" if any(s["do"] == "actions" for s in steps) else "off")
            self.expect_state(sc, shot)
            url = sc.url
            if terminal:
                from scdash import service, windowkey
                url += "#t=" + windowkey.write_ticket(service.PrivateFiles(sc.inst.data, None))
            before = [T.EDIT] if any(s["do"] == "mode" for s in steps) else []
            for s in steps:
                if s["do"] == "mode":                    # the operator part comes with a rig, which no scene reads
                    before.append("window.__edit = (p) => { if (p.board && p.board.readouts && p.board.readouts.ship)"
                                  " p.board.readouts.ship.mode = {text: %s}; return p; };" % json.dumps(s["word"]))
            page = self.edge.new_page(url, before=tuple(before))
            if not page.wait(READY, 25):
                raise ShotError("the page did not draw")
            w, h = shot["size"]
            page.size(w, h)
            view = shot["expect"]["view"]
            if not page.wait("document.getElementById('view-host').className === %s" % json.dumps("v v--" + view), 15):
                raise ShotError("the page shows %r, not %r"
                                % (page.js("document.getElementById('view-host').className"), view))
            if terminal:
                self.wait_terminal(page)
            for s in steps:
                self.step(s, sc, page)
            time.sleep(SETTLE)
            shown = page.js("document.getElementById('view-host').className")
            raw_png = out / (shot["id"] + ".raw.png")
            page.screenshot(raw_png)
            box = page.js(CROPS[shot["crop"]]) if shot.get("crop") else None
            text = page.js(PAGE_TEXT) or ""
        finally:
            if page is not None:
                try:
                    self.edge.browser.call("Target.closeTarget", {"targetId": page.target_id}, timeout=10)
                except Exception:                      # noqa: BLE001 - the browser closes it at the end anyway
                    pass
                page.close()
            try:
                sc.stop()
            finally:
                if ffb is not None:
                    ffb.close()
        (out / (shot["id"] + ".txt")).write_text(text, encoding="utf-8")
        hits = self.privacy.hits(text)
        if hits:
            raw_png.unlink()
            raise ShotError("the page's text holds personal values (kinds: %s; values not shown)" % ", ".join(hits))
        dst = out / shot["file"]
        tmp = out / (shot["id"] + ".tmp.png")
        reencode(raw_png, tmp, box)
        raw_png.unlink()
        problems = check_image(tmp, shot)
        if problems:
            tmp.unlink()
            raise ShotError("; ".join(problems))
        tmp.replace(dst)
        return {"view": shown, "bytes": dst.stat().st_size, "size": list(png_size(dst.read_bytes())),
                "chunks": [c.decode("latin-1") for c in png_chunks(dst.read_bytes())], "privacy_hits": 0}

    def expect_state(self, sc, shot):
        """The rules' choice, read from /api/state, as the manifest expects it."""
        H = self.H
        want = shot["expect"]
        got = {}

        def ok():
            st = H.state(sc.port) or {}
            v = ((st.get("board") or {}).get("view")) or {}
            got.update(view=v.get("name"), rule=v.get("rule"))
            return got["view"] == want["view"] and ("rule" not in want or got["rule"] == want["rule"])
        if not H.wait_until(ok, 20):
            raise ShotError("the rules chose %s (rule %s), not %s%s" % (got.get("view"), got.get("rule"), want["view"],
                            " (rule %s)" % want["rule"] if "rule" in want else ""))

    def wait_terminal(self, page):
        first = SCREEN_FILE.read_text(encoding="utf-8").split("\n")[0]
        words = first.split("\x1b[1m")[-1].split("\x1b")[0]
        if not page.wait("(() => { const t = %s; return !!t && t.state === 'running'; })()" % TERM_STATE, 25):
            raise ShotError("the terminal panel never ran: %r" % page.js(TERM_STATE))
        if not page.wait("[...document.querySelectorAll('#term-screen .xterm-rows > div')].some((d) => d.textContent.includes(%s))"
                         % json.dumps(words), 15):
            raise ShotError("the staged terminal screen never showed")

    # -- the steps

    def step(self, s, sc, page):
        T = self.T
        do = s["do"]
        if do == "stream":
            r = dict(s.get("readings") or {})
            if r.get("power") == "all":
                r["power"] = self.RD.POWER_ALL
            if "cm" in r:
                r["cm"] = tuple(r["cm"])
            msg = self.RD.seated(**r)
            merge(msg, s.get("more") or {})
            msg["actor"]["state"]["uec_balance"] = s["balance"]
            sc.stream.play([sc.stream.encode(msg)])
            want = "{:,}".format(s["balance"])
            if not page.wait("document.getElementById('s-bal').textContent === %s && !document.getElementById('band').hidden"
                             % json.dumps(want), 25):
                raise ShotError("the ship band never showed the staged stream")
        elif do == "mode":
            if not page.wait("document.querySelector('#band .rd--mode .rd__t') && "
                             "document.querySelector('#band .rd--mode .rd__t').textContent === %s" % json.dumps(s["word"]), 25):
                raise ShotError("the MODE cell never showed %r" % s["word"])
        elif do == "ffb":                                # the folder is the scene's from its start (shoot)
            if not self.H.wait_until(lambda: ((((self.H.state(sc.port) or {}).get("service") or {}).get("ffb") or {})
                                              .get("kind") == "live"), 15):
                raise ShotError("the dashboard never read the staged force feedback status")
        elif do == "ffb-window":
            page.click("#set-ffb-open")
            if not page.wait("document.getElementById('ffbw').open && "
                             "document.querySelectorAll('#ffbw-grid .lim__r').length > 1", 10):
                raise ShotError("the window of the effects did not open")
            page.js("document.activeElement && document.activeElement.blur && document.activeElement.blur()")
            self.away(page)
        elif do == "view":
            page.click("#sw-more")
            if not page.wait("!document.getElementById('panel').hidden", 5):
                raise ShotError("the desk panel did not open")
            page.click('#picks .pick[data-view="%s"]' % s["view"])
            if not page.wait("document.getElementById('view-host').className === %s && document.getElementById('panel').hidden"
                             % json.dumps("v v--" + s["view"]), 15):
                raise ShotError("the page shows %r, not %r"
                                % (page.js("document.getElementById('view-host').className"), s["view"]))
            self.unbusy(page)
        elif do == "press":
            for text in s["texts"]:
                found = page.js("(() => { const n = [...document.querySelectorAll(%s)].find((e) => e.getClientRects().length && "
                                "e.textContent.trim().startsWith(%s)); if (n) { n.scrollIntoView({block: 'nearest'}); "
                                "n.dataset.shot = '1'; } return !!n; })()" % (json.dumps(s["in"]), json.dumps(text)))
                if not found:
                    raise ShotError("nothing in %s says %r" % (s["in"], text))
                page.click("[data-shot]")
                page.js("(() => { const n = document.querySelector('[data-shot]'); if (n) delete n.dataset.shot; })()")
                self.unbusy(page)
            self.away(page)
        elif do == "rig":
            self.unbusy(page)                           # a click too soon after a redraw is not taken (app.js MOVED_MS)
            page.click("#sw-rig")
            if not page.wait("window.scdash.rig() !== null && "
                             "document.getElementById('view-host').className === 'v v--reference'", 20):
                raise ShotError("the rig reference did not open: view %r, toast %r, rig %r" % tuple(page.js(
                    "[document.getElementById('view-host').className,"
                    " document.getElementById('toast').hidden ? null : document.getElementById('toast').textContent,"
                    " ((document.querySelector('.rig') || {}).textContent || '').slice(0, 200)]")))
            page.wait("!!document.querySelector('.rig .tab[data-page=\"grip_front\"]')", 10)
            if page.js("window.scdash.rig().state.page") != "grip_front":
                page.click('.rig .tab[data-page="grip_front"]')
            if not page.wait("window.scdash.rig().state.page === 'grip_front' && !!document.querySelector('.rig .rr')", 10):
                raise ShotError("the rig reference's Grip front did not draw")
            page.wait("performance.getEntriesByType('resource').some((e) => e.name.endsWith('/rig/grip_front.png'))", 10)
            self.unbusy(page)
        elif do == "rig-row":
            sel = '.rig .rr[data-key="%s"]' % s["row"]
            page.click(sel)
            if not page.wait("!!document.querySelector('.rig .rr--sel[data-key=%s]')" % json.dumps(s["row"]), 5):
                raise ShotError("the row %s did not open" % s["row"])
            time.sleep(T.SETTLE)
        elif do == "find":
            page.click('.rig .tab[data-page="find"]')
            if not page.wait("window.scdash.rig().state.page === 'find' && !!document.querySelector('.rig .find__in')", 10):
                raise ShotError("Find did not open")
            time.sleep(T.SETTLE)
            if s.get("text"):
                page.click(".rig .find__in")
                page.type_text(s["text"])
                if not page.wait("window.scdash.rig().state.q === %s" % json.dumps(s["text"]), 5):
                    raise ShotError("Find did not take %r" % s["text"])
                page.js("document.activeElement && document.activeElement.blur && document.activeElement.blur()")
            time.sleep(T.SETTLE)
        elif do == "actions":
            ready = lambda: ((self.H.state(sc.port) or {}).get("service") or {}).get("actions", {}).get("state") == "ready"
            if not self.H.wait_until(ready, 60):
                raise ShotError("the actions list was not built: %s"
                                % ((self.H.state(sc.port) or {}).get("service") or {}).get("actions"))
        elif do == "actions-list":
            page.click('.rig .seg__b[data-list="actions"]')
            if not page.wait("document.querySelectorAll('.rig .act__list .ar').length > 0", 20):
                raise ShotError("the Actions list did not draw")
            time.sleep(T.SETTLE)
        elif do == "quick-timer":
            page.click("#sw-more")
            if not page.wait("!document.getElementById('panel').hidden", 5):
                raise ShotError("the desk panel did not open")
            page.click("#q-label")
            page.type_text(s["label"])
            idx = page.js("[...document.querySelectorAll('#qmins .qmin')].findIndex((b) => b.textContent.trim() === %s)"
                          % json.dumps(s["button"]))
            if idx is None or idx < 0:
                raise ShotError("no quick-timer button %r" % s["button"])
            page.click("#qmins .qmin:nth-child(%d)" % (idx + 1))
            if not page.wait("[...document.querySelectorAll('#qlist .qrow__name')].some((n) => n.textContent === %s)"
                             % json.dumps(s["label"]), 10):
                raise ShotError("the quick timer was not added")
            self.unbusy(page)
            if s.get("close", True):
                page.click("#sw-more")
                page.wait("document.getElementById('panel').hidden", 5)
        elif do == "panel":
            page.click("#sw-more")
            if not page.wait("!document.getElementById('panel').hidden", 5):
                raise ShotError("the desk panel did not open")
            page.js("document.activeElement && document.activeElement.blur && document.activeElement.blur()")
        elif do == "gear":
            page.click("#sw-gear")
            if not page.wait("document.getElementById('settings').open", 5):
                raise ShotError("the settings pop-up did not open")
            page.js("document.activeElement && document.activeElement.blur && document.activeElement.blur()")
        elif do == "fitnote":
            if not page.wait("getComputedStyle(document.getElementById('fitnote')).display !== 'none' && "
                             "document.getElementById('fitnote-pct').textContent.trim() !== ''", 10):
                raise ShotError("the fit note never showed")
        elif do == "stop":
            sc.stop()
            if not page.wait("!document.getElementById('offline').hidden", 15):
                raise ShotError("the no-connection banner never showed")
            time.sleep(s.get("seconds", 3))
        else:
            raise ShotError("unknown step %r" % do)

    def away(self, page):
        """The pointer off what it clicked: no hover in the picture."""
        page.call("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": 2, "y": 2, "button": "none", "buttons": 0})

    def unbusy(self, page):
        if not page.wait("!document.querySelector('[aria-busy]')", 10):
            raise ShotError("a control stayed busy")
        time.sleep(self.T.SETTLE)


class ShotError(Exception):
    pass


# ---------------------------------------------------------------------------- the command line

def parse_sessions(values, live):
    """{slot: (log path, until)} from `--session slot=<name or path>@<ISO time>`."""
    sys.path.insert(0, str(DASH))
    from scdash import timeline
    out = {}
    for v in values or []:
        slot, eq, rest = v.partition("=")
        name, at_sign, at = rest.rpartition("@")
        if not (eq and at_sign and slot and name and at):
            raise SystemExit("--session takes <slot>=<session name or log path>@<ISO time>: %r" % v)
        try:
            t = parse_time(at)
        except ValueError:
            raise SystemExit("--session %s: %r is not an ISO time" % (slot, at)) from None
        out[slot] = (Path(timeline.find_log(name, live)), iso_ms(t))
    return out


def default_live():
    sys.path.insert(0, str(DASH))
    from scdash import config
    return config.default_live()


def inside_repo(p):
    try:
        Path(p).resolve().relative_to(REPO.resolve())
        return True
    except ValueError:
        return False


def install(out, manifest, only):
    """Copy the images of a finished run in `out` into this folder: each one the run's record says
    passed every check, checked again here (size, chunks, budget)."""
    rec = json.loads((out / "run.json").read_text(encoding="utf-8"))
    passed = {k for k, v in rec["shots"].items() if v.get("ok")}
    copied, refused = [], []
    for shot in manifest["shots"]:
        if only and shot["id"] not in only:
            continue
        src = out / shot["file"]
        if shot["id"] not in passed or not src.is_file():
            refused.append("%s: not made by that run" % shot["id"])
            continue
        problems = check_image(src, shot)
        if problems:
            refused.append("%s: %s" % (shot["id"], "; ".join(problems)))
            continue
        shutil.copyfile(src, HERE / shot["file"])
        copied.append(shot["file"])
    for f in copied:
        print("installed", f)
    for r in refused:
        print("NOT installed", r)
    total = sum((HERE / s["file"]).stat().st_size for s in manifest["shots"] if (HERE / s["file"]).is_file())
    print("%d installed, %d refused; the folder's images now %.1f KB (budget %d KB)"
          % (len(copied), len(refused), total / 1024, manifest["folder_budget_kb"]))
    return 1 if refused else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--list", action="store_true", help="print the manifest's shots")
    ap.add_argument("--find", metavar="LOG", help="print when each view is chosen in a log (a session name or a path)")
    ap.add_argument("--plan", default="screens", help="--find: the plan (screens, or none)")
    ap.add_argument("--current-run", help="--find: the screens plan's current run")
    ap.add_argument("--session", action="append", default=[], metavar="SLOT=NAME@TIME",
                    help="a real session for a slot: a piece of its name or a log path, and the time to cut it at")
    ap.add_argument("--live", help="the game's LIVE folder (default: found from this repo's place)")
    ap.add_argument("--out", help="where the images go (default: a new temporary folder; never inside the repo)")
    ap.add_argument("--only", help="ids to make (or install), comma-separated")
    ap.add_argument("--install", action="store_true", help="copy the checked images from --out into this folder")
    args = ap.parse_args(argv)
    manifest = load_manifest()
    only = [x.strip() for x in args.only.split(",") if x.strip()] if args.only else None
    if only:
        unknown = sorted(set(only) - {s["id"] for s in manifest["shots"]})
        if unknown:
            raise SystemExit("no such shot: %s" % ", ".join(unknown))
    live = Path(args.live) if args.live else default_live()
    if args.list:
        for s in manifest["shots"]:
            src = s["source"]
            what = src.get("slot") or src.get("file") or src["kind"]
            print("%-28s %-9s %4dx%-4d %-8s %-8s %s" % (s["id"], s["expect"]["view"], s["size"][0], s["size"][1],
                                                     src["kind"], what, ", ".join(s.get("staged", [])) or "-"))
        return 0
    if args.find:
        guard("reading a log")
        spec = None if args.plan == "none" else ({"name": args.plan, "current_run": args.current_run}
                                                 if args.current_run else args.plan)
        find(args.find, live, spec)
        return 0
    if args.install:
        if not args.out:
            raise SystemExit("--install needs the --out folder of a finished run")
        return install(Path(args.out), manifest, only)
    if args.out:
        out = Path(args.out)
        if inside_repo(out):
            raise SystemExit("--out must be outside the repo: images reach this folder only through --install")
        out.mkdir(parents=True, exist_ok=True)
    else:
        out = Path(tempfile.mkdtemp(prefix="scdash-shots-"))
    args.sessions = parse_sessions(args.session, live)
    args.live = live
    shots = [s for s in manifest["shots"] if not only or s["id"] in only]
    guard("the first scene")
    shooter = Shooter(args, manifest)
    record = {"shots": {}}
    try:                                              # an earlier run into the same folder: its shots are kept
        record = json.loads((out / "run.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    record.update(made=iso_ms(time.time()), logs_learned=shooter.privacy.logs)
    failed = 0
    try:
        for shot in shots:
            t0 = time.monotonic()
            try:
                got = shooter.shoot(shot, out)
                got.update(ok=True, seconds=round(time.monotonic() - t0, 1),
                           checks=["view", "size", "chunks", "budget", "page text"])
                print("ok   %-28s %-22s %6.1f KB" % (shot["id"], got["view"], got["bytes"] / 1024))
            except Exception as e:                    # noqa: BLE001 - one shot's failure is that shot's (the game: SystemExit)
                failed += 1
                why = str(e) if isinstance(e, ShotError) else "%s: %s" % (e.__class__.__name__, e)
                got = {"ok": False, "error": why}
                for leftover in (shot["file"], shot["id"] + ".txt", shot["id"] + ".raw.png", shot["id"] + ".tmp.png"):
                    try:
                        (out / leftover).unlink()      # a failed shot leaves nothing of its own
                    except OSError:
                        pass
                print("FAIL %-28s %s" % (shot["id"], why))
            record["shots"][shot["id"]] = got
            (out / "run.json").write_text(json.dumps(record, indent=1), encoding="utf-8")
    finally:
        shooter.close()
    print("%d of %d made, in %s" % (len(shots) - failed, len(shots), out))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

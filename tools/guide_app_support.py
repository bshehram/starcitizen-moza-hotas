"""SC Guide's app tests: the helper stages S1 to S4 import (plan T854, stage S1; T887).

    fixture_tree(tmp, store=True, changes=False) -> page path
        A temporary tree: guide/app copied from this checkout beside guide/data built from the fixture with
        `guide.py build` (the recipe of the D2 briefs' DATA.md). store=False builds without the user's store;
        changes=True adds a Changes file (`changes.js`, a rename) and `manifest.changes`.
    Browser(page, size)
        A headless Edge on tools/headless.py (never a command line of its own), driven over DevTools: eval,
        wait, key, press, click, set_size, open(route), requests() (every URL the page asked for), errors()
        (the console's errors and exceptions), close(). It refuses to start while StarCitizen.exe runs
        (GameRunning), and a test class skips, saying so.
    SIZES     {"L4K": (3840, 2112), "L": (1920, 1080), "P": (1080, 1920)}
    measure(b)  the document's scroll size against the window's, the smallest computed font size, elements
              past the window's edge, and elements clipped with no ellipsis (T859's cap.py measure, ported).
    mutate(tree, file, fn, channel="live")  rewrite one data file in place: fn(value) -> new value; the
              manifest's hash for it is updated (a file whose hash changed is read again by the app).
    put_file(tree, file, value, channel="live", register=True)  write a data file in the app's one form.

The DevTools socket code (WS, Target) is cut from the P0 proof's driver (.claude/scbot/notes/T855/harness/cdp.py).
"""
import base64
import hashlib
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
import headless  # noqa: E402

OPTIONAL = ("/guide/data/status.js", "/app/ptu/manifest.js", "/app/ptu/build-status.js")
SIZES = {"L4K": (3840, 2112), "L": (1920, 1080), "P": (1080, 1920)}
FIXTURE = HERE / "scguide_fixture"


class GameRunning(RuntimeError):
    """StarCitizen.exe runs: no browser is started (the user's rule since 2026-12-10)."""


def game_running():
    """True while StarCitizen.exe runs (Windows only; the game runs nowhere else)."""
    if os.name != "nt":
        return False
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq StarCitizen.exe", "/NH"], capture_output=True,
                             text=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        return True                 # cannot tell: treat it as running, start nothing
    return "StarCitizen.exe" in out


def find_browser():
    """Edge (or Chrome): GUIDE_TEST_BROWSER, then the usual places, then the PATH."""
    env = os.environ.get("GUIDE_TEST_BROWSER")
    if env and os.path.isfile(env):
        return env
    cands = []
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if base:
            cands.append(os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"))
    for c in cands:
        if os.path.isfile(c):
            return c
    for name in ("msedge", "microsoft-edge", "google-chrome", "chromium", "chrome"):
        p = shutil.which(name)
        if p:
            return p
    return None


class WS:
    def __init__(self, url):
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


class Target:
    def __init__(self, ws_url):
        self.ws = WS(ws_url)
        self.n = 0
        self.events = []

    def call(self, method, params=None, timeout=60):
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

    def pump(self, seconds=0.2):
        """Read events for a while (a cheap evaluate keeps the socket moving)."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            self.call("Runtime.evaluate", {"expression": "0"})
            time.sleep(0.05)

    def js(self, expr):
        r = self.call("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True})
        if "exceptionDetails" in r:
            raise RuntimeError("script failed: %s" % r["exceptionDetails"])
        return r.get("result", {}).get("value")

    def wait(self, expr, timeout=30.0):
        end = time.monotonic() + timeout
        while True:
            v = self.js(expr)
            if v or time.monotonic() >= end:
                return v
            time.sleep(0.05)

    def size(self, w, h):
        self.call("Emulation.setDeviceMetricsOverride", {"width": w, "height": h, "deviceScaleFactor": 1,
                                                         "mobile": False})

    def console(self):
        out = []
        for e in self.events:
            if e.get("method") == "Log.entryAdded":
                out.append("log %s: %s" % (e["params"]["entry"].get("level"), e["params"]["entry"].get("text")))
            elif e.get("method") == "Runtime.consoleAPICalled":
                out.append("console: %s" % " ".join(str(a.get("value", a.get("description"))) for a in e["params"]["args"]))
            elif e.get("method") == "Runtime.exceptionThrown":
                out.append("exception: %s" % e["params"]["exceptionDetails"].get("exception", {}).get("description"))
        return out

    def key(self, ch):
        if ch == "\b":
            for kind in ("rawKeyDown", "keyUp"):
                self.call("Input.dispatchKeyEvent", {"type": kind, "key": "Backspace", "code": "Backspace",
                                                     "windowsVirtualKeyCode": 8, "nativeVirtualKeyCode": 8})
            return
        vk = ord(ch.upper()) if ch.isalnum() else 32
        self.call("Input.dispatchKeyEvent", {"type": "keyDown", "text": ch, "key": ch, "windowsVirtualKeyCode": vk,
                                             "nativeVirtualKeyCode": vk})
        self.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": ch, "windowsVirtualKeyCode": vk,
                                             "nativeVirtualKeyCode": vk})


def devtools_port(f):
    try:
        lines = f.read_text(encoding="ascii", errors="replace").split("\n")
    except OSError:
        return None
    if len(lines) < 2 or not lines[0].strip().isdigit() or "/devtools/browser/" not in lines[1]:
        return None
    return int(lines[0].strip()), lines[1].strip()




# ----------------------------------------------------------------------------- the tree and its data files

def _put_text(name, value):
    """The app's one form of a data file: SCG.put("<name>", JSON.parse("<json>")); ASCII."""
    inner = json.dumps(value, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    return 'SCG.put(%s, JSON.parse(%s));\n' % (json.dumps(name), json.dumps(inner, ensure_ascii=True))


def read_file(path):
    """The value a data file puts (the inverse of _put_text)."""
    text = Path(path).read_text(encoding="ascii")
    a = text.index("JSON.parse(") + len("JSON.parse(")
    b = text.rindex("));")
    return json.loads(json.loads(text[a:b]))


def data_dir(tree, channel="live"):
    return Path(tree) / "guide" / "data" / "app" / channel


def put_file(tree, file, value, channel="live", register=True, name=None):
    """Write a data file; with register, its hash goes into the channel's manifest (files)."""
    d = data_dir(tree, channel)
    d.mkdir(parents=True, exist_ok=True)
    put = name if name is not None else file[:-3]
    raw = _put_text(put, value).encode("ascii")
    (d / file).write_bytes(raw)
    if register and file != "manifest.js":
        mp = d / "manifest.js"
        m = read_file(mp)
        m.setdefault("files", {})[file] = "sha256:" + hashlib.sha256(raw).hexdigest()
        mp.write_bytes(_put_text("manifest", m).encode("ascii"))
    return d / file


def mutate(tree, file, fn, channel="live"):
    """Rewrite one data file in place: fn(value) returns the new value (or changes it and returns None).
    `file` is a name under guide/data/app/<channel>/ or "status.js" / "build-status.js"."""
    if file in ("status.js", "build-status.js"):
        p = Path(tree) / "guide" / "data" / ("status.js" if file == "status.js" else "app/build-status.js")
        v = read_file(p) if p.exists() else None
        nv = fn(v)
        p.write_bytes(_put_text(file[:-3], v if nv is None else nv).encode("ascii"))
        return p
    p = data_dir(tree, channel) / file
    v = read_file(p)
    nv = fn(v)
    return put_file(tree, file, v if nv is None else nv, channel=channel, register=(file != "manifest.js"))


def fixture_tree(tmp, store=True, changes=False):
    """A temporary tree with guide/app (copied from this checkout) and guide/data built from the fixture.
    Returns the page's path (guide/app/index.html)."""
    tmp = Path(tmp)
    app = tmp / "guide" / "app"
    shutil.copytree(REPO / "guide" / "app", app)
    data = tmp / "guide" / "data"
    data.mkdir(parents=True)
    comp = FIXTURE / "compile"
    shutil.copytree(comp / "game", data / "game")
    shutil.copytree(comp / "ref", data / "ref")
    shutil.copytree(comp / "reference", tmp / "reference")
    if store:
        shutil.copytree(FIXTURE / "user", data / "user")
    r = subprocess.run([sys.executable, str(HERE / "guide.py"), "build", "--data", str(data), "--ref",
                        str(tmp / "reference"), "--no-plan"], capture_output=True, text=True, cwd=str(REPO))
    if r.returncode != 0 or not (data / "app" / "live" / "manifest.js").exists():
        raise RuntimeError("guide.py build failed (%d): %s" % (r.returncode, (r.stdout + r.stderr)[-2000:]))
    if changes:
        m = read_file(data / "app" / "live" / "manifest.js")
        first = next(iter(m.get("tables", {}).values()), {}) or {}
        kind = (first.get("kinds") or ["ship_item"])[0]
        sec = read_file(data / "app" / "live" / first["rows"])["rows"][0] if first.get("rows") else [kind, "x", "X"]
        put_file(tmp, "changes.js", {"from": {"channel": "prev", "build": "0.0.0.9"},
                                     "to": {"channel": "live", "build": m["build"]["version"]},
                                     "renames": {"%s:old_record_id" % sec[0]: "%s:%s" % (sec[0], sec[1])},
                                     "touches": [], "tables": []})
        m = read_file(data / "app" / "live" / "manifest.js")
        m["changes"] = {"from": {"channel": "prev", "build": "0.0.0.9"},
                        "to": {"channel": "live", "build": m["build"]["version"]}, "files": ["changes.js"]}
        put_file(tmp, "manifest.js", m, register=False)
    return app / "index.html"


def write_status(tree, route=None, version=None, written=None, manifest="read"):
    """The window tool's status.js, as `guide_window.py` writes it (DATA.md section 1)."""
    p = Path(tree) / "guide" / "data" / "status.js"
    rec = {"schema": 1, "written": written or time.strftime("%Y-%m-%dT%H:%M:%S-08:00"), "screen": "main",
           "route": route, "manifest": manifest,
           "build": None if version is None else {"version": version, "change": "1", "branch": "x", "date": None}}
    p.write_bytes(_put_text("status", rec).encode("ascii"))
    return p


# ----------------------------------------------------------------------------- the browser

class Browser:
    """A headless Edge on tools/headless.py with one page at `page` (a path), at `size` (w, h)."""

    def __init__(self, page, size=SIZES["L"], route=""):
        if game_running():
            raise GameRunning("StarCitizen.exe is running: no browser is started while the game runs")
        exe = find_browser()
        if not exe:
            raise RuntimeError("no Edge or Chrome found (set GUIDE_TEST_BROWSER)")
        self.page_path = Path(page)
        self.prof = Path(headless.new_profile("scg-test-"))
        f = self.prof / "DevToolsActivePort"
        self.proc = headless.start(exe, self.prof, args=["--remote-debugging-port=0", "--disable-extensions",
                                                         "--disable-background-networking",
                                                         "--disable-component-update", "--disable-sync",
                                                         "--hide-scrollbars", "--window-size=%d,%d" % tuple(size),
                                                         "about:blank"],
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        end = time.monotonic() + 30
        got = None
        while time.monotonic() < end and not got:
            got = devtools_port(f)
            time.sleep(0.05)
        if not got:
            self.close()
            raise RuntimeError("no DevToolsActivePort")
        self.port, path = got
        self.browser = Target("ws://127.0.0.1:%d%s" % (self.port, path))
        tid = self.browser.call("Target.createTarget", {"url": "about:blank"})["targetId"]
        self.t = None
        for _ in range(200):
            for t in self._targets():
                if t.get("id") == tid and t.get("webSocketDebuggerUrl"):
                    self.t = Target(t["webSocketDebuggerUrl"])
                    break
            if self.t:
                break
            time.sleep(0.05)
        if not self.t:
            self.close()
            raise RuntimeError("no page target")
        for m in ("Page.enable", "Runtime.enable", "Log.enable", "Network.enable"):
            self.t.call(m)
        self.t.call("Emulation.setFocusEmulationEnabled", {"enabled": True})
        self.set_size(*size)
        self.open(route)

    def _targets(self):
        import http.client
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        c.request("GET", "/json/list")
        d = json.loads(c.getresponse().read())
        c.close()
        return d

    def url(self, route=""):
        return self.page_path.resolve().as_uri() + (route or "")

    def open(self, route="", ready=True, page=None):
        """Navigate to the page (a new document) at a route; waits for the frame to be drawn (or for the
        state "cannot read", which leaves the phase at loading). `page` moves the browser to another tree."""
        if page is not None:
            self.page_path = Path(page)
        self.t.call("Page.navigate", {"url": "about:blank"})     # a new document each time, never a hash step
        self.t.wait("location.href === 'about:blank' && document.readyState === 'complete'")
        self.t.call("Page.navigate", {"url": self.url(route)})
        time.sleep(0.1)
        self.t.wait("document.readyState === 'complete'")
        if ready:
            self.wait("window.SCG && SCG.frame && (SCG.frame.phase() !== 'loading' || SCG.fault !== null)", 20)
        return self

    def on_new_document(self, source):
        """Run `source` in every new document before the page's own scripts; returns an id for forget()."""
        return self.t.call("Page.addScriptToEvaluateOnNewDocument", {"source": source})["identifier"]

    def forget(self, ident):
        self.t.call("Page.removeScriptToEvaluateOnNewDocument", {"identifier": ident})

    def screenshot(self, path):
        """The page as a PNG at the window's size (Page.captureScreenshot), written to `path`."""
        data = self.t.call("Page.captureScreenshot", {"format": "png"})["data"]
        Path(path).write_bytes(base64.b64decode(data))
        return Path(path)

    def eval(self, expr):
        return self.t.js(expr)

    def wait(self, expr, timeout=20.0):
        return self.t.wait(expr, timeout)

    def settle(self, seconds=0.3):
        self.t.pump(seconds)

    def set_size(self, w, h):
        self.t.size(w, h)

    def key(self, key, code=None, vk=0, mods=0, text=None):
        """One key press: key as the DOM names it ("ArrowDown", "Enter", "k"), mods 2 = Ctrl, 1 = Alt."""
        down = {"type": "keyDown" if text else "rawKeyDown", "key": key, "code": code or key,
                "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk, "modifiers": mods}
        if text:
            down["text"] = text
        self.t.call("Input.dispatchKeyEvent", down)
        self.t.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": key, "code": code or key,
                                               "windowsVirtualKeyCode": vk, "nativeVirtualKeyCode": vk, "modifiers": mods})

    def type(self, s):
        for ch in s:
            self.t.key(ch)

    def click(self, selector):
        """A real mouse click at the centre of the first element the selector finds."""
        box = self.eval("(function(){var e=document.querySelector(%s); if(!e) return null; var r=e.getBoundingClientRect();"
                        " return [r.left+r.width/2, r.top+r.height/2];})()" % json.dumps(selector))
        if not box:
            raise AssertionError("nothing to click: %s" % selector)
        for kind in ("mousePressed", "mouseReleased"):
            self.t.call("Input.dispatchMouseEvent", {"type": kind, "x": box[0], "y": box[1], "button": "left", "clickCount": 1})

    def requests(self):
        return [e["params"]["request"]["url"] for e in self.t.events if e.get("method") == "Network.requestWillBeSent"]

    def errors(self):
        out = []
        for e in self.t.events:
            m = e.get("method")
            if m == "Log.entryAdded" and e["params"]["entry"].get("level") == "error":
                url = e["params"]["entry"].get("url") or ""
                if url.endswith(OPTIONAL):      # files that may be absent by design (DATA.md section 1)
                    continue
                out.append("%s %s" % (e["params"]["entry"].get("text"), url))
            elif m == "Runtime.exceptionThrown":
                out.append(e["params"]["exceptionDetails"].get("exception", {}).get("description")
                           or e["params"]["exceptionDetails"].get("text"))
        return out

    def clear_events(self):
        self.t.events = []

    def close(self):
        try:
            self.browser.call("Browser.close", timeout=10)
        except Exception:  # noqa: BLE001
            pass
        for tgt in (getattr(self, "t", None), getattr(self, "browser", None)):
            try:
                tgt.ws.s.close()
            except Exception:  # noqa: BLE001
                pass
        try:
            self.proc.wait(20)
        except Exception:  # noqa: BLE001
            pass
        try:
            if self.proc.poll() is None:
                self.proc.kill()
                self.proc.wait(10)
        finally:
            headless.ended()
            shutil.rmtree(self.prof, ignore_errors=True)


MEASURE_JS = r"""(function(){
  var W = innerWidth, H = innerHeight, de = document.documentElement, out = {};
  out.win = [W, H]; out.scroll = [de.scrollWidth, de.scrollHeight, document.body.scrollWidth, document.body.scrollHeight];
  var minF = 999, minAt = null, past = [], clipped = [];
  var all = document.body.querySelectorAll('*');
  for (var i = 0; i < all.length; i++) {
    var e = all[i];
    if (e.closest('[hidden]') || e.closest('.toosmall')) continue;
    var cs = getComputedStyle(e);
    if (cs.display === 'none' || cs.visibility === 'hidden') continue;
    var r = e.getBoundingClientRect();
    if (r.width === 0 && r.height === 0) continue;
    var own = false;
    for (var c = e.firstChild; c; c = c.nextSibling) if (c.nodeType === 3 && c.nodeValue.trim()) { own = true; break; }
    var ctl = /^(INPUT|SELECT|TEXTAREA|BUTTON)$/.test(e.tagName);   /* a control draws its own text (a select's options) */
    if (own || ctl) { var f = parseFloat(cs.fontSize); if (f < minF) { minF = f; minAt = e.className || e.tagName; } }
    if (r.right > W + 1 || r.bottom > H + 1 || r.left < -1 || r.top < -1) {
      var sc = e.parentElement, inside = false;
      while (sc && sc !== document.body) { var o = getComputedStyle(sc).overflow; if (o !== 'visible') { inside = true; break; } sc = sc.parentElement; }
      if (!inside) past.push((e.className || e.tagName) + '');
    }
    var ov = cs.overflowX;
    if (own && (ov === 'hidden' || ov === 'clip') && e.scrollWidth > e.clientWidth + 1 && cs.textOverflow !== 'ellipsis') clipped.push((e.className || e.tagName) + '');
  }
  out.minFont = minF; out.minFontAt = String(minAt); out.past = past.slice(0, 20); out.clipped = clipped.slice(0, 20);
  out.docScrolls = out.scroll[0] > W || out.scroll[1] > H;
  return out;
})()"""


def measure(b):
    """The frame's measures (T859's cap.py, ported): document scroll against the window, smallest text,
    elements past the window's edge (outside any scrolling box), elements clipped with no ellipsis."""
    return b.eval(MEASURE_JS)

"""Video 5's filmed part: the dashboard's Force feedback settings, with invented settings in a folder of their own.

The folder is capture.py's StagedFfb, as for the READMEs' pictures. A press on the page would run the force feedback program's
own `set`; here it never does: the page's request is answered in the page, and `put` writes the invented folder, as `set` would.
"""
import atexit
import importlib.util
import json

from story import VIDEOS

ANSWER = """(() => { const real = window.fetch; window.fetch = function (url, opts) {
  return opts && opts.method === "POST" && String(url).includes("/api/ffb")
    ? Promise.resolve(new Response('{"ok": true}', {status: 200, headers: {"Content-Type": "application/json"}})) : real.apply(this, arguments); }; })()"""
ROW = "document.querySelector('#ffbw-grid input[data-ffb=%s]')"


def lines():
    """The invented flight of video 2."""
    spec = importlib.util.spec_from_file_location("session_dashboard", VIDEOS / "dashboard" / "session.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def flying(film):
    """A small ship in flight, and force feedback that plays."""
    film.S, film.ffb = lines(), film.capture.StagedFfb()
    atexit.register(film.ffb.close)
    film.open(film.S.past(1500, film.S.PISCES), env=film.ffb.env)
    film.ship(film.S.PISCES, speed=212.0, fuel=0.84)
    film.js(ANSWER)


SETS = {"flying": flying}


def put(film, **values):
    """The invented settings changed, as the program's own `set` writes them: enabled, master, or an effect's (on, strength)."""
    file = film.ffb.folder / "settings.json"
    given = json.loads(file.read_text(encoding="utf-8"))
    for name, value in values.items():
        if name in ("enabled", "master"):
            given[name] = value
        else:
            given["effects"][name] = {"on": value[0], "strength": value[1]}
    file.write_text(json.dumps(given), encoding="utf-8")
    on = given["enabled"]
    film.ffb.status = {**film.ffb.status, "state": "active" if on else "off", "why": "" if on else "settings", "master": given["master"], "effects": given["effects"]}
    film.ffb._write()


def top_of(film, what, high=430):
    """The upper part of a window fills the picture, so that its letters are easy to read."""
    x, y, w, h = film.box(what)
    film.look([x, y, w, min(h, high)])


def do_switch(film, seconds, more):
    """The gear, then force feedback off and on."""
    film.look()
    film.click("#sw-gear", 0.9, "document.getElementById('settings').open")
    film.over(0.5)
    top_of(film, "dialog[open]")
    film.over(max(0.3, seconds * 0.55 - film.since()))
    film.click('input[name="ffb"][value="off"] + span', 0.6)
    put(film, enabled=False)
    film.over(max(1.4, seconds * 0.82 - film.since()))
    film.click('input[name="ffb"][value="on"] + span', 0.5)
    put(film, enabled=True)
    film.over(seconds - film.since())


def number(film, name, text):
    """Another strength, typed into its field."""
    film.click('#ffbw-grid input[data-ffb="%s"]' % name, 0.7)
    film.js(ROW % json.dumps(name) + ".select()")
    film.type(text)
    film.page.call("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13, "text": "\r"})
    film.page.call("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13})


def do_overall(film, seconds, more):
    """The window with the strengths, and the first number."""
    film.click("#set-ffb-open", 0.7, "document.getElementById('ffbw').open")
    film.over(0.4)
    top_of(film, "#ffbw .set__box")
    film.over(max(0.3, seconds * 0.55 - film.since()))
    number(film, "master", "60")
    put(film, master=60)
    film.over(seconds - film.since())


def do_each(film, seconds, more):
    """One effect weaker, one off, and the long list."""
    number(film, "boost.strength", "50")
    put(film, boost=(True, 50))
    film.over(max(0.4, seconds * 0.42 - film.since()))
    film.click(more or 'input[name="ffbe-gunfire"][value="off"] + span', 0.7)
    put(film, gunfire=(False, 100))
    film.over(max(0.8, seconds * 0.6 - film.since()))
    film.over(seconds - film.since(), readings=lambda part: film.js(
        "(() => { const b = [...document.querySelectorAll('#ffbw, #ffbw *')].find((e) => e.scrollHeight > e.clientHeight + 40 && getComputedStyle(e).overflowY !== 'visible');"
        " if (b) b.scrollTop = %f * (b.scrollHeight - b.clientHeight); })()" % min(1.0, part * 1.3)))

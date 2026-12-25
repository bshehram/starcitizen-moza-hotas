#!/usr/bin/env python3
"""The two pictures of SC Guide for the READMEs, from the installed game's own tables and nothing else.

    python guide/screenshots/capture.py --out DIR [--game DIR] [--install]

It copies this checkout's guide/app/ and the game tables of --game (default guide/data/game/live, the
output of `guide.py kb build`; from a worktree, name the main checkout's) into a temporary folder, builds
the guide there with `guide.py build`, and takes each shot of SHOTS in a headless Edge at 1920 x 1080.
guide/data/ is only read, and only its game tables: the player's record (guide/data/user/) and the community
layers (guide/data/ref/) are never opened, so neither can be in a picture.

The tables the guide shares with the dashboard (dashboard/reference/) go in as copies without what is not
the game's: shops.json and refineries.json empty (names and yields from UEX), ships.json without `fleet`, and
in every table no entry marked `src` ref, seen or user and no text that names a community site.

It stops, and installs nothing, when the game runs, the build fails, the built guide holds a record of
the player's or names a community site, or a page's text (visible text, titles, labels) holds a personal value
dashboard/tests/test_privacy.py learned from the local game logs (it needs logs to learn from). Each picture
is 256 colors with no metadata. --out keeps the pictures and <name>.txt, the page's text; --install then copies
the pictures into this folder. Look at each one at full size before you publish it.

Windows, Edge (or Chrome), Pillow. About a minute.
"""
import argparse
import json
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
for folder in ("tools", "dashboard/tests"):
    sys.path.insert(0, str(REPO / folder))
import guide_app_support as app  # noqa: E402
import test_privacy  # noqa: E402

BADGER = "#/blueprints/bp:bp_craft_klwe_laserrepeater_s2?cat=blueprints.vehicleweaponss2"
SHOTS = [("blueprint", BADGER, None, "CF-227 Badger Repeater"),      # name, route, words typed, what must show
         ("search", BADGER, "transport", "Interstellar Transport Guild")]
SHARED = ("ores", "resources", "ships", "contracts", "briefs", "locations", "law", "shops", "refineries")
EMPTY = ("shops", "refineries")
STORE_KINDS = {"entry", "plan", "objective", "note"}
COMMUNITY = re.compile(r"\buex|scmdb|sc-trade|wiki api|starcitizen\.tools|cargodeck", re.I)
GAME_OWN = re.compile(r"keycard_tsg_cargodeck", re.I)                # the game's own key card for a cargo deck
PAGE_TEXT = """(() => { const t = [document.body.innerText];
  for (const e of document.querySelectorAll('[title]')) t.push(e.getAttribute('title'));
  for (const e of document.querySelectorAll('[aria-label]')) t.push(e.getAttribute('aria-label'));
  return t.join('\\n'); })()"""


def only_the_games(v):
    """A table's value without the entries and texts that are not from the game's files."""
    if isinstance(v, dict):
        return {k: only_the_games(x) for k, x in v.items() if not foreign(x)}
    if isinstance(v, list):
        return [only_the_games(x) for x in v if not foreign(x)]
    return "" if isinstance(v, str) and COMMUNITY.search(v) else v


def foreign(x):
    return isinstance(x, dict) and x.get("src") in ("ref", "seen", "user")


def build(tree, game):
    """The guide in `tree`, built from the game's tables; returns the page."""
    data, ref = tree / "guide" / "data", tree / "reference"
    shutil.copytree(REPO / "guide" / "app", tree / "guide" / "app")
    (data / "game" / "live").mkdir(parents=True)
    for p in sorted(game.glob("*.json")):
        shutil.copy2(p, data / "game" / "live")
    ref.mkdir()
    for t in SHARED:
        doc = json.loads((REPO / "dashboard" / "reference" / (t + ".json")).read_text(encoding="utf-8"))
        meta = {k: doc["_meta"][k] for k in ("build", "change", "generated")}
        doc = {k: {} if t in EMPTY or k == "fleet" else only_the_games(v) for k, v in doc.items()}
        (ref / (t + ".json")).write_text(json.dumps(dict(doc, _meta=meta)), encoding="utf-8")
    r = subprocess.run([sys.executable, "-B", str(REPO / "tools" / "guide.py"), "build", "--data", str(data), "--ref",
                        str(ref), "--no-plan"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        sys.exit("guide.py build failed (%d):\n%s" % (r.returncode, (r.stdout + r.stderr)[-2000:]))
    return tree / "guide" / "app" / "index.html"


def check_build(tree):
    """Stops when the built guide holds a player's record or a community site's name."""
    d = app.data_dir(tree)
    m = app.read_file(d / "manifest.js")
    kinds = {k for f in m["search"]["files"] for k in app.read_file(d / f)["kind"]}
    if m.get("user") or m.get("layers") or kinds & STORE_KINDS:
        sys.exit("the built guide holds a player's record or a community layer")
    for p in sorted(tree.rglob("guide/data/app/**/*.js")):
        hit = COMMUNITY.search(GAME_OWN.sub("", p.read_text(encoding="ascii")))
        if hit:
            sys.exit("%s names a community site: %s" % (p.name, hit.group()))


def reencode(src, dst):
    """The screenshot as a 256-color PNG with no chunk but IHDR, PLTE, IDAT and IEND."""
    from PIL import Image
    with Image.open(src) as im:
        q = im.convert("RGB").quantize(256, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    q.info.clear()
    q.save(dst, format="PNG", optimize=True)
    data, pos, chunks = dst.read_bytes(), 8, set()
    while pos < len(data):
        n, kind = struct.unpack(">I4s", data[pos:pos + 8])
        chunks.add(kind)
        pos += 12 + n
    if chunks != {b"IHDR", b"PLTE", b"IDAT", b"IEND"}:
        sys.exit("%s has other chunks: %s" % (dst.name, sorted(chunks)))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True, type=Path, help="a folder outside the repo for the pictures and their text")
    ap.add_argument("--game", type=Path, default=REPO / "guide" / "data" / "game" / "live", help="the game tables")
    ap.add_argument("--install", action="store_true", help="copy the pictures into guide/screenshots/")
    a = ap.parse_args()
    if app.game_running():
        sys.exit("StarCitizen.exe is running: nothing started")
    if not (a.game / "blueprints.json").is_file():
        sys.exit("no game tables in %s: run `python tools/guide.py kb build`, or name them with --game" % a.game)
    ids = test_privacy.identifiers()
    if ids is None:
        sys.exit("no game log to learn personal values from: the text check would be blind")
    checks = [(kind, test_privacy.matcher(kind, vs)) for kind, vs in ids.items() if vs]
    print("personal values learned from %d logs" % test_privacy.identifiers.logs_read)
    a.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="scg-shots-") as tmp:
        tree = Path(tmp)
        page = build(tree, a.game)
        check_build(tree)
        b = app.Browser(page, app.SIZES["L"])
        try:
            for name, route, words, must in SHOTS:
                b.open(route)
                b.settle(1.2)
                if words:
                    b.key("k", "KeyK", 75, 2)       # Ctrl K
                    b.type(words)
                    b.settle(1.2)
                text = b.eval(PAGE_TEXT)
                hits = sorted(kind for kind, rx in checks if rx.search(text.encode("utf-8")))
                if hits or must not in text or b.errors():
                    sys.exit("%s: not taken (personal values: %s; page errors: %s; %r shown: %s)"
                             % (name, hits, b.errors(), must, must in text))
                (a.out / (name + ".txt")).write_text(text, encoding="utf-8")
                b.screenshot(tree / "raw.png")
                reencode(tree / "raw.png", a.out / (name + ".png"))
                print("%s.png: %d KB" % (name, (a.out / (name + ".png")).stat().st_size // 1024))
        finally:
            b.close()
    if a.install:
        for name, *_ in SHOTS:
            shutil.copyfile(a.out / (name + ".png"), HERE / (name + ".png"))
        print("installed in %s" % HERE)


if __name__ == "__main__":
    main()

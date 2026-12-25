"""The pages that stand alone: one section of the dashboard as one HTML file with everything in it (plan T1160).

    python tools/pages.py build     makes every page of SECTIONS and writes docs/<name>/index.html where it differs
    python tools/pages.py check     writes nothing: exit 0 "current", exit 10 with the pages that would change

Such a page opens from disk by a double click, from any web host and from the dashboard's service. It needs no Python, no
service and no game, and it asks nobody for anything: its own policy forbids it (`policy`).

**One source.** Its script and its style are cut from dashboard/web/app.js and style.css at each build, so a section and its
page cannot drift apart: tools/test_pages.py fails until `build` was run and docs/ committed. What is cut stands between two
comment lines of its own, `// [alone: <part>]` and `// [alone: end]` (in the style sheet the same words in `/* */`), in the
file's order. Around it stand the files of dashboard/web/alone/: page.html (the frame), host.js before the parts (what the
dashboard gives them there), the section's own script after them, alone.css last.

**What stops a build** (`Refused`: nothing is written, exit 1, each fault with its file and line):
- a name the page's script uses, that app.js declares at its top level and this script does not declare where it is used
  (`Script.missing`): it would fail only when that line runs. A name the script declares twice at its top;
- a mark with no end or no start, a part no section has, a section's part the file has not, a part of the style sheet whose
  braces or comments do not close;
- a word that sends or keeps something (NEVER), the end of its own element in the script or the style, an icon the sprite
  has not.

**The data** comes from tracked files alone: nothing of dashboard/data/ is opened, and no date of the run is written, so the
same sources give the same bytes. A new section is an entry of SECTIONS, its marks, its script in web/alone/ and a function
for its data.

Standard library, no Data.p4k, about a second. Tests: tools/test_pages.py (no browser), dashboard/tests/test_page_alone.py.
"""
import argparse
import base64
import bisect
import hashlib
import html
import json
import os
import re
import string
import sys
from collections import namedtuple
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "dashboard" / "web"
ALONE = WEB / "alone"
DOCS = ROOT / "docs"
BESIDE = {".gitattributes": b"* text eol=lf\n*.png binary\n",      # the pages' bytes are the same in every checkout
          ".nojekyll": b""}                                         # GitHub's pages serve the folder as it is
END = "end"
MARK = re.compile(r"\s*(?://\s*\[alone: (\S+)\]|/\*\s*\[alone: (\S+)\]\s*\*/)\s*")
NEVER = ("fetch(", "EventSource", "XMLHttpRequest", "WebSocket", "sendBeacon", "import(", "document.cookie", "localStorage",
         "sessionStorage", "indexedDB")

Piece = namedtuple("Piece", "part path line text")           # `line`: where its first line stands in the file `path`
Section = namedtuple("Section", "title description parts icons script data")


class Refused(Exception):
    """The page cannot be made of these sources; the message says what is wrong, and where."""


def read(path):
    """A source as text with \\n line ends, whatever git gave this checkout."""
    return path.read_text(encoding="utf-8").replace("\r\n", "\n")


# ---------------------------------------------------------------- the marks

def cut(path, text, known):
    """The parts of `text` between its marks, in its order. `known`: the parts there may be."""
    out, part, at, body = [], None, 0, []
    for n, line in enumerate(text.split("\n"), 1):
        m = MARK.fullmatch(line)
        if m is None:
            if "[alone:" in line:
                raise Refused("%s:%d: a mark stands on a line of its own, written [alone: <part>]" % (path, n))
            body.append(line + "\n")
            continue
        name = m[1] or m[2]
        if name == END:
            if part is None:
                raise Refused("%s:%d: an end with no mark before it" % (path, n))
            out.append(Piece(part, path, at + 1, "".join(body)))
            part = None
            continue
        if part is not None:
            raise Refused("%s:%d: the part %s has no end before the next mark (line %d)" % (path, at, part, n))
        if name not in known:
            raise Refused("%s:%d: no page has a part %s (there are: %s)" % (path, n, name, ", ".join(sorted(known))))
        part, at, body = name, n, []
    if part is not None:
        raise Refused("%s:%d: the part %s has no end" % (path, at, part))
    return out


def parts_of(pieces, wanted, path):
    for name in wanted:
        if not any(p.part == name for p in pieces):
            raise Refused("%s: no part %s is marked" % (path, name))
    return [p for p in pieces if p.part in wanted]


_CSS = re.compile(r"/\*.*?\*/|\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*'|(/\*|[{}])", re.S)


def closed(piece):
    """A part of the style sheet, when its comments and braces close in it: half a rule would take the next part with it."""
    depth = 0
    for m in _CSS.finditer(piece.text):
        if m[1]:
            depth += {"{": 1, "}": -1}.get(m[1], 0)
            if m[1] == "/*" or depth < 0:
                line = piece.line + piece.text.count("\n", 0, m.start())
                raise Refused("%s:%d: %s in the part %s" % (piece.path, line, "a comment that does not close" if m[1] == "/*" else "a } with no {", piece.part))
    if depth:
        raise Refused("%s:%d: a rule of the part %s does not close" % (piece.path, piece.line, piece.part))
    return piece


# ---------------------------------------------------------------- the names

_WORD = re.compile(r"\s+|(//[^\n]*|/\*.*?\*/)|(\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*'|\d[\w.]*)|([A-Za-z_$][\w$]*)|(=>|\.\.\.|\?\.(?!\d)|.)", re.S)
_REGEX = re.compile(r"/(?:[^/\\\[\n]|\\.|\[(?:[^\]\\\n]|\\.)*\])+/[a-z]*")
_CHUNK = re.compile(r"(?:[^`\\$]|\\.|\$(?!\{))*", re.S)      # a template's text, to its end or the next ${
_BEFORE_REGEX = frozenset(("return", "typeof", "case", "in", "of", "delete", "void", "throw", "new", "else", "do"))
_NO_METHOD = frozenset(("if", "for", "while", "switch", "catch", "with", "function", "return"))
_PAIRS = {")": "(", "]": "[", "}": "{"}


class Script:
    """A script's words: which names it declares, where each holds, and which it uses. It reads app.js's kind of code: every
    statement has its semicolon. `where(offset)` names a place for a message."""

    def __init__(self, text, where):
        self.where, self.kind, self.word, self.at = where, [], [], []       # kind: "n" a name, "l" a string, number or regex, "p" the rest
        self._read(text, 0, False)
        self.pair, self.inside, stack = {}, [], [-1]        # an opening's closing word; the innermost opening each word stands in
        for i, w in enumerate(self.word):
            if self.kind[i] == "p" and w in _PAIRS:
                if stack[-1] < 0 or self.word[stack[-1]] != _PAIRS[w]:
                    raise Refused("%s: a %s with no %s" % (where(self.at[i]), w, _PAIRS[w]))
                self.pair[stack.pop()] = i
            self.inside.append(stack[-1])
            if self.kind[i] == "p" and w in "([{":
                stack.append(i)
        if len(stack) > 1:
            raise Refused("%s: a %s that does not close" % (where(self.at[stack[-1]]), self.word[stack[-1]]))
        self.kind.append("p"), self.word.append(""), self.at.append(len(text))      # an end to look at
        self.names, self.bound = {}, set()                  # name -> [(first word, last word, at the top)] it holds in; the words that declare
        self._declare()

    def _put(self, kind, word, at):
        self.kind.append(kind), self.word.append(word), self.at.append(at)

    def _read(self, text, i, inner):
        """From `i` to the end; in a template's ${ } to the brace that closes it, whose place it returns."""
        depth, n = 0, len(text)
        while i < n:
            c = text[i]
            if c == "`":
                self._put("l", "``", i)
                i = _CHUNK.match(text, i + 1).end()
                while text[i:i + 2] == "${":
                    self._put("p", "(", i)
                    i = self._read(text, i + 2, True)
                    self._put("p", ")", i)
                    i = _CHUNK.match(text, i + 1).end()
                if i >= n:
                    raise Refused("%s: a template that does not close" % self.where(n))
                i += 1
                continue
            if c == "/" and text[i:i + 2] not in ("//", "/*") and (not self.word or self.kind[-1] == "p" and self.word[-1] not in ")]}" or self.word[-1] in _BEFORE_REGEX):
                m = _REGEX.match(text, i)
                if m:
                    self._put("l", "//", i)
                    i = m.end()
                    continue
            m = _WORD.match(text, i)
            if m[2] or m[3] or m[4]:
                if m[4] in ("\"", "'") or m[4] == "/" and text[i:i + 2] == "/*":
                    raise Refused("%s: a %s that does not close" % (self.where(i), "comment" if m[4] == "/" else "string"))
                if inner and m[4] in ("{", "}"):
                    if m[4] == "}" and not depth:
                        return i
                    depth += 1 if m[4] == "{" else -1
                self._put("l" if m[2] else "n" if m[3] else "p", m[0], i)
            i = m.end()
        if inner:
            raise Refused("%s: a ${ that does not close" % self.where(n - 1))
        return i

    # -- what is declared
    def _block(self, i):
        """(the innermost { } around the word `i` as (first word, last word), how many { } are around it)"""
        got, depth, j = None, 0, self.inside[i]
        while j >= 0:
            if self.word[j] == "{":
                got, depth = got or (j, self.pair[j]), depth + 1
            j = self.inside[j]
        return got or (0, len(self.word)), depth

    def _add(self, i, scope, top=False):
        self.names.setdefault(self.word[i], []).append((*scope, top))
        self.bound.add(i)

    def _past(self, j, stop):
        """From `j` over whole brackets to the first word of `stop` at this level, or the bracket that closes it."""
        while self.word[j] and not (self.kind[j] != "l" and (self.word[j] in stop or self.word[j] in _PAIRS)):
            j = self.pair.get(j, j) + 1
        return j

    def _binds(self, j, end):
        """The words that bind a name in a pattern's inside or a list of parameters. A default's value binds none."""
        out = []
        while j < end:
            if self.word[j] in ("[", "{"):
                out += self._binds(j + 1, self.pair[j])
            elif self.kind[j] == "n" and self.word[j + 1] == ":":
                j += 2
                continue
            elif self.kind[j] == "n":
                out.append(j)
            else:                                           # "..." or a hole
                j += 1
                continue
            j = self._past(j, (",",)) + 1
        return out

    def _body(self, j):
        """The last word of a function's body, or of a loop's, that begins at `j`."""
        return self.pair[j] if self.word[j] == "{" else self._past(j, (";", ","))

    def _params(self, j, end):
        for i in self._binds(j + 1, self.pair[j]):
            self._add(i, (j, end))

    def _declare(self):
        word, kind = self.word, self.kind
        for i, w in enumerate(word):
            if w == "=>" and kind[i] == "p":
                end = self._body(i + 1)
                if word[i - 1] == ")":
                    self._params(next(j for j in range(i - 1, -1, -1) if self.pair.get(j) == i - 1), end)
                else:
                    self._add(i - 1, (i - 1, end))
            if kind[i] != "n" or word[i - 1] in (".", "?."):
                continue
            if w in ("function", "class"):
                j = i + 1 + (word[i + 1] == "*")
                if kind[j] == "n":
                    scope, depth = self._block(i)
                    self._add(j, scope, depth <= 1)
                    j += 1
                if w == "function":
                    self._params(j, self.pair[self.pair[j] + 1])
            elif w in ("const", "let", "var"):
                loop = self.inside[i] if self.inside[i] == i - 1 and word[i - 2] == "for" else None
                scope, depth = self._block(i)
                if loop is not None:
                    scope, depth = (loop, self._body(self.pair[loop] + 1)), 9
                j = i + 1
                while kind[j] == "n" or word[j] in ("[", "{"):
                    for k in [j] if kind[j] == "n" else self._binds(j + 1, self.pair[j]):
                        self._add(k, scope, depth <= 1)
                    j = self._past(j, (",", ";") if loop is None else (",", ";", "of", "in"))
                    if word[j] != ",":
                        break
                    j += 1
            elif word[i + 1] == "(" and (w == "catch" or w not in _NO_METHOD and word[i - 1] != "function") and word[self.pair[i + 1] + 1] == "{":
                self._params(i + 1, self.pair[self.pair[i + 1] + 1])
                self.bound.add(i)                           # a method's own name

    def top(self):
        """{name: how often it is declared at the top}: outside every { }, or in the one the whole script stands in."""
        return {n: sum(t for _, _, t in at) for n, at in self.names.items() if any(t for _, _, t in at)}

    def missing(self, names):
        """[(name, where)] of every one of `names` used where this script does not declare it, each once. A key of an object
        and a name after a dot are not uses."""
        out = {}
        for i, w in enumerate(self.word):
            if (self.kind[i] == "n" and w in names and w not in out and i not in self.bound and self.word[i - 1] not in (".", "?.")
                    and not (self.word[i + 1] == ":" and self.word[i - 1] in ("{", ","))
                    and not any(a <= i <= z for a, z, _ in self.names.get(w, ()))):
                out[w] = self.where(self.at[i])
        return list(out.items())


def whole(text):
    """`where` for one file alone, given its text."""
    ends = [m.start() for m in re.finditer("\n", text)]
    return lambda at: "line %d" % (bisect.bisect_left(ends, at) + 1)


def script_of(pieces, app_names):
    """The page's script: the pieces in one function, when every name in it holds."""
    head = '\n(function () {\n  "use strict";\n'
    text, starts = head, []
    for p in pieces:
        starts.append(len(text))
        text += p.text
    text += "})();\n"

    def where(at):
        i = bisect.bisect_right(starts, at) - 1
        if i < 0:
            return "the page's script"
        p = pieces[i]
        return "%s:%d" % (p.path, p.line + text.count("\n", starts[i], min(at, starts[i] + len(p.text) - 1)))
    s = Script(text, where)
    faults = ["%s: the name %s is app.js's, and stands outside the marks" % (at, n) for n, at in s.missing(app_names)]
    faults += ["the name %s is declared %d times at the top of the page's script" % (n, k) for n, k in s.top().items() if k > 1]
    if faults:
        raise Refused("\n".join(faults))
    return text


# ---------------------------------------------------------------- the page

def sprite_of(index, icons):
    out = []
    for name in icons:
        m = re.search(r'<symbol id="i-%s".*?</symbol>' % re.escape(name), index, re.S)
        if not m:
            raise Refused("dashboard/web/index.html: no icon %s in the sprite" % name)
        out.append(m[0])
    return '<svg class="sprite" width="0" height="0" aria-hidden="true">%s</svg>' % "".join(out)


def policy(script, style):
    """What the page may do: run its own script, wear its own style, draw pictures it holds. Nothing to load, nobody to ask."""
    sha = lambda s: "'sha256-%s'" % base64.b64encode(hashlib.sha256(s.encode("utf-8")).digest()).decode("ascii")
    return "default-src 'none'; script-src %s; style-src %s; img-src data:; base-uri 'none'; form-action 'none'" % (sha(script), sha(style))


def as_json(data):
    """For a <script type="application/json">: no `<`, so no text in it can end the element."""
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")


def render(name, section, extra=""):
    """The page of a section, as text. `extra`: one more piece of script at the end (the tests')."""
    known = {p for s in SECTIONS.values() for p in s.parts} | set(section.parts)
    app, sheet, index = (read(WEB / n) for n in ("app.js", "style.css", "index.html"))
    js = parts_of(cut("dashboard/web/app.js", app, known), section.parts, "dashboard/web/app.js")
    css = parts_of(cut("dashboard/web/style.css", sheet, known), section.parts, "dashboard/web/style.css")
    own = lambda n: Piece("", "dashboard/web/alone/" + n, 1, read(ALONE / n))
    script = script_of([own("host.js"), *js, own(section.script), Piece("", "extra", 1, extra)], Script(app, whole(app)).top())
    style = "\n" + "".join([closed(p).text for p in css] + [colors(), closed(own("alone.css")).text])
    for text, ends, what in ((script, r"</script|<!--", "script"), (style, r"</style", "style")):
        bad = [w for w in NEVER if w in text] if what == "script" else []
        bad += re.findall(ends, text, re.I)
        if bad:
            raise Refused("the page's %s may not hold %s" % (what, ", ".join(bad)))
    icon = re.search(r'<link rel="icon"[^>]*href="data:[^>]*>', index)
    return string.Template(read(ALONE / "page.html")).substitute(
        policy=policy(script, style), title=html.escape(section.title), description=html.escape(section.description), name=name,
        icon=icon[0] if icon else "", style=style, sprite=sprite_of(index, section.icons), data=as_json(section.data()), script=script)


def _scdash():
    if str(ROOT / "dashboard") not in sys.path:
        sys.path.insert(0, str(ROOT / "dashboard"))


def colors():
    """The default base color's tokens, light and dark: the page follows the visitor's system."""
    _scdash()
    from scdash import theme
    return theme.sheet(*(theme.derive(theme.DEFAULT_BASE, look)["tokens"] for look in (theme.DARK, theme.LIGHT)), "system")[1]


def daylight_data():
    """Every place and every body's clock as it stands with nothing seen: no sighting of anybody's is read."""
    _scdash()
    from scdash import daylight, refdata
    from scdash.names import LocationNames
    ref = refdata.RefData(prices=ROOT / "docs" / "none", fleet=refdata.OWN_FLEET)       # neither is opened for this
    sites = ref.day_sites(LocationNames.load(ref.folder / "locations.json"))
    meta = json.loads(read(ref.folder / "daylight.json"))["_meta"]
    clocks = {}
    for key in sites.order:
        c = daylight.judge((), sites, key, meta["change"])
        clocks[key] = {"shift_ms": int(round(c["shift"] * 60000)), "trust": daylight.trust(c)}
    return {"schema": 1, "build": {"version": meta["build"], "change": meta["change"]},
            "catalog": json.loads(daylight.catalog(sites)[0]), "clocks": clocks}


SECTIONS = {
    "daylight": Section(
        title="Daylight on every planet and moon · Star Citizen",
        description="Is it light there now, and until when? Every place on the planets and moons of Star Citizen, with its local time and its ground.",
        parts=("kit", "daylight"), icons=("check", "clock", "down", "find", "x"), script="daylight.js", data=daylight_data),
}


# ---------------------------------------------------------------- the commands

def pages():
    """{the file: its bytes} of every page and of the two files beside them, made and checked before any is written."""
    return {**{DOCS / name / "index.html": render(name, s).encode("utf-8") for name, s in SECTIONS.items()},
            **{DOCS / name: data for name, data in BESIDE.items()}}


def stale(made):
    return [p for p, data in made.items() if not p.is_file() or p.read_bytes() != data]


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def main(argv=None, out=print):
    ap = argparse.ArgumentParser(description="The dashboard's sections as pages that stand alone (docs/).")
    ap.add_argument("command", choices=("build", "check"), help="build: write docs/; check: only say whether it is current")
    command = ap.parse_args(argv).command
    try:
        made = pages()
    except Refused as e:
        print("Nothing was written.\n%s" % e, file=sys.stderr)
        return 1
    old = stale(made)
    name = lambda p: p.relative_to(ROOT).as_posix() if p.is_relative_to(ROOT) else str(p)
    if command == "check":
        for p in old:
            out("%s would change: run python tools/pages.py build and commit docs/" % name(p))
        if not old:
            out("current")
        return 10 if old else 0
    for p, data in made.items():
        if p in old:
            write(p, data)
        out("%s  %d bytes%s" % (name(p), len(data), "" if p in old else ", unchanged"))
    return 0


if __name__ == "__main__":
    sys.exit(main())

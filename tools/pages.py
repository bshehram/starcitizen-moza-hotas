"""The pages that stand alone: one section of the dashboard as one HTML file with everything in it (plan T1160).

    python tools/pages.py build     makes the page of every section, the front page and what stands beside them, and writes docs/ where it differs
    python tools/pages.py check     writes nothing: exit 0 "current", exit 10 with the pages that would change

Such a page opens from disk by a double click, from any web host and from the dashboard's service. It needs no Python, no
service and no game, and it asks nobody for anything: its own policy forbids it (`policy`).

**One source.** Its script and its style are cut from dashboard/web/app.js and style.css at each build, so a section and its
page cannot drift apart: tools/test_pages.py fails until `build` was run and docs/ committed. What is cut stands between two
comment lines of its own, `// [alone: <part>]` and `// [alone: end]` (in the style sheet the same words in `/* */`), in the
file's order. Around it stand the files of dashboard/web/alone/: page.html (the frame), host.js before the parts (what every
page's script may use), the section's own script after them, alone.css after the parts of the style, the section's own last.

**Beside the pages** it makes docs/index.html out of front.html (the front page: every section by its name and its LINE), a
docs/<name>/manifest.webmanifest each (the page on a home screen) and docs/sw.js out of sw.js (the pages when there is no
network). The last two are for a web host: host.js asks for them on `https:` alone. sw.js holds the hash of all the pages, which
is how an open tab learns of a new version. The two icons (docs/icon-192.png, icon-512.png) were drawn once: docs/CLAUDE.md.

**What stops a build** (`Refused`: nothing is written, exit 1, each fault with its file and line):
- a name the page's script uses, that app.js declares at its top level and this script does not declare where it is used
  (`Script.missing`): it would fail only when that line runs. A name the script declares twice at its top;
- a mark with no end or no start, a part no section has, a section's part marked in neither file, a part of the style sheet
  whose braces or comments do not close;
- a word that sends or keeps something (NEVER; host.js and sw.js may hold those of MAY), another host named in the script,
  the end of its own element in the script or the style, an icon the sprite has not;
- a section's file with a field missing or of the wrong kind, and whatever its `data` says is wrong (ValueError).

**A section** is one file, tools/alone/<name>.py: its name is the page's address, its fields are those of FIELDS, its `data`
gives what the page shows. With it go its marks in app.js and style.css, its script web/alone/<name>.js and, when it has rules
of its own, web/alone/<name>.css. Nothing else names a section but the service's table (scdash/server.py, `PAGES`).

**The data** comes from tracked files alone: nothing of dashboard/data/ is opened, and no date of the run is written, so the
same sources give the same bytes.

Standard library, no Data.p4k, about a second. Tests, no browser: tools/test_pages.py, and tools/test_pages_<name>.py for a
section's data; in one: dashboard/tests/test_page_alone.py, and test_page_alone_<name>.py.
"""
import argparse
import base64
import bisect
import functools
import hashlib
import html
import importlib.util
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
HERE = ROOT / "tools" / "alone"                                     # a section a file
DOCS = ROOT / "docs"
BESIDE = {".gitattributes": b"* text eol=lf\n*.png binary\n",      # the pages' bytes are the same in every checkout
          ".nojekyll": b""}                                         # GitHub's pages serve the folder as it is
END = "end"
MARK = re.compile(r"\s*(?://\s*\[alone: (\S+)\]|/\*\s*\[alone: (\S+)\]\s*\*/)\s*")
NEVER = ("fetch(", "EventSource", "XMLHttpRequest", "WebSocket", "sendBeacon", "import(", "importScripts", "document.cookie",
         "cookieStore", "localStorage", "sessionStorage", "indexedDB", "caches", "serviceWorker", "Worker(")
MAY = {"host.js": ("localStorage", "serviceWorker"),         # the last address of an installed page; asking for the worker
       "sw.js": ("fetch(", "caches")}                        # the worker: a page of this site, and its copy for when there is no network
ELSEWHERE = re.compile(r"https?://(?!www\.w3\.org/)[^\s\"'`]*")       # another host in a script; w3.org names SVG, and is never asked
STYLED = re.compile(r"setAttribute\(\s*[\"'`]style|\bstyle=")          # the page's policy refuses a style attribute

Piece = namedtuple("Piece", "part path line text")           # `line`: where its first line stands in the file `path`

# What a section's file gives. A text is one line that is not empty; `texts` is a tuple of them.
_text = lambda v: isinstance(v, str) and v.strip() == v != "" and "\n" not in v
_texts = lambda v: isinstance(v, tuple) and all(_text(x) for x in v)
_credits = lambda v: isinstance(v, tuple) and all(_texts(c) and len(c) == 3 and c[2].startswith("https://") for c in v)
FIELDS = {
    "ORDER": (lambda v: type(v) is int, "a whole number: its place on the front page"),
    "NAME": (_text, "a line of text: the page's head"),
    "TITLE": (_text, "a line of text: its <title>"),
    "DESCRIPTION": (_text, "a line of text: one or two sentences"),
    "LINE": (_text, "a line of text: its sentence on the front page"),
    "PARTS": (lambda v: _texts(v) and v, "a tuple of the marks it takes, one at least"),
    "ICONS": (_texts, "a tuple of names in the sprite"),
    "OLD": (_text, "a line of text: what a newer build means for it"),
    "NOTES": (_texts, "a tuple of sentences"),
    "CREDITS": (_credits, "a tuple of (what, whose, an https:// address)"),
    "data": (callable, "a function of (ref, names)"),
}
Section = namedtuple("Section", ["key"] + [f.lower() for f in FIELDS])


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


def parts_of(files, wanted):
    """The wanted parts of each file's pieces. A part may stand in one file alone, and must stand in one."""
    for name in wanted:
        if not any(p.part == name for pieces in files for p in pieces):
            raise Refused("no part %s is marked in app.js or in style.css" % name)
    return [[p for p in pieces if p.part in wanted] for pieces in files]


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


def words_of(pieces):
    """Refuses a word that sends or keeps, another host and a style attribute, with the file and the line of each."""
    faults = []
    for p in pieces:
        never = [w for w in NEVER if not any(w in may and p.path.endswith("/web/alone/" + name) for name, may in MAY.items())]
        found = [(p.text.index(w), "may not hold %s" % w) for w in never if w in p.text]
        found += [(m.start(), "names another host, %s" % m[0]) for m in ELSEWHERE.finditer(p.text)]
        found += [(m.start(), "sets a style attribute, which the page's policy refuses") for m in STYLED.finditer(p.text)]
        faults += ["%s:%d: the page's script %s" % (p.path, p.line + p.text.count("\n", 0, at), says) for at, says in sorted(found)]
    if faults:
        raise Refused("\n".join(faults))


# ---------------------------------------------------------------- the page

REPO = "https://github.com/bshehram/starcitizen-moza-hotas"
NOTICE = ("This is an unofficial fansite. It is not affiliated with, endorsed by or supported by Cloud Imperium Games or Roberts Space "
          "Industries. Star Citizen is a trademark of Cloud Imperium Games; the game's names, texts and figures are theirs.")
ICONS = ("check", "copy", "down", "find", "x")               # the frame's own, beside a section's
DRAWN = {                                                       # those the dashboard has not: a sheet over another; a blueprint, a part with its measure; more than one player
    "copy": '<path d="M8.5 8.5h11v12h-11zM15.5 8.5v-5h-11v12h4"/>',
    "bp": '<path d="M2.5 4.5h19v15h-19Z"/><path d="M6.5 15.8V8.2h6.2v7.6Z"/><path d="M17 8.2v7.6M15.6 8.2h2.8M15.6 15.8h2.8"/>',
    "crew": '<circle cx="8.6" cy="7.6" r="3.3"/><path d="M2.4 20.5c0-4.6 2.4-7 6.2-7s6.2 2.4 6.2 7"/><path d="M15 4.6a3.3 3.3 0 0 1 0 6"/><path d="M17.4 13.9c2.8.7 4.2 3 4.2 6.6"/>',
}


def link(words, to):
    return '<a href="%s" rel="noopener noreferrer">%s</a>' % (html.escape(to), html.escape(words))


def feet(lines):
    """A foot of (class, inner HTML) lines, the notice its last."""
    return '<footer class="ft">%s</footer>' % "".join("<p%s>%s</p>" % (' class="%s"' % cls if cls else "", inner) for cls, inner in [*lines, ("ft__n", html.escape(NOTICE, quote=False))])


def foot(section, build):
    """What a page was worked out for, what it does with the visitor's, whose its facts are, and whose the game is."""
    alpha = ".".join(build["version"].split(".")[:2])
    return feet([("ft__b", html.escape("Worked out for Alpha %s, build %s (%s). If your launcher shows a newer build, %s." % (alpha, build["version"], build["change"], section.old)))]
                + [("", html.escape(note)) for note in section.notes]
                + [("", "This page sends nothing. What it keeps stays on your device.")]
                + [("ft__l", html.escape(what) + ": " + link(whose, where)) for what, whose, where in section.credits]
                + [("ft__l", link("The source of this page", REPO))])


def sprite_of(index, icons):
    out = []
    for name in sorted({*ICONS, *icons}):
        if name in DRAWN:
            out.append('<symbol id="i-%s" viewBox="0 0 24 24">%s</symbol>' % (name, DRAWN[name]))
            continue
        m = re.search(r'<symbol id="i-%s".*?</symbol>' % re.escape(name), index, re.S)
        if not m:
            raise Refused("dashboard/web/index.html: no icon %s in the sprite" % name)
        out.append(m[0])
    return '<svg class="sprite" width="0" height="0" aria-hidden="true">%s</svg>' % "".join(out)


def policy(style, script=None):
    """What the page may do: run its own script, wear its own style, draw pictures it holds. Nothing to load, nobody to ask. A
    page with a script may also have, from its own site, the worker, the manifest and the icon (the browser asks for those)."""
    sha = lambda s: "'sha256-%s'" % base64.b64encode(hashlib.sha256(s.encode("utf-8")).digest()).decode("ascii")
    own = "script-src %s; style-src %s; img-src 'self' data:; worker-src 'self'; manifest-src 'self'" % (sha(script), sha(style)) if script else "style-src %s; img-src data:" % sha(style)
    return "default-src 'none'; %s; base-uri 'none'; form-action 'none'" % own


def as_json(data):
    """For a <script type="application/json">: no `<`, so no text in it can end the element."""
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")


def all_parts():
    return {p for s in SECTIONS.values() for p in s.parts}


def cuts(parts):
    """(app.js as text, its pieces of `parts`, the style sheet's)"""
    known = all_parts() | set(parts)
    app, sheet = (read(WEB / n) for n in ("app.js", "style.css"))
    return (app, *parts_of([cut("dashboard/web/app.js", app, known), cut("dashboard/web/style.css", sheet, known)], parts))


def held(text, ends, what):
    """`text`, when nothing in it ends the element it stands in."""
    bad = re.findall(ends, text, re.I)
    if bad:
        raise Refused("the page's %s may not hold %s" % (what, ", ".join(bad)))
    return text


def style_of(css, last):
    return held("\n" + "".join([closed(p).text for p in css] + [colors()] + [closed(p).text for p in last]), r"</style", "style")


def icon_of(index):
    m = re.search(r'<link rel="icon"[^>]*href="data:[^>]*>', index)
    return m[0] if m else ""


def render(section, extra=""):
    """The page of a section, as text. `extra`: one more piece of script at the end (the tests')."""
    app, js, css = cuts(section.parts)
    index = read(WEB / "index.html")

    def own(name):
        if not (ALONE / name).is_file():
            raise Refused("dashboard/web/alone/%s: there is no such file, and tools/alone/%s.py needs it" % (name, section.key))
        return Piece("", "dashboard/web/alone/" + name, 1, read(ALONE / name))
    pieces = [own("host.js"), *js, own(section.key + ".js"), Piece("", "extra", 1, extra)]
    words_of(pieces)
    script = held(script_of(pieces, Script(app, whole(app)).top()), r"</script|<!--", "script")
    style = style_of(css, [own("alone.css")] + ([own(section.key + ".css")] if (ALONE / (section.key + ".css")).is_file() else []))
    data = data_of(section)
    return string.Template(read(ALONE / "page.html")).substitute(
        policy=policy(style, script), title=html.escape(section.title), description=html.escape(section.description), name=section.key,
        head=html.escape(section.name), others=html.escape(", ".join(s.name for k, s in SECTIONS.items() if k != section.key)), pages=" ".join(SECTIONS),
        icon=icon_of(index), style=style, sprite=sprite_of(index, section.icons), foot=foot(section, data["build"]), data=as_json(data), script=script)


# ---------------------------------------------------------------- beside the pages

def front(sections):
    """The front page, as text: a link to every page there is, with what it answers. It has no script."""
    style = style_of(cuts(("kit",))[2], [Piece("", "dashboard/web/alone/alone.css", 1, read(ALONE / "alone.css"))])
    entry = lambda s: '<li><a class="fr__a frame" href="%s/index.html"><span class="fr__n">%s</span><span>%s</span></a></li>' % (s.key, html.escape(s.name), html.escape(s.line))
    return string.Template(read(ALONE / "front.html")).substitute(
        policy=policy(style), icon=icon_of(read(WEB / "index.html")), style=style, entries="\n".join(entry(s) for s in sections),
        description=html.escape("Pages for players of Star Citizen: %s." % ", ".join(s.name.lower() for s in sections)),
        foot=feet([("", "These pages send nothing. What they keep stays on your device."), ("ft__l", link("The source of these pages", REPO))]))


def manifest(section):
    """What a phone or a browser reads when the page is put on a home screen. It has no `id`: a browser takes the page's own
    address then, while an id of "./" is the root of the whole host, the same for all of them (measured in Edge)."""
    dark = ground()
    return json.dumps({
        "name": section.name + " \u00b7 Star Citizen", "short_name": section.name, "description": section.description, "lang": "en-US",
        "start_url": "./", "scope": "./", "display": "standalone", "background_color": dark, "theme_color": dark,
        "icons": [{"src": "../icon-%d.png" % n, "sizes": "%dx%d" % (n, n), "type": "image/png", "purpose": "any maskable"} for n in (192, 512)],
    }, ensure_ascii=False, indent=1) + "\n"


def worker(made):
    """docs/sw.js. `made`: {a page's address beside it: its bytes}. The hash in it is of them all together."""
    path = "dashboard/web/alone/sw.js"
    piece = Piece("", path, 1, read(ALONE / "sw.js"))
    words_of([piece])
    Script(piece.text, lambda at: "%s:%d" % (path, piece.text.count("\n", 0, at) + 1))      # it closes
    sha = hashlib.sha256()
    for name, data in made.items():
        sha.update(b"%s %d\n" % (name.encode("ascii"), len(data)) + data)
    text = piece.text
    for mark, value in (('"$hash"', json.dumps(sha.hexdigest())), ("$pages", json.dumps(list(made)))):
        if text.count(mark) != 1:
            raise Refused("%s: %s stands in it %d times, not once" % (path, mark, text.count(mark)))
        text = text.replace(mark, value)
    return text


def _scdash():
    if str(ROOT / "dashboard") not in sys.path:
        sys.path.insert(0, str(ROOT / "dashboard"))


def colors():
    """The default base color's tokens, light and dark: the page follows the visitor's system."""
    _scdash()
    from scdash import theme
    return theme.sheet(*(theme.derive(theme.DEFAULT_BASE, look)["tokens"] for look in (theme.DARK, theme.LIGHT)), "system")[1]


def ground():
    """The dark look's own ground: an installed page's window until the page stands, and the icons'."""
    _scdash()
    from scdash import theme
    return theme.derive(theme.DEFAULT_BASE, theme.DARK)["tokens"]["--c-bg"]


# ---------------------------------------------------------------- the sections

def section_of(path):
    """The section of one file of tools/alone/, its fields looked at."""
    says = "tools/alone/%s: " % path.name
    if not re.fullmatch(r"[a-z][a-z-]*", path.stem):
        raise Refused(says + "a section's name is its address: small letters and hyphens, a letter first")
    spec = importlib.util.spec_from_file_location("alone_" + path.stem.replace("-", "_"), path)
    mod = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(mod)
    except Exception as e:
        raise Refused("%sit cannot be read: %s: %s" % (says, type(e).__name__, e))
    bad = ["%s%s %s" % (says, f, "is missing: " + what if not hasattr(mod, f) else "is not " + what)
           for f, (good, what) in FIELDS.items() if not hasattr(mod, f) or not good(getattr(mod, f))]
    if bad:
        raise Refused("\n".join(bad))
    return Section(path.stem, *(getattr(mod, f) for f in FIELDS))


def sections(folder=HERE):
    """{name: its section} of every file of `folder`, in the order the front page names them."""
    out = sorted((section_of(p) for p in sorted(folder.glob("*.py"))), key=lambda s: s.order)
    for a, b in zip(out, out[1:]):
        if a.order == b.order:
            raise Refused("tools/alone/%s.py and %s.py: both have the ORDER %d" % (a.key, b.key, a.order))
    return {s.key: s for s in out}


@functools.lru_cache(maxsize=1)
def sources():
    """(the dashboard's reference tables, its names of places), read once for all pages. The tracked files alone: the prices
    and the pay stand at a path with no file, the fleet is the table's own."""
    _scdash()
    from scdash import refdata
    from scdash.names import LocationNames
    ref = refdata.RefData(prices=ROOT / "docs" / "none" / "prices.json", fleet=refdata.OWN_FLEET)
    return ref, LocationNames.load(ref.folder / "locations.json")


def data_of(section):
    """What the page shows, of the shape every page's data has."""
    says = "tools/alone/%s.py: " % section.key
    try:
        data = section.data(*sources())
    except ValueError as e:
        raise Refused(says + str(e))
    build = data.get("build") if isinstance(data, dict) and data.get("schema") == 1 else None
    if not isinstance(build, dict) or set(build) != {"version", "change"} or not all(_text(v) for v in build.values()):
        raise Refused(says + 'its data is a dict with "schema": 1 and "build": {"version": ..., "change": ...}')
    return data


try:
    SECTIONS, BROKEN = sections(), None                     # name -> Section, of every file in tools/alone/
except Refused as fault:
    SECTIONS, BROKEN = {}, fault                            # said when a page is to be made, not at an import


# ---------------------------------------------------------------- the commands

def pages():
    """{the file: its bytes} of every page and of what stands beside them, made and checked before any is written."""
    if BROKEN:
        raise BROKEN
    made = {"./": front(SECTIONS.values()), **{name + "/": render(s) for name, s in SECTIONS.items()}}
    made = {address: page.encode("utf-8") for address, page in made.items()}
    return {**{DOCS / address / "index.html": page for address, page in made.items()},
            **{DOCS / name / "manifest.webmanifest": manifest(s).encode("utf-8") for name, s in SECTIONS.items()},
            DOCS / "sw.js": worker(made).encode("utf-8"),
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

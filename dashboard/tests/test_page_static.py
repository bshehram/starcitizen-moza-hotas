"""The page's three files read as text (no browser): the rules that keep it inside its content
policy and its type floor, proven from the source.

- Every view the service can send (plan.VIEWS and the reference) has a renderer in app.js, and
  each is the function named for its view (v<Name>), with a body of its own.
- No inline script, no inline style attribute, no event-handler attribute, no style set as a
  string from script (nor through setAttributeNS or an attribute name in a variable), no web font.
- Nothing from another origin: no address with a scheme, a `//host`, an IP address or localhost
  in any of the three files; `location` is only reloaded; fetches and streams take literal paths.
- Text is never parsed as markup: app.js has no innerHTML, outerHTML, insertAdjacentHTML,
  setHTMLUnsafe, document.write, eval, Function constructor, DOMParser or createContextualFragment,
  no string that spells part of one, and no property key joined from strings.
- No type under 18 px: every font size in style.css (whatever the property's case), literal or
  through a custom property, resolves to 18 px or more, and every type token is 18 px or more
  wherever it is set; no zoom under 1, no font-size-adjust, no scale() under 1 on anything but an
  icon, and no size set from script without the floor.

- The base color (design/theme/THEME.md): the stylesheet's 13 derived colors are the module's for
  0,0,255, every fixed one keeps its value, no color is written outside the `:root` block (the
  shadows included: `--c-shadow`), the stylesheet never sets `--theme-rev`, app.js holds no token
  name, sets an `href` only for an icon or the theme sheet with a checked revision, and builds the
  diagram's mask address from `p.image` alone.
- The light look (design/settings/SETTINGS.md, stage S1): red, amber and green, the shadow and the
  scrim are light-dark() pairs whose halves are the module's (the dark halves unchanged), the
  :root block falls back to the dark scheme, one rule makes the signal surfaces dark and a second
  says their text color again, every fixed fill is used only inside a signal surface, and a changed
  number on the rig diagram has its ring.

test_page_browser.py measures the same floor in the browser, in every view."""
import re
import unittest

import scdash_testlib as lib
from scdash import plan as P

WEB = lib.DASHBOARD / "web"
FLOOR_PX = 18
SVG_NS = "http://www.w3.org/2000/svg"


def read(name):
    return (WEB / name).read_text(encoding="utf-8")


def strip_css_comments(css):
    return re.sub(r"/\*.*?\*/", "", css, flags=re.S)


def strip_js_comments(js):
    out, i, n = [], 0, len(js)
    quote = None
    while i < n:
        c = js[i]
        if quote:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(js[i + 1])
                i += 2
                continue
            if c == quote:
                quote = None
            i += 1
            continue
        if c in "\"'`":
            quote = c
            out.append(c)
            i += 1
            continue
        if js.startswith("//", i):
            j = js.find("\n", i)
            i = n if j < 0 else j
            continue
        if js.startswith("/*", i):
            j = js.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        out.append(c)
        i += 1
    return "".join(out)


def string_literals(js):
    """The contents of every string literal in comment-free JavaScript (quotes and backticks)."""
    out, i, n = [], 0, len(js)
    while i < n:
        c = js[i]
        if c in "\"'`":
            j, buf = i + 1, []
            while j < n and js[j] != c:
                if js[j] == "\\" and j + 1 < n:
                    buf.append(js[j:j + 2])
                    j += 2
                    continue
                buf.append(js[j])
                j += 1
            out.append("".join(buf))
            i = j + 1
            continue
        i += 1
    return out


def renderer_names(js):
    m = re.search(r"const RENDERERS = \{(.*?)\};", js, re.S)
    if not m:
        return set()
    return set(re.findall(r"([a-z]+)\s*:", m.group(1)))


def css_tokens(css):
    """Every custom property set anywhere: name -> [values]."""
    out = {}
    for name, value in re.findall(r"(--[\w-]+)\s*:\s*([^;}]+)", css):
        out.setdefault(name, []).append(value.strip())
    return out


def px_of(value, tokens, seen=()):
    """The pixel sizes a font size can take: a list, empty when it cannot be resolved."""
    value = value.strip()
    m = re.fullmatch(r"(\d+(?:\.\d+)?)px", value)
    if m:
        return [float(m.group(1))]
    m = re.fullmatch(r"var\((--[\w-]+)\)", value)
    if m and m.group(1) not in seen:
        out = []
        for v in tokens.get(m.group(1), []):
            out += px_of(v, tokens, seen + (m.group(1),))
        return out
    return []


def font_sizes(css):
    """(selector, size text) for every font size declared, from `font-size:` and from the size
    part of a `font:` shorthand (the value before a `/line-height`, or the one before the family)."""
    out = []
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        for prop, value in re.findall(r"(?<![\w-])(font-size|font)\s*:\s*([^;]+)", body, re.I):   # CSS names ignore case
            prop = prop.lower()
            value = re.sub(r"(?i)!\s*important", "", value).strip()
            if prop == "font-size":
                out.append((sel.strip(), value))
                continue
            if value in ("inherit", "initial", "unset"):
                continue
            m = re.search(r"(var\(--[\w-]+\)|\d+(?:\.\d+)?(?:px|em|rem|%|pt|vw|vh))\s*(?:/|\s+var\(--f-)", value)
            out.append((sel.strip(), m.group(1) if m else value))
    return out


class ViewRenderers(unittest.TestCase):
    def test_every_view_the_service_can_send_has_a_renderer(self):
        names = set(P.VIEWS) | {P.REFERENCE}
        have = renderer_names(read("app.js"))
        self.assertTrue(have, "no RENDERERS table found in app.js")
        self.assertEqual(sorted(names - have), [], "views with no renderer")
        self.assertEqual(sorted(have - names), [], "renderers for views the service does not send")

    def test_each_view_is_drawn_by_its_own_renderer(self):
        """`selling: vIdle` or `refinery: (m) => frameOnly("refinery")` keep the table complete and
        draw the wrong thing (page review). Each name maps to v<Name>, which exists, takes its model
        and is more than the empty frame."""
        js = strip_js_comments(read("app.js"))
        block = re.search(r"const RENDERERS = \{(.*?)\};", js, re.S).group(1)
        pairs = re.findall(r"([a-z]+)\s*:\s*([^,}]+)", block)
        self.assertEqual(sorted(n for n, _ in pairs), sorted(set(P.VIEWS) | {P.REFERENCE}))
        for name, fn in pairs:
            want = "v" + name[0].upper() + name[1:]
            self.assertEqual(fn.strip(), want, "%s is drawn by %s" % (name, fn.strip()))
            m = re.search(r"function %s\((\w*)[^)]*\)\s*\{(.*?)\n  \}" % want, js, re.S)
            self.assertIsNotNone(m, "no function %s" % want)
            body = m.group(2)
            self.assertTrue(m.group(1), "%s does not take its model" % want)
            self.assertNotRegex(body.strip(), r"^return frameOnly\(", "%s is only the empty frame" % want)
            self.assertGreater(len(body), 120, "%s is hollow" % want)


class ContentPolicy(unittest.TestCase):
    def test_no_inline_script_style_or_handler_in_the_markup(self):
        html = read("index.html")
        for m in re.finditer(r"<script\b([^>]*)>(.*?)</script>", html, re.S | re.I):
            self.assertIn("src=", m.group(1), "an inline script")
            self.assertEqual(m.group(2).strip(), "", "a script with a body")
        self.assertIsNone(re.search(r"\sstyle\s*=", html, re.I), "an inline style attribute")
        self.assertIsNone(re.search(r"<style\b", html, re.I), "a style element")
        self.assertIsNone(re.search(r"\son[a-z]+\s*=", html, re.I), "an event-handler attribute")
        self.assertIsNone(re.search(r"javascript:", html, re.I), "a javascript: address")

    def test_no_style_set_as_a_string_from_script(self):
        js = strip_js_comments(read("app.js"))
        self.assertIsNone(re.search(r"setAttribute\(\s*['\"]style['\"]", js), "a style attribute set from script")
        self.assertIsNone(re.search(r"\.cssText\b", js), "cssText")
        self.assertIsNone(re.search(r"setAttribute\(\s*['\"]on", js), "an event-handler attribute set from script")

    def test_nothing_from_another_origin(self):
        for name in ("index.html", "app.js", "style.css"):
            text = read(name)
            text = strip_css_comments(text) if name.endswith(".css") else text
            text = strip_js_comments(text) if name.endswith(".js") else text
            urls = [u for u in re.findall(r"(?:https?:)?//[\w.-]+\.[a-z]{2,}[^\s'\")]*", text, re.I) if u != SVG_NS]
            self.assertEqual(urls, [], "%s names another origin" % name)
        css = strip_css_comments(read("style.css"))
        self.assertIsNone(re.search(r"@import|@font-face", css), "an import or a web font")
        for u in re.findall(r"url\(\s*([^)]*)\)", css):
            self.assertTrue(u.strip("'\" ").startswith("data:"), "a stylesheet url(): %s" % u)
        html = read("index.html")
        for attr in re.findall(r"\s(?:src|href)\s*=\s*\"([^\"]*)\"", html):
            self.assertTrue(attr.startswith("/") and not attr.startswith("//") or attr.startswith("#") or attr.startswith("data:"),
                            "index.html loads %r" % attr)

    def test_text_is_never_parsed_as_markup(self):
        js = strip_js_comments(read("app.js"))
        for bad in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write", "eval(", "new Function",
                    "Function(", "DOMParser", "createContextualFragment", "srcdoc", "setHTMLUnsafe", "setHTML(",
                    "parseHTMLUnsafe", "parseHTML(", "insertAdjacentElement", "execCommand"):
            self.assertNotIn(bad, js, "app.js uses %s" % bad)

    def test_no_markup_writer_spelled_another_way(self):
        """The names above can be put together at run time: `el["inner" + "HTML"]`. No string in
        app.js holds any part of "HTML" (the page never needs one), and no property is reached
        through a key built by joining strings (page review: three such mutations went unseen)."""
        js = strip_js_comments(read("app.js"))
        for lit in string_literals(js):
            self.assertNotRegex(lit, r"(?i)html|innerh|outerh|adjacent", "a string that names markup: %r" % lit)
        self.assertIsNone(re.search(r"\[\s*([\"'`])[^\"'`\]]*\1\s*\+", js), "a property key joined from strings")

    def test_no_style_attribute_by_any_name(self):
        """`setAttribute` and `setAttributeNS` take only a literal name, and never `style` or an
        event handler: a name in a variable (`"sty" + "le"`) or the NS form got past the test above."""
        js = strip_js_comments(read("app.js"))
        for m in re.finditer(r"\.setAttribute\(\s*([^,]*),", js):
            arg = m.group(1).strip()
            self.assertRegex(arg, r"^([\"'])[\w-]+\1$", "setAttribute with a name that is not a literal: %s" % arg)
            self.assertNotRegex(arg.lower(), r"^[\"'](style|on\w*|srcdoc)[\"']$", "setAttribute(%s)" % arg)
        self.assertNotIn("setAttributeNS", js, "setAttributeNS (the namespaced form of setAttribute)")
        self.assertNotIn("setAttributeNode", js)
        self.assertNotIn("attributes[", js)

    def test_the_page_never_leaves_its_origin(self):
        """No address with a scheme or a host in it at all (an IP address, `localhost:2942` and a
        bare `//host` included; the SVG namespace is a name, not a load), and nothing that sends
        the page somewhere else: `location` is only ever reloaded."""
        for name in ("index.html", "app.js", "style.css"):
            text = read(name)
            text = strip_css_comments(text) if name.endswith(".css") else text
            text = strip_js_comments(text) if name.endswith(".js") else text
            text = text.replace(SVG_NS, "")
            self.assertIsNone(re.search(r"(?i)\b[a-z][a-z0-9+.-]*://", text), "%s holds an address with a scheme" % name)
            self.assertIsNone(re.search(r"(?i)[\"'(=]\s*//[\w\[]", text), "%s holds a //host address" % name)
            self.assertIsNone(re.search(r"(?i)\b(localhost|127\.0\.0\.1|\d{1,3}(\.\d{1,3}){3})(:\d+)?\b", text),
                              "%s names a host" % name)
        js = strip_js_comments(read("app.js"))
        for m in re.finditer(r"\blocation\b\s*(\.\s*\w+|\[|=)", js):
            self.assertEqual(re.sub(r"\s", "", m.group(1)), ".reload", "location%s: only a reload is allowed" % m.group(1))
        for bad in ("window.open", ".href =", ".href=", "navigate(", "sendBeacon", "WebSocket", "new Worker",
                    "importScripts", "import("):
            self.assertNotIn(bad, js, "app.js: %s" % bad)

    def test_fetches_and_streams_name_the_page_s_own_paths(self):
        """Every fetch, EventSource and image source is a literal path from the root, a path
        passed in by a caller, or a rig image name checked against RIG_IMAGE."""
        js = strip_js_comments(read("app.js"))
        for m in re.finditer(r"\b(fetch|EventSource)\(\s*([^,)]*)", js):
            arg = m.group(2).strip()
            self.assertTrue(re.fullmatch(r"([\"'])/[\w/.-]*\1", arg) or arg in ("path",),
                            "%s(%s): not a literal path of this origin" % (m.group(1), arg))
        for m in re.finditer(r"\.src\s*=\s*([^;\n]*)", js):
            self.assertEqual(m.group(1).strip(), '"/rig/" + p.image', "an image source other than a rig diagram: %s" % m.group(1))
        self.assertIn("RIG_IMAGE.test(", js, "the rig's image names are checked before they are used")


class TypeFloor(unittest.TestCase):
    def setUp(self):
        self.css = strip_css_comments(read("style.css"))
        self.tokens = css_tokens(self.css)

    def test_every_type_token_is_18_px_or_more_wherever_it_is_set(self):
        small = []
        for name, values in self.tokens.items():
            if not (name.startswith("--t-") or name in ("--fig", "--hero")):
                continue
            for v in values:
                sizes = px_of(v, self.tokens)
                if not sizes:
                    small.append("%s: %s (not a size this test can read)" % (name, v))
                small += ["%s: %s" % (name, v) for s in sizes if s < FLOOR_PX]
        self.assertEqual(small, [])

    def test_every_font_size_resolves_to_18_px_or_more(self):
        bad = []
        for sel, value in font_sizes(self.css):
            sizes = px_of(value, self.tokens)
            if not sizes:
                bad.append("%s: %s (not a size this test can read)" % (sel, value))
            bad += ["%s: %s = %gpx" % (sel, value, s) for s in sizes if s < FLOOR_PX]
        self.assertEqual(bad, [])

    def test_nothing_makes_type_smaller_than_its_size(self):
        """A size can be undercut without a font size (page review): `zoom` under 1, a
        `transform: scale()` under 1, `font-size-adjust`. Only the 4K step zooms (by 1.5), and only
        the travel legs' diamond (an icon, no text) is scaled down."""
        for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", self.css):
            for v in re.findall(r"(?i)(?<![\w-])zoom\s*:\s*([^;]+)", body):
                self.assertRegex(v.strip(), r"^(1(\.\d+)?|[2-9](\.\d+)?|normal)$", "%s: zoom %s" % (sel.strip(), v))
            self.assertIsNone(re.search(r"(?i)font-size-adjust", body), "%s: font-size-adjust" % sel.strip())
            for v in re.findall(r"(?i)\bscale[xyz3d]*\(\s*([^),]+)", body) + re.findall(r"(?i)(?<![\w-])scale\s*:\s*([\d.]+)", body):
                if float(re.sub(r"[^\d.]", "", v) or 1) < 1:
                    self.assertEqual(sel.strip(), ".leg__dot", "%s scales down by %s" % (sel.strip(), v))
        js = strip_js_comments(read("app.js"))
        for bad in (r"\.style\.(zoom|transform|scale|fontSizeAdjust|font|fontStretch)\b\s*=",
                    r"\.style\[", r"setProperty\(\s*[\"'](font|zoom|transform|scale)", r"\.style\s*=", r"\.cssText"):
            self.assertIsNone(re.search(bad, js), "app.js sets a size another way: %s" % bad)
        for m in re.finditer(r"\.style\.fontSize\s*=\s*([^;\n]+)", js):
            v = m.group(1).strip()
            self.assertTrue(v == '""' or v.startswith("Math.max(18,"), "a font size set from script without the floor: %s" % v)

    def test_the_parser_sees_the_sizes(self):
        sizes = font_sizes(self.css)
        self.assertGreater(len(sizes), 100)        # the stylesheet sets many; a parser that sees none proves nothing
        self.assertIn(("body", "var(--t-m)"), sizes)


# ---------------------------------------------------------------- the base color (design/theme/THEME.md)

DERIVED = ("--c-bg", "--c-pane", "--c-pane-2", "--c-term", "--c-line", "--c-line-2", "--c-br", "--c-text",
           "--c-term-text", "--c-text-2", "--c-text-3", "--c-accent", "--c-accent-dim")
# "What the base does not move", --c-shadow (the two shadows) and --c-scrim (the settings design):
# the dark look's value, which for a pair is its dark half. Do not change a dark half.
FIXED = {"--c-ok": "#4FDB8F", "--c-warn": "#FFB23E", "--c-bad": "#FF8578",
         "--c-warn-tint": "#241B0B", "--c-bad-tint": "#241010", "--c-bad-hatch": "#2E1212",
         "--c-bad-hatch-2": "#1A0B0B", "--c-fail-feed": "#160909", "--c-fail-pane": "#120707",
         "--c-fail-line": "#3A1A18", "--c-on-bad": "#1A0505", "--c-claude": "#D97757",
         "--c-shadow": "rgba(0, 0, 0, .55)", "--c-scrim": "rgba(0, 0, 0, .52)"}
# The fixed tokens that are light-dark() pairs (design/settings/SETTINGS.md, "Appearance"), and
# their light halves: the status inks (theme.LIGHT.status, the user's 4.6:1 pick), the shadow and
# the scrim. Every other fixed token has one value: it is used only on a signal surface.
LIGHT_HALVES = {"--c-ok": "#007845", "--c-warn": "#905E00", "--c-bad": "#D30013",
                "--c-shadow": "rgba(24, 32, 48, .22)", "--c-scrim": "rgba(36, 44, 60, .34)"}
# The fills used only on a signal surface (they are dark in both looks).
FIXED_FILL = re.compile(r"var\(\s*--c-(?:warn-tint|bad-tint|bad-hatch(?:-2)?|fail-[\w-]+|on-bad)\s*[,)]")
# What the signal-surface rule must name (SETTINGS.md, "Signal surfaces keep the dark look").
SURFACES = (".alert", ".toast", ".si--bad", ".app.is-fail .view", ".app.is-fail .feed")


def halves(value):
    """(light, dark) of a `light-dark(<light>, <dark>)` value, split at its top-level comma;
    (None, value) for any other value."""
    value = value.strip()
    m = re.fullmatch(r"light-dark\((.*)\)", value, re.S)
    if not m:
        return None, value
    inner, depth = m.group(1), 0
    for i, c in enumerate(inner):
        depth += c == "("
        depth -= c == ")"
        if c == "," and depth == 0:
            return inner[:i].strip(), inner[i + 1:].strip()
    raise ValueError(value)


def rules(css):
    """(selectors, body) for every rule of a comment-free stylesheet, an @media's inner rules
    included; selectors as a list, each with its white space folded."""
    return [([" ".join(s.split()) for s in sel.split(",")], body)
            for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css) if not sel.strip().startswith("@")]


def ancestry(selector):
    """The compound parts of a selector that are the element it selects or one of its ancestors,
    outermost first, each the set of its classes: `:where(X)` unwrapped (it adds no specificity,
    and what it scopes still counts), `:not(...)` dropped (a class under it is one the element
    does not have). A part followed by `+` or `~` is a sibling, not an ancestor, and is left out;
    the parts before it still are ancestors (siblings share a parent): `.alert .x + .y` is inside
    `.alert`, `.alert + .y` is not (the review T049's F2: a split at `+` and `~` as at a space took
    the sibling for an ancestor)."""
    sel = re.sub(r":not\([^()]*\)", "", selector)
    sel = re.sub(r":where\(([^()]*)\)", r"\1", sel)
    toks = re.split(r"\s*([>+~])\s*|\s+", sel.strip())
    parts, joins = toks[0::2], [j or " " for j in toks[1::2]] + [""]
    return [set(re.findall(r"\.([\w-]+)", c)) for c, j in zip(parts, joins) if c and j not in ("+", "~")]


def within(selector, surface):
    """Does `selector` name `surface` as itself or as an ancestor part (each of the surface's
    compounds found, in order, among the selector's own line of ancestors)?"""
    want, i = ancestry(surface), 0
    for comp in ancestry(selector):
        if i < len(want) and want[i] <= comp:
            i += 1
    return i == len(want)


def surface_rules(css):
    """(the selectors of the rule that sets `color-scheme: dark`, those of the rule that says the
    text color again) of a comment-free stylesheet without its :root block."""
    first = [sels for sels, body in rules(css) if re.search(r"(?<![\w-])color-scheme\s*:", body)]
    second = [sels for sels, body in rules(css)
              if re.fullmatch(r"\s*color\s*:\s*var\(--c-text\)\s*;?\s*", body)
              and first and set(sels) <= set(first[0])]
    return first, second


# A `color` value that is not a color of the rule's own: it takes the inherited, already resolved
# color (or the initial one), which is the fault the second rule exists for (the review T049's F5).
NOT_OWN_COLOR = re.compile(r"(?:inherit|unset|initial|revert|revert-layer|currentcolor)(?:\s*!\s*important)?", re.I)


def without_own_color(css, surfaces, second):
    """The surfaces that set no color of their own (no rule but the second one has that selector
    in its list and declares `color:` with a value that is not `NOT_OWN_COLOR`) and are missing
    from the second rule, and those that a rule gives a `NOT_OWN_COLOR` value, in the second rule
    or not: placed after it, such a rule undoes it (T050's mutation run: the review's own case,
    `.app.is-fail .view { color: inherit; }` after the second rule, passed a check of the first
    kind alone)."""
    own, undone = set(), set()
    for sels, body in rules(css):
        values = [m.group(1) for m in (re.fullmatch(r"\s*color\s*:\s*(.*?)\s*", d, re.S) for d in body.split(";")) if m]
        if any(not NOT_OWN_COLOR.fullmatch(v) for v in values) and sels != list(second):
            own |= set(sels)
        if any(NOT_OWN_COLOR.fullmatch(v) for v in values):
            undone |= set(sels)
    return [s for s in surfaces if (s not in own and s not in second) or s in undone]


def fills_outside(css, surfaces):
    """Every (selector, declaration) that uses a fixed fill and does not name a signal surface as
    itself or as an ancestor part."""
    out = []
    for sels, body in rules(css):
        for decl in body.split(";"):
            if FIXED_FILL.search(decl):
                out += [(s, decl.strip()) for s in sels if not any(within(s, f) for f in surfaces)]
    return out
# A color written out: hex, a color function, or a named color. `transparent` and `currentColor`
# are not colors a look picks, and the mask's fallback needs `transparent`.
COLOR_NAMES = ("black|white|red|green|blue|yellow|orange|gray|grey|silver|navy|teal|aqua|cyan|magenta|fuchsia|"
               "purple|maroon|olive|lime|pink|brown|gold|indigo|violet|coral|salmon|crimson|tomato|khaki|beige|"
               "ivory|lavender|orchid|plum|tan|turquoise|wheat|snow|linen|azure")
COLOR_LITERAL = re.compile(r"#[0-9a-fA-F]{3,8}\b|\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color|color-mix|light-dark)\s*\("
                           r"|(?<![\w-])(?:%s)(?![\w-])" % COLOR_NAMES, re.I)


def root_split(css):
    """(the custom properties of the first `:root` block: name -> value, the stylesheet without that block)."""
    css = strip_css_comments(css)
    m = re.search(r"(?m)^:root\s*\{([^}]*)\}", css)
    if not m:
        return {}, css
    props = {k: v.strip() for k, v in re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", m.group(1))}
    return props, css[:m.start()] + css[m.end():]


def declarations(css):
    """Every declaration's value outside the selectors: (property, value)."""
    out = []
    for body in re.findall(r"\{([^{}]*)\}", css):
        out += [(p.strip(), v.strip()) for p, v in re.findall(r"([\w-]+)\s*:\s*([^;]+)", body)]
    return out


def token_uses(css, token):
    """Where a token is used: {(selector, property)} for every rule (inside an @media too) whose
    declaration's value holds var(<token>); a selector list counts once per selector."""
    out = set()
    use = re.compile(r"var\(\s*%s\s*[,)]" % re.escape(token))
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", strip_css_comments(css)):
        for p, v in re.findall(r"([\w-]+)\s*:\s*([^;]+)", body):
            if use.search(v):
                out |= {(" ".join(s.split()), p.strip()) for s in sel.split(",")}
    return out


# Which rule takes each token the base color added or named (THEME.md, "What changes, file by
# file": style.css (1) and (2)). A token swapped for another in one of these rules is a color
# that no longer follows the design, and nothing else would notice: the value is still a token.
TOKEN_USES = {
    "--c-term": {(".term", "--fill")},
    "--c-term-text": {(".term", "color")},
    # the failed preflight's fills are scoped to their signal surface (stage S1 of the settings design)
    "--c-bad-hatch-2": {(":where(.alert).alert--bad", "--fill"), (".app.is-fail .view", "background")},
    "--c-fail-feed": {(".app.is-fail .feed", "background")},
    "--c-fail-pane": {(":where(.app.is-fail .view) .fail__head--fail", "background"),
                      (":where(.app.is-fail .view) .devs--fail", "--fill")},
    "--c-fail-line": {(":where(.app.is-fail .view) .devs--fail .dev + .dev", "border-top-color")},
    "--c-on-bad": {(":where(.app.is-fail .view) .do", "color")},
}


class BaseColor(unittest.TestCase):
    """The base color's rules for the three files: the stylesheet's derived tokens are the module's
    for 0,0,255, its fixed ones keep their values, no color is written outside its `:root` block,
    the page holds no token name and adds a stylesheet link only to /theme.css with a checked
    revision, and the diagram's address is checked."""

    @classmethod
    def setUpClass(cls):
        import sys
        sys.path.insert(0, str(lib.DASHBOARD))
        from scdash import theme
        cls.theme = theme
        cls.css = read("style.css")
        cls.root, cls.rest = root_split(cls.css)
        cls.js = strip_js_comments(read("app.js"))

    def test_the_derived_tokens_are_the_module_s_for_the_default_base(self):
        want = self.theme.derive((0, 0, 255))["tokens"]
        self.assertEqual(tuple(want), DERIVED)
        self.assertEqual({k: self.root.get(k, "").upper() for k in DERIVED}, want)

    def test_every_fixed_token_is_in_the_root_block_with_its_value(self):
        """The dark look's value of each, which for a pair is its dark half; the light halves of
        the five pairs; and no other fixed token is a pair."""
        for name, value in FIXED.items():
            light, dark = halves(self.root.get(name, ""))
            self.assertEqual(dark.lower(), value.lower(), name)
            self.assertEqual((light or "").lower(), LIGHT_HALVES.get(name, "").lower(), name)
        self.assertEqual({k for k in self.root if k.startswith("--c-")}, set(DERIVED) | set(FIXED),
                         "every color token is a derived one or a fixed one")
        self.assertEqual(halves("light-dark(rgba(1, 2, 3, .5), #FFF)"), ("rgba(1, 2, 3, .5)", "#FFF"))
        self.assertEqual(halves("#4FDB8F"), (None, "#4FDB8F"))

    def test_the_status_tokens_are_pairs_of_the_module_s_colors(self):
        """--c-ok, --c-warn, --c-bad: the dark halves are theme.DARK's status, the light halves
        theme.LIGHT's (SETTINGS.md, S1's static tests)."""
        for key, token in (("ok", "--c-ok"), ("warn", "--c-warn"), ("bad", "--c-bad")):
            light, dark = halves(self.root[token])
            self.assertEqual(dark.upper(), self.theme.DARK.status[key], token)
            self.assertEqual(light.upper(), self.theme.LIGHT.status[key], token)

    def test_the_root_block_sets_the_dark_scheme_as_the_fallback(self):
        """The derived tokens here are the dark look's alone, so the page they color when
        /theme.css did not load is the dark one, its native parts included."""
        m = re.search(r"(?m)^:root\s*\{([^}]*)\}", strip_css_comments(self.css))
        self.assertRegex(m.group(1), r"(?<![\w-])color-scheme\s*:\s*dark\s*;")
        for k in DERIVED:
            self.assertEqual(halves(self.root[k])[0], None, "%s: the light look comes from /theme.css alone" % k)

    def test_the_signal_surface_rules(self):
        """One rule gives the signal surfaces `color-scheme: dark`; it names the five and nothing
        else, in this order (the review T049's F1: a page part added to it passed; stage S3 extends
        the list on purpose, here and in the stylesheet); every one of them that does not set a
        color of its own says the text color again in the second rule (`color` is inherited
        already resolved; `color: inherit` and the like are no color of its own, F5). Checked
        first on stylesheets that break it."""
        bad = ".a, .b { color-scheme: dark; } .a, .b { color: var(--c-text); } .b { padding: 0; }"
        first, second = surface_rules(bad)
        self.assertEqual(without_own_color(bad, first[0], second[0]), [])
        bad = ".a, .b { color-scheme: dark; } .a { color: var(--c-text); } .b { padding: 0; }"
        first, second = surface_rules(bad)
        self.assertEqual(without_own_color(bad, first[0], second[0]), [".b"], "a surface with no color, not in the second")
        for value in ("inherit", "unset", "currentColor", "INHERIT !important", "revert-layer"):
            bad = ".a, .b { color-scheme: dark; } .a { color: var(--c-text); } .b { margin: 0; color: %s; }" % value
            first, second = surface_rules(bad)
            self.assertEqual(without_own_color(bad, first[0], second[0]), [".b"], "color: %s is no color of its own" % value)
        bad = ".a, .b { color-scheme: dark; } .a, .b { color: var(--c-text); } .b { color: inherit; }"
        first, second = surface_rules(bad)
        self.assertEqual(without_own_color(bad, first[0], second[0]), [".b"], "a later rule that undoes the second")
        good =".a, .b { color-scheme: dark; } .a { color: var(--c-text); } .b { color: red; }"
        self.assertEqual(without_own_color(good, *[x[0] for x in surface_rules(good)]), [])
        good = ".a, .b { color-scheme: dark; } .a { color: var(--c-text); } .b { background-color: red; color: var(--c-bad) !important; }"
        self.assertEqual(without_own_color(good, *[x[0] for x in surface_rules(good)]), [])
        first, second = surface_rules(self.rest)
        self.assertEqual(len(first), 1, "exactly one rule sets color-scheme outside :root: %s" % first)
        self.assertEqual(len(second), 1, second)
        self.assertEqual([b for s, b in rules(self.rest) if s == first[0]], [" color-scheme: dark; "])
        self.assertEqual(first[0], list(SURFACES), "the dark rule names exactly the signal surfaces")
        self.assertEqual(without_own_color(self.rest, first[0], second[0]), [])
        self.assertEqual(set(second[0]), {".alert", ".app.is-fail .view", ".app.is-fail .feed"})

    def test_a_fixed_fill_belongs_inside_a_signal_surface(self):
        """Every rule that uses --c-warn-tint, --c-bad-tint, the hatching, a --c-fail- token or
        --c-on-bad names a signal surface as itself or as an ancestor part, in each of its
        selectors: used anywhere else, a fill that is dark in both looks would carry the light
        look's dark ink. Checked first with made-up rules that break it; a part joined by `+` or
        `~` is a sibling, not an ancestor (the review T049's F2)."""
        surfaces = list(SURFACES)
        made_up = (".pane { background: var(--c-bad-tint); }"
                   ".view .x { --fill: var(--c-fail-pane); }"
                   ".alertish, .alert .y { border-color: var(--c-fail-line); }"
                   ".z:not(.alert) { color: var(--c-on-bad); }"
                   "@media (x) { .w { background: var(--c-warn-tint, #000); } }"
                   ".alert + .pickbar { background: var(--c-warn-tint); }"
                   ".toast~.p { background: var(--c-bad-tint); }"
                   ".app.is-fail .view + .q { --fill: var(--c-fail-pane); }")
        self.assertEqual([s for s, _ in fills_outside(made_up, surfaces)],
                         [".pane", ".view .x", ".alertish", ".z:not(.alert)", ".w", ".alert + .pickbar", ".toast~.p",
                          ".app.is-fail .view + .q"])
        fine = (":where(.app.is-fail .view) .x { --fill: var(--c-fail-pane); } .alert .y { color: var(--c-on-bad); }"
                ":where(.alert).alert--bad { --fill: var(--c-bad-hatch-2); } .q .si--bad { background: var(--c-bad-tint); }"
                ".toast { background: var(--c-warn-tint); } .c-bad-tint { color: var(--c-bad); }"
                ".alert .x + .y { background: var(--c-warn-tint); } .alert > .x ~ .y { color: var(--c-on-bad); }"
                ".r + .alert .s { background: var(--c-bad-tint); }")
        self.assertEqual(fills_outside(fine, surfaces), [])
        first = surface_rules(self.rest)[0][0]
        self.assertEqual(fills_outside(self.rest, first), [])
        used = sum(1 for _, body in rules(self.rest) if FIXED_FILL.search(body))
        self.assertGreaterEqual(used, 8, "the check sees the stylesheet's fills")

    def test_the_ring_on_a_changed_number(self):
        """The user's yes (2026-11-28): a number whose job changes in the chosen mode gets a 2 px
        ring of the accent 2 px off the disc, 4 px when pointed at or opened; an axis keeps its box."""
        found = {tuple(s): body.strip() for s, body in rules(self.rest) if any(".dn--em" in x for x in s)}
        self.assertEqual(found.get((".dn--em:not(.dn--axis)",)),
                         "box-shadow: 0 0 0 2px var(--c-pane), 0 0 0 4px var(--c-accent);")
        self.assertEqual(found.get((".dn--em.is-hot:not(.dn--axis)", ".dn--em.is-sel:not(.dn--axis)")),
                         "box-shadow: 0 0 0 2px var(--c-pane), 0 0 0 6px var(--c-accent);")
        css = strip_css_comments(self.css)
        self.assertLess(css.index(".dn.is-hot, .dn.is-sel {"), css.index(".dn--em.is-hot:not(.dn--axis)"),
                        "after the plain number's hot ring, which it widens")

    def test_no_color_literal_outside_the_root_block(self):
        found = [(p, v) for p, v in declarations(self.rest) if COLOR_LITERAL.search(v)]
        self.assertEqual(found, [], "a color written outside the :root block")
        self.assertTrue(COLOR_LITERAL.search("0 18px 48px rgba(0, 0, 0, .55)"), "the check sees a shadow")
        self.assertTrue(COLOR_LITERAL.search("1px solid #3A1A18") and COLOR_LITERAL.search("white"))
        self.assertFalse(COLOR_LITERAL.search("var(--c-bad-hatch-2) 14px 28px"))

    def test_each_new_token_is_taken_by_its_rules(self):
        """The terminal's two tokens and the five fixed ones that replaced literals, each in exactly
        the rules THEME.md names (the review, T034: swapping one for another token went unseen)."""
        for token, want in TOKEN_USES.items():
            self.assertEqual(token_uses(self.rest, token), want, token)
        self.assertEqual(token_uses(".a, .b c { color: var(--c-x); } @media (x) { .d { --f: var(--c-x, red); } }", "--c-x"),
                         {(".a", "color"), (".b c", "color"), (".d", "--f")}, "the parser sees lists and @media")
        self.assertEqual(token_uses(".a { color: var(--c-x-2); }", "--c-x"), set(), "a longer name is another token")

    def test_the_stylesheet_never_sets_the_revision(self):
        self.assertNotIn("--theme-rev", strip_css_comments(self.css))

    def test_the_page_links_the_theme_sheet_right_after_its_own(self):
        html = read("index.html")
        links = re.findall(r"<link\b[^>]*rel=\"stylesheet\"[^>]*>", html)
        self.assertEqual(links, ['<link rel="stylesheet" href="/style.css">',
                                 '<link rel="stylesheet" href="/theme.css" id="theme-css">'])

    def test_app_js_holds_no_token_name(self):
        self.assertEqual([s for s in string_literals(self.js) if "--c-" in s], [])

    def test_every_href_set_is_the_icon_s_or_the_theme_link_s(self):
        sets = [m.group(1).strip() for m in re.finditer(r"\.setAttribute\(\s*[\"']href[\"']\s*,\s*([^)]*)\)", self.js)]
        self.assertTrue(sets)
        for arg in sets:
            self.assertIn(arg, ('"#i-" + name', '"/theme.css?v=" + rev'), "an href other than an icon or the theme sheet")
        self.assertIn('"/theme.css?v=" + rev', sets)
        self.assertIn("/^r[0-9a-f]{12}$/", self.js, "the revision is checked by its pattern")

    def test_the_diagram_s_address_is_checked(self):
        """With the <img> gone, the check of every `.src =` has nothing to look at: this one
        looks at the mask's address instead."""
        urls = [s for s in string_literals(self.js) if "url(" in s]
        self.assertEqual(urls, ['url("/rig/'])
        joined = re.findall(r"'url\(\"/rig/'\s*\+\s*([\w.]+)\s*\+", self.js)
        self.assertEqual(joined, ["p.image"])
        self.assertIn("RIG_IMAGE.test(", self.js)


class ActionsList(unittest.TestCase):
    """The rig reference's Actions list (design/actions/ACTIONS.md §6, §8; stage C1), read as text."""

    @classmethod
    def setUpClass(cls):
        cls.js = strip_js_comments(read("app.js"))
        start = cls.js.index("RIG_FILTERS = ")
        cls.rig = cls.js[start:cls.js.index("const RENDERERS")]              # the rig reference's section
        cls.rest = cls.js[:start] + cls.js[cls.js.index("const RENDERERS"):]

    def body(self, name):
        """The text of one function of the section, by its name (to the next function at its depth)."""
        m = re.search(r"\n( *)function %s\(" % name, self.rig)
        self.assertIsNotNone(m, name)
        end = re.search(r"\n%s(function |const |let )" % m.group(1), self.rig[m.end():])
        return self.rig[m.start():m.end() + (end.start() if end else len(self.rig))]

    def test_one_fetch_of_the_list_made_only_when_wanted(self):
        # no-cache, and the page's time limit for a request (review T064: a fetch with no answer waited for good)
        self.assertEqual(re.findall(r"fetch\(\s*\"/rig/actions\.json\"\s*,\s*\{[^}]*\}\)", self.js),
                         ['fetch("/rig/actions.json", { cache: "no-cache", signal: AbortSignal.timeout(REQUEST_SECONDS * 1000) })'])
        self.assertIn('fetch("/rig/actions.json"', self.body("actLoad"))
        self.assertEqual(len(re.findall(r"(?<!function )\bactLoad\(\)", self.rig)), 2, "actLoad: from actWant and the pane's Try again only")
        self.assertIn("actLoad()", self.body("actWant"))
        calls = [m.start() for m in re.finditer(r"(?<!function )\bactWant\(\)", self.rig)]
        find = self.body("drawFind")
        self.assertEqual(len(calls), 1)
        self.assertIn("actWant()", find, "the list is wanted only where Find is drawn")
        for name in ("actLoad", "actWant", "drawActions", "actModel", "actRoom", "actBridge"):
            self.assertNotIn(name, self.rest, "%s outside the rig section (the tick, render())" % name)

    def test_the_page_computes_no_room(self):
        """It draws the file's `room`: no reading rule, no row modes, in the room's code."""
        for name in ("actRoom", "actChips"):
            text = self.body(name)
            for bad in ("rigJob", "rigActs", "rigLeads", "r.modes", ".modes[", "unknown\""):
                self.assertNotIn(bad, text, "%s uses %s" % (name, bad))
        self.assertIn("R.buttons", self.body("actRoom"))
        self.assertIn("R.axes", self.body("actRoom"))

    def test_never_free_for_a_maybe_and_never_cannot_fire(self):
        lits = string_literals(self.rig)
        self.assertFalse([s for s in lits if re.search(r"(?i)\bfree\b", s)], "the word free on the page")
        self.assertFalse([s for s in string_literals(self.js) if "cannot fire" in s.lower()])
        self.assertIn("not known", " ".join(lits))

    def test_the_rail_bar_is_the_one_style_set_and_it_is_a_custom_property(self):
        code = "\n".join(self.body(n) for n in ("drawActions", "drawRail", "actRow", "actLines", "actRoom", "actChips", "actChip", "actBridge"))
        self.assertEqual(re.findall(r"\.style\.\w+\(\s*([\"'][^\"']*[\"'])", code), ['"--fill"'])
        self.assertIsNone(re.search(r"\.style\.(?!setProperty)\w+\s*=", code), "a style set as a property")

    def test_no_null_appended(self):
        """Element.append() writes "null" for a null child (the first captures' "NULL ALL"): the
        Actions code appends through add() or h() when a child can be missing."""
        code = "\n".join(self.body(n) for n in ("drawActions", "drawRail", "actRow", "actLines", "actRoom", "actChips", "actChip", "actBridge"))
        for m in re.finditer(r"\.append\(([^;]*)\);", code):
            self.assertNotRegex(m.group(1), r":\s*null\b", "append() with a child that can be null: %s" % m.group(1)[:80])

    def test_its_rules_keep_the_floor_and_take_no_new_color(self):
        raw = read("style.css")
        block = strip_css_comments(raw[raw.index("THE RIG REFERENCE: THE GAME'S ACTIONS"):raw.index("the arrangements, by the region's shape")])
        self.assertIn(".rail__b--dim", block)
        self.assertFalse(COLOR_LITERAL.search(block), "a color written in the actions rules")
        for m in re.finditer(r"font-size:\s*(\d+)px", block):
            self.assertGreaterEqual(int(m.group(1)), 18)
        self.assertIn("opacity: .55", block)                      # a dimmed rail entry (ACTIONS.md §6.2)


if __name__ == "__main__":
    unittest.main()

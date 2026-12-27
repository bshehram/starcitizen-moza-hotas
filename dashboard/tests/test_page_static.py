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

- The base color: the stylesheet's 13 derived colors are the module's for
  0,0,255, every fixed one keeps its value, no color is written outside the `:root` block (the
  shadows included: `--c-shadow`), the stylesheet never sets `--theme-rev`, app.js holds no token
  name, sets an `href` only for an icon or the theme sheet with a checked revision, and builds the
  diagram's mask address from `p.image` alone.
- The light look (stage S1): red, amber and green, the shadow and the
  scrim are light-dark() pairs whose halves are the module's (the dark halves unchanged), the
  :root block falls back to the dark scheme, one rule makes the signal surfaces dark and a second
  says their text color again, every fixed fill is used only inside a signal surface, the toast's
  shadow is the page's (`--c-shadow-page`, the user's answer of 2026-12-02), and a changed number on
  the rig diagram has its ring.
- The controls block's type steps (DECISIONS PG-14): CTL_STEPS and the `.ctl[data-step="N"]` rules
  agree, the title's icon and the leader dots' lift step with the text, Mining's block gives way at
  2.15 and the empty row of its cards at 2.2, before the block.
- The ore table (plan T277 stage P4b, NP-R47): the table component between app.js's `<otab>`
  comments names no column, and the fields of a catalog row that the ore columns read are read only
  by the column list, the functions it names and the opening order.

test_page_browser.py measures the same floor in the browser, in every view."""
import re
import unittest

import scdash_testlib as lib
from scdash import plan as P

WEB = lib.DASHBOARD / "web"
FLOOR_PX = 18
SVG_NS = "http://www.w3.org/2000/svg"


def without_the_terminal_s_wrapper(js):
    """app.js with the body of termWrap() taken out (stage 4b-D): the one place a style attribute set as a
    string becomes the style object's text, for xterm.js, which colors its cells that way.
    test_page_terminal.StaticRules holds the wrapper to that."""
    at = js.find("function termWrap(")
    if at < 0:
        return js
    _, body = function_at(js, at)
    return js.replace(body, "", 1)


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


# The controls block's type steps (DECISIONS PG-14): the one
# exception to the floor. A rule whose selector is exactly `.ctl[data-step="N"]` sets the block's two type
# tokens to N px, N one of app.js's CTL_STEPS, never under CTL_FLOOR_PX; the title's icon under
# `.ctl[data-step]` follows the token (CTL_ICON). Everything else keeps 18 px.
CTL_FLOOR_PX = 12
CTL_ICON = "calc(var(--t-cap) + 2px)"
CTL_LIFT = "translateY(calc(var(--t-s) * -2 / 9))"      # the leader dots' lift, 2/9 of the text
RULE = re.compile(r"([^{}]+)\{([^{}]*)\}")
CTL_STEP_SEL = re.compile(r'\.ctl\[data-step="(\d+)"\]')
# The settings pop-up's steps (T674, DECISIONS PG-2's exception for the pop-up and ST-14): a rule whose selector is
# exactly `.set[data-step="N"]` sets the pop-up's type tokens, its fields' height and its spacing to N / 18 of their
# full size (SET_SCALED, rounded half up), N one of app.js's SET_STEPS, never under 12 px. They are taken out of
# the stylesheet with the controls block's before the floor is read.
SET_STEP_SEL = re.compile(r'\.set\[data-step="(\d+)"\]')
SET_SCALED = {"--t-cap": 18, "--t-s": 18, "--t-m": 21, "--t-l": 26, "--set-row": 48,
              "--s-1": 4, "--s-2": 8, "--s-3": 12, "--s-4": 16, "--s-5": 24}


def ctl_steps(js):
    """app.js's CTL_STEPS as numbers ([] when it is missing)."""
    m = re.search(r'\bconst\s+CTL_STEPS\s*=\s*"([\d ]+)"', js)
    return [int(x) for x in m.group(1).split()] if m else []


def ctl_step_rules(css):
    """(N, body) for every rule whose whole selector is `.ctl[data-step="N"]`."""
    out = []
    for sel, body in RULE.findall(css):
        m = CTL_STEP_SEL.fullmatch(sel.strip())
        if m:
            out.append((int(m.group(1)), body))
    return out


def without_ctl_steps(css):
    """The stylesheet without those rules, and without the settings pop-up's (they are checked on their own,
    against CTL_STEPS and SET_STEPS)."""
    return RULE.sub(lambda m: "" if (CTL_STEP_SEL.fullmatch(m.group(1).strip()) or SET_STEP_SEL.fullmatch(m.group(1).strip()))
                    else m.group(0), css)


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
        js = without_the_terminal_s_wrapper(strip_js_comments(read("app.js")))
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
        # the controls block's step rules are the one exception, checked by CtlSteps against CTL_STEPS
        self.tokens = css_tokens(without_ctl_steps(self.css))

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
            if value == CTL_ICON:
                # the controls' title icon follows the block's step: only there, 2 px over the text
                if not sel.startswith(".ctl[data-step]"):
                    bad.append("%s: %s outside a stepped controls block" % (sel, value))
                continue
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
        js = without_the_terminal_s_wrapper(strip_js_comments(read("app.js")))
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


class SetSteps(unittest.TestCase):
    """The settings pop-up drawn smaller to fit (T674; DECISIONS PG-2's exception for the pop-up, ST-14):
    app.js's SET_STEPS and the stylesheet's `.set[data-step="N"]` rules hold the same sizes both ways round,
    going down to 12 px and no further; each rule sets exactly the pop-up's type tokens, --set-row and the
    spacing to N / 18 of their full size; the pop-up's fields and cells take their height from --set-row;
    fitSettings tries the steps in order and stops at the first that fits."""

    def setUp(self):
        self.css = strip_css_comments(read("style.css"))
        self.js = strip_js_comments(read("app.js"))

    def steps(self):
        m = re.search(r'\bconst\s+SET_STEPS\s*=\s*"([\d ]+)"', self.js)
        self.assertTrue(m, "app.js has no SET_STEPS")
        return [int(x) for x in m.group(1).split()]

    def test_the_steps_and_their_rules_agree_both_ways(self):
        steps = self.steps()
        self.assertEqual(steps, sorted(steps, reverse=True), "the steps go down: %s" % steps)
        self.assertEqual(len(set(steps)), len(steps))
        self.assertEqual(steps[-1], CTL_FLOOR_PX, "the last step is the 12 px floor")
        self.assertTrue(all(CTL_FLOOR_PX <= n < FLOOR_PX for n in steps), steps)
        rules = [(int(m.group(1)), body) for sel, body in RULE.findall(self.css) for m in [SET_STEP_SEL.fullmatch(sel.strip())] if m]
        self.assertEqual(sorted(n for n, _ in rules), sorted(steps), "one rule for each step, and none other")
        for n, body in rules:
            decl = dict((k.strip(), v.strip()) for k, v in re.findall(r"([\w-]+)\s*:\s*([^;]+)", body))
            want = {k: "%dpx" % int(v * n / FLOOR_PX + 0.5) for k, v in SET_SCALED.items()}
            self.assertEqual(decl, want, '.set[data-step="%d"]' % n)
            self.assertEqual(decl["--t-s"], "%dpx" % n)
            self.assertTrue(all(int(decl[k][:-2]) >= CTL_FLOOR_PX for k in ("--t-cap", "--t-s", "--t-m", "--t-l")))

    def test_full_size_is_today_s_and_the_heights_follow_the_row(self):
        tokens = css_tokens(without_ctl_steps(self.css))
        self.assertEqual(tokens.get("--set-row"), ["48px"], "48 px fields and cells at full size, set once (on .set)")
        for sel in (".set__x", ".set__in", ".set .pbtn", ".set .seg__b", ".lim__in"):
            body = " ".join(b for s, b in RULE.findall(self.css) if sel in [" ".join(x.split()) for x in s.split(",")])
            self.assertIn("var(--set-row)", body, sel)
            self.assertNotRegex(body, r"(?<![\w-])(min-)?height\s*:\s*4[89]px", sel)

    def test_the_fit_tries_the_steps_in_order(self):
        name, text = function_at(self.js, self.js.index("function fitSettings("))
        self.assertEqual(name, "fitSettings")
        self.assertIn("fitDialog(sp.dlg, sp.box, setFitKey)", text)   # one rule for both dialogs since plan T693 stage B3b-2
        name, text = function_at(self.js, self.js.index("function fitDialog("))
        self.assertIn("delete d.dataset.step;", text, "full size first")
        self.assertIn("for (const n of SET_STEPS.split(\" \"))", text)
        self.assertIn("if (fits()) break;", text)
        self.assertIn("box.scrollHeight <= box.clientHeight + 1", text)


class CtlSteps(unittest.TestCase):
    """The controls block's type steps (DECISIONS PG-14):
    app.js's CTL_STEPS and the stylesheet's `.ctl[data-step="N"]` rules hold the same sizes both ways
    round, each rule sets only the block's two type tokens to its own N, never under 12 px; the title's
    icon and the leader dots' lift step with the text; the block carries the steps from `controlsBlock`,
    at CTL_SHRINK; Mining's block gives way at 2.15 (PG-13), and the empty row of its cards at 2.2."""

    def setUp(self):
        self.css = strip_css_comments(read("style.css"))
        self.js = strip_js_comments(read("app.js"))

    def test_the_steps_and_their_rules_agree_both_ways(self):
        steps = ctl_steps(self.js)
        self.assertTrue(steps, "app.js has no CTL_STEPS")
        self.assertEqual(steps, sorted(steps, reverse=True), "the steps go down: %s" % steps)
        self.assertEqual(len(set(steps)), len(steps), "a step twice: %s" % steps)
        for n in steps:
            self.assertTrue(CTL_FLOOR_PX <= n <= FLOOR_PX, "a step outside 12 to 18 px: %s" % n)
        rules = ctl_step_rules(self.css)
        sizes = [n for n, _ in rules]
        self.assertEqual(sorted(set(sizes) - set(steps)), [], "a step rule for a size CTL_STEPS lacks")
        self.assertEqual(sorted(set(steps) - set(sizes)), [], "a step in CTL_STEPS with no rule")
        self.assertEqual(len(sizes), len(set(sizes)), "a step's rule written twice: %s" % sizes)
        for n, body in rules:
            decl = sorted((k.strip(), v.strip()) for k, v in re.findall(r"([\w-]+)\s*:\s*([^;]+)", body))
            self.assertEqual(decl, [("--t-cap", "%dpx" % n), ("--t-s", "%dpx" % n)],
                             '.ctl[data-step="%d"] sets something other than its two tokens at %d px: %s' % (n, n, decl))

    def test_no_other_rule_sets_type_under_18_px(self):
        """Taking the exact step rules out leaves no type token under the floor anywhere (TypeFloor
        reads the stylesheet so), and no step-like selector sets one either."""
        for sel, body in RULE.findall(self.css):
            if "data-step" in sel and not (CTL_STEP_SEL.fullmatch(sel.strip()) or SET_STEP_SEL.fullmatch(sel.strip())):
                for name, value in re.findall(r"(--t-[\w-]+)\s*:\s*([^;]+)", body):
                    self.assertTrue(all(s >= FLOOR_PX for s in px_of(value.strip(), {})),
                                    "%s sets %s: %s" % (sel.strip(), name, value))

    def test_the_block_carries_its_steps_and_their_level(self):
        name, text = function_at(self.js, self.js.index("function controlsBlock("))
        self.assertEqual(name, "controlsBlock")
        self.assertIn("n.dataset.shrink = String(CTL_SHRINK)", text)
        self.assertIn("n.dataset.steps = CTL_STEPS", text)
        m = re.search(r"\bconst\s+CTL_SHRINK\s*=\s*(\d+(?:\.\d+)?)\s*;", self.js)
        self.assertTrue(m, "app.js has no CTL_SHRINK")
        self.assertGreater(float(m.group(1)), 7, "the steps go before a control past the first six (7)")

    def test_mining_s_block_gives_way_at_2_15(self):
        name, text = function_at(self.js, self.js.index("function vMining("))
        self.assertEqual(name, "vMining")
        self.assertEqual(re.findall(r"controlsBlock\(m\.controls,\s*([\d.]+)(?:,\s*([\d.]+))?\)", text), [("2.15", "2.45")],
                         "Mining's controls block gives way at 2.15, after the row and before the readings list (PG-13), "
                         "and a control past the sixth at 2.45, after every card line (PG-13, Dec 8)")

    def test_the_title_s_icon_and_the_leader_dots_step_with_the_text(self):
        """What steps with the text: under `.ctl[data-step]` the title's icon stands 2 px over
        the title (CTL_ICON: 20, 18, 16, 14 px) and the leader dots are lifted by 2/9 of the text
        (CTL_LIFT: 4 px at 18, 2.7 at 12). Each is set by its one rule and by no other rule for the same
        selector (review acdb3bc4e7708caca L1: with the icon's rule taken out, the icon stayed 20 px beside
        12 to 16 px text and nothing failed)."""
        want = {(".ctl[data-step] .ctl__title .i", "font-size"): CTL_ICON,
                (".ctl[data-step] .ctl__item::after", "transform"): CTL_LIFT}
        for (sel, prop), value in want.items():
            got = []
            for sels, body in RULE.findall(self.css):
                if sel in (" ".join(x.split()) for x in sels.split(",")):
                    got += [" ".join(v.split()) for k, v in re.findall(r"([\w-]+)\s*:\s*([^;]+)", body)
                            if k.lower() == prop]
            self.assertEqual(got, [value], "%s { %s } steps with the text: %s" % (sel, prop, got))

    def test_mining_s_empty_row_gives_way_at_2_2_before_the_block(self):
        """Mining's row of cards (goal, contract, look-alikes and refinery) is dropped whole at 2.2 once
        the fit has dropped what it holds (2.3, 2.4, 4), so an empty row never outlasts the controls block
        (2.15) by its gap (review acdb3bc4e7708caca L2: with `cut(row, 2)` nothing failed)."""
        name, text = function_at(self.js, self.js.index("function vMining("))
        self.assertEqual(name, "vMining")
        rows = re.findall(r"\bcut\(\s*row\s*,\s*([\d.]+)\s*\)", text)
        self.assertEqual(rows, ["2.2"], "Mining's row of cards gives way at 2.2: %s" % rows)
        block = re.findall(r"controlsBlock\(m\.controls,\s*([\d.]+)(?:,\s*[\d.]+)?\)", text)
        self.assertEqual(len(block), 1, "Mining draws one controls block: %s" % block)
        self.assertGreater(float(rows[0]), float(block[0]), "the empty row goes before the controls block")


# ---------------------------------------------------------------- the base color

DERIVED = ("--c-bg", "--c-pane", "--c-pane-2", "--c-term", "--c-line", "--c-line-2", "--c-br", "--c-text",
           "--c-term-text", "--c-text-2", "--c-text-3", "--c-accent", "--c-accent-dim")
# "What the base does not move", --c-shadow (the two shadows) and --c-scrim (the settings design):
# the dark look's value, which for a pair is its dark half. Do not change a dark half.
FIXED = {"--c-ok": "#4FDB8F", "--c-warn": "#FFB23E", "--c-bad": "#FF8578",
         "--c-warn-tint": "#241B0B", "--c-bad-tint": "#241010", "--c-bad-hatch": "#2E1212",
         "--c-bad-hatch-2": "#1A0B0B", "--c-fail-feed": "#160909", "--c-fail-pane": "#120707",
         "--c-fail-line": "#3A1A18", "--c-on-bad": "#1A0505", "--c-claude": "#D97757",
         "--c-shadow": "rgba(0, 0, 0, .55)", "--c-scrim": "rgba(0, 0, 0, .52)"}
# Stage 4b-D: the terminal's sixteen named colors, fixed, each a pair: (light half, dark half).
ANSI = {"--c-ansi-black": ("#24292F", "#3B4252"), "--c-ansi-red": ("#B42318", "#F07178"),
        "--c-ansi-green": ("#116329", "#8FD694"), "--c-ansi-yellow": ("#7A4D00", "#E5C07B"),
        "--c-ansi-blue": ("#0B57D0", "#61AFEF"), "--c-ansi-magenta": ("#8A2BB0", "#D38AEA"),
        "--c-ansi-cyan": ("#0B6977", "#56C1CE"), "--c-ansi-white": ("#D0D5DD", "#B6BDC9"),
        "--c-ansi-bright-black": ("#57606A", "#8A919D"), "--c-ansi-bright-red": ("#A1261C", "#FF9191"),
        "--c-ansi-bright-green": ("#1A7335", "#B5EBB0"), "--c-ansi-bright-yellow": ("#6B4500", "#F7D79A"),
        "--c-ansi-bright-blue": ("#1F4FB8", "#8EC6FF"), "--c-ansi-bright-magenta": ("#7B2AA0", "#E3AEF2"),
        "--c-ansi-bright-cyan": ("#0A6270", "#8EE0EA"), "--c-ansi-bright-white": ("#EEF1F5", "#EEF1F5")}
FIXED.update({k: v[1] for k, v in ANSI.items()})
# The fixed tokens that are light-dark() pairs, and
# their light halves: the status inks (theme.LIGHT.status, the user's 4.6:1 pick), the shadow and
# the scrim. Every other fixed token has one value: it is used only on a signal surface.
LIGHT_HALVES = {"--c-ok": "#007845", "--c-warn": "#905E00", "--c-bad": "#D30013",
                "--c-shadow": "rgba(24, 32, 48, .22)", "--c-scrim": "rgba(36, 44, 60, .34)"}
LIGHT_HALVES.update({k: v[0] for k, v in ANSI.items()})
# The fills used only on a signal surface (they are dark in both looks).
FIXED_FILL = re.compile(r"var\(\s*--c-(?:warn-tint|bad-tint|bad-hatch(?:-2)?|fail-[\w-]+|on-bad)\s*[,)]")
# What the signal-surface rule must name (signal surfaces keep the dark look); the
# settings pop-up's notice of no connection since stage S3 ("Its states").
SURFACES = (".alert", ".toast", ".si--bad", ".app.is-fail .view", ".app.is-fail .feed", ".set__gone")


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


def _drop_pseudo(selector, name):
    """The selector without every `:<name>(...)`, its parentheses matched however deep they nest."""
    out, i, key = [], 0, ":%s(" % name
    while True:
        j = selector.find(key, i)
        if j < 0:
            return "".join(out) + selector[i:]
        out.append(selector[i:j])
        k, depth = j + len(key), 1
        while k < len(selector) and depth:
            depth += {"(": 1, ")": -1}.get(selector[k], 0)
            k += 1
        i = k


def ancestry(selector):
    """The compound parts of a selector that are the element it selects or one of its ancestors,
    outermost first, each the set of its classes: `:where(X)` unwrapped (it adds no specificity,
    and what it scopes still counts), `:not(...)` dropped (a class under it is one the element
    does not have). A part followed by `+` or `~` is a sibling, not an ancestor, and is left out;
    the parts before it still are ancestors (siblings share a parent): `.alert .x + .y` is inside
    `.alert`, `.alert + .y` is not (the review T049's F2: a split at `+` and `~` as at a space took
    the sibling for an ancestor). `:has(...)` is dropped with all it holds, nested parentheses
    included: what it names is a descendant or a sibling, never the element or an ancestor (T050's
    confirming run: `.strip:has(.si--bad)` was read as the surface itself)."""
    sel = _drop_pseudo(_drop_pseudo(selector, "has"), "not")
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
                           r"|(?<![\w-])(?:%s)(?![\w-]|\s*\()" % COLOR_NAMES, re.I)   # tan( is the function, not the color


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


def unset_tokens(css, js):
    """The custom properties a var() names that nothing sets: a var() of `css`, or one written in a
    string of `js` (a value it gives a property, T142), whose name is not declared anywhere in the
    stylesheet and not set by a literal setProperty("--name", ...) in `js`, in order."""
    css = strip_css_comments(css)
    have = set(re.findall(r"(--[\w-]+)\s*:", css)) | set(re.findall(r"setProperty\(\s*[\"'](--[\w-]+)[\"']", js))
    out = []
    in_js = [n for lit in string_literals(strip_js_comments(js)) for n in re.findall(r"var\(\s*(--[\w-]+)", lit)] if js else []
    for name in re.findall(r"var\(\s*(--[\w-]+)", css) + in_js:
        if name not in have and name not in out:
            out.append(name)
    return out


# Which rule takes each token the base color added or named. A token swapped for another in one of these rules is a color
# that no longer follows the design, and nothing else would notice: the value is still a token.
TOKEN_USES = {
    "--c-term": {(".term", "--fill"), ('.term__probes [data-c="background"]', "color"),
                 ('.term__probes [data-c="cursorAccent"]', "color")},
    "--c-term-text": {(".term", "color"), ('.term__probes [data-c="foreground"]', "color")},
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
        theme.LIGHT's (stage S1)."""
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
                   ".app.is-fail .view + .q { --fill: var(--c-fail-pane); }"
                   # a class inside :has() is a descendant's, not the element's (T050's confirming run)
                   ".pickbar:has(.alert) { background: var(--c-warn-tint); }"
                   ".strip:has(.si--bad) { background: var(--c-bad-tint); }"
                   ".m:has(.alert:not(.x)) .n { background: var(--c-bad-hatch); }")
        self.assertEqual([s for s, _ in fills_outside(made_up, surfaces)],
                         [".pane", ".view .x", ".alertish", ".z:not(.alert)", ".w", ".alert + .pickbar", ".toast~.p",
                          ".app.is-fail .view + .q", ".pickbar:has(.alert)", ".strip:has(.si--bad)",
                          ".m:has(.alert:not(.x)) .n"])
        self.assertEqual(ancestry(".alert:has(.x:not(.y)) .z"), [{"alert"}, {"z"}], "the element keeps its own class")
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

    def test_the_toast_s_shadow_is_the_page_s(self):
        """The user's answer of 2026-12-02 (DECISIONS.md ST-9; review T049's F6): the toast stays a
        signal surface, but its shadow falls on the page and follows the look, as the desk panel's
        does. var(--c-shadow) on the toast resolves under its own `color-scheme: dark`, so it takes
        `--c-shadow-page`: registered as an inherited <color> and set on :root from --c-shadow, so it
        holds the color :root's scheme chose. Only the toast takes it, and nothing else sets it."""
        css = strip_css_comments(self.css)
        found = {tuple(s): body for s, body in rules(self.rest)}
        shadow = lambda sel: [d.split(":", 1)[1].strip() for d in found.get((sel,), "").split(";")
                              if d.strip().startswith("box-shadow")]
        self.assertEqual(shadow(".toast"), ["0 18px 48px var(--c-shadow-page)"], "the toast's shadow is the page's")
        self.assertEqual(shadow(".panel"), ["0 18px 48px var(--c-shadow), inset 0 2px 0 var(--c-accent-dim)"],
                         "the desk panel's, which the toast's matches, is unchanged")
        reg = re.findall(r"@property\s+--c-shadow-page\s*\{([^{}]*)\}", css)
        self.assertEqual(len(reg), 1, "registered once")
        decl = {k.strip(): v.strip() for k, v in re.findall(r"([\w-]+)\s*:\s*([^;]+)", reg[0])}
        self.assertEqual(decl, {"syntax": '"<color>"', "inherits": "true", "initial-value": "transparent"},
                         "a registered <color> resolves light-dark() where it is set; an unregistered one "
                         "would carry the pair to the toast and resolve it dark there")
        sets = [(s, body.strip()) for s, body in rules(self.rest) if re.search(r"--c-shadow-page\s*:", body)]
        self.assertEqual(sets, [([":root"], "--c-shadow-page: var(--c-shadow);")], "set on :root alone")
        self.assertEqual(token_uses(self.rest, "--c-shadow-page"), {(".toast", "box-shadow")})
        self.assertNotIn((".toast", "box-shadow"), token_uses(self.rest, "--c-shadow"))
        self.assertIn(".toast", surface_rules(self.rest)[0][0], "the toast itself stays a signal surface")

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

    def test_every_token_used_is_one_that_is_set(self):
        """Every var() of the stylesheet names a custom property the stylesheet sets somewhere, or
        one app.js sets with setProperty: a misspelled token (`var(--c-txet)`) is an unset one, and
        a `color` that holds it inherits what the parent resolved, the light look's ink on a signal
        surface (T050's confirming run: only the pixel test saw it). Checked first on made-up text."""
        self.assertEqual(unset_tokens(".a { color: var(--c-txet); --c-text: #fff; } .b { color: var(--c-text, red); }", ""),
                         ["--c-txet"])
        self.assertEqual(unset_tokens(".a { top: var(--top, 4px); }", 'x.style.setProperty("--top", "1px")'), [])
        self.assertEqual(unset_tokens(".a { top: var(--top); }", 'x.style.setProperty("--tpo", "1px")'), ["--top"])
        # a var() the script writes as a value is checked too (T142): a misspelled one there, and a set one
        self.assertEqual(unset_tokens(".a { color: var(--c-text); --c-text: #fff; }",
                                      'x.style.setProperty("--fill", "var(--c-txet)"); y.style.color = "var( --c-text)";'), ["--c-txet"])
        self.assertEqual(unset_tokens(self.css, read("app.js")), [])

    def test_a_color_that_is_not_its_own_on_a_surface_of_the_page_s_stylesheet(self):
        """F5 on the page's own stylesheet, with the second rule's selectors as they are: a later
        `color: unset` (or inherit, currentColor) on a surface is found, and a later color of its
        own is not. (T050's confirming run: the builder's mutation that showed F5 also took .alert
        out of the second rule, which the pin of that rule's selectors catches by itself.)"""
        first, second = surface_rules(self.rest)
        for value in ("unset", "inherit", "currentColor"):
            for surface in (".alert", ".app.is-fail .view"):
                css = self.rest + "\n%s { color: %s; }" % (surface, value)
                self.assertEqual(surface_rules(css)[1], second, "the second rule is unchanged")
                self.assertEqual(without_own_color(css, first[0], second[0]), [surface], "%s: color %s" % (surface, value))
        css = self.rest + "\n.alert { color: var(--c-text-2); }"
        self.assertEqual(without_own_color(css, first[0], second[0]), [])

    def test_each_new_token_is_taken_by_its_rules(self):
        """The terminal's two tokens and the five fixed ones that replaced literals, each in exactly
        the rules the design named (the review, T034: swapping one for another token went unseen)."""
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
            self.assertIn(arg, ('"#i-" + name', '"/theme.css?v=" + rev', '"/vendor/xterm/xterm.css"'),
                          "an href other than an icon, the theme sheet or xterm.js's stylesheet (stage 4b-D)")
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


# ---------------------------------------------------------------- the frame (stage S2)

def at_rules(css):
    """(kind, condition, body) of every @media and @container block of a comment-free stylesheet,
    its braces matched; the condition with its white space folded."""
    out = []
    for m in re.finditer(r"@(media|container)\b([^{]*)\{", css):
        i, depth = m.end(), 1
        while i < len(css) and depth:
            depth += {"{": 1, "}": -1}.get(css[i], 0)
            i += 1
        out.append((m.group(1), " ".join(m.group(2).split()), css[m.end():i - 1]))
    return out


# What the page may still ask the window itself: the motion setting, the very large window's step,
# and the fit's two blocks, in which every rule is about a layout forced on the other shape.
WINDOW_MEDIA = ("(prefers-reduced-motion: reduce)", "(min-width: 3000px) and (min-height: 1700px)")
FIT_MEDIA = {"(orientation: landscape)": "portrait", "(orientation: portrait)": "landscape"}
# A length of the window: vw, vh and their kin (vi, vb, vmin, vmax, the d-, s- and l- forms).
WINDOW_UNIT = re.compile(r"(?<![\w.#-])-?(?:\d+\.?\d*|\.\d+)[dsl]?v(?:w|h|i|b|min|max)(?![\w-])", re.I)
# A rule of the settings pop-up (`.set`, `.set__part`, `.set::backdrop`), and nothing else (`.settings`).
SET_RULE = re.compile(r"^\.set(?:__[\w-]+)?(?![\w-])")
# What a container query on the frame cannot style: the frame itself and everything above it.
ABOVE_THE_FRAME = re.compile(r"^(?::root|html|body|\.stage|#stage|\.fitnote|#fitnote)(?![\w-])")


def frame_problems(css):
    """What breaks the frame's rules in a stylesheet (stage S2): a @media but
    the window's own and the fit's two, a fit block with a rule that is not `:root[data-orient=` the
    other shape, a window length outside the declarations of --win-w and --win-h, a container query
    with no name or an unknown one, and a rule in a `page` query that styles the frame or what is
    above it. In order, each a short text."""
    css = strip_css_comments(css)
    out = []
    for kind, cond, body in at_rules(css):
        if kind == "media":
            if cond in WINDOW_MEDIA:
                continue
            want = FIT_MEDIA.get(cond)
            if want is None:
                # the settings pop-up is outside the frame and sized by the window (stage S3): a block
                # of the window's own whose every rule is the pop-up's
                sels = [s for ss, _ in rules(body) for s in ss]
                if not (sels and all(SET_RULE.match(s) for s in sels)):
                    out.append("@media %s" % cond)
                continue
            for sels, _ in rules(body):
                out += ["fit block %s: %s" % (cond, s) for s in sels if not s.startswith(':root[data-orient="%s"]' % want)]
        else:
            name = re.match(r"([a-z][\w-]*)\s*\(", cond)
            # rd-key: the band's key (T135); tdl: a list of the trade desk, its ends by the list's own width (plan T943 TD4, G6)
            if not name or name.group(1) not in ("page", "view", "actlist", "rd-key", "tdl"):
                out.append("@container %s" % cond)
            elif name.group(1) == "page":
                for sels, _ in rules(body):
                    out += ["page query styles %s" % s for s in sels if ABOVE_THE_FRAME.match(s.split()[-1])]
    for prop, value in declarations(css):
        if WINDOW_UNIT.search(value) and prop not in ("--win-w", "--win-h"):
            out.append("window length in %s: %s" % (prop, value))
    return out


def function_at(js, pos):
    """(name, text) of the innermost function whose text holds `pos`, read from app.js's layout: a
    function starts on a line `<indent>function name(` (async too) or `<indent>const|let name = `
    with `=>` or `function` on that line, and ends at the first later line that starts with
    `<indent>}`. (None, "") outside every function. Braces inside strings and regular expressions
    cannot fool it, because nothing here counts braces."""
    starts = [(m.start(), m.group(1), m.group(2) or m.group(3)) for m in re.finditer(
        r"(?m)^( *)(?:(?:async\s+)?function\s+([\w$]+)\s*\(|(?:const|let)\s+([\w$]+)\s*=\s*(?=[^\n]*(?:=>|function)))", js)]
    best = (None, "")
    for start, indent, name in starts:
        if start > pos:
            break
        end = re.compile(r"(?m)^%s\}" % indent).search(js, start + 1)
        stop = end.end() if end else len(js)
        if pos < stop:
            best = (name, js[start:stop])
    return best


# A box measured on the screen: drawn smaller (or larger) with the frame, and zoomed with the root.
SCREEN_BOX = re.compile(r"\b(?:getBoundingClientRect|getClientRects)\s*\(")
# The window's own size: inside a forced frame the window is not the page, so the page never asks it
# (the frame's box, or a length of the layout, is what to take).
WINDOW_LENGTH = re.compile(r"\b(?:innerWidth|innerHeight|outerWidth|outerHeight|visualViewport)\b"
                           r"|\bscreen\.(?:avail)?(?:[Ww]idth|[Hh]eight)\b|\bdocumentElement\.client(?:Width|Height)\b")
# A length of the layout (or an event's offset in its target): not drawn smaller, so it never meets
# a box measured on the screen but in drawnScale(), the one place that compares the two.
LAYOUT_LENGTH = re.compile(r"\.offset(?:Width|Height|Left|Top|X|Y)\b")


def _bound_name(line, col):
    """The name the value at `col` of a line is given (`const b = el.getBoundingClientRect()` gives
    `b`, `a = { top: x.getBoundingClientRect().top }` gives `a`, `el.scrollTop += ...` gives
    `scrollTop`), or None: read backwards to the first `=` that is an assignment, past brackets
    closed on the way and out of those the value is inside."""
    depth, i = 0, col - 1
    while i >= 0:
        c = line[i]
        if c in ")]}":
            depth += 1
        elif c in "([{":
            depth = max(0, depth - 1)
        elif c == ";" and depth == 0:
            return None
        elif c == "=" and depth == 0:
            prev, nxt = line[i - 1] if i else "", line[i + 1] if i + 1 < len(line) else ""
            if nxt not in "=>" and prev not in "=!<>":
                m = re.search(r"([\w$]+)\s*[-+*/%]?$", line[:i])
                return m.group(1) if m else None
        i -= 1
    return None


def unscaled_measures(js):
    """Each box measured on the screen (getBoundingClientRect, getClientRects) whose value never
    reaches a division by the drawn scale in its function: its line divides by a name given
    drawnScale() there (or by drawnScale() itself), or the name the box is given is used in a later
    line of the function that does. One entry per measure (review T076, F6: the check was per
    function, so an undivided measure passed in a function that called drawnScale() elsewhere): the
    function's name, `None` outside a function. drawnScale() itself measures the frame to make the
    scale."""
    out = []
    for m in SCREEN_BOX.finditer(js):
        name, text = function_at(js, m.start())
        if name == "drawnScale":
            continue
        scales = re.findall(r"([\w$]+)\s*=\s*drawnScale\s*\(\s*\)", text)
        div = re.compile(r"/\s*(?:drawnScale\s*\(%s)" % "".join(r"|%s\b" % re.escape(s) for s in scales))
        ls = js.rfind("\n", 0, m.start()) + 1
        le = js.find("\n", m.start())
        line = js[ls:le if le >= 0 else len(js)]
        if div.search(line):
            continue
        bound = _bound_name(line, m.start() - ls)
        tail = js[le:js.find(text) + len(text)] if text and le >= 0 else ""     # the function after this line
        if bound and any(re.search(r"(?<![\w$.])%s\b" % re.escape(bound), ln) and div.search(ln) for ln in tail.splitlines()):
            continue
        out.append(name)
    return out


def window_lengths(js):
    """The places that ask the window for its size: (function, text)."""
    return [(function_at(js, m.start())[0], m.group()) for m in WINDOW_LENGTH.finditer(js)]


def mixed_lengths(js):
    """Layout lengths read in a function that also measures a box on the screen, outside
    drawnScale(): (function, text)."""
    screen = {function_at(js, m.start())[0] for m in SCREEN_BOX.finditer(js)}
    out = []
    for m in LAYOUT_LENGTH.finditer(js):
        name = function_at(js, m.start())[0]
        if name in screen and name != "drawnScale":
            out.append((name, m.group()))
    return out


# A length of a query container: the nearest container's, which is the frame only outside the view.
CQ_UNIT = re.compile(r"(?<![\w.#-])-?(?:\d+\.?\d*|\.\d+)cq(?:w|h|i|b|min|max)(?![\w-])", re.I)
# What lies inside the view region (a size container of its own, `view`, and `actlist` inside it).
IN_THE_VIEW = re.compile(r"(?:^|[\s>+~(,])(?:\.(?:view|v|rig|act)(?:[_-][\w-]*)?|#view(?:-host)?)(?![\w-])")


def innermost_rules(css):
    """(the at-rule headers around it, selector, body) of every rule of a comment-free stylesheet,
    in order: braces matched, a statement such as `@import ...;` before a rule left out."""
    out, stack, start = [], [], 0
    for m in re.finditer(r"[{}]", css):
        if m.group() == "{":
            stack.append((css[start:m.start()].rsplit(";", 1)[-1].strip(), m.end()))
        elif stack:
            head, body_at = stack.pop()
            if not head.startswith("@"):
                out.append((tuple(h for h, _ in stack), head, css[body_at:m.start()]))
        start = m.end()
    return out


def frame_lengths(css):
    """Every declaration that takes a length of a query container, written there or through a
    custom property that holds one (however many steps away): (at-rule headers, selector, property),
    in order."""
    css = strip_css_comments(css)
    decls = [(ctx, sel, p.strip(), v) for ctx, sel, body in innermost_rules(css)
             for p, v in re.findall(r"(--[\w-]+|[a-z-]+)\s*:\s*([^;]*)", body)]
    holders = {p for _, _, p, v in decls if p.startswith("--") and CQ_UNIT.search(v)}
    while True:
        more = {p for _, _, p, v in decls if p.startswith("--") and p not in holders
                and any(n in holders for n in re.findall(r"var\(\s*(--[\w-]+)", v))}
        if not more:
            break
        holders |= more
    return [(ctx, sel, p) for ctx, sel, p, v in decls
            if CQ_UNIT.search(v) or any(n in holders for n in re.findall(r"var\(\s*(--[\w-]+)", v))]


def view_frame_lengths(css):
    """The declarations of frame_lengths() inside the view region, where a `cqw` or `cqh` is the
    view's length, not the frame's: in a `@container view` or `actlist` block, or in a rule whose
    selector names the view or what it holds. Selectors, each once."""
    out = []
    for ctx, sel, prop in frame_lengths(css):
        inside = any(re.match(r"@container\s+(?:view|actlist)\b", h) for h in ctx) or \
            any(IN_THE_VIEW.search(" " + s.strip()) for s in sel.split(","))
        if inside and sel not in out:
            out.append(sel)
    return out


class TheFrame(unittest.TestCase):
    """The frame (stage S2), read as text: the stylesheet
    asks the frame, never the window, for the page's shape; app.js divides every box it measures on
    the screen by drawnScale(); index.html has the frame around .app and data-orient on <html>.
    Each check is run first on made-up text that breaks it."""

    @classmethod
    def setUpClass(cls):
        cls.css = read("style.css")
        cls.js = strip_js_comments(read("app.js"))
        cls.html = read("index.html")

    def test_the_stylesheet_asks_the_frame_not_the_window(self):
        bad = ("@media (orientation: portrait) { .x { a: b; } }"
               "@media (max-width: 999px) { .y { a: b; } }"
               "@media (orientation: landscape) { :root[data-orient=\"portrait\"] .stage { a: b; } .z { a: b; } }"
               "@media (orientation: portrait) { :root[data-orient=\"portrait\"] .stage { a: b; } }"
               ".panel { width: calc(100vw - 16px); } .q { height: 37.5dvh; } :root { --win-w: 100vw; --term-w: 41vw; }"
               "@container (width < 9px) { .r { a: b; } }"
               "@container page (orientation: portrait) { :root { --pad: 1px; } body { a: b; } .app { --pad: 2px; } }"
               "@media (prefers-reduced-motion: reduce) { .s { animation: none; } }"
               # the settings pop-up's own (stage S3): a block whose every rule is the pop-up's passes
               "@media (max-height: 800px) { .set__part { a: b; } .set::backdrop { a: b; } .set { a: b; } }"
               "@media (max-height: 700px) { .set__part { a: b; } .pane { a: b; } }"
               "@media (max-height: 600px) { .settings { a: b; } }"
               "@media (max-width: 500px) { .set__x, .strip .set__y { a: b; } }"
               "@media (max-width: 400px) { }")
        self.assertEqual(frame_problems(bad), [
            "fit block (orientation: portrait): .x", "@media (max-width: 999px)",
            "fit block (orientation: landscape): .z",
            'fit block (orientation: portrait): :root[data-orient="portrait"] .stage',
            "@container (width < 9px)", "page query styles :root", "page query styles body",
            "@media (max-height: 700px)", "@media (max-height: 600px)", "@media (max-width: 500px)",
            "@media (max-width: 400px)",
            "window length in width: calc(100vw - 16px)", "window length in height: 37.5dvh",
            "window length in --term-w: 41vw"])
        # stage S4 moved the pop-up's block from 800 px to 1200 px (changed on purpose; TerminalSwitch)
        self.assertIn("@media (max-height: 1200px)", [("@media " + c) for k, c, _ in at_rules(strip_css_comments(self.css))
                                                      if k == "media"], "the pop-up's own block is there")
        self.assertEqual(frame_problems(".a { width: 41cqw; height: 100cqh; background: #1vw; }"), [])
        self.assertEqual(frame_problems(self.css), [])

    def test_the_fit_and_the_very_large_window_are_in_the_stylesheet(self):
        """The frame's own rules: the query container `page`, the window's
        size in --win-w / --win-h (divided by the zoom in the very large window, whose zoom stays on
        :root), the side monitor's size for a forced frame, and its scale from the ratio of two lengths."""
        css = " ".join(strip_css_comments(self.css).split())
        self.assertIn(":root { --win-w: 100vw; --win-h: 100vh; }", css)
        self.assertRegex(css, r"\.stage \{ position: absolute; left: 0; top: 0; width: var\(--win-w\); "
                              r"height: var\(--win-h\); container: page / size; \}")
        self.assertIn(":root { zoom: 1.5; --win-w: calc(100vw / 1.5); --win-h: calc(100vh / 1.5); }", css)
        self.assertIn('.app { display: grid; width: 100%; height: 100%;', css)
        fits = {c: b for k, c, b in at_rules(strip_css_comments(self.css)) if k == "media" and c in FIT_MEDIA}
        self.assertEqual(set(fits), set(FIT_MEDIA))
        for cond, want in FIT_MEDIA.items():
            body = " ".join(fits[cond].split())
            w, h = ("1080px", "1920px") if want == "portrait" else ("1920px", "1080px")
            self.assertIn(':root[data-orient="%s"] { --fw: %s; --fh: %s;' % (want, w, h), body)
            self.assertIn("--fs: min(tan(atan2(var(--win-w), var(--fw))), tan(atan2(var(--win-h), var(--fh))));", body)
            self.assertRegex(body, r':root\[data-orient="%s"\] \.stage \{ left: var\(--fx\); top: var\(--fy\); '
                                   r'width: var\(--fw\); height: var\(--fh\); transform-origin: 0 0; '
                                   r'transform: scale\(var\(--fs\)\);' % want)

    def test_every_box_measured_on_the_screen_is_divided_by_the_drawn_scale(self):
        made_up = ("  function good() {\n    const k = drawnScale(), r = el.getBoundingClientRect();\n"
                   "    el.style.top = r.top / k + \"px\";\n  }\n"
                   "  function bad() {\n    const r = el.getBoundingClientRect(), z = zoom();\n"
                   "    if (/^a{2}$/.test(x)) { y(); }\n  }\n"
                   "  function drawnScale() {\n    return el.getBoundingClientRect().width;\n  }\n"
                   "  const arrow = (e) => {\n    return e.getBoundingClientRect();\n  };\n"
                   "  function outer() {\n    drawnScale();\n    function inner() {\n      return a.getBoundingClientRect();\n    }\n  }\n"
                   "a.getBoundingClientRect();\n")
        self.assertEqual(unscaled_measures(made_up), ["bad", "arrow", "inner", None])
        # per measure, not per function (review T076, F6): an undivided box beside divided ones
        rail = ("  function rail() {\n    const z = drawnScale(), b = r.getBoundingClientRect();\n"
                "    const a = { top: c.getBoundingClientRect().top, bottom: d.getBoundingClientRect().bottom };\n"
                "    if (a.bottom > b.bottom) r.scrollTop += (a.bottom - b.bottom) / z;\n"
                "    const e = q.getBoundingClientRect(), f = q.getClientRects()[0];\n"
                "    q.style.setProperty(\"--x\", e.left - f.left + \"px\");\n"
                "    r.scrollTop -= (q.getBoundingClientRect().top - b.top) / drawnScale();\n"
                "    const g = q.getClientRects(), zz = 2;\n    p.style.left = g[0].left / zz + \"px\";\n  }\n")
        self.assertEqual(unscaled_measures(rail), ["rail", "rail", "rail"], "e, f and g; a, b and the inline one pass")
        self.assertEqual(unscaled_measures(self.js), [])
        self.assertGreaterEqual(len(SCREEN_BOX.findall(self.js)), 10, "the check sees the page's measures")

    def test_the_window_s_size_is_never_asked_and_no_layout_length_meets_a_screen_box(self):
        """Inside a forced frame the window is not the page: no innerWidth, outerHeight,
        visualViewport, screen size or documentElement.clientWidth (the desk panel's old `vw - r.right`
        read the window). A length of the layout (offsetWidth, offsetTop, an event's offsetX) is not
        drawn smaller, so it is read beside a box measured on the screen only in drawnScale(), which
        compares the two to make the scale (review T076, F6)."""
        made_up = ("  function a() {\n    const w = document.documentElement.clientWidth, h = innerHeight;\n  }\n"
                   "  function b() {\n    const r = el.getBoundingClientRect(), z = drawnScale();\n"
                   "    el.style.left = (r.left / z - el.offsetLeft) + \"px\";\n  }\n"
                   "  function c() {\n    return el.offsetWidth + screen.availWidth + visualViewport.width;\n  }\n"
                   "  function drawnScale() {\n    return f.getBoundingClientRect().width / f.offsetWidth;\n  }\n")
        self.assertEqual(window_lengths(made_up), [("a", "documentElement.clientWidth"), ("a", "innerHeight"),
                                                   ("c", "screen.availWidth"), ("c", "visualViewport")])
        self.assertEqual(mixed_lengths(made_up), [("b", ".offsetLeft")])
        # One place asks: the settings pop-up's layout line names the window's size in words ("This
        # window is landscape (1920 x 1080)", stage S3). It measures nothing, and only the line's
        # writer calls it.
        self.assertEqual(window_lengths(self.js), [("windowWords", "innerWidth"), ("windowWords", "innerHeight")])
        _, words = function_at(self.js, self.js.index("function windowWords("))
        self.assertIsNone(SCREEN_BOX.search(words))
        self.assertIsNone(LAYOUT_LENGTH.search(words))
        callers = [function_at(self.js, m.start())[0] for m in re.finditer(r"\bwindowWords\s*\(", self.js)
                   if not self.js[:m.start()].endswith("function ")]
        self.assertEqual(callers, ["writeSetLayout"])
        self.assertEqual(mixed_lengths(self.js), [])

    def test_no_length_of_the_frame_inside_the_view(self):
        """`cqw` and `cqh` are the frame's lengths only outside the view region: inside it the nearest
        query container is the view itself (or the actions list). So none sits in a rule of the view,
        written or through a token that holds one; and the rules that take the frame's lengths are
        pinned (review T076, F6)."""
        made_up = (":root { --w: 41cqw; --w2: calc(var(--w) - 1px); }"
                   "@container view (width < 860px) { .x { width: 10cqw; } }"
                   ".view .y { height: var(--w2); } .app { width: var(--w); } .v--mining .z, .q { left: 2cqh; }"
                   ".panel { width: calc(100cqw - 16px); } .rig__body { gap: 1cqmin; }")
        self.assertEqual(view_frame_lengths(made_up), [".x", ".view .y", ".v--mining .z, .q", ".rig__body"])
        self.assertEqual([s for _, s, _ in frame_lengths(made_up)],
                         [":root", ":root", ".x", ".view .y", ".app", ".v--mining .z, .q", ".panel", ".rig__body"])
        self.assertEqual(view_frame_lengths(self.css), [])
        self.assertEqual([(ctx[-1] if ctx else "", s, p) for ctx, s, p in frame_lengths(self.css)], [
            ("", ":root", "--term-w"), ("", ":root", "--term-h"),
            ("@container page (orientation: landscape)", ".app", "grid-template-columns"),
            ("@container page (orientation: portrait)", ".app", "grid-template-rows"),
            ("", ".panel", "width"), ("", ".panel", "max-height"), ("", ".toast", "max-width"),
            ("", ".toast:has(> .dismiss)", "max-width")])          # the toast with its x (plan DX, stage DX-P2): 20 px wider

    def test_the_note_is_written_at_the_start_on_a_resize_and_on_a_change_never_on_the_tick(self):
        """writeFitNote() runs once at the start, on `resize` and from applyPage() (a change of the
        setting); applyPage() only from render(), a message. The tick, which runs every second, calls
        neither (review T076, nit j11)."""
        refs = [m for m in re.finditer(r"\bwriteFitNote\b", self.js) if not self.js[:m.start()].endswith("function ")]
        self.assertEqual([function_at(self.js, m.start())[0] for m in refs], ["applyPage", None, None])
        tops = [self.js[self.js.rfind("\n", 0, m.start()) + 1:self.js.find("\n", m.start())].strip() for m in refs[1:]]
        self.assertEqual(tops, ['guarded("page", writeFitNote);', 'window.addEventListener("resize", () => guarded("page", writeFitNote));'])
        calls = [function_at(self.js, m.start())[0] for m in re.finditer(r"\bapplyPage\s*\(", self.js)
                 if not self.js[:m.start()].endswith("function ")]
        self.assertEqual(calls, ["render"])
        for name in ("tick", "tick0"):
            body = next(t for n, t in (function_at(self.js, m.start()) for m in re.finditer(r"function %s\(" % name, self.js)) if n == name)
            self.assertNotRegex(body, r"\b(?:writeFitNote|applyPage|render)\b", name)
            # nor the settings pop-up's (stage S3)
            self.assertNotRegex(body, r"\b(?:renderSettings|fillSettings|writeSetHelp|writeSetLayout|writeSwatch|windowWords)\b", name)
        # The tick calls showOffline every second while the stream is lost: it fills the pop-up only
        # when the banner changes.
        _, off = function_at(self.js, self.js.index("function showOffline("))
        calls = [ln.strip() for ln in off.splitlines() if "fillSettings" in ln]
        self.assertEqual(calls, ['if (was !== on && sp.dlg.open) guarded("settings", fillSettings);'])

    def test_the_zoom_alone_divides_nothing(self):
        """zoom() is read only by drawnScale() and by the note's percentage: a length divided by the
        zoom alone is wrong inside a frame drawn smaller."""
        users = {function_at(self.js, m.start())[0] for m in re.finditer(r"(?<!function )\bzoom\(\)", self.js)}
        self.assertEqual(users, {"drawnScale", "writeFitNote"})

    def test_the_page_has_the_frame_around_the_app_and_its_layout_on_html(self):
        from html.parser import HTMLParser

        class Tree(HTMLParser):
            VOID = {"meta", "link", "input", "br", "img", "use", "path", "circle"}

            def __init__(self):
                super().__init__()
                self.stack, self.found, self.root = [], {}, None

            def handle_starttag(self, tag, attrs):
                a = dict(attrs)
                node = {"tag": tag, "attrs": a, "kids": []}
                if self.stack:
                    self.stack[-1]["kids"].append(node)
                if tag == "html":
                    self.root = node
                for c in (a.get("class") or "").split():
                    self.found.setdefault(c, []).append((node, self.stack[-1] if self.stack else None))
                if tag not in self.VOID:
                    self.stack.append(node)

            def handle_startendtag(self, tag, attrs):        # <path .../>: nothing inside it
                self.VOID = self.VOID | {tag}
                self.handle_starttag(tag, attrs)

            def handle_endtag(self, tag):
                if tag in self.VOID or not any(n["tag"] == tag for n in self.stack):
                    return
                while self.stack[-1]["tag"] != tag:
                    self.stack.pop()
                self.stack.pop()

        t = Tree()
        t.feed(self.html)
        self.assertEqual(t.root["attrs"].get("data-orient"), "__SCDASH_ORIENT__")
        (app, parent), = t.found["app"]
        self.assertEqual(parent["attrs"].get("class"), "stage")
        self.assertEqual(parent["attrs"].get("id"), "stage")
        self.assertEqual([k["attrs"].get("id") for k in parent["kids"]], ["app"], "the frame holds .app alone")
        (stage, body), = t.found["stage"]
        self.assertEqual(body["tag"], "body")
        (note, where), = t.found["fitnote"]
        self.assertIs(where, body, "the note is outside the frame")
        self.assertEqual(note["attrs"].get("id"), "fitnote")
        # Settings stage S3: the pop-up is a <dialog> outside the frame, as the note is; the note has
        # its Settings button; the strip's last cell is still .sw, a <div> now, with the <nav> of views
        # and then the gear in it.
        (dlg, where), (ffbw, where2) = t.found["set"]   # force feedback's window too (plan T693 stage B3b-2), also outside the frame
        self.assertIs(where2, body)
        self.assertEqual(ffbw["attrs"].get("id"), "ffbw")
        self.assertIs(where, body, "the pop-up is a child of <body>, outside the frame")
        self.assertEqual((dlg["tag"], dlg["attrs"].get("id")), ("dialog", "settings"))
        self.assertEqual([k["attrs"].get("id") for k in note["kids"] if k["tag"] == "button"], ["fitnote-set"])
        (cell, _), = t.found["sw"]
        self.assertEqual((cell["tag"], cell["attrs"].get("id")), ("div", "sw"))
        self.assertEqual([(k["tag"], k["attrs"].get("class")) for k in cell["kids"]],
                         [("nav", "sw__nav"), ("button", "sw__b sw__gear")], "the gear after the <nav>, not in it")
        gear = cell["kids"][1]["attrs"]
        self.assertEqual((gear.get("aria-label"), gear.get("aria-haspopup"), gear.get("aria-expanded")),
                         ("Settings", "dialog", "false"))
        self.assertEqual([k["attrs"].get("id") for k in cell["kids"][0]["kids"]], ["sw-live", "sw-more", "sw-rig"])


class ActionsList(unittest.TestCase):
    """The rig reference's Actions list (stage C1), read as text."""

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
        # stage C2: from actWant, the pane's Try again, a message whose `rev` moved (actHear) and a
        # fetch that ended after it moved (actLoad itself), nowhere else
        self.assertEqual(len(re.findall(r"(?<!function )\bactLoad\(\)", self.rig)), 4,
                         "actLoad: from actWant, Try again, actHear and actLoad's own stale fetch only")
        self.assertIn("actLoad()", self.body("actWant"))
        self.assertIn("actLoad()", self.body("actHear"))
        self.assertIn("if (actStale()) actLoad();", self.body("actLoad"))
        self.assertIn("actLoad(); draw(true);", self.body("actPane"))   # Try again (the panes are actPane's since stage P3)
        self.assertIn("actOnDisk()", self.body("actWant"), "no fetch while the service says there is no list")
        # wanted where Find is drawn, and (stage P3) where one of the four "Off the rig" pages is: draw()'s
        # kx branch, which shows the list's items; nowhere else
        calls = [m.start() for m in re.finditer(r"(?<!function )\bactWant\(\)", self.rig)]
        find = self.body("drawFind")
        kx = self.rig[self.rig.index("if (kxOn) {"):self.rig.index('} else if (st.page === "find") {')]
        self.assertEqual(len(calls), 2)
        self.assertEqual(find.count("actWant()"), 1, "the list is wanted where Find is drawn")
        self.assertEqual(kx.count("actWant()"), 1, "the list is wanted where an Off the rig page is drawn")
        for name in ("actLoad", "actWant", "drawActions", "actPane", "actModel", "actRoom", "actBridge"):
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
        code = "\n".join(self.body(n) for n in ("drawActions", "actPane", "drawRail", "actRow", "actLines", "actRoom", "actChips", "actChip", "actBridge"))
        self.assertEqual(re.findall(r"\.style\.\w+\(\s*([\"'][^\"']*[\"'])", code), ['"--fill"'])
        self.assertIsNone(re.search(r"\.style\.(?!setProperty)\w+\s*=", code), "a style set as a property")

    def test_no_null_appended(self):
        """Element.append() writes "null" for a null child (the first captures' "NULL ALL"): the
        Actions code appends through add() or h() when a child can be missing."""
        code = "\n".join(self.body(n) for n in ("drawActions", "actPane", "drawRail", "actRow", "actLines", "actRoom", "actChips", "actChip", "actBridge"))
        for m in re.finditer(r"\.append\(([^;]*)\);", code):
            self.assertNotRegex(m.group(1), r":\s*null\b", "append() with a child that can be null: %s" % m.group(1)[:80])

    def test_its_rules_keep_the_floor_and_take_no_new_color(self):
        raw = read("style.css")
        block = strip_css_comments(raw[raw.index("THE RIG REFERENCE: THE GAME'S ACTIONS"):raw.index("the arrangements, by the region's shape")])
        self.assertIn(".rail__b--dim", block)
        self.assertFalse(COLOR_LITERAL.search(block), "a color written in the actions rules")
        for m in re.finditer(r"font-size:\s*(\d+)px", block):
            self.assertGreaterEqual(int(m.group(1)), 18)
        # a dimmed rail entry: .55 until stage C2 (under 3:1: review T064, round 2), then
        # .85, then .70, the user's choice of 2026-12-01 (about 7:47 AM) from c2/sheets/dim_compare.png
        self.assertIn(".rail__b--dim { opacity: .70; }", block)

    def test_a_dimmed_rail_entry_keeps_3_4_to_1_in_both_looks_on_every_ground(self):
        """The third text color at the dimmed entry's opacity, composited over each of the three
        grounds as the browser does (in sRGB), for the default base, the bases the design tabled as
        the hard ones and the worst of 4,096 bases, in the dark and the light look. The floor, 3.4:1,
        is the worst over the 4,096 bases (every channel 0, 17, ... 255) at the user's .70, rounded
        down: 3.47:1, base 51,238,255, light look, on --c-pane-2 (computed 2026-12-01; the run takes
        a minute, so the test keeps the eleven). Review T064 measured 2.64:1 light and 3.02:1 dark
        at .55."""
        from scdash import theme as TH
        block = strip_css_comments(read("style.css"))
        alpha = float(re.search(r"\.rail__b--dim \{ opacity: (\.\d+|\d(?:\.\d+)?); \}", block).group(1))
        self.assertIn(".rail__b--dim .rail__name, .rail__b--dim .rail__n, .rail__b--dim .rail__sub { color: var(--c-text-3); }", block)
        worst = []
        for base in ((0, 0, 255), (79, 219, 143), (0, 255, 0), (255, 178, 62), (255, 128, 0), (255, 133, 120), (255, 0, 0),
                     (255, 255, 255), (128, 128, 128), (0, 0, 0), (51, 238, 255)):
            for look in (TH.DARK, TH.LIGHT):
                tk = TH.derive(base, look)["tokens"]
                fg = TH.hex_rgb(tk["--c-text-3"])
                for ground in ("--c-bg", "--c-pane", "--c-pane-2"):
                    bg = TH.hex_rgb(tk[ground])
                    mixed = tuple(round(alpha * f + (1 - alpha) * g) for f, g in zip(fg, bg))
                    worst.append((TH.contrast(mixed, bg), base, look is TH.LIGHT, ground))
        low = min(worst)
        self.assertGreaterEqual(low[0], 3.4, "a dimmed entry at %.2f: %.2f:1 (base %s, light %s, on %s)" % ((alpha,) + low))

    # ---- stage C2: the states
    REASONS = {
        "no-game": "Data.p4k was not found",
        "no-zstd": "Python has no zstd decoder (install the zstandard package)",
        "no-rig": "the rig reference's data is missing or of another version",
        "no-profile": "MOZA.xml could not be read",
        "no-builder": "tools/gamedata.py was not found",
        "busy": "the game's files were being changed while they were read (a patch, perhaps)",
        "timeout": "reading the game's files took longer than 30 seconds and was given up",
        "error": "the reader failed; the service's log has the detail",
    }

    def test_the_section_hears_the_service_through_vReference_only(self):
        """vReference hands each message's word on the list to the section (rigHear); render(), the
        tick and the stream's handler know nothing of it."""
        self.assertIn("rigHear();", self.body("vReference"))
        self.assertEqual(len(re.findall(r"(?<!function )\brigHear\(\)", self.js)), 1, "rigHear: called from vReference only")
        hear = self.body("rigHear")
        for part in ("payload", ".service", ".actions", ".session", ".version", "rig.api.hear("):
            self.assertIn(part, hear)
        self.assertIn("hear: actHear", self.rig)
        self.assertEqual(len(re.findall(r"(?<!function )\bactHear\(", self.rig)), 0, "actHear: handed to rigHear through the api only")
        for name in ("rigHear", "actHear", "actStatus", "actStale", "actOnDisk", "rig.heard"):
            self.assertNotIn(name, self.rest, "%s outside the rig section (render(), the tick, the stream)" % name)
        render = self.js[self.js.index("function render(p)"):self.js.index("function tick0(")]
        tick = self.js[self.js.index("function tick()"):self.js.index("function quiet()")]
        for text in (render, tick):
            self.assertNotIn("actions", text)
            self.assertNotIn("rig.", text)

    def test_the_reasons_are_the_design_s_sentences_and_no_state_offers_a_button(self):
        got = dict(re.findall(r'\["([a-z-]+)", "([^"]+)"\]', self.rig[self.rig.index("const ACT_REASON"):self.rig.index("const ACT_NEXT_START")]))
        self.assertEqual(got, self.REASONS)
        self.assertIn('const ACT_NEXT_START = "It is tried again when the dashboard\'s service next starts.";', self.rig)
        self.assertIn('ACT_REASON.get(word) || ACT_REASON.get("error")', self.body("actReason"), "a word the page does not know is the reader's failure")
        # the list's place is drawn by actPane (stage P3: Find's Actions and the four "Off the rig" pages)
        self.assertIn("wrap.appendChild(actPane(phase, b));", self.body("drawActions"))
        whole = self.body("actPane")
        pane = whole[whole.index('if (phase.startsWith("none")) {'):whole.index('return h("p", "rig__wait act__pane"')]
        self.assertIn("ACT_NEXT_START", pane, "the slice is the pane of a service that could not make a list")
        self.assertNotIn("rigButton", pane, "the page cannot start the step: no button in the pane")
        self.assertNotIn("button", pane.replace("rigButton", ""))
        status = self.body("actStatus")
        self.assertNotIn("rigButton", status)
        for text in ("Checking against the game's files…", "Not checked", "Out of date", " · kept",
                     "The list could not be checked when the dashboard started: ", "The game is now build ",
                     "actions may have been added, renamed or removed since. ", "It is checked again when the dashboard's service next starts."):
            self.assertIn(text, status)
        # amber with the triangle, red with the octagon
        self.assertIn('icon(kind === "bad" ? "stop" : "warn")', status)
        self.assertIn('warn ? icon("warn") : null', status)

    def test_the_state_rules_take_the_page_s_tokens(self):
        raw = read("style.css")
        block = strip_css_comments(raw[raw.index("/* the list's states (stage C2)"):raw.index("the arrangements, by the region's shape")])
        self.assertIn(".act__src--warn { color: var(--c-warn); }", block)
        self.assertIn(".act__note--bad { border-left-color: var(--c-bad); }", block)
        self.assertFalse(COLOR_LITERAL.search(block), "a color written in the state rules")



class ShipBand(unittest.TestCase):
    """Stage 6b-C, the ship band and the balance (board.readouts), read as text. What the page
    enforces everywhere (no font under 18 px, no inline style, no color literal outside the root
    block, no token name in app.js) is tested above for every rule and holds here too."""

    @classmethod
    def setUpClass(cls):
        cls.html = read("index.html")
        cls.js = strip_js_comments(read("app.js"))
        cls.css = strip_css_comments(read("style.css"))

    def test_the_markup_holds_the_band_and_the_balance_cell_hidden(self):
        self.assertRegex(self.html, r'<div class="band" id="band"[^>]*\bhidden></div>')
        self.assertRegex(self.html, r'<span class="si si--bal" id="b-bal" hidden><span class="si__k">aUEC</span><b class="num" id="s-bal">')
        strip = self.html[self.html.index('<header class="strip"'):self.html.index("</header>")]
        self.assertLess(strip.index('id="s-loc"'), strip.index('id="b-bal"'), "the balance after the place")
        self.assertLess(strip.index('id="b-bal"'), strip.index('id="s-ship"'), "and before the ship")
        self.assertGreater(self.html.index('id="band"'), self.html.index("</header>"), "the band is not in the strip")

    def test_the_renderer_is_called_through_guarded_before_the_view(self):
        render = self.js[self.js.index("function render(p)"):self.js.index("function tick0(")]
        self.assertIn('guarded("readouts", () => renderReadouts(b, svc));', render)   # svc: service.ffb's row (B3b-2)
        self.assertLess(render.index("renderReadouts(b, svc)"), render.index("renderView(b)"), "drawn before the view is fitted")
        self.assertEqual(self.js.count("renderReadouts("), 2, "defined once and called once, never on the tick")
        tick = self.js[self.js.index("function tick()"):self.js.index("function quiet()")]
        self.assertNotIn("Readouts", tick)
        self.assertNotIn("drawBand", tick)

    def test_every_cell_is_made_once_and_drawing_makes_no_node(self):
        """Stage 6b-D (T135): the Lights and LAMP cells and QT's row (inside the H2 cell, under H2: the
        user's choice, 2026-12-01, before noon) are made in makeBand with the others, in the band's
        order, and the draw functions only set texts, classes and attributes: a QT row that appears
        or goes is shown or hidden, never built."""
        make = function_at(self.js, self.js.index("function makeBand("))[1]
        order = re.search(r"roUi\.band\.append\(([^;]+)\);", make).group(1)
        self.assertEqual(re.findall(r"c\.(\w+)\.cell", order),
                         ["mode", "fuel", "speed", "gear", "lights", "lamp", "pwr", "decoys", "noise", "key"],
                         "MODE first (stage M3), with Flight's row in it, and VTOL's row in Gear's (M3's rework, design AB)")
        self.assertIn('c.qt.cell = h("span", "rd__qt", h("span", "rd__k", "QT"), c.qt.meter, c.qt.v);', make)
        self.assertIn('c.fuel.cell = cell("rd--h2", "H2", c.fuel.meter, c.fuel.v, c.qt.cell);', make, "QT's row in the H2 cell, after H2's parts")
        self.assertIn('c.lights = word("rd--lights", "Lights");', make)
        self.assertIn('c.lamp = word("rd--lamp", "LAMP", c.ffb.row);', make)   # FFB's row under it: plan T693 stage B3b-2
        for name in ("drawBand", "drawGauge", "drawWord"):
            body = function_at(self.js, self.js.index("function %s(" % name))[1]
            for call in (r"(?<![\w$.])h\(", r"\.append\(", r"createElement", r"innerHTML", r"\.replaceChildren\(", r"insertAdjacent",
                         r"(?<![\w$.])(?:meter|icon)\("):
                self.assertIsNone(re.search(call, body), "%s: %s" % (name, call))
        # a "0%" is drawn for both fuels since Dec 19, 2026 (plan T1049's ruling: a fuel of exactly 0 with the
        # engines on is an empty tank, so the service sends QT's too): no percentage is special to the page
        self.assertNotIn('"0%"', function_at(self.js, self.js.index("function drawGauge("))[1])

    def test_the_mode_cell_is_a_word_with_no_tone(self):
        """Stage M3: the MODE cell is made once in makeBand,
        labeled Mode, and drawn from the block's word with no tone and no triangle: a mode is never a
        fault. A word the page does not take (over RO_WORD_MAX, not a text) is the dimmed dash."""
        make = function_at(self.js, self.js.index("function makeBand("))[1]
        self.assertIn('c.mode.cell = cell("rd--mode", "Mode", c.mode.v, c.flight.cell);', make,
                      "MODE's word first, then Flight's row (M3's rework)")
        self.assertNotIn("c.mode.icon", self.js)
        self.assertNotIn('word("rd--mode"', make, "a word cell carries the triangle; the mode has none")
        draw = function_at(self.js, self.js.index("function drawBand("))[1]
        self.assertIn("roValue(c.mode.v, c.mode.t, roObj(sh.mode) ? roWord(sh.mode.text) : null);", draw)
        self.assertNotIn("sh.mode.tone", draw)
        self.assertEqual(len(re.findall(r"c\.mode\.cell", draw)), 0, "drawn with no class of its own: no tone")
        # its only rule is the two-row grid it shares with Gear's cell (below): no tone of its own
        decl = [(sel, " ".join(body.split())) for sel, body in rules(self.css) if any("rd--mode" in s for s in sel)]
        self.assertEqual([tuple(sel) for sel, body in decl], [(".rd--mode", ".rd--gear")], decl)

    def test_two_cells_of_two_rows(self):
        """M3's rework (the user's choice AB, 2026-12-02): Flight is a row
        under MODE in the first cell and VTOL a row under Gear, in the H2 cell's form. Each cell is a
        grid of two columns (label, value) with H2's row gap; a row is a span with display: contents
        whose tone class is its own (`rd__row ...`, set by drawWord), and the tone rules color a direct
        child's value only, so a row's amber never reaches its cell's word, nor the cell's the row's.
        Flight's and VTOL's own cells are gone; VTOL's row is shown and hidden as its cell was."""
        decl = {}
        for sel, body in rules(self.css):            # the first rule of each selector list: the top-level one
            decl.setdefault(tuple(sel), " ".join(body.split()))
        self.assertEqual(decl[(".rd--mode", ".rd--gear")],
                         "display: grid; grid-template-columns: auto auto; align-items: center; align-content: center; row-gap: var(--s-1);")
        self.assertEqual(decl[(".rd__row",)], "display: contents;")
        self.assertIn("gap: var(--s-3);", decl[(".rd",)], "the column gap, the cell's own")
        self.assertFalse([s for s in decl if any(".rd__row" in x for x in s) and s != (".rd__row",)],
                         "no rule of the rows' own but display: contents: their tone is the cells' `>` rules")
        for tone in ("warn", "bad"):
            self.assertIn((".rd--%s > .rd__v" % tone,), decl)
        make = function_at(self.js, self.js.index("function makeBand("))[1]
        self.assertIn('c.cell = h("span", "rd__row " + cls, h("span", "rd__k", key), c.v);', make)
        self.assertIn('c.flight = row("rd--flight", "Flight");', make)
        self.assertIn('c.vtol = row("rd--vtol", "VTOL");', make)
        self.assertIn('c.gear = word("rd--gear", "Gear", c.vtol.cell);', make, "VTOL's row in the Gear cell, after Gear's word")
        self.assertLess(make.index("c.flight = row("), make.index("c.mode.cell = "), "the row made before the cell that holds it")
        self.assertNotIn('word("rd--flight"', make)
        self.assertNotIn('word("rd--vtol"', make)
        word = function_at(self.js, self.js.index("function drawWord("))[1]
        self.assertIn('setClass(c.cell, (c.row ? "rd__row " : "rd ") + base + (text ? roTone(o.tone) : ""));', word,
                      "the tone on the word's own element, a row's on the row")
        draw = function_at(self.js, self.js.index("function drawBand("))[1]
        self.assertIn("show(c.vtol.cell, sh.vtol !== null && sh.vtol !== undefined);", draw)
        self.assertIn('drawWord(c.flight, "rd--flight", sh.flight, true);', draw)

    def test_the_line_test_draws_the_widest_mode_word(self):
        """The band's line test must draw each state with MODE's widest measured word as well as the dash
        (the design's first attack): the played stream sends no warning lights, so
        without it the test sees the dash alone."""
        src = (lib.DASHBOARD / "tests" / "test_page_browser.py").read_text(encoding="utf-8")
        body = src[src.index("    def test_the_band_s_lines_at_1920_and_1080_nothing_cut(self):"):]
        body = body[:body.index("\n    def ", 10)]
        self.assertIn('words = ("FRACTURE", None)', body)
        self.assertIn("for word in words:", body)

    def test_the_fuel_cell_stacks_qt_under_h2_with_its_own_tone(self):
        """T135: the H2 cell is a grid of three columns whose second row is QT's (display: contents, so
        its parts share H2's columns), and a tone colors only its own element's value and meter. Its two
        percentages take tabular figures with every figure of the band (test_the_band_s_figures_are_tabular)."""
        decl = {sel[0]: " ".join(body.split()) for sel, body in rules(self.css)}
        self.assertIn("display: grid; grid-template-columns: auto auto auto;", decl[".rd--h2"])
        self.assertEqual(decl[".rd__qt"], "display: contents;")
        for tone in ("warn", "bad"):
            self.assertIn(".rd--%s > .rd__v" % tone, decl)
            self.assertIn(".rd--%s > .meter > i" % tone, decl)
            self.assertNotIn(".rd--%s .rd__v" % tone, decl, "a descendant tone would color QT's row with H2's")

    def test_the_band_s_figures_are_tabular(self):
        """T202 (the lead's decision, 2026-12-02, under DECISIONS TM-8): the band's figures (the speed,
        H2 and QT, the two counts) take tabular figures, so the cells after Speed hold still while the
        speed's digits change (proportional, they moved up to 10 px between 1,000 and 1,111 m/s, every
        second in flight). Every figure is made as a `.rd__v--num` inside the `.rd__v` rule, whose `font`
        shorthand resets the page's tabular-nums: the rule sets it again after the shorthand, and no rule
        that reaches a band value gives another font shorthand without it or another value."""
        made = re.findall(r'"([^"]*\brd__v--num\b[^"]*)"', self.js)
        self.assertEqual(sorted(set(made)), ["rd__v rd__v--num"], "every figure is a .rd__v: %s" % made)
        make = function_at(self.js, self.js.index("function makeBand("))[1]
        self.assertEqual(make.count('h("b", "rd__v rd__v--num"'), 4, "the counts' figure(), H2, QT and the speed")

        def decls(body):
            return [(p.strip(), v.strip()) for p, v in re.findall(r"([\w-]+)\s*:\s*([^;]+)", body)]
        top = {}
        for sel, body in rules(self.css):                 # the first rule of each selector: the top-level one
            top.setdefault(tuple(sel), decls(body))
        v = top[(".rd__v",)]
        props = [p for p, _ in v]
        self.assertIn("font", props)
        self.assertIn(("font-variant-numeric", "tabular-nums"), v[props.index("font") + 1:],
                      "tabular figures again after .rd__v's font shorthand: %s" % v)
        reach = re.compile(r"\.rd__(?:v|n)(?![\w])")       # .rd__v, .rd__v--num, .rd__v--none, .rd__n
        checked = 0
        for sel, body in rules(self.css):
            if not any(reach.search(s) for s in sel):
                continue
            checked += 1
            d = decls(body)
            p = [x for x, _ in d]
            if "font" in p:
                self.assertIn(("font-variant-numeric", "tabular-nums"), d[p.index("font") + 1:], "%s: %s" % (sel, d))
            for x, val in d:
                if x == "font-variant-numeric" or x == "font-feature-settings" or x == "font-variant":
                    self.assertEqual((x, val), ("font-variant-numeric", "tabular-nums"), "%s: %s" % (sel, d))
        self.assertGreaterEqual(checked, 5, "the walk saw .rd__v, its two modifiers and the two tones")

    def test_the_cells_padding_and_a_key_that_never_forces_a_line(self):
        """Review T136, F1 and F3 (the user's choices, 2026-12-01): the cells' side padding is 20 px at
        1920 and 24 (--s-5) in the narrow block, the band's own padding moves with it so the first
        cell's words stay at --pad, and the key has a base of 0 and no padding, so it never forces a
        line; at 142 px or less it drops its words for its icon (the ring until T221, the stale
        triangle since: the key is drawn only while stale), at 44 px or less the icon too."""
        decl = {}
        for sel, body in rules(self.css):            # the first rule of each selector: the top-level one
            decl.setdefault(sel[0], " ".join(body.split()))
        self.assertIn("--rd-pad: 20px;", decl[".band"])
        self.assertIn("padding: 0 calc(var(--pad) - var(--rd-pad));", decl[".band"])
        self.assertIn("padding: 0 var(--rd-pad);", decl[".rd"])
        narrow = [body for kind, cond, body in at_rules(self.css) if cond == "page ((orientation: portrait) or (max-width: 1553px))"]
        self.assertTrue(any(".band { --rd-pad: var(--s-5); }" in " ".join(b.split()) for b in narrow), "24 px at 1080")
        key = decl[".rd--key"]
        for d in ("flex: 1 1 0;", "min-width: 0;", "padding: 0;", "container: rd-key / inline-size;"):
            self.assertIn(d, key)
        queries = {cond: " ".join(body.split()) for kind, cond, body in at_rules(self.css) if kind == "container" and cond.startswith("rd-key")}
        self.assertIn(".rd--key > .rd__k { display: none; }", queries["rd-key (max-width: 142px)"])
        self.assertIn(".rd--key > .i { display: none; }", queries["rd-key (max-width: 44px)"])

    def test_the_shell_has_the_band_s_row_in_every_layout(self):
        grids = [body for sel, body in rules(self.css) if any(s.endswith(".app") for s in sel) and "grid-template-areas" in body]
        self.assertEqual(len(grids), 4, "landscape and portrait, the terminal on and off")
        for body in grids:
            areas = re.search(r'grid-template-areas:\s*([^;]+);', body).group(1)
            rows = re.findall(r'"([^"]+)"', areas)
            self.assertEqual(rows[1].split()[0], "band", "the band's row is second, under the strip: %s" % rows)
            self.assertEqual(len(set(rows[1].split())), 1, "the band spans the row (the terminal's column too)")
        self.assertIn(".band { grid-area: band;", self.css)

    def test_the_band_goes_under_the_banner_and_takes_no_motion_when_asked(self):
        self.assertIn("body.is-offline .band { display: none; }", self.css)
        reduced = [body for kind, cond, body in at_rules(self.css) if cond == "(prefers-reduced-motion: reduce)"]
        self.assertTrue(any(".band { transition: none; }" in b for b in reduced))

    def test_the_balance_s_own_two_row_block_is_the_strip_s_with_its_prefix(self):
        """With the balance shown the strip takes its two rows below 1800 px: that block must be the
        strip's two-row rules (and the balance's), prefixed, or the two layouts drift apart."""
        blocks = {cond: body for kind, cond, body in at_rules(self.css) if kind == "container"}
        two = "page ((orientation: portrait) or (max-width: 1553px))"
        wide = "page (orientation: landscape) and (min-width: 1554px) and (max-width: 1799px)"
        self.assertIn(wide, blocks)
        prefix = ".strip:has(> .si--bal:not([hidden]))"

        def decls(body):
            return {sel[0]: " ".join(b.split()) for sel, b in rules(body)}
        orig = {}
        for kind, cond, body in at_rules(self.css):
            if cond == two:
                orig.update({k: v for k, v in decls(body).items() if k.startswith((".strip", ".si--"))})
        want = {}
        for sel, body in orig.items():
            if sel.startswith(".strip >"):
                want[prefix + sel[len(".strip"):]] = body
            elif sel == ".strip":
                want[prefix] = body
            elif sel.startswith(".strip::"):
                want[prefix + sel[len(".strip"):]] = body
            elif sel.startswith(".si--"):
                want[prefix + " > " + sel] = body
            else:
                want[sel] = body
        # in order: the two-row rules prefixed (the balance's last of them), then the place's leftover room
        # (every rule compared, the first .si--loc one included: review T100's M13)
        got = [(sel[0], " ".join(body.split())) for sel, body in rules(blocks[wide])]
        self.assertEqual(got, list(want.items()) + [(prefix + " > .si--loc", "flex-basis: 0;")])


class TerminalSwitch(unittest.TestCase):
    """Stage S4-B (the rules read as
    text): the fourth part of the settings pop-up, after Layout; the pop-up's closer spacing from
    1200 px high; no color literal and no token name in the new code; the help lines and the reasons
    set as text; the ticket taken before any request and posted whatever the switch; the reload rule
    in render(), after the service's id, with its age rule and nothing kept in storage. The browser
    tests are in test_page_terminal.py (`SwitchInThePopUp` and the classes after it)."""

    @classmethod
    def setUpClass(cls):
        cls.html = read("index.html")
        cls.js = strip_js_comments(read("app.js"))
        cls.css = strip_css_comments(read("style.css"))

    def body(self, name):
        got = function_at(self.js, self.js.index("function %s(" % name))
        self.assertEqual(got[0], name)
        return got[1]

    def test_the_fourth_part_comes_after_layout_with_two_cells_off_then_on(self):
        dlg = self.html[self.html.index('<dialog class="set"'):self.html.index("</dialog>")]
        heads = re.findall(r'<h3 class="cap" id="(set-[\w-]+)">([^<]+)</h3>', dlg)
        # since plan T693 stage B3b-2 force feedback's part is the first (hidden while service.ffb is null)
        self.assertEqual(heads, [("set-ffb-h", "Force feedback"), ("set-base-h", "Base color"), ("set-app-h", "Appearance"), ("set-lay-h", "Layout"),
                                 ("set-ctl-h", "Rig controls"), ("set-term-h", "Claude terminal"),
                                 ("set-fr-h", "Frame rate capture"), ("set-st-h", "System stats"),
                                 ("set-td-h", "Trade desk"), ("set-lim-h", "Stats colors")])
        # Trade desk: plan T943 stage TD4, right after System stats (hidden while service.trade is absent)
        # Rig controls: plan DX, stage DX-P1; System stats: T658 stage S3, after Frame rate capture
        part = dlg[dlg.index('aria-labelledby="set-term-h"'):dlg.index('<footer class="set__foot">')]
        self.assertIn('<div class="seg" role="radiogroup" aria-labelledby="set-term-h">', part)
        self.assertEqual(re.findall(r'<input type="radio" name="terminal" value="(\w+)"><span>(\w+)</span>', part),
                         [("off", "Off"), ("on", "On")], "Off first, as on a two-position switch")
        self.assertRegex(part, r'<p class="set__msg" id="set-term-err" role="alert" hidden><svg class="i"><use href="#i-stop"/></svg>'
                               r'<span id="set-term-err-t"></span></p>')
        self.assertIn('<p class="set__help" id="set-term-help"></p>', part, "written by the page")
        self.assertNotIn("style=", part)

    def test_the_closer_spacing_from_1200_px_and_no_other_new_rule(self):
        blocks = [(cond, body) for kind, cond, body in at_rules(self.css) if kind == "media" and "max-height" in cond]
        self.assertEqual([c for c, _ in blocks], ["(max-height: 1200px)"], "the pop-up's one block, moved from 800 px")
        sels = [s for ss, _ in rules(blocks[0][1]) for s in ss]
        self.assertEqual(sels, [".set__part", ".set__head", ".set__foot", ".set__made"])
        self.assertNotIn("set-term", self.css)
        self.assertNotIn("terminal", " ".join(s for ss, _ in rules(self.css) for s in ss if s.startswith(".set")))

    def test_the_new_code_holds_no_color_and_sets_text_as_text(self):
        names = ("writeSetTerm", "termReload", "settingsOf", "termStart")
        start = self.js.index("const SET_TERM_HELP = {")
        code = [self.js[start:self.js.index("};", start)]] + [self.body(n) for n in names]
        for text in code:
            self.assertNotRegex(text, r"--c-", "a token name in app.js")
            self.assertIsNone(re.search(r"#[0-9a-fA-F]{3,8}\b", text), "a hex color")
            self.assertNotRegex(text, r"(?i)\b(rgba?|hsla?|light-dark)\s*\(", "a color written in app.js")
            for bad in ("innerHTML", "insertAdjacentHTML", "outerHTML", "localStorage", "sessionStorage", "document.cookie"):
                self.assertNotIn(bad, text)
        self.assertIn("setText(sp.termHelp,", self.body("writeSetTerm"), "the help line is set as text")
        self.assertEqual(self.body("lineOf").count("sp.termErr"), 1, "refusals are worded under the cells, by say()")

    def test_both_on_wordings_warn_that_off_ends_the_conversation_and_name_resume(self):
        start = self.js.index("const SET_TERM_HELP = {")
        help_ = dict(re.findall(r'(\w+): "([^"]*)"', self.js[start:self.js.index("};", start)]))
        self.assertEqual(sorted(help_), ["off", "replay", "tab", "window"])
        for k in ("window", "tab"):
            self.assertIn("Off ends Claude's conversation at once; it stays in Claude Code's own /resume list.", help_[k], k)
        self.assertEqual(help_["replay"], "No terminal in a replay.")
        self.assertTrue(help_["window"].startswith("Claude runs in this window's panel."))
        self.assertTrue(help_["tab"].startswith("Claude runs in the dashboard's own window, not in this tab."))
        self.assertTrue(help_["off"].startswith("Off: no Claude, and the views take the terminal's room."))

    def test_the_group_is_a_setting_like_the_other_two(self):
        self.assertIn('terminal: "terminal.enabled"', self.js[self.js.index("const SET_GROUPS ="):self.js.index("\n", self.js.index("const SET_GROUPS ="))])
        so = self.body("settingsOf")
        self.assertIn('if (typeof svc.terminal !== "boolean") return null;', so, "a message without the switch is not used")
        self.assertIn('svc.mode === "live"', so)
        # one key press is one change: the group is disabled before its choice goes out
        choose = self.body("chooseSetting")
        self.assertLess(choose.index("other.disabled = true"), choose.index("sendSetting("))

    def test_the_ticket_leaves_first_and_is_posted_whatever_the_switch(self):
        start = self.body("termStart")
        self.assertEqual(start.count("request("), 1, "posted once")
        self.assertLess(start.index("termTakeTicket()"), start.index("request("), "taken before the post")
        self.assertLess(start.index('request("/api/terminal/enter"'), start.index("if (!TERM_ON) return;"),
                        "posted with the terminal off too")
        self.assertLess(start.index("if (!TERM_LIVE)"), start.index("request("), "never in a replay")
        tail = self.js[self.js.rindex('guarded("terminal", termWire);'):]
        self.assertLess(tail.index("termStart()"), tail.index("connect();"), "before the page's first request")

    def test_the_reload_rule_follows_the_service_s_id_in_render(self):
        render = self.body("render")
        self.assertLess(render.index("serviceId = id;"), render.index("termReload(svc.terminal)"))
        self.assertLess(render.index("termReload(svc.terminal)"), render.index("payload = p;"))
        self.assertIn('if (svc && typeof svc.terminal === "boolean" && termReload(svc.terminal)) return;', render)
        rel = self.body("termReload")
        self.assertIn("if (!TERM_LIVE || on === TERM_ON) return false;", rel, "live pages only, against the served switch")
        self.assertIn("performance.now()", rel)
        self.assertLess(rel.index("if (age < TERM_RELOAD_MS)"), rel.index("window.location.reload()"))
        self.assertRegex(self.js, r"const TERM_RELOAD_MS = 3000;")
        self.assertEqual(len(re.findall(r"\bTERM_ON\s*=", self.js)), 1, "the served switch is read once")


class LiveFigures(unittest.TestCase):
    """The texts the one-second timer rewrites (the strip's clock, T050; the view's countdowns and
    count-ups, T149 from review T147 F5) take tabular figures: every rule that gives one of them a
    `font` shorthand, which resets the body's and `.num`'s `tabular-nums`, sets it again after the
    shorthand. Proportional, their width changed every second ("1:11:11" 49 px, "8:48:08" 73 px in a
    chip), and the tick refits a view only when a live text changes its length."""

    LIVE = (".strip__clock", ".chip__fig", ".count__fig", ".trow__fig", ".dest__fig")

    def test_every_live_figure_restates_tabular_figures_after_its_font_shorthand(self):
        css = strip_css_comments(read("style.css"))
        js = strip_js_comments(read("app.js"))
        seen = set()
        for sels, body in rules(css):
            for cls in self.LIVE:
                if not any(re.search(re.escape(cls) + r"(?![\w-])", s) for s in sels):
                    continue
                decl = [(p.strip(), v.strip()) for p, v in re.findall(r"([\w-]+)\s*:\s*([^;]+)", body)]
                props = [p for p, v in decl]
                if "font" not in props:
                    continue
                seen.add(cls)
                after = decl[props.index("font") + 1:]
                self.assertIn(("font-variant-numeric", "tabular-nums"), after, "%s: %s" % (", ".join(sels), " ".join(body.split())))
        self.assertEqual(seen, set(self.LIVE), "a live figure's rule with a font shorthand was not found")
        # and they are the figures the tick writes: each made with the class
        for cls in self.LIVE[1:]:
            self.assertRegex(js, r'"%s(?: num)?"' % re.escape(cls[1:]), cls)


class NoCheckMarks(unittest.TestCase):
    """T221 (the user, 2026-12-03: "can we also remove that stupid 'NOT YET TESTED IN GAME' label
    thats on SC Dashboard", then "both, labels and rings"): the page shows what things do, never
    whether they were checked in a ship. Read as text, so a marking put back fails here without a
    browser (test_page_browser.ChecksAreNotDrawn draws the page): no ring icon anywhere, none of the
    old keys' words or classes, and the rig reference's marks Trial alone."""

    @classmethod
    def setUpClass(cls):
        cls.js = strip_js_comments(read("app.js"))
        cls.css = strip_css_comments(read("style.css"))
        cls.html = read("index.html")
        cls.strings = string_literals(cls.js)

    def test_no_ring_icon(self):
        self.assertNotIn("ring", self.strings, 'an icon("ring") or a mark that draws the ring')
        self.assertNotIn('id="i-ring"', self.html, "the sprite's ring: nothing draws it")

    def test_no_words_of_a_check(self):
        for text in self.strings + [self.html]:
            for w in ("not yet checked", "not yet confirmed", "not yet tested", "confirmed in a ship", "checked in a ship"):
                self.assertNotIn(w, text.lower(), text[:120])

    def test_no_classes_of_the_old_marks(self):
        for cls in ("ctl__key", "ctl--unv", "ctl__mark", "fig__mark", "unverified", "unv", "rmk--flown", "rmk--unverified"):
            with self.subTest(cls=cls):
                self.assertFalse(any(re.search(r"(?:^|\s)%s(?:$|\s)" % re.escape(cls), s) for s in self.strings), "app.js makes ." + cls)
                self.assertNotRegex(self.css, r"\.%s(?![\w-])" % re.escape(cls), "style.css styles ." + cls)

    def test_the_page_reads_no_check_field(self):
        """The payload keeps `verified`, a row's `status`, `kills_verified` and Cargo's `unverified`
        (the docs and the session recorder read them): the page reads none of them. Selling's
        `unverified` (how to read a sale's quantity) is the one still drawn."""
        for field in (r"\.verified\b", r"\.kills_verified\b"):
            self.assertNotRegex(self.js, field)
        ctl = re.search(r"\n  function controlsBlock\(.*?\n  }\n", self.js, re.S)
        self.assertIsNotNone(ctl, "the controls block's renderer")
        self.assertNotIn("status", ctl.group(0), "a controls row's status drawn")
        self.assertEqual(len(re.findall(r"\bm\.unverified\b", self.js)), 1, "Selling's note alone")

    def test_the_rig_reference_marks_trial_alone(self):
        m = re.search(r"const RIG_MARKS = \{(.*?)\};", self.js, re.S)
        self.assertIsNotNone(m)
        self.assertEqual(re.findall(r"^\s*(\w+):", m.group(1), re.M), ["trial"])


# ---------------------------------------------------------------- the ore table (plan T277 stage P4b)

# The table component stands between these two comments in app.js (one component fed by a
# column list); the ore table follows it, up to the end of the statement `const ORE_TABLE = {...};`: the
# helpers its cells use, ORE_COLUMNS, the opening order and the spec that joins them.
OTAB_OPEN, OTAB_CLOSE = "/* <otab>", "/* </otab> */"
ORE_TABLE_DEF = "const ORE_TABLE = {"
PICKER_HEADING = re.compile(r"(?m)^[ \t]*// -+ the picker \(")
# The ore table's heads (brief P4b item 2).
ORE_HEADS = {"Ore", "Mode", "Tier", "One rock", "Likeliest", "Here", "Best price", "Crafts", "Found", "Best refinery"}
# The catalog row's fields the cells read (brief P4b item 2: "Cells, from the catalog row").
ORE_CELL_FIELDS = {"ore", "mode", "tier", "rock", "top", "top_rocks", "at", "sell", "crafts", "found_text", "refine"}
# Fields the ore columns read under a name the rest of the picker also uses for its own thing: these are
# held only out of the component, not out of the picker's other code.
PICKER_NAMES = {
    "ore": "each pick in the message's picks.ores names its ore, and the catalog check keeps the rows with one",
    "mode": "the Mode filter's state (pk.mode)",
    "top": "a home's top part (the title, the place, the filters, the send button)",
    "spots": "the chooser's groups list their spots",
    "at": "the component's own index of a ticked row in the draft",
    "pickable": "the contract table's rows carry a pickable flag of their own (CB2 B1)",
    "tier": "the contract table's tier choices each name their own tier key (CB2 B1)",
    "sell": "the goods table's rows carry a sell entry of their own, and its captions say 'you sell' and 'sell in' (CG2 B1)",
    "crafts": "the payload's picks.crafts is the blueprint table's pick group, and its send names the group 'crafts' (AC3 T)",
}
# Names only the ore catalog's rows carry: nowhere in app.js outside the ore table.
CATALOG_ONLY = ("found_text", "tier_rank", "top_rocks")


def without_strings(js):
    """Comment-free JavaScript with every string literal emptied (its quotes kept)."""
    out, i, n = [], 0, len(js)
    while i < n:
        c = js[i]
        if c in "\"'`":
            j = i + 1
            while j < n and js[j] != c:
                j += 2 if js[j] == "\\" else 1
            out.append(c + c)
            i = j + 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def ore_table_parts(raw):
    """app.js cut at the ore table: {component, columns, picker, rest}, each without its comments.
    `component` is the code between the <otab> comments; `columns` the code after it to the end of
    ORE_TABLE's statement; `picker` the picker's section (its heading to `const RENDERERS`) without
    `columns`; `rest` the whole file without `columns`. Raises AssertionError when a mark is missing."""
    assert raw.count(OTAB_OPEN) == 1 and raw.count(OTAB_CLOSE) == 1, "app.js has not one <otab> pair of comments"
    a, b = raw.index(OTAB_OPEN), raw.index(OTAB_CLOSE) + len(OTAB_CLOSE)
    assert raw.count(ORE_TABLE_DEF) == 1 and raw.index(ORE_TABLE_DEF) > b, "ORE_TABLE is not defined once after the component"
    end = raw.index("};", raw.index(ORE_TABLE_DEF)) + 2
    heading = PICKER_HEADING.search(raw)
    assert heading and heading.start() < a, "the picker's heading comment is not before the component"
    stop = raw.index("const RENDERERS")
    assert stop > end, "the ore table is not inside the picker's section"
    return {"component": strip_js_comments(raw[a:b]), "columns": strip_js_comments(raw[b:end]),
            "picker": strip_js_comments(raw[heading.start():b] + raw[end:stop]),
            "rest": strip_js_comments(raw[:b] + raw[end:])}


def named(js):
    """What comment-free JavaScript names: {props (`.x`), keys (object keys `{x:` or `, x:`), strings
    (each literal's whole text), idents (every identifier outside strings)}."""
    code = without_strings(js)
    return {"props": set(re.findall(r"\.\s*([A-Za-z_$][\w$]*)", code)),
            "keys": set(re.findall(r"[{,]\s*([A-Za-z_$][\w$]*)\s*:(?!:)", code)),
            "strings": set(string_literals(js)),
            "idents": set(re.findall(r"(?<![\w$.])([A-Za-z_$][\w$]*)", code))}


class OreTable(unittest.TestCase):
    """NP-R47 (plan T277 stage P4b; one component fed by a column list): the table is drawn
    from one list of columns. The component's builders (heads, first-line cells, second-line fields, the
    tick, the quality, the order) read a spec and name no column: no column's key, head or label and no
    field of a catalog row is a property, an object key or a string in them, and they reach neither
    ORE_COLUMNS nor ORE_TABLE nor an ore helper. The fields the ore columns read are read nowhere else in
    the picker, and the names only the catalog carries nowhere else in app.js. test_page_browser draws
    the same builders from an invented two-column list."""

    @classmethod
    def setUpClass(cls):
        cls.parts = ore_table_parts(read("app.js"))
        cols = cls.parts["columns"]
        m = re.search(r"\bconst\s+ORE_COLUMNS\s*=\s*\[(.*?)\n\s*\];", cols, re.S)
        assert m, "ORE_COLUMNS is not in the ore table's code"
        cls.list = m.group(1)
        cls.keys = set(re.findall(r'\bkey\s*:\s*"([^"]+)"', cls.list))
        cls.heads = set(re.findall(r'\bhead\s*:\s*"([^"]+)"', cls.list))
        cls.labels = set(re.findall(r'\blabel\s*:\s*"([^"]+)"', cls.list))
        cls.fields = set(re.findall(r"(?<![\w$.])r\s*\.\s*([A-Za-z_$][\w$]*)", cols))

    def test_the_ore_table_is_the_component_fed_by_its_columns(self):
        self.assertEqual(self.heads, ORE_HEADS, "the ore columns' heads")
        self.assertEqual(sorted(ORE_CELL_FIELDS - self.fields), [], "catalog fields no ore column reads")
        self.assertGreaterEqual(len(self.keys), len(ORE_HEADS), "every column carries its key: %s" % sorted(self.keys))
        self.assertRegex(self.parts["columns"], r"\bconst\s+ORE_TABLE\s*=\s*\{\s*columns\s*:\s*ORE_COLUMNS\b",
                         "ORE_TABLE is the component's spec with ORE_COLUMNS")
        self.assertRegex(self.parts["picker"], r"\botabTable\(\s*ORE_TABLE\b", "the ore table is drawn by the component")

    def test_the_component_names_no_column(self):
        got = named(self.parts["component"])
        words = self.keys | self.fields
        found = []
        for kind in ("props", "keys", "strings"):
            found += ["%s %r" % (kind[:-1], w) for w in sorted(got[kind] & words)]
        found += ["string %r (a head or a label)" % w for w in sorted({x.strip() for x in got["strings"]} & (self.heads | self.labels))]
        found += ["identifier %s" % w for w in sorted(got["idents"]) if re.fullmatch(r"ORE_\w+|ore[A-Z][\w$]*", w)]
        self.assertEqual(found, [], "the table component names a column (NP-R47)")
        # the check sees the component: its builders and its spec's members are there
        for fn in ("otabHeads", "otabCell", "otabRow", "otabTable", "otabOrder"):
            self.assertIn("function %s(" % fn, self.parts["component"])
        self.assertTrue({"columns", "key", "head", "cell", "line2"} <= got["props"], sorted(got["props"]))

    def test_the_cells_fields_are_read_only_by_the_columns(self):
        own = sorted(self.fields - set(PICKER_NAMES))
        self.assertTrue({"refine", "found_text", "tier_rank", "top_rocks"} <= set(own), own)
        self.assertIn("crafts", self.fields, "the ore columns read crafts (the blueprint table reads picks.crafts: PICKER_NAMES)")
        self.assertIn("sell", self.fields, "the ore columns read sell (the goods table reads its own: PICKER_NAMES)")
        picker = self.parts["picker"]
        self.assertEqual([w for w in own if re.search(r"(?<![\w$])%s(?![\w$])" % re.escape(w), picker)], [],
                         "a catalog row's field read in the picker outside the ore columns (NP-R47)")
        rest = self.parts["rest"]
        self.assertEqual([w for w in CATALOG_ONLY if re.search(r"(?<![\w$])%s(?![\w$])" % w, rest)], [],
                         "a name only the ore catalog carries, in app.js outside the ore columns (NP-R47)")
        for w in CATALOG_ONLY:
            self.assertIn(w, self.fields, "the ore columns read %s" % w)


def call_args(js, start):
    """The arguments of the call whose `(` is at `start`, split at the top level: brackets and
    string literals are stepped over."""
    args, depth, i, cur, quote = [], 0, start + 1, "", None
    while i < len(js):
        c = js[i]
        if quote:
            cur += c
            if c == "\\":
                cur += js[i + 1]
                i += 1
            elif c == quote:
                quote = None
        elif c in "\"'`":
            quote = c
            cur += c
        elif c in "([{":
            depth += 1
            cur += c
        elif c in ")]}":
            if depth == 0:
                args.append(cur.strip())
                return args
            depth -= 1
            cur += c
        elif c == "," and depth == 0:
            args.append(cur.strip())
            cur = ""
        else:
            cur += c
        i += 1
    raise AssertionError("an unclosed call at %d" % start)


class Leads(unittest.TestCase):
    """The leads (plan T390 §5, stages W1 and W2): every call of lead() names a role of LEADS, and the
    stylesheet clamps a lead to the lines fitText() can write, 1 to 4, and to no other number; the
    sentences (the next step, the current objective) are leads, the grow-back runs once at the end of
    the height pass, and the two row texts that gained lines (TY-R9, TY-R11) have them."""

    def setUp(self):
        self.js = strip_js_comments(read("app.js"))
        self.css = strip_css_comments(read("style.css"))

    def roles(self):
        m = re.search(r"const LEADS = Object\.freeze\(\{(.*?)\}\);", self.js, re.S)
        self.assertIsNotNone(m, "app.js has LEADS")
        return set(re.findall(r"^\s*(\w+)\s*:\s*\{\s*floor:", m.group(1), re.M))

    def test_every_lead_call_names_a_role_of_leads(self):
        roles = self.roles()
        self.assertEqual(roles, {"name", "sentence", "cell"})
        calls = [m for m in re.finditer(r"(?<![\w$.])lead\s*\(", self.js) if not self.js[:m.start()].rstrip().endswith("function")]
        self.assertGreaterEqual(len(calls), 9, "the three name leads (stage W1), the three next steps and the two current "
                                "objectives (W2), Combat's ship (W3)")
        bad = []
        for m in calls:
            args = call_args(self.js, m.end() - 1)
            role = args[3] if len(args) > 3 else ""
            if not re.fullmatch(r"\"(\w+)\"", role) or role.strip('"') not in roles:
                bad.append("%s: role %s" % (", ".join(args[:2]), role or "(none)"))
        self.assertEqual(bad, [])
        # a made-up call with a role LEADS lacks is caught, and one without a role
        for made_up in ('lead("p", "x", y, "title", 1)', 'lead("p", "x", f(a, b))'):
            args = call_args(made_up, made_up.index("("))
            self.assertFalse(len(args) > 3 and args[3].strip('"') in roles, made_up)

    def test_the_names_are_leads_and_nothing_else_changed_its_builder(self):
        for cls, lines in (("dest__name", "1"), ("refhero__name", "1"), ("place__name", "2")):
            self.assertRegex(self.js, r'lead\("p", "%s", [^\n]*, "name", %s\)' % (cls, lines), cls)
            self.assertIsNone(re.search(r't\("p", "%s"' % cls, self.js), "%s still built by t()" % cls)

    def test_combat_s_ship_name_is_a_lead_of_role_cell(self):
        """Stage W3 (TY-R15): the ship's name in Combat's tally is a lead of the role `cell` (floor `--t-m`,
        one line more than built), built on two lines; nothing builds it with t() any more; the scale's
        tokens the fit reads are the six from `4xl` down to `m`."""
        m = re.search(r"const LEADS = Object\.freeze\(\{(.*?)\}\);", self.js, re.S)
        self.assertRegex(m.group(1), r'cell:\s*\{\s*floor:\s*"m",\s*max:\s*\(built\)\s*=>\s*built\s*\+\s*1\s*\}')
        body = self.js[self.js.index("function vCombat("):]
        body = body[:body.index("\n  function ", 1)]
        self.assertIn('lead("p", "fig__name", d.ship.name, "cell", 2)', body)
        self.assertNotIn('t("p", "fig__name"', self.js)
        tokens = re.search(r"const LEAD_TOKENS = \[([^\]]*)\];", self.js)
        self.assertIsNotNone(tokens, "app.js has LEAD_TOKENS")
        self.assertEqual(re.findall(r'"(\w+)"', tokens.group(1)), ["4xl", "3xl", "2xl", "xl", "l", "m"])

    def test_no_5xl_is_left(self):
        """Stage W3 (TY-R12): no name starts above `--t-4xl`, so `--t-5xl` is gone from the scale: no rule
        uses it and no scope sets it, in the stylesheet or the script (comments included)."""
        for name in ("style.css", "app.js"):
            self.assertNotIn("--t-5xl", read(name), name)
            self.assertNotIn('"5xl"', read(name), name)

    def test_the_stylesheet_clamps_a_lead_to_one_to_four_lines(self):
        got = sorted(int(n) for n in re.findall(r"\.lead\[data-lines=\"(\d+)\"\]", self.css))
        self.assertEqual(sorted(set(got)), [1, 2, 3, 4])
        for n in (2, 3, 4):
            self.assertRegex(self.css, r"\.lead\[data-lines=\"%d\"\]\s*\{\s*-webkit-line-clamp:\s*%d;\s*\}" % (n, n))
        self.assertRegex(self.css, r"\.lead\[data-lines=\"1\"\]\s*\{[^}]*white-space:\s*nowrap")
        # the most lines fitText() can write: a name's max(built, 2), a sentence's built + 1, of the built lines used
        reach = {'"name"': lambda b: max(b, 2), '"sentence"': lambda b: b + 1, '"cell"': lambda b: b + 1}
        most = [reach[a[3]](int(a[4])) for m in re.finditer(r"(?<![\w$.])lead\s*\(", self.js)
                if not self.js[:m.start()].rstrip().endswith("function")
                for a in [call_args(self.js, m.end() - 1)] if len(a) > 4 and a[4].isdigit() and a[3] in reach]
        self.assertGreaterEqual(len(most), 9, "every lead call read")
        self.assertEqual(max(most), 4, "a three-line sentence reaches four")
        self.assertLessEqual(max(most), 4)

    def test_the_sentences_are_leads(self):
        """Stage W2 (TY-R1, R2): the next step on Now, Cargo and Idle, and the current objective of
        every contract card (the compact card's stand-in row too), are three-line sentence leads; the
        objectives that are not current keep t() on two lines."""
        nexts = re.findall(r'lead\("p", "next", ([^,]+), "sentence", 3\)', self.js)
        self.assertEqual(sorted(nexts), sorted(["d.next", "d.lead", "d.next"]), "Now, Cargo and Idle")
        self.assertIsNone(re.search(r't\("p", "next"', self.js), "a next step still built by t()")
        self.assertRegex(self.js, r'st === "now" \? lead\("span", "obj__t", stop \? word\.say : o\.text, "sentence", 3\) : t\("span", "obj__t", o\.text, 2\)')
        self.assertRegex(self.js, r'h\("span", "obj__n", "•"\), lead\("span", "obj__t", c\.current, "sentence", 3\)')
        # stage TR2: the tracker's leading card, its objective a sentence lead built on 2 lines; its
        # number the model's `obj_n` (T456), "•" without one
        self.assertRegex(self.js, r'h\("span", "obj__n", num\(o\.obj_n\) && o\.obj_n > 0 \? two\(o\.obj_n\) : "•"\),\s*'
                                  r'lead\("span", "obj__t", o\.text, "sentence", 2\)')
        # plan T1009 stage B5: the contract the game tracks, its objective (or the words for none)
        self.assertRegex(self.js, r'lead\("span", "obj__t" \+ \(x\.wait \|\| !objective \? " obj__none" : ""\), objective \|\| "No objective shown in the game", "sentence", 3\)')
        self.assertEqual(len(re.findall(r'lead\("span", "obj__t"', self.js)), 4)
        self.assertEqual(len(re.findall(r't\("span", "obj__t"', self.js)), 1, "only the rows that are not current")
        # no renderer (and not contractCard) hides the builder behind a local of that name: vCargo's `lead`
        # did, and its next step threw "This view could not be drawn" until it was renamed `step`; vCombat's
        # is `contractLeads` since W2's review (T409), so a lead() added there later cannot meet it
        names = re.findall(r"^  function (v[A-Z]\w*)\(", self.js, re.M) + ["contractCard"]
        self.assertGreaterEqual(len(names), 10, names)
        for name in ("vNow", "vCargo", "vIdle", "vCombat", "vMission"):
            self.assertIn(name, names)
        for name in names:
            at = self.js.index("function %s(" % name)
            end = self.js.find("\n  function ", at + 1)
            body = self.js[at:end if end > 0 else len(self.js)]
            self.assertIsNone(re.search(r"\b(const|let|var)\s+lead\b|[(,]\s*lead\s*[,)=]", body), "%s shadows lead()" % name)

    def test_the_grow_back_runs_once_at_the_end_of_the_height_pass(self):
        """Stage W2 (TY-R4): growLeads() is called once, in fit(), after the second pass and before
        `is-over` is set, and nowhere else; and it writes a size only as the static floor test allows."""
        calls = [m.start() for m in re.finditer(r"(?<![\w$.])growLeads\s*\(\s*\)", self.js)
                 if not self.js[:m.start()].rstrip().endswith("function")]
        self.assertEqual(len(calls), 1, "called once")
        fit = self.js.index("function fit()")
        end = self.js.index("function fitFigures()")
        at = calls[0]
        self.assertTrue(fit < at < end, "inside fit()")
        # the second pass is putBack() from the unit before the last one dropped, down to the first; since
        # T524 the snug pass calls it again (15bafb4 moved the loop into putBack): the grow-back comes after
        # every call, so no height pass runs after it
        back = self.js.index("const putBack = (from, gainsOnly) => {", fit)
        self.assertLess(back, at)
        self.assertEqual(self.js.index("for (let i = from; i >= 0; i--)", back),
                         self.js.index("\n", back) + len("\n        "), "putBack's first line is the loop down to the first unit")
        second = self.js.index("putBack(dropped.length - 2);", fit)
        calls_back = [m.start() for m in re.finditer(r"(?<![\w$.])putBack\(", self.js[:end]) if m.start() > fit]
        self.assertEqual(len(calls_back), 2, "the second pass and the snug pass")
        over = self.js.index('ui.view.classList.toggle("is-over", overflows());', fit)
        self.assertTrue(second < at < over, "after the second pass, before is-over is set")
        self.assertTrue(all(c < at for c in calls_back), "after the snug pass too: no height pass after the grow-back")
        self.assertEqual(self.js.count('ui.view.classList.toggle("is-over"'), 1)
        body = self.js[self.js.index("function growLeads()"):self.js.index("function wholeLead(")]
        self.assertIn("overflows()", body, "a step is kept only while the view does not overflow")
        for m in re.finditer(r"\.style\.fontSize\s*=\s*([^;\n]+)", body):
            v = m.group(1).strip()
            self.assertTrue(v == '""' or v.startswith("Math.max(18,"), v)

    def test_a_leg_s_reason_takes_two_lines_and_now_s_here_line_four(self):
        """Stage W2: `.leg__why` takes up to two lines (TY-R9); Now's "Here" line up to four, with a
        `.clamp4` rule beside `.clamp3` (TY-R11); the activity views' "Next" line stays on two."""
        self.assertRegex(self.js, r'g\.why \? t\("p", "leg__why", g\.why, 2\) : null')
        self.assertRegex(self.js, r'h\("span", "cap", "Here"\), t\("span", "", d\.do, 4\)')
        self.assertRegex(self.js, r'h\("span", "cap", "Next"\), t\("span", "", d, 2\)')
        self.assertRegex(self.css, r"\.clamp2, \.clamp3, \.clamp4\s*\{[^}]*display:\s*-webkit-box[^}]*\}")
        self.assertRegex(self.css, r"\.clamp4\s*\{\s*-webkit-line-clamp:\s*4;\s*\}")
        # every t() with a literal line count has its clamp rule
        counts = set()
        for m in re.finditer(r"(?<![\w$.])t\s*\(", self.js):
            if self.js[:m.start()].rstrip().endswith("function"):
                continue
            a = call_args(self.js, m.end() - 1)
            if len(a) > 3 and a[3].isdigit():
                counts.add(int(a[3]))
        self.assertIn(4, counts, "the Here line's four")
        for n in sorted(counts - {1}):
            self.assertRegex(self.css, r"\.clamp%d\s*\{\s*-webkit-line-clamp:\s*%d;\s*\}" % (n, n), "t(..., %d)" % n)


class ContractTracker(unittest.TestCase):
    """Stage TR2 (rulings U75, U76, U80): the page places the
    tracker's words and makes none. Its behavior in the browser is test_page_browser.ContractsInTheBrowser."""

    @classmethod
    def setUpClass(cls):
        cls.js = strip_js_comments(read("app.js"))
        cls.literals = [s.strip() for s in string_literals(cls.js)]
        start = cls.js.index("const TRK_JOIN")
        cls.tracker = cls.js[start:cls.js.index("const RENDERERS", start)]

    def test_no_est_put_before_a_figure(self):
        # "est." is the model's, inside its pay text; the page's one caption is "est.:" before the source
        said = [s for s in string_literals(self.js) if "est." in s]
        self.assertEqual(sorted(set(said)), ["est.: "], "only the source's caption says est.")

    def test_no_word_of_the_model_stands_in_app_js(self):
        # U76 (the two lines for no open objective) and U80 (the strong words and the end words come from keys)
        for word in ("Unlawful", "Not soloable", "Complete", "Failed", "No objective in the log yet",
                     "No open objective in the log", "Lawful", "Abandoned", "Withdrawn"):
            self.assertNotIn(word, self.literals, word)

    def test_no_class_made_from_a_model_value(self):
        # U80: a class is a literal, or a choice between literals; never a literal joined to a value of the model
        for m in re.finditer(r'"([\w -]*)"\s*\+\s*[^\s(]', self.tracker):
            self.assertNotRegex(m.group(1), r"(?:--|__)", "a class joined to a value: %s" % m.group(0))

    def test_the_head_s_count_is_a_lead(self):
        # PG-15 (review T453, finding 2): the head's count is a view's main words, a lead of role "name", never t()
        self.assertRegex(self.tracker, r'lead\("p", "trk__count", [^\n]*"name", 1\)')
        self.assertNotRegex(self.tracker, r'\bt\("p", "trk__count"')

    def test_the_view_is_listed_after_mission_with_the_flag(self):
        # U75: the desk panel's "Show a view" is drawn from VIEW_LIST
        self.assertRegex(self.js, r'\["mission", "Mission", "doc"\], \["contracts", "Contracts", "flag"\]')
        self.assertRegex(self.js, r"contracts: vContracts")


if __name__ == "__main__":
    unittest.main()

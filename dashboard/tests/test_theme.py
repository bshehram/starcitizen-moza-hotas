"""The base color's derivation, pure (design/theme/THEME.md, "Tests that must exist"): what
`theme.parse_base` accepts and refuses, and that it never raises; `derive` against the vector
table, exactly; `sheet` and its revisions; a sweep of the color wheel against every contrast and
distance floor of "The numbers, checked"; the status colors the same as the stylesheet's; and
the module the same as THEME.md's reference module, its source named.

No file but style.css and THEME.md is read, no browser, no clock."""
import colorsys
import re
import unittest

import scdash_testlib as lib
from scdash import theme

STYLE = lib.DASHBOARD / "web" / "style.css"
DERIVED = ("--c-bg", "--c-pane", "--c-pane-2", "--c-term", "--c-line", "--c-line-2", "--c-br", "--c-text",
           "--c-term-text", "--c-text-2", "--c-text-3", "--c-accent", "--c-accent-dim")
FIXED = ("--c-ok", "--c-warn", "--c-bad", "--c-warn-tint", "--c-bad-tint", "--c-bad-hatch", "--c-bad-hatch-2",
         "--c-fail-feed", "--c-fail-pane", "--c-fail-line", "--c-on-bad", "--c-claude")

# THEME.md, "Vectors": derive() must return exactly these (the tokens in DERIVED's order), and
# sheet() of the tokens the revision.  base: (hue, sat, pale, rev, tokens)
VECTORS = {
    (0, 0, 255): (264.1, 1.0, 0.0, "r555fe09dd6ba", (
        "#070A0F", "#0C1017", "#11161E", "#090C13", "#1B212D", "#2A3345", "#525F78",
        "#E7EBF3", "#D6DBE5", "#AEB7C7", "#98A2B6", "#83ABFF", "#3E4E6F")),
    (0, 255, 0): (142.5, 1.0, 0.656, "r9ca5d806a4df", (
        "#070B07", "#0B110A", "#101710", "#090E08", "#1A2419", "#283727", "#4F644D",
        "#E6EDE5", "#D5DDD4", "#ACBAAB", "#96A695", "#B5E4B1", "#395536")),
    (255, 0, 0): (29.2, 1.0, 0.812, "raf508df1ee1c", (
        "#0F0807", "#170D0C", "#1E1311", "#120B09", "#2D1D1B", "#442D2A", "#775752",
        "#F3E9E7", "#E5D8D6", "#C7B1AE", "#B69C98", "#FFCFC7", "#6D433C")),
    (255, 255, 255): (None, 0.0, 0.0, "r2c9fa0bd5f6a", (
        "#0A0A0A", "#101010", "#161616", "#0C0C0C", "#212121", "#333333", "#5E5E5E",
        "#EBEBEB", "#DBDBDB", "#B6B6B6", "#A2A2A2", "#46D3E6", "#1D5560")),
    (255, 255, 0): (109.8, 1.0, 0.844, "r16c176a6c7ff", (
        "#0A0A05", "#101008", "#16160C", "#0D0D06", "#222214", "#333420", "#5F6043",
        "#EBECE3", "#DBDCD1", "#B6B8A5", "#A2A48E", "#DFE1AB", "#4F5028")),
    (255, 128, 0): (53.0, 1.0, 0.875, "r87f2a0baa118", (
        "#0E0906", "#160E09", "#1D140E", "#120B07", "#2B1E16", "#422F23", "#745948",
        "#F2E9E4", "#E4D9D2", "#C5B3A8", "#B39E91", "#FFD5BC", "#69462F")),
    (0, 255, 255): (194.8, 1.0, 0.312, "rbe73386393db", (
        "#050B0B", "#061211", "#0A1818", "#050E0E", "#112424", "#1B3737", "#3E6565",
        "#E2EDED", "#D0DEDD", "#A3BBBA", "#8BA7A7", "#66DFDE", "#1B5656")),
    (128, 128, 255): (280.1, 0.498, 0.0, "rb37956f4f33c", (
        "#09090C", "#0F0F13", "#15151A", "#0C0C0F", "#202127", "#31323C", "#5C5E6B",
        "#EAEBEF", "#DADAE0", "#B4B6BF", "#A0A1AC", "#9FA4FF", "#484B6F")),
}

# THEME.md: "The whole sheet for `0,0,255`, one line and a line feed, 272 bytes".
SHEET_0_0_255 = (
    ":root{--theme-rev:r555fe09dd6ba;--c-bg:#070A0F;--c-pane:#0C1017;--c-pane-2:#11161E;--c-term:#090C13;"
    "--c-line:#1B212D;--c-line-2:#2A3345;--c-br:#525F78;--c-text:#E7EBF3;--c-term-text:#D6DBE5;"
    "--c-text-2:#AEB7C7;--c-text-3:#98A2B6;--c-accent:#83ABFF;--c-accent-dim:#3E4E6F;}\n")

ACCEPTED = {
    "0,0,255": (0, 0, 255), "0, 0, 255": (0, 0, 255), "0 0 255": (0, 0, 255), "000,000,255": (0, 0, 255),
    "0 , 0 ,255": (0, 0, 255), "0,  0  255": (0, 0, 255), " \t0,0,255\t ": (0, 0, 255),
    "rgb(0, 0, 255)": (0, 0, 255), "RGB(0,0,255)": (0, 0, 255), "Rgb( 0 0 255 )": (0, 0, 255),
    " rgb(\t12,34,56\t) ": (12, 34, 56),
    "#0000FF": (0, 0, 255), "#0000ff": (0, 0, 255), "#7fFf00": (127, 255, 0),
    "255,255,255": (255, 255, 255), "0,0,0": (0, 0, 0), "1,2,3": (1, 2, 3),
}
ACCEPTED_LISTS = {(0, 0, 255): (0, 0, 255), (255, 0, 7): (255, 0, 7)}

REFUSED = [
    "256,0,0", "0,0,256", "-1,0,0", "0,-0,255", "+1,0,0", "1000,0,0", "0255,0,0",
    "0.5,0,255", "0,0,255.0", "1e2,0,0", "0x10,0,0",
    "50%,0,0", "0%,0%,100%",
    "blue", "Blue", "transparent",
    "0000FF", "#00F", "#0000F", "#0000FFF", "#0000FF00", "# 0000FF", "##0000FF", "#00 00FF",
    "0,0", "0", "", " ", "0,0,255,0", "rgb()", "rgb(0,0)", "rgba(0,0,255,1)", "rgb(0,0,255", "rgb 0,0,255",
    "rgb((0,0,255))", "hsl(240,100%,50%)",
    "0;0;255", "0/0/255", "0|0|255", "0,,0,255", ",0,0,255", "0,0,255,", "0-0-255",
    "0\n0\n255", "0,0,\n255", "0,0,255\n", "0\r0\r255", "0,0 255", " 0,0,255", "0,0,255 ",
    "٠,٠,٢٥٥", "０,０,２５５", "०,०,२५५",
    "x" * 33, " " * 26 + "0,0,255",
]
REFUSED_OTHER = [
    [0, 0, 256], [-1, 0, 0], [0, 0, 255.0], [0.0, 0, 255], [True, 0, 0], [0, 0, False], [0, 0], [0, 0, 255, 0], [],
    ["0", "0", "255"], [[0], 0, 255], [None, 0, 0], [float("nan"), 0, 0], [float("inf"), 0, 0],
    None, True, False, 255, 0, 1.5, float("nan"), {}, {"base": "0,0,255"}, {"r": 0, "g": 0, "b": 255},
    b"0,0,255", bytearray(b"0,0,255"), {0, 255}, frozenset(), object(), range(3), iter([0, 0, 255]),
]


def deep(n):
    v = [0, 0, 255]
    for _ in range(n):
        v = [v, 0, 0]
    return v


def short(value):
    """A failure message's name for a value: repr() itself raises on a list nested 100,000 deep."""
    try:
        return repr(value)[:60]
    except RecursionError:
        return "a %s nested too deep to print" % type(value).__name__


class ParseBase(unittest.TestCase):
    def test_every_accepted_form_gives_the_three_numbers(self):
        for text, want in ACCEPTED.items():
            self.assertEqual(theme.parse_base(text), want, repr(text))
        for lst, want in ACCEPTED_LISTS.items():
            self.assertEqual(theme.parse_base(list(lst)), want, lst)
            self.assertEqual(theme.parse_base(lst), want, lst)

    def test_every_refused_form_is_refused(self):
        for text in REFUSED:
            self.assertIsNone(theme.parse_base(text), repr(text))
        for value in REFUSED_OTHER:
            self.assertIsNone(theme.parse_base(value), short(value))

    def test_it_never_raises(self):
        hostile = [deep(100_000), [deep(10), 0, 0], "a" * 1_000_000, "0," * 500_000, "rgb(" * 10_000,
                   "#" + "F" * 1_000_000, "\ud800,0,0", "0,0,\udfff", "9" * 1_000_000 + ",0,0",
                   [10 ** 400, 0, 0], [2 ** 64, 0, 0], ["\ud800", 0, 0]]
        for value in hostile + REFUSED_OTHER:
            try:
                out = theme.parse_base(value)
            except Exception as e:                     # noqa: BLE001
                self.fail("parse_base raised %s for %s" % (e.__class__.__name__, short(value)))
            self.assertIsNone(out, short(value))

    def test_digits_are_ascii_only(self):
        """`\\d` and int() accept the digits of every script: the parser uses [0-9]."""
        self.assertEqual(int("٢٥٥"), 255, "Python reads Arabic-Indic digits as a number")
        self.assertIsNone(theme.parse_base("٠,٠,٢٥٥"))


class Derive(unittest.TestCase):
    def test_the_vector_table_exactly(self):
        for base, (hue, sat, pale, rev, tokens) in VECTORS.items():
            got = theme.derive(base)
            self.assertEqual(got["tokens"], dict(zip(DERIVED, tokens)), base)
            self.assertEqual(tuple(got["tokens"]), DERIVED, "the tokens' order, %s" % (base,))
            self.assertEqual((got["hue"], got["sat"], got["pale"]), (hue, sat, pale), base)
            self.assertEqual(got["base"], "%d,%d,%d" % base)

    def test_the_equalities_under_the_table(self):
        blue = theme.derive((0, 0, 255))
        self.assertEqual(theme.derive((0, 0, 64))["tokens"], blue["tokens"], "brightness is ignored")
        self.assertEqual(theme.sheet(theme.derive((0, 0, 64))["tokens"])[0], VECTORS[(0, 0, 255)][3])
        white = theme.derive((255, 255, 255))
        for base in ((0, 0, 0), (128, 128, 128), (200, 200, 210), (235, 235, 255)):
            d = theme.derive(base)
            self.assertEqual(d["tokens"], white["tokens"], base)
            self.assertIsNone(d["hue"], base)
            self.assertEqual(d["sat"], 0.0, base)
        d = theme.derive((230, 230, 255))                # saturation 0.098: a hue again
        self.assertIsNotNone(d["hue"])
        self.assertEqual(d["tokens"]["--c-accent"], "#A9A3FF")
        self.assertEqual(white["tokens"]["--c-accent"], theme.DARK.own_accent)

    def test_the_same_input_gives_the_same_output(self):
        for base in VECTORS:
            self.assertEqual(theme.derive(base), theme.derive(base), base)
            self.assertEqual(theme.derive(base), theme.derive(base, theme.DARK), base)
            self.assertEqual(theme.derive(list(base)), theme.derive(base), base)


class Sheet(unittest.TestCase):
    def test_the_revisions_of_the_table(self):
        for base, (hue, sat, pale, rev, tokens) in VECTORS.items():
            got, text = theme.sheet(theme.derive(base)["tokens"])
            self.assertEqual(got, rev, base)
            self.assertRegex(got, r"^r[0-9a-f]{12}$")
            self.assertTrue(text.startswith(":root{--theme-rev:%s;" % rev), base)

    def test_the_whole_sheet_for_the_default(self):
        rev, text = theme.sheet(theme.derive(theme.DEFAULT_BASE)["tokens"])
        self.assertEqual(text, SHEET_0_0_255)
        self.assertEqual(len(text.encode("ascii")), 272)

    def test_the_same_tokens_give_the_same_revision_and_others_another(self):
        tokens = theme.derive((0, 255, 0))["tokens"]
        self.assertEqual(theme.sheet(dict(tokens)), theme.sheet(tokens))
        other = dict(tokens, **{"--c-accent": "#B5E4B2"})
        self.assertNotEqual(theme.sheet(other)[0], theme.sheet(tokens)[0])
        revs = {theme.sheet(theme.derive(b)["tokens"])[0] for b in VECTORS}
        self.assertEqual(len(revs), len(VECTORS), "eight bases, eight revisions")


def wheel():
    """THEME.md's sweep: the HSV wheel at full value, every 2 degrees at four saturations, plus
    black, white and a gray."""
    out = [(0, 0, 0), (255, 255, 255), (128, 128, 128)]
    for s in (1.0, 0.5, 0.2, 0.09):
        for deg in range(0, 360, 2):
            r, g, b = colorsys.hsv_to_rgb(deg / 360.0, s, 1.0)
            out.append(tuple(int(round(v * 255)) for v in (r, g, b)))
    return out


# "The numbers, checked": (token, on, at least). Contrast is symmetric, so `--c-bg` on the accent
# (a number on an accent badge) is a row of its own only for the reader.
FLOORS = [(t, g, lo) for t, lo in (("--c-text", 15.0), ("--c-text-2", 8.8), ("--c-text-3", 7.0),
                                    ("--c-accent", 7.5))
          for g in ("--c-bg", "--c-pane", "--c-pane-2", "--c-term")] + [
    ("--c-term-text", "--c-term", 13.5), ("--c-bg", "--c-accent", 7.5), ("--c-br", "--c-bg", 3.0)]


class Sweep(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = [(base, theme.derive(base)) for base in wheel()]

    def test_the_sweep_covers_the_wheel(self):
        self.assertEqual(len(self.results), 723)
        hues = {round(d["hue"]) for b, d in self.results if d["hue"] is not None}
        self.assertGreater(len(hues), 300, "the sweep reaches nearly every whole degree of hue")

    def test_every_token_is_a_hex_color_and_only_the_13_come_back(self):
        for base, d in self.results:
            self.assertEqual(tuple(d["tokens"]), DERIVED, base)
            self.assertFalse(set(d["tokens"]) & set(FIXED), base)
            for name, value in d["tokens"].items():
                self.assertRegex(value, r"^#[0-9A-F]{6}$", (base, name))

    def test_every_contrast_floor(self):
        for base, d in self.results:
            tok = {k: theme.hex_rgb(v) for k, v in d["tokens"].items()}
            for a, b, lo in FLOORS:
                c = theme.contrast(tok[a], tok[b])
                self.assertGreaterEqual(c, lo, "%s on %s at %s: %.3f" % (a, b, base, c))

    def test_the_accent_keeps_its_distance_from_every_status_color(self):
        for base, d in self.results:
            acc = theme.hex_rgb(d["tokens"]["--c-accent"])
            for k, hexv in theme.DARK.status.items():
                dist = theme.distance(acc, theme.hex_rgb(hexv))
                self.assertGreaterEqual(dist, theme.DARK.floor[k], "accent to %s at %s: %.3f" % (k, base, dist))

    def test_no_body_token_strays_from_its_luminance(self):
        for base, d in self.results:
            for name, y, c in theme.DARK.body:
                got = theme.luminance(theme.hex_rgb(d["tokens"][name]))
                self.assertLessEqual(abs(got - y) / y, 0.06, "%s at %s: %.5f for %.5f" % (name, base, got, y))


def root_block(css):
    """The custom properties of the stylesheet's first `:root` block: name -> value."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    m = re.search(r":root\s*\{([^}]*)\}", css)
    return {k: v.strip() for k, v in re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", m.group(1))} if m else {}


class StatusColors(unittest.TestCase):
    def test_the_status_colors_are_the_stylesheet_s(self):
        root = root_block(STYLE.read_text(encoding="utf-8"))
        self.assertEqual(set(theme.DARK.status), {"ok", "warn", "bad"})
        for key, token in (("ok", "--c-ok"), ("warn", "--c-warn"), ("bad", "--c-bad")):
            self.assertEqual(root.get(token, "").upper(), theme.DARK.status[key].upper(), token)


class TheReferenceModule(unittest.TestCase):
    def test_theme_py_is_theme_md_s_reference_module(self):
        """THEME.md says scdash/theme.py is its reference module as it is (the vectors under it are
        exact): the two stay one text, comments included, so a change is made in both."""
        md = (lib.DASHBOARD / "design" / "theme" / "THEME.md").read_text(encoding="utf-8")
        block = re.search(r"```python\r?\n(.*?)```", md.split("### The reference module", 1)[1], re.S).group(1)
        module = (lib.DASHBOARD / "scdash" / "theme.py").read_text(encoding="utf-8")
        self.assertEqual(module.replace("\r\n", "\n"), block.replace("\r\n", "\n"))

    def test_the_oklab_source_is_named(self):
        """The OKLab coefficients are Björn Ottosson's, public domain: named beside them (the review,
        T034, asked for the line; no license to carry)."""
        import inspect
        src = inspect.getsource(theme._lab)
        self.assertIn("Ottosson", src)
        self.assertIn("bottosson.github.io/posts/oklab", src)
        self.assertIn("public domain", src)


if __name__ == "__main__":
    unittest.main()

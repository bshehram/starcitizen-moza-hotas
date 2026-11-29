"""The base color's derivation, pure (design/theme/THEME.md, "Tests that must exist"): what
`theme.parse_base` accepts and refuses, and that it never raises; `derive` against the vector
table, exactly; a sweep of the color wheel against every contrast and distance floor of "The
numbers, checked"; the status colors the same as the stylesheet's; and the module the same as
THEME.md's reference module but for what the light look added, its source named.

The light look (design/settings/SETTINGS.md, "Appearance", and its S1 tests): every luminance of
`LIGHT` the mirror of the dark one's; the status inks and the look's own accent their `fit`;
`derive(base, LIGHT)` against its vector table, exactly; the same sweep with `LIGHT`, the inks
included; and `sheet`, which writes both looks as light-dark() pairs under a color-scheme, with its
three revisions and the dark sheet for 0,0,255 byte for byte.

No file but style.css and THEME.md is read, no browser, no clock."""
import colorsys
import hashlib
import math
import re
import unittest

import scdash_testlib as lib
from scdash import theme

STYLE = lib.DASHBOARD / "web" / "style.css"
DERIVED = ("--c-bg", "--c-pane", "--c-pane-2", "--c-term", "--c-line", "--c-line-2", "--c-br", "--c-text",
           "--c-term-text", "--c-text-2", "--c-text-3", "--c-accent", "--c-accent-dim")
FIXED = ("--c-ok", "--c-warn", "--c-bad", "--c-warn-tint", "--c-bad-tint", "--c-bad-hatch", "--c-bad-hatch-2",
         "--c-fail-feed", "--c-fail-pane", "--c-fail-line", "--c-on-bad", "--c-claude")

# THEME.md, "Vectors": derive() must return exactly these (the tokens in DERIVED's order).
# base: (hue, sat, pale, rev, tokens). `rev` is THEME.md's revision of the one-look sheet, which the
# light look replaced (SETTINGS.md, "The sheet's text, exactly"): kept for the record, not tested.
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

# SETTINGS.md, "Vectors": derive(base, LIGHT) must return exactly these, with the status inks the
# user picked (4.6:1, 2026-11-28): its "--c-accent, lighter inks" and "pale, lighter inks" rows.
# base: (pale, tokens)
LIGHT_VECTORS = {
    (0, 0, 255): (0.0, (
        "#EFF4FC", "#E9EFFB", "#E3EAF7", "#EDF2FC", "#D4DDEE", "#BAC5DC", "#7E8CA7",
        "#12151A", "#1F232A", "#363D4B", "#444C5E", "#002BCE", "#8DA0C6")),
    (0, 255, 0): (0.0, (
        "#EFF5EE", "#E8F2E7", "#E2EDE1", "#ECF4EB", "#D3E0D1", "#B8CAB6", "#7B9179",
        "#111611", "#1E241E", "#354034", "#425040", "#005300", "#89A885")),
    (255, 0, 0): (0.219, (
        "#FCF1EF", "#FBECE9", "#F7E6E3", "#FCEFED", "#EED8D4", "#DBBEB9", "#A6837D",
        "#1A1312", "#2A201F", "#4B3936", "#5D4743", "#81110A", "#C4948C")),
    (255, 255, 255): (0.0, (
        "#F3F3F3", "#EFEFEF", "#EAEAEA", "#F2F2F2", "#DDDDDD", "#C5C5C5", "#8B8B8B",
        "#141414", "#232323", "#3D3D3D", "#4C4C4C", "#00458B", "#87A2C5")),
    (255, 255, 0): (0.0, (
        "#F4F4EB", "#EFF0E3", "#EAEBDC", "#F2F2E8", "#DDDECB", "#C5C7AE", "#8C8D6F",
        "#15150F", "#23231B", "#3E3E2F", "#4D4D3A", "#494900", "#A1A277")),
    (255, 128, 0): (0.062, (
        "#FBF2ED", "#F9EDE5", "#F5E7DF", "#FAF0EA", "#EBD9CE", "#D8C0B2", "#A28574",
        "#191310", "#29211C", "#493A31", "#5B483D", "#6F3401", "#C0977E")),
    (0, 255, 255): (0.0, (
        "#EAF6F5", "#E2F2F2", "#DBEDED", "#E7F4F4", "#CAE1E1", "#ABCBCA", "#6A9292",
        "#0E1616", "#1A2524", "#2C4141", "#375150", "#004F4F", "#70AAA9")),
    (128, 128, 255): (0.0, (
        "#F3F3F8", "#EEEFF5", "#E8E9F0", "#F1F1F7", "#DBDCE5", "#C3C4D0", "#888A99",
        "#141417", "#222226", "#3C3D44", "#4A4C55", "#450ED0", "#999DC6")),
}

# SETTINGS.md, "The sheet's text, exactly": the revisions for 0,0,255 under each appearance, and
# the dark sheet, 550 bytes.
REVS_0_0_255 = {"dark": "r0f89c01b895e", "light": "rbc6f05658c14", "system": "r5479b5c9e9fa"}
SHEET_0_0_255 = (
    ":root{--theme-rev:r0f89c01b895e;color-scheme:dark;--c-bg:light-dark(#EFF4FC,#070A0F);"
    "--c-pane:light-dark(#E9EFFB,#0C1017);--c-pane-2:light-dark(#E3EAF7,#11161E);--c-term:light-dark(#EDF2FC,#090C13);"
    "--c-line:light-dark(#D4DDEE,#1B212D);--c-line-2:light-dark(#BAC5DC,#2A3345);--c-br:light-dark(#7E8CA7,#525F78);"
    "--c-text:light-dark(#12151A,#E7EBF3);--c-term-text:light-dark(#1F232A,#D6DBE5);"
    "--c-text-2:light-dark(#363D4B,#AEB7C7);--c-text-3:light-dark(#444C5E,#98A2B6);"
    "--c-accent:light-dark(#002BCE,#83ABFF);--c-accent-dim:light-dark(#8DA0C6,#3E4E6F);}\n")


def both(base):
    """The dark and the light tokens of one base, as sheet() takes them."""
    return theme.derive(base)["tokens"], theme.derive(base, theme.LIGHT)["tokens"]


def hue_of(hex_color):
    _, a, b = theme._lab(theme._lin(theme.hex_rgb(hex_color)))
    return math.degrees(math.atan2(b, a)) % 360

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
        self.assertEqual(theme.sheet(*both((0, 0, 64)), "dark")[0], REVS_0_0_255["dark"])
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
    """SETTINGS.md, "The sheet's text, exactly": `:root{--theme-rev:<rev>;`, color-scheme, the 13
    tokens in the dark record's order as light-dark(<light>,<dark>), `}` and a line feed; the
    revision of the declarations after --theme-rev."""

    def test_the_revisions_and_the_dark_sheet_for_the_default(self):
        for appearance, rev in REVS_0_0_255.items():
            got, text = theme.sheet(*both(theme.DEFAULT_BASE), appearance)
            self.assertEqual(got, rev, appearance)
            self.assertTrue(text.startswith(":root{--theme-rev:%s;" % rev), appearance)
        rev, text = theme.sheet(*both(theme.DEFAULT_BASE), "dark")
        self.assertEqual(text, SHEET_0_0_255)
        self.assertEqual(len(text.encode("ascii")), 550)

    def test_each_appearance_writes_its_color_scheme(self):
        want = {"dark": "dark", "light": "light", "system": "light dark"}
        self.assertEqual(theme.SCHEMES, want)
        self.assertEqual(theme.APPEARANCES, ("dark", "light", "system"))
        for appearance, scheme in want.items():
            text = theme.sheet(*both((0, 255, 0)), appearance)[1]
            self.assertIn(";color-scheme:%s;--c-bg:" % scheme, text, appearance)
            self.assertEqual(text.count("color-scheme:"), 1)

    def test_every_token_is_a_pair_of_the_two_looks(self):
        for base in VECTORS:
            dark, light = both(base)
            for appearance in theme.APPEARANCES:
                rev, text = theme.sheet(dark, light, appearance)
                self.assertRegex(rev, r"^r[0-9a-f]{12}$")
                self.assertTrue(text.endswith("}\n") and text.count("\n") == 1, base)
                pairs = re.findall(r"(--c-[\w-]+):light-dark\((#[0-9A-F]{6}),(#[0-9A-F]{6})\);", text)
                self.assertEqual([n for n, _, _ in pairs], list(DERIVED), "the dark record's order")
                self.assertEqual({n: d for n, _, d in pairs}, dark, "the dark halves are derive(base)")
                self.assertEqual({n: lt for n, lt, _ in pairs}, light, "the light halves are derive(base, LIGHT)")
                body = text[len(":root{--theme-rev:%s;" % rev):-2]
                self.assertEqual(rev, "r" + hashlib.sha256(body.encode("ascii")).hexdigest()[:12])
                self.assertEqual(text.count(" "), 1 if appearance == "system" else 0, "no spaces but light dark's")

    def test_three_appearances_give_three_revisions_and_other_tokens_another(self):
        for base in VECTORS:
            revs = {theme.sheet(*both(base), a)[0] for a in theme.APPEARANCES}
            self.assertEqual(len(revs), 3, base)
        dark, light = both((0, 255, 0))
        self.assertEqual(theme.sheet(dict(dark), dict(light), "light"), theme.sheet(dark, light, "light"))
        self.assertNotEqual(theme.sheet(dict(dark, **{"--c-accent": "#B5E4B2"}), light, "dark")[0],
                            theme.sheet(dark, light, "dark")[0], "a dark half")
        self.assertNotEqual(theme.sheet(dark, dict(light, **{"--c-accent": "#005301"}), "dark")[0],
                            theme.sheet(dark, light, "dark")[0], "a light half, under the dark look too")
        revs = {theme.sheet(*both(b), "dark")[0] for b in VECTORS}
        self.assertEqual(len(revs), len(VECTORS), "eight bases, eight revisions")


class LightRecord(unittest.TestCase):
    """SETTINGS.md, "The light record": the dark look mirrored in contrast around the ground."""

    @staticmethod
    def mirror(y):
        return theme.MIRROR_K / (y + 0.05) - 0.05

    def test_each_luminance_is_the_mirror_of_the_dark_one(self):
        self.assertAlmostEqual(theme.MIRROR_K, 0.050255, places=9)
        self.assertEqual([n for n, _, _ in theme.LIGHT.body], [n for n, _, _ in theme.DARK.body])
        for (name, y, c), (_, yl, cl) in zip(theme.DARK.body, theme.LIGHT.body):
            self.assertLessEqual(abs(self.mirror(y) - yl), 0.00006, name)
            self.assertEqual(cl, c, "%s: the same chroma" % name)
        for dark, light in (("accent_y_min", "accent_y_max"), ("accent_y_min", "accent_y_min"),
                            ("pale_y", "pale_y"), ("accent_dim_y", "accent_dim_y")):
            self.assertLessEqual(abs(self.mirror(getattr(theme.DARK, dark)) - getattr(theme.LIGHT, light)), 0.00006, light)

    def test_the_chosen_ones_are_pinned(self):
        self.assertEqual(theme.LIGHT.body[0], ("--c-bg", 0.9000, 0.012))
        self.assertEqual(theme.LIGHT.accent_c, 0.250)
        self.assertEqual((theme.INK_Y, theme.INK_C), (0.1390, 0.25))
        self.assertEqual((theme.LIGHT.pale_c, theme.LIGHT.pale_steps, theme.LIGHT.accent_dim_c), (0.060, 32, 0.060))
        self.assertEqual(theme.LIGHT.floor, theme.DARK.floor, "one rule in both looks")

    def test_the_inks_and_the_look_s_own_accent_are_their_fit(self):
        self.assertEqual(theme.LIGHT.status, {"ok": "#007845", "warn": "#905E00", "bad": "#D30013"})
        hexs = lambda rgb: "#%02X%02X%02X" % rgb      # noqa: E731
        for k, fixed in theme.DARK.status.items():
            self.assertEqual(hexs(theme.fit(theme.INK_Y, theme.INK_C, hue_of(fixed))), theme.LIGHT.status[k], k)
        self.assertEqual(hexs(theme.fit(0.0617, 0.25, 255)), theme.LIGHT.own_accent)
        self.assertEqual(hexs(theme.fit(0.3488, 0.06, 255)), theme.LIGHT.own_accent_dim)
        self.assertEqual((theme.LIGHT.own_accent, theme.LIGHT.own_accent_dim), ("#00458B", "#87A2C5"))


class DeriveLight(unittest.TestCase):
    def test_the_vector_table_exactly(self):
        for base, (pale, tokens) in LIGHT_VECTORS.items():
            got = theme.derive(base, theme.LIGHT)
            self.assertEqual(got["tokens"], dict(zip(DERIVED, tokens)), base)
            self.assertEqual(tuple(got["tokens"]), DERIVED, base)
            self.assertEqual(got["pale"], pale, base)
            dark = theme.derive(base)
            self.assertEqual((got["hue"], got["sat"], got["base"]), (dark["hue"], dark["sat"], dark["base"]), base)

    def test_the_equalities_under_the_table(self):
        L = theme.LIGHT
        self.assertEqual(theme.derive((0, 0, 64), L)["tokens"], theme.derive((0, 0, 255), L)["tokens"])
        white = theme.derive((255, 255, 255), L)["tokens"]
        for base in ((0, 0, 0), (128, 128, 128), (200, 200, 210), (235, 235, 255)):
            self.assertEqual(theme.derive(base, L)["tokens"], white, base)
        for base, accent, pale in (((79, 219, 143), "#00522D", 0.0), ((255, 178, 62), "#613E00", 0.031),
                                   ((255, 133, 120), "#830F10", 0.188), ((230, 230, 255), "#5100CD", 0.0)):
            d = theme.derive(base, L)
            self.assertEqual((d["tokens"]["--c-accent"], d["pale"]), (accent, pale), base)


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
    """THEME.md's sweep of the dark look; LightSweep below runs it with LIGHT."""
    LOOK = theme.DARK

    @classmethod
    def setUpClass(cls):
        cls.results = [(base, theme.derive(base, cls.LOOK)) for base in wheel()]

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
            for k, hexv in self.LOOK.status.items():
                dist = theme.distance(acc, theme.hex_rgb(hexv))
                self.assertGreaterEqual(dist, self.LOOK.floor[k], "accent to %s at %s: %.3f" % (k, base, dist))

    def test_no_body_token_strays_from_its_luminance(self):
        for base, d in self.results:
            for name, y, c in self.LOOK.body:
                got = theme.luminance(theme.hex_rgb(d["tokens"][name]))
                self.assertLessEqual(abs(got - y) / y, 0.06, "%s at %s: %.5f for %.5f" % (name, base, got, y))


class LightSweep(Sweep):
    """The same sweep with LIGHT (SETTINGS.md, "The numbers, checked"): every pair at or above its
    floor, the accent as far from each status ink as the dark accent is from each fixed color, and
    the status inks themselves 4.5:1 on the three grounds the page sets marks on (the one
    exception to the page's 7:1 rule for text, the user's pick of 2026-11-28)."""
    LOOK = theme.LIGHT

    def test_the_inks_on_every_ground(self):
        for base, d in self.results:
            for ground in ("--c-bg", "--c-pane", "--c-pane-2"):
                g = theme.hex_rgb(d["tokens"][ground])
                for k, ink in theme.LIGHT.status.items():
                    c = theme.contrast(theme.hex_rgb(ink), g)
                    self.assertGreaterEqual(c, 4.5, "%s ink on %s at %s: %.3f" % (k, ground, base, c))

    def test_the_accent_stays_apart_from_the_text(self):
        """With the 4.6:1 inks the accent hardly ever goes quiet, so it never comes near the text
        (SETTINGS.md: 0.200 at worst over 10,082 bases; 0.090 with the deeper inks)."""
        for base, d in self.results:
            dist = theme.distance(theme.hex_rgb(d["tokens"]["--c-accent"]), theme.hex_rgb(d["tokens"]["--c-text"]))
            self.assertGreaterEqual(dist, 0.200, "accent to text at %s: %.3f" % (base, dist))


def root_block(css):
    """The custom properties of the stylesheet's first `:root` block: name -> value."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    m = re.search(r":root\s*\{([^}]*)\}", css)
    return {k: v.strip() for k, v in re.findall(r"(--[\w-]+)\s*:\s*([^;]+);", m.group(1))} if m else {}


class StatusColors(unittest.TestCase):
    def test_the_status_colors_are_the_stylesheet_s(self):
        """`--c-ok: light-dark(<ink>, <fixed>)` and so on: the dark halves are DARK.status (the
        fixed colors), the light halves LIGHT.status (the inks)."""
        root = root_block(STYLE.read_text(encoding="utf-8"))
        self.assertEqual(set(theme.DARK.status), {"ok", "warn", "bad"})
        self.assertEqual(set(theme.LIGHT.status), {"ok", "warn", "bad"})
        for key, token in (("ok", "--c-ok"), ("warn", "--c-warn"), ("bad", "--c-bad")):
            m = re.fullmatch(r"light-dark\(\s*(#[0-9A-Fa-f]{6})\s*,\s*(#[0-9A-Fa-f]{6})\s*\)", root.get(token, ""))
            self.assertIsNotNone(m, "%s is not a pair: %r" % (token, root.get(token)))
            self.assertEqual(m.group(2).upper(), theme.DARK.status[key].upper(), token)
            self.assertEqual(m.group(1).upper(), theme.LIGHT.status[key].upper(), token)


class TheReferenceModule(unittest.TestCase):
    def test_theme_py_is_theme_md_s_reference_module(self):
        """THEME.md says scdash/theme.py is its reference module as it is (the vectors under it are
        exact). The light look (design/settings/SETTINGS.md, stage S1) inserted its record and words
        right after DARK and rewrote sheet(), which writes both looks; THEME.md's text is its
        owner's to bring up to date ("What changes in THEME.md", 2). So: theme.py with that block
        cut out is THEME.md's module word for word, comments included, up to sheet(); the block
        holds only the light look's names; and nothing follows sheet()."""
        md = (lib.DASHBOARD / "design" / "theme" / "THEME.md").read_text(encoding="utf-8")
        block = re.search(r"```python\r?\n(.*?)```", md.split("### The reference module", 1)[1], re.S).group(1)
        block = block.replace("\r\n", "\n")
        module = (lib.DASHBOARD / "scdash" / "theme.py").read_text(encoding="utf-8").replace("\r\n", "\n")
        head_md, _ = block.split("\ndef sheet(", 1)
        head, sheet_fn = module.split("\ndef sheet(", 1)
        start, end = head.index("\n# The light look"), head.index("\ndef parse_base(")
        self.assertEqual(head[:start] + "\n" + head[end:], head_md, "THEME.md's module, word for word, up to sheet()")
        added = head[start:end]
        self.assertNotIn("def ", added)
        self.assertEqual(re.findall(r"(?m)^([A-Z][\w, ]*?) = ", added),
                         ["MIRROR_K", "INK_Y, INK_C", "LIGHT", "SCHEMES", "APPEARANCES"])
        self.assertTrue(all(not ln or ln[0].isspace() for ln in sheet_fn.split("\n")[1:]), "nothing after sheet()")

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

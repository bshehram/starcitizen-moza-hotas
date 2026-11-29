"""The dashboard's colors from one base color. Pure: no file, no clock; imports only math, re, hashlib and collections."""
import hashlib
import math
import re
from collections import namedtuple

DEFAULT_BASE = (0, 0, 255)
GRAY_BELOW = 0.08                      # a base less saturated than this has no color

# A look: everything about the derivation that a dark or a light page would set differently.
Look = namedtuple("Look", "body accent_c accent_y_max accent_y_min pale_y pale_c pale_steps accent_dim_y accent_dim_c "
                          "status floor own_accent own_accent_dim")

DARK = Look(
    # The body: token, luminance, chroma at full saturation.
    body=(
        ("--c-bg",        0.0029, 0.012),
        ("--c-pane",      0.0050, 0.017),
        ("--c-pane-2",    0.0078, 0.019),
        ("--c-term",      0.0038, 0.014),
        ("--c-line",      0.0153, 0.025),
        ("--c-line-2",    0.0329, 0.034),
        ("--c-br",        0.1131, 0.044),
        ("--c-text",      0.8290, 0.012),
        ("--c-term-text", 0.7064, 0.015),
        ("--c-text-2",    0.4679, 0.026),
        ("--c-text-3",    0.3609, 0.031),
    ),
    accent_c=0.130,                    # the accent at full strength: its chroma,
    accent_y_max=0.536,                # its luminance where the hue can carry that chroma,
    accent_y_min=0.400,                # and the luminance it is never under
    pale_y=0.760, pale_c=0.060, pale_steps=32,             # the pale end, and the steps toward it
    accent_dim_y=0.0760, accent_dim_c=0.060,
    # What the base does not move, and how far the accent stays from each (distance in OKLab).
    status={"ok": "#4FDB8F", "warn": "#FFB23E", "bad": "#FF8578"},
    floor={"ok": 0.110, "warn": 0.130, "bad": 0.170},
    own_accent="#46D3E6", own_accent_dim="#1D5560",        # the look's own cyan, used when the base has no color
)

# The light look (design/settings/SETTINGS.md, "Appearance"): the dark look mirrored in contrast
# around the ground, (Y' + 0.05) * (Y + 0.05) = K, so every pair of tokens has the same contrast
# ratio in both looks. Chosen, not mirrored: the ground (0.90), the accent's chroma (0.25), one
# accent luminance for every hue (the mirror of the dark accent_y_min), the status inks and the
# look's own ink blue.
MIRROR_K = (0.90 + 0.05) * (0.0029 + 0.05)                  # 0.050255
INK_Y, INK_C = 0.1390, 0.25            # the status inks: fit(INK_Y, INK_C, the fixed color's hue), 4.6:1 on the darkest light ground

LIGHT = Look(
    body=(
        ("--c-bg",        0.9000, 0.012),
        ("--c-pane",      0.8637, 0.017),
        ("--c-pane-2",    0.8195, 0.019),
        ("--c-term",      0.8841, 0.014),
        ("--c-line",      0.7196, 0.025),
        ("--c-line-2",    0.5562, 0.034),
        ("--c-br",        0.2581, 0.044),
        ("--c-text",      0.0072, 0.012),
        ("--c-term-text", 0.0164, 0.015),
        ("--c-text-2",    0.0470, 0.026),
        ("--c-text-3",    0.0723, 0.031),
    ),
    accent_c=0.250,                    # a dark color can carry more chroma than a light one
    accent_y_max=0.0617,               # the lightest an accent may be as text, for every hue
    accent_y_min=0.0617,
    pale_y=0.0120, pale_c=0.060, pale_steps=32,             # the quiet end is toward the text: darker
    accent_dim_y=0.3488, accent_dim_c=0.060,
    # What stands beside the accent on a light ground: the status inks (the user's pick, 2026-11-28).
    status={"ok": "#007845", "warn": "#905E00", "bad": "#D30013"},
    floor={"ok": 0.110, "warn": 0.130, "bad": 0.170},
    own_accent="#00458B", own_accent_dim="#87A2C5",        # the look's ink blue, used when the base has no color
)

# theme.appearance -> the color-scheme /theme.css sets on :root. "system" is resolved by each browser.
SCHEMES = {"dark": "dark", "light": "light", "system": "light dark"}
APPEARANCES = tuple(SCHEMES)


def parse_base(value):
    """The setting's value -> (r, g, b), or None when it is refused."""
    if isinstance(value, (list, tuple)):
        ok = len(value) == 3 and all(type(v) is int and 0 <= v <= 255 for v in value)
        return tuple(value) if ok else None
    if not isinstance(value, str) or len(value) > 32:
        return None
    t = value.strip(" \t")
    m = re.fullmatch(r"#([0-9A-Fa-f]{6})", t)
    if m:
        return tuple(int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4))
    m = re.fullmatch(r"[Rr][Gg][Bb]\(([^()]*)\)", t)
    if m:
        t = m.group(1).strip(" \t")
    m = re.fullmatch(r"([0-9]{1,3})(?: *, *| +)([0-9]{1,3})(?: *, *| +)([0-9]{1,3})", t)
    if not m:
        return None
    v = tuple(int(x) for x in m.groups())
    return v if max(v) <= 255 else None


def _lin(rgb):                         # 8-bit sRGB -> linear RGB
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in (v / 255 for v in rgb))


def _rgb(lin):                         # linear RGB -> 8-bit sRGB, clipped and rounded
    out = []
    for v in lin:
        v = max(0.0, min(1.0, v))
        v = 12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055
        out.append(max(0, min(255, int(round(v * 255)))))
    return tuple(out)


def _y(lin):                           # relative luminance (WCAG)
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _lab(lin):                         # linear RGB -> OKLab
    # The matrices are Björn Ottosson's OKLab (bottosson.github.io/posts/oklab); his reference
    # code is in the public domain.
    r, g, b = lin
    l = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b) ** (1 / 3)
    m = (0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b) ** (1 / 3)
    s = (0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b) ** (1 / 3)
    return (0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s)


def _from_lch(L, C, h):                # OKLCH -> linear RGB, not clipped
    a, b = C * math.cos(math.radians(h)), C * math.sin(math.radians(h))
    l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return (4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
            -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
            -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s)


def hex_rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def luminance(rgb):
    return _y(_lin(rgb))


def contrast(a, b):
    hi, lo = sorted((luminance(a), luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def distance(a, b):                    # between two 8-bit colors, in OKLab
    return math.dist(_lab(_lin(a)), _lab(_lin(b)))


def _lightness(y, c, h):               # the OKLCH lightness at which chroma c and hue h have luminance y
    lo, hi = 0.0, 1.5
    for _ in range(40):
        mid = (lo + hi) / 2
        if _y(_from_lch(mid, c, h)) < y:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def _fits(y, c, h):                    # can sRGB show it
    return all(-1e-6 <= v <= 1 + 1e-6 for v in _from_lch(_lightness(y, c, h), c, h))


def _chroma(y, c, h):                  # the largest chroma up to c that sRGB can show
    if _fits(y, c, h):
        return c
    lo, hi = 0.0, c
    for _ in range(24):
        mid = (lo + hi) / 2
        if _fits(y, mid, h):
            lo = mid
        else:
            hi = mid
    return lo


def fit(y, c, h):
    """The sRGB color of hue h and luminance y, with the largest chroma up to c that sRGB can show."""
    c = _chroma(y, c, h)
    return _rgb(_from_lch(_lightness(y, c, h), c, h))


def _accent(h, look):
    if _fits(look.accent_y_max, look.accent_c, h):
        y0 = look.accent_y_max
    elif not _fits(look.accent_y_min, look.accent_c, h):
        y0 = look.accent_y_min
    else:                              # the lightest luminance that still carries the chroma
        lo, hi = look.accent_y_min, look.accent_y_max
        for _ in range(16):
            mid = (lo + hi) / 2
            if _fits(mid, look.accent_c, h):
                lo = mid
            else:
                hi = mid
        y0 = lo
    c0 = _chroma(y0, look.accent_c, h)
    rgb = None
    for i in range(look.pale_steps + 1):   # paler step by step, until it is far enough from every status color
        p = i / look.pale_steps
        rgb = fit(y0 + p * (look.pale_y - y0), c0 + p * (look.pale_c - c0), h)
        if all(distance(rgb, hex_rgb(look.status[k])) >= look.floor[k] for k in look.status):
            return rgb, p
    return rgb, 1.0


def derive(base, look=DARK):
    """{"base": "r,g,b", "hue": degrees or None, "sat": 0-1, "pale": 0-1, "tokens": {name: "#RRGGBB"}}"""
    hi, lo = max(base), min(base)
    sat = 0.0 if hi == 0 else (hi - lo) / hi
    hue = None
    if sat < GRAY_BELOW:
        sat = 0.0
    else:
        L, a, b = _lab(_lin(base))
        hue = math.degrees(math.atan2(b, a)) % 360
    as_hex = lambda rgb: "#%02X%02X%02X" % rgb
    tokens = {name: as_hex(fit(y, c * sat, hue or 0.0)) for name, y, c in look.body}
    pale = 0.0
    if hue is None:
        tokens["--c-accent"], tokens["--c-accent-dim"] = look.own_accent, look.own_accent_dim
    else:
        rgb, pale = _accent(hue, look)
        tokens["--c-accent"] = as_hex(rgb)
        tokens["--c-accent-dim"] = as_hex(fit(look.accent_dim_y, look.accent_dim_c, hue))
    return {"base": "%d,%d,%d" % tuple(base), "hue": None if hue is None else round(hue, 1), "sat": round(sat, 3),
            "pale": round(pale, 3), "tokens": tokens}


def sheet(dark, light, appearance):
    """(rev, text): what GET /theme.css answers for the dark and the light tokens of one base under an
    appearance ("dark", "light" or "system"), and its revision, which the text carries as --theme-rev.
    The declarations are color-scheme and then every token, in the dark record's order, as
    light-dark(<light>,<dark>): each element resolves it from its own color-scheme, so the signal
    surfaces (color-scheme: dark in style.css) keep the dark look inside a light page. The revision is
    "r" and 12 hex digits of the SHA-256 of the declarations."""
    body = "color-scheme:%s;" % SCHEMES[appearance] + "".join(
        "%s:light-dark(%s,%s);" % (name, light[name], value) for name, value in dark.items())
    rev = "r" + hashlib.sha256(body.encode("ascii")).hexdigest()[:12]
    return rev, ":root{--theme-rev:%s;%s}\n" % (rev, body)

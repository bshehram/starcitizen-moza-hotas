"""Makes dashboard/scdash.ico, the icon of the `SC Dashboard.lnk` shortcut (`scdash.py shortcut`).

The page's look in a few pixels (direction B "Avionics"): the ink-blue ground, the
gray-blue corner brackets of its panes, and one cyan accent, a segmented meter. Each size is drawn
on its own pixel grid (lines snapped to whole pixels, then the drawing is shrunk from four times
the size), so the small sizes stay crisp instead of being scaled down from the large one.

It also writes the page's icon line (plan T627): the one line of `web/index.html` that starts with
`<link rel="icon"` becomes `window.icon_link` of the new `.ico`'s bytes, an ICO of its 16 and 32
pixel frames as a `data:` address, so the window and the shortcut show the same art from one
source. The page is rewritten as bytes: its line endings stay as they are. tests/test_identity.py
fails when the page's line and the committed `.ico` differ.

Needs Pillow (in tools/requirements.txt) to draw; the dashboard itself never imports it. Run from
the project root after a change, and commit the .ico and web/index.html with this script:

    python dashboard/make_icon.py
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "scdash.ico"
PAGE = HERE / "web" / "index.html"
LINE_START = b'<link rel="icon"'
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
SUPER = 4                                  # drawn at four times the size, then shrunk

# The page's own colors (web/style.css): --c-pane, --c-line-2, --c-br, --c-accent, --c-accent-dim.
GROUND = (0x0A, 0x10, 0x17, 255)
EDGE = (0x26, 0x34, 0x44, 255)
BRACKET = (0x4A, 0x61, 0x76, 255)
ACCENT = (0x46, 0xD3, 0xE6, 255)
ACCENT_DIM = (0x1D, 0x55, 0x60, 255)


def frame(size):
    """The icon at `size` pixels square."""
    from PIL import Image, ImageDraw
    n = size * SUPER
    img = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    def box(x0, y0, x1, y1, fill):         # a rectangle in whole target pixels, end exclusive
        d.rectangle([x0 * SUPER, y0 * SUPER, x1 * SUPER - 1, y1 * SUPER - 1], fill=fill)

    radius = size * 0.2 * SUPER
    d.rounded_rectangle([0, 0, n - 1, n - 1], radius=radius, fill=EDGE)
    edge = max(1, size // 32)
    d.rounded_rectangle([edge * SUPER, edge * SUPER, n - 1 - edge * SUPER, n - 1 - edge * SUPER],
                        radius=max(0.0, radius - edge * SUPER), fill=GROUND)

    # Corner brackets, as on the page's panes.
    w = max(1, round(size / 16))
    m = max(2, round(size * 0.14))
    a = max(3, round(size * 0.22))
    for left in (True, False):
        for top in (True, False):
            x0 = m if left else size - m - a
            y0 = m if top else size - m - a
            xv = m if left else size - m - w          # the vertical arm's x
            yh = m if top else size - m - w           # the horizontal arm's y
            box(x0, yh, x0 + a, yh + w, BRACKET)
            box(xv, y0, xv + w, y0 + a, BRACKET)

    # The accent: a horizontal segmented meter across the middle, like the page's, two thirds lit.
    count = 3 if size <= 24 else 5
    lit = 2 if count == 3 else 3
    gap = max(1, round(size * 0.04))
    span = round(size * 0.78) - round(size * 0.22)
    sw = max(1, (span - gap * (count - 1)) // count)
    total = count * sw + gap * (count - 1)
    x = (size - total) // 2
    h = max(2, round(size * 0.18))
    y = (size - h) // 2
    for i in range(count):
        box(x, y, x + sw, y + h, ACCENT if i < lit else ACCENT_DIM)
        x += sw + gap
    return img.resize((size, size), Image.LANCZOS)


def page_with_icon(page_bytes, ico_bytes):
    """The page's bytes with its one icon line replaced by `window.icon_link(ico_bytes)`, the line's
    own ending kept and every other byte unchanged. ValueError when the page holds no line, or more
    than one, that starts with `<link rel="icon"` (leading blanks allowed). Needs no Pillow."""
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))
    from scdash import window
    lines = page_bytes.splitlines(keepends=True)
    at = [i for i, ln in enumerate(lines) if ln.lstrip(b" \t").startswith(LINE_START)]
    if len(at) != 1:
        raise ValueError("the page holds %d lines starting with %s, not one" % (len(at), LINE_START.decode()))
    old = lines[at[0]]
    body = old.rstrip(b"\r\n")
    indent = body[:len(body) - len(body.lstrip(b" \t"))]
    lines[at[0]] = indent + window.icon_link(ico_bytes).encode("ascii") + old[len(body):]
    return b"".join(lines)


def write_page_line(page=PAGE, ico=OUT):
    """Write the page's icon line from the `.ico` on disk; the file is left alone when it already
    holds that line. Returns whether it was written."""
    data = Path(page).read_bytes()
    new = page_with_icon(data, Path(ico).read_bytes())
    if new == data:
        return False
    Path(page).write_bytes(new)
    return True


def main():
    from PIL import Image  # noqa: F401 - Pillow is needed to draw; checked before anything is written
    frames = [frame(s) for s in SIZES]
    frames[-1].save(OUT, format="ICO", sizes=[(s, s) for s in SIZES], append_images=frames[:-1])
    print("Wrote %s (%s px)" % (OUT, ", ".join(str(s) for s in SIZES)))
    print("%s %s's icon line" % ("Wrote" if write_page_line() else "Kept", PAGE))


if __name__ == "__main__":
    main()

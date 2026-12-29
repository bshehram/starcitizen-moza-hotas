"""The stick of video 5: what the force feedback program would send for invented readings, and a drawn stick that moves by it.

Force: the program's own effects and its governor (ffb/scffb), run as its tests run them (ffb/tests/fixtures.py): invented
readings in, and a stand-in for the base that only writes down what it is sent. Nothing reaches MOZA's SDK or a base:
the tests' fence (SCFFB_TEST) is up. From what was sent, each axis's force is worked out over time.

Stick: the picture of a stick on its base for a tilt. It is a panel of its own (PANEL), so a film of a real stick, as large as
the panel, can take its place later (drawn.py, `left`).
"""
import math
import sys

from PIL import Image, ImageDraw, ImageFilter

from cut import LINE
from story import REPO

sys.path[:0] = [str(REPO / "ffb" / "tests"), str(REPO / "ffb")]
import fixtures as F  # noqa: E402 - the tests' own, with their fence
from scffb import limits  # noqa: E402

SLOW = 5                                       # the drawing's time: five times slower than the stick's own
BEFORE = 2.0                                   # seconds of quiet flight before a step's readings begin
FINE = 0.0005                                  # the force is worked out this often, in seconds
LEAN = 9.5                                     # degrees the drawn stick leans for an effect at its full size
SOFTEN = 0.005                                 # seconds: the drawn stick has some weight, so a jump of the force is a fast move
SIDE, AHEAD = LINE, (255, 186, 84)             # side to side, and forward and back
PANEL = (780, 904)


class Force:
    """`at(t)`: the readings that differ from quiet flight at t seconds of the step (a dict). `presses`: (button, down, up) on
    the stick. `ends`: the program is stopped there, and sends nothing more."""

    def __init__(self, seconds, at=lambda t: {}, presses=(), knob=17, ends=None):
        rig = F.presses([("ab6", b, BEFORE + down, BEFORE + up) for b, down, up in presses], at=lambda now: {"mtq": False}) if presses else None
        run = F.drive(F.inputs(BEFORE + seconds + 0.5, lambda t: at(t - BEFORE)), rig_at=rig, knob_at=lambda now: knob)
        waves, self.spring, live, self.starts = [], [(0.0, 0.0)], {}, []
        for call in run.base.calls:
            t = call.t - BEFORE
            if call.outcome != "ok" or ends is not None and t > ends:
                continue
            if call.method == "periodic":
                slot, wave, axis, size, period, long = call.args
                old = live.get(slot)
                same = old and old["till"] > t and old["kind"] == (wave, axis, period)
                if old:
                    old["till"] = min(old["till"], t)
                if not same:
                    self.starts.append((t, slot))
                live[slot] = {"from": t, "till": t + long / 1000, "kind": (wave, axis, period), "size": size, "phase": old["phase"] if same else t}
                waves.append(live[slot])
            elif call.method == "spring" and call.args[1] == "x":
                self.spring.append((t, call.args[2]))
            elif call.method == "stop" and call.args[0] in live:
                live[call.args[0]]["till"] = min(live[call.args[0]]["till"], t)
        self.seconds, self.at, count = seconds, at, int((seconds + 0.5) / FINE)
        self.off, self.beat = seconds, live[max(live)]["kind"][2] if live else 0      # when the player lets go (drawn.py says), and the last effect's beat in ms
        self.force = {"x": [0.0] * count, "y": [0.0] * count}
        for w in waves:
            wave, axis, period = w["kind"]
            line = self.force[axis]
            for n in range(max(0, math.ceil(w["from"] / FINE)), min(count, math.ceil(w["till"] / FINE))):
                turn = (n * FINE - w["phase"]) * 1000 / period % 1.0
                line[n] += w["size"] * (math.sin(2 * math.pi * turn) if wave == "sine" else 1.0 if turn < 0.5 else -1.0)
        self.lean = {}
        for axis, line in self.force.items():
            now, soft = 0.0, []
            for value in line:
                now += (value - now) * FINE / SOFTEN
                soft.append(now)
            self.lean[axis] = soft

    def of(self, table, axis, t):
        line = table[axis]
        return line[min(len(line) - 1, max(0, int(t / FINE)))] if t >= 0 else 0.0

    def tilt(self, t):
        """How far the drawn stick leans, in degrees: to the side, ahead."""
        return tuple(self.of(self.lean, axis, t) / limits.SIZE_PCT * LEAN for axis in "xy")

    def level(self, t, back=0.02):
        """How much is going on just now, 0 to 1, for each axis."""
        out = []
        for axis in "xy":
            a, b = max(0, int((t - back) / FINE)), max(1, int(t / FINE))
            out.append(min(1.0, max(map(abs, self.force[axis][a:b] or [0])) / limits.SIZE_PCT))
        return out

    def stiff(self, t):
        """The added spring's coefficient, in percent."""
        for (a, x), (b, y) in zip(self.spring, self.spring[1:]):
            if a <= t < b:
                return x + (y - x) * (t - a) / (b - a)
        return self.spring[-1][1] if t >= self.spring[-1][0] else 0.0

    def g(self, t):
        return self.at(t).get("g_force", 1.0)


# --- The drawn stick ----------------------------------------------------------------------------------------------

YAW, HIGH_UP = math.radians(36), math.radians(24)
CA, SA, CE, SE = math.cos(YAW), math.sin(YAW), math.cos(HIGH_UP), math.sin(HIGH_UP)
PIVOT = 78.0


def unit(v):
    long = math.sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / long for c in v)


SUN, RIM, EYE = unit((-0.55, -0.55, 0.75)), unit((0.95, 0.5, 0.15)), (SA * CE, -CA * CE, SE)
SHINE = unit(tuple(a + b for a, b in zip(SUN, EYE)))


def lit(color, normal):
    sun, rim, shine = (max(0.0, sum(a * b for a, b in zip(normal, way))) for way in (SUN, RIM, SHINE))
    return tuple(min(255, round(c * (0.34 + 0.95 * sun) + glow * 0.42 * rim ** 2 + 120 * shine ** 22)) for c, glow in zip(color, LINE))


class Mesh:
    """A body made of rings, from the bottom up: (height, middle x, middle y, half width, half depth, color)."""

    def __init__(self, rings, around=36, square=2.0):
        self.rings, self.faces = [], []
        for z, mx, my, rx, ry, _ in rings:
            ring = []
            for j in range(around):
                c, s = math.cos(2 * math.pi * j / around), math.sin(2 * math.pi * j / around)
                ring.append((mx + rx * math.copysign(abs(c) ** (2 / square), c), my + ry * math.copysign(abs(s) ** (2 / square), s), z))
            self.rings.append(ring)
        for i in range(len(rings) - 1):
            for j in range(around):
                k = (j + 1) % around
                p, q, r, o = self.rings[i][j], self.rings[i][k], self.rings[i + 1][k], self.rings[i + 1][j]
                a, b = tuple(x - y for x, y in zip(r, p)), tuple(x - y for x, y in zip(o, q))
                normal = unit((a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]))
                self.faces.append((i, j, k, lit(rings[i + 1][5], normal)))
        self.top = lit(rings[-1][5], (0, 0, 1))

    def draw(self, draw, place):
        """`place(ring number, points)` gives a ring's points on the picture."""
        flat = [place(i, ring) for i, ring in enumerate(self.rings)]
        for i, j, k, color in self.faces:
            a, b, c, d = flat[i][j], flat[i][k], flat[i + 1][k], flat[i + 1][j]
            if (c[0] - a[0]) * (d[1] - b[1]) - (c[1] - a[1]) * (d[0] - b[0]) < 0:
                draw.polygon((a, b, c, d), fill=color)
        draw.polygon(flat[-1], fill=self.top)


METAL, PLATE, RUBBER, GRIP, DARK = (62, 74, 92), (74, 88, 108), (34, 40, 50), (70, 80, 96), (28, 33, 42)
BASE = [(0, 0, 0, 118, 138, DARK), (8, 0, 0, 122, 142, METAL), (58, 0, 0, 122, 142, METAL), (70, 0, 0, 112, 132, PLATE)]
COLLAR = [(70, 0, 0, 66, 66, DARK), (78, 0, 0, 64, 64, (92, 108, 130)), (79, 0, 0, 58, 58, DARK)]


def between(a, b, part):
    return a + (b - a) * part


def smooth(points, steps):
    """The rings between the given ones, along soft curves."""
    out = []
    for i in range(len(points) - 1):
        before, a, b, after = points[max(0, i - 1)], points[i], points[i + 1], points[min(len(points) - 1, i + 2)]
        for n in range(steps):
            u = n / steps
            row = [0.5 * (2 * p + (q - o) * u + (2 * o - 5 * p + 4 * q - r) * u * u + (3 * p - o - 3 * q + r) * u ** 3)
                   for o, p, q, r in zip(before[:5], a[:5], b[:5], after[:5])]
            out.append((*row, b[5]))
    return out + [points[-1]]


GAITER = [(between(80, 128, n / 24), 0, 0, *[between(56, 17, (n / 24) ** 0.8) + (2.6 if n % 4 < 2 else -2.6)] * 2, RUBBER) for n in range(25)]
SHAFT = [(124, 0, 0, 15, 15, (120, 136, 158)), (172, 0, 0, 15, 15, (120, 136, 158))]
HAND = smooth([(166, 0, 0, 20, 24, GRIP), (170, 0, -1, 41, 47, GRIP), (182, 0, -1, 40, 46, GRIP), (196, 0, -2, 27, 34, GRIP), (222, 0, -3, 25, 33, RUBBER),
               (252, 0, -5, 27, 37, RUBBER), (284, 0, -3, 25, 34, RUBBER), (312, 0, 3, 26, 34, GRIP), (330, 0, 8, 33, 39, GRIP), (352, 0, 12, 40, 44, GRIP),
               (380, 0, 13, 41, 43, GRIP), (398, 0, 12, 35, 36, GRIP), (407, 0, 11, 20, 21, GRIP), (409, 0, 11, 3, 3, GRIP)], 5)
TRIGGER = smooth([(282, 0, 38, 6, 7, DARK), (292, 0, 49, 7, 8, (150, 60, 54)), (312, 0, 54, 8, 9, (176, 66, 58)), (330, 0, 50, 8, 9, (176, 66, 58)), (336, 0, 46, 5, 5, DARK)], 3)
HAT = [(404, -9, 8, 13, 13, DARK), (413, -9, 8, 12, 12, DARK), (414, -9, 8, 17, 17, (96, 110, 130)), (420, -9, 8, 15, 15, (120, 136, 158)), (422, -9, 8, 8, 8, (120, 136, 158))]
BUTTON = [(400, 19, 0, 9, 9, DARK), (408, 19, 0, 8.5, 8.5, (206, 70, 60)), (411, 19, 0, 6, 6, (206, 70, 60))]
POSTS = ((-96, 0), (0, 112), (96, 0), (0, -112))          # where the four springs begin; the far ones are drawn first


class Stick:
    def __init__(self, size=PANEL, scale=1.72, middle=None):
        self.size, self.k = size, scale * 2
        self.at = (size[0] * 2 * (middle or 0.485), size[1] * 2 - 170 * scale / 1.72 * 2)
        self.body = {name: Mesh(rings) for name, rings in (("gaiter", GAITER), ("shaft", SHAFT), ("hand", HAND), ("trigger", TRIGGER), ("hat", HAT), ("button", BUTTON))}
        self.still = self.ground()

    def flat(self, p):
        x, y, z = p
        return self.at[0] + self.k * (x * CA + y * SA), self.at[1] - self.k * (z * CE + (y * CA - x * SA) * SE)

    def ground(self):
        """The dark wall with a soft light, the shadow, and the base."""
        w, h = self.size[0] * 2, self.size[1] * 2
        light = Image.new("L", (w // 8, h // 8), 0)
        x, y, r = self.at[0] / 8, self.at[1] / 8 - self.k * 25, self.k * 34
        ImageDraw.Draw(light).ellipse([x - r, y - r, x + r, y + r], fill=70)
        light = light.filter(ImageFilter.GaussianBlur(self.k * 9)).resize((w, h), Image.BICUBIC)
        image = Image.composite(Image.new("RGB", (w, h), (52, 84, 112)), Image.new("RGB", (w, h), (8, 12, 18)), light)
        dark = Image.new("L", (w // 8, h // 8), 0)
        points = [self.flat((x * 172, y * 192, 0)) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
        ImageDraw.Draw(dark).polygon([(x / 8, y / 8) for x, y in points], fill=200)
        image.paste((3, 5, 8), (0, 0), dark.filter(ImageFilter.GaussianBlur(self.k * 3)).resize((w, h), Image.BICUBIC))
        draw = ImageDraw.Draw(image)
        Mesh(BASE, 72, 7.0).draw(draw, lambda i, ring: [self.flat(p) for p in ring])
        return image

    def turned(self, lean, points, part=1.0):
        """Points of the stick, leaned over by `lean` degrees; `part` of it for the gaiter's lower rings."""
        a, b = math.radians(lean[0] * part), math.radians(lean[1] * part)
        c, s, d, e = math.cos(a), math.sin(a), math.cos(b), math.sin(b)
        out = []
        for x, y, z in points:
            z -= PIVOT
            x, z = x * c + z * s, z * c - x * s
            y, z = y * d + z * e, z * d - y * e
            out.append(self.flat((x, y, z + PIVOT)))
        return out

    def picture(self, lean=(0, 0), level=(0, 0), stiff=0.0):
        """`level`: how bright the ring around the stick is, for each axis; `stiff`: the springs, 0 to 1."""
        image = self.still.copy()
        draw = ImageDraw.Draw(image)
        glow = max(level)
        color = SIDE if level[0] >= level[1] else AHEAD
        for wide, share in ((26, 0.35), (12, 1.0)):
            shade = tuple(round(between(p, c, glow * share)) for p, c in zip((60, 72, 90), color))
            draw.line([self.flat((78 * math.cos(n * math.pi / 40), 78 * math.sin(n * math.pi / 40), 71)) for n in range(82)], fill=shade, width=round(wide * self.k / 3.44), joint="curve")
        Mesh.draw(self.collar(), draw, lambda i, ring: [self.flat(p) for p in ring])
        for post in POSTS[:2]:
            self.coil(draw, post, lean, stiff)
        self.body["gaiter"].draw(draw, lambda i, ring: self.turned(lean, ring, (i / 24) ** 0.7))
        for name in ("shaft",):
            self.body[name].draw(draw, lambda i, ring: self.turned(lean, ring))
        for post in POSTS[2:]:
            self.coil(draw, post, lean, stiff)
        for name in ("trigger", "hand", "button", "hat"):
            self.body[name].draw(draw, lambda i, ring: self.turned(lean, ring))
        return image.reduce(2)

    def collar(self):
        if not hasattr(self, "_collar"):
            self._collar = Mesh(COLLAR)
        return self._collar

    def coil(self, draw, post, lean, stiff):
        """One of the four springs that hold the stick in the middle."""
        a = self.flat((post[0], post[1], 74))
        away = 15 / max(map(abs, post))
        b = self.turned(lean, [(post[0] * away, post[1] * away, 150)])[0]
        long = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
        nx, ny = -(b[1] - a[1]) / long, (b[0] - a[0]) / long
        turns, high = 11, (6 + 2 * stiff) * self.k / 1.72
        points = [a]
        for n in range(turns * 2 + 1):
            part = 0.12 + 0.76 * n / (turns * 2)
            off = high * (0 if n in (0, turns * 2) else 1 if n % 2 else -1)
            points.append((between(a[0], b[0], part) + nx * off, between(a[1], b[1], part) + ny * off))
        points.append(b)
        shade = tuple(round(between(p, c, stiff)) for p, c in zip((136, 154, 178), (150, 236, 255)))
        width = round((4.5 + 5 * stiff) * self.k / 3.44)
        draw.line(points, fill=(10, 14, 20), width=width + 6, joint="curve")
        draw.line(points, fill=shade, width=width, joint="curve")
        r = 5 * self.k / 1.72
        draw.ellipse([a[0] - r, a[1] - r * 0.8, a[0] + r, a[1] + r * 0.8], fill=(150, 166, 188))

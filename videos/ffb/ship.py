"""The ship of video 5 and what happens to it, drawn from the side: no ship of the game, only the idea of one.

A window is WINDOW large and is drawn twice as large, for smooth edges. Each scene is a function of (view, t, part): seconds
of the step, and how much of it is over; `view.force` is the step's stick.Force, `view.real(t)` its own time.
"""
import math
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from cut import LINE, WHITE, font
from stick import between

WINDOW = (1060, 440)
W, H = WINDOW[0] * 2, WINDOW[1] * 2
HULL, SHADE, GLASS, FIN, WING = (158, 174, 194), (98, 114, 136), (38, 92, 116), (118, 134, 156), (128, 145, 168)
FLAME, HOT, SHOT, BAD = (90, 190, 255), (226, 246, 255), (120, 255, 190), (255, 92, 70)


def soft(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def mix(a, b, part):
    return tuple(round(between(p, q, min(1.0, max(0.0, part)))) for p, q in zip(a, b))


class View:
    def __init__(self, force, real):
        self.force, self.real, self.kept = force, real, {}
        chance = random.Random(7)
        self.stars = [(chance.random(), chance.random(), chance.random()) for _ in range(150)]
        self.bits = [(chance.uniform(0, 2 * math.pi), chance.uniform(0.3, 1), chance.random()) for _ in range(46)]
        self.image = self.draw = None

    # -- what is behind the ship

    def sky(self, top, low):
        key = ("sky", top, low)
        if key not in self.kept:
            strip = Image.new("RGB", (1, 64))
            strip.putdata([mix(top, low, n / 63) for n in range(64)])
            self.kept[key] = strip.resize((W, H), Image.BICUBIC)
        self.image = self.kept[key].copy()
        self.draw = ImageDraw.Draw(self.image)

    def space(self, gone=0.0, long=0.0, bright=1.0):
        """Stars; `gone`: how far they have moved; `long`: how long a line each one draws, in pixels."""
        self.sky((6, 10, 20), (12, 20, 36))
        for x, y, far in self.stars:
            near = 0.25 + 0.75 * far
            px, py = (x * W - gone * near) % (W + 40), y * H
            color = mix((12, 20, 36), (208, 224, 255), near * bright)
            if long > 3:
                self.draw.line([(px, py), (px + long * near, py)], fill=color, width=2 + round(2 * near))
            else:
                r = 1 + 2.2 * near
                self.draw.ellipse([px - r, py - r, px + r, py + r], fill=color)

    def hills(self, gone, low, colors=((52, 74, 92), (34, 52, 66))):
        """Two rows of hills, `low` pixels under their place."""
        for n, color in enumerate(colors):
            speed, high = (0.35, 1.0)[n], (110, 74)[n]
            y0 = H - (170, 90)[n] + low * (0.7, 1.0)[n]
            points = [(x, y0 - high * (0.5 * math.sin((x + gone * speed) / (310 - 90 * n)) + 0.3 * math.sin((x + gone * speed) / 131 + n) + 0.12 * math.sin((x + gone * speed) / 47)))
                      for x in range(0, W + 21, 20)]
            self.draw.polygon([(0, H + 400), *points, (W, H + 400)], fill=color)

    def ball(self, x, y, r, light, dark):
        """A planet."""
        key = ("ball", r, light)
        if key not in self.kept:
            size = 2 * r
            cover, shine = Image.new("L", (size, size), 0), Image.new("L", (size, size), 0)
            ImageDraw.Draw(cover).ellipse([4, 4, size - 4, size - 4], fill=255)
            ImageDraw.Draw(shine).ellipse([-0.35 * r, -0.4 * r, 1.35 * r, 1.3 * r], fill=255)
            made = Image.composite(Image.new("RGB", (size, size), light), Image.new("RGB", (size, size), dark), shine.filter(ImageFilter.GaussianBlur(r / 4)))
            made.putalpha(cover.filter(ImageFilter.GaussianBlur(2)))
            self.kept[key] = made
        self.image.paste(self.kept[key], (round(x - r), round(y - r)), self.kept[key])

    # -- light

    def glow(self, x, y, r, color, power=1.0):
        """A soft light, added to what is there."""
        r = max(4, round(r / 8) * 8)
        if ("glow", r) not in self.kept:
            spot = Image.new("L", (64, 64), 0)
            for n in range(32, 0, -1):
                ImageDraw.Draw(spot).ellipse([32 - n, 32 - n, 32 + n, 32 + n], fill=round(255 * (1 - n / 32) ** 2))
            self.kept[("glow", r)] = spot.resize((2 * r, 2 * r), Image.BICUBIC)
        spot, box = self.kept[("glow", r)], (round(x - r), round(y - r), round(x + r), round(y + r))
        under = self.image.crop(box)
        self.image.paste(ImageChops.add(under, Image.composite(Image.new("RGB", under.size, mix((0, 0, 0), color, power)), Image.new("RGB", under.size), spot)), box[:2])

    def lines(self, gone, power, color=(150, 180, 210)):
        """The wind of a fast flight."""
        for n, (x, y, far) in enumerate(self.stars[:34]):
            px = (x * (W + 600) - gone * (1.4 + far)) % (W + 600) - 300
            self.draw.line([(px, y * H), (px + (160 + 240 * far) * power, y * H)], fill=mix(self.image.getpixel((W // 2, min(H - 1, int(y * H)))), color, 0.35 * power), width=3)

    # -- the ship

    def ship(self, x, y, turn=0.0, size=1.0, gear=0.0, flame=0.4, gun=0.0, flip=False, tint=None, press=0.0):
        """`x`, `y` its middle in the window's own measure; `turn` in degrees, nose up; `gear` 0 in to 1 out; `press`: how far the legs are pushed in."""
        c, s, side = math.cos(math.radians(turn)), math.sin(math.radians(turn)), -1 if flip else 1

        def at(px, py):
            px, py = px * size, py * size
            return (x + side * (px * c + py * s)) * 2, (y + py * c - px * s) * 2

        def shape(points, color):
            self.draw.polygon([at(*p) for p in points], fill=mix(color, tint[0], tint[1]) if tint else color)

        def line(points, color, wide):
            self.draw.line([at(*p) for p in points], fill=mix(color, tint[0], tint[1]) if tint else color, width=max(1, round(wide * size * 2)), joint="curve")
        if flame > 0:
            long = 40 + 150 * flame
            self.glow(*at(-176 - long * 0.3, -3), (60 + 120 * flame) * size * 2, FLAME, 0.75)
            shape([(-168, -15), (-168 - long, -3), (-168, 9)], FLAME)
            shape([(-168, -9), (-168 - long * 0.55, -3), (-168, 4)], HOT)
        if gear > 0.02:
            for foot, back in ((78, 1), (-64, 1)):
                a = math.radians(90 * gear)
                long = 50 - 12 * press
                end = (foot - back * long * math.cos(a), 12 + long * math.sin(a))
                line([(foot, 12), end], (84, 98, 118), 8)
                line([(end[0] - 17 * math.sin(a), end[1]), (end[0] + 17 * math.sin(a), end[1] + 0.1)], (196, 208, 222), 8)
        shape([(-140, -24), (-172, -80), (-132, -80), (-80, -36)], FIN)
        shape([(-150, -15), (-170, -20), (-170, 13), (-150, 11)], (66, 78, 96))
        shape([(-152, -8), (-122, -30), (-40, -39), (30, -35), (92, -17), (178, 2), (92, 17), (-60, 23), (-142, 15)], HULL)
        shape([(-152, -2), (178, 2), (92, 17), (-60, 23), (-142, 15)], SHADE)
        line([(-122, -30), (-40, -39), (30, -35)], (214, 226, 238), 2.5)
        shape([(26, -34), (54, -47), (90, -36), (118, -11), (62, -14), (30, -18)], GLASS)
        line([(54, -45), (88, -35), (110, -15)], (142, 214, 236), 3)
        line([(60, 21), (150, 23)], (70, 82, 100), 6)
        shape([(-92, 3), (14, 6), (-66, 47), (-130, 47)], WING)
        line([(-92, 3), (14, 6)], (206, 218, 232), 2.5)
        line([(-118, -9), (22, -9)], LINE, 4)
        if gun > 0:
            self.glow(*at(160, 23), 70 * size * 2 * gun, SHOT, gun)
        return at

    def words(self, x, y, text, size, color=WHITE, anchor="lm"):
        self.draw.text((x * 2, y * 2), text, font=font(size * 2), fill=color, anchor=anchor)


def bob(t, high=4.0):
    return high * math.sin(t * 1.7)


def gear(v, t, part):
    a, b = (v.force.starts[n][0] * 5 for n in (0, 1))
    up = soft(t / (b + 1.5)) * 150
    v.sky((34, 62, 98), (150, 164, 172))
    v.hills(t * 60 + up * 2, up * 2)
    pad = 392 + up * 1.5
    v.draw.rounded_rectangle([300 * 2, pad * 2, 780 * 2, pad * 2 + 200], 14, fill=(58, 68, 82))
    v.draw.rectangle([300 * 2, pad * 2, 780 * 2, pad * 2 + 12], fill=(242, 190, 76))
    v.ship(530, 262 + bob(t), turn=5 * soft(t / b), gear=1 - soft((t - a) / (b - a)), flame=0.25)
    return "Landing gear", "a thunk as it starts, and one when it's in"


def boost(v, t, part):
    r = v.real(t)
    on = soft((r - v.force.starts[0][0]) / 0.06) * soft((v.force.off - r) / 0.12)
    v.gone = getattr(v, "gone", 0.0) + 8 + 70 * on
    v.sky((26, 46, 82), (112, 112, 140))
    v.hills(v.gone * 1.2, 60)
    if on > 0.03:
        v.lines(v.gone * 2.2, on)
    jolt = v.force.tilt(r)[1] * 0.35
    v.ship(470 + 110 * on, 208 + bob(t) * (1 - on) + jolt, turn=3 * on, flame=0.3 + 0.8 * on + 0.1 * math.sin(t * 40) * on)
    return "Boost", "a kick, then a rumble while you boost"


def turn(v, t, part):
    g = v.force.g(v.real(t))
    v.gone = getattr(v, "gone", 0.0) + 26
    bend = soft((g - 1) / 7)
    v.sky((24, 44, 84), (126, 142, 168))
    v.hills(v.gone, 40 + 190 * bend)
    v.lines(v.gone * 1.5, 0.35 + 0.65 * bend)
    x, y, angle = 470, 236 - 34 * bend, 6 + 34 * bend
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    if bend > 0.15:                                    # the air that breaks off the wing
        points = [((x - 128 * c + 47 * s - n * 12) * 2, (y + 47 * c + 128 * s + n * 7 - n * n * 0.12) * 2) for n in range(28)]
        for n in range(27):
            v.draw.line(points[n:n + 2], fill=mix(v.image.getpixel((40, min(H - 1, max(0, int(points[n][1]))))), (236, 244, 252), bend * (1 - n / 27) * 0.8), width=round(9 + n * 0.8))
    v.ship(x, y + v.force.tilt(v.real(t))[0] * 0.2, turn=angle, flame=0.6)
    v.draw.rounded_rectangle([W - 300, 60, W - 60, 200], 20, fill=(14, 20, 30))
    v.words(WINDOW[0] - 90, 66, "%d G" % round(g), 46, mix(WHITE, (255, 190, 80), bend), "mm")
    return "A hard turn", "a fine buzz, and the stick gets stiffer"


def guns(v, t, part):
    r, first = v.real(t), v.force.starts[0][0]
    v.space(t * 60)
    v.ball(W * 0.86, H * 1.1, 420, (128, 108, 96), (26, 24, 30))
    x = 880 + 22 * math.sin(t * 1.1)
    foe = v.ship(x, 150 + 14 * math.sin(t * 1.6), turn=-4, size=0.42, flip=True, tint=((190, 96, 84), 0.45), flame=0.4)
    beat = (r - first) / (v.force.beat / 1000)
    fired = r >= first and r < v.force.off
    flash = max(0.0, 1 - (beat % 1.0) * 3) if fired else 0.0
    kick = v.force.tilt(r)[1] * 0.6
    v.ship(300 - abs(kick), 262 + bob(t), turn=6, flame=0.4, gun=flash)
    for n in range(int(max(0, (min(r, v.force.off) - first) / (v.force.beat / 1000))) + (1 if r >= first else 0)):
        gone = (r - first - n * v.force.beat / 1000) * 5 * 900
        if 0 <= gone < 440:
            px, py = 480 + gone, 266 - gone * 0.235
            v.draw.line([(px * 2, py * 2), (px * 2 + 90, py * 2 - 21)], fill=(200, 255, 226), width=9)
            v.glow(px * 2 + 45, py * 2 - 10, 60, SHOT, 0.7)
        elif 440 <= gone < 640:
            v.glow(*foe(0, 0), 60 + (gone - 440) * 0.5, (255, 200, 120), 1 - (gone - 440) / 200)
    return "Guns", "a beat while you hold the trigger"


def struck(v, r, start, x, y, big=1.0):
    """Something hits at `start`: light, and bits that fly off."""
    since = (r - start) * 5
    if 0 <= since < 1.6:
        v.glow(x * 2, y * 2, 420 * big * (0.6 + since * 0.4), (255, 170, 90), max(0.0, 1 - since / 0.55))
        for way, speed, long in v.bits:
            far, fade = (30 + 330 * speed * (1 - math.exp(-since * 2.4))) * big, max(0.0, 1 - since / (0.7 + long * 0.9))
            if fade > 0:
                px, py = x + far * math.cos(way), y + far * math.sin(way)
                v.draw.line([(px * 2, py * 2), ((px + 16 * fade * math.cos(way)) * 2, (py + 16 * fade * math.sin(way)) * 2)], fill=mix((30, 26, 30), (255, 214, 140), fade), width=round(3 + 4 * fade))


def bubble(v, x, y, power, color=LINE, broken=0.0):
    """The shield around the ship: a light line, and arcs of it as it breaks."""
    if power <= 0.02:
        return
    for n in range(18):
        a = n * 20
        out = 1 + broken * (0.5 + 0.5 * math.sin(n * 2.4))
        rx, ry = 246 * out, 132 * out
        v.draw.arc([(x - rx) * 2, (y - ry) * 2, (x + rx) * 2, (y + ry) * 2], a + broken * 14, a + 20.5 - broken * 13, fill=mix((14, 22, 38), color, power), width=round(8 - 3 * broken))


def hit(v, t, part):
    r, start = v.real(t), v.force.starts[0][0]
    v.space(t * 70)
    since = (r - start) * 5
    jolt = v.force.tilt(r)
    x, y = 430 - jolt[0] * 1.6 - 26 * soft(since / 0.25) * math.exp(-max(0, since) * 1.2), 226 + bob(t)
    if since < 0:
        px = 600 - since * 900
        v.draw.line([(px * 2, 226 * 2), (px * 2 + 150, 220 * 2)], fill=(255, 214, 190), width=12)
        v.glow(px * 2 + 60, 446, 90, BAD, 0.9)
    bubble(v, x, y, 0.22 + 0.7 * math.exp(-since * 2.2) if since >= 0 else 0.22)
    v.ship(x, y, turn=-5 * soft(since / 0.2) * math.exp(-max(0, since)), flame=0.4)
    struck(v, r, start, 640, 224)
    return "A hit", "one hard knock"


def shields(v, t, part):
    r, start = v.real(t), v.force.starts[0][0]
    v.space(t * 70)
    since = (r - start) * 5
    x, y = 470 - v.force.tilt(r)[0] * 1.4, 226 + bob(t)
    knock = min(3, int(since / 0.4) + 1) if since >= 0 else 0
    pulse = math.exp(-(since % 0.4) * 5) if 0 <= since < 1.2 else 0.0
    broken = soft((since - 0.8) / 1.3)
    bubble(v, x, y, max(pulse, (0.75, 0.6, 0.45, 0.3)[knock]) * (1 - broken) if since >= 0 else 0.6 + 0.06 * math.sin(t * 9), mix(LINE, BAD, knock / 3 if since >= 0 else 0), broken)
    v.ship(x, y, flame=0.4)
    if pulse > 0.03:
        v.glow(x * 2, y * 2, 620, BAD, pulse * 0.45)
    if since > 0.9:
        v.words(WINDOW[0] - 40, 50, "Shields down", 34, mix((40, 40, 50), (255, 130, 110), soft((since - 0.9) / 0.4)), "rm")
    return "Shields down", "three heavy knocks"


def quantum(v, t, part):
    jump, there = v.force.starts[0][0] * 5, v.force.cut
    v.gone = getattr(v, "gone", 0.0)
    if t < there:
        go = soft((t - jump) / 2.2)
        v.gone += 2 + 150 * go * go
        v.space(v.gone, 900 * go * go)
        v.ball(W * 0.85 + 1500 * go * go, H * 0.42, 210, (150, 134, 112), (30, 30, 38))
        x = 420 + 60 * go
        if t > there - 0.35:
            v.glow(W * 0.5, H * 0.5, 1500, (190, 220, 255), soft((t - there + 0.35) / 0.35))
    else:
        out = math.exp(-(t - there - 0.55) * 5) if t > there + 0.55 else 1.0
        v.gone += 2 + 150 * out
        v.space(v.gone, 900 * out)
        if t > there + 0.55:
            v.ball(W * 0.80 + 900 * out, H * 0.5, 360, (120, 158, 190), (18, 26, 40))
        x = 480 - 60 * (1 - out)
        if t < there + 0.4:
            v.glow(W * 0.5, H * 0.5, 1500, (190, 220, 255), 1 - (t - there) / 0.4)
        go = out
    v.ship(x, 226 + bob(t, 3), flame=0.3 + 0.7 * go)
    return "Quantum jump", "it starts up, and a long one ends with a thump"


ROCK = [(-96, 10), (-84, -48), (-40, -84), (20, -92), (74, -62), (98, -10), (84, 46), (36, 80), (-30, 84), (-78, 54)]


def laser(v, t, part):
    r, start = v.real(t), v.force.starts[0][0]
    on = soft((r - start) / 0.02) if r < v.force.off else 0.0
    v.space(t * 6)
    v.ball(W * 0.1, H * 1.25, 560, (118, 92, 82), (30, 24, 28))
    hum = 0.75 + 0.25 * v.force.tilt(r)[0] / 9.5
    rx, ry, warm = 846, 214, on * soft((r - start) * 1.6)
    v.draw.polygon([((rx + x) * 2, (ry + y) * 2) for x, y in ROCK], fill=mix((104, 94, 92), (176, 116, 84), warm))
    v.draw.polygon([((rx + x * 0.97 + 8) * 2, (ry + y * 0.6 + 30) * 2) for x, y in ROCK], fill=mix((78, 70, 72), (132, 84, 66), warm))
    for path in (((-92, 2), (-50, -10), (-22, 12), (16, -6), (52, 8)), ((-50, -10), (-38, -42), (-8, -58)), ((-22, 12), (-14, 44), (12, 66)), ((16, -6), (40, -34))):
        v.draw.line([((rx + x) * 2, (ry + y) * 2) for x, y in path], fill=mix((66, 60, 64), (255, 206, 120), warm * (0.7 + 0.3 * hum)), width=8, joint="curve")
    x, y = 340, 240 + bob(t, 3)
    if on > 0:
        a, b = ((x + 150) * 2, (y + 23) * 2), ((rx - 92) * 2, (ry + 2) * 2)
        for wide, color in ((30, (40, 74, 110)), (16, (110, 200, 255)), (6, (236, 250, 255))):
            v.draw.line([a, b], fill=mix((12, 20, 36), color, on * (0.65 + 0.35 * hum)), width=round(wide * (0.8 + 0.35 * hum)))
        v.glow(*b, 190 + 60 * hum, (255, 206, 140), on * hum)
        v.glow(*a, 90, (120, 210, 255), on * 0.8)
    v.ship(x, y, flame=0.12)
    return "Mining laser", "a hum while it fires"


def touchdown(v, t, part):
    r, start = v.real(t), v.force.starts[0][0]
    since = (r - start) * 5
    v.sky((40, 58, 96), (206, 156, 122))
    v.hills(260, 0, ((104, 92, 104), (70, 66, 80)))
    v.draw.rectangle([0, 398 * 2, W, H], fill=(56, 60, 72))
    v.draw.rounded_rectangle([250 * 2, 384 * 2, 830 * 2, H + 60], 14, fill=(66, 76, 92))
    v.draw.rectangle([250 * 2, 384 * 2, 830 * 2, 384 * 2 + 10], fill=(242, 190, 76))
    down = min(1.0, (t / (start * 5)) ** 1.0)
    press = soft(since / 0.12) * math.exp(-max(0, since - 0.12) * 1.6) if since > 0 else 0
    y = between(130, 317, down) + 10 * press
    v.ship(530, y, turn=3 * (1 - down), gear=1.0, flame=0.2 * (1 - soft(since / 0.8)), press=press)
    if 0 < since < 2.6:                                # dust, to both sides
        for n, (way, speed, long) in enumerate(v.bits):
            side = 1 if n % 2 else -1
            far = (60 + 330 * speed) * (1 - math.exp(-since * 1.8))
            size, fade = 8 + 34 * long * soft(since), max(0.0, 1 - since / (1.2 + 1.3 * long))
            px, py = 530 + side * (90 + far), 380 - size * 0.8 - 26 * long * soft(since / 1.5)
            v.glow(px * 2, py * 2, size * 5, (214, 180, 150), 0.2 * fade)
    return "Touchdown", "a bump, and a firmer one when you land hard"

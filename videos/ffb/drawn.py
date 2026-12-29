"""The drawn pictures of video 5: a stick, a ship, and the force between them. `draw = "name"` in the storyboard calls draw_name.

A flight step has three parts: the stick on the left (stick.py), what happens to the ship (ship.py), and under it the force the
program sends for it, as it is worked out from the program's own code. All of it is on one clock, SLOW times slower than a real one.
A film of a real stick can take the drawn one's place: `left` is the only place that puts it into the picture.
"""
import math

from PIL import Image, ImageDraw

import ship
from cut import BACK, LINE, PICTURE, SOFT, WHITE, WIDE, font
from ship import WINDOW, View, mix, soft
from stick import AHEAD, PANEL, SIDE, SLOW, Force, Stick, between
from scffb import effects, limits

RIGHT, HEAD, FRAME, EDGE = 820, 160, (16, 23, 33), (52, 66, 84)
TRACE = (1060, 254)
GOOD, NO, MAYBE = (110, 222, 150), (255, 110, 96), (255, 200, 96)
STICKS, KEPT = {}, {}


FLOWS = True                    # the stick stands still between two steps, so nothing fades


def picture(step, t, _words, total):
    """The picture above the caption's bar, t seconds into a step of `total`."""
    if KEPT.get("step") != step["id"]:
        KEPT.clear()
        KEPT["step"] = step["id"]
    return globals()["draw_" + step["draw"].replace("-", "_")](t, total, step.get("with"))


def once(name, make):
    if name not in KEPT:
        KEPT[name] = make()
    return KEPT[name]


# --- The parts of a picture ---------------------------------------------------------------------------------------

def left(image, lean=(0, 0), level=(0, 0), stiff=0.0):
    """The stick's panel."""
    if "stick" not in STICKS:
        STICKS["stick"] = Stick()
    image.paste(STICKS["stick"].picture(lean, level, stiff), (0, 0))


def empty():
    return Image.new("RGB", (WIDE, PICTURE), BACK)


def head(image, name, about):
    draw = ImageDraw.Draw(image)
    draw.text((RIGHT, 62), name, font=font(70), fill=WHITE, anchor="lm")
    draw.text((RIGHT, 124), about, font=font(38, False), fill=SOFT, anchor="lm")


def framed(image, part, x, y):
    """A part of the picture with round corners and a thin edge."""
    cover = once("cover%d" % part.height, lambda: rounded(part.size))
    image.paste(part, (x, y), cover[0])
    image.paste(EDGE, (x, y), cover[1])


def rounded(size):
    big = [Image.new("L", (size[0] * 2, size[1] * 2), 0) for _ in range(2)]
    box = [0, 0, size[0] * 2 - 1, size[1] * 2 - 1]
    ImageDraw.Draw(big[0]).rounded_rectangle(box, 32, fill=255)
    ImageDraw.Draw(big[1]).rounded_rectangle(box, 32, outline=255, width=4)
    return [b.reduce(2) for b in big]


def trace(force, clock, t, total, mark=None):
    """The force so far: a line for each way the stick moves."""
    w, h = TRACE[0] * 2, TRACE[1] * 2
    middle, one, x0, x1 = h * 0.56, h * 0.34 / limits.HARD_CAP_PCT, 28, w - 28
    used = [axis for axis in "xy" if any(force.force[axis])]

    def back():
        image = Image.new("RGB", (w, h), FRAME)
        draw = ImageDraw.Draw(image)
        for y in (middle - one * limits.HARD_CAP_PCT, middle + one * limits.HARD_CAP_PCT):
            for x in range(x0, x1, 40):
                draw.line([(x, y), (x + 20, y)], fill=(122, 92, 88), width=3)
        draw.line([(x0, middle), (x1, middle)], fill=(58, 74, 94), width=3)
        draw.text((x1, middle - one * limits.HARD_CAP_PCT - 32), "%d %%: never more" % limits.HARD_CAP_PCT, font=font(44, False), fill=(206, 146, 136), anchor="rm")
        x = x0
        for axis, words, color in (("x", "side to side", SIDE), ("y", "forward and back", AHEAD)):
            if axis in used:
                draw.rounded_rectangle([x, 36, x + 44, 48], 6, fill=color)
                draw.text((x + 62, 42), words, font=font(44, False), fill=color, anchor="lm")
                x += 62 + font(44, False).getlength(words) + 60
        lines = {}
        for axis in used:
            points, n = [], 0
            while n * 0.0025 <= total:
                s = n * 0.0025
                points.append((s, (x0 + (x1 - x0) * s / total, middle - one * force.of(force.force, axis, clock(s)))))
                n += 1
            lines[axis] = points
        return image, lines
    still, lines = once("trace", back)
    image = still.copy()
    draw = ImageDraw.Draw(image)
    x = x0 + (x1 - x0) * t / total
    if len(force.spring) > 1:
        area = [(x0 + (x - x0) * n / 60, h - 6 - 96 * min(1.0, force.stiff(clock(t * n / 60)) / 50)) for n in range(61)]
        draw.polygon([(x0, h), *area, (x, h)], fill=(34, 74, 92))
        draw.line(area, fill=(150, 236, 255), width=5)
        draw.text((x0 + 8, h - 30), "stiffness", font=font(40, False), fill=(150, 236, 255), anchor="lm")
    for axis, color in (("x", SIDE), ("y", AHEAD)):
        if axis in used:
            shown = [p for s, p in lines[axis][:int(t / 0.0025) + 1]]
            if len(shown) > 1:
                draw.line(shown, fill=color, width=7, joint="curve")
            y = shown[-1][1] if shown else middle
            draw.ellipse([x - 11, y - 11, x + 11, y + 11], fill=WHITE if force.level(clock(t))["xy".index(axis)] else color)
    if mark:
        mark(draw, lambda s: x0 + (x1 - x0) * s / total, h)
    return image.reduce(2)


def flight(t, total, scene, make, lean=None):
    """A step of the flight. `make(real seconds)` gives the force, and a clock from the step's time to the stick's where that is not simply slower."""
    force, clock = once("force", lambda: make(total / SLOW))
    view = once("view", lambda: View(force, clock))
    image = empty()
    r = clock(t)
    more = lean(t, r) if lean else (0, 0)
    left(image, tuple(a + b for a, b in zip(force.tilt(r), more)), force.level(r), min(1.0, force.stiff(r) / 45))
    name, about = scene(view, t, t / total)
    head(image, name, about)
    framed(image, view.image.reduce(2), RIGHT, HEAD)
    framed(image, trace(force, clock, t, total), RIGHT, HEAD + WINDOW[1] + 24)
    return image


def slower(t):
    return t / SLOW


# --- The flight ---------------------------------------------------------------------------------------------------

def draw_hello(t, total, _):
    def make(r):
        force = Force(r, lambda s: {"boost_engaged": 0.02 <= s < 0.52 * r, "warn_hit": "MAJOR_ON" if s >= 0.66 * r else "NOMINAL"})
        force.off = 0.52 * r
        return force, slower

    def scene(v, s, part):
        ship.boost(v, s, part)
        ship.struck(v, v.real(s), v.force.starts[-1][0], 640, 214, 0.8)
        return "Your ship, in your stick", "33 effects, on a MOZA AB6"
    return flight(t, total, scene, make)


def draw_gear(t, total, _):
    def make(r):
        return Force(r, lambda s: {"gear": "DEPLOYED" if s < 0.08 * r else "RETRACTING" if s < 0.62 * r else "RETRACTED"}), slower
    return flight(t, total, ship.gear, make)


def draw_boost(t, total, _):
    def make(r):
        force = Force(r, lambda s: {"boost_engaged": 0.1 * r <= s < 0.86 * r})
        force.off = 0.86 * r
        return force, slower
    return flight(t, total, ship.boost, make)


def draw_turn(t, total, _):
    def make(r):
        return Force(r, lambda s: {"g_force": 1 + 7 * soft((s + 0.25) / (0.75 * r))}), slower
    force = KEPT["force"][0] if "force" in KEPT else None
    pull = soft(((force.g(t / SLOW) if force else 1.0) - 1) / 7)
    return flight(t, total, ship.turn, make, lambda s, r: (0, -13 * pull))


def draw_guns(t, total, _):
    def make(r):
        force = Force(r, presses=[(1, 0.06 * r, 0.9 * r)])
        force.off = 0.9 * r
        return force, slower
    return flight(t, total, ship.guns, make)


def draw_guns_more(t, total, _):
    """The nine that follow buttons, beside the rest."""
    image = empty()
    left(image)
    head(image, "Nine follow a button", "of my own bindings: switch them off if yours are others")
    draw = ImageDraw.Draw(image)
    names(draw, t, 0.2, lambda name: AHEAD if name in BUTTONS else (70, 88, 108), lambda name: name in BUTTONS)
    return image


def draw_hit(t, total, _):
    def make(r):
        return Force(r, lambda s: {"warn_hit": "MAJOR_ON" if s >= 0.12 * r else "NOMINAL"}), slower
    return flight(t, total, ship.hit, make)


def draw_shields(t, total, _):
    def make(r):
        return Force(r, lambda s: {"warn_shld": "MAJOR_ON" if s >= 0.12 * r else "NOMINAL"}), slower
    return flight(t, total, ship.shields, make)


def draw_quantum(t, total, _):
    def make(r):
        end, there = 6.0, 0.56 * total
        force = Force(end + r, lambda s: {"jump": 0.05 <= s < end, "esp": s < 0.05, "g_safe": not 0.05 <= s < end, "master": "NAV"})
        force.cut = there
        return force, lambda s: s / SLOW if s < there else end - 0.1 + (s - there) / SLOW
    return flight(t, total, ship.quantum, make)


def draw_laser(t, total, _):
    def make(r):
        force = Force(r, lambda s: {"op_mode": "MINING"}, presses=[(1, 0.08 * r, 0.08 * r + 0.08), (1, 0.9 * r, 0.9 * r + 0.08)], knob=20)
        force.off = 0.9 * r
        return force, slower
    return flight(t, total, ship.laser, make)


def draw_touchdown(t, total, _):
    def make(r):
        down = 0.4 * r
        return Force(r, lambda s: {"landed": s >= down, "gear": "DEPLOYED", "vertical_speed_mps": -3.0 if s < down else 0.0, "speed_mps": 3.0 if s < down else 0.0,
                                   "radar_altitude_m": 1.6 if s >= down else 0.2 + 3 * (down - s)}), slower
    return flight(t, total, ship.touchdown, make)


# --- What it is ---------------------------------------------------------------------------------------------------

BUTTONS = ("gunfire", "missile_launch", "ping", "laser", "module", "tool_mode", "jettison", "beam", "tractor")
SPELLED = {"vtol": "VTOL", "hit": "Hits", "ping": "Radar ping", "beam": "Salvage beam", "laser": "Mining laser", "module": "Mining module", "power": "Power plant", "switch": "Light switch",
           "tunnel": "Jump tunnel", "fuel": "Low fuel", "thrust": "Hard turns", "quantum": "Quantum jump", "countermeasure": "Decoys", "gear": "Landing gear", "tractor": "Tractor beam",
           "buffet": "Thick air", "air_edge": "Hangar air", "proximity": "Too close"}


def names(draw, t, begin, color, loud=lambda name: False):
    """All the effects by name, one after another."""
    for n, name in enumerate(effects.EFFECTS):
        since = t - begin - n * 0.05
        if since <= 0:
            continue
        x, y, w = RIGHT + 358 * (n % 3), 190 + 62 * (n // 3), 340
        part = soft(since / 0.3)
        draw.rounded_rectangle([x, y, x + w, y + 50], 10, fill=mix(BACK, mix(FRAME, color(name), 0.34 if loud(name) else 0.16), part), outline=mix(BACK, color(name), part * 0.9), width=2)
        draw.text((x + w / 2, y + 25), SPELLED.get(name, name.replace("_", " ").capitalize()), font=font(32, loud(name)), fill=mix(BACK, WHITE if loud(name) else SOFT, part), anchor="mm")


def tick(draw, x, y, kind, size=40):
    """A sign in a circle: yes, no, or a question."""
    color = {"yes": GOOD, "no": NO, "?": MAYBE}[kind]
    draw.ellipse([x - size, y - size, x + size, y + size], fill=mix(BACK, color, 0.22), outline=color, width=5)
    if kind == "?":
        draw.text((x, y), "?", font=font(int(size * 1.3)), fill=color, anchor="mm")
        return
    for path in (((-0.42, 0.02), (-0.1, 0.36), (0.46, -0.34)),) if kind == "yes" else (((-0.36, -0.36), (0.36, 0.36)), ((-0.36, 0.36), (0.36, -0.36))):
        draw.line([(x + a * size, y + b * size) for a, b in path], fill=color, width=9, joint="curve")


def draw_bases(t, total, _):
    image = empty()
    left(image)
    draw = ImageDraw.Draw(image)
    draw.text((RIGHT, 96), "Which base?", font=font(84), fill=WHITE, anchor="lm")
    for n, (kind, name, about) in enumerate((("yes", "MOZA AB6", "made for it, and tested on it"), ("?", "Other MOZA bases", "not tested"), ("no", "Other brands", "they don't work with it"))):
        part = soft((t - (0.5, 2.6, 4.6)[n] * total / 7.5) / 0.4)
        y = 268 + 210 * n
        if part > 0:
            draw.rounded_rectangle([RIGHT, y - 86, RIGHT + 1040, y + 86], 20, fill=mix(BACK, FRAME, part), outline=mix(BACK, EDGE, part), width=2)
        if part > 0.6:
            tick(draw, RIGHT + 92, y, kind, 46)
        draw.text((RIGHT + 176, y - 26), name, font=font(60), fill=mix(BACK, WHITE, part), anchor="lm")
        draw.text((RIGHT + 176, y + 38), about, font=font(40, False), fill=mix(BACK, SOFT, part), anchor="lm")
    return image


def draw_spring(t, total, _):
    """The base's own spring: the stick is pushed aside, let go, and comes back."""
    image = empty()
    lean = [0.0, 0.0]
    for begin, way in ((0.3, (15, 0)), (2.9, (-6, -13))):
        push, free = soft((t - begin) / 0.6), t - begin - 0.95
        now = push if free < 0 else math.exp(-free * 4.2) * math.cos(free * 11)
        lean = [a + b * now for a, b in zip(lean, way)]
    half = total * 0.5
    part = soft((t - half) / 0.5)
    left(image, lean, stiff=0.55 * (1 - part) + 0.1)
    draw = ImageDraw.Draw(image)
    if t < half:
        head(image, "Without it", "a spring brings the stick back to the middle")
        names(draw, t + 99, 0, lambda name: (40, 50, 64))
    else:
        head(image, "With it: %d effects" % len(effects.EFFECTS), "each with its own switch, and its own strength")
        names(draw, t, half + 0.2, lambda name: LINE)
    return image


# --- Switching it on, and when nothing is felt --------------------------------------------------------------------

STEPS = (("Setup", (("Pick", "1. Force feedback"), ("The helper it asks about", "Yes"))),
         ("Star Citizen", (("Game Telemetry", "Yes"), ("Game Telemetry Actions", "No"))),
         ("MOZA Cockpit", (("Force feedback mode", "Integrated"), ("Force feedback", "On"), ("Spring", "above 0"))))
CHECKS = (("Game Telemetry is on", "in Star Citizen's options"), ("MOZA Cockpit is running", "and the AB6 is on Integrated, with force feedback on"),
          ("You sit in a ship", "in a pilot's or crew seat, with the game in front"))


def box(draw, n, now, t, y, high):
    """The row of one of the three things. Gives back how bright it is."""
    here = soft(t / 0.35) if n == now else 1.0 if n < now else 0.0
    past = n < now
    draw.rounded_rectangle([120, y, WIDE - 120, y + high], 22, fill=mix(BACK, (22, 34, 48) if not past else FRAME, 0.4 + 0.6 * here), outline=mix(EDGE, LINE, here if not past else 0.0), width=4 if n == now else 2)
    bright = 1.0 if n == now else 0.72 if past else 0.34
    x, middle = 226, y + high / 2
    if past or n == now and t > 2.0 and high < 200:
        tick(draw, x, middle, "yes", 46)
    else:
        draw.ellipse([x - 46, middle - 46, x + 46, middle + 46], fill=mix(BACK, LINE, 0.9 * bright))
        draw.text((x, middle), str(n), font=font(56), fill=BACK, anchor="mm")
    return bright


def draw_switch_on(t, total, now):
    image = empty()
    draw = ImageDraw.Draw(image)
    for n, (name, settings) in enumerate(STEPS, 1):
        y = 46 + 276 * (n - 1)
        bright = box(draw, n, now, t, y, 250)
        draw.text((320, y + 66), name, font=font(60), fill=mix(BACK, WHITE, bright), anchor="lm")
        x = 320
        for k, (what, value) in enumerate(settings):
            set_ = soft((t - 0.9 - k * (total - 2.4) / max(1, len(settings))) / 0.3) if n == now else 1.0 if n < now else 0.0
            a, b = font(38, False), font(42)
            wide = max(a.getlength(what), b.getlength(value) + 56)
            draw.text((x, y + 128), what, font=a, fill=mix(BACK, SOFT, bright), anchor="lm")
            draw.rounded_rectangle([x, y + 158, x + b.getlength(value) + 56, y + 222], 12, fill=mix((30, 40, 54), LINE, set_ * bright), outline=mix(BACK, EDGE, bright), width=2)
            draw.text((x + 28, y + 190), value, font=b, fill=mix(mix(BACK, SOFT, bright), BACK, set_), anchor="lm")
            x += wide + 64
    return image


def draw_checks(t, total, now):
    image = empty()
    draw = ImageDraw.Draw(image)
    for n, (name, about) in enumerate(CHECKS, 1):
        y = 60 + 272 * (n - 1)
        bright = box(draw, n, now, t, y, 236)
        draw.text((330, y + 86), name, font=font(68), fill=mix(BACK, WHITE, bright), anchor="lm")
        draw.text((330, y + 160), about, font=font(44, False), fill=mix(BACK, SOFT, bright), anchor="lm")
    return image


# --- Why it is safe -----------------------------------------------------------------------------------------------

def draw_ceiling(t, total, _):
    """A gauge of all the base can do, and the part that is ever used."""
    image = empty()
    draw = ImageDraw.Draw(image)
    x0, x1, y0, y1 = 140, WIDE - 140, 330, 520
    cap, grow = limits.HARD_CAP_PCT / 100, soft(t / 1.2)
    draw.text((x0, 120), "All your base can do", font=font(72), fill=WHITE, anchor="lm")
    draw.text((x0, 196), "and the part this program can use", font=font(46, False), fill=SOFT, anchor="lm")
    draw.rounded_rectangle([x0, y0, x1, y1], 24, fill=(24, 32, 44), outline=EDGE, width=3)
    for x in range(int(between(x0, x1, cap)) + 34, x1 - 10, 44):                 # what is never used
        draw.line([(x, y1 - 14), (min(x + 100, x1 - 12), y0 + 14)], fill=(36, 46, 60), width=5)
    draw.rounded_rectangle([x0, y0, between(x0, x1, cap * grow), y1], 24, fill=(30, 92, 110))
    wave = 0.5 + 0.5 * math.sin(t * 7)
    one = limits.SIZE_PCT / 100
    draw.rounded_rectangle([x0, y0 + 40, between(x0, x1, one * grow * (0.55 + 0.45 * wave)), y1 - 40], 18, fill=LINE)
    wall = between(x0, x1, cap)
    if grow > 0.95:
        draw.line([(wall, y0 - 44), (wall, y1 + 44)], fill=NO, width=10)
        draw.text((wall + 34, y1 + 96), "%d %%: never more" % limits.HARD_CAP_PCT, font=font(64), fill=(255, 150, 136), anchor="lm")
        draw.text((wall + 34, y1 + 162), "no setting can raise it", font=font(42, False), fill=SOFT, anchor="lm")
        draw.text((x0, y1 + 96), "one effect: up to %d %%" % limits.SIZE_PCT, font=font(44), fill=LINE, anchor="lm")
    draw.text((x1, y0 - 34), "100 %", font=font(44, False), fill=SOFT, anchor="rm")
    return image


def draw_half_second(t, total, _):
    """A boost, and the program stopped in the middle of it."""
    stop = 0.4 * total / SLOW

    def make():
        force = Force(total / SLOW, lambda s: {"boost_engaged": s >= 0.02}, ends=stop)
        return force
    force = once("force", make)
    image = empty()
    r = t / SLOW
    left(image, force.tilt(r), force.level(r))
    quiet = max(n for axis in "xy" for n, value in enumerate(force.force[axis]) if value) * 0.0005
    over = r >= stop
    head(image, "The program stops" if over else "A boost", "and half a second later at most, your stick is quiet" if over else "the program sends it again and again")

    def mark(draw, at, h):
        if over:
            x = at(stop * SLOW)
            draw.line([(x, 90), (x, h - 20)], fill=NO, width=8)
            draw.text((x + 22, h - 44), "stopped", font=font(48), fill=NO, anchor="lm")
        if r >= quiet:
            x = at(quiet * SLOW)
            draw.line([(x, 90), (x, h - 20)], fill=GOOD, width=8)
            draw.text((x + 22, h - 44), "quiet", font=font(48), fill=GOOD, anchor="lm")
    part = trace(force, slower, t, total, mark)
    framed(image, part, RIGHT, 260)
    draw = ImageDraw.Draw(image)
    if over:
        kind, words = ("yes", "Quiet: %.1f seconds after the stop" % (quiet - stop)) if r >= quiet else ("no", "Stopped: nothing new is sent")
        tick(draw, RIGHT + 56, 620, kind, 44)
        draw.text((RIGHT + 130, 620), words, font=font(50), fill=WHITE, anchor="lm")
    return image


def draw_untouched(t, total, _):
    image = empty()
    lean = [0.0, 0.0]
    for begin, way in ((0.4, (14, 0)), (3.2, (-5, -13))):
        push, free = soft((t - begin) / 0.6), t - begin - 0.95
        lean = [a + b * (push if free < 0 else math.exp(-free * 4.2) * math.cos(free * 11)) for a, b in zip(lean, way)]
    left(image, lean, stiff=0.4)
    draw = ImageDraw.Draw(image)
    draw.text((RIGHT, 96), "It stays your stick", font=font(84), fill=WHITE, anchor="lm")
    for n, (name, about) in enumerate((("Your base's settings", "nothing is written to them"), ("MOZA Cockpit", "nothing is changed in it"), ("Switched off", "your stick feels just like before"))):
        part = soft((t - (0.4, 1.4, 3.4)[n] * total / 6) / 0.4)
        y = 268 + 210 * n
        if part > 0:
            draw.rounded_rectangle([RIGHT, y - 86, RIGHT + 1040, y + 86], 20, fill=mix(BACK, FRAME, part), outline=mix(BACK, EDGE, part), width=2)
        if part > 0.6:
            tick(draw, RIGHT + 92, y, "yes", 46)
        draw.text((RIGHT + 176, y - 26), name, font=font(60), fill=mix(BACK, WHITE, part), anchor="lm")
        draw.text((RIGHT + 176, y + 38), about, font=font(40, False), fill=mix(BACK, SOFT, part), anchor="lm")
    return image

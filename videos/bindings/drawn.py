"""The drawn pictures of video 4: the printable cards with a light on what is named, the game's Load window, plain drawings.

A step's `draw` is a function draw_<name>(step, t, words, seconds) here: the picture at `t` seconds of the step, whose words
take `words` of its `seconds`. A thing appears with the word it is named by (its `word`: a piece of the step's `say`).

Where a button is on a card comes from tools/regen_cards.py, which made the card. What it does is a Row's text, with the
action it has in MOZA.xml beside it: test_bindings.py fails when the two part. A picture that is only drawn says "Drawing"
in its small line (the storyboard's `note`).
"""
import functools
import re
import sys
from typing import NamedTuple

from PIL import Image, ImageDraw, ImageFilter

from cut import BACK, LINE, PICTURE, SOFT, WHITE, WIDE, font
from desk import EDGE, FRAME
from story import REPO, VIDEOS

sys.path.append(str(REPO / "tools"))
import regen_cards  # noqa: E402

FLYING, MINING, SALVAGE = LINE, (240, 170, 60), (78, 205, 180)       # the cards' own colors for the modes, lighter for the dark
ON_PAPER = {FLYING: (0, 132, 170), MINING: (206, 122, 0), SALVAGE: (0, 128, 112)}
QUIET, PANEL = (104, 122, 140), (20, 28, 40)
PAPER = 1240                                # the card is on the left, this wide; what the light means stands beside it
SEEN = 2184 / 3720                          # the places below were read off a card shown this much smaller
PAD = 700                                   # the dark around a card, for a look from further away
FILES = {"stick": ("MOZA_MHG_AB6_ref", "js1", ("mhg_front", "mhg_side", "ab6_base")),
         "throttle": ("MOZA_MTQ_ref", "js2", ("mtq_right", "mtq_left", "mtq_panel"))}


class Row(NamedTuple):
    word: str                               # it appears with this piece of the words
    buttons: tuple                          # the numbers on the card
    text: str                               # what the picture says they do
    actions: tuple                          # "actionmap/action" in MOZA.xml, one a button; ("*",) stands for all of them
    view: tuple                             # the part of the card that is looked at: x, y and height
    also: tuple = ()                        # more places in the light: (x, y, radius), where the control itself is drawn
    badge: str = ""                         # instead of the numbers


SIDE, FRONT, BASE = (650, 150, 440), (24, 128, 490), (330, 1062, 480)
TRIGGER, TOP, LEFT_HAT = (1040, 386, 30), (355, 389, 40), (291, 440, 36)
RIGHT_HAT, ROCKER, PRESSED = (429, 377, 36), (1097, 300, 48), (1097, 301, 17)
KEYS, PANEL_ALL, KNOB = (372, 1220, 338), (160, 870, 670), (560, 1130, 330)
STRAFES = tuple("spaceship_movement/v_strafe_" + way for way in ("up", "right", "down", "left"))
ASSIGN = "spaceship_power/v_engineering_assignment_"
MOVE = "spaceship_movement/"

CARDS = {
    "trigger": ("stick", "The trigger", [
        Row("The trigger", (), "Two steps", (), SIDE, (TRIGGER,)),
        Row("The first", (1,), "Guns, group 1", ("spaceship_weapons/v_weapon_preset_fire_guns0",), SIDE),
        Row("the second", (6,), "Guns, group 2", ("spaceship_weapons/v_weapon_preset_fire_guns1",), SIDE)]),
    "top": ("stick", "The little stick", [
        Row("slides", (25, 26, 27, 28), "Slide up, right, down, left", STRAFES, FRONT, (TOP,), "25-28"),
        Row("Press it", (29,), "Hold: full reverse", (MOVE + "v_strafe_back",), FRONT)]),
    "enemies": ("stick", "The left hat", [
        Row("Left or right", (8, 10), "Next and previous enemy", ("spaceship_targeting_advanced/v_target_cycle_hostile_fwd",
            "spaceship_targeting_advanced/v_target_cycle_hostile_back"), FRONT, (LEFT_HAT,), "8, 10"),
        Row("a press", (11,), "Lock on", ("spaceship_targeting/v_target_lock_selected",), FRONT),
        Row("up throws", (7,), "Decoy", ("spaceship_defensive/v_weapon_countermeasure_decoy_launch",), FRONT)]),
    "power": ("stick", "The base", [
        Row("the weapons", (49,), "More for the weapons", (ASSIGN + "weapons_increase",), BASE),
        Row("the engines", (50,), "More for the engines", (ASSIGN + "engine_increase",), BASE),
        Row("the shields", (51,), "More for the shields", (ASSIGN + "shields_increase",), BASE),
        Row("hold this one", (56,), "Hold: all to the shields", (ASSIGN + "shields_max",), BASE)]),
    "trip": ("throttle", "The keys", [
        Row("Switch to travel", (5,), "Travel mode (NAV)", (MOVE + "v_master_mode_cycle",), KEYS),
        Row("open the map", (6,), "Map", ("spaceship_hud/v_starmap",), KEYS),
        Row("jump", (7,), "Quantum jump", ("spaceship_quantum/v_toggle_qdrive_engagement",), KEYS),
        Row("ask for", (8,), "Ask for a landing pad", (MOVE + "v_atc_request",), KEYS),
        Row("Autoland", (10,), "Autoland", (MOVE + "v_autoland",), KEYS)]),
    "levers": ("throttle", "The levers", [
        Row("The two big", (), "Throttle", (MOVE + "v_strafe_forward",), (292, 880, 400), ((558, 1070, 50), (651, 1070, 50))),
        Row("the one that", (29, 30), "Landing gear up, down", (MOVE + "v_retract_landing_system", MOVE + "v_deploy_landing_system"),
            (530, 1240, 330), ((776, 1483, 38),), "29, 30")]),
    "knob": ("throttle", "The knob", [
        Row("guns", (17,), "Guns", ("seat_general/v_set_guns_mode",), KNOB, ((764, 1290, 42),)),
        Row("missiles", (18,), "Missiles", ("seat_general/v_set_missile_mode",), KNOB),
        Row("scanning", (19,), "Scanning", ("seat_general/v_set_scan_mode",), KNOB),
        Row("mining", (20,), "Mining", ("seat_general/v_set_mining_mode",), KNOB),
        Row("salvage", (21,), "Salvage", ("seat_general/v_set_salvage_mode",), KNOB)]),
}
GRIP = (24, 40, 880)                        # both drawings of the grip
AXIS = {MOVE + "v_strafe_forward": "js2_roty"}         # what is no button


class Job(NamedTuple):
    """A control that has another job in each mode: what it is called, and a Row for flying, mining and salvage."""
    name: str
    flying: Row
    mining: Row
    salvage: Row


SM, SS = "spaceship_mining/", "spaceship_salvage/"
JOBS = [
    Job("Trigger",
        Row("", (1,), "Guns", ("spaceship_weapons/v_weapon_preset_fire_guns0",), SIDE, (TRIGGER,)),
        Row("The same trigger", (1,), "Mining laser on / off", (SM + "v_toggle_mining_laser_fire",), SIDE, (TRIGGER,)),
        Row("they all", (1,), "Salvage beam on / off", (SS + "v_salvage_toggle_fire_focused",), GRIP, (TRIGGER,))),
    Job("Right hat",
        Row("", (12, 13), "Next target", ("spaceship_targeting_advanced/v_target_cycle_subitem_fwd", "spaceship_targeting_advanced/v_target_cycle_attacker_fwd"), FRONT, (RIGHT_HAT,)),
        Row("the hat", (12, 13, 14), "Laser modules 1, 2, 3", tuple(SM + "v_mining_use_consumable%d" % n for n in (1, 2, 3)), (150, 170, 440), (RIGHT_HAT,)),
        Row("change again", (12, 13, 15), "Pick a salvage head", tuple(SS + "v_salvage_focus_" + n for n in ("all_heads", "right", "left")), GRIP, (RIGHT_HAT,))),
    Job("Thumb rocker",
        Row("", (22, 23), "Weapon presets", ("spaceship_weapons/v_weapon_preset_next", "spaceship_weapons/v_weapon_preset_prev"), SIDE, (ROCKER,)),
        Row("Your thumb", (22, 23), "Laser power", (SM + "v_increase_mining_throttle", SM + "v_decrease_mining_throttle"), (778, 130, 340), (ROCKER,)),
        Row("Your hand", (22, 23), "Beam spacing", (SS + "v_salvage_increase_beam_spacing", SS + "v_salvage_decrease_beam_spacing"), GRIP, (ROCKER,))),
    Job("Rocker, pressed",
        Row("", (24,), "Aim mode", ("spaceship_weapons/v_weapon_aim_type_cycle",), SIDE, (PRESSED,)),
        Row("a press", (24,), "Break, or collect", (SM + "v_toggle_mining_laser_type",), (778, 130, 340), (PRESSED,)),
        Row("stays where", (24,), "Break, crumble, collect", (SS + "v_salvage_cycle_modifiers_structural",), GRIP, (PRESSED,))),
]


# --- Small things ---------------------------------------------------------------------------------------------------

def soft(part):
    part = min(1.0, max(0.0, part))
    return part * part * (3 - 2 * part)


def mix(a, b, part):
    return tuple(round(x + (y - x) * part) for x, y in zip(a, b))


def when(step, word, words):
    """The second at which `word` is spoken: its place in the line, a little early, as an eye is quicker than an ear."""
    at = step["say"].find(word)
    if at < 0:
        raise ValueError("%s: its words have no %r." % (step["id"], word))
    return max(0.0, words * at / len(step["say"]) - 0.12)


def write(draw, at, text, size, color, bold=True, anchor="lm", room=None):
    """A line of words, or two when there is no room for one. Gives back how many it took."""
    letters = font(size, bold)
    if room and letters.getlength(text) > room:
        cuts = [i for i, c in enumerate(text) if c == " "]
        cut = min(cuts, key=lambda i: max(letters.getlength(text[:i]), letters.getlength(text[i:])))
        for n, part in enumerate((text[:cut], text[cut + 1:])):
            draw.text((at[0], at[1] + (n - 0.5) * size * 1.14), part, font=letters, fill=color, anchor=anchor)
        return 2
    draw.text(at, text, font=letters, fill=color, anchor=anchor)
    return 1


def ground(color=BACK):
    return Image.new("RGB", (WIDE, PICTURE), color)


def box(draw, area, fill, edge=None, round_=18, width=3):
    draw.rounded_rectangle(area, round_, fill=fill, outline=edge, width=width)


# --- A card, and the light on it --------------------------------------------------------------------------------------

@functools.lru_cache(4)
def sheet(name):
    """A card as it is printed, on the dark."""
    paper = Image.open(REPO / "cards" / (FILES[name][0] + ".png")).convert("RGB")
    whole = Image.new("RGB", (paper.width + 2 * PAD, paper.height + 2 * PAD), BACK)
    whole.paste(paper, (PAD, PAD))
    return whole


@functools.lru_cache(4)
def places(name):
    """{button: (x, y)} on the card's picture, from the script that made the card and the card's own .svg."""
    file, device, views = FILES[name]
    art = {v["Id"]: v["Box"] for v in regen_cards.CARD_ART}
    drawn = re.findall(r"<image xlink:href='[^']*' x='([\d.]+)' y='([\d.]+)' width='([\d.]+)'",
                       (REPO / "cards" / (file + ".svg")).read_text(encoding="utf-8"))
    order = views if name == "stick" else ("mtq_right", "mtq_left", "mtq_panel")
    found = {}
    for view, (x, y, w) in zip(order, drawn):
        x0, y0, x1, y1 = art[view]
        k = float(w) / (x1 - x0)
        for n, (a, b) in regen_cards.DISCS[device].items():
            if x0 <= a <= x1 and y0 <= b <= y1 and (view == "ab6_base") == (device == "js1" and n >= 49):
                found[n] = (2 * (float(x) + (a - x0) * k), 2 * (float(y) + (b - y0) * k))
    return found


def spots(name, row):
    """The places of a row in the light: (x, y, radius) on the card's picture."""
    also = [(x / SEEN, y / SEEN, r / SEEN) for x, y, r in row.also]
    numbers = [(*places(name)[n], 40) for n in row.buttons]
    return [(x, y, r) for x, y, r in numbers if not any((x - a) ** 2 + (y - b) ** 2 < c * c for a, b, c in also)] + also


def looked_at(view, wide=PAPER):
    """x, y, w, h on the card's picture."""
    x, y, h = (v / SEEN for v in view)
    return [x, y, h * wide / PICTURE, h]


def travel(cues, t, takes=0.8):
    """The camera at `t`: `cues` are (second, box), each box reached softly from the one before."""
    now = list(cues[0][1])
    for at, target in cues[1:]:
        part = soft((t - at + 0.25) / takes)
        now = [a + (b - a) * part for a, b in zip(now, target)]
    return now


def nearer(view, part):
    """A little closer over the step, so that no picture stands still."""
    x, y, w, h = view
    k = 0.03 * part
    return [x + w * k / 2, y + h * k / 2, w * (1 - k), h * (1 - k)]


@functools.lru_cache(256)
def ring(radius, color):
    size = radius * 2 + 40
    big = Image.new("RGBA", (size * 3, size * 3), color + (0,))
    r, middle = radius * 3, size * 3 // 2
    ImageDraw.Draw(big).ellipse([middle - r, middle - r, middle + r, middle + r], outline=color + (255,), width=21)
    return big.resize((size, size), Image.LANCZOS)


def lit(picture, view, lights, dim=0.42, dark=(20, 28, 40)):
    """The picture darker by `dim`, but for the `lights`: (x, y, radius, how much from 0 to 1, how fresh from 0 to 1, color)."""
    k = picture.width / view[2]
    seen = [((x - view[0]) * k, (y - view[1]) * k, r * k, much, fresh, color) for x, y, r, much, fresh, color in lights if much > 0]
    small = Image.new("L", (picture.width // 4, picture.height // 4), 0)
    draw = ImageDraw.Draw(small)
    for x, y, r, much, _, _ in sorted(seen, key=lambda s: s[3]):
        draw.ellipse([(x - r) / 4 - 2, (y - r) / 4 - 2, (x + r) / 4 + 2, (y + r) / 4 + 2], fill=round(255 * much))
    mask = small.filter(ImageFilter.GaussianBlur(2)).resize(picture.size, Image.BILINEAR)
    done = Image.composite(picture, Image.blend(picture, Image.new("RGB", picture.size, dark), dim), mask)
    for x, y, r, much, fresh, color in seen:
        circle = ring(max(6, round(r * (1.05 + 0.5 * (1 - fresh)))), color)
        strength = much * min(1, fresh * 2)
        done.paste(circle, (round(x) - circle.width // 2, round(y) - circle.height // 2), circle.getchannel("A").point(lambda a: round(a * strength)))
    return done


def beside(picture):
    """The whole picture with the card on its left; the right is for the words."""
    whole = ground(PANEL)
    whole.paste(picture, (0, 0))
    draw = ImageDraw.Draw(whole)
    draw.rectangle([PAPER, 0, PAPER + 3, PICTURE], fill=EDGE)
    return whole, draw


def badge(draw, x, y, text, color):
    """A button's number as the card writes it."""
    wide = max(76, round(font(38).getlength(text)) + 34)
    box(draw, [x, y - 31, x + wide, y + 31], color, None, 12)
    draw.text((x + wide / 2, y), text, font=font(38), fill=(12, 18, 26), anchor="mm")
    return wide


def shown(row):
    return row.badge or ", ".join(map(str, row.buttons))


def picture(step, t, words, seconds):
    """The picture above the caption's bar, t seconds into a step."""
    return globals()["draw_" + step["draw"].replace("-", "_")](step, t, words, seconds)


def draw_card(step, t, words, seconds):
    """`with`: a name in CARDS. The light and the words come row by row."""
    name, title, rows = CARDS[step["with"]]
    cues = [when(step, row.word, words) for row in rows]
    first = looked_at(rows[0].view)
    start = [first[0] - first[2] * 0.22, first[1] - first[3] * 0.22, first[2] * 1.44, first[3] * 1.44]
    view = travel([(0, start), (0.25, first)] + [(cue, looked_at(row.view)) for cue, row in list(zip(cues, rows))[1:]], t, 0.9)
    lights = []
    for n, (cue, row) in enumerate(zip(cues, rows)):
        come = soft((t - cue) / 0.35)
        gone = soft((t - cues[n + 1]) / 0.35) if n + 1 < len(rows) else 0
        color = {"mining": MINING, "salvage": SALVAGE}.get(row.word, FLYING)
        for m, (x, y, r) in enumerate(spots(name, row)):
            itself = n == 0 and m >= len(spots(name, row)) - len(row.also)              # the control is in the light at once, its numbers with the words
            here = soft((t - 0.3) / 0.35) if itself else come
            lights.append((x, y, r, here if itself else here * (1 - 0.3 * gone), here, ON_PAPER[color] if itself else mix(ON_PAPER[color], QUIET, gone)))
    dim = 0.42 * (soft((t - 0.8) / 0.6) if step["with"] == "trigger" else 1)     # the card is white when it is first seen
    whole, draw = beside(lit(card_part(name, view), view, lights, dim))
    draw.text((PAPER + 56, 92), title, font=font(60), fill=WHITE, anchor="lm")
    draw.rectangle([PAPER + 56, 138, PAPER + 56 + round(120 * soft(t / 0.6)), 143], fill=LINE)
    y, high = 232, min(170, 640 // len(rows))
    for n, (cue, row) in enumerate(zip(cues, rows)):
        come = soft((t - cue) / 0.35)
        if come > 0:
            old = soft((t - cues[n + 1]) / 0.4) if n + 1 < len(rows) else 0
            color = {"mining": MINING, "salvage": SALVAGE}.get(row.word, FLYING)
            x = PAPER + 56 + round(36 * (1 - come))
            wide = badge(draw, x, y + n * high, shown(row), mix(PANEL, mix(color, QUIET, old * 0.6), come)) if shown(row) else -24
            write(draw, (x + wide + 24, y + n * high), row.text, 48, mix(PANEL, mix(WHITE, SOFT, old), come), room=WIDE - 30 - x - wide - 24)
    return whole


@functools.lru_cache(1)
def card_part_kept(name, view, wide):
    x, y, w, h = view
    return sheet(name).resize((wide, PICTURE), Image.BICUBIC, box=(x + PAD, y + PAD, x + w + PAD, y + h + PAD), reducing_gap=2.0)


def card_part(name, view, wide=PAPER):
    return card_part_kept(name, tuple(round(v, 1) for v in view), wide)


# --- One hand, three jobs ----------------------------------------------------------------------------------------------

MODES = (("Flying", FLYING), ("Mining", MINING), ("Salvage", SALVAGE))


def draw_jobs(step, t, words, seconds):
    """`with`: "mining", "power" or "salvage". The jobs of the hand change, one after the other, as they are named."""
    which = step["with"]
    before, after = (1, 2) if which == "salvage" else (0, 1)
    mine = range(0, 2) if which == "mining" else range(2, 4) if which == "power" else range(4)
    turn = 0.55 if which != "power" else -9                       # when the knob is turned
    rows = [(n, job[1 + before], job[1 + after]) for n, job in enumerate(JOBS)]
    cues = {n: when(step, new.word, words) for n, _, new in rows if n in mine}
    boxes = [(0, looked_at(GRIP))] + [(cue, looked_at(JOBS[n][1 + after].view)) for n, cue in cues.items()]
    if which == "power":
        boxes[0] = (0, looked_at(JOBS[1].mining.view))
    view = travel(boxes, t, 0.9)
    lights = []
    for n, cue in cues.items():
        come = soft((t - cue) / 0.35)
        lights += [(x, y, r, come, come, ON_PAPER[MODES[after][1]]) for x, y, r in spots("stick", JOBS[n][1 + after])]
    whole, draw = beside(lit(card_part("stick", view), view, lights))
    turned = soft((t - turn) / 0.4)
    x = PAPER + 40
    for n, (name, color) in enumerate(MODES):
        wide = (WIDE - PAPER - 80 - 24) // 3
        on = turned if n == after else 1 - turned if n == before else 0
        box(draw, [x, 40, x + wide, 112], mix(FRAME, color, on), None, 16)
        draw.text((x + wide / 2, 77), name, font=font(40), fill=mix(QUIET, (12, 18, 26), on), anchor="mm")
        x += wide + 12
    for n, old, new in rows:
        y = 205 + n * 178
        cue = cues.get(n, -9 if which == "power" and n < 2 else 999)
        change = soft((t - cue) / 0.4)
        color, text = (MODES[before][1], old.text) if change < 0.5 else (MODES[after][1], new.text)
        strength = abs(1 - 2 * change)
        named = change >= 0.5
        draw.text((PAPER + 50, y), JOBS[n].name, font=font(36, False), fill=SOFT, anchor="lm")
        write(draw, (PAPER + 50 + round(24 * (1 - strength)), y + 62), text, 52, mix(PANEL, color if named else mix(color, QUIET, 0.45), strength), room=WIDE - PAPER - 80)
        if n:
            draw.rectangle([PAPER + 50, y - 44, WIDE - 40, y - 42], fill=FRAME)
    return whole


# --- For whom ----------------------------------------------------------------------------------------------------------

GEAR = [("MHG grip", "MHG grip,", "stick", (680, 185, 640)), ("AB6 base", "AB6 base", "stick", (352, 950, 632)), ("MTQ throttle", "MTQ throttle", "throttle", (300, 895, 660))]
TILE = (560, 610)


@functools.lru_cache(1)
def tiles():
    made = []
    for _, _, name, (x, y, h) in GEAR:
        x, y, h = x / SEEN, y / SEEN, h / SEEN
        w = h * TILE[0] / TILE[1]
        made.append(sheet(name).resize(TILE, Image.LANCZOS, box=(x + PAD, y + PAD, x + w + PAD, y + h + PAD)))
    return made


def tile(whole, n, x, y, color, much):
    """One piece of the gear on its white tile. `much`: 1 in the light, 0 in the dark."""
    picture = Image.blend(Image.new("RGB", TILE, PANEL), tiles()[n], 0.25 + 0.75 * much)
    mask = Image.new("L", TILE, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, TILE[0] - 1, TILE[1] - 1], 28, fill=255)
    whole.paste(picture, (x, y), mask)
    draw = ImageDraw.Draw(whole)
    box(draw, [x - 4, y - 4, x + TILE[0] + 3, y + TILE[1] + 3], None, mix(FRAME, color, much), 30, 8)
    draw.text((x + TILE[0] / 2, y + TILE[1] + 70), GEAR[n][0], font=font(62), fill=mix(QUIET, WHITE, much), anchor="mm")


def draw_gear(step, t, words, seconds):
    whole = ground()
    for n, (_, word, _, _) in enumerate(GEAR):
        tile(whole, n, 60 + n * 620, 60 + round(24 * (1 - soft(t / 0.7))), LINE, 0.62 + 0.38 * soft((t - when(step, word, words)) / 0.4))
    return whole


def draw_others(step, t, words, seconds):
    """The gear goes back, and what works with any stick comes forward."""
    whole = ground()
    back = soft((t - when(step, "Then it won't", words)) / 0.5)
    for n in range(3):
        tile(whole, n, 60 + n * 620, 60, LINE, 1 - 0.95 * back)
    come = soft((t - when(step, "But SC", words)) / 0.5)
    if come > 0:
        draw = ImageDraw.Draw(whole)
        y = PICTURE - round(560 * come)
        draw.rectangle([0, y, WIDE, PICTURE], fill=PANEL)
        draw.rectangle([0, y, WIDE, y + 4], fill=LINE)
        draw.text((WIDE / 2, y + 88), "Works with any stick, throttle or gamepad", font=font(58), fill=WHITE, anchor="mm")
        for n, (name, says, word) in enumerate((("SC Dashboard", "A page beside your game", "SC Dashboard"), ("SC Guide", "The whole game in one window", "SC Guide"))):
            here = soft((t - when(step, word, words)) / 0.4)
            x = 150 + n * 830
            box(draw, [x, y + 170, x + 790, y + 470], mix(PANEL, FRAME, 0.4 + 0.6 * here), mix(FRAME, LINE, here), 26, 6)
            draw.text((x + 395, y + 275), name, font=font(88), fill=mix(QUIET, WHITE, here), anchor="mm")
            draw.text((x + 395, y + 385), says, font=font(48, False), fill=mix(QUIET, SOFT, here), anchor="mm")
    return whole


# --- The cards on paper --------------------------------------------------------------------------------------------------

@functools.lru_cache(8)
def page_of(name, high, tilt=0.0):
    """A card as a sheet of paper with its shadow."""
    paper = Image.open(REPO / "cards" / (FILES[name][0] + ".png")).convert("RGBA")
    paper = paper.resize((round(paper.width * high / paper.height), high), Image.LANCZOS, reducing_gap=3.0)
    whole = Image.new("RGBA", (paper.width + 80, paper.height + 80), (0, 0, 0, 0))
    ImageDraw.Draw(whole).rectangle([34, 40, 40 + paper.width + 6, 46 + paper.height], fill=(0, 0, 0, 170))
    whole = whole.filter(ImageFilter.GaussianBlur(12))
    whole.paste(paper, (40, 34))
    return whole.rotate(tilt, Image.BICUBIC, expand=True) if tilt else whole


def draw_sheets(step, t, words, seconds):
    """Both cards on the table; then one of them close, moving over what the buttons do in each mode."""
    close = when(step, "every button", words)
    if t < close:
        whole = ground((26, 33, 44))
        for n, name in enumerate(("stick", "throttle")):
            come = soft((t - 0.15 - n * 0.55) / 0.7)
            paper = page_of(name, 660, 2.0 - 4.0 * n)
            whole.paste(paper, (28 + n * 925, 78 + round((1 - come) * 900)), paper)
        return whole
    name = "stick"
    part = soft((t - close) / (seconds - close))
    high = 600
    view = [v / SEEN for v in (1258, 95 + part * 420)] + [high / SEEN * WIDE / PICTURE, high / SEEN]
    view[0] = view[0] + (2184 - 1258) / SEEN - view[2] + 40
    picture = card_part(name, view, WIDE)
    fade = soft((t - close) / 0.4)
    if fade < 1:
        picture = Image.blend(draw_sheets(step, close - 0.001, words, seconds), picture, fade)
    return picture


def draw_printer(step, t, words, seconds):
    """A plain printer, and a card that comes out of it lying on its side."""
    whole = ground((26, 33, 44))
    draw = ImageDraw.Draw(whole)
    come = min(1.0, max(0.0, (t - when(step, "Print them", words)) / 3.2))
    paper = page_of("throttle", 590)
    x, top = 150, 250
    out = round(paper.height * come)
    if out > 4:
        whole.paste(paper.crop((0, paper.height - out, paper.width, paper.height)), (x + 24, top - 4), paper.crop((0, paper.height - out, paper.width, paper.height)))
    box(draw, [x - 70, 60, x + 960, top + 6], FRAME, EDGE, 30, 4)
    draw.rounded_rectangle([x + 10, top - 34, x + 880, top - 14], 10, fill=(10, 14, 20))
    draw.ellipse([x + 890, 100, x + 922, 132], fill=mix(QUIET, (94, 220, 140), 1 if t > when(step, "Print them", words) else 0))
    for n, (word, small, big) in enumerate((("They're in", "Start menu", "SC MOZA > Button cards"), ("in landscape", "Turn it", "Landscape"), ("with Fit", "Size", "Fit to page"))):
        here = soft((t - when(step, word, words)) / 0.4)
        if here > 0:
            y = 150 + n * 240 + round(20 * (1 - here))
            ground_ = (26, 33, 44)
            box(draw, [1170, y - 86, 1870, y + 106], mix(ground_, PANEL, here), mix(ground_, LINE, here), 22, 4)
            draw.text((1206, y - 36), small, font=font(38, False), fill=mix(ground_, SOFT, here), anchor="lm")
            write(draw, (1206, y + 38), big, 54, mix(ground_, WHITE, here), room=650)
    return whole


# --- Loading it: the game's own window, with a light on it --------------------------------------------------------------

@functools.lru_cache(2)
def window(way=False):
    """The game's own picture, a little brighter. `way`: the window in it is not open yet when the way to it is shown."""
    whole = Image.open(VIDEOS / "bindings" / "load-window.png").convert("RGB")
    if not way:
        return whole.point(lambda v: min(255, round(v * 1.45)))
    place = tuple(round(v / SHOT) for v in (938, 292, 1926, 1266))
    whole.paste(whole.crop(place).point(lambda v: v // 12), place[:2])
    return whole.point(lambda v: min(255, round(v * 1.8)))


SHOT = 2576 / 3840                          # the places in the window were read off a picture this much smaller
# (word, camera x, y and width, what is lit as x, y, w, h, the words beside it as x, y, text)
WINDOW = {
    "way": [("Options", (0, 0, 2576), (40, 40, 330, 70), (850, 75, "1  Options")),
            ("Keybindings", (0, 0, 2576), (1716, 140, 402, 78), (1700, 270, "2  Keybindings")),
            ("Control Profiles", (0, 236, 2576), (1622, 1322, 490, 80), (1600, 1362, "3  Control Profiles"))],
    "devices": [("Now", (440, 285, 1540), None, None),
                ("The first", (636, 330, 1020), (992, 464, 640, 84), (965, 506, "The base with your grip")),
                ("The second", (636, 330, 1020), (992, 536, 640, 84), (965, 578, "The throttle"))],
    "gamepad": [("And the third", (636, 330, 1020), (992, 608, 640, 84), (965, 650, "Your controller")),
                ("open it", (980, 400, 960), (1622, 606, 300, 154), None),
                ("pick", (980, 400, 960), (1624, 678, 296, 80), None),
                ("press Load", (850, 860, 1000), (1488, 1146, 140, 76), None)],
}


def draw_window(step, t, words, seconds):
    """`with`: a name in WINDOW."""
    parts = WINDOW[step["with"]]
    cues = [when(step, word, words) for word, *_ in parts]
    boxes = [(cue, [x / SHOT, y / SHOT, w / SHOT, w / SHOT * PICTURE / WIDE]) for cue, (_, (x, y, w), _, _) in zip(cues, parts)]
    view = nearer(travel(boxes, t, 0.9), t / seconds)
    game = window(step["with"] == "way")
    x, y = (max(0, min(view[n], game.size[n] - view[n + 2])) for n in (0, 1))
    picture = game.resize((WIDE, PICTURE), Image.BICUBIC, box=(x, y, min(x + view[2], game.width), min(y + view[3], game.height)))
    k = WIDE / view[2]
    now = max([n for n, cue in enumerate(cues) if t >= cue] or [0])
    come = soft((t - cues[now]) / 0.35)
    area = parts[now][2]
    if area:
        a, b, w, h = ((area[0] / SHOT - x) * k, (area[1] / SHOT - y) * k, area[2] / SHOT * k, area[3] / SHOT * k)
        light = Image.new("L", (WIDE // 4, PICTURE // 4), 0)
        ImageDraw.Draw(light).rounded_rectangle([a / 4, b / 4, (a + w) / 4, (b + h) / 4], 4, fill=round(255 * come))
        light = light.filter(ImageFilter.GaussianBlur(2)).resize(picture.size, Image.BILINEAR)
        gain = 1.6 if step["with"] == "way" else 1.2            # the menu behind the window is dimmed by the game
        picture = Image.composite(picture.point(lambda v: min(255, round(v * gain))), Image.blend(picture, ground((4, 7, 12)), (0.25 if now else 0.25 * come)), light)
        grow = round(26 * (1 - come))
        frame = Image.new("RGBA", picture.size, LINE + (0,))
        ImageDraw.Draw(frame).rounded_rectangle([a - 8 - grow, b - 8 - grow, a + w + 8 + grow, b + h + 8 + grow], 16, outline=LINE + (round(255 * come),), width=7)
        picture.paste(frame, (0, 0), frame)
    draw = ImageDraw.Draw(picture)
    for n, (cue, (_, _, _, beside_)) in enumerate(zip(cues, parts)):
        here = soft((t - cue) / 0.35)
        if beside_ and here > 0 and not (step["with"] == "gamepad" and now > 0):
            bx, by, text = beside_
            bx, by = (bx / SHOT - x) * k - round(20 * (1 - here)), (by / SHOT - y) * k
            wide = font(46).getlength(text) + 52
            old = n < now
            box(draw, [bx - wide - 20, by - 38, bx - 20, by + 38], mix((4, 7, 12), mix(LINE, FRAME, 0.8 if old else 0), here), None, 14)
            draw.text((bx - 20 - wide / 2, by), text, font=font(46), fill=mix((4, 7, 12), SOFT if old else (12, 18, 26), here), anchor="mm")
    return picture


# --- Plain drawings --------------------------------------------------------------------------------------------------------

def draw_file(step, t, words, seconds):
    """Setup hands the file to the game's folder."""
    whole = ground()
    draw = ImageDraw.Draw(whole)
    for x, small, big in ((130, "Setup", "The bindings"), (1190, "The game's folder", "mappings")):
        box(draw, [x, 250, x + 600, 640], PANEL, EDGE, 26, 5)
        draw.text((x + 300, 330), small, font=font(46, False), fill=SOFT, anchor="mm")
        draw.text((x + 300, 575), big, font=font(58), fill=WHITE, anchor="mm")
    part = soft((t - when(step, "The setup", words)) / 1.5)
    x, y = 430 + 1060 * part, 450 - 150 * 4 * part * (1 - part)
    draw.line([(760, 450), (1160, 450)], fill=FRAME, width=10)
    draw.polygon([(1160, 420), (1210, 450), (1160, 480)], fill=FRAME)
    box(draw, [x - 140, y - 52, x + 140, y + 52], LINE, None, 14)
    draw.text((x, y), "MOZA.xml", font=font(50), fill=(12, 18, 26), anchor="mm")
    if part >= 1:
        here = soft((t - when(step, "The setup", words) - 1.5) / 0.3)
        draw.line([(1730, 300), (1752, 324), (1794, 270)], fill=mix(PANEL, (94, 220, 140), here), width=12, joint="curve")
    return whole


def draw_profiles(step, t, words, seconds, back=False):
    """What is done under Control Profiles, in two boxes: the present bindings saved, MOZA loaded. `back`: the other way round."""
    whole = ground()
    draw = ImageDraw.Draw(whole)
    name = "my old bindings"
    draw.text((WIDE / 2, 90), "Control Profiles", font=font(58), fill=SOFT, anchor="mm")
    cues = [0.2, 999] if back else [when(step, "First", words), when(step, "Then load", words)]
    typed = name if back else name[:max(0, int((t - when(step, "under a name", words)) * 11))]
    for n, (small, big) in enumerate(((("Load", name) if back else ("1  Save", typed)), ("2  Load", "MOZA"))):
        if back and n:
            break
        here = soft((t - cues[n]) / 0.4)
        x, wide = (460, 1000) if back else (110 + n * 880, 820)
        box(draw, [x, 200, x + wide, 700], mix(BACK, PANEL, 0.5 + 0.5 * here), mix(FRAME, LINE, here), 26, 6)
        draw.text((x + 60, 300), small, font=font(72), fill=mix(QUIET, LINE, here), anchor="lm")
        box(draw, [x + 60, 410, x + wide - 60, 540], BACK, mix(FRAME, EDGE, here), 14, 4)
        cursor = "|" if not back and n == 0 and here == 1 and int(t * 2) % 2 and len(typed) < len(name) else ""
        draw.text((x + 95, 476), big + cursor, font=font(62), fill=mix(QUIET, WHITE, here), anchor="lm")
        says = "The ones you saved" if back else ("Your way back" if n == 0 else "The new bindings")
        word = when(step, "the same way", words) if back else when(step, "That's your", words) if n == 0 else cues[1] + 0.5
        draw.text((x + 60, 625), says, font=font(48, False), fill=mix(PANEL, SOFT, soft((t - word) / 0.4)), anchor="lm")
    return whole


def draw_back(step, t, words, seconds):
    return draw_profiles(step, t, words, seconds, back=True)


COCKPIT = [("needs Button", "The little stick's mode", "Axis Mode", "Button Mapping"), ("Press stick", "Press stick to switch mode", "On", "Off")]


def draw_cockpit(step, t, words, seconds):
    """The two settings that leave buttons dead when they are wrong, beside the little stick they are about."""
    row = CARDS["top"][2][0]
    view = looked_at(FRONT)
    come = soft((t - when(step, "The little stick", words)) / 0.4)
    dead = soft((t - when(step, "If not", words)) / 0.4)
    color = mix(ON_PAPER[FLYING], (205, 60, 50), dead)
    lights = [(x, y, r, come, come, color) for x, y, r in spots("stick", row) + spots("stick", CARDS["top"][2][1])]
    whole, draw = beside(lit(card_part("stick", view), view, lights))
    draw.text((PAPER + 56, 92), "MHG grip", font=font(60), fill=WHITE, anchor="lm")
    for n, (word, name, wrong, right) in enumerate(COCKPIT):
        here = soft((t - when(step, word, words)) / 0.4)
        good = soft((t - when(step, ("Button Mapping", "has to be off")[n], words)) / 0.3)
        y = 190 + n * 250
        if here > 0:
            box(draw, [PAPER + 40, y, WIDE - 40, y + 215], mix(PANEL, FRAME, here), None, 20)
            write(draw, (PAPER + 70, y + 58), name, 42, mix(PANEL, SOFT, here), False, room=560)
            box(draw, [PAPER + 70, y + 112, WIDE - 70, y + 190], mix(FRAME, mix((92, 44, 44), (30, 92, 62), good), here), None, 14)
            draw.text(((PAPER + WIDE) / 2, y + 152), right if good >= 0.5 else wrong, font=font(48), fill=mix(FRAME, WHITE, here * abs(1 - 2 * good)), anchor="mm")
    if dead > 0:
        write(draw, (PAPER + 56, 790), "If not: no sliding, no reverse", 44, mix(PANEL, (255, 142, 130), dead), room=600)
    return whole

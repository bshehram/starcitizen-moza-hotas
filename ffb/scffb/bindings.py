"""Which button of which stick fires, launches, pings and mines: read from the game's own saved profile
(plan T1220 sections 5.1 and 5.3; R-B1 to R-B5).

    <LIVE>/user/client/0/Profiles/default/actionmaps.xml

The game writes that file at a profile load and at its quit, and it lists only what differs from the
game's stock layout [seen, the user's PC], so the stock joystick inputs are here (`STOCK`) and stand
where the file is silent. `MOZA.xml` has the same shape without the `<ActionProfiles>` around it, and
reads the same.

- A ROLE is one thing the effects ask of the rig ("guns1", "laser"): `ROLES`. `ACTIONS` names the
  game's actions behind each, `STOCK` each action's stock joystick input and activation mode [game,
  the catalog in reference/, which a test holds this table to].
- `read(path, opener)` gives a `Profile` or None, and never raises: None for a file that is missing, held, over
  MAX_BYTES, half written, not XML, of another root than `<ActionMaps>`, or with a DOCTYPE or an entity
  in it (the game writes none, and an entity can grow without end). `opener` opens the file for reading
  as bytes: for the game's own file it is one that shares deletion too (`sources.Bindings` passes the
  dashboard's `winutil.open_shared`), because Python's open() on Windows does not, and while it holds the
  file nobody can rename or delete it. The file is closed before it is parsed: Windows refuses a rename
  over an open file (MoveFileEx) whatever the handle shares [seen], so it is open as short as can be.
- `derive(profile, slots)` gives the button map and a `Line` for every action, with how it came out:

      followed                 its button is in the map, as (slot, button)
      not on a stick           cleared, or bound to no joystick input at all
      not a button             a hat, an axis, two inputs joined, a button outside 1 to 128
      another device           the instance has no id in the profile, or an id `slots` does not name
      two devices of one id    two instances have that id, so nothing says which of them it is

  `slots` is {(vendor id, product id): slot name}. The map is {role: ((slot, button), ...)}, every role a
  key, each tuple sorted, with no pair twice, and empty when no action of the role was followed.
  Two ids of one slot name (an AB6 and an AB9, both the base) fall together in it: a caller that knows
  which of them is held leaves the other out of `slots`.

- `extras(profile, slots)` gives the profile's OTHER joysticks a slot (T1220, stage S2): {id: "x1" or "x2"}.
  Another joystick is an instance with an id of its own (no other instance has it) that `slots` does not
  name, with at least one action of ACTIONS on a button of it as `derive` reads them (or its number in
  `also`); the two lowest numbers get the slots, a third none. `doubled(profile, slots)` gives the ids that
  `slots` does not name and two instances have. A caller hands derive `{**slots, **extras, **doubled}`: an
  action on a third other joystick then comes out `another device`, and one on a doubled id `two devices of
  one id`, so such an id is never in the map.

The game's rules it goes by (root CLAUDE.md section 2.5 [seen]): an action holds one joystick input
across all instances, so the last `js<N>_` rebind counts, a clear (`js1_ `) included; a rebind only to
a keyboard, a mouse or a gamepad leaves the stock joystick input live; a stock input is instance 1's.

`modes(lines)` gives the activation mode of each role in MODE_ROLES, the seven that have one action each
and whose effect goes by how the press works (plan T1220 section 5.5, stage S3): the word as the line has
it. `effects.set_modes` takes it.

A `Line` is for `status`, the `buttons` command and `modes`. `instance` is None where the action has no joystick
input, `button` where the input is not a button; `mode` is the rebind's activationMode as the file has
it, else the stock one. Nothing here knows a device's name or serial, and nothing here opens a device.
"""
import re
import xml.etree.ElementTree as ET
from collections import Counter, namedtuple

ROLES = ("guns1", "guns2", "missile", "mode_toggle", "laser", "laser_type", "module", "jettison", "focused",
         "left", "right", "disintegrate", "fracture", "structural", "salvage_modifier", "tractor", "ping")
MODE_ROLES = ("laser", "jettison", "focused", "left", "right", "disintegrate", "fracture")   # one action each

# {role: {(actionmap, action): (stock joystick input or None, stock activation mode)}} [game, the catalog
# v5.0, build 5.0.205.51942]. ACTIONS and STOCK are its two views.
_TABLE = {
    "guns1": {("spaceship_weapons", "v_weapon_preset_fire_guns0"): (None, "all"),
              ("spaceship_weapons", "v_weapon_preset_attack"): ("button1", "all"),
              ("spaceship_weapons", "v_weapon_preset_fire_guns2"): (None, "all"),
              ("spaceship_weapons", "v_weapon_preset_fire_guns3"): (None, "all")},
    "guns2": {("spaceship_weapons", "v_weapon_preset_fire_guns1"): (None, "all")},
    "missile": {("spaceship_missiles", "v_weapon_toggle_launch_missile"): ("button1", "press"),
                ("spaceship_missiles", "v_weapon_launch_missile"): (None, "delayed_press")},
    "mode_toggle": {("seat_general", "v_toggle_missile_mode"): (None, "tap")},
    "laser": {("spaceship_mining", "v_toggle_mining_laser_fire"): ("button1", "smart_toggle")},
    "laser_type": {("spaceship_mining", "v_toggle_mining_laser_type"): ("button2", "press")},
    "module": {("spaceship_mining", "v_mining_use_consumable1"): (None, "press"),
               ("spaceship_mining", "v_mining_use_consumable2"): (None, "press"),
               ("spaceship_mining", "v_mining_use_consumable3"): (None, "press")},
    "jettison": {("spaceship_mining", "v_jettison_volatile_cargo"): (None, "press")},
    "focused": {("spaceship_salvage", "v_salvage_toggle_fire_focused"): ("button1", "smart_toggle")},
    "left": {("spaceship_salvage", "v_salvage_toggle_fire_left"): (None, "smart_toggle")},
    "right": {("spaceship_salvage", "v_salvage_toggle_fire_right"): (None, "smart_toggle")},
    "disintegrate": {("spaceship_salvage", "v_salvage_toggle_fire_disintegrate"): (None, "smart_toggle")},
    "fracture": {("spaceship_salvage", "v_salvage_toggle_fire_fracture"): (None, "smart_toggle")},
    "structural": {("spaceship_salvage", "v_salvage_cycle_modifiers_structural"): (None, "press")},
    "salvage_modifier": {("spaceship_salvage", "v_salvage_cycle_modifiers_focused"): (None, "press"),
                         ("spaceship_salvage", "v_salvage_cycle_modifiers_left"): (None, "press"),
                         ("spaceship_salvage", "v_salvage_cycle_modifiers_right"): (None, "press")},
    "tractor": {("tractor_beam", "tractor_beam_throw"): (None, "all")},
    "ping": {("spaceship_radar", "v_invoke_ping"): (None, "hold")},
}
ACTIONS = {role: tuple(_TABLE[role]) for role in ROLES}
STOCK = {key: stock for role in ROLES for key, stock in _TABLE[role].items()}

FOLLOWED, NOT_ON_A_STICK, NOT_A_BUTTON = "followed", "not on a stick", "not a button"
ANOTHER_DEVICE, TWO_OF_ONE_ID = "another device", "two devices of one id"
OUTCOMES = (FOLLOWED, NOT_ON_A_STICK, NOT_A_BUTTON, ANOTHER_DEVICE, TWO_OF_ONE_ID)
FROM_BINDINGS, FROM_STOCK = "bindings", "stock"        # Line.source

EMPTY = {role: () for role in ROLES}
MAX_BYTES = 2 * 1024 * 1024
_PIECE = 64 * 1024                                     # read at once: more than the whole of a usual file
MAX_BUTTON = 128
EXTRA = ("x1", "x2")                                   # the slots of the other joysticks (T1220, stage S2)

# instances: {number: (vendor id, product id) or None}; binds: {(actionmap, action): (input, mode or None)},
# an action's last joystick rebind, the input as the file has it.
Profile = namedtuple("Profile", "instances binds")
Line = namedtuple("Line", "role actionmap action source instance button outcome mode")

_ID = re.compile(r"\{([0-9A-Fa-f]{4})([0-9A-Fa-f]{4})-0000-0000-0000-504944564944\}\Z")   # product, vendor
_INSTANCE = re.compile(r"[1-9][0-9]{0,5}")
_JOYSTICK = re.compile(r"js([0-9]+)_")                 # lower case: the game writes no other
_BUTTON = re.compile(r"js[0-9]+_button([0-9]{1,6})")


def _open(path):
    return open(path, "rb")


def read(path, opener=_open):
    """The saved profile at `path` as a `Profile`, or None when there is none to read. Never raises."""
    data = b""
    try:
        with opener(path) as fh:
            while len(data) <= MAX_BYTES:        # an unbuffered file may give less than it is asked for
                piece = fh.read(min(_PIECE, MAX_BYTES + 1 - len(data)))
                if not piece:
                    break
                data += piece
    except (OSError, TypeError, ValueError):     # missing, held or a folder; no path; a NUL in the path
        return None
    if len(data) > MAX_BYTES:
        return None
    # A byte that is not UTF-8 (a device's name in another code page, say) costs that one character, not
    # the file. A file in another encoding comes out as no XML, so no DOCTYPE hides from the next line.
    text = data.decode("utf-8", "replace")
    if "<!DOCTYPE" in text or "<!ENTITY" in text:
        return None
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return None
    if root.tag != "ActionMaps":
        return None
    instances = {}
    for options in root.iter("options"):
        number = options.get("instance", "")
        if options.get("type") == "joystick" and _INSTANCE.fullmatch(number):
            found = _ID.search(options.get("Product", ""))
            instances[int(number)] = (int(found[2], 16), int(found[1], 16)) if found else None
    binds = {}
    for actionmap in root.iter("actionmap"):
        for action in actionmap.findall("action"):
            for rebind in action.findall("rebind"):
                if _JOYSTICK.match(rebind.get("input", "").strip()):
                    binds[(actionmap.get("name"), action.get("name"))] = (
                        rebind.get("input"), rebind.get("activationMode") or None)
    return Profile(instances, binds)


def derive(profile, slots):
    """(the button map, a tuple with one `Line` for every action of ACTIONS), as the module's text says."""
    held = Counter(profile.instances.values())
    pairs = {role: set() for role in ROLES}
    lines = []
    for role in ROLES:
        for key in ACTIONS[role]:
            stock, stock_mode = STOCK[key]
            if key in profile.binds:
                source, (text, mode) = FROM_BINDINGS, profile.binds[key]
            else:
                source, text, mode = FROM_STOCK, "js1_" + stock if stock else None, None
            instance, button, outcome = _place(text, profile.instances, held, slots)
            if outcome == FOLLOWED:
                pairs[role].add((slots[profile.instances[instance]], button))
            lines.append(Line(role, *key, source, instance, button, outcome, mode or stock_mode))
    return {role: tuple(sorted(pairs[role])) for role in ROLES}, tuple(lines)


def extras(profile, slots, also=()):
    """{(vendor id, product id): "x1" or "x2"}: the other joysticks of a profile, the two lowest numbers of
    them (module text). `also`: joystick numbers that need no action on them."""
    held = Counter(profile.instances.values())
    used = {line.instance for line in derive(profile, slots)[1] if line.button is not None}.union(also)
    ids = [device for number, device in sorted(profile.instances.items())
           if number in used and device is not None and device not in slots and held[device] == 1]
    return dict(zip(ids, EXTRA))


def doubled(profile, slots):
    """{(vendor id, product id): None}: the ids that `slots` does not name and more than one instance has.
    Added to the slots, derive says `two devices of one id` of their buttons and follows none (T1220)."""
    held = Counter(profile.instances.values())
    return {device: None for device, n in held.items() if n > 1 and device is not None and device not in slots}


def modes(lines):
    """{role: the activation mode of its one action} of derive's lines, for every role of MODE_ROLES; None
    for a role with no line in them."""
    found = {line.role: line.mode for line in lines}
    return {role: found.get(role) for role in MODE_ROLES}


def _place(text, instances, held, slots):
    """(instance or None, button or None, outcome) of one input, by the plan's steps 2 to 6 in order."""
    if text is None or _JOYSTICK.fullmatch(text.strip()):              # none at all, or a clear
        return None, None, NOT_ON_A_STICK
    number = _JOYSTICK.match(text.strip())[1]
    instance = int(number) if len(number) <= 6 else None
    found = _BUTTON.fullmatch(text)
    button = int(found[1]) if found else 0
    if instance is None or not 1 <= button <= MAX_BUTTON:
        return instance, None, NOT_A_BUTTON
    device = instances.get(instance)
    if device is None or device not in slots:
        return instance, button, ANOTHER_DEVICE
    if held[device] > 1:
        return instance, button, TWO_OF_ONE_ID
    return instance, button, FOLLOWED

"""validate_actionmaps.py - prove the running game holds exactly the bindings in MOZA.xml, using the
game's own normalized export as the oracle.

WHY THIS EXISTS
  `tools/gamedata.py check` catches a bad profile BEFORE you launch, by reading CIG's
  defaultProfile.xml out of Data.p4k. This script is the other half: proof of what the RUNNING game
  ended up with. The game writes a normalized copy of its current bindings to:

      ...\\StarCitizen\\LIVE\\user\\client\\0\\Profiles\\default\\actionmaps.xml

  Facts that make that file a validator (all seen in real exports):
    1. The game files each ACCEPTED action under its TRUE actionmap, and DROPS an action placed in
       the wrong one.
    2. The game keeps ONE binding per action AND DEVICE TYPE: one joystick input, one gamepad input
       (root CLAUDE.md §2.5). If a profile lists two of one device, the last wins. The gamepad slot
       (`gp<N>_`) is read beside the joystick's since plan T790 (2026-12-14), and the keyboard's
       (`kb<N>_`) since 2026-12-19, only on an action MOZA.xml has a keyboard line for; a key the
       user changed in the game, and every mouse rebind, stay out of this tool.
    3. Loading a profile is an OVERLAY: an action the file does not mention keeps whatever binding
       the game already had, including one from an earlier version of the profile.
    4. The overlay reaches a rebind's activationMode too (seen once, 2026-12-08): a clear loaded
       over a binding that had a mode was kept as the clear WITH the old mode
       (`<rebind input="js1_ " activationMode="delayed_press"/>`). A clear has no input to press,
       so a clear the game holds counts as the clear, whatever mode or multiTap it keeps; the
       ones held with a leftover mode are listed apart, as information.
    5. A clear can also leave its slot EMPTY in the export (seen 2026-12-15, root CLAUDE.md §2.5,
       reference/ISSUES.md item 39): the gamepad clear of tractor_beam_reset_rotation emptied the
       gamepad slot the game held, and the export then listed the action with its joystick input
       alone. An emptied slot equals stock when the action has no stock input on that device (the
       export lists only what differs from stock), so a slot the profile clears and the export
       holds empty, the action listed for another slot, counts as the clear, for the joystick slot
       as for the gamepad's; those are listed apart, as information, since this tool does not read
       the game's defaults (`python tools/gamedata.py check` does: a stock input left live on a
       cleared slot would mean the clear did not take).
  So: load your profile in-game (Options > Keybindings, or `pp_rebindkeys MOZA.xml`), then run this.
    - MISMATCH      = the action is in the export under a DIFFERENT map -> MOZA.xml is wrong, fix it.
    - INPUT-DIFF    = right map, but the game holds a different input than MOZA.xml asks for in the
                      joystick, the gamepad or the keyboard slot, a slot only one side holds included
                      (the binding was lost or replaced, or the profile has not been loaded since an
                      edit). The line shows the joystick's rebinds first, then the gamepad's, then
                      the keyboard's.
    - LEFTOVER      = the game holds a joystick or gamepad binding on an action MOZA.xml does not
                      declare (left by an older version of the profile, or made in the game's menu:
                      the rest of the controller is meant to be stock). It still fires. Clear it in
                      the Keybindings menu, or add a temporary clear to MOZA.xml.
    - NOT-IN-EXPORT = the export does not list this action. Either the binding equals an SC default
                      (benign: the export lists only what differs from stock) or it was DROPPED. An
                      action MOZA.xml gives a gamepad rebind has its devices named on the line.
    - OK            = same actionmap and same input as MOZA.xml (for a clear: the clear, whatever
                      mode the game keeps on it, fact 4, or an empty slot, fact 5).

USAGE (from the project root; any OS with Python 3.8+, no extra packages):
    python tools/validate_actionmaps.py
    python tools/validate_actionmaps.py --profile /path/to/actionmaps.xml

The export: --profile, else under the LIVE folder the SCDASH_LIVE variable names, else in the game this
repo sits in (tools/gamedata.py, "where the game is": the one rule of these tools).

Results count one per action, whichever slots it has; the order of the devices inside an <action>
does not matter. A rebind in the export whose prefix is none of js, gp, kb or mo is counted on an
information line (the guard for the game writing a gamepad rebind back in another form).
Exit code is non-zero on any MISMATCH, INPUT-DIFF or LEFTOVER (handy for a quick gate).
"""

import argparse
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import gamedata                                         # where the game is: the one rule of the tools here

ROOT = Path(__file__).resolve().parent.parent           # ...\controls\mappings
JOYSTICK = re.compile(r'^js\d+_')
SLOT = re.compile(r'^(js|gp|kb)\d+_')                    # the slots this tool reads; the keyboard's, see wanted_keys()
KNOWN = re.compile(r'^(js|gp|kb|mo)\d+_')                 # the prefixes of tools/gamedata.py device_of()
DEVICES = ('js', 'gp', 'kb')


def bindings(path):
    """{(actionmap, action): [joystick, gamepad or keyboard rebind, ...]} in file order. Structure-agnostic:
    MOZA.xml is ActionMaps>actionmap, the game export is ActionMaps>ActionProfiles>actionmap. A
    rebind is the tuple (input, activationMode, multiTap); mouse inputs are left out
    (MOZA.xml is the rig's profile with a small controller block and two keyboard lines)."""
    out = {}
    for m in ET.parse(path).getroot().iter('actionmap'):
        for a in m.findall('action'):
            rebinds = [(r.get('input'), r.get('activationMode'), r.get('multiTap'))
                       for r in a.findall('rebind') if SLOT.match((r.get('input') or '').strip())]
            out.setdefault((m.get('name'), a.get('name')), []).extend(rebinds)
    return out


def wanted_keys(game, moza):
    """The export without the keyboard rebinds MOZA.xml has no keyboard line for (2026-12-19,
    reference/ISSUES.md item 42): a key the user changed in the game is not this profile's business."""
    out = {}
    for key, held in game.items():
        mine = any(r[0].startswith('kb') for r in moza.get(key, []))
        out[key] = [r for r in held if mine or not (r[0] or '').strip().startswith('kb')]
    return out


def unread_prefixes(path):
    """{prefix: count} of the rebinds in a file whose input has none of the prefixes js, gp, kb, mo
    (tools/gamedata.py device_of()'s rule): the text up to its first `_`, or the whole input."""
    out = {}
    for r in ET.parse(path).getroot().iter('rebind'):
        inp = (r.get('input') or '').strip()
        if not KNOWN.match(inp):
            m = re.match(r'[^_]*_', inp)
            key = m.group(0) if m else (inp or '(empty)')
            out[key] = out.get(key, 0) + 1
    return out


def slots(rebinds):
    """{device: [its rebinds in order]} for the joystick, the gamepad and the keyboard."""
    return {d: [r for r in rebinds if SLOT.match((r[0] or '').strip()).group(1) == d] for d in DEVICES}


def is_clear(inp):
    """A joystick or gamepad clear: the device prefix and nothing after it (`js1_ `, `gp1_ `)."""
    return SLOT.match(inp or '') is not None and not inp[inp.index('_') + 1:].strip()


def as_compared(rebinds):
    """The rebinds as they are compared: a clear without the mode and taps the game may keep on it
    (fact 4 above); any other rebind whole."""
    return [(inp.strip(), None, None) if is_clear(inp) else (inp, mode, taps) for inp, mode, taps in rebinds]


def slot_result(held, want):
    """How one device's slot compares: 'same'; 'moded', a clear the game holds with a leftover mode
    or multiTap (fact 4); 'emptied', a slot the profile only clears and the export holds empty
    (fact 5); or None, a difference."""
    if as_compared(held) == as_compared(want):
        return 'same' if held == want else 'moded'
    if not held and want and all(is_clear(inp) for inp, _, _ in want):
        return 'emptied'
    return None


DEVICE_WORDS = {'js': 'joystick', 'gp': 'gamepad', 'kb': 'keyboard'}


def flat(held):
    """The slots of slots() in one list, in the order of DEVICES."""
    return [r for d in DEVICES for r in held[d]]


def show(rebinds):
    parts = []
    for inp, mode, taps in rebinds:
        text = 'clear (%s)' % inp.strip() if inp.endswith('_ ') else inp
        if mode:
            text += ' ' + mode
        if taps:
            text += ' x' + taps
        parts.append(text)
    return ', '.join(parts) or 'nothing'


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--mapping', type=Path, default=ROOT / 'MOZA.xml',
                    help='profile to validate (default: MOZA.xml next to tools/)')
    ap.add_argument('--profile', type=Path,
                    default=gamedata.saved_profile(),
                    help="the game's export (default: user/client/0/Profiles/default/actionmaps.xml in the LIVE "
                         'folder SCDASH_LIVE names, else in this install)')
    args = ap.parse_args()

    if not args.mapping.exists():
        sys.exit('MOZA mapping not found: %s' % args.mapping)
    if args.profile is None or not args.profile.exists():
        sys.exit('%s\n  The game writes this file once the profile has been loaded in it.'
                 % gamedata.not_found(args.profile, '--profile <path to actionmaps.xml>', 'The game\'s export'))

    moza = bindings(args.mapping)
    game = wanted_keys(bindings(args.profile), moza)

    # Action name -> actionmaps the game files it under. Some action names exist in more than one
    # actionmap (a ship copy and a ground-vehicle copy of v_yaw, v_view_yaw, ...), so an export entry
    # under another map is only a MISMATCH if MOZA.xml does not itself declare that other copy.
    filed = {}
    for amap, action in game:
        filed.setdefault(action, []).append(amap)

    ok, mismatch, input_diff, not_in_export, moded_clears, emptied = 0, [], [], [], [], []
    for (amap, action), wanted in moza.items():
        if action not in filed:
            not_in_export.append((action, amap))
        elif amap in filed[action]:
            held, want = slots(game[(amap, action)]), slots(wanted)       # compared device by device
            result = {d: slot_result(held[d], want[d]) for d in DEVICES}
            if None not in result.values():
                ok += 1
                if 'moded' in result.values():
                    moded_clears.append((action, amap, show(flat(held))))
                if 'emptied' in result.values():
                    gone = [DEVICE_WORDS[d] for d in DEVICES if result[d] == 'emptied']
                    emptied.append((action, amap, ' and '.join(gone) + (' slots' if len(gone) > 1 else ' slot'),
                                    show(flat(want)), show(flat(held))))
            else:
                input_diff.append((action, amap, show(flat(want)), show(flat(held))))
        else:
            unclaimed = [m for m in filed[action] if (m, action) not in moza]
            if unclaimed:
                mismatch.append((action, amap, ','.join(unclaimed)))
            else:
                not_in_export.append((action, amap))
    pads = {key for key, wanted in moza.items() if slots(wanted)['gp']}
    unread = unread_prefixes(args.profile)

    leftover = [(action, amap, show(flat(slots(held)))) for (amap, action), held in game.items()
                if held and (amap, action) not in moza]

    newer = args.mapping.stat().st_mtime > args.profile.stat().st_mtime
    print('Profile (oracle): %s' % args.profile)
    print('Mapping:          %s' % args.mapping)
    if newer:
        print('NOTE: MOZA.xml was edited after the game last wrote its export - load it in-game, quit '
              'the game, then run this again.')
    print()
    print('OK: %d   MISMATCH: %d   INPUT-DIFF: %d   LEFTOVER: %d   NOT-IN-EXPORT: %d'
          % (ok, len(mismatch), len(input_diff), len(leftover), len(not_in_export)))
    if mismatch:
        print('\n=== MISMATCH (wrong actionmap - FIX THESE) ===')
        for action, amap, where in mismatch:
            print('  %s: MOZA=[%s]  GAME=[%s]' % (action, amap, where))
    if input_diff:
        print('\n=== INPUT-DIFF (the game holds a different input) ===')
        for action, amap, wanted, held in input_diff:
            print('  %s / %s: MOZA=[%s]  GAME=[%s]' % (amap, action, wanted, held))
    if leftover:
        print('\n=== LEFTOVER (bound in the game, not in MOZA.xml - still fires) ===')
        for action, amap, held in sorted(leftover, key=lambda x: (x[1], x[0])):
            print('  %s / %s: GAME=[%s]' % (amap, action, held))
    if moded_clears:
        print('\n=== CLEARS HELD WITH A LEFTOVER MODE (counted OK: a clear has no input to press) ===')
        for action, amap, held in moded_clears:
            print('  %s / %s: GAME=[%s]' % (amap, action, held))
    if emptied:
        print('\n=== CLEARS HELD AS AN EMPTY SLOT (counted OK: an emptied slot equals stock where the action has '
              'no stock input on that device; tools/gamedata.py check knows which actions have one) ===')
        for action, amap, devices, wanted, held in emptied:
            print('  %s / %s: %s empty  MOZA=[%s]  GAME=[%s]' % (amap, action, devices, wanted, held))
    if not_in_export:
        print('\n=== NOT-IN-EXPORT (game default OR dropped - verify the ones that matter) ===')
        for action, amap in not_in_export:
            words = ''
            if (amap, action) in pads:          # the devices named only where the gamepad is one (plan T790 §5.3)
                words = ' gamepad' if not slots(moza[(amap, action)])['js'] else ' joystick, gamepad'
            print('  %s: MOZA=[%s]%s' % (action, amap, words))
    if unread:
        print('\nRebinds in the export with a prefix this tool does not read: %d (%s)'
              % (sum(unread.values()), ', '.join('%s: %d' % kv for kv in sorted(unread.items()))))
    problems = len(mismatch) + len(input_diff) + len(leftover)
    print()
    print('The game holds exactly what MOZA.xml declares.' if not problems
          else '%d problem(s) - see above.' % problems)
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())

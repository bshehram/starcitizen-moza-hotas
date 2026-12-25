"""The ship HUD's control hints with the keyboard shortcut in their words (the user, 2026-12-24).

    python tools/hud_hints.py show       every hint it changes, old words and new; writes nothing
    python tools/hud_hints.py install    write the two files into LIVE (below)
    python tools/hud_hints.py refresh    the same, only when they are already there (the patch day's step)
    python tools/hud_hints.py check      exit 0 installed and current, 10 not current, 11 not installed
    python tools/hud_hints.py remove     take both out again

Why: the lower right of the HUD shows a stick button as a picture, a circled number, which says nothing
to the user. No option of the game picks the device, and the pictures are the game's own files. The
hint's words are text of `global.ini`, so "Activate Jump Point" becomes "Activate Jump Point
[Left Mouse]"; the circled number stays beside it.

What it writes, both new files in the game's LIVE folder (nothing of the game's is changed):
  LIVE/data/Localization/english/global.ini   the installed build's own file, whole, with the changed
                                              lines and one more line (MARK) that says it is ours
  LIVE/user.cfg                               the line `g_language = english`, which makes the game read it
A user.cfg that is there keeps its other lines. A global.ini without MARK is somebody else's: refused.

The copy belongs to one build: after a patch the game would read the old one and miss new texts, so
`python tools/guide.py patch` runs `refresh`. The game reads the file when it starts.

Which hints: those of the pilot's and the turret's lists in Game2.dcb (ControlHintsConfig_PU_Vehicle,
_PU_Turret) that no list on foot or in a ground vehicle shares, with at least one of the hint's actions
bound to the rig in MOZA.xml, and a stock key or mouse input on one of them. The keys are the game's
stock ones: a key the user changed in the game's menu is not read.

Refused while StarCitizen.exe runs (exit 3). Python 3.8+, zstandard (as gamedata.py).
"""
import argparse
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import gamedata  # noqa: E402

MARK = 'moza_hud_hints'
LANGUAGE = 'g_language'
INI = Path('data') / 'Localization' / 'english' / 'global.ini'
CFG = Path('user.cfg')
OURS = ('Vehicle', 'Turret')
OTHERS = ('OnFoot', 'GroundVehicle')
CONFIG = 'ControlHints_Preset.ControlHintsConfig_PU_%s'
EXIT_GAME, EXIT_REFUSED, EXIT_STALE, EXIT_ABSENT = 3, 4, 10, 11

WORDS = {
    'lalt': 'L-Alt', 'ralt': 'R-Alt', 'lctrl': 'L-Ctrl', 'rctrl': 'R-Ctrl', 'lshift': 'L-Shift', 'rshift': 'R-Shift',
    'mouse1': 'Left Mouse', 'mouse2': 'Right Mouse', 'mouse3': 'Middle Mouse',
    'mwheel_up': 'Wheel Up', 'mwheel_down': 'Wheel Down', 'maxis_z': 'Wheel',
}


class Refused(Exception):
    pass


# ---------------------------------------------------------------- pure

def key_words(raw):
    """'lalt+n' -> 'L-Alt+N'."""
    out = []
    for tok in (t.strip().lower() for t in raw.split('+')):
        if tok:
            out.append(WORDS.get(tok) or gamedata.KB_WORDS.get(tok) or tok.upper())
    return '+'.join(out)


def stock_keys(profile):
    """{(actionmap, action): its stock keyboard input, else its mouse one, else ''}."""
    out = {}
    for m in profile.iter('actionmap'):
        for a in m.iter('action'):
            kb, mouse = (a.get('keyboard') or '').strip(), (a.get('mouse') or '').strip()
            out[(m.get('name'), a.get('name'))] = kb or mouse
    return out


def rig_actions(mapping):
    """The (actionmap, action) pairs MOZA.xml puts on the rig; a clear is none."""
    return {k for k, binds in gamedata.profile_bindings(mapping).items()
            if any(re.fullmatch(r'js\d+_\S+', i) for i, _mode in binds)}


def hints_of(node):
    """[(label key in lower case, [(actionmap, action)])] of one hint list, in its order."""
    out = []

    def walk(o):
        if isinstance(o, dict):
            if o.get('_type') == 'ControlHints_HintDisplayInfoAction':
                name = o.get('name') or ''
                acts = [tuple(a['actionName'].split(':', 1)) for a in o.get('actions') or []
                        if a and ':' in (a.get('actionName') or '')]
                if o.get('overrideName') and name.startswith('@') and acts:
                    out.append((name[1:].lower(), acts))
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(node)
    return out


def suffixes(configs, keys, rig):
    """{label key: ' [N]'}. `configs` is {list name: hints_of(list)}."""
    elsewhere = {label for name in OTHERS for label, _a in configs.get(name, [])}
    acts = {}
    for name in OURS:
        for label, pairs in configs.get(name, []):
            seen = acts.setdefault(label, [])
            seen += [p for p in pairs if p not in seen]
    out = {}
    for label, pairs in acts.items():
        if label in elsewhere or not any(p in rig for p in pairs):
            continue
        words = []
        for p in pairs:
            w = key_words(keys.get(p, ''))
            if w and w not in words:
                words.append(w)
        if words:
            out[label] = ' [%s]' % ' / '.join(words)
    return out


def changed_ini(raw, add, build):
    """(the new file's bytes, [(old words, new words)]). Every other byte stays."""
    lines = raw.split(b'\n')
    done, pairs = set(), []
    for n, line in enumerate(lines):
        head, sep, val = line.partition(b'=')
        if not sep:
            continue
        key = head.decode('utf-8-sig', 'replace').split(',')[0].strip().lower()
        if key in add and key not in done:
            cr = b'\r' if val.endswith(b'\r') else b''
            old = val.rstrip(b'\r').rstrip()
            new = old + add[key].encode('utf-8')
            lines[n] = head + sep + new + cr
            done.add(key)
            pairs.append((old.decode('utf-8', 'replace'), new.decode('utf-8')))
    missing = sorted(set(add) - done)
    if missing:
        raise Refused('global.ini has no line for %s' % ', '.join(missing[:5]))
    out = b'\n'.join(lines)
    if not out.endswith(b'\n'):
        out += b'\r\n'
    return out + ('%s=%s\r\n' % (MARK, build)).encode('ascii'), pairs


def marked(raw):
    """The build an ini of ours was made from, or None when it is not ours."""
    m = re.search(rb'(?:^|\n)' + MARK.encode() + rb'=([^\r\n]*)\r?\n?\Z', raw)
    return m.group(1).decode('ascii', 'replace') if m else None


def cfg_language(text):
    """The value of g_language in a user.cfg, or None."""
    m = re.search(r'(?mi)^[ \t]*%s[ \t]*=[ \t]*([^\s;]+)' % LANGUAGE, text)
    return m.group(1).strip('"') if m else None


# ---------------------------------------------------------------- the game's files

def game_closed():
    from scguide.kb import common
    return common.game_running() is False           # None: the process list could not be read, so not known


def made(live):
    """(the new ini, its pairs, the build) from the installed build."""
    sys.path.insert(0, str(ROOT / 'dashboard' / 'reference'))
    import build_reference
    p4k = live / 'Data.p4k'
    game = build_reference.Game(p4k)
    build = '%s-%s' % (game.build['version'], game.build['change'])
    try:
        configs = {n: hints_of(game.dc.record(CONFIG % n, 12)) for n in OURS + OTHERS}
    finally:
        game.close()
    with gamedata.open_archive(p4k) as f:
        profile_raw, ini = gamedata.read_game_entries(f)
    rig = rig_actions(ET.parse(ROOT / 'MOZA.xml').getroot())
    add = suffixes(configs, stock_keys(gamedata.cryxml_to_tree(profile_raw)), rig)
    if not add:
        raise Refused('no ship hint has both a rig button and a key: the game changed its lists')
    out, pairs = changed_ini(ini, add, build)
    return out, pairs, build


def read(path):
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def install(live, new):
    ini, cfg = live / INI, live / CFG
    old = read(ini)
    if old is not None and marked(old) is None:
        raise Refused('%s is there and is not ours: nothing written' % ini)
    text = (read(cfg) or b'').decode('utf-8', 'replace')
    lang = cfg_language(text)
    if lang not in (None, 'english'):
        raise Refused('%s sets %s = %s: nothing written' % (cfg, LANGUAGE, lang))
    ini.parent.mkdir(parents=True, exist_ok=True)
    gamedata.write_atomic(ini, new)
    if lang is None:
        if text and not text.endswith('\n'):
            text += '\r\n'
        gamedata.write_atomic(cfg, (text + '%s = english\r\n' % LANGUAGE).encode('utf-8'))


def remove(live):
    """The paths taken out."""
    ini, cfg = live / INI, live / CFG
    old, gone = read(ini), []
    if old is None:
        return gone
    if marked(old) is None:
        raise Refused('%s is not ours: nothing removed' % ini)
    ini.unlink()
    gone.append(ini)
    for folder in (ini.parent, ini.parent.parent, ini.parent.parent.parent):
        if any(folder.iterdir()):
            break
        folder.rmdir()
    text = (read(cfg) or b'').decode('utf-8', 'replace')
    rest = re.sub(r'(?mi)^[ \t]*%s[ \t]*=[ \t]*english[ \t]*\r?\n?' % LANGUAGE, '', text)
    if rest != text:
        if rest.strip():
            gamedata.write_atomic(cfg, rest.encode('utf-8'))
        else:
            cfg.unlink()
        gone.append(cfg)
    return gone


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('command', choices=('show', 'install', 'refresh', 'check', 'remove'))
    ap.add_argument('--live', type=Path, default=gamedata.LIVE, help='the game folder (default: this install)')
    a = ap.parse_args(argv)
    try:
        if a.live is None:
            raise Refused('no game folder: pass --live')
        if a.command != 'show' and a.command != 'check' and not game_closed():
            print('hud_hints: the game is running (or that cannot be told), so nothing is written. Run it again with the game closed.')
            return EXIT_GAME
        old = read(a.live / INI)
        have = old is not None and marked(old) is not None
        if a.command == 'remove':
            gone = remove(a.live)
            print('hud_hints: removed %s' % ', '.join(str(p) for p in gone) if gone else 'hud_hints: not installed')
            return 0
        if a.command in ('refresh', 'check') and not have:
            print('hud_hints: not installed')
            return 0 if a.command == 'refresh' else EXIT_ABSENT
        new, pairs, build = made(a.live)
        if a.command == 'show':
            for o, n in pairs:
                print('  %-28s ->  %s' % (o, n))
            print('hud_hints: %d hints, build %s' % (len(pairs), build))
            return 0
        lang = cfg_language((read(a.live / CFG) or b'').decode('utf-8', 'replace'))
        if old == new and lang == 'english':
            print('hud_hints: installed and current, %d hints, build %s' % (len(pairs), build))
            return 0
        if a.command == 'check':
            print('hud_hints: installed for build %s, not current (or user.cfg lost its line)' % marked(old))
            return EXIT_STALE
        install(a.live, new)
        print('hud_hints: %d hints written for build %s; the game reads them at its next start' % (len(pairs), build))
        return 0
    except (Refused, gamedata.GameDataError, OSError) as e:
        print('hud_hints: %s' % e, file=sys.stderr)
        return EXIT_REFUSED


if __name__ == '__main__':
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, 'reconfigure'):
            s.reconfigure(encoding='utf-8', errors='replace')
    sys.exit(main())

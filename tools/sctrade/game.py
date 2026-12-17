"""The game's tables and the user's store, read only (R-N3, R-N6, R-N7).

`load(...)` takes the four paths with the real ones as defaults; the tests point it at
`tools/trade_fixture/game/`. A missing or unreadable file is a normal case: its part is unknown.
Nothing from the store is written anywhere.
"""
import json
from pathlib import Path

from .names import norm

REPO = Path(__file__).resolve().parents[2]
DEFAULTS = {
    'ships': REPO / 'dashboard' / 'reference' / 'ships.json',
    'locations': REPO / 'dashboard' / 'reference' / 'locations.json',
    'components': REPO / 'guide' / 'data' / 'game' / 'live' / 'ship_components.json',
    'store': REPO / 'guide' / 'data' / 'user' / 'state.json',
}
GAME_FILES = {'ships': 'ships.json', 'locations': 'locations.json', 'components': 'ship_components.json'}
NOT_A_TRADE_PLACE = {'planet', 'moon', 'star', 'system', 'belt', 'field', 'asteroid cluster', 'orbital marker',
                     'jump point', 'none', 'comm array', 'transit point'}


def paths(game_dir=None, store=None):
    p = dict(DEFAULTS)
    if game_dir:
        for k, f in GAME_FILES.items():
            p[k] = Path(game_dir) / f
    if store:
        p['store'] = Path(store)
    return p


def _read(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None


class Tables:
    """`found[name]` says whether each file was read. `places[(system_norm, name_norm)]` = the
    game's entry for a place ({name, kind, body, system, pos, slug}); `bodies[(system_norm,
    body_norm)]` = a planet's or moon's pos; `ships` = {key: record}; `store_ships` = the store's
    `ships` list."""

    def __init__(self, ships=None, locations=None, components=None, store=None):
        self.found = {'ships': ships is not None, 'locations': locations is not None,
                      'components': components is not None, 'store': store is not None}
        self.ships = (ships or {}).get('ships') or {}
        self.components = (components or {}).get('records') or {}
        self.store_ships = [s for s in ((store or {}).get('ships') or []) if isinstance(s, dict)]
        self.places, self.bodies, self.slugs = {}, {}, {}
        for code in sorted((locations or {}).get('locations') or {}):
            r = locations['locations'][code]
            if not isinstance(r, dict) or not r.get('system') or not r.get('name'):
                continue
            key = (norm(r['system']), norm(r['name']))
            pos = r.get('pos') if isinstance(r.get('pos'), list) and len(r['pos']) == 3 else None
            if r.get('kind') in ('planet', 'moon') and pos:
                self.bodies.setdefault((norm(r['system']), norm(r['name'])), pos)
            if r.get('kind') in NOT_A_TRADE_PLACE:
                continue
            old = self.places.get(key)
            if old is None or (old['pos'] is None and pos is not None):
                self.places[key] = {'name': r['name'], 'kind': r.get('kind'), 'body': r.get('body'),
                                    'system': r['system'], 'pos': pos, 'slug': r.get('place')}
            if r.get('place'):
                self.slugs.setdefault(r['place'], key)

    def place(self, system, name):
        return self.places.get((norm(system), norm(name)))

    def system_of(self, name):
        """The system of the one game place called `name` (a path with no system, such as
        sc-trade.tools' "sheperd's rest"); None when no place or several have that name."""
        found = {p['system'] for (s, n), p in self.places.items() if n == norm(name)}
        return found.pop() if len(found) == 1 else None

    def body_pos(self, system, body):
        return self.bodies.get((norm(system), norm(body))) if body else None

    def ship_records(self, name):
        """The game's records whose name matches `name`, with or without the maker's first word,
        AI and template variants last: [(key, record)]."""
        want = norm(name)
        out = []
        for key in sorted(self.ships):
            r = self.ships[key]
            if not isinstance(r, dict) or not r.get('name'):
                continue
            full = r['name']
            short = full.split(' ', 1)[1] if ' ' in full else full
            if want in (norm(full), norm(short)):
                out.append((key, r))
        return sorted(out, key=lambda kr: (any(t in kr[0] for t in ('_AI_', 'Template', '_PU_')), kr[0]))

    def store_ship(self, game_key):
        want = f'ship:{game_key}'.lower()
        for s in self.store_ships:
            if str(s.get('ship', '')).lower() == want:
                return s
        return None

    def fitted_drive(self, store_ship):
        """(item id, record) of the quantum drive the store lists as fitted, or (None, None)."""
        for f in (store_ship or {}).get('fitted') or []:
            item = str((f or {}).get('item', ''))
            if 'qdrv' in item:
                iid = item.split(':', 1)[-1]
                return iid, self.components.get(iid)
        return None, None

    def place_of_slug(self, place_id):
        """The game's place for a store place id (`place:new_babbage`: `_` and `-` alike)."""
        slug = str(place_id or '').split(':', 1)[-1].replace('_', '-')
        key = self.slugs.get(slug)
        return self.places.get(key) if key else None


def load(ships=None, locations=None, components=None, store=None):
    p = DEFAULTS
    return Tables(_read(ships or p['ships']), _read(locations or p['locations']),
                  _read(components or p['components']), _read(store or p['store']))


def load_paths(pp):
    return load(pp['ships'], pp['locations'], pp['components'], pp['store'])

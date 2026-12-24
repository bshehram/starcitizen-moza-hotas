"""Checks on the place reader (dashboard/reference/site_places.py) and its table, site_places.json (T468, OS-R9).

Standard library only; no test reads Data.p4k. Run from the project root:
    python -m unittest discover -s dashboard/tests -p test_site_places.py

What is checked:
  * the committed site_places.json: its shape and its own format, the same site keys and build as briefs.json,
    `tagged` as the builder reads the type tags, every key's word made from its places by the rule, the words
    pinned, `open_folders` pinned by its length and a hash (a folder the vocabulary's last row newly catches
    fails until someone classes it), no tagged site's place read "open", and by name the finds of the plan's
    review read "mixed" (the seven cellar outposts, the three Pyro ruins with a sand cave);
  * the hand entries against it (briefs.hand.json `sites`): OS-R5 both ways (every key an entry matches has the
    entry's word; every untagged key read "open", "mixed" or "indoors" is matched by an entry), OS-R10 (no key
    read "?" is matched), and briefs.json's hand words are the place reader's;
  * the rule's own functions over invented container paths and places: one path per vocabulary row, a place's
    word, a key's word, the parent rule, the sibling rules in their order;
  * the scan and the composition over an invented archive of plain-text XML, and the tool's stops: no template
    record, no container naming one, briefs.json for another build, no site with a place of its own; and that
    --check writes nothing.
When site_places.py --check fails after a patch, the tool is run again and these pins are read again with it.
"""
import collections
import contextlib
import hashlib
import io
import json
import random
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import browser_gate  # noqa: F401  (the browser tripwire, T347)

REF = Path(__file__).resolve().parent.parent / 'reference'
sys.path.insert(0, str(REF))
import site_places as sp  # noqa: E402
import build_reference as br  # noqa: E402

PLACES = REF / 'site_places.json'
BRIEFS = REF / 'briefs.json'
HAND = REF / 'briefs.hand.json'
SEP = '\\'

# Pinned for build 5.0.205.33738, as site_places.py gives it (2026-12-18; 4.10's were the T468 sweep's: open 128,
# mixed 55, indoors 3, ? 7, tagged 34, and the same folders of the last row).
BUILD = '5.0.205.51942'      # the hotfix of 2026-12-23 changed no word
WORDS = {'open': 131, 'mixed': 40, 'indoors': 3, '?': 7, 'tagged': 38}
OPEN_FOLDERS = (165, 'a8209832652ddb7f710f055e26aad1cee590e6aaad94030fab7e003a5e75a92e')
# The plan's review (T468, revision 1): a cellar under the HQ of seven placed M-size Pyro outposts, and a whole sand
# cave inside three Pyro ruins' places.
CELLAR_OUTPOSTS = ('Outpost_Col_M_Pyro_CFP_hmstd_Pyro3_NarenasRest', 'Outpost_Col_M_Pyro_CFP_hmstd_Pyro5c_ProphetsPeak',
                   'Outpost_Col_M_Pyro_CFP_scrp_Pyro2_SunsetMesa', 'Outpost_Col_M_Pyro_CFP_trdp_Pyro2_JacksonsSwap',
                   'Outpost_Col_M_Pyro_CFP_trdp_Pyro4_SacrensPlot', 'Outpost_Col_M_Pyro_HH_scrp_Pyro5b_SeersCanyon',
                   'Outpost_Col_M_Pyro_XT_hmstd_Pyro3_Shadowfall')
CAVE_RUINS = ('Outpost_Colonial_Ruin_Medium_Pyro_Occupied_Pyro2', 'Outpost_Colonial_Ruin_Medium_Pyro_Occupied_Pyro4',
              'Outpost_Colonial_Ruin_Medium_Pyro_Unoccupied_Pyro1')
READ = ('open', 'mixed', 'indoors')
# 5.0's refinery wings (T988, [PTU 5.0 build 13461600, provisional]): its contracts name four centers' refinery wings
# and Magnolia's, and none of the placed wing templates, so the outer-wing class had no member and all five read "?".
# The four read the placed generic wing through TWINS; Magnolia's, a site key on 4.10 too, keeps the class reading.
DC_WINGS_5_0 = ('DC_Stan_Aban_S1_Dupree_ManuF_RefineryWing', 'DC_Stan_Greycat_S1_ComplexB_RefineryWing',
                'DC_Stan_Hurston_S1_Cassillo_RefineryWing', 'DC_Stan_Hurston_S1_Farnesway_RefineryWing')
MAGNOLIA_WING = 'DC_Stan_SakuraSun_S1_Magnolia_RefineryWing'
GENERIC_WING = 'DC_Stan_Sublocation_RefinaryWing'          # the record's own spelling
BUILD_4_10 = '4.10.201.48085'


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def interior_tagged(site, interior):
    return any(br.tag_has(site.get('types') or [], t) for t in interior)


# ---- the hand entries against the table: each returns a list of problems, empty when the requirement holds
def os_r5(entries, doc):
    """OS-R5 both ways: every key an entry matches has the entry's word (every entry, not only the first that
    matches); every untagged key the table reads "open", "mixed" or "indoors" is matched by an entry."""
    out = []
    sites = doc['sites']
    for i, e in enumerate(entries):
        rx = re.compile(e['match'])
        for k in sorted(sites):
            if rx.search(k) and sites[k]['word'] != e['where']:
                out.append('entry %d (%s) matches %s, which the place reader reads %r'
                           % (i, e['where'], k, sites[k]['word']))
    for k in sorted(sites):
        s = sites[k]
        if not s['tagged'] and s['word'] in READ and not any(re.search(e['match'], k) for e in entries):
            out.append('%s reads %r and no entry matches it' % (k, s['word']))
    return out


def os_r10(entries, doc):
    """OS-R10: no key the table reads "?" is matched by an entry."""
    return ['%s reads "?" and entry %d matches it' % (k, i) for k in sorted(doc['sites'])
            if doc['sites'][k]['word'] == '?' for i, e in enumerate(entries) if re.search(e['match'], k)]


class TheTable(unittest.TestCase):
    """The committed site_places.json."""

    @classmethod
    def setUpClass(cls):
        cls.text = PLACES.read_bytes()
        cls.doc = load(PLACES)
        cls.briefs = load(BRIEFS)
        cls.hand = load(HAND)

    def test_format(self):
        self.assertNotIn(b'\r', self.text, 'site_places.json is written with LF')
        self.assertEqual(sp.render(self.doc), self.text.decode('utf-8'),
                         'site_places.json is not in the form site_places.py writes: run the tool')

    def test_shape(self):
        self.assertEqual(set(self.doc), {'_meta', 'sites'})
        m = self.doc['_meta']
        self.assertEqual(set(m), {'build', 'sites', 'words', 'open_folders'})
        self.assertEqual(m['sites'], len(self.doc['sites']))
        self.assertEqual(set(m['words']), set(sp.WORDS) | {'tagged'})
        self.assertEqual(m['open_folders'], sorted(set(m['open_folders'])))
        classes = {name for name, _rx in sp.CLASSES}
        kinds = {r['kind'] for r in sp.VOCABULARY}
        for k, s in self.doc['sites'].items():
            with self.subTest(key=k):
                self.assertEqual(set(s), {'class', 'tagged', 'source', 'from', 'places', 'word'})
                self.assertIn(s['class'], classes | {None})
                self.assertEqual(s['class'], sp.class_of(k))
                self.assertIs(type(s['tagged']), bool)
                self.assertIn(s['source'], sp.SOURCES)
                self.assertIn(s['word'], sp.WORDS)
                self.assertIsInstance(s['from'], list)
                for p in s['places']:
                    self.assertEqual(set(p), {'entity', 'n', 'word', 'kinds'})
                    self.assertTrue(isinstance(p['entity'], str) and p['entity'])
                    self.assertIn(p['word'], sp.WORDS)
                    self.assertTrue(set(p['kinds']) <= kinds, set(p['kinds']) - kinds)
                    self.assertTrue(all(type(v) is int and v > 0 for v in p['kinds'].values()))
                    self.assertEqual(sum(p['kinds'].values()), p['n'], 'every container has one kind')

    def test_same_sites_and_build_as_briefs(self):
        self.assertEqual(set(self.doc['sites']), set(self.briefs['sites']))
        self.assertEqual(self.doc['_meta']['build'], self.briefs['_meta']['build'])
        interior = self.hand.get('interior_tags') or []
        for k, s in self.briefs['sites'].items():
            self.assertEqual(self.doc['sites'][k]['tagged'], interior_tagged(s, interior), k)

    def test_each_word_from_its_places(self):
        """A key's word is its places' (rule 4) or, with none, its class's (5d) or "?"; the counts agree."""
        sites = self.doc['sites']
        for k, s in sites.items():
            with self.subTest(key=k):
                if s['source'] in ('own', 'owner variant', 'instances', 'part of'):
                    self.assertTrue(s['places'] and s['from'])
                    self.assertEqual(s['word'], sp.combine(p['word'] for p in s['places']))
                    if s['source'] == 'own':
                        self.assertEqual(s['from'], [k])
                elif s['source'] == 'class':
                    self.assertEqual(s['places'], [])
                    self.assertTrue(s['from'])
                    for m in s['from']:
                        self.assertEqual((sites[m]['class'], sites[m]['word']), (s['class'], s['word']), m)
                        self.assertNotIn(sites[m]['source'], ('class', 'none'), m)
                else:
                    self.assertEqual((s['source'], s['word'], s['places']), ('none', '?', []))
        words = collections.Counter(s['word'] for s in sites.values() if not s['tagged'])
        self.assertEqual(self.doc['_meta']['words'],
                         dict({w: words.get(w, 0) for w in sp.WORDS}, tagged=sum(s['tagged'] for s in sites.values())))

    def test_pinned_words(self):
        self.assertEqual(self.doc['_meta']['build'], BUILD, 'a new build: read the table again and these pins')
        self.assertEqual(self.doc['_meta']['words'], WORDS)

    def test_open_folders_pinned(self):
        """Every folder the vocabulary's last row catches is known: a new one fails here until it is classed (a new
        vocabulary row, or this pin moved after reading its containers)."""
        f = self.doc['_meta']['open_folders']
        self.assertEqual((len(f), hashlib.sha256('\n'.join(f).encode('utf-8')).hexdigest()), OPEN_FOLDERS)

    def test_no_tagged_place_reads_open(self):
        for k, s in self.doc['sites'].items():
            if s['tagged']:
                self.assertNotIn('open', [p['word'] for p in s['places']], k)
                self.assertNotEqual(s['word'], 'open', k)

    def test_the_5_0_wing_twins_leave_4_10_alone(self):
        """On 4.10 no contract names the four refinery wings TWINS gives a twin (so its table does not change), and
        Magnolia's reads the class; on another build each of the four that is a site key reads the generic wing."""
        sites = self.doc['sites']
        if self.doc['_meta']['build'] == BUILD_4_10:
            self.assertEqual([k for k in DC_WINGS_5_0 if k in sites], [])
            self.assertEqual(sites[MAGNOLIA_WING]['source'], 'class')
        for k in DC_WINGS_5_0:
            if k in sites:
                self.assertEqual((sites[k]['source'], sites[k]['from']), ('instances', [GENERIC_WING]), k)

    def test_the_reviews_finds_read_mixed(self):
        for keys, kind in ((CELLAR_OUTPOSTS, 'under:cellar'), (CAVE_RUINS, 'under:cave')):
            for k in keys:
                s = self.doc['sites'][k]
                self.assertEqual((s['source'], s['word']), ('own', 'mixed'), k)
                self.assertTrue(any(kind in p['kinds'] for p in s['places']), '%s: no %s container' % (k, kind))


class TheEntries(unittest.TestCase):
    """briefs.hand.json `sites` against site_places.json."""

    @classmethod
    def setUpClass(cls):
        cls.doc = load(PLACES)
        cls.entries = load(HAND).get('sites') or []

    def test_os_r5(self):
        self.assertEqual(os_r5(self.entries, self.doc), [])

    def test_os_r10(self):
        self.assertEqual(os_r10(self.entries, self.doc), [])

    def test_a_flipped_word_fails_os_r5(self):
        """The check can fail: each entry with its word changed, in a copy, is reported."""
        self.assertTrue(self.entries, 'briefs.hand.json has no sites entries')
        for i, e in enumerate(self.entries):
            for w in READ:
                if w != e['where']:
                    copy = [dict(x) for x in self.entries]
                    copy[i]['where'] = w
                    self.assertTrue(any(p.startswith('entry %d ' % i) for p in os_r5(copy, self.doc)), (i, w))

    def test_a_dropped_entry_and_a_wider_one_fail(self):
        self.assertTrue(self.entries)
        self.assertTrue(os_r5(self.entries[1:], self.doc))
        unread = sorted(k for k, s in self.doc['sites'].items() if s['word'] == '?')
        if unread:
            wide = self.entries + [{'match': '^' + re.escape(unread[0]) + '$', 'where': 'open'}]
            self.assertTrue(os_r10(wide, self.doc))

    def test_briefs_hand_words_are_the_place_readers(self):
        briefs = load(BRIEFS)['sites']
        for k, s in briefs.items():
            if s.get('where_src') == 'hand':
                self.assertEqual(s['where'], self.doc['sites'][k]['word'], k)


# ---- the rule over invented paths
P = 'pu\\loc\\mod\\'
ROW_PATHS = (   # one path per VOCABULARY row, in its order
    'setup\\elevator_setup\\elev_a.socpak',
    P + 'ugf\\util\\rm\\spawnc\\ugf_spawnc_001_occu_001.socpak',
    'pu\\props\\crates\\crate_a.socpak',
    P + 'cave\\sand\\cave_entrance_a.socpak',
    P + 'outpost\\col\\bunkers\\col_bnkr_a.socpak',
    P + 'outpost\\col\\module\\hq_a\\cel_entry_a\\cel_entry_a_int.socpak',
    P + 'ug_facility\\layout_a.socpak',
    P + 'ugf\\util\\struct\\m\\wing\\struct_m_base_cgo_001.socpak',
    P + 'ugf\\util\\struct\\lpd\\struct_base_lpd_s_001.socpak',
    P + 'ugf\\asd\\util\\ext\\asd_ext_a.socpak',
    P + 'ugf\\util\\rm\\room_a.socpak',
    P + 'station\\util_a\\orbital\\util_a_orbital_001_int.socpak',
    P + 'station\\util_a\\orbital\\util_a_orbital_001_ext.socpak',
    P + 'outpost\\ht\\lab\\asd_labdata_int_01a.socpak',
    P + 'outpost\\col\\module\\sngl_hab\\col_a_sngl_hab_sml_int_001.socpak',
    P + 'outpost\\col\\module\\standalone\\static\\wall\\wall_a.socpak',
)
OPEN = P + 'outpost\\col\\module\\standalone\\static\\wall\\wall_%03d.socpak'


class TheVocabulary(unittest.TestCase):

    def test_one_path_per_row(self):
        self.assertEqual(len(ROW_PATHS), len(sp.VOCABULARY))
        for i, path in enumerate(ROW_PATHS):
            self.assertEqual(sp.row_of(path)['row'], sp.VOCABULARY[i]['row'], path)
            self.assertEqual(sp.kind(path), sp.VOCABULARY[i]['kind'], path)
            self.assertEqual(sp._ROWS.index(sp.row_of(path)), i, path)

    def test_the_int_mark(self):
        for path, want in (('!test\\asd\\x.socpak', 'under:facility'), ('!testmaps\\y.socpak', 'under:facility'),
                           (P + 'outpost\\col\\module\\x\\interior_a.socpak', 'open'),    # "int" not a whole word
                           (P + 'outpost\\col\\module\\x\\int\\a.socpak', 'room'),        # a folder "int"
                           (P + 'outpost\\col\\module\\x\\hab_int\\a.socpak', 'room'),    # a folder ending "_int"
                           (P + 'outpost\\col\\module\\x\\a_int.socpak', 'room'),
                           (P + 'outpost\\ht\\lab\\hitech_lab_ext_base_01.socpak', 'open'),
                           (P + 'outpost\\ht\\station\\ht_station_001a_int.socpak', 'room'),  # a building, not a station
                           (P + 'nyx\\rockcracker\\rockcrack_int_a\\x.socpak', 'station:int'),
                           (P + 'station\\x\\operations\\a.socpak', 'station:int'),
                           (P + 'nyx\\x\\deck_a.socpak', 'open:station-ext'),
                           ('pu\\loc\\surface\\ugf\\a.socpak', 'open')):
            self.assertEqual(sp.kind(path), want, path)

    def test_open_folders_are_the_last_rows(self):
        rows = {'k': {'places': [{'paths': [ROW_PATHS[-1], ROW_PATHS[8], ROW_PATHS[-2], P + 'a\\b.socpak']}]}}
        self.assertEqual(sp.open_folders(rows), [P + 'a', P + 'outpost\\col\\module\\standalone\\static\\wall'])


class TheRule(unittest.TestCase):

    def test_one_cellar_among_200_open_containers(self):
        paths = [OPEN % i for i in range(200)] + [ROW_PATHS[5]]
        self.assertEqual(sp.read_place(paths, 'surface'), ('mixed', {'open': 200, 'under:cellar': 1}))
        self.assertEqual(sp.read_place(paths[:200], 'surface')[0], 'open')

    def test_enclosed(self):
        inside, deck = ROW_PATHS[11], ROW_PATHS[12]
        self.assertEqual(sp.read_place([inside, deck], 'space')[0], 'indoors')     # any enclosed place in space
        self.assertEqual(sp.read_place([inside, deck], None)[0], 'mixed')
        self.assertEqual(sp.read_place([inside, ROW_PATHS[14]], 'surface')[0], 'indoors')   # rooms are no open ground
        self.assertEqual(sp.read_place([ROW_PATHS[3], ROW_PATHS[0], ROW_PATHS[2]], 'surface')[0], 'indoors')

    def test_complex_rooms_and_nothing(self):
        self.assertEqual(sp.read_place([ROW_PATHS[13]], 'surface')[0], 'mixed')     # a lab building alone
        self.assertEqual(sp.read_place([ROW_PATHS[7], OPEN % 1], 'surface')[0], 'mixed')
        self.assertEqual(sp.read_place([ROW_PATHS[14]], 'surface')[0], 'open')      # rooms only
        self.assertEqual(sp.read_place([ROW_PATHS[0], ROW_PATHS[2]], 'surface')[0], '?')
        self.assertEqual(sp.read_place([], 'surface')[0], '?')

    def test_a_keys_word(self):
        self.assertEqual(sp.combine(['open', 'open']), 'open')
        self.assertEqual(sp.combine(['open', 'mixed', 'open']), 'mixed')
        self.assertEqual(sp.combine(['open', 'indoors']), 'mixed')                  # places that differ
        self.assertEqual(sp.combine(['indoors', 'indoors']), 'indoors')
        self.assertEqual(sp.combine(['open', '?']), '?')
        self.assertEqual(sp.combine([]), '?')

    def test_a_parent_container_is_left_out(self):
        places = [{'pak': 'a', 'entity': 'E1'}, {'pak': 'a', 'entity': None}, {'pak': 'b', 'entity': None}]
        self.assertEqual(sp.place_list(places), [places[0], places[2]])

    def test_owner_tokens(self):
        self.assertEqual(sp.stem_of('Outpost_Col_S_Pyro_HH_frm_Pyro1'), 'Outpost_Col_S_Pyro_*_frm_Pyro1')
        self.assertEqual(sp.stem_of('A_CFP_B_XT'), 'A_*_B_*')
        self.assertEqual(sp.stem_of('A_HHX_B'), 'A_HHX_B')                         # a whole `_` part only


def place(word):
    return {'pak': 'pu\\x\\%s.socpak' % word, 'entity': 'E_' + word, 'n': 1,
            'paths': [{'open': OPEN % 1, 'indoors': ROW_PATHS[6], '?': ROW_PATHS[0]}[word]]}


M = 'Outpost_Col_M_Pyro_'


class TheSiblingRules(unittest.TestCase):
    """Rule 5, in its order: own, TWINS, owner variant, instances, part of, class, none."""

    def words(self, comp, keys):
        return sp.site_words(comp, {k: {'setting': 'surface', 'tagged': False} for k in keys})

    def test_order(self):
        comp = {M + 'CFP_frm_Pyro1': [place('open')], M + 'HH_frm_Pyro1': [place('indoors')],
                M + 'HH_frm_Pyro1_Farm': [place('open')], M + 'XT_frm_Pyro1_Farm': [place('indoors')],
                M + 'XT_mng_Pyro2_Mine': [place('indoors')], M + 'XT_mng_Pyro2_Mine_HubA': [place('open')],
                M + 'XT_mng_Pyro2_Mine_Hub_B': [place('open')],
                M + 'HH_scrp_Pyro5b_Seer': [place('indoors')], M + 'CFP_scrp_Pyro5': [place('open')]}
        keys = [M + 'HH_frm_Pyro1', M + 'XT_frm_Pyro1', M + 'XT_mng_Pyro2', M + 'XT_mng_Pyro2_Mine_Missions',
                M + 'XT_mng_Pyro2_Mine', M + 'XT_mng_Pyro2_Mine_Hub', M + 'HH_scrp_Pyro5']
        r = self.words(comp, keys)
        # own, though an owner variant and an instance are placed
        self.assertEqual((r[M + 'HH_frm_Pyro1']['source'], r[M + 'HH_frm_Pyro1']['word']), ('own', 'indoors'))
        # owner variant before instances (XT_frm_Pyro1_Farm is placed); every variant read
        self.assertEqual((r[M + 'XT_frm_Pyro1']['source'], r[M + 'XT_frm_Pyro1']['from'], r[M + 'XT_frm_Pyro1']['word']),
                         ('owner variant', [M + 'CFP_frm_Pyro1', M + 'HH_frm_Pyro1'], 'mixed'))
        # instances: every placed <key>_<more>
        self.assertEqual((r[M + 'XT_mng_Pyro2']['source'], r[M + 'XT_mng_Pyro2']['from']),
                         ('instances', [M + 'XT_mng_Pyro2_Mine', M + 'XT_mng_Pyro2_Mine_HubA', M + 'XT_mng_Pyro2_Mine_Hub_B']))
        # instances before part of (XT_mng_Pyro2_Mine is a placed site key it extends)
        self.assertEqual((r[M + 'XT_mng_Pyro2_Mine_Hub']['source'], r[M + 'XT_mng_Pyro2_Mine_Hub']['from']),
                         ('instances', [M + 'XT_mng_Pyro2_Mine_Hub_B']))
        # part of: the longest placed site key of the class it extends
        self.assertEqual((r[M + 'XT_mng_Pyro2_Mine_Missions']['source'], r[M + 'XT_mng_Pyro2_Mine_Missions']['from']),
                         ('part of', [M + 'XT_mng_Pyro2_Mine']))
        # TWINS before the owner variant (CFP_scrp_Pyro5 is placed)
        self.assertEqual((r[M + 'HH_scrp_Pyro5']['source'], r[M + 'HH_scrp_Pyro5']['from'], r[M + 'HH_scrp_Pyro5']['word']),
                         ('instances', [M + 'HH_scrp_Pyro5b_Seer'], 'indoors'))

    def test_part_of_needs_a_site_key_of_the_same_class(self):
        comp = {M + 'XT_mng_Pyro2_Mine': [place('open')], 'Outpost_OLP': [place('open')]}
        # the placed parent is no site key, or of another class ('Outpost_OLP' is of none): no "part of", and no
        # class member was read
        r = self.words(comp, [M + 'XT_mng_Pyro2_Mine_Missions', 'Outpost_OLP', 'Outpost_OLP_Stanton1b_Missions'])
        for k in (M + 'XT_mng_Pyro2_Mine_Missions', 'Outpost_OLP_Stanton1b_Missions'):
            self.assertEqual((r[k]['source'], r[k]['word'], r[k]['from']), ('none', '?', []), k)
        r = self.words(comp, [M + 'XT_mng_Pyro2_Mine_Missions', M + 'XT_mng_Pyro2_Mine'])
        self.assertEqual(r[M + 'XT_mng_Pyro2_Mine_Missions']['source'], 'part of')

    def test_class_and_none(self):
        x = 'Outpost_Colonial_Ruin_Stanton1'
        comp = {x + 'a': [place('open')], x + 'b': [place('open')], 'Unclassed_A': [place('open')]}
        r = self.words(comp, [x + 'a', x + 'b', x + '_Occupied', 'Unclassed_B'])
        self.assertEqual((r[x + '_Occupied']['source'], r[x + '_Occupied']['word'], r[x + '_Occupied']['from']),
                         ('class', 'open', [x + 'a', x + 'b']))
        self.assertEqual((r['Unclassed_B']['source'], r['Unclassed_B']['word']), ('none', '?'))
        comp[x + 'b'] = [place('indoors')]                                           # members differ
        r = self.words(comp, [x + 'a', x + 'b', x + '_Occupied'])
        self.assertEqual((r[x + '_Occupied']['source'], r[x + '_Occupied']['word']), ('none', '?'))
        comp[x + 'b'] = [place('?')]                                                 # a member reads "?"
        r = self.words(comp, [x + 'a', x + 'b', x + '_Occupied'])
        self.assertEqual(r[x + '_Occupied']['word'], '?')

    def test_the_5_0_refinery_wings(self):
        """The four 5.0 refinery wings read the placed generic wing through TWINS (no placed template of their own,
        and the placed center wings are no site key); Magnolia's, no twin, takes the class's reading from the four."""
        for k in DC_WINGS_5_0:
            self.assertEqual(sp.TWINS[k][0], (GENERIC_WING,), k)
            self.assertEqual(sp.class_of(k), 'DC outer wings', k)
        self.assertNotIn(MAGNOLIA_WING, sp.TWINS)
        wing = {'pak': 'pu\\x\\wing.socpak', 'entity': 'E_wing', 'n': 1, 'paths': [ROW_PATHS[7]]}   # complex:dc-wing
        comp = {GENERIC_WING: [wing], 'DC_Stan_Hurston_S1_Cassillo_CombinedMarkupWing': [wing]}
        r = self.words(comp, DC_WINGS_5_0 + (MAGNOLIA_WING,))
        for k in DC_WINGS_5_0:
            self.assertEqual((r[k]['source'], r[k]['from'], r[k]['word']), ('instances', [GENERIC_WING], 'mixed'), k)
        self.assertEqual((r[MAGNOLIA_WING]['source'], r[MAGNOLIA_WING]['from'], r[MAGNOLIA_WING]['word']),
                         ('class', sorted(DC_WINGS_5_0), 'mixed'))

    def test_the_order_of_the_sites_does_not_matter(self):
        comp = {M + 'CFP_frm_Pyro1': [place('open')], M + 'HH_mng_Pyro2_Mine': [place('indoors')]}
        keys = [M + 'CFP_frm_Pyro1', M + 'HH_frm_Pyro1', M + 'HH_mng_Pyro2', M + 'HH_mng_Pyro2_Mine', M + 'XT_trdp_Pyro3']
        want = {k: (r['source'], r['word']) for k, r in self.words(comp, keys).items()}
        for seed in range(10):
            random.Random(seed).shuffle(keys)
            self.assertEqual({k: (r['source'], r['word']) for k, r in self.words(comp, keys).items()}, want)


# ---- the scan and the composition over an invented archive (plain-text XML passes the CryXmlB reader)
G_SITE = '11111111-2222-3333-4444-555555555555'
G_WING = 'aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee'
G_NONE = '99999999-8888-7777-6666-555555555555'
OC = 'data\\objectcontainers\\'
SYS = OC + 'pu\\system\\test\\testsystem.socpak'
LAYOUT = OC + 'pu\\loc\\mod\\outpost\\col\\layout\\layout_a.socpak'
LAYOUT_B = OC + 'pu\\loc\\mod\\outpost\\col\\layout\\layout_b.socpak'
FAC = OC + 'pu\\loc\\mod\\ugf\\fac\\fac_a.socpak'


def child(path, entity=None, inner=''):
    return '<Child name="Data/ObjectContainers/%s"%s>%s</Child>' % (path, ' entityName="%s"' % entity if entity else '',
                                                                    inner)


ARCHIVE = {
    SYS: {'testsystem.xml': '<C>%s</C>' % child('PU/loc/mod/outpost/col/layout/layout_a.socpak', 'RL_Test_001',
                                                child('PU/loc/mod/cave/sand/cave_a.socpak')),
          'entdata/rl_test_001.entxml': '<Entity Name="RL_Test_001" EntityClass="X"><T v="%s"/></Entity>' % G_SITE,
          'metadata/entitycomponentobjectmetadata.xml': '<M><T v="%s"/></M>' % G_SITE},     # a system's own: skipped
    LAYOUT: {'layout_a.xml': '<C>%s%s</C>' % (child('PU/loc/mod/outpost/col/module/standalone/static/wall/wall_a.socpak'),
                                              child('pu/loc/mod/outpost/col/module/sngl_hab/hab_sml_int_001.socpak')),
             'layout_a_editor.xml': '<M><T v="%s"/></M>' % G_WING},                         # an editor file: skipped
    OC + 'pu\\loc\\mod\\outpost\\col\\module\\standalone\\static\\wall\\wall_a.socpak': {'wall_a.xml': '<C/>'},
    OC + 'pu\\loc\\mod\\outpost\\col\\module\\sngl_hab\\hab_sml_int_001.socpak': {'hab_sml_int_001.xml': '<C/>'},
    OC + 'pu\\loc\\mod\\cave\\sand\\cave_a.socpak': {'cave_a.xml': '<C/>', 'metadata/x.xml': '<M v="%s"/>' % G_NONE},
    LAYOUT_B: {'layout_b.xml': '<C/>', 'metadata/m.xml': '<M><T v="%s"/></M>' % G_SITE.upper()},
    FAC: {'fac_a.xml': '<C>%s</C>' % child('PU/loc/mod/ugf/rm/room_a.socpak', 'Wing_001'),
          'entdata/wing_001.entxml': '<Entity Name="Wing_001"><T v="%s"/></Entity>' % G_WING,
          'metadata/subsumptionplatformcomponent.xml': '<M><T v="%s"/></M>' % G_WING},       # the wing's parent
    OC + 'pu\\loc\\mod\\ugf\\rm\\room_a.socpak': {'room_a.xml': '<C/>'},
}
RECORDS = [{'struct': 'MissionLocationTemplate', 'name': 'MissionLocationTemplate.Outpost_Test_Site', 'guid': G_SITE},
           {'struct': 'MissionLocationTemplate', 'name': 'MissionLocationTemplate.Outpost_Test_Wing', 'guid': G_WING},
           {'struct': 'Tag', 'name': 'Tag.Other', 'guid': G_NONE}]


class FakeArchive:
    def __init__(self, files):
        self.files = {k: {n: t.encode('utf-8') for n, t in v.items()} for k, v in files.items()}
        self.idx = {k: (k, 0, 0, 0, 0) for k in files}

    def socpak_files(self, pak):
        return (pak, {n: n for n in self.files[pak]}) if pak in self.files else (None, None)

    def socpak_read(self, base, entry):
        return self.files[base][entry]


class FakeGame:
    def __init__(self, records=RECORDS, files=ARCHIVE, version='T1'):
        self.build = {'version': version}
        self.dc = types.SimpleNamespace(records=records)
        self.arc = FakeArchive(files)

    def close(self):
        pass


class TheLevelData(unittest.TestCase):

    def level(self):
        return sp.Level(FakeArchive(ARCHIVE), sp.template_keys(types.SimpleNamespace(records=RECORDS)))

    def test_template_keys(self):
        self.assertEqual(sp.template_keys(types.SimpleNamespace(records=RECORDS)),
                         {G_SITE: 'Outpost_Test_Site', G_WING: 'Outpost_Test_Wing'})

    def test_scan(self):
        hits = self.level().scan()
        self.assertEqual(hits, {
            SYS: {'entdata/rl_test_001.entxml': {'Outpost_Test_Site'},
                  'metadata/entitycomponentobjectmetadata.xml': {'Outpost_Test_Site'}},
            LAYOUT_B: {'metadata/m.xml': {'Outpost_Test_Site'}},
            FAC: {'entdata/wing_001.entxml': {'Outpost_Test_Wing'},
                  'metadata/subsumptionplatformcomponent.xml': {'Outpost_Test_Wing'}}})

    def test_compose_and_read(self):
        level = self.level()
        comp = level.compose(level.scan())
        site = comp['Outpost_Test_Site']
        self.assertEqual([(p['entity'], p['n']) for p in site], [(None, 1), ('RL_Test_001', 4)])
        self.assertEqual(site[1]['paths'], sorted([
            'pu\\loc\\mod\\cave\\sand\\cave_a.socpak', 'pu\\loc\\mod\\outpost\\col\\layout\\layout_a.socpak',
            'pu\\loc\\mod\\outpost\\col\\module\\sngl_hab\\hab_sml_int_001.socpak',
            'pu\\loc\\mod\\outpost\\col\\module\\standalone\\static\\wall\\wall_a.socpak']))
        self.assertEqual(len(comp['Outpost_Test_Wing']), 2)
        rows = sp.site_words(comp, {'Outpost_Test_Site': {'setting': 'surface', 'tagged': False},
                                    'Outpost_Test_Wing': {'setting': None, 'tagged': True}})
        s, w = rows['Outpost_Test_Site'], rows['Outpost_Test_Wing']
        self.assertEqual([p['word'] for p in s['places']], ['open', 'mixed'])
        self.assertEqual(s['places'][1]['kinds'], {'open': 2, 'room': 1, 'under:cave': 1})
        self.assertEqual(s['word'], 'mixed')
        self.assertEqual([(p['entity'], p['word']) for p in w['places']], [('Wing_001', 'indoors')])  # parent left out
        self.assertEqual(w['word'], 'indoors')


class TheTool(unittest.TestCase):
    """main() over the invented archive: what it writes, --check, and its stops."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.p4k = self.dir / 'Data.p4k'
        self.p4k.write_bytes(b'')
        self.out = self.dir / 'site_places.json'
        briefs, hand = self.dir / 'briefs.json', self.dir / 'briefs.hand.json'
        briefs.write_text(json.dumps({'_meta': {'build': 'T1'}, 'sites': {
            'Outpost_Test_Site': {'setting': 'surface', 'types': ['Outpost']},
            'Outpost_Test_Wing': {'setting': None, 'types': ['Bunker/Wing']}}}), encoding='utf-8')
        hand.write_text(json.dumps({'interior_tags': ['Bunker'], 'sites': []}), encoding='utf-8')
        for name, value in (('OUT', self.out), ('BRIEFS', briefs), ('HAND', hand)):
            p = mock.patch.object(sp, name, value)
            p.start()
            self.addCleanup(p.stop)

    def main(self, *args, game=None):
        with mock.patch.object(sp.br, 'Game', lambda p4k: game or FakeGame()), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
            code = sp.main(['--p4k', str(self.p4k)] + list(args))
        return code, err.getvalue()

    def test_writes_then_checks(self):
        self.assertEqual(self.main('--check')[0], 1)
        self.assertFalse(self.out.exists(), '--check writes nothing')
        self.assertEqual(self.main()[0], 0)
        doc = load(self.out)
        self.assertNotIn(b'\r', self.out.read_bytes())
        self.assertEqual(doc['_meta'], {'build': 'T1', 'sites': 2, 'open_folders': [
            'pu\\loc\\mod\\outpost\\col\\layout', 'pu\\loc\\mod\\outpost\\col\\module\\standalone\\static\\wall'],
            'words': {'open': 0, 'mixed': 1, 'indoors': 0, '?': 0, 'tagged': 1}})
        self.assertEqual({k: (s['tagged'], s['word']) for k, s in doc['sites'].items()},
                         {'Outpost_Test_Site': (False, 'mixed'), 'Outpost_Test_Wing': (True, 'indoors')})
        self.assertEqual(self.main('--check')[0], 0)
        self.out.write_text(self.out.read_text(encoding='utf-8').replace('"mixed"', '"open"'), encoding='utf-8')
        before = self.out.read_bytes()
        self.assertEqual(self.main('--check')[0], 1)
        self.assertEqual(self.out.read_bytes(), before, '--check writes nothing')

    def test_stops_write_nothing(self):
        for game, says in ((FakeGame(records=RECORDS[2:]), 'no MissionLocationTemplate record'),
                           (FakeGame(files={}), 'no container names a site template'),
                           (FakeGame(version='T2'), 'briefs.json is for build T1'),
                           (FakeGame(records=[dict(RECORDS[0], name='MissionLocationTemplate.Other')]),
                            'no site key of briefs.json has a place')):
            code, err = self.main(game=game)
            self.assertEqual(code, 2, says)
            self.assertIn(says, err)
            self.assertFalse(self.out.exists(), says)

    def test_no_archive(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(sp.main(['--p4k', str(self.dir / 'missing.p4k')]), 2)
        self.assertFalse(self.out.exists())


if __name__ == '__main__':
    unittest.main()

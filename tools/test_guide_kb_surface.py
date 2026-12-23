"""Tests of scguide/kb/surface.py (task T1068): a planet laid out site by site, on an invented container.

    python -B -m unittest discover -s tools -p "test_guide_kb_surface.py"
"""
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from scguide import ids, sections  # noqa: E402
from scguide.kb import common, surface  # noqa: E402

PAK = surface.PLANETS[0]['pak']
HALL = 'data\\objectcontainers\\pu\\x\\tile\\tile_ht_a_guildhall_080m_001.socpak'
ROOM = 'data\\objectcontainers\\pu\\x\\hall_int_001.socpak'
PAD = 'data\\objectcontainers\\pu\\x\\tile\\tile_ht_a_landing_pad_080m_001.socpak'
LINK = 'x/metadata/subsumptionmissionlinkcomponent.xml'


def child(guid, name, kids='', cls='BaseLocationTemplate'):
    inner = '<ChildObjectContainers>%s</ChildObjectContainers>' % kids if kids else ''
    return '<Child entityName="%s" class="%s" guid="%s">%s</Child>' % (name, cls, guid, inner)


def ent(guid, pos, pak=None, size='100'):
    oc = '<P><EntityComponentObjectContainer objectContainer="%s"/></P>' % pak if pak else ''
    return ('<Entity EntityCryGUID="%s" Pos="%s">%s<EntityComponentLocation locationSize="%s"/></Entity>'
            % (guid, pos, oc, size))


def counts(**kw):
    return '<S>%s</S>' % ''.join('<EntityCount id="%s" count="%d"/>' % (k, v) for k, v in kw.items())


def planet(preset='Moraine'):
    tiles = child('g5', 'tile-1', cls='ObjectContainer') + child('g6', 'tile-2', cls='ObjectContainer')
    sites = (child('g3', 'location_ht_a_habitation_m_001 (Test Habs)', tiles, 'MissionLocationTemplate')
             + child('g4', 'location_ht_a_compound_m_001 (Liberated Fort Test)', '', 'MissionLocationTemplate')
             + child('g7', 'location_ht_a_campsite_s_001 (Campsite)-003', '', 'MissionLocationTemplate'))
    town = child('g2', 'cluster_ht_a_habitation_l_004_farming (Test Town)', sites)
    root = '<ObjectContainer><ChildObjectContainers>%s%s</ChildObjectContainers></ObjectContainer>' % (
        child('g1', 'sector_ht_a_grass_001 (Test Expanse)', town),
        child('g8', 'ht_a_terraformer_med_a-046', '', 'LocationObjectContainer'))
    files = {'nyx1.xml': root, 'nyx1/hcd/g3.xml':
             '<H presetRecordName="P.Faction_HCD_GenericLawful"><G><greenZoneSettings noFPSWeapons="1" '
             'noShipWeapons="1"/></G></H>', 'nyx1/hcd/g4.xml': '<H presetRecordName="P.Faction_HCD_%s"/>' % preset}
    for i, (g, pos, pak) in enumerate([
            ('g1', '1000000,0,0', None), ('g2', '0,1000100,0', None), ('g3', '0,0,1000200', None),
            ('g4', '0,0,-1000000', None), ('g5', '0,0,1000200', HALL), ('g6', '0,0,1000200', PAD),
            ('g7', '1,1,1000000', None), ('g8', '0,0,2000000', None)]):
        files['nyx1/entdata/%d.entxml' % i] = ent(g, pos, pak and pak[5:])
    return {PAK: files,
            HALL: {LINK: counts(supplies=2, spawn=3), 'h/entdata/1.entxml': '<E oc="%s"/>' % ROOM[5:].replace('\\', '/'),
                   'h_editor.xml': '<O><Object type="Bed_Medical_Location_T1"/><Object type="Brush"/></O>'},
            ROOM: {LINK: counts(server=4, spawn=1)},
            PAD: {LINK: counts(padl=1), 'p_editor.xml': '<O><Object type="X_FreightElevatorKiosk_1_a"/></O>'}}


class Source:
    records = [{'name': 'LocationEntityDeclaration.%s' % n, 'struct': 'LocationEntityDeclaration', 'guid': g, 'file': ''}
               for n, g in (('Destroyable_Supplies', 'supplies'), ('Destroyable_ServerRack_Locked', 'server'),
                            ('SpawnCloset', 'spawn'), ('Amenity_LandingPad_L', 'padl'))]
    build = {'version': 'fixture', 'change': '0'}
    parse_xml = staticmethod(ET.fromstring)

    def __init__(self, paks):
        self.paks = paks

    def container(self, pak):
        return {k: v.encode() for k, v in self.paks.get(pak, {}).items()}

    def record(self, rec, depth=12):
        return {}


def built(**kw):
    return surface.build(common.Context(Source(planet(**kw)), 'live', '.'))


class Sites(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = built()
        cls.p = cls.doc['places']

    def test_every_named_place_once_and_the_ground_counted(self):
        self.assertEqual(sorted(self.p), ['liberated-fort-test', 'nyx-i', 'test-expanse', 'test-habs', 'test-town'])
        self.assertEqual(self.p['test-town']['unnamed'], {'Campsite': 1})
        self.assertEqual((self.p['test-expanse']['towns'], self.p['test-expanse']['sites']), (1, 2))
        self.assertEqual(self.doc['planets']['nyx-i']['orbit'], {'terraformers': 1})

    def test_who_runs_it_and_the_armistice(self):
        habs, fort = self.p['test-habs'], self.p['liberated-fort-test']
        self.assertEqual((habs['run_by'], habs['stance'], habs['armistice']), ('Independent settlers', 'friendly', True))
        self.assertEqual((fort['run_by'], fort['stance']), ('Moraine', 'hostile'))
        self.assertNotIn('armistice', fort)
        self.assertEqual(self.p['test-town']['stance'], 'mixed')

    def test_open_and_indoors_by_the_container(self):
        habs = self.p['test-habs']
        self.assertEqual(habs['outdoors'], ['Supplies to destroy'])
        self.assertEqual(habs['indoors'], ['Server racks to destroy'])
        self.assertEqual(habs['guard_spots'], {'open': 3, 'indoors': 1})
        self.assertEqual(self.p['nyx-i']['targets'], [{'what': 'Supplies to destroy', 'open': 2, 'indoors': 0},
                                                      {'what': 'Server racks to destroy', 'open': 0, 'indoors': 4}])

    def test_services(self):
        habs = self.p['test-habs']
        self.assertEqual((habs['guild_halls'], habs['med_beds'], habs['freight'], habs['pads']), (1, 1, 1, {'L': 1}))
        self.assertEqual(self.p['test-town']['guild_halls'], 1)

    def test_each_turrets_size_and_the_generators(self):
        """T1130: the sizes smallest first, one a turret, two of one size twice; generators of every kind, open and indoors."""
        turret = '<Object type="InvisibleItemPort_Turret_Automated_Energy_BalancingSize%d_x"/>'
        yard, house = 'data\\objectcontainers\\a\\yard_001.socpak', 'data\\objectcontainers\\a\\house_int_001.socpak'
        paks = {yard: {LINK: counts(big=2, box=3), 'y_editor.xml': '<O>%s</O>' % ''.join(turret % n for n in (8, 1, 3)),
                       'y/1.entxml': '<E oc="%s"/>' % house[5:].replace('\\', '/')},
                house: {LINK: counts(small=4, spawn=1), 'h_editor.xml': '<O>%s</O>' % (turret % 1)}}
        declared = {'big': 'Destroyable_PowerGenerator_L', 'small': 'Destroyable_PowerGenerator_S_Locked',
                    'box': 'Destroyable_Supplies', 'spawn': 'SpawnCloset'}
        tiles = surface.Tiles(lambda p: {k: v.encode() for k, v in paks.get(p, {}).items()}, ET.fromstring, declared)
        rec = {}
        surface.add_content(rec, [yard, yard], tiles)
        self.assertEqual((rec['turrets'], rec['turret_sizes'], rec['generators']), (8, [1, 1, 1, 1, 3, 3, 8, 8], 12))
        surface.add_content(rec, [], tiles)
        self.assertEqual((rec['turrets'], rec['turret_sizes'], rec['generators']), (0, [], 0))
        for f in ('turret_sizes', 'generators'):
            self.assertIn(f, surface.FIELDS)

    def test_the_size_in_the_entity_name(self):
        for size, entity in (('XS', 'location_ht_a_agriculture_remote_ xs_001 (Moraine Farm of Loyalty)'),
                             ('XL', 'location_ht_a_compound_xl_001 (Liberated Fort Test)'), ('S', 'x_s_001 (An _xl_ Farm)'),
                             (None, 'location_ht_a_probe_001'), (None, None)):
            with self.subTest(entity=entity):
                self.assertEqual(surface.size_of(entity), size)

    def test_the_name_the_star_map_shows(self):
        """T1081: the guild hall's site, else the largest (a guess), else none."""
        t = self.p['test-town']
        self.assertEqual((t['map_name'], t['map_site'], t.get('map_guess')), ('Test Habs', 'test-habs', None))
        for row in (self.p['test-habs'], self.p['test-expanse']):
            self.assertNotIn('map_name', row)
        small, big = {'name': 'B', 'radius': 90}, {'name': 'A', 'radius': 500}
        self.assertEqual(surface.map_site([small, big]), (big, True))
        self.assertEqual(surface.map_site([dict(small, guild_halls=1), big])[0]['name'], 'B')
        self.assertEqual(surface.map_site([{'name': 'Z'}, {'name': 'C'}]), ({'name': 'C'}, True))
        self.assertEqual(surface.map_site([]), (None, False))

    def test_a_town_leads_with_the_maps_name(self):
        nodes = {n.raw: n for n in ids.surface_sites('surface_sites', self.doc, {'surface_sites': self.doc})}
        self.assertEqual([nodes[k].name for k in ('test-town', 'test-habs')], ['Test Habs (Test Town)', 'Test Habs'])
        self.assertEqual(ids.town_name({'name': 'T', 'map_name': 'M', 'map_guess': True}), 'M? (T)')
        self.assertEqual(ids.town_name({'name': 'T'}), 'T')
        grounds = {'g': {'name': 'arid', 'towns': [{'name': 'T', 'region': 'R', 'map_name': 'M'}]}}
        row = ids.ore_grounds({'found': [{'spot': 's', 'name': 'P', 'grounds': ['g']}]}, {'s': {'grounds': grounds}})[0]
        self.assertEqual(row['towns'], ['M (T), R'])

    def test_positions_and_codes(self):
        habs = self.p['test-habs']
        self.assertEqual((habs['lat'], habs['altitude']), (90.0, 200))
        self.assertEqual(habs['code'], 'location_ht_a_habitation_m_001 (Test Habs)')
        self.assertEqual((habs['land'], habs['town'], habs['region']), ('grass', 'test-town', 'test-expanse'))

    def test_a_new_group_stops_the_run(self):
        with self.assertRaises(common.TableError):
            built(preset='SomebodyNew')

    def test_no_container_gives_an_empty_table(self):
        self.assertEqual(surface.build(common.Context(Source({}), 'live', '.'))['places'], {})

    def test_the_extension_and_its_parents(self):
        self.assertEqual(sections.problems(), [])
        nodes = {n.raw: n for n in ids.surface_sites('surface_sites', self.doc, {'surface_sites': self.doc})}
        parents = {k: [str(t) for rel, t, _q, _w in n.links if rel == 'parent'] for k, n in nodes.items()}
        self.assertIn('test_town', parents['test-habs'][0])
        self.assertIn('nyx_i', parents['test-expanse'][0])
        self.assertEqual(parents['nyx-i'], [])


if __name__ == '__main__':
    unittest.main()

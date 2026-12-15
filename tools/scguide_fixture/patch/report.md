# SC Guide changes: prev 9.9.100.1 -> live 9.9.200.2

3 table(s) compared, 3 with changes.

## loot: a table on the new side only (1 record(s)); its records are not listed

## ship_specs: 0 added, 0 removed, 0 renamed, 1 changed
Example Skiff: health 1000 -> 900 (-10 %, nerf)
Example Skiff: flight.scm_speed 200 -> 210 (+5 %, buff)
Example Skiff: loadout[hp_nose].item exmp_gun_old -> exmp_gun_new

## ship_weapons: 2 added, 2 removed, 1 renamed, 1 changed
renamed: Old Gun (ship_item:exmp_gun_old) -> New Gun (ship_item:exmp_gun_new)
Alpha Gun: stats.spread 0 -> 2 (+2, up)
Alpha Gun: ports[optic].size 1 -> 2 (+100 %, up)
Alpha Gun: stats.damage.physical 100 -> 120 (+20 %, buff)
Alpha Gun: stats.heat 10 -> 12 (+20 %, up)
Alpha Gun: stats.fire_rate 600 -> 540 (-10 %, nerf)
Alpha Gun: stats.damage.energy (absent) -> 5
Alpha Gun: stats.fire_modes ["Auto"] -> ["Auto", "Burst"]
New Gun: stats.ammo 50 -> 60 (+20 %, buff)
added: Twin Gun (ship_item:exmp_gun_twin2)
added: Delta Gun (ship_item:exmp_gun_delta)
removed: Gone Gun (ship_item:exmp_gun_gone)
removed: Twin Gun (ship_item:exmp_gun_twin)

## Touches you
changed ship:exmp_skiff (ship_specs): journal/2026/2026-12-01.json: entries[0].refs[1], state.json: ships[0].ship
renamed ship_item:exmp_gun_old (ship_weapons): journal/2026/2026-12-01.json: entries[0].refs[0], journal/2026/2026-12-01.json: entries[0].title, notes/guns.json: notes[0].about[0], plans/guns.json: refs[0], plans/guns.json: summary and 4 more
changed ship_item:exmp_gun_alpha (ship_weapons): journal/2026/2026-12-01.json: entries[0].body[0].p
removed ship_item:exmp_gun_gone (ship_weapons): state.json: ships[0].note

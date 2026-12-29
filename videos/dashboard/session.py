"""The invented session of video 2: what the game would write in its log and send, and what the hand does on the page.

Nobody's data: the player, the ids and the server are the ones of the dashboard's own test logs. A set is a dashboard that
has read a session up to that moment; a step's `do` is a function do_<name>(film, seconds, more) here. `film` is
kit/page.py's Film. A log line is a text (written now) or (seconds ago, text).
"""
import json

ME, MY_ID = "Pilot_Example", 900000000003
NOBODY = "00000000-0000-0000-0000-000000000000"
BUILD = 13486822
NOTICE = "[Team_CoreGameplayFeatures][Missions][Comms]"
STATION = {"NB": ("Stanton4_NewBabbage", 6), "ARC-L4": ("LOC_RR_S3_L4", 14), "CRU-L1": ("RR_CRU_L1", 12)}
GOLEM, M80, OX, PISCES = "DRAK_Golem", "ORIG_m80", "DRAK_Golem_OX", "ANVL_C8R_Pisces"
SHIPS = {GOLEM: "Drake Golem", M80: "Origin M80", OX: "Drake Golem OX", PISCES: "Anvil C8R Pisces Rescue"}


# --- The log's lines ------------------------------------------------------------------------------------------------

def ago(seconds, *lines):
    return [(seconds, line) for line in lines]


def boot(when):
    return (ago(when, 'BackupNameAttachment=" Build(%d) 27 Nov 26 (18 00 00)"  -- used by backup system' % BUILD, "FileVersion: 5.0.205.51942")
            + ago(when - 5, "[Notice] <AccountLoginCharacterStatus_Character> Character: createdAt 900000000001 - updatedAt 900000000002 - geid %d"
                  " - accountId 1000001 - name %s - state STATE_CURRENT [Team_GameServices][Login]" % (MY_ID, ME),
                  "[Notice] <Legacy login response> [CIG-net] User Login Success - Handle[%s] - Time[900000000004] [Team_GameServices][Login]" % ME)
            + ago(when - 8, '[CSessionManager::RequestFrontEnd] Started - RequestFrontEndReason="ProcessBootRequest"!', "[CSessionManager::OnClientSpawned] Spawned!"))


def join():
    return ["[Notice] <Join PU> address[192.0.2.1] port[64353] shard[pub_example_00000000_001] locationId[900000000005] [Team_GameServices][GIM][Matchmaking]",
            "[CSessionManager::ConnectCmd] Connect started!"]


def spawn(place):
    return [moved(0, 6, 6), "[CSessionManager::OnClientSpawned] Spawned!", inventory(place)]


def moved(old, new, landing):
    ids = [0 if n == 0 else 900000000000 + n for n in (landing if landing != new else 0, landing if landing == new else 0, old, new)]
    return ("[Notice] <Update Inventory Location> Player [%s] is changing location. Landing [%d] -> [%d]. Location [%d] -> [%d]. Pending [0]"
            " [Team_CoreGameplayFeatures][Inventory]" % (ME, *ids))


def inventory(place):
    return "[Notice] <RequestLocationInventory> Player[%s] requested inventory for Location[%s] [Team_CoreGameplayFeatures][Inventory]" % (ME, STATION[place][0])


def notice(text, mission=NOBODY, objective="", number=20):
    return ('[Notice] <SHUDEvent_OnNotification> Added notification "%s: " [%d] to queue. New queue size: 1, MissionId: [%s], ObjectiveId: [%s] %s'
            % (text, number, mission, objective, NOTICE))


def board(ship, number=10):
    return ["[Notice] <CEntityComponentShipListProvider::SetVehicleSpawningInformations> SetVehicleSpawningInformations - VehicleEntityId: [9000000000%d],"
            " LandingArea: %s's\r\n%s Small Hangar [Team_GameServices][ASOP]" % (number, ME, "{now}"),
            notice("You have joined channel '%s : %s'.\r\n{now} " % (SHIPS[ship], ME), number=13)]


def leave():
    return [moved(6, 11, 6)]


def target(ship, start, place, number=10):
    head = "[Notice] <%s> [ItemNavigation][CL][4616] | NOT AUTH | {0}_9000000000{1}[9000000000{1}]|CSCItemNavigation::".format(ship, number)
    code = STATION[place][0] if place != "CRU-L1" else "LOC_RR_S2_L1"
    tail = " [Team_CGP4][QuantumTravel]"
    return [head % "Player Selected Quantum Target - Local" + "OnPlayerSelectedQuantumTarget|Player has selected point %s as their destination, routing locally" % code + tail,
            head % "Calculate Route" + "CalculateRoute|Projected Start Location is %s for route to destination %s" % (start, code) + tail,
            head % "Calculate Route" + "CalculateRoute|Successfully calculated route to %s fuel estimate 153453.000000" % code + tail]


def arrived(ship, number=10):
    return ("[Notice] <Quantum Drive Arrived - Arrived at Final Destination> [ItemNavigation][CL][4616] | NOT AUTH | {0}_9000000000{1}[9000000000{1}]"
            "|CSCItemNavigation::OnQuantumDriveArrived|Quantum Drive has arrived at final destination [Team_CGP4][QuantumTravel]").format(ship, number)


def mission_of(number):
    return "e00000%d1-0000-4000-8000-0000000000%d1" % (number, number)


def job(number, giver, contract, title, objectives):
    """A contract accepted, with what it asks for: [(id, text)]."""
    mission = mission_of(number)
    first = ("[Notice] <CLocalMissionPhaseMarker::CreateMarker> Creating objective marker: missionId [%s], generator name [%s], contract [%s],"
             " contractDefinitionId[e00000%d2-0000-4000-8000-0000000000%d2], objectiveId [%s], markerEntityId [4460], zoneHostId [900000000007],"
             " [Team_MissionFeatures][Missions]" % (mission, giver, contract, number, number, objectives[0][0]))
    return [first, notice("Contract Accepted:  " + title, mission)] + [notice("New Objective: " + text, mission, one) for one, text in objectives]


def destroyed(cls, number, old, new):
    return ("[Notice] <Vehicle Destroyed> Vehicle '{0}_9000000000{1}' [9000000000{1}] class '{0}' (owner player [0], driver [{2}]) destroyed: reason [Combat]"
            " level [{3}] -> [{4}] flags [2022] killer '{5}' [{6}] authority [0] [Team_CGP4][Vehicle]").format(
                cls, number, 900000000099 if old == 0 else 0, old, new, ME, MY_ID)


BOUNTY = (3, "InterSec_KillShip", "InterSec_Bounty_Nyx_Easy", "Terrorist Rel Hosk to be Neutralized",
          [("e0000033-0000-4000-8000-000000000033", "Neutralize Rel Hosk")])
DROP = "dropoff_e0000023-0000-4000-8000-000000000023_%d"
HAUL = (2, "Covalex_Hauling", "HaulCargo_AToB_Stanton1_Intro", "Opportunity for Independent Cargo Hauler",
        [(DROP % 0, "Deliver 0/16 SCU of Quartz to CRU-L1 Ambitious Dream Station"), (DROP % 1, "Deliver 0/8 SCU of Quartz to Orison")])


def past(when, ship, *more, left=True):
    """A session that began `when` seconds ago in New Babbage and has left it in `ship` (unless `left` is False); then `more`."""
    return (boot(when) + ago(when - 90, *join()) + ago(when - 120, *spawn("NB")) + ago(when - 300, *board(ship)) + (ago(when - 360, *leave()) if left else []) + list(more))


# --- The sets -------------------------------------------------------------------------------------------------------

def cruise(film):
    """A small ship that has just left New Babbage: nothing special going on."""
    film.open(past(1500, PISCES, left=False), wide=(1920, 1080))
    film.ship(PISCES, speed=140.0, fuel=0.84)
    film.warp(0.25)


def nothing(film):
    """No game, and a last session with something in it."""
    film.open(past(90000, OX, *ago(88000, *job(*HAUL)), *ago(86500, *target(OX, "microTech", "CRU-L1")), *ago(86200, arrived(OX)),
                   *ago(86000, moved(0, 12, 12), inventory("CRU-L1")),
                   *ago(85500, notice("Contract Complete: Opportunity for Independent Cargo Hauler", mission_of(2)), notice("Awarded 50250 aUEC"))),
              game=False)


def travel(film):
    film.open(boot(1900) + ago(1810, *join()) + ago(1780, *spawn("NB")), picks=[("Tungsten", 700), ("Beryl", None)])
    film.foot(412300)


def fight(film):
    film.open(past(2700, M80))
    film.ship(M80, speed=180.0, fuel=0.9)


def haul(film):
    film.open(past(1900, OX, *ago(1000, *job(*HAUL)), *ago(260, *target(OX, "microTech", "CRU-L1")), *ago(8, arrived(OX))))
    film.ship(OX, speed=210.0, fuel=0.77)


def hands(film):
    """For the hand: a dashboard at rest in a cockpit, with the list of the game's actions built."""
    film.open(past(3100, PISCES, left=False), actions=True)
    film.ship(PISCES, speed=95.0, fuel=0.62)


SETS = {"cruise": cruise, "nothing": nothing, "travel": travel, "fight": fight, "haul": haul, "hands": hands}


# --- What the steps do ----------------------------------------------------------------------------------------------

NEAR = 790                       # as wide as a close look is, in the page's measure: its small letters are then 2/3 of the caption's
WORDS = """((all) => { let x = 1e9, y = 1e9, right = 0, low = 0, sizes = []; for (const e of document.querySelectorAll(all)) {
  const walk = document.createTreeWalker(e, NodeFilter.SHOW_TEXT); for (let n; (n = walk.nextNode());) { if (!n.textContent.trim()) continue;
  const range = document.createRange(); range.selectNodeContents(n); for (const b of range.getClientRects()) if (b.width > 1 && b.height > 1) {
  x = Math.min(x, b.left); y = Math.min(y, b.top); right = Math.max(right, b.right); low = Math.max(low, b.bottom);
  sizes.push(parseFloat(getComputedStyle(n.parentElement).fontSize)); } } }
  return sizes.length ? [x, y, right - x, low - y, Math.min(...sizes), Math.max(...sizes)] : null; })(%s)"""


def near(film, what, wide=NEAR, at="middle"):
    """The camera goes close to the words in `what` (a selector). They stand in the middle of the picture, or at its top."""
    code = WORDS % json.dumps(what)
    if not film.page.wait("!!" + code, 4):
        raise AssertionError("There are no words in %r." % what)
    x, y, w, h, small, large = film.js(code)
    film.look([x + w / 2 - max(w, wide) / 2, y, max(w, wide), max(h, 0.45 * max(w, wide)) if at == "top" else h])
    film.mark("letters", what=what, small=small, large=large)


def looks(film, plan):
    """A storyboard's `with` as events of film.over: [[part of the step, selector, how wide], ...]. The first look is the whole page."""
    return [(part, lambda what=what: near(film, *what)) for part, *what in plan or []]


def between(a, b, part):
    return a + (b - a) * min(1.0, max(0.0, part))


def steady(film, ship, speed, **more):
    """Readings that move a little, as a ship's do."""
    import math
    return lambda part: film.ship(ship, speed=max(0.0, speed + 14 * math.sin(part * 25) + 6 * math.sin(part * 61)), **more)


def do_look(film, seconds, more):
    """Nothing happens but time."""
    film.look()
    film.away()
    film.over(seconds, *looks(film, more))


def do_jump_away(film, seconds, more):
    """A jump, seen from the desk: the page turns to Travel by itself."""
    def go():
        film.log(*target(PISCES, "microTech", "ARC-L4"))
        film.warp(1.0)
    film.away()
    film.over(seconds, (0.52, go), readings=lambda part: film.ship(
        PISCES, speed=between(140, 220, part * 2) if part < 0.55 else between(220, 980, (part - 0.55) * 3), fuel=0.84, mode="SCM" if part < 0.35 else "NAVIGATION"))


def do_fly_on(film, seconds, more):
    film.over(seconds, readings=steady(film, PISCES, 980.0, fuel=0.83, mode="NAVIGATION"))


def do_start_the_game(film, seconds, more):
    """The game starts, stands at its menu, and lets the player in at New Babbage."""
    boots = [line for _, line in boot(0)]
    film.look()
    film.away()
    film.over(seconds, (0.06, film.start_game), (0.08, lambda: film.fresh_log(boots)), (0.4, lambda: film.log(*join())),
              (0.45, lambda: film.log(*spawn("NB"))), (0.5, lambda: film.foot(412300)), *looks(film, more))
    film.shows("now")


def do_jump(film, seconds, more):
    """Into the Golem, a target, and the jump."""
    film.look()
    film.away()
    film.over(seconds, (0.14, lambda: film.log(*board(GOLEM), *leave(), *target(GOLEM, "microTech", "ARC-L4"))), *looks(film, more), readings=lambda part: part > 0.14 and film.ship(
        GOLEM, speed=between(140, 90, part * 5) if part < 0.35 else between(90, 1000, (part - 0.35) * 4), fuel=between(0.84, 0.8, part), mode="NAVIGATION"))
    film.shows("travel")


def do_in_the_jump(film, seconds, more):
    film.over(seconds, *looks(film, more), readings=steady(film, GOLEM, 1000.0, fuel=0.8, mode="NAVIGATION"))


def do_arrive_to_mine(film, seconds, more):
    film.look()
    film.over(seconds, (0.14, lambda: film.log(arrived(GOLEM))), *looks(film, more), readings=lambda part: film.ship(
        GOLEM, speed=between(1000, 45, part * 4), fuel=0.8, mode="NAVIGATION" if part < 0.3 else "SCM"))
    film.shows("mining")


def do_scan(film, seconds, more):
    film.over(seconds, *looks(film, more), readings=steady(film, GOLEM, 18.0, fuel=0.79))


def do_take_the_job(film, seconds, more):
    film.look()
    film.away()
    film.over(seconds, (0.08, lambda: film.log(*job(*BOUNTY))), *looks(film, more), readings=steady(film, M80, 240.0, fuel=0.88))


def do_fight(film, seconds, more):
    """Two ships down, and what it costs."""
    film.look()
    def reads(part):
        shots = sum(part > p for p in (0.2, 0.3, 0.5, 0.62, 0.78))
        film.ship(M80, speed=between(420, 260, abs((part * 5) % 2 - 1)), fuel=between(0.88, 0.8, part), cm=(48 - 2 * shots, 12 - (part > 0.55)),
                  shields=max(0.34, 1 - 1.1 * part if part < 0.6 else 0.34 + (part - 0.6) * 0.9))
    film.over(seconds, (0.34, lambda: film.log(destroyed("DRAK_Buccaneer", 41, 0, 1))), (0.44, lambda: film.log(destroyed("DRAK_Buccaneer", 41, 1, 2))),
              (0.84, lambda: film.log(destroyed("DRAK_Cutlass_Black", 42, 0, 2))), *looks(film, more), readings=reads)


def do_missile(film, seconds, more):
    film.look()
    film.over(seconds, *looks(film, more), readings=lambda part: film.ship(M80, speed=between(300, 520, part * 2), fuel=0.79, cm=(38 - 2 * (part > 0.5), 11), shields=0.7,
                                                                           annun={"misl": "MAJOR_FLASHING" if part > 0.12 else "OFF"}))


def do_hauling(film, seconds, more):
    film.look()
    film.away()
    film.over(seconds, *looks(film, more), readings=steady(film, OX, 210.0, fuel=0.77))


def do_deliver(film, seconds, more):
    """Down at the station, the first stop done."""
    film.over(seconds, (0.03, lambda: film.log(moved(0, 12, 12), inventory("CRU-L1"))),
              (0.28, lambda: film.log(notice("Objective Complete: Deliver 16/16 SCU of Quartz to CRU-L1 Ambitious Dream Station", mission_of(2), DROP % 0))),
              *looks(film, more), readings=lambda part: film.ship(OX, speed=0.0, fuel=0.76, gear="DEPLOYED"))


def flying(film):
    return steady(film, PISCES, 95.0, fuel=0.62)


# The hand's steps are timed by their words: until(film, seconds, part) waits for that part of the step.

def until(film, seconds, part):
    left = seconds * part - film.since()
    if left > 0.1:
        film.over(left, readings=flying(film))


def do_choose(film, seconds, more):
    """The little arrow, and a page picked by hand. `with`: its name in the panel."""
    film.look()
    until(film, seconds, 0.2)
    near(film, "#sw", 560)
    until(film, seconds, 0.29)
    film.click("#sw-more", 0.8, "!document.getElementById('panel').hidden")
    near(film, "#picks", 640)
    until(film, seconds, 0.48)
    film.click('#picks .pick[data-view="%s"]' % more, 0.8, "document.getElementById('view-host').classList.contains('v--%s')" % more)
    film.shows(more)
    film.look()
    until(film, seconds, 0.72)
    x, y, w, h = film.box(".ds__main")
    film.look([x + 14, y + 85, w - 46, 340])         # the first places of the list; it goes on below the page
    until(film, seconds, 1)


def do_live(film, seconds, more):
    film.look()
    until(film, seconds, 0.4)
    near(film, "#sw", 560)
    until(film, seconds, 0.62)
    film.click("#sw-live", 0.7, "document.getElementById('view-host').classList.contains('v--now')")
    film.look()
    until(film, seconds, 1)


def do_dismiss(film, seconds, more):
    """A note comes, and its x takes it away."""
    film.look()
    film.away()
    film.log(notice("Received Blueprint: Endurance"))
    until(film, seconds, 0.24)
    near(film, "#alerts .alert", NEAR)
    until(film, seconds, 0.46)
    x, y, w, h = film.box("#alerts .alert button")
    film.look([x + w - 520, y - 30, 560, 120])
    film.click("#alerts .alert button", 1.0, "!document.querySelector('#alerts .alert')")
    until(film, seconds, 0.72)
    film.look()
    until(film, seconds, 1)


def do_find(film, seconds, more):
    """Rig reference, Find, Actions, a word. `with`: the word."""
    until(film, seconds, 0.05)
    near(film, "#sw", 560)
    until(film, seconds, 0.2)
    film.click("#sw-rig", 0.7, "!!document.querySelector('.rig .tab[data-page=\"find\"]')")
    near(film, '.rig .tab[data-page="find"]', NEAR)
    film.click('.rig .tab[data-page="find"]', 0.8, "!!document.querySelector('.rig .seg__b[data-list=\"actions\"]')")
    x, y, w, h = film.box(".rig .find__in")
    film.look([x - 40, y - 20, 800, 260])            # the word goes in here, Actions is beside it, what it finds below
    film.click('.rig .seg__b[data-list="actions"]', 0.8, "document.querySelectorAll('.rig .act__list .ar').length > 0")
    film.click(".rig .find__in", 0.6)
    film.type(more)
    until(film, seconds, 1)


def part_of_settings(*names, of=""):
    return ", ".join('#settings section[aria-labelledby="set-%s-h"] %s' % (name, of) for name in names)


def before_color(film):
    """Back from Rig reference."""
    film.js("document.getElementById('sw-live').click()")


def do_color(film, seconds, more):
    """The gear: another color. `with`: red, green and blue."""
    near(film, "#sw", 560)
    until(film, seconds, 0.08)
    film.click("#sw-gear", 0.7, "document.getElementById('settings').open")
    x, y, w, h = film.box("#set-base, #set-apply")
    film.look([x - 50, y - 40, 540, 120])
    film.click("#set-base", 0.7)
    film.js("document.getElementById('set-base').select()")
    film.type(more)
    film.look([x + w - 520, y - 40, 540, 120])
    film.click("#set-apply", 0.6)
    film.look()
    until(film, seconds, 1)


def do_light(film, seconds, more):
    """Light instead of dark, and what else the window has."""
    near(film, part_of_settings("app", "lay", of=".seg"), 520)
    until(film, seconds, 0.14)
    film.click('input[name="appearance"][value="light"] + span', 0.7)
    film.look()
    until(film, seconds, 0.42)
    near(film, part_of_settings("app", "lay", of=".seg"), 520)
    film.move(part_of_settings("lay", of="label:last-of-type"), 1.2)
    until(film, seconds, 0.72)
    near(film, part_of_settings("fr", "st", of=".cap") + ", " + part_of_settings("fr", "st", of=".seg"), 590)
    film.move(part_of_settings("fr", of="label:last-of-type"), 1.2)
    until(film, seconds, 1)


def before_quiet(film):
    """The settings as they were, and closed."""
    film.js("document.querySelector('input[name=\"appearance\"][value=\"dark\"]').click()")
    film.post("/api/settings", {"key": "theme.base", "value": "0,0,255"})
    film.js("document.getElementById('set-x').click()")
    film.away()


def do_quiet(film, seconds, more):
    """Things go on in the log, line by line."""
    film.look()
    film.warp(0.25)
    film.over(seconds, (0.12, lambda: film.log(notice("Entered Monitored Space"))), (0.4, lambda: (film.log(*target(PISCES, "microTech", "ARC-L4")), film.warp(1.0))),
              (0.8, lambda: (film.log(arrived(PISCES)), film.warp(0.25))), readings=flying(film))


def do_readings(film, seconds, more):
    film.look()
    film.over(seconds, *looks(film, more), readings=lambda part: film.ship(
        PISCES, speed=between(95, 640, part * 1.4), fuel=between(0.62, 0.5, part), shields=between(0.4, 1.0, part)))

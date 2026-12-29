"""The invented session of video 2: what the game would write in its log and send, and what the hand does on the page.

Nobody's data: the player, the ids and the server are the ones of the dashboard's own test logs. A set is a dashboard that
has read a session up to that moment; a step's `do` is a function do_<name>(film, seconds, more) here. `film` is
kit/page.py's Film. A log line is a text (written now) or (seconds ago, text).
"""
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
    film.open(past(1900, GOLEM), picks=[("Tungsten", 700), ("Beryl", None)])
    film.ship(GOLEM, speed=140.0, fuel=0.84)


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

def between(a, b, part):
    return a + (b - a) * min(1.0, max(0.0, part))


def steady(film, ship, speed, **more):
    """Readings that move a little, as a ship's do."""
    import math
    return lambda part: film.ship(ship, speed=max(0.0, speed + 14 * math.sin(part * 25) + 6 * math.sin(part * 61)), **more)


def do_look(film, seconds, more):
    """Nothing happens but time. `with`: what to look at, after a moment."""
    film.away()
    film.look()
    film.over(seconds, (0.35, lambda: film.look(more)))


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
    film.away()
    film.look()
    film.over(seconds, (0.06, film.start_game), (0.08, lambda: film.fresh_log(boots)), (0.45, lambda: film.log(*join())),
              (0.52, lambda: film.log(*spawn("NB"))), (0.6, lambda: film.foot(412300)))
    film.shows("now")


def do_jump(film, seconds, more):
    """The Golem sets a target and jumps."""
    def set_target():
        film.log(*target(GOLEM, "microTech", "ARC-L4"))
    film.away()
    film.look()
    film.over(seconds, (0.1, set_target), (0.3, lambda: film.look(more)), readings=lambda part: film.ship(
        GOLEM, speed=between(140, 90, part * 9) if part < 0.3 else between(90, 1000, (part - 0.3) * 4), fuel=between(0.84, 0.8, part), mode="NAVIGATION"))
    film.shows("travel")


def do_in_the_jump(film, seconds, more):
    film.look(more)
    film.over(seconds, readings=steady(film, GOLEM, 1000.0, fuel=0.8, mode="NAVIGATION"))


def do_arrive_to_mine(film, seconds, more):
    film.look()
    film.over(seconds, (0.12, lambda: film.log(arrived(GOLEM))), readings=lambda part: film.ship(
        GOLEM, speed=between(1000, 45, part * 4), fuel=0.8, mode="NAVIGATION" if part < 0.3 else "SCM"))
    film.shows("mining")


def do_scan(film, seconds, more):
    film.look(more)
    film.over(seconds, readings=steady(film, GOLEM, 18.0, fuel=0.79))


def do_take_the_job(film, seconds, more):
    film.away()
    film.look()
    film.over(seconds, (0.12, lambda: film.log(*job(*BOUNTY))), (0.42, lambda: film.look(more)), readings=steady(film, M80, 240.0, fuel=0.88))


def do_fight(film, seconds, more):
    """Two ships down, and what it costs."""
    film.look(more)
    def reads(part):
        shots = sum(part > p for p in (0.2, 0.3, 0.5, 0.62, 0.78))
        film.ship(M80, speed=between(420, 260, abs((part * 5) % 2 - 1)), fuel=between(0.88, 0.8, part), cm=(48 - 2 * shots, 12 - (part > 0.55)),
                  shields=max(0.34, 1 - 0.9 * part if part < 0.7 else 0.34 + (part - 0.7) * 1.4))
    film.over(seconds, (0.22, lambda: film.log(destroyed("DRAK_Buccaneer", 41, 0, 1))), (0.32, lambda: film.log(destroyed("DRAK_Buccaneer", 41, 1, 2))),
              (0.72, lambda: film.log(destroyed("DRAK_Cutlass_Black", 42, 0, 2))), readings=reads)


def do_missile(film, seconds, more):
    film.look(more)
    film.over(seconds, readings=lambda part: film.ship(M80, speed=between(300, 520, part * 2), fuel=0.79, cm=(38 - 2 * (part > 0.5), 11), shields=0.7,
                                                       annun={"misl": "MAJOR_FLASHING"} if part < 0.8 else {"misl": "OFF"}))


def do_hauling(film, seconds, more):
    film.away()
    film.look()
    film.over(seconds, (0.45, lambda: film.look(more)), readings=steady(film, OX, 210.0, fuel=0.77))


def do_deliver(film, seconds, more):
    """Down at the station, the first stop done."""
    film.over(seconds, (0.05, lambda: film.log(moved(0, 12, 12), inventory("CRU-L1"))),
              *[(0.12 + n * 0.08, lambda n=n: film.log(notice("Objective Update: Deliver %d/16 SCU of Quartz to CRU-L1 Ambitious Dream Station" % (n * 4), mission_of(2), DROP % 0)))
                for n in (1, 2, 3)],
              (0.46, lambda: film.log(notice("Objective Complete: Deliver 16/16 SCU of Quartz to CRU-L1 Ambitious Dream Station", mission_of(2), DROP % 0))),
              readings=lambda part: film.ship(OX, speed=0.0, fuel=0.76, gear="DEPLOYED"))


def flying(film):
    return steady(film, PISCES, 95.0, fuel=0.62)


def do_choose(film, seconds, more):
    """The little arrow, and a page picked by hand. `with`: its name in the panel."""
    film.look()
    film.click("#sw-more", 0.9, "!document.getElementById('panel').hidden")
    film.over(0.9)
    film.click('#picks .pick[data-view="%s"]' % more, 0.9, "document.getElementById('view-host').classList.contains('v--%s')" % more)
    film.shows(more)
    film.over(seconds - film.since())


def do_live(film, seconds, more):
    film.over(seconds * 0.4)
    film.click("#sw-live", 0.9, "document.getElementById('view-host').classList.contains('v--now')")
    film.over(seconds - film.since())


def do_dismiss(film, seconds, more):
    """A note comes, and its x takes it away."""
    film.away()
    film.look()
    film.log(notice("Received Blueprint: Endurance"))
    film.over(1.6)
    film.look(more)
    film.over(0.8)
    film.click("#alerts .alert button", 0.9, "!document.querySelector('#alerts .alert')")
    film.over(seconds - film.since())


def do_find(film, seconds, more):
    """Rig reference, Find, Actions, a word. `with`: the word."""
    film.look()
    film.click("#sw-rig", 0.8, "!!document.querySelector('.rig .tab[data-page=\"find\"]')")
    film.over(0.5)
    film.click('.rig .tab[data-page="find"]', 0.7, "!!document.querySelector('.rig .seg__b[data-list=\"actions\"]')")
    film.over(0.4)
    film.click('.rig .seg__b[data-list="actions"]', 0.6, "document.querySelectorAll('.rig .act__list .ar').length > 0")
    film.click(".rig .find__in", 0.5)
    film.type(more)
    film.over(0.5)
    film.look(".rig")
    film.over(seconds - film.since())


def do_settings(film, seconds, more):
    """The gear: another color, the light look, and back."""
    film.look()
    film.click("#sw-live", 0.6)
    film.click("#sw-gear", 0.6, "document.getElementById('settings').open")
    film.over(0.6)
    film.look("dialog[open]")
    film.click("#set-base", 0.7)
    film.js("document.getElementById('set-base').select()")
    film.type("0,255,120")
    film.click("#set-apply", 0.6)
    film.over(1.6)
    film.click('input[name="appearance"][value="light"] + span', 0.6)
    film.look()
    film.over(1.8)
    film.click('input[name="appearance"][value="dark"] + span', 0.6)
    film.post("/api/settings", {"key": "theme.base", "value": "0,0,255"})
    film.click("#set-x", 0.5, "!document.getElementById('settings').open")
    film.over(seconds - film.since())


def do_quiet(film, seconds, more):
    """Things go on in the log, line by line."""
    film.away()
    film.look(more)
    film.over(seconds, (0.2, lambda: film.log(notice("Entered Monitored Space"))), (0.5, lambda: film.log(*target(PISCES, "microTech", "ARC-L4"))),
              (0.8, lambda: film.log(arrived(PISCES))), readings=flying(film))


def do_readings(film, seconds, more):
    film.away()
    film.look(more)
    film.over(seconds, readings=lambda part: film.ship(PISCES, speed=between(95, 640, part * 1.4), fuel=between(0.62, 0.5, part), shields=between(0.4, 1.0, part)))

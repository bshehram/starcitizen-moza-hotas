"""Record to event: one small typed record per log marker.

Copyright (c) 2026 archelium (support@archelium.com) for the parts marked "From CSR" below,
used under the MIT License (see dashboard/THIRD_PARTY_NOTICES): several line patterns and the
notice-cleaning helper come from CSR's sc_livelog.py (commit ba6dad0). Everything else in this
file is this project's own.

Every pattern here was checked against the user's own logs [seen: the 69 logs of 2026-11 in
LIVE\\logbackups plus Game.log, read 2026-11-27]; counts are physical lines unless they say
notices. Markers absent from those logs (`granted control token`, `<Actor
Death>`) are not built on. Stage 3 adds more notices (a failed or withdrawn
contract or objective, the law group, pay): their texts are in the game's files and other tools
read them, but no log here has shown them yet, so each is marked unverified where it is defined.

Every event carries its session (the log's first line) and the byte offset of its first line:
together they are its identity. `t` is the line's own UTC time in seconds since the
epoch, never the time it was read.

What an event may hold: other players' names (a killer, a ship channel's owner) stay in events
and the live feed only; nothing here keeps the Windows user name, the PC name, the account id,
session ids or server addresses, and the parser never captures them.
"""
import hashlib
import math
import re
from dataclasses import asdict, dataclass, fields, replace
from typing import ClassVar, Optional

from . import law
from .records import UNREADABLE, RecordReader
from .words import GAP, GAP_CHARS, bare, clean_text


# --------------------------------------------------------------------------- event types

@dataclass(frozen=True, slots=True)
class Event:
    session: str
    offset: int
    t: float
    kind: ClassVar[str] = "event"

    def to_dict(self):
        d = {"kind": self.kind}
        d.update(asdict(self))
        return d

    @property
    def ident(self):
        return (self.session, self.offset)


def _event(kind):
    def wrap(cls):
        cls.kind = kind
        return dataclass(frozen=True, slots=True)(cls)
    return wrap


# Session and launch
@_event("session_start")
class SessionStart(Event):          # first line: BackupNameAttachment=" Build(n) 26 Nov 26 (15 11 12)"
    name: str                       # 'Build(13220821) 26 Nov 26 (15 11 12)': the backup file's name
    build: Optional[str]
    local: Optional[str]            # '26 Nov 26 (15 11 12)', the launch in the user's local time


@_event("game_version")
class GameVersion(Event):           # `FileVersion: 4.10.201.48085`
    version: str


@_event("joystick")
class Joystick(Event):              # `- Connected joystick0: <name>  {GUID}`, only at launch [seen]
    index: int                      # the game's 0 is the profile's js1
    name: str
    guid: Optional[str]


@_event("login")
class Login(Event):                 # 5.0 `<CLoginSession> ... handle[<handle>]`, 4.10 `<Legacy login response> ... Handle[<handle>]`
    handle: str


@_event("character")
class Character(Event):             # `<AccountLoginCharacterStatus_Character> ... geid <n> ...`
    player_id: str                  # geid = the player id on later lines; the account id is never read
    current: bool


@_event("profile_loaded")
class ProfileLoaded(Event):         # `%SAVEDATA%/Controls/Mappings/MOZA.xml loaded. Enjoy!`
    name: str


@_event("stream_announced")
class StreamAnnounced(Event):       # `   [sc.game.telemetry.v1.GameTelemetryService]: 127.0.0.1:2942 [Insecure]`
    port: int                       # in the start-up block when the stream is on [seen: 7 of 7 backups]
    late_ok: bool = False           # 5.0's `Local services server is running on ...`: taken after the start-up block too


@_event("stream_stopped")
class StreamStopped(Event):         # 5.0's `Local services server stopped` [PTU build 13461600, provisional]
    pass


@_event("front_end")
class FrontEnd(Event):              # `[CSessionManager::RequestFrontEnd] Started - RequestFrontEndReason="..."`
    reason: str                     # ProcessBootRequest at launch, OnLobbyPostGameUnload after leaving


@_event("connecting")
class Connecting(Event):            # `[CSessionManager::ConnectCmd] Connect started!` (also Arena Commander)
    pass


@_event("join_server")
class JoinServer(Event):            # `<Join PU> address[..] port[..] shard[<shard>]`; the address is not kept
    shard: Optional[str]


@_event("spawned")
class Spawned(Event):               # `[CSessionManager::OnClientSpawned] Spawned!`: menu, world, respawn
    pass


@_event("disconnected")
class Disconnected(Event):          # `<Channel Disconnected>` / `<Channel Process Disconnection>`
    cause: int
    reason: str
    process: bool                   # True for the `Process Disconnection` twin


@_event("quit")
class Quit(Event):                  # `<SystemQuit> CSystem::Quit invoked with - cause=.., reason=..`
    cause: int
    reason: str


# Travel and places
@_event("quantum_target")
class QuantumTarget(Event):         # `<Player Selected Quantum Target - Local> ... selected point <CODE>`
    vehicle_class: Optional[str]
    vehicle_id: Optional[str]
    code: str


@_event("route_start")
class RouteStart(Event):            # `<Calculate Route> ... Projected Start Location is <name> for route to destination <CODE>`
    vehicle_id: Optional[str]
    start: str                      # a display name as the game prints it, not a code
    code: str


@_event("route_fuel")
class RouteFuel(Event):             # `<Calculate Route> ... Successfully calculated route to <CODE> fuel estimate <n>`
    vehicle_id: Optional[str]
    code: str
    fuel: float


@_event("route_stops")
class RouteStops(Event):            # `<Calculate Route!> ... Adding surface location <CODE> to end of route. New final index <n>`
    vehicle_id: Optional[str]       # and `<Found Obstruction while Routing - Routing Around>` (no code: one stop more)
    code: Optional[str]
    stops: int                      # the stops before the destination (T1109)


@_event("quantum_arrived")
class QuantumArrived(Event):        # `<Quantum Drive Arrived - Arrived at Final Destination>`: can be another ship
    vehicle_class: Optional[str]
    vehicle_id: Optional[str]


@_event("inventory_location")
class InventoryLocation(Event):     # `<Update Inventory Location> ... Landing [a] -> [b]. Location [c] -> [d]`
    landing_from: str
    landing_to: str
    location_from: str
    location_to: str


@_event("location_inventory")
class LocationInventory(Event):     # `<RequestLocationInventory> ... Location[<code>]`: arrival, or storage opened
    code: str


@_event("planet_cells")
class PlanetCells(Event):           # PHYSICS INSTANCE STATS `  planet cells: <n> ... name: <body>`, n > 0
    body: str
    cells: int


@_event("terrain_loaded")
class TerrainLoaded(Event):         # `<InvalidateAllTerrainCells> Planet <body> invalidated...`: near, not at
    body: str


# Ships
@_event("planet_seen")
class PlanetSeen(Event):            # `<Planet CPU Maps Loaded> Planet '<name>' (entity <id>) ...`: at sign-in too, so
    name: str                       # it says which planet a number is, never that the user is there (T1074)
    entity: str


@_event("site_loaded")
class SiteLoaded(Event):            # `<InitializeSlotMetadata_..> Harvestable Slot Host [location_... (<name>)][<id>]`:
    site: str                       # the game loads a site of a planet's ground around the player (T1074)
    entity: Optional[str] = None    # its entity's number, which a quantum target to it is logged as (T1080)


@_event("town_zone")
class TownZone(Event):              # `... in zone cluster_... (<name>)`: somebody or something in a town of the
    town: str                       # planet's ground, near enough to be simulated here; who it is is not kept (T1074)
    entity: Optional[str] = None    # the town's entity number, where the line gives it (T1080)


@_event("entity_named")
class EntityNamed(Event):           # `... Harvestable Slot Host [<name>][<id>]`, `... into zone host id = <id> name = <name>`:
    name: str                       # a container's entity name beside its number, any name; the state keeps those that
    entity: str                     # are places (T1080). It never says the user is there.


@_event("ship_retrieved")
class ShipRetrieved(Event):         # `SetVehicleSpawningInformations - VehicleEntityId: [<id>], LandingArea: ...`
    vehicle_id: str
    hangar: Optional[str]           # 'XL Hangar'; the owner's handle in front of it is dropped


@_event("seat_left")
class SeatLeft(Event):              # `<Vehicle Control Flow> ...ClearDriver ... '<CLASS>_<id>' [<id>]`
    vehicle_class: str
    vehicle_id: str


@_event("vehicle_destroyed")
class VehicleDestroyed(Event):      # `<Vehicle Destroyed>`: any ship nearby, so match the id
    vehicle_class: str
    vehicle_id: str
    owner_id: str
    reason: str
    level_from: int
    level_to: int
    killer: str                     # a player's or NPC's name: live feed only, never a summary
    killer_id: str
    driver_id: Optional[str] = None  # 0 when nobody sits in it [seen]; kept for stage 3's tally


@_event("fatal_collision")
class FatalCollision(Event):        # `<FatalCollision> Fatal Collision occured for vehicle <CLASS>_<id> [...]`
    vehicle_class: str
    vehicle_id: str
    zone: Optional[str]
    player_pilot: bool


@_event("stowed")
class Stowed(Event):                # `[STOWING ON UNREGISTER] ... stow current vehicle [<id>]`: every hangar around
    vehicle_id: str
    landing_area: str


# Body and health
@_event("thrown_out")
class ThrownOut(Event):             # `<[ActorState] Dead> ... Actor '<name>' ... ejected from zone '<CLASS>_<id>'`
    actor: str
    vehicle_class: Optional[str]
    vehicle_id: Optional[str]


@_event("item_lost")
class ItemLost(Event):              # `... PopulateItemPortForItemRecoveryEntitlement]> Item '...'`, one per item
    item_class: str
    port: Optional[str]
    # The item's own id, the number after its class in `Item '<class>_<id> - ...'` (T194): a
    # body's id says whose body it is (BodyReceived). None when the name has no such number.
    item_id: Optional[str] = None


@_event("body_received")
class BodyReceived(Event):          # `<AttachmentReceived> Player[<name>] Attachment[<item>, <class>, <id>] ... Port[Body_ItemPort]`
    # The game gives the player a body item at every spawn: the menu's (three ids of the
    # 2000000xxxxx kind, the same in every log, by the order of the menu visit) and the world's,
    # which carries the same id at every spawn and respawn and in every log [seen 2026-12-02: 96
    # body lines in 39 logs, all for the login handle; the 52 in the menu 3 ids, 38 first visits,
    # 13 second, 1 third; the 44 in the world all one id; 44 of 44 world spawns had one within
    # 120 s]. Of the player's other attachments only the hand's are read (ItemDrawn below).
    player: str                     # the user's handle: checked by the state, never shown
    item_id: str


# The item in the player's right hand (T787, plan T781 §4.6, stage K3): what the state's `held` is
# made from. Drawing an item writes it on the hand's port, and stowing it writes the same id on
# another port (`wep_stocked_2` / `_3` for the MaxLift, `utility_attach_1` / `_2` for the multi-tool,
# `wep_sidearm`, a pocket) [seen 2026-12-14, all 101 logs: 164 tool draws, 160 ended by a stow line of
# the same id, 3 by another item's draw, 1 open at the log's end]; a multi-tool's head follows the
# tool on `module_attach` in the same instant (0 to 1 ms later in 35 of 35 draws) [seen]. The id
# pairs a stow with its draw and never leaves the state: no `to_dict()`, file, message or log line
# carries it. Magazine, optics and canister lines that come with a draw are not read.
@_event("item_drawn")
class ItemDrawn(Event):             # `<AttachmentReceived> Player[<name>] Attachment[<item>, <class>, <id>] ... Port[weapon_attach_hand_right]`
    player: str                     # checked by the state (another player's line changes nothing), never shown
    item_class: str
    item_id: str                    # only to pair the stow: never shown, saved or sent


@_event("item_head")
class ItemHead(Event):              # the same line with `Port[module_attach]`: a multi-tool's head (its class)
    player: str
    item_class: str


@_event("item_stowed")
class ItemStowed(Event):            # the same line on any other port, for the item last drawn: used only to clear
    player: str
    item_id: str


# Missions
@_event("mission_ended")
class MissionEnded(Event):          # `<EndMission> ... MissionId[..] ... CompletionType[..] Reason[..]`
    mission_id: str
    completion: str
    reason: Optional[str]
    # Nothing else of the line is kept: it also prints the user's handle and player id
    # (`Player[..] PlayerId[..]`), which no event, sample or test holds.


# Stage FW4: the two push lines of the game's mission service [seen: 4.10.3 logs,
# 2026-12-05]. Only the fields below are read.
@_event("objective_upserted")
class ObjectiveUpserted(Event):     # `<ObjectiveUpserted> ... mission_id <id> - objective_id <id> - state <WORD> - created <0 or 1> - flags=A|B|`
    mission_id: str
    objective_id: str
    state: str                      # as printed: MISSION_OBJECTIVE_STATE_INPROGRESS, ..._COMPLETED [seen]
    flags: tuple = ()               # the words of `flags=`, at most 8, each at most 40 characters
    created: Optional[bool] = None  # T1138: is it new with this line (`created 1`)? None where the line does not say


@_event("mission_ended_push")
class MissionEndedPush(Event):      # `<MissionEnded> ... mission_id <id> - mission_state <WORD>`
    mission_id: str
    state: str                      # as printed: MISSION_STATE_COMPLETED [seen]


# The same service's line for a player who is no longer in a mission: a job dropped (its <EndMission> line follows at
# once) or left behind with the server (nothing follows) [seen: 16 and 7 of 23 lines, Nov 29 to Dec 31, 2026].
@_event("mission_left")
class MissionLeft(Event):           # `<PlayerLeft> ... mission_id <id> - player_id <n>`
    mission_id: str
    player_id: str                  # who left: compared with the user's own (as VehicleDestroyed's killer_id), never output


@_event("mission_marker")
class MissionMarker(Event):         # `<CLocalMissionPhaseMarker::CreateMarker> ... missionId [..], generator name [..], contract [..]`
    mission_id: str
    giver: str
    contract: str
    objective_id: Optional[str] = None   # plan T1108 / T1119, `... objectiveId [..], markerEntityId [..], zoneHostId [..],
    zone: Optional[str] = None           # position [x: .., y: .., z: ..]`: where it stands on the map, in meters, in the frame
    pos: Optional[tuple] = None          # of the zone of that number: a planet's own, or a town's when the user is near


# Shops and trade
@_event("shop_buy")
class ShopBuy(Event):               # `SendShopBuyRequest ... shopName[..] client_price[..] itemName[..] quantity[..]`
    shop: str
    item: str
    price: float
    quantity: Optional[int]


@_event("shop_sell")
class ShopSell(Event):
    shop: str
    item: str
    price: float
    quantity: Optional[int]


@_event("shop_result")
class ShopResult(Event):            # `RmShopFlowResponse ... result[Success] type[Buying]`
    shop: Optional[str]
    result: str
    trade: Optional[str]            # 'Buying', 'Selling', or None on the short form


@_event("commodity_sell")
class CommoditySell(Event):         # `SendCommoditySellRequest ... amount[..] resourceGUID[..] quantity[..]`
    shop: str
    resource_id: str
    amount: float
    quantity: str                   # as logged: a bare number (unit not stated)
    box: Optional[str]
    # Plan T964 H-E4 (stage SW2a): `autoLoading[1]` true, `[0]` false, else None; `transactionMode`'s
    # text (at most MAX_MODE characters, None when absent); the total of the line's box pairs
    # (size x count, None with none). Last, with defaults, so every older reader is unchanged.
    auto_loading: Optional[bool] = None
    mode: Optional[str] = None
    boxes_scu: Optional[float] = None


@_event("commodity_buy")
class CommodityBuy(Event):          # `SendCommodityBuyRequest ... price[..] resourceGUID[..] quantity[3200.000000 cSCU]`
    shop: str
    resource_id: str
    price: float
    quantity: str                   # as logged, with its unit
    auto_loading: Optional[bool] = None     # plan T964 H-E4, as on CommoditySell
    boxes_scu: Optional[float] = None


# Plan T964 H-E1 to H-E3 (stage SW2a): the commodity kiosk's own lines [seen: the user's logs to
# 2026-12-17]. None keeps the line's playerId, shopId or kioskId.
@_event("kiosk_ship")
class KioskShip(Event):             # `<...CommodityUIProvider::LoadSelectedShipBindings> Sending VehicleCargoDataRequest for vehicleEntityId[<id>]`
    vehicle_id: str                 # the ship the kiosk loads into: a vehicle entity id, digits, as the state's ids


@_event("kiosk_item")
class KioskItem(Event):             # `<...::AddPlayerCommodityItem> AddingCommodityBox - ... shopName[..] commodityName[] Cargo Box Data:  [boxSize[2] | unitAmount[31]]`
    shop: Optional[str]
    name: Optional[str]             # commodityName: empty on every line seen, so None
    boxes: tuple                    # ((size, count), ...) in the line's order, at most KIOSK_MAX_PAIRS


@_event("kiosk_location")
class KioskLocation(Event):         # `<...::ClSetSelectedPlayerLocationInfo> Selecting location with item(s) for LocationId[<id>]`
    location_id: str                # the ship's id after a ship line; also `0` [seen]


@_event("refinery_sell")
class RefinerySell(Event):          # `OnRefineryRequest ... shopName[SCShop_RefineryAdmin_ORE]`: no amount logged
    shop: str


@_event("refinery_result")
class RefineryResult(Event):        # `RmToken_RefineryTransactionResponse> Commodity Refinery Response Error - ... result[..] type[Selling]`
    result: str                     # 'InvalidQuantityError' [seen 2026-12-03]; a request that went through logged no answer
    trade: Optional[str]            # 'Selling' [seen]; no shop is named, so the state ties it to the newest request


@_event("rental")
class Rental(Event):                # `SendRentalRequest ... client_price[..] itemName[..]`
    shop: str
    item: str
    price: float


@_event("shop_offer")
class ShopOffer(Event):             # `LoadShopInventoryData ... AddingCommodityBox ... commodityName[..]`
    shop: str
    commodity: str


@_event("fabricator_opened")
class FabricatorOpened(Event):      # `<ReuseChannel> ... blueprint_library.v1.BlueprintLibraryService`
    pass


@_event("storage_count")
class StorageCount(Event):          # `Freight Inventory Grid InventoryDataRequest Successful for ... Item Count:[n]`
    location_id: str
    count: int


@_event("gadget_placed")
class GadgetPlaced(Event):          # `<[ActorState] Place> ... placed 'Mining_Gadget_<name>_<id>' on entity 'MineableRock_...'`
    gadget: str
    rock: Optional[str]             # None when placed loosely in the environment


@_event("screenshot")
class Screenshot(Event):            # `ScreenShot: ScreenShots/<name>.jpg`
    name: str


# HUD notices (`<SHUDEvent_OnNotification> Added notification "<text>" [<n>]`); only that first
# form is read, so a notice logged three times counts once.
@_event("notice")
class Notice(Event):                # any notice without a kind of its own
    text: str
    hint: bool                      # a tutorial tip ("Topic: a long sentence")
    names: tuple = ()               # words that may be a player's name (a crime notice not read)
    withheld: str = ""              # the family, when `text` is its neutral wording (FAMILIES)


@_event("contract_accepted")
class ContractAccepted(Event):
    title: str
    mission_id: Optional[str]


@_event("contract_complete")
class ContractComplete(Event):
    title: str
    mission_id: Optional[str]


@_event("objective_new")
class ObjectiveNew(Event):
    text: str
    mission_id: Optional[str]
    objective_id: Optional[str]


@_event("objective_complete")
class ObjectiveComplete(Event):
    text: str
    mission_id: Optional[str]
    objective_id: Optional[str]


# Stage 3. None of these is in the project's record of the user's logs:
# each text is in the game's global.ini [game] and read by other tools [ref], so every line shape
# is unverified until a session logs it.
@_event("contract_failed")
class ContractFailed(Event):        # "Contract Failed: <title>" (mobiGlas_ui_MissionEvent_Fail)
    title: str
    mission_id: Optional[str]


@_event("contract_withdrawn")
class ContractWithdrawn(Event):     # "Contract Withdrawn:  <title>" (..._MissionEvent_Deactivate)
    title: str
    mission_id: Optional[str]


@_event("objective_failed")
class ObjectiveFailed(Event):       # "Objective Failed: <text>": not the contract's end [ref]
    text: str
    mission_id: Optional[str]
    objective_id: Optional[str]


@_event("objective_withdrawn")
class ObjectiveWithdrawn(Event):    # "Objective Withdrawn: <text>"
    text: str
    mission_id: Optional[str]
    objective_id: Optional[str]


@_event("reward")
class Reward(Event):                # "Awarded 50250 aUEC" (text_UEC_reward_text): legacy contracts only [ref]
    amount: float
    mission_id: Optional[str]


@_event("crimestat")
class CrimeStat(Event):             # "CrimeStat Rating Increased" (text_hostility_Wanted)
    up: bool


@_event("crime")
class CrimeCommitted(Event):        # "Crime Committed: Assault\nagainst <victim>" (hud_law_CrimeCommitted)
    crime: str
    victim: Optional[str]           # anyone, a player too: the state keeps no text with it (law.py)


@_event("crime_against_you")
class CrimeAgainstYou(Event):       # "[Party member ]<name> committed Assault against you" (hud_law_charge_player_crime)
    attacker: str                   # another player's name: the state keeps no text with it
    crime: str


@_event("fined")
class Fined(Event):                 # "Fined 1500 UEC" (hud_law_FinePaid)
    amount: float


@_event("impounded")
class Impounded(Event):             # "Vehicle Impounded: <ship>" (hud_law_ImpoundingNotification)
    vehicle: str


@_event("monitored_down")
class MonitoredDown(Event):         # "Monitored Space Down" / "Monitored Space Restored"
    down: bool


@_event("hangar_queue")
class HangarQueue(Event):           # "Joined hangar queue.\nYour place: 2. Max. estimated wait: 200.000000 s."
    place: Optional[int]
    wait_s: Optional[float]


@_event("hangar_ready")
class HangarReady(Event):           # "Hangar Request Completed"
    pass


@_event("refinery_done")
class RefineryDone(Event):          # "A Refinery Work Order has been Completed at <station>" / "<n> ... Orders have been"
    count: int
    station: str


@_event("blueprint")
class BlueprintReceived(Event):     # "Received Blueprint: <name>"
    name: str


@_event("quantum_obstructed")
class QuantumObstructed(Event):     # "Quantum Travel: Your destination is obstructed ..."
    pass


@_event("jurisdiction")
class Jurisdiction(Event):          # "Entered <name> Jurisdiction"
    name: str


@_event("armistice")
class Armistice(Event):             # "Entering Armistice Zone ..." / "Leaving Armistice Zone ..."
    inside: bool


@_event("monitored")
class MonitoredSpace(Event):        # "Entered Monitored Space" / "Exited Monitored Space"
    inside: bool


@_event("channel_joined")
class ChannelJoined(Event):         # "You have joined channel '<Ship name> : <owner>'."
    name: str
    owner: str                      # the user's handle, or another player's: live feed only


@_event("channel_left")
class ChannelLeft(Event):           # "You have left the channel '<Ship name> : <owner>'."
    name: str
    owner: str


@_event("cargo_deck")
class CargoDeck(Event):             # stage FW4: the cargo deck's notices [game: cargo_notify_*, not seen]
    what: str                       # "transfer_complete", "obstruction" or "repossessed"


@_event("hostile_territory")
class HostileTerritory(Event):      # "Entering Hostile Territory - Caution Advised" / "Leaving Hostile Territory" [game, not seen]
    entered: bool


@_event("incapacitated")
class Incapacitated(Event):         # "Incapacitated: While incapacitated, ..."
    pass


@_event("emergency")
class EmergencyServices(Event):     # "Standby, Local Emergency Services Are En Route"
    pass


@_event("injury")
class Injury(Event):                # "Severe Injury Detected - Torso - Tier 1 Treatment Required"
    severity: str
    part: str
    tier: int


@_event("regen_set")
class RegenSet(Event):              # "Regeneration - Location: ..."
    pass


@_event("medical_bed")
class MedicalBed(Event):            # "Medical Bed: The bed has restored ..."; repeats every 120 s [seen: 34 gaps]
    pass


@_event("unreadable")
class Unreadable(Event):            # a line of interest that could not be read; it is skipped
    what: str                       # why, briefly: the exception's name and the line's key
    # `t` is the time of the last readable record before it (the line's own may be the problem)


EVENT_TYPES = {cls.kind: cls for cls in [
    SessionStart, GameVersion, Joystick, Login, Character, ProfileLoaded, FrontEnd, Connecting,
    StreamAnnounced, StreamStopped, JoinServer, Spawned, Disconnected, Quit, QuantumTarget, RouteStart, RouteFuel,
    RouteStops, QuantumArrived,
    InventoryLocation, LocationInventory, PlanetCells, TerrainLoaded, PlanetSeen, SiteLoaded, TownZone, EntityNamed, ShipRetrieved, SeatLeft,
    VehicleDestroyed, FatalCollision, Stowed, ThrownOut, ItemLost, BodyReceived, ItemDrawn, ItemHead,
    ItemStowed, MissionEnded,
    ObjectiveUpserted, MissionEndedPush, MissionLeft, CargoDeck, HostileTerritory, MissionMarker,
    ShopBuy, ShopSell, ShopResult, CommoditySell, CommodityBuy, RefinerySell, RefineryResult, Rental, ShopOffer,
    KioskShip, KioskItem, KioskLocation,
    FabricatorOpened, StorageCount, GadgetPlaced, Screenshot, Notice, ContractAccepted,
    ContractComplete, ObjectiveNew, ObjectiveComplete, ContractFailed, ContractWithdrawn,
    ObjectiveFailed, ObjectiveWithdrawn, Reward, CrimeStat, CrimeCommitted, CrimeAgainstYou, Fined,
    Impounded, MonitoredDown, HangarQueue, HangarReady, RefineryDone,
    BlueprintReceived, QuantumObstructed, Jurisdiction, Armistice, MonitoredSpace, ChannelJoined,
    ChannelLeft, Incapacitated, EmergencyServices, Injury, RegenSet, MedicalBed, Unreadable]}


def _tuples(v):
    """A JSON list as a tuple, a list inside it too (KioskItem.boxes: pairs); anything else as it is."""
    return tuple(_tuples(x) for x in v) if isinstance(v, list) else v


def event_from_dict(d):
    """The inverse of Event.to_dict (for replays and tests). A field added later with a default
    (VehicleDestroyed.driver_id, the commodity lines' plan T964 fields) may be missing from an older dict."""
    cls = EVENT_TYPES[d["kind"]]
    return cls(**{f.name: _tuples(d[f.name]) for f in fields(cls) if f.name in d})


# --------------------------------------------------------------------------- session identity

# Bounded runs of space, on at most 200 characters (session_id slices): a 60 KB first line of
# spaces made the unbounded form backtrack for minutes (stage 3 review).
SESSION_RE = re.compile(r'^"\s{0,10}(Build\((\d{1,12})\)\s{1,10}([^"]{0,100}?))\s{0,10}"')


def session_id(first_line):
    """A session's id from its log's first line (str or bytes): the backup name the game gives it,
    e.g. 'Build(13220821) 26 Nov 26 (15 11 12)', the same as the backup file's name without
    'Game ' and '.log'. Any other first line gets a short hash of itself."""
    if isinstance(first_line, bytes):
        first_line = first_line.decode("utf-8", "replace")
    i = first_line.find("BackupNameAttachment=")
    if i >= 0:
        m = SESSION_RE.match(first_line[i + len("BackupNameAttachment="):][:200])
        if m:
            return m.group(1)
    return "log-" + hashlib.sha1(first_line.encode("utf-8", "replace")).hexdigest()[:12]


# --------------------------------------------------------------------------- notice text

# From CSR sc_livelog.py lines 16 and 45 (NOTIF_RE, NOTIF_ML_RE): the notice text and its id.
# Changed: anchored at the start of the record's text.
NOTICE_RE = re.compile(r'^Added notification "(.*?)" \[(\d+)\]', re.S)
NOTICE_OPEN_RE = re.compile(r'^Added notification "(.*)', re.S)
# From CSR sc_livelog.py line 36 (NOTIF_MISSION_RE). Changed: upper-case hex accepted too.
NOTICE_MISSION_RE = re.compile(r"MissionId: \[([0-9a-fA-F-]{1,40})\], ObjectiveId: \[([^\]]{0,200})\]")
# From CSR sc_livelog.py lines 84-90 (`clean`): the markup a community language pack adds.
# Changed: the patterns joined into one, and the rank markup bounded (40 characters,
# no "[" inside): unbounded, a notice of 60 KB of "[" took 43 s (stage 3 review).
MARKUP_RE = re.compile(r"</?EM\d>|\[BP\]\*?|\[[^\]\[]{0,40}\bRep\]\*?")


def notice_text(raw):
    """A notice as the player read it: markup removed, line breaks and runs of spaces made one
    space, and the trailing ': ' the game adds to every notice taken off.
    From CSR sc_livelog.py lines 84-90 (`clean`), the same steps in the same order."""
    t = MARKUP_RE.sub("", raw).replace("\xa0", " ")
    t = re.sub(r"\s+", " ", t).strip()
    return t.rstrip(":").strip()


def real_mission(mid):
    """Notices outside a mission carry an all-zero MissionId [seen].
    From CSR sc_livelog.py lines 117-119 (`real_mid`). Changed: returns the id or None."""
    return mid if mid and mid.strip("0-") else None


# --------------------------------------------------------------------------- handlers

# Every pattern below is bounded (stage 3 review: "no line may stall the reader"). A record's text
# is cut to MAX_TEXT before any of them runs; on top of that, no lazy run, class repeat or
# optional group may scan the whole text again from each of many starting points, so each one
# costs about the length of the text, whatever it holds. A number is left unbounded where it
# cannot backtrack (`\d+` then a fixed character), so an absurd one still reaches _num() and
# makes its line unreadable instead of silently dropping it. A real line was never longer than
# 1,181 bytes [seen: 69 logs of 2026-11].
VEHICLE_RE = re.compile(r"\| ([A-Za-z0-9_]{1,120}?)_(\d{1,20})\[(\d{1,20})\]\|")
# From CSR sc_livelog.py line 51 (QT_SEL_RE). Changed: without its first word, and bounded.
QT_SELECT_RE = re.compile(r"selected point (\S{1,200}) as their destination")
ROUTE_START_RE = re.compile(r"Projected Start Location is (.{1,200}?) for route to destination (\S{1,200})")
# From CSR sc_livelog.py line 52 (QT_ROUTE_RE). Changed: bounded.
ROUTE_FUEL_RE = re.compile(r"Successfully calculated route to (\S{1,200}) fuel estimate ([\d.]+)")
ROUTE_STOPS_RE = re.compile(r"Adding surface location (\S{1,200}) to end of route\. New final index (\d{1,3})")
# From CSR sc_livelog.py line 33 (LOGIN_RE). Changed: the login words in front. The second is 5.0's line (T1083): every
# 5.0 log has it and none the first [seen, Dec 18 and 19, 2026, five logs]. With neither read, no other player's name
# is known to be another's, and the state hides none.
LOGIN_RE = re.compile(r"(?:User Login Success - Handle|\[CompleteAuthentication\] \{success\} Fully authenticated : handle)"
                      r"\[([^\]]{1,100})\]")
CHARACTER_RE = re.compile(r"\bgeid (\d{1,20})\b.{0,300}?\bstate (\w{1,40})")
FRONT_RE = re.compile(r'^Started - RequestFrontEndReason="([^"]*)"')
SHARD_RE = re.compile(r"\bshard\[([^\]]{0,200})\]")
DISCONNECT_RE = re.compile(r'^cause=(\d+) reason="([^"]*)"')
QUIT_RE = re.compile(r"cause=(\d+), reason=([^,]*)")
JOYSTICK_RE = re.compile(r"^(\d+):\s*(.*)$", re.S)
JOYSTICK_GUID_RE = re.compile(r"\{([0-9A-Fa-f-]{1,64})\}$")
INV_LOC_RE = re.compile(r"Landing \[(\d+)\] -> \[(\d+)\]\. Location \[(\d+)\] -> \[(\d+)\]")
# From CSR sc_livelog.py line 29 (PLACE_RE). Changed: the player part left out, bounded.
LOC_INV_RE = re.compile(r"requested inventory for Location\[([^\]]{1,200})\]")
SPAWN_INFO_RE = re.compile(r"VehicleEntityId: \[(\d+)\](?:, LandingArea: (.*))?", re.S)
SEAT_RE = re.compile(r"ClearDriver: .{0,300}?releasing control token for '([A-Za-z0-9_]{1,120}?)_(\d{1,20})' \[(\d{1,20})\]")
# From CSR sc_livelog.py lines 20-23 (VKILL_RE). Changed: the tag left out, `[^']` for the name,
# the driver's id captured (stage 3), and bounded.
DESTROYED_RE = re.compile(
    r"Vehicle '[^']{0,200}' \[(\d{1,20})\] class '([^']{1,200})' \(owner player \[(\d{1,20})\], driver \[(\d{1,20})\]\) "
    r"destroyed: reason \[(\w{1,40})\] level \[(\d+)\] -> \[(\d+)\].{0,300}?killer '([^']{0,200})' \[(\d{1,20})\]")
FATAL_RE = re.compile(r"for vehicle ([A-Za-z0-9_]{1,120}?)_(\d{1,20}) \[[^\]]{0,300}?Zone: ([^,\]]{0,200}), PlayerPilot: (\d)")
STOW_RE = re.compile(r"\[STOWING ON UNREGISTER\] (.{0,300}?) \[\d{1,20}\] - Attempting to stow current vehicle \[(\d{1,20})\]")
THROWN_RE = re.compile(r"Actor '([^']{0,200})' \[\d{1,20}\] ejected from zone '([A-Za-z0-9_]{1,120}?)_(\d{1,20})' \[(\d{1,20})\]")
ITEM_LOST_RE = re.compile(r"Item '[^']{0,300}? - Class\(([^)]{0,200})\).{0,300}?Port Name '([^']{0,200})'")
# The item's id: the digits that end its name, before " - Class(" (T194). A name has no space or
# quote in it [seen: all 130 item lines of 2026-11-27 to 2026-12-02], so the run stops at the first.
ITEM_ID_RE = re.compile(r"Item '[^' ]{0,300}?_(\d{1,20}) - Class\(")
BODY_RE = re.compile(r"Player\[([^\]]{1,200})\] Attachment\[[^\]]{0,300}?, (\d{1,20})\] Status\[[^\]]{0,50}\] Port\[Body_ItemPort\]")
# Every other attachment line (T787): the player, the item's class and id, the port. Bounded like
# BODY_RE; a class or a port of other characters, or a line of another shape, makes no event.
ATTACH_RE = re.compile(r"Player\[([^\]]{1,200})\] Attachment\[[^\]\[,]{1,300}, ([A-Za-z0-9_]{1,120}), (\d{1,20})\] "
                       r"Status\[[^\]]{0,50}\] Port\[([A-Za-z0-9_]{1,120})\]")
HAND_PORT = "weapon_attach_hand_right"
HEAD_PORT = "module_attach"
HAND_KINDS = ("item_drawn", "item_head", "item_stowed")
MAX_HAND_PLAYERS = 8      # players whose last drawn item the parser remembers (one player in every log [seen]);
                          # the session's first player is never the one dropped (EventParser._hand, T799)
MAX_ATTACH = 1000         # a longer attachment line (not the body's) is refused whole: the longest real one
                          # is 313 characters [seen 2026-12-14: 12,615 attachment lines in 101 logs]
# From CSR sc_livelog.py line 35 (MISSION_RE). Changed: the reason captured too, and bounded.
END_MISSION_RE = re.compile(r"MissionId\[([^\]]{1,100})\].{0,300}?CompletionType\[([^\]]{1,50})\](?: Reason\[([^\]]{0,200})\])?")
MARKER_RE = re.compile(r"missionId \[([^\]]{1,100})\], generator name \[([^\]]*)\], contract \[([^\]]*)\]")
MARKER_AT_RE = re.compile(r"objectiveId \[([^\]]{1,100})\][^\[\]]{0,40}\[\d{1,20}\], zoneHostId \[(\d{1,20})\], position \[x: (%s), y: (%s), z: (%s)\]"
                          % ((r"-?\d{1,12}(?:\.\d{1,12})?",) * 3))
# Shop and commodity lines: each field found on its own (one linear search each), not one
# pattern with several lazy runs between them, which a line with many "shopName[" and no
# "itemName[" made scan the text again from every one of them.
FIELD_RES = {name: re.compile(r"\b%s\[([^\]]*)\]" % name) for name in
             ("shopName", "client_price", "itemName", "quantity", "amount", "price", "resourceGUID",
              "result", "type", "commodityName", "autoLoading", "transactionMode")}
BOX_RE = re.compile(r"boxSize\[([\d.]{1,30})\] \| unitAmount\[(\d{1,10})\]")
# Plan T964 H-E1 / H-E3: anchored at the text's start (the tag is cut off), an id of 1 to 20 digits.
# The same tags' other lines ("... Getting location manager ...", the `[Error]` "entityId[..] was not
# found in location data") match neither, so they make no event.
KIOSK_SHIP_RE = re.compile(r"Sending VehicleCargoDataRequest for vehicleEntityId\[(\d{1,20})\]")
KIOSK_LOCATION_RE = re.compile(r"Selecting location with item\(s\) for LocationId\[(\d{1,20})\]")
KIOSK_MAX_PAIRS = 8       # box pairs kept on a kiosk_item event (the most on a real line: 3 [seen])
MAX_MODE = 40             # a sell line's transactionMode text ("ResourceContainer", "Entities" [seen])
STORAGE_RE = re.compile(r"InventoryDataRequest Successful for .{0,300}?Inventory\[\d{1,20}:Location:(\d{1,20})\].{0,300}?Item Count:\[(\d+)\]")
GADGET_RE = re.compile(r"placed '(Mining_Gadget_[A-Za-z0-9_]{1,120}?)_\d{1,20}' \[\d{1,20}\] (?:on entity '([A-Za-z0-9_]{1,120}?)_\d{1,20}'|loosely)")
CELLS_RE = re.compile(r"^\s*(\d+) .{0,300}?name: (\S{1,200})")
TERRAIN_RE = re.compile(r"Planet (\S{1,200}) invalidated")
# T1074: a planet laid out in one file (Nyx I). Its sites' names hold spaces and end in a name in brackets.
PLANET_RE = re.compile(r"Planet '([A-Za-z0-9_]{1,100})' \(entity (\d{1,20})\)")
SITE_RE = re.compile(r"Harvestable Slot Host \[((?:location|cluster|sector)_[^\[\]]{1,200})\]\[(\d{1,20})?")
ZONE_RE = re.compile(r"\bzone (?:host id = (\d{1,20}) name = )?(cluster_[a-z0-9_ ]{1,120}\([^()\[\]]{1,100}\))")
HOST_RE = re.compile(r"Harvestable Slot Host \[([A-Za-z0-9_.\-]{1,200})\]\[(\d{1,20})\]")
ZONE_HOST_RE = re.compile(r"\bzone host id = (\d{1,20}) name = "
                          r"([A-Za-z0-9_.\-]{1,200}(?: \([^()\[\]]{1,100}\)(?:-\d{1,6})?)?)")
OWNER_RE = re.compile(r"^.*?'s\s+(\S.*)$", re.S)     # "<owner>'s XL Hangar": the owner is dropped
TEAM_GROUPS_RE = re.compile(r"(?:\[[^\[\]]*\])+")
MAX_TEXT = 2048           # a record's text, before any pattern (the longest real line: 1,181 bytes)
MAX_FIELD = 200           # a marker's generator and contract names: real ones are under 80


def strip_team_tail(text):
    """`text` without the team tags it ends with ("XL Hangar [Team_GameServices][ASOP]" -> "XL
    Hangar"). Linear: one search from the last "[Team_" (a pattern anchored at the end with a
    repeated group backtracked over every group from every start)."""
    s = text.rstrip()
    i = s.rfind("[Team_")
    if i >= 0 and TEAM_GROUPS_RE.fullmatch(s, i):
        return s[:i].rstrip()
    return s


def _field(name, text):
    m = FIELD_RES[name].search(text)
    return m.group(1) if m else None


MAX_DIGITS = 30     # longer than any number in the user's logs [seen: the longest are 13-digit ids]


def _num(text):
    """A float from the log, or ValueError, which makes the line unreadable: never inf or nan,
    and never from an absurdly long string (400 digits would become inf)."""
    if text is None:
        return None
    if len(text) > MAX_DIGITS:
        raise ValueError("number too long")
    x = float(text)
    if not math.isfinite(x):
        raise ValueError("number not finite")
    return x


def _int(text):
    """An int from the log, or ValueError for an absurdly long string."""
    if text is None:
        return None
    if len(text) > MAX_DIGITS:
        raise ValueError("number too long")
    return int(text)


def _vehicle(text):
    m = VEHICLE_RE.search(text)
    return (m.group(1), m.group(3)) if m else (None, None)


def _h_session(rec, base):
    name = session_id("BackupNameAttachment=" + rec.text)
    m = SESSION_RE.match(rec.text[:200])
    return SessionStart(name, base[1], base[2], name, m.group(2) if m else None,
                        m.group(3) if m else None)


def _h_version(rec, base):
    return GameVersion(*base, rec.text.strip())


def _h_joystick(rec, base):
    # The name and its {GUID} split by hand: the one-pattern form (a lazy name, optional spaces,
    # an optional GUID, spaces, end) backtracked over every run of spaces (stage 3 review).
    m = JOYSTICK_RE.match(rec.text)
    if m:
        rest = m.group(2).strip()
        g = JOYSTICK_GUID_RE.search(rest)
        guid = g.group(1) if g else None
        name = rest[:g.start()].rstrip() if g else rest
        return Joystick(*base, _int(m.group(1)), name, guid)


def _h_login(rec, base):
    m = LOGIN_RE.search(rec.text)
    if m:
        return Login(*base, m.group(1))


def _h_character(rec, base):
    m = CHARACTER_RE.search(rec.text)
    if m:
        return Character(*base, m.group(1), m.group(2) == "STATE_CURRENT")


def _h_profile(rec, base):
    m = re.match(r"^(.+?) loaded\b", rec.text)
    if m:
        return ProfileLoaded(*base, m.group(1))


# The game's announcement of its telemetry stream [seen 2026-11-28 in all seven backups where the
# stream was on, 4 to 8 s after the start]: a level-less line, the time prefix and its space, three
# more spaces, the service's bracketed name and a colon, then the address and a bracketed word:
#     <2026-11-28T17:27:00.123Z>    [sc.game.telemetry.v1.GameTelemetryService]: 127.0.0.1:2942 [Insecure]
# The prefix key below is the start, up to the colon and its space; the record layer strips any
# further spaces. What is left must be the whole of a loopback or all-interfaces address and a
# port, then at most one bracketed word. Anything else (another host, text after the word, two
# words) is no event. The state takes it only before the first spawn (state.py).
STREAM_PREFIX = "   [sc.game.telemetry.v1.GameTelemetryService]: "
STREAM_RE = re.compile(r"(?:127\.0\.0\.1|localhost|0\.0\.0\.0):([0-9]{1,5})(?: \[[A-Za-z]{1,32}\])?",
                       re.ASCII)


def _h_stream(rec, base):
    m = STREAM_RE.fullmatch(rec.text)
    if m:
        port = int(m.group(1))
        if 0 < port < 65536:
            return StreamAnnounced(*base, port)


# 5.0's own lines about the server that carries the stream [PTU build 13461600, provisional: the
# program's strings "Local services server is running on $$", "Local services server listens on $$:
# other computers on the network can read telemetry and trigger game actions" and "Local services
# server stopped"]. Their tag and prefix are not known before LIVE, so the key is the phrase itself,
# wherever the line holds it: `LocalLinesReader` below hands a line that holds it to the record layer
# as a level-less line that starts with LOCAL_PREFIX (one bytes search per batch of lines, and per
# line only in a batch that holds it). What follows the phrase must be "is running on " or
# "listens on " and then the address: 127.0.0.1, localhost, 0.0.0.0, [::] or [::1] and a port, or a
# bare port, 1024 to 65535; after it nothing, a colon and any words, or bracketed words (team tags,
# as 4.10's line had one). Anything else (another host, words before the address, a port out of
# range) is no event. Such an announcement is taken after the start-up block too (5.0 can start the
# server from the game's options mid-session: state.py); "stopped" forgets it.
LOCAL_PREFIX = "Local services server "
LOCAL_RE = re.compile(r"(?:is running|listens) on (?:(?:127\.0\.0\.1|localhost|0\.0\.0\.0|\[::1?\]):)?"
                      r"([0-9]{1,5})(?::(?: [^\n]*)?| \[[^\[\]\n]{1,64}\](?:\[[^\[\]\n]{1,64}\])*)?", re.ASCII)
LOCAL_STOPPED_RE = re.compile(r"stopped(?:[^A-Za-z0-9_\n][^\n]*)?", re.ASCII)
LOCAL_PORTS = (1024, 65535)            # "1024 to 65535" [PTU build 13461600, provisional]


def _h_local(rec, base):
    m = LOCAL_RE.fullmatch(rec.text)
    if m:
        port = int(m.group(1))
        if LOCAL_PORTS[0] <= port <= LOCAL_PORTS[1]:
            return StreamAnnounced(*base, port, True)
        return None
    if LOCAL_STOPPED_RE.fullmatch(rec.text):
        return StreamStopped(*base)


def _h_front(rec, base):
    m = FRONT_RE.match(rec.text)
    if m:
        return FrontEnd(*base, m.group(1))


def _h_connect(rec, base):
    if rec.text.startswith("Connect started"):
        return Connecting(*base)


def _h_spawned(rec, base):
    if rec.text.startswith("Spawned"):
        return Spawned(*base)


def _h_join(rec, base):
    m = SHARD_RE.search(rec.text)
    return JoinServer(*base, m.group(1) if m else None)


def _disconnect(process):
    def handler(rec, base):
        m = DISCONNECT_RE.match(rec.text)
        if m:
            return Disconnected(*base, _int(m.group(1)), m.group(2), process)
    return handler


def _h_quit(rec, base):
    m = QUIT_RE.search(rec.text)
    if m:
        return Quit(*base, _int(m.group(1)), m.group(2).strip())
    return Quit(*base, 0, "")


def _h_qt_target(rec, base):
    m = QT_SELECT_RE.search(rec.text)
    if m:
        return QuantumTarget(*base, *_vehicle(rec.text), m.group(1))


def _h_route(rec, base):
    m = ROUTE_FUEL_RE.search(rec.text)
    if m:
        return RouteFuel(*base, _vehicle(rec.text)[1], m.group(1), _num(m.group(2)))
    m = ROUTE_START_RE.search(rec.text)
    if m:
        return RouteStart(*base, _vehicle(rec.text)[1], m.group(1), m.group(2))


def _h_route_stops(rec, base):
    m = ROUTE_STOPS_RE.search(rec.text)
    if m:
        return RouteStops(*base, _vehicle(rec.text)[1], m.group(1), int(m.group(2)))


def _h_route_around(rec, base):
    return RouteStops(*base, _vehicle(rec.text)[1], None, 1)


def _h_arrived(rec, base):
    return QuantumArrived(*base, *_vehicle(rec.text))


def _h_inv_location(rec, base):
    m = INV_LOC_RE.search(rec.text)
    if m:
        return InventoryLocation(*base, *m.groups())


def _h_loc_inventory(rec, base):
    m = LOC_INV_RE.search(rec.text)
    if m and not m.group(1).startswith("INVALID"):
        return LocationInventory(*base, m.group(1))


def _h_cells(rec, base):
    m = CELLS_RE.match(rec.text)
    if m and _int(m.group(1)) > 0:
        return PlanetCells(*base, m.group(2), _int(m.group(1)))


def _h_terrain(rec, base):
    m = TERRAIN_RE.search(rec.text)
    if m:
        return TerrainLoaded(*base, m.group(1))


def _h_planet(rec, base):
    m = PLANET_RE.search(rec.text)
    if m:
        return PlanetSeen(*base, m.group(1), m.group(2))


def _h_site(rec, base):
    m = SITE_RE.search(rec.text)
    if m:
        return SiteLoaded(*base, m.group(1), m.group(2))
    m = HOST_RE.search(rec.text)
    if m:
        return EntityNamed(*base, m.group(1), m.group(2))


def _h_town_zone(rec, base):
    m = ZONE_RE.search(rec.text)
    if m:
        return TownZone(*base, m.group(2), m.group(1))
    m = ZONE_HOST_RE.search(rec.text)
    if m and not m.group(2).endswith("_" + m.group(1)):       # `<class>_<its own number>`: a ship or an item, no place
        return EntityNamed(*base, m.group(2), m.group(1))


def _h_spawn_info(rec, base):
    m = SPAWN_INFO_RE.search(rec.text)
    if not m:
        return None
    hangar = None
    if m.group(2):
        area = strip_team_tail(m.group(2))
        owned = OWNER_RE.match(area)
        if owned:                           # "<handle>'s\nXL Hangar", or all on one line
            hangar = owned.group(1).strip() or None
        elif area.rstrip().endswith("'s"):  # the hangar piece never arrived
            hangar = None
        else:
            hangar = re.sub(r"\s*\[\d+\]", "", area).strip() or None
    return ShipRetrieved(*base, m.group(1), hangar)


def _h_seat(rec, base):
    m = SEAT_RE.search(rec.text)
    if m:
        return SeatLeft(*base, m.group(1), m.group(3))


def _h_destroyed(rec, base):
    m = DESTROYED_RE.search(rec.text)
    if m:
        return VehicleDestroyed(*base, m.group(2), m.group(1), m.group(3), m.group(5),
                                _int(m.group(6)), _int(m.group(7)), m.group(8), m.group(9), m.group(4))


def _h_fatal(rec, base):
    m = FATAL_RE.search(rec.text)
    if m:
        return FatalCollision(*base, m.group(1), m.group(2), m.group(3).strip() or None,
                              m.group(4) == "1")


def _h_stow(rec, base):
    m = STOW_RE.search(rec.text)
    if m:
        return Stowed(*base, m.group(2), m.group(1))


def _h_thrown(rec, base):
    m = THROWN_RE.search(rec.text)
    if m:
        return ThrownOut(*base, m.group(1), m.group(2), m.group(4))


def _h_item_lost(rec, base):
    m = ITEM_LOST_RE.search(rec.text)
    if m:
        i = ITEM_ID_RE.search(rec.text)
        return ItemLost(*base, m.group(1), m.group(2) or None, i.group(1) if i else None)


def _h_body_received(rec, base):
    if "Port[Body_ItemPort]" not in rec.text:      # every other attachment: not read
        return None
    m = BODY_RE.search(rec.text)
    if m:
        return BodyReceived(*base, m.group(1), m.group(2))


def _h_attachment(rec, base):
    """An `<AttachmentReceived>` line: the body's as before (`_h_body_received`, unchanged), else the
    hand's (ItemDrawn), a head's (ItemHead) or another port's (ItemStowed). The parser passes an
    ItemHead or an ItemStowed on only while that player has an item drawn (`EventParser._hand`), so
    the 125 or so attachment lines of a session make few events."""
    if "Port[Body_ItemPort]" in rec.text:
        return _h_body_received(rec, base)
    if len(rec.text) > MAX_ATTACH:
        return None
    m = ATTACH_RE.search(rec.text)
    if not m:
        return None
    player, cls, item_id, port = m.groups()
    if port == HAND_PORT:
        return ItemDrawn(*base, player, cls, item_id)
    if port == HEAD_PORT:
        return ItemHead(*base, player, cls)
    return ItemStowed(*base, player, item_id)


def _h_end_mission(rec, base):
    m = END_MISSION_RE.search(rec.text)
    if m:
        return MissionEnded(*base, m.group(1), m.group(2), m.group(3))


# Stage FW4: the push lines, anchored on their own words. Ids are bounded runs with
# no space (an objective id can be `pickup_<uuid>_0` or `phase_<uuid>` [seen]); a state word is
# upper case and underscores. Neither pattern reads anything else of the line.
OBJECTIVE_PUSH_RE = re.compile(
    r"^Received ObjectiveUpserted push message for: mission_id ([0-9A-Fa-f-]{1,40}) - "
    r"objective_id (\S{1,200}) - state ([A-Z0-9_]{1,80})\b(?: - created ([01])\b)?(?: - .{0,300}?\bflags=(\S{0,800}))?")
MISSION_PUSH_RE = re.compile(
    r"^Received MissionEnded push message for: mission_id ([0-9A-Fa-f-]{1,40}) - mission_state ([A-Z0-9_]{1,80})\b")
PLAYER_LEFT_RE = re.compile(
    r"^Received PlayerLeft push message for: mission_id ([0-9A-Fa-f-]{1,40}) - player_id (\d{1,20})\b")
MAX_FLAGS = 8               # flag words kept from one line (the most seen is 5)
MAX_FLAG = 40               # characters of one flag word (the longest seen is 30)


def _h_objective_push(rec, base):
    m = OBJECTIVE_PUSH_RE.match(rec.text)
    if not m:
        raise ValueError("objective push of another shape")     # unreadable, counted
    words = [w[:MAX_FLAG] for w in (m.group(5) or "").split("|") if w][:MAX_FLAGS]
    return ObjectiveUpserted(*base, m.group(1), m.group(2), m.group(3), tuple(words), None if m.group(4) is None else m.group(4) == "1")


def _h_mission_push(rec, base):
    m = MISSION_PUSH_RE.match(rec.text)
    if not m:
        raise ValueError("mission push of another shape")       # unreadable, counted
    return MissionEndedPush(*base, m.group(1), m.group(2))


def _h_player_left(rec, base):
    m = PLAYER_LEFT_RE.match(rec.text)
    if not m:
        raise ValueError("player-left push of another shape")   # unreadable, counted
    return MissionLeft(*base, m.group(1), m.group(2))


# A run of gap characters, its first character in group 1 (`_marker_name`, T416).
_GAP_RUN = re.compile("([%s])[%s]+" % (GAP_CHARS, GAP_CHARS))


def _marker_name(name):
    """A marker's generator or contract name, cut to `MAX_FIELD` (T416, LR15).

    A name that fits, or holds no gap character (words.GAP), is cut as before: `name[:MAX_FIELD]`.
    A longer one that holds a gap character first has every run of gap characters cut to the run's
    first character, so a long run does not push the name behind it out of the cut (law.
    player_contract reads the name's bare view). A gap character still stands wherever a run stood,
    so nothing the line kept apart is glued, and no stored name is longer than before."""
    if len(name) > MAX_FIELD and GAP.search(name) is not None:
        name = _GAP_RUN.sub(r"\1", name)
    return name[:MAX_FIELD]


def _h_marker(rec, base):
    """A mission marker line: the mission id, the generator name and the contract name. The two
    names are cut where they are parsed (`_marker_name`): no real generator or contract name is
    near `MAX_FIELD`, and the contract lookup runs patterns over them (a 60 KB marker took 8.9 s,
    stage 3 review). A name over `MAX_FIELD` with gap characters in it has its runs of them cut to
    one character first (T416). A line whose place is not of the shape known has the three alone."""
    m = MARKER_RE.search(rec.text)
    if m:
        at = MARKER_AT_RE.search(rec.text, m.end())
        where = (at.group(1), at.group(2), tuple(float(at.group(i)) for i in (3, 4, 5))) if at else ()
        return MissionMarker(*base, m.group(1), _marker_name(m.group(2)), _marker_name(m.group(3)), *where)


def _shop(cls):
    def handler(rec, base):
        shop, price, item = (_field(k, rec.text) for k in ("shopName", "client_price", "itemName"))
        if shop is not None and price is not None and item is not None:
            q = _field("quantity", rec.text)
            qty = _int(q) if q and q.isdigit() else None
            return cls(*base, shop, item, _num(price), qty)
    return handler


def _h_shop_result(rec, base):
    result = _field("result", rec.text)
    if result is not None:
        return ShopResult(*base, _field("shopName", rec.text), result, _field("type", rec.text))


def _box_pairs(text, limit=None):
    """Plan T964: the line's `boxSize[b] | unitAmount[n]` pairs in order as (float, int), at most
    `limit`; None when a pair's size is not a number ("1.2.3"). Never raises."""
    out = []
    for m in BOX_RE.finditer(text):
        try:
            size = _num(m.group(1))
        except ValueError:
            return None
        out.append((size, int(m.group(2))))
        if limit is not None and len(out) >= limit:
            break
    return out


def _boxes_scu(text):
    """Plan T964 H-E4: the total of the line's box pairs (size x count), or None with none (or a bad
    one). The text is at most MAX_TEXT characters, so the pairs are bounded."""
    pairs = _box_pairs(text)
    return round(sum(b * n for b, n in pairs), 3) if pairs else None


def _flag(text):
    """`autoLoading[1]` -> True, `[0]` -> False, absent or anything else -> None."""
    return {"1": True, "0": False}.get(text)


def _cut(text, limit=MAX_FIELD):
    """A text of the line cleaned (words.clean_text: no control or bidi character) and cut to
    `limit`; None when absent or empty."""
    if text is None:
        return None
    text = clean_text(text)[:limit]
    return text or None


def _h_commodity_sell(rec, base):
    shop, amount, rid, qty = (_field(k, rec.text) for k in ("shopName", "amount", "resourceGUID", "quantity"))
    if None not in (shop, amount, rid, qty):
        b = BOX_RE.search(rec.text)
        box = "%s x %s" % (b.group(2), b.group(1)) if b else None
        return CommoditySell(*base, shop, rid, _num(amount), qty, box, _flag(_field("autoLoading", rec.text)),
                             _cut(_field("transactionMode", rec.text), MAX_MODE), _boxes_scu(rec.text))


def _h_commodity_buy(rec, base):
    shop, price, rid, qty = (_field(k, rec.text) for k in ("shopName", "price", "resourceGUID", "quantity"))
    if None not in (shop, price, rid, qty):
        return CommodityBuy(*base, shop, rid, _num(price), qty, _flag(_field("autoLoading", rec.text)),
                            _boxes_scu(rec.text))


def _h_kiosk_ship(rec, base):
    """Plan T964 H-E1: the ship a commodity kiosk loads into, chosen on the kiosk or again after a buy."""
    m = KIOSK_SHIP_RE.match(rec.text)
    if m:
        return KioskShip(*base, m.group(1))


def _h_kiosk_item(rec, base):
    """Plan T964 H-E2: one line of the kiosk's list of the boxes in the selected place (a commodity's
    stacks, its name empty on every line seen). A line with no box pair, or a bad one, is no event."""
    boxes = _box_pairs(rec.text, KIOSK_MAX_PAIRS)
    if boxes:
        return KioskItem(*base, _cut(_field("shopName", rec.text)), _cut(_field("commodityName", rec.text)),
                         tuple(boxes))


def _h_kiosk_location(rec, base):
    """Plan T964 H-E3: the place the kiosk's list was for (the ship's id after a ship line)."""
    m = KIOSK_LOCATION_RE.match(rec.text)
    if m:
        return KioskLocation(*base, m.group(1))


def _h_refinery_sell(rec, base):
    shop = _field("shopName", rec.text)
    if shop is not None and "SShopRefineryRequest" in rec.text:
        return RefinerySell(*base, shop)


def _h_refinery_result(rec, base):
    # T215: the refinery kiosk's answer to a sale. Seen once, a refusal 0.46 s after its request
    # (2026-12-03, MIC-L1: "invalid quantity" on the screen); the request before it went through
    # and logged no answer at all.
    result = _field("result", rec.text)
    if result is not None:
        return RefineryResult(*base, result, _field("type", rec.text))


def _h_rental(rec, base):
    shop, price, item = (_field(k, rec.text) for k in ("shopName", "client_price", "itemName"))
    if shop is not None and price is not None and item is not None:
        return Rental(*base, shop, item, _num(price))


def _h_offer(rec, base):
    shop, commodity = _field("shopName", rec.text), _field("commodityName", rec.text)
    if shop is not None and commodity is not None:
        return ShopOffer(*base, shop, commodity)


def _h_reuse_channel(rec, base):
    if "blueprint_library" in rec.text and "BlueprintLibraryService" in rec.text:
        return FabricatorOpened(*base)


def _h_storage(rec, base):
    m = STORAGE_RE.search(rec.text)
    if m:
        return StorageCount(*base, m.group(1), _int(m.group(2)))


def _h_gadget(rec, base):
    m = GADGET_RE.search(rec.text)
    if m:
        return GadgetPlaced(*base, m.group(1), m.group(2))


def _h_screenshot(rec, base):
    name = rec.text.strip().replace("\\", "/").rsplit("/", 1)[-1]
    if name:
        return Screenshot(*base, name)


# Notices: the text decides the kind. Order matters only where two patterns could both match.
# From CSR sc_livelog.py, with each pattern split per kind and anchored on the cleaned text:
# the contract notices from line 17 (CONTRACT_NOTIF_RE; `Failed` left out there, and added in
# stage 3 with this project's own patterns below, as the survey's other kinds are), the
# objective notices from line 53 (OBJ_RE; only the two kinds in the user's logs), the
# jurisdiction notice from line 18 (JURIS_RE), the armistice notices from lines 395-400, the
# blueprint notice from line 28 (BLUEPRINT_RE), and the injury notice from line 19 (INJURY_RE).
def _amount(text):
    """'50,250' or '50250' -> 50250.0 (ValueError makes the line unreadable, as elsewhere)."""
    return _num(text.replace(",", ""))


NOTICE_KINDS = [
    (re.compile(r"^Contract Accepted:\s*(.+)$"), lambda b, m, mid, oid: ContractAccepted(*b, m.group(1), mid)),
    (re.compile(r"^Contract Complete:\s*(.+)$"), lambda b, m, mid, oid: ContractComplete(*b, m.group(1), mid)),
    (re.compile(r"^New Objective:\s*(.+)$"), lambda b, m, mid, oid: ObjectiveNew(*b, m.group(1), mid, oid)),
    (re.compile(r"^Objective Complete:\s*(.+)$"), lambda b, m, mid, oid: ObjectiveComplete(*b, m.group(1), mid, oid)),
    # Stage 3: each of these has to be matched here, before the catch-all, or a
    # long one would be taken for a tutorial tip and dropped from the feed. Unverified shapes.
    (re.compile(r"^Contract Failed:\s*(.+)$"), lambda b, m, mid, oid: ContractFailed(*b, m.group(1), mid)),
    (re.compile(r"^Contract Withdrawn:\s*(.+)$"), lambda b, m, mid, oid: ContractWithdrawn(*b, m.group(1), mid)),
    (re.compile(r"^Objective Failed:\s*(.+)$"), lambda b, m, mid, oid: ObjectiveFailed(*b, m.group(1), mid, oid)),
    (re.compile(r"^Objective Withdrawn:\s*(.+)$"), lambda b, m, mid, oid: ObjectiveWithdrawn(*b, m.group(1), mid, oid)),
    (re.compile(r"^Awarded ([\d,]{1,20}) a?UEC\b"), lambda b, m, mid, oid: Reward(*b, _amount(m.group(1)), mid)),
    (re.compile(r"^CrimeStat Rating (Increased|Decreased)"), lambda b, m, mid, oid: CrimeStat(*b, m.group(1) == "Increased")),
    # notice_text() makes every run of white space one space, so these `\s+` cannot backtrack.
    (re.compile(r"^Crime Committed:\s*(.+?)(?:\s+against\s+(.+))?$"),
     lambda b, m, mid, oid: CrimeCommitted(*b, m.group(1), m.group(2))),
    # Loose on purpose (stage 3 review): a trailing period or more words after "against you"
    # must not let the notice fall through. The party form is hud_law_charge_player_crime_party.
    (re.compile(r"^(?:Party member )?(\S+) committed (.+?) against you\b"),
     lambda b, m, mid, oid: CrimeAgainstYou(*b, m.group(1), m.group(2))),
    (re.compile(r"^Fined ([\d,]{1,20}) a?UEC\b"), lambda b, m, mid, oid: Fined(*b, _amount(m.group(1)))),
    (re.compile(r"^Vehicle Impounded:?\s*(.*)$"), lambda b, m, mid, oid: Impounded(*b, m.group(1).strip())),
    (re.compile(r"^Monitored Space (Down|Restored)"), lambda b, m, mid, oid: MonitoredDown(*b, m.group(1) == "Down")),
    (re.compile(r"^Joined hangar queue\.(?:\s*Your place: (\d+)\. Max\. estimated wait: ([\d.]+) s)?"),
     lambda b, m, mid, oid: HangarQueue(*b, _int(m.group(1)), _num(m.group(2)))),
    (re.compile(r"^Hangar Request Completed"), lambda b, m, mid, oid: HangarReady(*b)),
    (re.compile(r"^(?:A|(\d+)) Refinery Work Orders? (?:has|have) been Completed at (.+)$"),
     lambda b, m, mid, oid: RefineryDone(*b, _int(m.group(1) or "1"), m.group(2))),
    (re.compile(r"^Received Blueprint:\s*(.+)$"), lambda b, m, mid, oid: BlueprintReceived(*b, m.group(1))),
    (re.compile(r"^Quantum Travel: Your destination is obstructed"), lambda b, m, mid, oid: QuantumObstructed(*b)),
    (re.compile(r"^Entered (.{1,200}?) Jurisdiction$"), lambda b, m, mid, oid: Jurisdiction(*b, m.group(1))),
    (re.compile(r"^(Entering|Leaving) Armistice Zone"), lambda b, m, mid, oid: Armistice(*b, m.group(1) == "Entering")),
    (re.compile(r"^(Entered|Exited) Monitored Space"), lambda b, m, mid, oid: MonitoredSpace(*b, m.group(1) == "Entered")),
    (re.compile(r"^You have joined channel '(.{1,200}) : ([^']{1,100})'\.?$"),
     lambda b, m, mid, oid: ChannelJoined(*b, m.group(1), m.group(2))),
    (re.compile(r"^You have left the channel '(.{1,200}) : ([^']{1,100})'\.?$"),
     lambda b, m, mid, oid: ChannelLeft(*b, m.group(1), m.group(2))),
    (re.compile(r"^Incapacitated:"), lambda b, m, mid, oid: Incapacitated(*b)),
    (re.compile(r"^Standby, Local Emergency Services Are En Route"), lambda b, m, mid, oid: EmergencyServices(*b)),
    (re.compile(r"^(Minor|Moderate|Severe|Critical) Injury Detected - (.{1,100}?) - Tier (\d)"),
     lambda b, m, mid, oid: Injury(*b, m.group(1), m.group(2), _int(m.group(3)))),
    (re.compile(r"^Regeneration - Location"), lambda b, m, mid, oid: RegenSet(*b)),
    (re.compile(r"^Medical Bed:"), lambda b, m, mid, oid: MedicalBed(*b)),
    # Stage FW4, anchored on the game's own words [game: global.ini of 4.10.3,
    # read 2026-12-05; none seen in a log]: cargo_notify_transfer "Cargo Transfer Complete",
    # cargo_notify_interrupt_obstruction "Cargo Transfer Interrupted: Loading Area Obstruction",
    # cargo_notify_removal "Cargo Repossessed: Failure to Collect", hud_enter_hostile_territory
    # "Entering Hostile Territory - Caution Advised", hud_leave_hostile_territory "Leaving Hostile
    # Territory". The other cargo notices ("Assigned Loading Area Revoked", the other interruptions)
    # stay plain notices.
    (re.compile(r"^Cargo Transfer Complete\b"), lambda b, m, mid, oid: CargoDeck(*b, "transfer_complete")),
    (re.compile(r"^Cargo Transfer Interrupted: Loading Area Obstruction\b"),
     lambda b, m, mid, oid: CargoDeck(*b, "obstruction")),
    (re.compile(r"^Cargo Repossessed\b"), lambda b, m, mid, oid: CargoDeck(*b, "repossessed")),
    (re.compile(r"^(Entering|Leaving) Hostile Territory\b"),
     lambda b, m, mid, oid: HostileTerritory(*b, m.group(1) == "Entering")),
]

# The kept pieces of a notice read by its bare view (T416, LR5): event class -> (the field that is
# kept as the notice wrote it, the group of its NOTICE_KINDS pattern that fills it). Each is free
# text the state keeps and publishes, so it is cut out of the notice's cut text with its gap
# characters in (`_read_notice`), for the scrubber to see (T391). Every other field of every event
# (amounts, counts, flags, a crime, its victim and attacker, a channel's owner, the candidates) is
# the bare view's.
KEPT_FIELDS = {
    ContractAccepted: ("title", 1), ContractComplete: ("title", 1),
    ContractFailed: ("title", 1), ContractWithdrawn: ("title", 1),
    ObjectiveNew: ("text", 1), ObjectiveComplete: ("text", 1),
    ObjectiveFailed: ("text", 1), ObjectiveWithdrawn: ("text", 1),
    Impounded: ("vehicle", 1),
    RefineryDone: ("station", 2),
    BlueprintReceived: ("name", 1),
    Jurisdiction: ("name", 1),
    ChannelJoined: ("name", 1), ChannelLeft: ("name", 1),
    Injury: ("part", 2),
}

# What the bare reading of a notice answers when its bare view is no shape (`_read_notice`):
# `_NO_SHAPE_TIP` when the tip test says tip for the bare view, `_NO_SHAPE` when it does not
# (T438, LR16: `_h_notice` then hands that answer to the as-written reading as `tip`).
_NO_SHAPE = object()
_NO_SHAPE_TIP = object()


def _cut_markup(text):
    """The cut text of a notice text that holds a gap character (T416, DESIGN 5.4 step 1).

    `notice_text` took out the markup it could see. Markup that a gap character had split
    (`<E<U+0007>M4>`, `[B<U+200B>P]`) is found here: the gap characters are taken out of `text`
    (nothing else), `MARKUP_RE` is run there, and each match whose span in `text` holds a gap
    character is put back as only the gap characters it held, in their order (`<E<U+0007>M4>`
    becomes `<U+0007>`). A match with no gap character in it was there before and stays. So the
    markup's own characters go and a seen name behind it keeps a gap character between it and the
    word before it. `text` itself is not changed; the result holds every gap character of it."""
    idx = [i for i, ch in enumerate(text) if GAP.match(ch) is None]
    joined = "".join(text[i] for i in idx)
    spans = [(idx[m.start()], idx[m.end() - 1] + 1) for m in MARKUP_RE.finditer(joined)]
    for x, y in reversed(spans):
        if GAP.search(text, x, y) is not None:
            text = text[:x] + "".join(GAP.findall(text, x, y)) + text[y:]
    return text


def _h_notice(rec, base):
    """A notice line: its event, read from the notice text (`notice_text`).

    A notice text with no gap character (words.GAP) is read by `_read_notice` as it is. One with a
    gap character is read twice, the bare reading first (T416, DESIGN 5.4):

    1. the cut text (`_cut_markup`: split markup's own characters out, its gap characters kept);
    2. its bare view (`words.bare`), with the trailing colon taken off as `notice_text` does;
    3. the bare reading: `_read_notice` on the bare view, every test and every field from it,
       except the kept pieces (`KEPT_FIELDS`, and a nameless notice's text), which are cut from the
       cut text as written, gap characters included. When it is a shape, that is the event, even
       where the text as written would be another shape (DESIGN L9);
    4. when the bare view is no shape, the as-written reading: `_read_notice` on the notice text,
       untouched, exactly as a notice is read before T416, ending in the plain notice. That plain
       notice is a tip (never shown) when the tip test says tip for the bare view (the bare reading
       answered `_NO_SHAPE_TIP`, passed on as `tip=True`) or for the text as written (T438, LR16);
       a shape the as-written reading finds stands as it is."""
    m = NOTICE_RE.match(rec.text)
    if m:
        raw = m.group(1)
    else:
        m = NOTICE_OPEN_RE.match(rec.text)      # the closing piece never came: use what there is
        if not m:
            return None
        raw = m.group(1)
    mm = NOTICE_MISSION_RE.search(rec.text)
    mid = real_mission(mm.group(1)) if mm else None
    oid = (mm.group(2) or None) if mm else None
    text = notice_text(raw)
    if not text:
        return None
    if GAP.search(text) is None:
        return _read_notice(base, text, mid, oid)
    cut = _cut_markup(text)
    b, at = bare(cut)                       # at indexes cut; never None: cut holds text's gap characters
    short = b.rstrip(":").rstrip()          # notice_text's last step, for a colon a gap character hid
    b, at = short, at[:len(short)]
    ev = _read_notice(base, b, mid, oid, (cut, at)) if b else _NO_SHAPE
    if ev is _NO_SHAPE or ev is _NO_SHAPE_TIP:
        # As written: the notice text untouched. The bare view's tip flag reaches only its last line.
        ev = _read_notice(base, text, mid, oid, tip=ev is _NO_SHAPE_TIP)
    return ev


def _read_notice(base, text, mid, oid, written=None, tip=False):
    """The event a notice text is (the body of `_h_notice`): one string read by every pattern.

    `written` is None for a notice text read as it is (one with no gap character, or the as-written
    reading of one with a gap character): the result is the event of `text`, and the plain
    `Notice(text, tip flag)` when nothing matches. For the bare reading (T416) `text` is the bare
    view and `written` is (cut, at), the cut text and the index in it of each character of `text`
    (`words.bare`): a field of `KEPT_FIELDS` is then the piece of the cut text from its group's
    first character to its last, `cut[at[i] : at[j-1] + 1]`, a nameless notice carries the cut text
    whole, and when nothing matches the answer is `_NO_SHAPE`, or `_NO_SHAPE_TIP` when the tip test
    says tip for the bare view, not a plain notice.

    `tip` (T438, LR16) is True only for the as-written reading after a bare reading that answered
    `_NO_SHAPE_TIP`. It reaches nothing but the plain notice at the end, which is then a tip when
    either reading's tip test says so (`hint or tip`): this reading's own tip test, its family
    search and every shape it finds are as without it."""
    for rx, words in BEFORE_KINDS:
        k = rx.match(text)
        if k:
            return Notice(*base, words, False, tuple(g for g in k.groups() if g))
    for rx, make in NOTICE_KINDS:
        k = rx.match(text)
        if k:
            ev = make(base, k, mid, oid)
            kept = KEPT_FIELDS.get(type(ev)) if written is not None else None
            if kept is not None:
                cut, at = written
                field, group = kept
                i, j = k.span(group)
                ev = replace(ev, **{field: cut[at[i]:at[j - 1] + 1] if j > i else ""})
            return ev
    hint = False                               # a known shape naming someone is never a tip
    toast = toast_title(text)                   # (title, description, family) or None
    tries = (text, toast[1]) if toast else (text,)
    for t in tries:
        for rx, words in NAMED_NOTICES:
            k = rx.match(t)
            if k:
                # A known shape with someone's name in it (law.py): worded without it. The slot is
                # passed on as a word to learn, which the state does only under law.learnable().
                return Notice(*base, words, hint, tuple(g for g in k.groups() if g))
    head, sep, rest = text.partition(": ")
    hint = bool(sep) and len(rest) > 40 and not toast      # a known toast is never a tip either
    if any(law.nameless(t) for t in tries) or (hint and head in law.NAMELESS):
        # The game's own text of these families, no name; read bare, it is kept as the cut text.
        return Notice(*base, written[0] if written is not None else text, hint)
    if toast:
        title, desc, family = toast
        if BARE_NAME_RE.match(desc):
            # "<title>: <one word>": a toast whose description the game fills in by code (the
            # friend toasts' are empty in its text), read as the name alone [inferred, not seen].
            return Notice(*base, "%s: another player" % title, False, (desc,))
        # Any other description under a title of these families: the family's neutral text.
        return Notice(*base, FAMILY_WORDS[family], False, FAMILY_CANDIDATES[family](desc), family)
    for family, rx, words, candidates in FAMILIES:
        # A tip-shaped text ("Topic: a long sentence") is matched on its topic only: the game's
        # mission and journal texts carry the families' words in their long descriptions
        # (stage 3 review, round 4). Tips are never shown, only counted (`withheld_tips`).
        if rx.search(head if hint else text):
            # A notice of a family that can name a player, in a shape none of the patterns above
            # reads (a ship channel too long for its pattern, a cut record, a toast not seen yet):
            # the name may be anywhere, so the text is not shown at all (fail closed). It is
            # counted (Notice.withheld) so `status` can show that shapes are being missed. Its
            # candidates are guesses: the state learns one only under law.guessable().
            return Notice(*base, words, hint, candidates(text), family)
    if written is not None:
        # The bare view is no shape: _h_notice reads as written, told whether the bare view is a tip.
        return _NO_SHAPE_TIP if hint else _NO_SHAPE
    return Notice(*base, text, hint or tip)


REDACTED = "A law notice the dashboard does not show (it may name a player)"
REDACTED_COMMS = "A comms notice the dashboard does not show (it may name a player)"
REDACTED_PARTY = "A party or group notice the dashboard does not show (it may name a player)"
REDACTED_TRANSFER = "A money transfer notice the dashboard does not show (it may name a player)"
REDACTED_BEACON = "A service beacon notice the dashboard does not show (it may name a player)"
_PUNCT = ".,;:!?()[]{}\"'"

# A name slot. Handles have no space or quote; a notice is at most MAX_TEXT here, every run in
# these patterns is bounded and every pattern is anchored (`match`), so each costs a bounded time.
_N = r"(\S{1,100})"
# A channel suffix as comms_suffix_ship_channel makes it, "channel '<ship> : <owner>'", with the
# owner as a slot, or the bare word "channel". A quoted suffix this cannot read (a ship name over
# 200 characters) is no match, so the notice goes to its family's fallback, which still finds the
# owner (comms_names).
_CH = r"channel(?: '[^']{0,200}? : ([^'\s]{1,100})'|\b(?! '))"
# The owner of a ship channel named anywhere in the next 330 characters, as a slot (a look ahead,
# so the rest of the pattern reads the text as if it were not there); empty when there is none.
_OWNER = r"(?:(?=.{0,330}? : ([^'\s]{1,100})))?"

# Shapes that must win over NOTICE_KINDS: a beacon's "Contract Complete" toast names the player
# to rate, and would otherwise be taken for a contract's title [game, not seen].
BEFORE_KINDS = [
    (re.compile(r"^Contract Complete: (?:Your|The) .{0,80}?\bPlease rate (\S{1,100}?)\.?$"),
     "Contract complete: a service beacon contract"),
]

# The known shapes that name someone in a fixed place (law.py lists them with their keys): each
# is shown worded without the name, and its slots are passed on as candidates [game, not seen;
# the ship channel's own notices are ChannelJoined and ChannelLeft, which are seen].
NAMED_NOTICES = [(re.compile(p), words) for p, words in (
    # the law
    (r"^Victim: ?(?:(\S{1,100})$)?", "Victim: someone"),        # a name of one word is a candidate
    (r"^Trespassing on %s's Private Property" % _N, "Trespassing on another player's private property"),
    (r"^WARNING: %s's Private Property" % _N, "WARNING: someone's private property. Enter at own risk"),
    # comms_local_player_*: the user joins, leaves or is kicked
    (r"^You have joined %s's (?:party|group)" % _N, "You have joined another player's party or group"),
    (r"^You have joined (?:the )?group '", "You have joined a group"),
    (r"^You have joined (?:the )?%s" % _CH, "You have joined a channel"),
    (r"^You have left the group '", "You have left a group"),
    (r"^You have left the %s" % _CH, "You have left a channel"),
    (r"^You have been kicked from the group '", "You have been kicked from a group"),
    (r"^You have been kicked from the %s" % _CH, "You have been kicked from a channel"),
    # comms_member_*, comms_invite_*, and the mobiGlas forms of them
    (r"^%s has joined the (?:party|group)" % _N, "Another player has joined the party or group"),
    (r"^%s has joined the %s" % (_N, _CH), "Another player has joined the channel"),
    (r"^%s has left the (?:party|group)" % _N, "Another player has left the party or group"),
    (r"^%s has left the %s" % (_N, _CH), "Another player has left the channel"),
    (r"^%s has been kicked from the (?:party|group)" % _N, "Another player has been kicked from the party or group"),
    (r"^%s has been kicked from the %s" % (_N, _CH), "Another player has been kicked from the channel"),
    (r"^%s has declined %s(?:invitation to |your )" % (_N, _OWNER), "Another player has declined your invitation"),
    (r"^%s has invited you to\b%s" % (_N, _OWNER), "Another player has invited you"),
    (r"^%s has accepted your\b" % _N, "Another player has accepted your invitation"),
    (r"^The invitation you sent to %s has timed out" % _N, "The invitation you sent has timed out"),
    (r"^Target player invited to %s" % _OWNER, "Invitation sent"),
    (r"^%s invited to %s" % (_N, _OWNER), "Invitation sent to another player"),
    # comms_leader_changed: its suffix can be a ship channel of 300 characters (stage 3 review,
    # round 3: a 60-character bound showed the name behind a group name of 52 or more)
    (r"^%s is now (?:the )?%s.{0,330}? ?leader\b" % (_N, _OWNER), "Another player is now the leader"),
    (r"^%s is already in a party" % _N, "Another player is already in a party"),
    # comms_group_created / _disbanded, comms_channel_*, comms_target_contact
    (r"^Created (?:the )?(?:channel|group|party)\b%s" % _OWNER, "A group or channel was created"),
    (r"^The (?:channel|group|party)\b%s.{0,330}? has been disbanded" % _OWNER, "A group or channel has been disbanded"),
    (r"^Comms Channel Joined: %s" % _OWNER, "Joined a comms channel"),
    (r"^Comms Channel Disconnected: %s" % _OWNER, "Disconnected from a comms channel"),
    (r"^Invited to Comms Channel: %s" % _OWNER, "Invited to a comms channel"),
    (r"^Hail Target: ?(?:(\S{1,100})$)?", "Hailing a contact"),  # the one-word contact, not "Hail"
    # contacts and hangars (mobiGlas_ui_notification_*)
    (r"^%s has sent you a contact request" % _N, "Another player has sent you a contact request"),
    (r"^You have added %s to your Contacts" % _N, "You have added another player to your contacts"),
    (r"^Sent contact request to %s" % _N, "Sent a contact request"),
    (r"^%s has granted you access to their hangar" % _N, "Another player has given you access to their hangar"),
    (r"^%s has revoked your access to their hangar" % _N, "Another player has taken back your access to their hangar"),
    # party toasts (notification_party_*, notification_leader_toPU, notification_calibration_*)
    (r"^(?:Party Launching: )?Initiated by (?:party leader )?%s" % _N, "Party launch started by the party leader"),
    (r"^Party launch received from party leader %s" % _N, "Party launch received from the party leader"),
    (r"^(?:Party Launch: )?%s is already in your instance" % _N, "A party member is already in your instance"),
    (r"^%s connected\.$" % _N, "A party member connected"),
    (r"^%s disconnected\.$" % _N, "A party member disconnected"),
    (r"^%s canceled their join queue" % _N, "A party member canceled their join queue"),
    (r"^Join queue canceled by party leader %s" % _N, "The party leader canceled the join queue"),
    (r"^%s has started to QT to your current location" % _N, "A party member has started quantum travel to your location"),
    (r"^Quantum Travel Calibration Started By %s" % _N, "Quantum travel calibration started by a party member"),
    (r"^Quantum Travel Calibration Complete By %s" % _N, "Quantum travel calibration completed by a party member"),
    (r"^Quantum Travel Calibration Cancelled By %s" % _N, "Quantum travel calibration canceled by a party member"),
    (r"^%s is starting to calibrate coordinates" % _N, "A party member is calibrating quantum travel"),
    (r"^%s has completed calibrating coordinates" % _N, "A party member has calibrated quantum travel"),
    (r"^%s has failed to calibrate coordinates" % _N, "A party member's quantum travel calibration failed"),
    # money between players (notification_PlayerTrade_*)
    (r"^(?:Currency Transfer Request: )?%s wants to send you\b" % _N, "Another player wants to send you money"),
    (r"^(?:Transfer Rec(?:ie|ei)ved: )?(\S{1,100}?) has sent you:", "Another player has sent you money"),
    (r"^(?:Transfer Sent: )?You sent (\S{1,100}?):", "You sent money to another player"),
    (r"^(?:Transfer Failed: )?Your transfer to %s has failed" % _N, "Your transfer to another player has failed"),
    (r"^(?:Transfer Failed: )?The transfer from %s has failed" % _N, "A transfer from another player has failed"),
    # service beacons (notification_beacon_*, ServiceBeacon_*)
    (r"^(?:Beacon Accepted: )?%s accepted your .{0,60}?\bcontract" % _N, "Another player accepted your beacon contract"),
    (r"^(?:Provider Arrived: )?%s has arrived at your location" % _N, "Your service provider has arrived"),
    (r"^(?:[A-Za-z ]{1,40}: )?(?:\[[A-Z ]{1,20}\] )?[A-Za-z ]{1,40} Request [Ff]rom: (\S{1,100}?)[.\s]",
     "A service beacon from another player"),
    # ServiceBeacon_Revive_Detected_Notification and hud_incapacitated_downedReviveRequestAccepted
    # (stage 3 review, round 4: the first was taken for a tip and taught nothing)
    (r"^Rescue Beacon Activated By: (\S{1,100}?)(?:[.\s]|$)", "A rescue beacon from another player"),
    (r"^%s accepted the Rescue Beacon\b" % _N, "Another player accepted your rescue beacon"),
    # notification_beacon_complete_*_desc without its title (BEFORE_KINDS has it with the title)
    (r"^(?:Your|The) .{0,80}? contract.s complete\. ?Please rate (\S{1,100}?)\.?$",
     "Contract complete: a service beacon contract"),
    # an organization's area (hud_law_OrganizationControlledWarning, _OrgControlledHostileWarning,
    # _AreaAnnouncement): the organization's name is not shown and not learned [game, not seen]
    (r"^Trespassing in .{1,100}?-Controlled Area\b", "Trespassing in an organization's area: leave or risk prosecution"),
    (r"^Entering .{1,100}?-Controlled Territory\b", "Entering an organization's territory: proceed at your own risk"),
    (r"^.{1,100}?-Controlled Area$", "An organization's area"),
)]

# The toast titles of the families [game: notification_*_Title, ServiceBeacon_*_Detected_Title,
# SB_Refuel_Detected_Title, notification_PlayerTrade_*_Title, mobiGlas_ui_notification_*_Title].
# When the log joins a title to its description ("New Member Joined: X has joined the party."),
# the description is matched against the shapes above too, and a description no pattern reads is
# the title's family's neutral text: every text under a known title belongs to a family (stage 3
# review, round 4: "Friend Request: X" was shown raw). How a toast is logged is not seen.
TOAST_TITLES = {t: "party" for t in (
    "New Member Joined", "Member Left", "Member Kicked", "Party Invite Received", "Invitation Declined",
    "Invite Sent", "Invite Sent To", "Invite Expired", "Invite Failed", "Invited To Lobby",
    "New Party Leader", "You have joined", "You have created", "Party Launching", "Party Launch",
    "Party Launch Accepted", "Party Launch Declined", "Party Launch Failed", "Party Launch Sent",
    "Party Disbanded", "Session Full", "Friend Added", "Friend Request", "Friend Request Declined",
    "Hangar invite", "Party")}
TOAST_TITLES.update((t, "transfer") for t in (
    "Currency Transfer Request", "Transfer Recieved", "Transfer Received", "Transfer Sent", "Transfer Failed"))
TOAST_TITLES.update((t, "beacon") for t in (
    "Combat Assist Detected", "Transport Beacon Detected", "Beacon Accepted", "Beacon Cancelled",
    "Provider Arrived", "Medical Rescue Requested", "Medical Assistance Requested", "Escort Detected",
    "Personal Transport Detected.", "Refuel Detected."))
TOAST_TITLE_RE = re.compile(r"^(%s): (.{1,%d})$" % (
    "|".join(re.escape(t) for t in sorted(TOAST_TITLES, key=len, reverse=True)), MAX_TEXT), re.S)
BARE_NAME_RE = re.compile(r"^\S{1,100}$")


def toast_title(text):
    """(title, description, family) of a toast logged with its title, else None."""
    m = TOAST_TITLE_RE.match(text)
    return (m.group(1), m.group(2), TOAST_TITLES[m.group(1)]) if m else None


def toast_body(text):
    """The description of a toast logged with its title, else None."""
    m = TOAST_TITLE_RE.match(text)
    return m.group(2) if m else None


# The families of notices that can name a player [game: the keys in law.py]. A notice that no
# pattern above reads and that carries one of a family's cues is shown as the family's neutral
# wording (FAMILIES, below). The cues are broad on purpose: a notice that names nobody but has a
# cue only loses its wording.
LAW_LIKE_RE = re.compile(r"\bcommitted\b|\bagainst you\b|^Crime Committed|^Victim:|'s Private Property|"
                         r"^Party member\b", re.I)
# The other comms_* templates, and the ship channel when its pattern did not read it: a channel's
# owner or a member is a player.
COMMS_LIKE_RE = re.compile(
    r"^You have (?:joined|left|been kicked from) (?:the )?(?:channel|group|party)\b|"
    r"^(?:Comms Channel \w{1,20}|Invited to Comms Channel|Hail Target):|"
    r"^\S{1,100} (?:has (?:joined|left|invited|declined|been kicked)|invited to)\b|"
    r"\bchannel '|\bgroup '|\bhas been disbanded\b|^Created (?:the )?(?:channel|group|party)\b|\bleader\b|"
    r"^Hail\b|\bComms Channel\b")
# Every text of these families that names nobody is the game's own: law.NAMELESS_TEXTS, keyed by
# global.ini key, shown as it is (law.nameless()).
PARTY_LIKE_RE = re.compile(
    r"\b(?:party|parties|group|groups)\b|\binvit(?:e|ed|es|ation|ations)\b|\bjoin queue\b|"
    r"\byour instance\b|\bQT to your\b|\bQuantum Travel Calibration\b|\bcalibrat\w{0,10} coordinates\b|"
    r"\bcontact request\b|\bto your Contacts\b|\bconversation\b|\btheir hangar\b|\bhangar invite\b|"
    r"^\S{1,100} (?:dis)?connected\.$", re.I)
TRANSFER_LIKE_RE = re.compile(
    r"\bTransfer (?:Request|Rec(?:ie|ei)ved|Sent|Failed)\b|\bwants to send you\b|\bhas sent you\b|"
    r"^You sent\b|\byour transfer to\b|\bthe transfer from\b", re.I)
BEACON_LIKE_RE = re.compile(
    r"\bbeacon\b|\bRequest From:|\bProvider Arrived\b|\bhas arrived at your location\b|"
    r"\baccepted your\b|\bPlease rate\b", re.I)


def loose_names(text):
    """Words in a crime notice of a shape we do not read that could be a player's name: the
    word just before " committed " and the word just after "against ". Only candidates: the
    state learns one only under law.learnable() ("player", "your", "Drake" are not learned)."""
    out = []
    i = text.find(" committed ")
    if i > 0:
        before = text[:i].split()
        if before:
            out.append(before[-1].strip(_PUNCT))
    j = text.find("against ")
    if j >= 0:
        after = text[j + len("against "):].split()
        if after:
            out.append(after[0].strip(_PUNCT))
    return tuple(w for w in out if w)


def comms_names(text):
    """Candidates in a comms notice: the channel owner (after " : "), the contact of a hail, and
    the first word when the notice starts with a member's name ("Hail Target: X" gave "Hail":
    stage 3 review, round 3)."""
    out = []
    i = text.rfind(" : ")
    if i >= 0:
        rest = text[i + 3:].split("'")[0].split()
        if rest:
            out.append(rest[0].strip(_PUNCT))
    if text.startswith("Hail Target:"):
        rest = text[len("Hail Target:"):].split()
        if len(rest) == 1:
            out.append(rest[0].strip(_PUNCT))
    elif not text.startswith(("You have", "Comms Channel", "Invited to", "Created", "The ", "Target player",
                              "Hail")):
        first = text.split(maxsplit=1)
        if first:
            out.append(first[0].strip(_PUNCT))
    return tuple(w for w in out if w)


_SOCIAL_NAME_RES = [re.compile(p) for p in (
    r"\b[Bb]y:? (?:party leader )?(\S{1,100})",
    r"\b[Ff]rom: (\S{1,100})",
    r"\b(?:[Yy]our transfer to|[Yy]ou sent|[Pp]lease rate|party leader|request to|added) (\S{1,100})",
    r"^(\S{1,100}) (?:has|is|wants|canceled|connected|disconnected|accepted|invited)\b")]


def social_names(text):
    """Candidates in a party, transfer or beacon notice of a shape we do not read: the word after
    "by", "From:", "transfer to", "You sent", "Please rate", "party leader", and the first word
    when a verb follows it. Only candidates, learned under law.learnable() alone."""
    out = []
    for rx in _SOCIAL_NAME_RES:
        m = rx.search(text)
        if m:
            w = m.group(1).strip(_PUNCT)
            if w and w not in out:
                out.append(w)
    return tuple(out)


# (family, cue, neutral wording, where its candidates are): the first whose cue the text carries.
FAMILIES = [
    ("law", LAW_LIKE_RE, REDACTED, loose_names),
    ("comms", COMMS_LIKE_RE, REDACTED_COMMS, comms_names),
    ("party", PARTY_LIKE_RE, REDACTED_PARTY, social_names),
    ("transfer", TRANSFER_LIKE_RE, REDACTED_TRANSFER, social_names),
    ("beacon", BEACON_LIKE_RE, REDACTED_BEACON, social_names),
]
FAMILY_WORDS = {f: w for f, _, w, _ in FAMILIES}
FAMILY_CANDIDATES = {f: c for f, _, _, c in FAMILIES}


# The table: key -> handler. Only lines whose key is here are ever decoded.
TAG_HANDLERS = {
    "SHUDEvent_OnNotification": _h_notice,
    "CEntityComponentShipListProvider::SetVehicleSpawningInformations": _h_spawn_info,
    "Legacy login response": _h_login,
    "CLoginSession": _h_login,
    "AccountLoginCharacterStatus_Character": _h_character,
    "Join PU": _h_join,
    "Channel Disconnected": _disconnect(False),
    "Channel Process Disconnection": _disconnect(True),
    "SystemQuit": _h_quit,
    "Player Selected Quantum Target - Local": _h_qt_target,
    "Calculate Route": _h_route,
    "Calculate Route!": _h_route_stops,
    "Found Obstruction while Routing - Routing Around": _h_route_around,
    "Quantum Drive Arrived - Arrived at Final Destination": _h_arrived,
    "Update Inventory Location": _h_inv_location,
    "RequestLocationInventory": _h_loc_inventory,
    "Vehicle Control Flow": _h_seat,
    "Vehicle Destroyed": _h_destroyed,
    "FatalCollision": _h_fatal,
    "LandingArea_UnregisterFromExternalSystems_StowingVehicle": _h_stow,
    "[ActorState] Dead": _h_thrown,
    "Adding non kept item [CSCActorCorpseUtils::PopulateItemPortForItemRecoveryEntitlement]": _h_item_lost,
    "AttachmentReceived": _h_attachment,
    "[ActorState] Place": _h_gadget,
    "EndMission": _h_end_mission,
    "ObjectiveUpserted": _h_objective_push,         # stage FW4
    "MissionEnded": _h_mission_push,                # stage FW4: the push, not <EndMission>
    "PlayerLeft": _h_player_left,
    "CLocalMissionPhaseMarker::CreateMarker": _h_marker,
    "CEntityComponentShopUIProvider::SendShopBuyRequest": _shop(ShopBuy),
    "CEntityComponentShopUIProvider::SendShopSellRequest": _shop(ShopSell),
    "CEntityComponentShopUIProvider::RmShopFlowResponse": _h_shop_result,
    "CEntityComponentShoppingProvider::RmShopFlowResponse": _h_shop_result,
    "CEntityComponentCommodityUIProvider::SendCommoditySellRequest": _h_commodity_sell,
    "CEntityComponentCommodityUIProvider::SendCommodityBuyRequest": _h_commodity_buy,
    "CEntityComponentCommodityUIProvider::LoadSelectedShipBindings": _h_kiosk_ship,          # plan T964
    "CEntityComponentCommodityUIProvider::AddPlayerCommodityItem": _h_kiosk_item,
    "CEntityComponentCommodityUIProvider::ClSetSelectedPlayerLocationInfo": _h_kiosk_location,
    "CEntityComponentMiningShopUIProvider::OnRefineryRequest": _h_refinery_sell,
    "CEntityComponentMiningShopUIProvider::RmToken_RefineryTransactionResponse": _h_refinery_result,
    "CEntityComponentShoppingProvider::SendRentalRequest": _h_rental,
    "CEntityComponentCommodityUIProvider::LoadShopInventoryData::<lambda_1": _h_offer,
    "ReuseChannel": _h_reuse_channel,
    "InventoryManagement": _h_storage,
    "InvalidateAllTerrainCells": _h_terrain,
    "Planet CPU Maps Loaded": _h_planet,            # T1074, as the five below
    "Planet Update Branch Inputs": _h_planet,
    "InitializeSlotMetadata_Success": _h_site,
    "InitializeSlotMetadata_Failed": _h_site,
    "CEntity::OnOwnerRemoved - unblock removal": _h_town_zone,
}
BRACKET_HANDLERS = {               # lines whose first bracket is a name with no `<tag>` after it
    "CSessionManager::OnClientSpawned": _h_spawned,
    "CSessionManager::RequestFrontEnd": _h_front,
    "CSessionManager::ConnectCmd": _h_connect,
}
PREFIX_HANDLERS = {                # level-less lines, matched on how they start
    "BackupNameAttachment=": _h_session,
    "- Connected joystick": _h_joystick,
    "FileVersion: ": _h_version,
    "  planet cells:": _h_cells,
    "ScreenShot: ": _h_screenshot,
    "%SAVEDATA%/Controls/Mappings/": _h_profile,
    STREAM_PREFIX: _h_stream,
    LOCAL_PREFIX: _h_local,
    "CSCActorResultStateLadder::Enter ": _h_town_zone,
}
MULTILINE = {"SHUDEvent_OnNotification", "CEntityComponentShipListProvider::SetVehicleSpawningInformations"}

HANDLERS = {}
HANDLERS.update(TAG_HANDLERS)
HANDLERS.update(BRACKET_HANDLERS)
HANDLERS.update(PREFIX_HANDLERS)


class LocalLinesReader(RecordReader):
    """The record layer, with one addition for 5.0's server lines (LOCAL_PREFIX above): a timed
    line that holds the phrase anywhere after its time prefix is handed on as a level-less line
    that starts with it, `<time> Local services server ...`, which the prefix table then reads
    like any marker of its own (never a piece of a waiting record, in file order, at its own
    offset). The cost on a batch without the phrase is one bytes search over the joined batch."""

    _PHRASE = LOCAL_PREFIX.encode("ascii")

    def lines(self, lines, offsets):
        phrase = self._PHRASE
        if phrase in b"\n".join(lines):
            lines = list(lines)
            for i, line in enumerate(lines):
                j = line.find(phrase, 27)
                if j > 27 and len(line) >= 28:
                    lines[i] = line[:27] + line[j:]
        RecordReader.lines(self, lines, offsets)


def new_record_reader():
    enc = lambda d: {k.encode("utf-8"): v for k, v in d.items()}
    return LocalLinesReader(enc(TAG_HANDLERS), enc(BRACKET_HANDLERS), enc(PREFIX_HANDLERS),
                            {k.encode("utf-8") for k in MULTILINE})


class EventParser:
    """Lines in, events out, in file order. One parser follows one log; `reset()` between sessions.

    No record can stop it: a line the record layer could not read, and a record whose handler
    fails (an unparsable number, say), both become an `Unreadable` event and reading goes on."""

    def __init__(self):
        self.reader = new_record_reader()
        self.session = ""
        self._last_t = 0.0
        self._drawn = {}          # player -> the id of the item last drawn and not yet stowed (T787)
        self._first = None        # the session's first player on a hand or body line: kept in _drawn (T799)

    def reset(self):
        self.reader.reset()
        self.session = ""
        self._last_t = 0.0
        self._drawn = {}
        self._first = None

    def begin(self, first_line):
        """Name the session from the log's first line before reading it (the follower knows it)."""
        self.session = session_id(first_line)

    def lines(self, lines, offsets):
        self.reader.lines(lines, offsets)

    def flush(self):
        self.reader.flush()

    @property
    def last_line_t(self):
        """The time of the last timed line read, whatever it was (for a log with no quit line)."""
        return self.reader.last_time

    def take(self):
        out = []
        for rec in self.reader.take():
            ev = self.event(rec)
            if ev is not None:
                out.append(ev)
        return out

    def event(self, rec):
        if rec.key == UNREADABLE:
            return Unreadable(self.session, rec.offset, self._last_t, rec.text)
        if len(rec.text) > MAX_TEXT:
            # Cut before any pattern runs: every handler then costs at most a few thousand
            # characters' work, and no text the state keeps can be longer (stage 3 review: one
            # 60 KB notice in 8 pieces took 158 s, and long objectives held 69 MB).
            rec.text = rec.text[:MAX_TEXT]
        try:
            ev = HANDLERS[rec.key](rec, (self.session, rec.offset, round(rec.t, 3)))
        except Exception as exc:                        # noqa: BLE001 - no line may stop us
            return Unreadable(self.session, rec.offset, self._last_t,
                              "%s in %s" % (type(exc).__name__, rec.key))
        if ev is not None and (ev.kind in HAND_KINDS or ev.kind == "body_received"):
            ev = self._hand(ev)
        if ev is not None:
            self._last_t = ev.t
            if isinstance(ev, SessionStart):
                self.session = ev.name
                self._drawn = {}
                self._first = None
        return ev

    def _hand(self, ev):
        """The parser's own memory of the hand (T787), so that an attachment line that cannot matter
        makes no event: a head's line or another port's line is passed on only while its player has an
        item drawn, another port's only for that item's id (the stow, which ends the memory). A draw
        is remembered for its player (the newest MAX_HAND_PLAYERS players), and the player's body line
        ends it, as it ends the state's `held`. The state decides what each event means.

        The player dropped is the oldest one but the session's first player on a hand or body line
        (`_first`; T799, review T795 finding 1), taken to be the user: the user's own load burst opens
        a session's attachment lines [verify: each of the user's 101 logs names one player, so which
        player comes first with others about is not seen]. So other players' draws cannot forget the
        user's draw, which would make the user's stow line silent and leave `held` set."""
        d = self._drawn
        if self._first is None:
            self._first = ev.player
        if ev.kind == "item_drawn":
            d.pop(ev.player, None)
            d[ev.player] = ev.item_id
            while len(d) > MAX_HAND_PLAYERS:
                # the oldest other one: 9 are held here and at most one is the first
                del d[next(p for p in d if p != self._first)]
            return ev
        if ev.kind == "body_received":
            d.pop(ev.player, None)
            return ev
        if ev.player not in d:
            return None
        if ev.kind == "item_stowed":
            if d[ev.player] != ev.item_id:
                return None
            del d[ev.player]
        return ev

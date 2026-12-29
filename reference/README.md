# The binding profile in detail, and every action in the game

This page is about [`MOZA.xml`](../MOZA.xml), the profile for my MOZA stick and throttle: what is
where, [what I have flown and what I haven't](#what-is-flown-and-what-is-not), how to
[use it on other hardware](#on-other-hardware) and how to [change a binding](#changing-a-binding). The
folder also holds a list worth having with any stick:
**[all 1,096 actions of the game](SC_KEYBINDS_DATABASE_v5.0.md)** with their default keys, read from
the game's own files for Alpha 5.0.

[![The bindings in 26 seconds: the grip, the base and the throttle, one hand with a new job for mining and for salvage, and the cards to print](../videos/clips/bindings.gif)](https://www.youtube.com/watch?v=Z76Kw1O0cKo)

*The picture opens the whole video on YouTube (2:58), with sound.*

**All five videos:** 1. [Setup](https://www.youtube.com/watch?v=DOIdTk7hS5g) · 2. [SC Dashboard](https://www.youtube.com/watch?v=Yn58-8DC-t8) · 3. [SC Guide](https://www.youtube.com/watch?v=zcAihwiTEnk) · 4. **The bindings** · 5. [Force feedback](https://www.youtube.com/watch?v=_DNRww_3WU4) · [the playlist](https://www.youtube.com/playlist?list=PLBovFVKs1wcY)

To load the profile, see the [quick start](../README.md#the-bindings). The settings it expects in MOZA
Cockpit are on [another page](../cockpit/README.md#what-the-profile-expects).

## The profile in short

| In the game | The hardware | Buttons | Axes |
| --- | --- | --- | --- |
| `js1` | **MOZA MHG** grip on the **MOZA AB6** base, which count as one device | grip 1 to 29, base 49 to 62 | pitch, roll, twist for yaw |
| `js2` | **MOZA MTQ** throttle | 1 to 65 | throttle, two side levers, camera mini-stick |

**124 bindings**, and 16 entries that bind nothing on purpose: most of them switch off a stock binding
of the game that would otherwise fire along with mine.

The grip changes its job with the mode of the seat, which the knob on the throttle picks:

| Control | Flying and fighting | Mining | Salvage |
| --- | --- | --- | --- |
| Trigger, first and second stage | Gun group 1, gun group 2 | Laser on / off | Focused beam on / off, beam gimbal |
| Thumb rocker | Weapon presets, or missile types in missile mode | Laser power; press: fracture or extraction | Beam spacing; press: the field's mode |
| Left hat | Decoys, noise, next and previous hostile; press: lock | Decoys, noise | Decoys, noise, fracture, disintegrate; press: the beam's modifier |
| Right hat | Sub-targets, attackers; press: gimbals locked or free | Modules 1 to 3 | Pick a head, flip the beams; press: center them |
| Lower hat | Scan, ping, width of the scan cone; press: precision targeting | | |
| Throttle's side levers | | Laser power (FLAPS) | Beam spacing (SPEEDBRAKE) |
| Throttle's keys A1 to A3 | | Jettison (hold A1) | Left beam (A2), right beam (A3) |

The rest does the same thing in every mode, but for the COM hat's targeting:

| Control | What it does |
| --- | --- |
| Top mini-stick | Strafe; hold the press for full reverse |
| Wing buttons on the base | The power panel. Left: more to weapons, engines or shields, and reset. Right: each of them on / off, and all to shields (hold) |
| Throttle's keypad | SCM / NAV, map, quantum, landing request, jump drive, Autoland, night vision (A4) |
| Throttle's hats | WPN: the shield faces. COM: all contacts, closest hostile, pin a target |
| Throttle's switches | Gear, doors with ports, lights, VTOL, space brake, power |
| Throttle's dials | Speed limit, acceleration limit, cockpit zoom; press: limiter on / off, G-safe |
| Throttle's mini-stick | Looks around; press: next camera |

Every single button is on the [printable cards](../cards/README.md), and in `MOZA_BINDINGS.html`,
a text sheet you open in a browser and print.

**It binds ships only.** On foot and in ground vehicles I play on an Xbox controller with the game's
own layout, but for two small blocks that are in the profile too:

- **The hand-held tractor beam:** hold RB to push a box away and LB to pull it closer, both smoothly.
  Interaction Mode moves from RB to Y to make room. LB + Y is still the game's third-person switch, so
  a Y while you pull changes the view.
- **The hand mining tool:** RT mines, LT gathers; the game has both on RT. LT then also carries the
  second function of the other hand tools: repair, aim at self, and the tractor beam that ends when you
  let go. RT alone starts the tractor beam that stays on.

If you want neither, leaving the GamePad row on *None* in the game's Load dialog should keep both out.
I have always loaded them.

## What is flown, and what is not

I count a control as **confirmed** when I have used it in a ship and it did its job, or when the
[dashboard](../dashboard/README.md)'s recording of a flight shows the press and the ship's answer
together. The game accepting a profile proves less: all of it is loaded and accepted on Alpha 5.0.

**Confirmed**

- **The basics,** flown since June 2026: the stick's axes, both trigger stages, the grip's hats and
  rocker in flight.
- **Flight:** the throttle between its two detents; the four strafes and full reverse on the top
  mini-stick; boost; the VTOL switch; the speed limiter and G-safe presses.
- **Fighting:** target cycling, closest hostile and pinning on the throttle's COM hat; the gun /
  missile switch, gimbals locked and free, decoys and noise (in SCM; in NAV the game ignores them),
  look behind.
- **Shields:** the four faces and their reset, in a Corsair. Only ships with quadrant shields have
  faces; in the small ones I fly, this hat does nothing.
- **Power:** starting the ship up and shutting it down (the power rocker, right and left), reset, all to
  shields.
- **The keypad:** SCM / NAV both ways, quantum (a press during the jump drops you out), landing requests
  (at a station that also reserves a docking tube), the jump drive, Autoland, night vision.
- **The camera:** the press on the throttle's mini-stick that cycles the views.
- **The switches:** the gear both ways, lights on, and doors with ports both ways.
- **Mining,** in a Golem: laser power on the FLAPS lever, fracture and extraction, module slots 1 and 2.
- **Scanning:** the width of the scan cone. Up narrows it and down widens it, the opposite of what the
  game's labels say.
- **Salvage,** in a Salvation: beam spacing on the SPEEDBRAKE lever.
- **The Golem OX's tractor view:** the knob's last position opens it, and the beam works there.
- **Both controller blocks,** on foot.

**Not confirmed yet**

- The six wing buttons that raise or cut the power of weapons, engines and shields, since I swapped
  the two sides.
- In salvage: picking a head and flipping the beams on the right hat, the left and right beam on A2 and
  A3, and the field's mode on the rocker's press.
- The cargo jettison, held on A1: never tried.
- Module slot 3 (my Golem's laser has two slots).
- The Golem OX's tractor beam from the stick: distance (hold the lower hat up or down), detach, throw and
  reset are bound on trial, and I have not seen one work yet. Leaving its view with the knob is not confirmed either.
- *Lights off* works, but one press in December did nothing and I don't know why.
- Whether the pilot of a crewed ship can move its shield faces.
- The twelve stock bindings the profile switches off: the game took all twelve, but I have not checked
  each one in flight.

A control in neither list is one I have noted nothing about, good or bad. The dated history of every
binding, with what I tried and dropped, is in `ISSUES.md` in this folder.

## When the stick is dead, or the buttons are wrong

The profile knows its two devices by their product ids and gives them the numbers `js1` and `js2`. The
trouble starts when one of them is missing as the game starts: a base that is switched off or still
starting up leaves its number to the next device, and its bindings land there. An analog
keyboard can count as a joystick and take the place, which has happened to me.

Quit the game, see that MOZA Cockpit shows both the base and the throttle, and start the game again.
If that does not help, load the profile once more with both connected.

## On other hardware

The button numbers are MOZA's, so on other sticks this is a starting point, not a ready profile.

1. **Your device's name and id.** Bind anything on your stick in the game, quit, and open
   `…\LIVE\user\client\0\Profiles\default\actionmaps.xml`. Its `<options type="joystick" …>` lines name
   each device and its number:

   ```xml
   <options type="joystick" instance="1" Product="MOZA AB6 FFB Base  {1002346E-0000-0000-0000-504944564944}">
   ```
2. **Put yours in the profile.** In a copy of `MOZA.xml`, put your `Product="…"` text, copied whole, in
   place of mine: instance 1 is the stick, 2 the throttle. Keep the copy outside the
   `mappings` folder until it replaces the original: the game lists every profile it finds in there.
3. **Change the buttons.** `js1_button5` is button 5 of the stick, `js2_roty` an axis of the throttle.
   Windows shows your numbers in `joy.cpl`; mine are on the [diagrams](../diagrams/README.md).

The game's Load dialog also asks which of your devices each part of a profile goes to. That may do
step 2 for you; I have not tried it.

**You would like yours added?** [Ask for it](https://github.com/bshehram/starcitizen-moza-hotas/issues/new?template=hardware.yml): the form lists
what I need, and you try the result on your gear. A pull request with your own version is just as welcome.

## Changing a binding

1. **Find the action** in the [list of actions](SC_KEYBINDS_DATABASE_v5.0.md). The heading above it is
   its action map, and it works in no other: in the wrong one the game drops it without a word.
2. **Edit `MOZA.xml`:**

   ```xml
   <actionmap name="spaceship_movement">
     <action name="v_afterburner">
       <rebind input="js2_button65"/>
     </action>
   </actionmap>
   ```
3. **Check it** before you start the game: `python tools/gamedata.py check`
4. **Load it** in the game, quit, and see that the game took it: `python tools/validate_actionmaps.py`
5. **The cards:** change the button's row in `tools/regen_cards.py`, then `python tools/regen_cards.py`.

What the two checks print, and what each needs, is on the [tools page](../tools/README.md).

**What the game does not tell you**

- **One input per action and kind of device.** Give an action two joystick lines and the game keeps the
  last. A joystick and a controller line beside each other are fine.
- **The stock bindings stay.** An action the profile does not mention keeps the game's default, and
  the joystick defaults land on `js1`. To switch one off, bind it to nothing: `input="js1_ "`, with the
  space.
- **Loading adds, it does not reset.** Take a line out of the file and the game still holds the old
  binding. Switch it off the same way, or in the game's menu.
- **A stock *tap* is a trap.** It fires only when you let go within a quarter of a second. Add
  `activationMode="press"` to the `<rebind>` and it fires the moment you press, as most one-press
  buttons here do.
- **One profile in the folder.** The game also looks in subfolders, so a backup named `.xml` shows up in
  its menu as a second "MOZA (1)".

**Pull requests** are welcome: corrections, other MOZA hardware, a newer patch. Run the checks above,
change the card's row with the binding, and say what you have flown and what you haven't. For something
big, open an [issue](https://github.com/bshehram/starcitizen-moza-hotas/issues) first.

## In this folder

| File | What it is |
| --- | --- |
| [`SC_KEYBINDS_DATABASE_v5.0.md`](SC_KEYBINDS_DATABASE_v5.0.md) | Every action the game defines: 1,096 in 50 action maps, with its name in the menu, what it does, and its default keyboard, mouse, joystick and controller bindings. The `v5.0` is the patch it was read from. |
| `MOZA_BINDINGS.html` | The profile as a text sheet, device by device, for US Letter. One file: download it and open it in a browser. |
| `ISSUES.md` | The history: every finding and change since June 2026. Working notes, written for Claude. |
| `PERFORMANCE.md` | How I measure the game's frame rate, with which tools, and how two captures are compared. Working notes too. |

**After a patch,** `python tools/gamedata.py catalog` writes the list of actions again from the game you
have installed and removes the old one. It downloads nothing. (Up to Alpha 4.8 the list came from the
starbinder site, which is gone.)

The names, labels and default bindings in the list are Cloud Imperium Games' and are not covered by
this repo's MIT license ([License and credits](../README.md#license-and-credits)). `MOZA_BINDINGS.html`
is my own work.

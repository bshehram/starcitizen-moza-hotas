# The true actionmap and the two checks (root §10)

Root [`AGENTS.md`](../AGENTS.md) §10, moved here word for word on 2027-01-01: a pointer to §10 of the root file, anywhere in the repo, means this file. Paths in the text are written from the repo root, and "this file" or "this document" in it means the root file as it was: these reference files together.

§10.3's dated state entries, one per load, are in [`LOADS.md`](LOADS.md).

Sections:

- 10. Authoritative actionmaps - local sources & validation
  - 10.1 Where the authoritative mapping lives (all local)
  - 10.2 Why the game export doubles as a validator
  - 10.3 Run the checks

---

## 10. Authoritative actionmaps - local sources & validation

Every `<action>` in `MOZA.xml` must sit inside the **actionmap CIG defined for it**. Put it in the
wrong map and the game **silently drops the binding** - no error, it just does nothing. (This bit a
camera experiment: `view_fov_*` / `view_enable_camview_mode` placed in `spaceship_view` did nothing -
they belong to `view_director_mode`, not `spaceship_view`.)

### 10.1 Where the authoritative mapping lives (all local)

| Source | What it gives | Notes |
| --- | --- | --- |
| **`Data.p4k` → `Data\Libs\Config\defaultProfile.xml`** | The **complete** action→actionmap list for the installed build, with every default binding and activation mode. | **Ground truth.** [`tools/gamedata.py`](../tools/gamedata.py) reads it directly in about a second (§7); the catalog in `reference/` is its rendered form - each section heading there *is* the actionmap. Available before you ever launch the game. |
| **Game export** `…\StarCitizen\LIVE\user\client\0\Profiles\default\actionmaps.xml` | The game's **normalized copy of the currently-loaded profile** - every *accepted*, non-default binding filed under its true actionmap, plus the device each joystick instance resolved to. | **Proof of acceptance.** Only as fresh as the last in-game profile load - check its timestamp. Its `<options … Product=…>` lines also record which physical device was `js1`/`js2` in that session (§1). |

> **The same action name can exist in more than one actionmap.** `v_pitch`, `v_yaw`, `v_view_yaw`,
> `v_view_pitch`, `v_flightready` and `v_starmap` each have a ship copy and a
> ground-vehicle copy. They are separate bindings - a rebind or clear under one map does not touch the other.
> The door and port actions had the two copies in 4.10 and have one in 5.0, in `seat_general` **[game]**,
> where toggle A's six are since 5.0's LIVE day (`reference/ISSUES.md` item 41).

### 10.2 Why the game export doubles as a validator

When you load a profile (Options → Keybindings → Load, or `pp_rebindkeys MOZA.xml`), the game rewrites
that export. Two behaviors make it a free correctness check:

1. It files each **accepted** action under the actionmap it really belongs to.
2. It **drops** any action whose actionmap is wrong, or whose binding it otherwise rejects.

So an action **missing** from the export after a load is either:

- a **default** (the game omits bindings equal to SC defaults - e.g. `v_pitch`=`js1_y`, trigger→mining-laser fire) - **benign**, or
- **dropped** (wrong map / rejected binding) - **a bug to fix**.

An action present under a **different** actionmap than `MOZA.xml` uses is an outright **mismatch**.

What the export **cannot** show is a stock default the profile never touched - it lists only what
*differs* from stock. That blind spot is why §2.5's overlaps went unseen; `gamedata.py check` covers it.

The export also shows two things about the **inputs** (both learned on 2026-11-26, `reference/ISSUES.md` item 23):

- An action in the export with a **different input** than `MOZA.xml` means the game replaced or lost
  the binding - for example the second of two rebinds on one action winning.
- An action in the export that `MOZA.xml` **does not declare** is a leftover from an earlier load. The
  game keeps it, and it still fires.

Since 2026-12-14 the validator reads two slots of each action, the joystick one and the **gamepad**
one (`gp<N>_`), and compares them apart: the hand-held tractor beam's controller block (§4, a trial,
`reference/ISSUES.md` item 39) is the profile's one set of gamepad rebinds, and its first load,
on 2026-12-14, showed the game writing a gamepad rebind back in the profile's own form (`gp1_y`,
`gp1_shoulderl+a`) **[seen]**. A gamepad binding in the export that `MOZA.xml` does not declare is a `LEFTOVER` like a
joystick one: the rest of the controller is meant to stay stock. Mouse rebinds stay out
of the comparison, and keyboard ones too but for an action `MOZA.xml` has a keyboard line for (none today; item 42).

### 10.3 Run the checks

Two steps, in this order:

```sh
# 1) BEFORE launching (no game launch needed) - from the project root:
python tools/gamedata.py check
python tools/gamedata.py actions --check   # the dashboard's actions list current? (exit 10 when it would change;
                                           # the dashboard's service rebuilds it at its next start)

# 2) AFTER loading MOZA.xml in-game (Keybindings > Load, or console: pp_rebindkeys MOZA.xml)
#    AND quitting the game (it writes the export on exit):
python tools/validate_actionmaps.py
```

- **`gamedata.py check`** reports `UNKNOWN` (no such action in this build), `WRONG-MAP` (the game will
  drop it), `MULTI-BIND` (more than one rebind of one device type on an action, one line per device:
  `... - 2 joystick rebinds (...)`; the game keeps only the last; a joystick and a gamepad rebind on
  one action are not one, §2.5), `PAD-INPUT` (a gamepad input with a part that no stock gamepad
  binding of the build uses, most likely a typing mistake the game would drop silently; printed
  with the `UNKNOWN` lines), `BAD-PREFIX` (a `<rebind>` whose input has no known device prefix,
  `js<N>_`, `gp<N>_`, `kb<N>_` or `mo<N>_` in lower case: `GP1_y`, `gp_y`, `jsl_x`, an empty input or
  none; one line each with the actionmap, the action and the input as written, printed with the
  `UNKNOWN` lines; since 2026-12-14, because such a mistake fills no slot and passed silently),
  `STRAY-PROFILE` (a second control-profile `.xml` somewhere under the mappings folder, which the
  game lists in its profile menu; printed only when one is found, `reference/ISSUES.md` item 27) and
  `GHOST` (an un-overridden stock joystick binding, §2.5). Non-zero exit on any
  UNKNOWN / WRONG-MAP / MULTI-BIND / PAD-INPUT / BAD-PREFIX / STRAY-PROFILE. The expected `GHOST` list is the "deliberately left in place"
  table in §4 - anything new there after a patch deserves a look. After the two `GHOST` lists, a
  profile with gamepad rebinds gets one more section, *Gamepad rebinds in this profile: N*: one line
  per rebind in the file's order, with the input, the actionmap and action, the mode in force and the
  stock gamepad input it replaces, and under it a `shares on foot:` line when an action of an on-foot
  map has the same input in force on the gamepad (information only: it never changes the exit
  code). A profile with none, no action with two rebinds and every input of a known prefix (today's
  `MOZA.xml` without its gamepad lines) prints what it printed before 2026-12-14, byte for byte;
  on another, a `MULTI-BIND` line names its device, a joystick rebind beside a keyboard one on one
  action is no longer one, and a rebind with no known prefix is a `BAD-PREFIX`.
  Since 2026-11-28 `check` and `gamedata.py actions` decide bound, cleared and live default with
  one function. Five edges moved with it, none present in today's profile (its output did not
  change): an `<action>` with no `<rebind>` no longer counts as overriding the game's joystick
  default (it is a `GHOST` when it has one); a rebind only to a keyboard, mouse or gamepad input
  leaves the joystick default live too; the inputs a `MULTI-BIND` loses no longer count as used, so
  a ghost on one moves from the first list to the second; an empty input (`<rebind input=""/>`, or a
  `<rebind>` without one) is not a joystick input, so the default stays live; and so is an input
  whose prefix is not in lower case (`JS2_...`). The actions list reports the multi-bind as a
  `multi-bind` problem and the empty or upper-case input as `other-device` (a rebind to a keyboard
  or mouse input is `other-device` too; a gamepad rebind was one until 2026-12-14, and since then
  fills the action's gamepad slot and is no problem).
- **`validate_actionmaps.py`** reports, per action against the export:
  - `OK` - same actionmap and same input;
  - `MISMATCH` - filed under a different actionmap;
  - `INPUT-DIFF` - same actionmap, different input (lost or replaced, or the profile was edited
    since the last load);
  - `LEFTOVER` - a joystick or gamepad binding in the export that `MOZA.xml` does not declare;
  - `NOT-IN-EXPORT` - not listed (equal to stock, or dropped).

  Since 2026-12-14 each action's joystick and gamepad slots are compared apart, and the action is
  `INPUT-DIFF` when either differs, a slot only one side holds included; the line shows the
  joystick side first: `tractor_beam / tractor_beam_increase_distance: MOZA=[clear (js1_), gp1_y
  press]  GAME=[clear (js1_)]`. Counts stay one per action. A `NOT-IN-EXPORT` line names the
  devices `MOZA.xml` declares for the action (`MOZA=[tractor_beam] gamepad`) once the profile has a
  gamepad rebind. A block *Rebinds in the export with a prefix this tool does not read* appears only
  when the export holds a rebind whose prefix is not `js`, `gp`, `kb` or `mo`, and never changes the
  exit code: it would show the game writing a gamepad rebind back in another form.

  Non-zero exit on `MISMATCH`, `INPUT-DIFF` or `LEFTOVER`. A **cleared** default (`js1_ `) differs
  from stock, so it should be listed in the export after a load - one that shows up as
  `NOT-IN-EXPORT` means the game did not take the clear. The two clears of old bindings (`reference/ISSUES.md` item
  30) are different: their actions have no stock joystick binding, so an emptied slot equals stock
  and go unlisted (`NOT-IN-EXPORT` is then fine; both did after the 2026-11-28 load), while a clear
  the game did not take shows as `INPUT-DIFF`, with the old input still held. Since 2026-12-08 a
  clear the game holds counts as the clear whatever `activationMode` or `multiTap` it keeps on it:
  that day's load kept the old `delayed_press` on the cleared *Request Cargo Loading* (§2.5). Such
  a clear is counted `OK` and listed apart, under *Clears held with a leftover mode*. The load of
  2026-12-14 emptied that slot, and the action has been `NOT-IN-EXPORT` since (§2.5). Since
  2026-12-15 (T851) a slot `MOZA.xml` only clears and the export holds **empty**, the action listed
  for another slot (its other device, or a keyboard or mouse rebind), counts as the clear too, for
  the joystick slot as for the gamepad's: the gamepad clear of `tractor_beam_reset_rotation` left
  the action listed with `js2_button57` alone (§2.5). Such a clear is counted `OK` and listed apart,
  under *Clears held as an empty slot*, one line per action naming the slot, with both sides. An
  emptied slot equals stock only where the action has no stock input on that device; this tool does
  not read the game's defaults, and `gamedata.py check` does (a stock input there would mean the
  clear was not taken, which the heading says). A binding (not a clear) the export holds as an empty
  slot stays `INPUT-DIFF`, and an emptied slot does not hide a difference on the action's other
  slot. Since 2026-12-19 the keyboard slot of an
  action `MOZA.xml` has a keyboard line for is compared the same way (none today; item 42); a key the
  user changed in the game is still no business of this tool. Tests: `python
  tools/test_validate_actionmaps.py` (32 tests, the rule's 7 in `ClearHeldAsAnEmptySlot`, the
  keyboard's 4 in `KeyboardSlot`).

Workflow when adding/moving a binding: look the action up in the catalog (its section heading is the
actionmap) → edit `MOZA.xml` → `gamedata.py check` → load it in-game → quit → `validate_actionmaps.py`.
When a binding is **removed** from `MOZA.xml`, expect a `LEFTOVER` for it and clear it in the game. The
export check is what caught `v_target_pin_selected` and `view_restore_defaults`; the game-data check is
what caught the stock *Landing System (Toggle)* and *Interaction Mode* overlaps.

# The commands in `tools/`

Plain Python scripts, in three groups: [some you may want](#you-may-want-these) whatever stick you
fly, some [for changing the binding profile](#for-the-binding-profile), and the rest works
[behind the scenes](#behind-the-scenes). Run them from the repo's folder, not from inside this one.

The quick way is `Install.cmd`: [the front page's quick start](../README.md#quick-start). It brings these commands
along, and the repo's folder is then `%LOCALAPPDATA%\Programs\starcitizen-moza-hotas`. By hand, do this once first:

```powershell
python -m pip install -r tools/requirements.txt
```

It is for Python 3.12 and 3.13, which need `zstandard` to read the game's files, and for drawing the
[cards](../cards/README.md) again, which needs Pillow. On Python 3.14 or newer nothing else here needs a package.

Each command has a `--help`.

## You may want these

No MOZA hardware needed.

| Command | What it does |
| --- | --- |
| `guide.py`, `guide_window.py` | Build [SC Guide](../guide/README.md) from the game you have installed, and open it in a window of its own. |
| `trade.py` | Trade prices and routes, [below](#trade-prices-and-routes). |
| `scsdk.py` | Builds the [telemetry bridge](../scsdk/README.md#build-the-bridge) that the force feedback and the dashboard's ship readings need. `check` says whether it is built and matches the pinned release of the SDK. |

### Trade prices and routes

```powershell
python tools/trade.py prices "area18"                            # what a place buys and sells
python tools/trade.py find gold --sell                           # the best places to sell it (--buy: to buy it)
python tools/trade.py routes --ship "golem ox" --from "levski"   # what to haul from here
```

It asks three open community sources, [sc-trade.tools](https://sc-trade.tools/),
[UEX](https://uexcorp.space/) and [SC CargoDeck](https://sccargodeck.com/), and needs no account and no
key. The prices are other players' reports, not live stock, so every figure says where it comes from
and how old it is, and what nobody has reported shows as `?`. The answers are kept on your PC for a
while, so that the sites are not asked twice for the same thing.

- For routes, `--budget 500000` caps a load at what you can pay, `--auto-load` keeps to places that load
  the ship for you, and `--qt-speed` with your drive's speed in Mm/s ranks by profit an hour. A
  `--budget` is sent to SC CargoDeck with the question; `--local-budget` does the same and stays on your
  PC.
- `sell --hold Gold=32 --no-start` finds a buyer for what you already carry. `margins` lists the best trades with
  no ship in mind, `market` the prices furthest from their average.

## For the binding profile

What they are for, step by step, is on [the profile's page](../reference/README.md#changing-a-binding).

| Command | What it does |
| --- | --- |
| `gamedata.py check` | Compares `MOZA.xml` with the installed game **before** you start it: every action exists and sits in its right action map, nothing is bound twice. It reads the game's `Data.p4k` and changes nothing. |
| `validate_actionmaps.py` | Shows **after** you have loaded the profile and quit whether the game really kept every binding. It compares `MOZA.xml` with the file the game writes, `…\Profiles\default\actionmaps.xml`. |
| `gamedata.py catalog` | Writes the [list of all actions](../reference/README.md) again from the installed game. |
| `gamedata.py actions` | Writes the dashboard's own list of actions, each marked bound or not. The dashboard runs it by itself when it starts and something has changed. |
| `regen_cards.py` | Draws the [printable cards](../cards/README.md) again, and the dashboard's rig reference with them. It writes nothing when its tables and the profile disagree. |
| `cockpit_preset.py` | Compares my AB6 preset in [`cockpit/`](../cockpit/README.md) with MOZA Cockpit and the base, and copies it either way. |

**What `gamedata.py check` prints**

| Word | What it means |
| --- | --- |
| `UNKNOWN` | The game has no such action: a typing mistake, or a patch renamed it. |
| `WRONG-MAP` | The action belongs in another action map, which the line names. Where it is now, the game drops it. |
| `MULTI-BIND` | Two inputs of one kind of device on one action. The game keeps only the last. |
| `BAD-PREFIX`, `PAD-INPUT` | An input the game would not understand, such as `GP1_y` or a button no controller has. |
| `STRAY-PROFILE` | A second profile somewhere below the `mappings` folder. The game would list it in its menu. |
| `GHOST` | Not an error: a stock joystick binding that is still live. When it sits on a button the profile uses too, one press can fire both. Switch it off with `<rebind input="js1_ "/>`, space included, or leave it on purpose, as I do with a few. |

**What `validate_actionmaps.py` prints**

| Word | What it means |
| --- | --- |
| `MISMATCH` | The game filed the action under another action map. |
| `INPUT-DIFF` | The game holds another input: it was replaced, or the profile has changed since you loaded it. |
| `LEFTOVER` | The game still holds a binding the profile no longer has. Loading adds and never resets: clear it in the game's menu. |
| `NOT-IN-EXPORT` | The game does not list the action. Fine when the binding is the same as the stock one or a clear of nothing; my profile has 11. Anything else there was most likely dropped. |

Both end with exit code 0 when all is well. Keyboard and mouse bindings you changed in the game are left
alone.

**Good to know**

- **The cards are not made from `MOZA.xml` alone.** The words on them are tables inside
  `regen_cards.py`, so a changed binding means a changed row there too.
- **The cards need Chrome, Edge or Chromium,** which draws them without opening a window
  (`CARD_BROWSER=<path>` picks one), but not the game: they can be made on a Mac or on Linux too. There
  the font is Arial, a little wider, so look for cut-off words.
- **With the repo outside the game's folder,** say once where the game is, for every tool:
  `setx SCDASH_LIVE "<your LIVE folder>"`, then open a new PowerShell. For a single run, name the file
  instead: `--p4k <path to Data.p4k>` for `gamedata.py` and `guide.py`, `--profile <path to actionmaps.xml>`
  for `validate_actionmaps.py`.
- **After a patch,** `python tools/guide.py patch` runs the binding check, the list of actions, the
  dashboard's tables, the guide's and the single pages in one go, with the game closed. It changes tracked files in your
  clone: it is my own patch day.

## Behind the scenes

| File | What it is |
| --- | --- |
| `guide_catalog.py` | Makes the dashboard's crafting and blueprint tables from the installed game. |
| `pages.py`, `alone/` | Makes the [pages that open by themselves](../docs/README.md) out of the dashboard's sections. |
| `scguide/`, `sctrade/` | The code behind `guide.py` and `trade.py`. |
| `install.py`, `scinstall/` | What `Install.cmd` runs to set the parts up. |
| `headless.py` | The one place where a browser is started without a window, for the cards and the tests. It starts none if that could disturb your Windows sign-in; `status` says how it stands. |
| `scbot.py` | Not about the game: the guard and the work queue for the way Claude sessions are run in this repo. [`prompts/`](../prompts/README.md) has the guide. |
| `test_*.py`, `*_fixture/`, `*_support.py` | The tests, on invented data. Run one with `python tools/test_<name>.py`; those that open a browser skip while the game runs. |
| `requirements.txt` | Two packages: Pillow for the cards, and zstandard to read `Data.p4k` on Python older than 3.14. |

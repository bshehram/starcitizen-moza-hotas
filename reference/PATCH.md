# After a game patch: the catalog, the checks, the dashboard's tables; reference links (root §7 and §9)

Root [`AGENTS.md`](../AGENTS.md) §7 and §9, moved here word for word on 2027-01-01: a pointer to either of the root file, anywhere in the repo, means this file. Paths in the text are written from the repo root, and "this file" or "this document" in it means the root file as it was: these reference files together.

Where §7 says to update the version "at the top of this `CLAUDE.md`" and "in the folder-layout block", that is now: the catalog's file name and the build line in root `AGENTS.md`, and the tree in [`PROJECT.md`](PROJECT.md).

---

## 7. Refreshing the keybind database

The master catalog is **patch-specific**. When a new Star Citizen version ships, regenerate it and
re-check the profile - both come from the same tool, read the installed game's own files, and need no
internet.

### Easy way (two commands)

`python tools/guide.py patch` runs both, and everything below, in order; the two commands are its first steps.

From the project root:

```sh
python tools/gamedata.py check        # every binding still a real action in the right actionmap? any new ghost defaults?
python tools/gamedata.py catalog    # rewrite reference/SC_KEYBINDS_DATABASE_v<major.minor>.md, remove the old snapshot
```

`python tools/gamedata.py actions` writes the dashboard's list of the game's actions
(`dashboard/data/rig/actions.json`; its schema is in `dashboard/RIG.md`) from the same two
entries, `MOZA.xml` and `dashboard/web/rig/rig.json`; `--check` only says whether it is current.
The dashboard's service runs it by itself at each start when its inputs changed
(`dashboard/AGENTS.md`, "The actions list's start-up step"). All three commands open
`Data.p4k` with read, write and delete sharing (on Windows) and read its directory in 8 MiB pieces
(about 80 MB of memory, under a second).

`catalog` names the file after the build's branch version (`sc-alpha-5.0.0` → `v5.0`), so hotfixes
inside one patch line overwrite the same file. **After it runs, update the version referenced at the
top of this `AGENTS.md`, in the folder-layout block, in §9, in `README.md` and in the two `reference/`
docs** if the name changed.

Requires Python 3 and a zstd decoder - built into Python 3.14+, otherwise `python -m pip install zstandard` (it's in `tools/requirements.txt`). Run from a clone outside the game folder (e.g. on a Mac), the tool can't find `Data.p4k` by itself; set `SCDASH_LIVE` to the game's LIVE folder (one rule for every tool in `tools/`, `gamedata.live_folder`, since 2026-12-25) or pass `--p4k <path>`.

**The dashboard's game tables follow the same patch**, with the game closed:
`python dashboard/reference/build_reference.py` first (its `--check` says whether a table is stale),
then `python tools/guide_catalog.py dashboard`, which writes the dashboard's crafting table
(`dashboard/reference/crafting.json`) from the new build and names each ore as the new `ores.json`
does, and `python tools/guide_catalog.py blueprints`, which writes its blueprint table
(`dashboard/reference/blueprints.json`, one row per player blueprint; about 20 s). Each has `--check`.
An edit to `tools/guide_catalog.py` moves both tables' `_meta.generator` (the tool's own hash), so
after one, run both commands and commit both tables. Then, online,
`python dashboard/reference/build_reference.py --fetch-pay` fetches SCMDB's pay estimates for the new
build into `dashboard/data/reference/pay.json`, which git ignores (nothing of SCMDB's goes into the
repo). It needs `build_reference.py`'s `contracts.json` and `briefs.json` rebuilt first, reads no
archive, and writes nothing while SCMDB
has no dataset for the new build: run it again later. Until then no pay estimate shows, since one
for another build is never used. Last of all, `python tools/pages.py build` makes the pages in `docs/`
from the new tables (commit `docs/`). `python tools/guide.py patch` runs all of the offline steps in this
order, and `patch --online` the fetches ([`tools/AGENTS.md`](../tools/AGENTS.md), `tools/scguide/patch.py`).

### How it works (for future Claude)

1. **Where the data is.** `…\StarCitizen\LIVE\Data.p4k` is a ZIP64 archive (~160 GB, ~1.4 million
   entries) whose entries use CIG's compression method 100 = zstd. The tool reads only the central
   directory at the end of the file (in pieces of at most 8 MiB, stopping once both entries are
   found; no entry over 64 MiB is read), finds two entries by name, and decompresses just those:
   - `Data\Libs\Config\defaultProfile.xml` - every action, its actionmap, its default
     keyboard / mouse / joystick / gamepad bindings and activation mode. Stored as **CryXmlB** (CIG's
     binary XML), which the tool decodes.
   - `Data\Localization\english\global.ini` - `key=value` text; resolves the `@ui_…` label and
     description references.
2. **Version.** Read from `…\LIVE\build_manifest.id` (JSON: `Branch`, `Version`,
   `RequestedP4ChangeNum`, `BuildDateStamp`). The manifest does **not** contain the marketing patch
   number - build `4.10.201.48085` on branch `sc-alpha-4.10.0` was what the launcher called Alpha 4.10.3;
   builds `5.0.205.33738` and `5.0.205.51942` are on branch `sc-alpha-5.0.0`.
3. **Render.** One Markdown table per actionmap, in the game's own order.
4. **Other useful entries in the same archive** (not used by the tool, handy for research):
   `Data\Libs\Config\Mappings\layout_*.xml` are CIG's stock device layouts in the same format as
   `MOZA.xml` (`layout_all_blank.xml` shows the clear syntax), and
   `Data\Scripts\Entities\Vehicles\Implementations\Xml\<ship>.xml` lists each ship's hardpoints - how
   the **[game]** facts in §11 were read.

### Why not starbinder any more

Up to Alpha 4.8 the catalog was downloaded from <https://starbinder.space/>. On 2026-11-20 that
domain was serving a registrar "registration has expired" page, and the author's repository
(<https://github.com/ZOMGbies/starbinder>) had not been pushed to since 2026-05-13. The game files are
the better source anyway: starbinder gave a curated label list grouped by *keyword category*, never the
actionmap or the default bindings - which is exactly the information the stock-default overlaps in §2.5
were hiding in.

## 9. Reference links

- **Local master catalog:** [`reference/SC_KEYBINDS_DATABASE_v5.0.md`](SC_KEYBINDS_DATABASE_v5.0.md)
- **Star Citizen wiki - Controls:** <https://starcitizen.tools/Guide:Controls>
- **Master Modes / IFCS:** <https://starcitizen.tools/Flight_system>
- **ESP (Enhanced Stick Precision):** <https://starcitizen.tools/ESP>
- **Star Citizen Wiki API** - per-ship game-data extract, the source of the **[ref]** facts in §11: `https://api.star-citizen.wiki/api/v2/vehicles/<slug>` (e.g. `anvl-liberator`, `orig-m80`, `drak-golem`)
- **starbinder** - dead (domain expired, see §7); listed for history only: <https://starbinder.space/>

*Last reviewed for Star Citizen Alpha 5.0 - build `5.0.205.51942` (2026-12-24). Update the version stamp and the catalog file when you refresh the database.*

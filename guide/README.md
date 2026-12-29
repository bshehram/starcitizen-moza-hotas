# SC Guide: the whole game, from your own installed copy

SC Guide is one searchable window with what is in Star Citizen: what a ship carries, what a gun does,
what a blueprint needs and which job hands it out, who sells what kind of thing, where an ore is found.
It is built on your PC from the game's own files, so it says what your patch says, not what a wiki said
two patches ago.

[![SC Guide in 24 seconds: from a rifle to its recipe, the jobs that pay out the blueprint, and where the ores are](../videos/clips/guide.gif)](https://www.youtube.com/watch?v=zcAihwiTEnk)

*The picture opens the whole video on YouTube (2:35), with sound.*

**All five videos:** 1. [Setup](https://www.youtube.com/watch?v=DOIdTk7hS5g) · 2. [SC Dashboard](https://www.youtube.com/watch?v=Yn58-8DC-t8) · 3. **SC Guide** · 4. [The bindings](https://www.youtube.com/watch?v=Z76Kw1O0cKo) · 5. [Force feedback](https://www.youtube.com/watch?v=_DNRww_3WU4) · [the playlist](https://www.youtube.com/playlist?list=PLBovFVKs1wcY)

[![A blueprint in SC Guide: the CF-227 Badger Repeater with its recipe, what the quality of each part changes, and the pool it comes from, beside the list of size 2 ship weapons](screenshots/blueprint.png)](screenshots/blueprint.png)

*One blueprint: what goes into it, what the quality of each part changes, and the reward pool it comes from, one
click away from the jobs. Alpha 5.0's data, from the game's own files.*

It works with any gear. You need Windows, Star Citizen and Python; there is no account, no server and
no download.

[![The search in SC Guide: the word "transport" finds 18 names in ships, ship items, gear, missions, reputation and places](screenshots/search.png)](screenshots/search.png)

*The search: one word, every section. Alpha 5.0's data, from the game's own files.*

## What is in it

| Section | What you find |
| --- | --- |
| **Blueprints** | Every blueprint a player can own (1,708 in 5.0): what it makes, what goes into it, what the quality of each input changes, and the jobs that can hand it out |
| **Ores** | Where each ore is found, how good it gets, its scan readings, and what it is used for |
| **Ships** and **Ship items** | Ships with their slots and figures; guns, missiles, shields, power plants, coolers, quantum drives and more |
| **Gear** | Personal weapons and attachments, about 2,700 pieces of armor, about 2,000 of clothing, consumables, tools |
| **Missions** | What each contract asks, what it pays out, and who gives it |
| **Reputation** | The factions, their ranks, and what they lead to |
| **Places** | Stations, cities, outposts and sites, and what is there |
| **Changes** | After a patch: what was added, removed or changed since the build before |
| **Now, Plans, Journal, Hangar, Notes** | Your own record, if you keep one ([below](#your-own-record)) |

*Ctrl K* searches everything. Every record links to the ones it touches: from an ore to the blueprints
that use it, from there to the job that hands one out. A thing the game's files don't settle is said to
be unknown, never guessed.

## Build it

The quick way is `Install.cmd`: [the front page's quick start](../README.md#quick-start). The steps below are the
same thing by hand.

After the quick way, the guide is in the Start menu, under *SC MOZA*, and the repo's folder is
`%LOCALAPPDATA%\Programs\starcitizen-moza-hotas`.

First [get the repo and Python](../README.md#first-the-repo-for-everything-but-the-bare-profile). Then, with
the game **closed**, from the repo's folder:

```powershell
python tools/guide.py kb build      # read the installed game: about two minutes
python tools/guide.py build         # make the guide from it: under a minute
python tools/guide_window.py open   # open it in a window of its own
```

`kb build` reads the game's `Data.p4k` and changes nothing in it; it refuses to run while the game does.
With the repo outside the game's folder, say once where the game is, then open a new PowerShell:
`setx SCDASH_LIVE "C:\Program Files\Roberts Space Industries\StarCitizen\LIVE"`.
Both commands print notes as they go (`UNJOINED ... kept as words`): those are normal. The last line should
read `check: app data current`.

The window is Microsoft Edge (or Chrome) without tabs. For a shortcut on your Desktop, open the guide first, then:

```powershell
python tools/guide_window.py shortcut --desktop
```

`open --side` opens a second window for a side monitor.

## After a game patch

Set up with `Install.cmd`? In the Start menu, *SC MOZA*, *Setup*, *Repair* does this for you. By hand: with the
game closed, run the two builds again. `python tools/guide.py kb diff --report` then says what
the patch changed, and *Changes* shows it in the guide after one more `build`.

(`python tools/guide.py patch` is my own patch day: it also checks the binding profile and rebuilds the
repo's tracked tables, so it changes files in your clone. You don't need it for the guide.)

## Your own record

The guide can also hold your side of the game: what you are after, a journal of your sessions, your
ships and what is stored where, notes. The record is a folder of JSON files, `guide/data/user/`, which
git ignores. There is no editor for it: I have Claude Code write mine after each session. An invented
example with every kind of file is in `tools/scguide_fixture/user/`. Without a record these pages are
empty and the rest works the same.

## Where things are

- `guide/app/` is the app itself: plain HTML, CSS and JavaScript, no libraries.
- `guide/data/` is everything built on your PC, about 140 MB. Git ignores it, so none of the game's data
  is in this repo, and nothing of yours either. Delete the folder and you are back at the start; a record in
  `guide/data/user/` goes with it.
- The commands are described in [`tools/`](../tools/README.md).

The game's names, texts and figures belong to Cloud Imperium Games. This guide is unofficial and fan-made.

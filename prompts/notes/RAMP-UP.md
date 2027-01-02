# Ramping up: the commands, and what waits

`SCBOT.md`, *Ramping up*, is the rule. This file has the commands that keep a ramp-up under
40,000 tokens of the lead's context, and says what is read later, when the work touches it.
Written on 2027-01-01, when a ramp-up by the earlier rule (every preference file, then
two memory files of 167,000 and 67,000 characters whole) took a session from 188,250 tokens to
402,675. The memory notes were rewritten short the same evening (89 notes, the longest under
10,000 characters), so any one of them can be read whole.

## At the start, in one parallel batch

Run from the repo root. The figures are rough tokens; the whole batch is about 15,000.

| What it tells you | How | About |
| --- | --- | --- |
| What the last session left | Read the `STATE.md` the guard's start notice names, when it names one | 4,000 |
| My objectives, and the next step | the objectives command below | 1,500 |
| The goal I'm on | Read the one memory file the index marks as current for the objective in progress. | 2,000 |
| The store, the tables, the installed build | `python tools/guide.py status` (its first line is the build: compare it with the build `AGENTS.md` names) | 500 |
| The tree and the last changes | `git status --short` and `git log -15 --oneline` | 800 |
| Is the profile valid for the build | `python tools/gamedata.py check \| tail -n 12` (it reads `Data.p4k`: leave it out while the game runs, and say so) | 400 |
| Does the game hold what `MOZA.xml` declares | `python tools/validate_actionmaps.py \| tail -n 12` | 400 |
| Tasks open or handed over | `python tools/scbot.py queue list` | 500 |
| Game sessions since the journal | the journal command below, then `python dashboard/scdash.py timeline --list --since <that day>` | 800 |
| Joysticks in the right order | `python dashboard/scdash.py timeline \| head -n 12` (the header's PASS or FAIL) | 300 |

The objectives (never read `guide/data/user/state.json` whole: it is about 100,000 characters):

```sh
python -c "import json;[print(o['n'],o['status'],'|',o['title'],'|',o.get('next_step') or '','|',o.get('plan') or '') for o in sorted(json.load(open('guide/data/user/state.json',encoding='utf-8'))['objectives'],key=lambda o:o['n']) if o['status']!='done']"
```

The journal's last `session` entry (the newest day file, and that entry's start and end):

```sh
python -c "import json,glob;f=sorted(glob.glob('guide/data/user/journal/*/*.json'))[-1];s=[e for e in json.load(open(f,encoding='utf-8'))['entries'] if e['kind']=='session'];print(f,s[-1]['start'],s[-1]['end'],s[-1]['title']) if s else print(f,'no session entry')"
```

If that newest day has no session entry, look at the day before. Is the game running:
`Get-Process StarCitizen` (then `Game.log` is a session in progress: report it, write nothing up).

## When a game session is new: one Worker

A log check reads a lot (a session's log is megabytes; the markers to look for are in memory
`sc-game-log-reading`), so the lead does not do it. Add a task, and give a
Worker this brief: the routine *"Check the logs."* in `prompts/notes/SCBOT-ROUTINES.md`, the
sessions to read (from the list above), the claim on `guide/data/user/` and on the memory files
it will write, and a report of at most ten lines: where the user went, ships, notices that
matter, deaths and crashes, what the evidence cannot show, what it wrote. Spot-check two of its
claims against `python dashboard/scdash.py timeline <session>` filtered with `grep`. About 2,000
tokens of the lead's context.

## What waits until the work touches it

| Not read at the start | Open it when |
| --- | --- |
| The preference files (memory type `feedback` or `user`) | you are about to plan, recommend or change something in that file's area and the index line or `SCBOT.md` leaves the case open. Read that one file. |
| The `sc-facts-*` notes (mining, contracts, claims, Nyx I and so on) | you need a game fact: the index says which one; read that one. |
| `sc-game-log-reading`, `sc-game-log-ids` | you, not a Worker, have to read a raw log, or to name a location or a ship id in it. |
| `sc-screenshots`, `sc-guide-project`, `sc-datacore-reading`, `sc-community-tools` | the work is screenshots, the Guide's tool, the game's records, or a community source. |
| Other goals' files, project files (`sc-dashboard-project` and the like) | the user turns to that goal or project. |
| `prompts/notes/SCBOT-ROUTINES.md` | you start one of the routines. |
| A folder's `AGENTS.md` | you work in that folder. Opening any file there with Read loads it; look things up with `grep` and `sed -n` when you only need a line. |

## The report

Brief, in this order: where the user is on the *Now* list and the next step; what changed since
the store was last updated; what waits on them (a test in a ship, a decision); what looks off.
No summary of the docs. Say which of the checks above you left out and why (the game running).

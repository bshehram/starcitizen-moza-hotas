# Stream Deck: two more pages for StarDeck

[StarDeck](https://marketplace.elgato.com/product/stardeck-ec239717-dbbe-4025-8c21-82dfd967f738) is Cloud Imperium Games' own Stream Deck plugin. It has no key for the
camera zoom (which needs **F4 held** with the numpad) and none for the power pips. This folder adds both, as two pages
beside StarDeck's own, made to look like them.

**Where it stands (January 1, 2027):** on my deck, not yet tried in the game.

It is made for one device, my **Stream Deck + XL** (36 keys, 6 dials), and for StarDeck 1.0's profile for it, "StarDeck
Plus XL". Another Stream Deck has another grid, so its layout would have to be written first.

## What you get

On the SHIP, WEP and IFCS pages, two tabs in the empty keys of the top row, and a zoom dial:

| New | What it does |
| --- | --- |
| **PIPS** tab | Opens the power page |
| **CAM** tab | Opens the camera page |
| **Dial 5, CAM ZOOM** | Turn: zoom the outside camera. Push: reset the camera |

**PIPS, the power page**

| Keys | What they do |
| --- | --- |
| **WPN, THR, SHLD** with **+** and **−** | One pip more or less for the weapons, thrusters or shields; keeps going while held |
| **MAX** and **MIN** | All or the least power, while you hold the key. A quick press is one pip, as on the keyboard |
| **RESET** | Back to even |
| The bottom row | StarDeck's own on / off switches for the three, and a lamp each for the power plant, coolers, life support and sensors |
| **Dials 1, 2, 3** | Weapons, thrusters, shields. Turn: pips. Push: on / off |

Radar, life support and coolers can't be turned up or down: the game has no command for it. Their lamps only show on or off.

**CAM, the camera page**

| Keys | What they do |
| --- | --- |
| **CAM +** and **CAM −** | Zoom the outside camera |
| **RESET** | The camera back to its default |
| **VIEW 1, 2, 3** | A short press goes to the saved view, a long press saves it |
| **CLEAR** | Held: forgets the saved views |
| **X, Y, Z** with **+** and **−** | Move the point the camera looks at, while held. Also on dials 1 to 3 |
| **VIEW** | Cockpit, outside, in turn |

**If a key shows a warning mark,** it was not pressed, or was let go early: the game was not the window in front, or Alt
or F4 was down on your keyboard. And while you hold **MIN** or **−**, don't press F4 on the keyboard: together they are Alt + F4, which closes
the game.

Changing to mining, salvage or scanning, or getting up, takes the deck off these pages, because StarDeck turns its
pages with what you do.

## What it is made of

- **SC Keys** (`plugin/`), a small Stream Deck plugin in Rust that presses the game's own keyboard keys. It presses
  them only while Star Citizen is the window in front, never F4 together with Alt (which would close the game), and lets
  go of everything when you leave the page or the game. It uses three open-source Rust libraries: `tungstenite`,
  `serde_json` and `windows-sys`, each under MIT or Apache-2.0.
- **`layout.py`**, which writes the two pages into the Stream Deck app's profile, and takes them out again.

Nothing in StarDeck itself is changed, nor in the game or its bindings.

## Putting it on the deck

There is no download: you build it on your own PC, with [Python 3](https://www.python.org/) and
[Rust](https://rustup.rs/). **Close the game and quit the Stream Deck app first** (right-click its icon by the clock).
From the repo's root folder:

1. `python deck/plugin/package.py` builds the plugin into `deck/plugin/dist/`.
2. Copy the folder `com.scmoza.sckeys.sdPlugin` from there into `%APPDATA%\Elgato\StreamDeck\Plugins\`.
3. `python deck/layout.py check` lists what would be written and changes nothing.
4. `python deck/layout.py apply` backs up your whole StarDeck profile, then adds the pages.
5. Start the Stream Deck app again.

**To take it out:** quit the app, run `python deck/layout.py remove`, and delete the plugin's folder. Only our pages and keys
go; whatever else you changed in the app stays. `python deck/layout.py undo` is one step back instead: the whole profile as it
was before the last `apply` or `remove`.

`apply`, `undo` and `remove` refuse to run while the app or the game is open, and never write over a key you put there yourself. The
backups stay in `deck/data/`, on your PC only.

Everything else here: [the front page](../README.md).

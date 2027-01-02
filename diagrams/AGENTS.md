# `diagrams/`: MOZA's numbered art

The manufacturer's button-number diagrams of the three devices. For people, with the button tables: [`README.md`](README.md).

- **Source art: read-only.** The cards and the dashboard's rig reference are cut from these PNGs: deleting or cropping one breaks both.
- **The numbers are MOZA's own, inside the art.** None is placed or relabeled by hand: the generator only crops and recolors.
- **The crop boxes and the disc names are in `tools/regen_cards.py`** (`CARD_ART`, `VIEWS`, `DISCS`, `FINGERPRINTS`). Only new device art from MOZA changes them: then update the crops, read every disc name again (`python tools/regen_cards.py --sheets <a folder outside the repo>`) and rebuild.

Which control a number is: `../reference/CONTROLS.md` (root §3). The devices and the joystick order: `../reference/HARDWARE.md` (root §1). How the art becomes cards: `../reference/CARDS-AND-RIG.md` (root §8).

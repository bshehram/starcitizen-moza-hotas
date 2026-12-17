"""sctrade: the trade-data reader behind `tools/trade.py` (plan T931).

It reads three open community sources of Star Citizen commodity prices, kept in a git-ignored
cache (`guide/data/ref/trade/`), and works out its own answers from them:

- `SCTT`: sc-trade.tools' open crowd-sourced listings (raw player reports) and its open lists
  (places, shops, commodities, ships);
- `UEX`: UEX's open API (its price table, commodities with the legality flag, terminals);
- `CD`: SC CargoDeck's open player reports.

Modules: `cache` (the cache folder), `sources` (each source's rows -> reports), `names` (names and
what the user types), `game` (the game's tables and the user's store, read only), `model` (merge,
the misread filter, the figures), `render` (text and JSON for prices, find, list, status). Stage B
adds `routes` and `render_routes`, stage C `fetch` (the only module that may import a network
module). Standard library only.

Every figure in the tests, the fixture and the docs is invented: the sources' terms forbid
reproducing their data, and the repo is public.
"""

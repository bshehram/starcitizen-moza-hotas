"""SC Guide: the pages of ship_components, ship_weapons, fps_weapons, armor, clothing, tools and consumables (plan T854 stage C3 part A, second half).

Each table's page is declared here with `display.decl(...)` in the form display.py uses, and the table is taken
out of `display.PENDING` (`D.PENDING.discard('<table>')`) once its declaration passes the R-C8 check on the real
tables. display.py imports this module at its end.
"""
from scguide import display as D  # noqa: F401

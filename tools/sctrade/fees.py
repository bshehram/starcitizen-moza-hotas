"""The kiosk's fee for loading or unloading a stored ship by itself, an estimate (T1079).

The game's files state the figures (`GlobalShopCommodityParams`, build 5.0.205.33738 [game, read by T1072]): a base,
and a figure for each box by its size. That one order's fee is the base plus the sum over its boxes is inferred, and
the one trade it could be held against does not fit it (T1084; Dec 17, 2026, on 4.10): 62 SCU of Beryl in 31 boxes of 2
took the price and 2,595 off the balance, where this gives 1,855 for that end; the auto-loaded sale of the same boxes paid
its logged price whole, with no fee seen at that moment [seen, the log and the balance]. 5.0's kiosks are still to be
compared. So every figure made here is said as a rough estimate, stands beside a profit and is never taken off it. CargoDeck's own fees are another estimate, its own, and stay as it gives them."""

BASE = 150
PER_BOX = {1: 30, 2: 55, 4: 100, 8: 190, 16: 360, 24: 495, 32: 680}


def pack(scu, largest):
    """The fewest boxes for `scu` whole SCU, the largest first, none over `largest`: [[size, count]], largest first.
    None when the load or the largest box is not known."""
    if not isinstance(scu, (int, float)) or not isinstance(largest, (int, float)) or isinstance(largest, bool) or scu < 1 or largest < 1:
        return None
    left, out = int(scu), []
    for size in sorted((s for s in PER_BOX if s <= largest), reverse=True):
        n, left = divmod(left, size)
        if n:
            out.append([size, n])
    return out


def loading_fee(scu, largest):
    """One end's fee, est.: the base and each box's figure; None when unknown."""
    boxes = pack(scu, largest)
    return None if boxes is None else BASE + sum(PER_BOX[size] * n for size, n in boxes)


def trip(scu, buy_box, sell_box, auto=(True, True)):
    """Both ends of one load: {"buy", "sell", "total", "box"}. `buy_box`, `sell_box`: the largest box that end takes (of
    the commodity's sizes and the ship's); the load keeps the boxes it was bought in, so both ends count the smaller of
    the two. `auto` is each end's auto-load mark: an end loaded by hand costs nothing, an end not marked either way is
    counted as one that loads by itself. `total` is None, never a guess, when an end's fee is."""
    known = [b for b in (buy_box, sell_box) if b]
    box = min(known) if known else None
    ends = [0 if a is False else loading_fee(scu, box) for a in auto]
    return {"buy": ends[0], "sell": ends[1], "total": None if None in ends else sum(ends), "box": box}


def whole(trips):
    """The fees of a row of one or two legs together, or None when one is not known."""
    totals = [t["total"] for t in trips]
    return None if not totals or None in totals else sum(totals)

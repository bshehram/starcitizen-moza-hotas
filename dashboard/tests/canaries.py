"""Where an invented secret still is in this process: for the tests of the readers of the game's files
(review T1057 F1; the probe's own walk)."""
import gc
import types


def holders(secret):
    """What in this process refers to a str or bytes that holds `secret`, as short texts: every object
    the collector tracks, and from them every container it does not (a dict of plain strings). Frames
    that run, and a container whose one such value is the very object handed in (the caller's own
    variable, a constant), are left out; so build `secret` at run time and hand in that one object."""
    raw = secret.encode("utf-8")
    gc.collect()
    hits, seen, stack = [], set(), gc.get_objects()
    mine = {id(stack), id(seen), id(hits)}
    while stack:
        o = stack.pop()
        if id(o) in seen or id(o) in mine or isinstance(o, types.FrameType):
            continue
        seen.add(id(o))
        if isinstance(o, (str, bytes, int, float)):
            continue
        for r in gc.get_referents(o):
            if isinstance(r, str) and secret in r or isinstance(r, (bytes, bytearray)) and raw in r:
                if r is not secret:
                    hits.append("%s %s" % (type(o).__name__, [k for k, v in o.items() if v is r][:1]
                                           if isinstance(o, dict) else ""))
            elif not isinstance(r, (str, bytes, int, float)) and id(r) not in seen:
                stack.append(r)
    return hits

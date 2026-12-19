"""A frame as the game sends it over the wire, for the tests that feed the real bridge programs a capture
(`scbridge dump`, `scbridge-mock --replay`): proto3 bytes in CIG's capture framing. Only the tests write
them; nothing in the dashboard reads or writes protobuf (plan T1009 stage S7).

- `encode(layout, type, tree)`: the bytes of `tree` (a dict by field name, enums by ordinal), as protobuf
  writes them: a field without presence only when it is not its default.
- `capture(records)`: each record its length as a varint, then its bytes (scsdk/bridge `dump.rs`).
"""
import math
import struct

import scdash_testlib as lib  # noqa: F401 - puts dashboard/ on sys.path

from scdash import telemetry_layout as T


def varint(v):
    v &= (1 << 64) - 1
    out = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        out.append(b | (0x80 if v else 0))
        if not v:
            return bytes(out)


def _key(no, wt):
    return varint(no << 3 | wt)


def _scalar(t, v):
    """(wire type, payload) of one value."""
    if t == T.T_FLOAT:
        return 5, struct.pack("<f", v)
    if t == T.T_DOUBLE:
        return 1, struct.pack("<d", v)
    if t in (T.T_FIXED32, T.T_SFIXED32):
        return 5, struct.pack("<I" if t == T.T_FIXED32 else "<i", v)
    if t in (T.T_FIXED64, T.T_SFIXED64):
        return 1, struct.pack("<Q" if t == T.T_FIXED64 else "<q", v)
    if t in (T.T_SINT32, T.T_SINT64):
        return 0, varint((v << 1) ^ (v >> 63))
    if t == T.T_BOOL:
        return 0, varint(1 if v else 0)
    return 0, varint(v)


def _is_default(f, v):
    if f.type in (T.T_FLOAT, T.T_DOUBLE):
        return v == 0.0 and not math.isnan(v)
    return v in (0, False, "", b"")


def encode(lay, mname, tree):
    out = bytearray()
    for f in lay.messages[mname].values():
        if f.name not in tree:
            continue
        v = tree[f.name]
        if f.repeated:
            if not v:
                continue
            if f.type in (T.T_MESSAGE, T.T_STRING, T.T_BYTES):
                for item in v:
                    data = encode(lay, f.type_name, item) if f.type == T.T_MESSAGE else (
                        item.encode("utf-8") if isinstance(item, str) else item)
                    out += _key(f.number, 2) + varint(len(data)) + data
            else:
                data = b"".join(_scalar(f.type, x)[1] for x in v)
                out += _key(f.number, 2) + varint(len(data)) + data
            continue
        presence = f.optional or f.oneof is not None or f.type == T.T_MESSAGE
        if not presence and _is_default(f, v):
            continue
        if f.type == T.T_MESSAGE:
            data = encode(lay, f.type_name, v)
            out += _key(f.number, 2) + varint(len(data)) + data
        elif f.type in (T.T_STRING, T.T_BYTES):
            data = v.encode("utf-8") if isinstance(v, str) else v
            out += _key(f.number, 2) + varint(len(data)) + data
        else:
            wt, data = _scalar(f.type, v)
            out += _key(f.number, wt) + data
    return bytes(out)


def capture(records):
    return b"".join(varint(len(r)) + r for r in records)

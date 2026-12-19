"""The layout of the stream's messages, from the line `scbridge layout` prints (plan T1009 4.2).

The bridge on CIG's SDK (`scsdk/bin/scbridge.exe`) prints each frame as proto3 JSON: every field
without presence printed (a zero is `0`), enums by their full names. The rules, the views and the
records downstream read the sparse tree our own decoder gave until stage S7 took it out (Dec 19, 2026;
git tag `own-telemetry-reader`): a field
at its default absent, an enum by its short name, a float rounded to float32's precision. Telling
an enum from a string, or a zero that was sent (an `optional` field) from a default, needs the
layout, and Python must not grow a proto parser of its own, so the bridge prints it
(`scbridge layout`, made from the same descriptor its frames are printed from). This module turns
that line into the tables `telemetry_readings.Readings` compiles against (`.messages`, `.enums`,
`.hash`), and `sparse()` turns a printed frame into that sparse tree.

Standard library only; it opens nothing and starts nothing.

Copyright (c) 2026 archelium (support@archelium.com) for the part marked "From CSR" below,
used under the MIT License (see dashboard/THIRD_PARTY_NOTICES). Everything else in this file is
this project's own.
"""
import base64
import binascii
import math
import re
import struct
from collections import namedtuple

# From CSR sc_telemetry.py lines 66-73: protobuf's FieldDescriptorProto.Type numbers
# [protobuf]. Unchanged values.
T_DOUBLE, T_FLOAT, T_INT64, T_UINT64, T_INT32 = 1, 2, 3, 4, 5
T_FIXED64, T_FIXED32, T_BOOL, T_STRING, T_GROUP = 6, 7, 8, 9, 10
T_MESSAGE, T_BYTES, T_UINT32, T_ENUM = 11, 12, 13, 14
T_SFIXED32, T_SFIXED64, T_SINT32, T_SINT64 = 15, 16, 17, 18
TYPE_NAMES = {T_DOUBLE: "double", T_FLOAT: "float", T_INT64: "int64", T_UINT64: "uint64",
              T_INT32: "int32", T_FIXED64: "fixed64", T_FIXED32: "fixed32", T_BOOL: "bool",
              T_STRING: "string", T_GROUP: "group", T_MESSAGE: "message", T_BYTES: "bytes",
              T_UINT32: "uint32", T_ENUM: "enum", T_SFIXED32: "sfixed32",
              T_SFIXED64: "sfixed64", T_SINT32: "sint32", T_SINT64: "sint64"}
LEN_TYPES = {T_STRING, T_BYTES, T_MESSAGE}

# One field of a message. `optional` is proto3's explicit presence (FieldDescriptorProto
# field 17); `oneof` the index of its oneof, or None.
Field = namedtuple("Field", "name number type type_name repeated optional oneof")

SCHEMA = "sc.game.telemetry.v1"     # the package the bridge is pinned to
MAX_MESSAGES = 512                  # messages (and, apart, enums) one layout may hold
MAX_FIELDS = 256                    # fields of one message (and values of one enum)
MAX_TEXT = 64 * 1024                # characters of every name, type word and value name together
MAX_DEPTH = 32                      # nesting sparse() follows (the real schema nests 6 deep)
MAX_STRING = 1024                   # a string is cut to this many characters, as the old decoder does
NON_FINITE = {"NaN": None, "Infinity": None, "-Infinity": None}   # proto3 JSON's words: None, as the old decoder
TYPE_NUMBERS = {name: no for no, name in TYPE_NAMES.items() if no != T_GROUP}
_FLOATS = (T_FLOAT, T_DOUBLE)
_INTS = tuple(no for no in TYPE_NUMBERS.values()
              if no not in _FLOATS + (T_BOOL, T_STRING, T_BYTES, T_MESSAGE, T_ENUM))


def enum_prefix(enum_name):
    """The value prefix protobuf's style guide gives an enum: AnnunciatorState ->
    ANNUNCIATOR_STATE_ (my own rule; CSR strips the longest common prefix instead)."""
    return re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", enum_name).upper() + "_"


def _simple(full_name):
    return full_name.rsplit(".", 1)[-1]


def _short_names(enum_full_name, values):
    """{number: short value name}: the enum's own prefix taken off, all or nothing, exactly as
    the old decoder did it (a value that would be left empty keeps the prefix)."""
    prefix = enum_prefix(_simple(enum_full_name))
    if values and all(n.startswith(prefix) and len(n) > len(prefix) for n in values.values()):
        return {k: n[len(prefix):] for k, n in values.items()}
    return dict(values)


def _is_int(v):
    return isinstance(v, int) and not isinstance(v, bool)


def _is_number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


class Layout:
    """The messages and enums of the stream as `scbridge layout` printed them.

    `.messages`: {full name: {number: Field}}, `Field.type` a protobuf type number (the
    T_* above); `.enums`: {full name: {number: short value name}}; `.full_enums`: the same
    with the full value names; `.hash`: the bridge's 16 hex digits of its descriptor set;
    `.frame` and `.contract`: the full names of the frame's and the tracked contract's messages.
    Built with `from_line()`, which never raises."""

    def __init__(self, schema, layout_hash, frame, contract, messages, full_enums):
        self.schema = schema
        self.hash = layout_hash
        self.frame = frame
        self.contract = contract
        self.messages = messages
        self.full_enums = full_enums
        self.enums = {name: _short_names(name, vals) for name, vals in full_enums.items()}
        # Lookups for sparse(): fields by name, and enum numbers by full value name.
        self._by_name = {m: {f.name: f for f in table.values()} for m, table in messages.items()}
        self._numbers = {name: {v: k for k, v in vals.items()} for name, vals in full_enums.items()}

    # -- building ----------------------------------------------------------

    @classmethod
    def from_line(cls, obj):
        """A Layout from the parsed `layout` line, or None for anything that is not the shape of
        plan 4.2 or passes a bound (MAX_MESSAGES, MAX_FIELDS, MAX_TEXT). Never raises."""
        try:
            return cls._from_line(obj)
        except Exception:                         # noqa: BLE001 - a bad line is no layout, never a fault
            return None

    @classmethod
    def _from_line(cls, obj):
        if not isinstance(obj, dict) or obj.get("t") != "layout":
            return None
        names = [obj.get("schema"), obj.get("hash"), obj.get("frame"), obj.get("contract")]
        if not all(isinstance(s, str) and s for s in names):
            return None
        schema, layout_hash, frame, contract = names
        raw_messages, raw_enums = obj.get("messages"), obj.get("enums")
        if not isinstance(raw_messages, dict) or not isinstance(raw_enums, dict):
            return None
        if len(raw_messages) > MAX_MESSAGES or len(raw_enums) > MAX_MESSAGES:
            return None
        text = [sum(len(s) for s in names)]

        def count(s):
            text[0] += len(s)
            if text[0] > MAX_TEXT:
                raise ValueError("layout text over its bound")

        messages = {}
        for mname, fields in raw_messages.items():
            if not isinstance(mname, str) or not mname or not isinstance(fields, list) or len(fields) > MAX_FIELDS:
                return None
            count(mname)
            table = {}
            for f in fields:
                built = cls._field(f, count)
                if built is None or built.number in table:
                    return None
                table[built.number] = built
            messages[mname] = table
        full_enums = {}
        for ename, values in raw_enums.items():
            if not isinstance(ename, str) or not ename or not isinstance(values, dict) or len(values) > MAX_FIELDS:
                return None
            count(ename)
            vals = {}
            for k, v in values.items():
                if not isinstance(k, str) or not isinstance(v, str) or not v:
                    return None
                number = int(k)                   # "0", "-1"; anything else raises: no layout
                if str(number) != k.strip() or not -(1 << 31) <= number < (1 << 31):
                    return None
                count(v)
                vals[number] = v
            full_enums[ename] = vals
        if frame not in messages or contract not in messages:
            return None
        for table in messages.values():           # every type a field names is in the layout
            for f in table.values():
                if f.type == T_MESSAGE and f.type_name not in messages:
                    return None
                if f.type == T_ENUM and f.type_name not in full_enums:
                    return None
        return cls(schema, layout_hash, frame, contract, messages, full_enums)

    @staticmethod
    def _field(f, count):
        if not isinstance(f, dict):
            return None
        name, number, word, tname = f.get("name"), f.get("number"), f.get("type"), f.get("type_name")
        repeated, optional, oneof = f.get("repeated"), f.get("optional"), f.get("oneof")
        if not isinstance(name, str) or not name or not _is_int(number) or not 0 < number < (1 << 29):
            return None
        if word not in TYPE_NUMBERS or not isinstance(tname, str):
            return None
        if not isinstance(repeated, bool) or not isinstance(optional, bool):
            return None
        if oneof is not None and not (_is_int(oneof) and 0 <= oneof < MAX_FIELDS):
            return None
        ftype = TYPE_NUMBERS[word]
        if (ftype in (T_MESSAGE, T_ENUM)) != bool(tname):
            return None
        count(name)
        count(tname)
        return Field(name, number, ftype, tname, repeated, optional, oneof)

    # -- the sparse form -----------------------------------------------------

    def sparse(self, tree, message=None):
        """The printed frame `tree` (or a printed message of type `message`) in the form the old
        decoder gave for the same bytes (plan 4.2's table): a field without presence at its
        default absent; an `optional` or oneof field kept; an enum by its short name; a float
        rounded to float32's precision; proto3 JSON's "NaN" and "Infinity" None; a string cut to
        MAX_STRING; a present sub-message kept, also when nothing is left in it; an empty repeated
        field absent; a key the layout does not know kept. A node of the wrong shape is kept as it
        is, and nesting past MAX_DEPTH is not followed. Never raises; never changes `tree`."""
        try:
            return self._message(tree, message or self.frame, 0)
        except Exception:                         # noqa: BLE001 - the form must never take the caller down
            return tree

    def _message(self, node, mname, depth):
        table = self._by_name.get(mname)
        if not isinstance(node, dict) or table is None or depth > MAX_DEPTH:
            return node
        out = {}
        for key, value in node.items():
            f = table.get(key)
            if f is None:
                out[key] = value                  # a key the layout does not know: kept as it is
                continue
            if f.repeated:
                if isinstance(value, list):
                    if value:
                        out[key] = [self._value(f, v, depth) for v in value]
                    continue                      # an empty repeated field: absent
                out[key] = value                  # the wrong shape: kept
                continue
            presence = f.optional or f.oneof is not None or f.type == T_MESSAGE
            if not presence and self._is_default(f, value):
                continue
            out[key] = self._value(f, value, depth)
        return out

    def _is_default(self, f, value):
        t = f.type
        if t == T_BOOL:
            return value is False
        if t == T_STRING or t == T_BYTES:
            return value == ""
        if t == T_ENUM:
            if _is_int(value):
                return value == 0
            return isinstance(value, str) and self._numbers.get(f.type_name, {}).get(value) == 0
        return _is_number(value) and value == 0

    def _value(self, f, v, depth):
        t = f.type
        if t == T_MESSAGE:
            return self._message(v, f.type_name, depth + 1)
        if t == T_ENUM:
            return self._enum(f.type_name, v)
        if t in _FLOATS:
            if isinstance(v, str):
                return NON_FINITE.get(v, v) if v in NON_FINITE else v
            if not _is_number(v):
                return v
            x = float(v)
            if not math.isfinite(x):
                return None
            if t == T_DOUBLE:
                return x
            try:
                x = struct.unpack("<f", struct.pack("<f", x))[0]   # the float32 the text stands for
            except (OverflowError, struct.error):
                return None                       # past float32's range: an infinity, None as the old decoder gives
            return float("%.7g" % x)
        if t == T_STRING:
            return v[:MAX_STRING] if isinstance(v, str) else v
        if t == T_BYTES:
            return self._bytes(v)
        return v                                  # integers and bools as printed

    def _enum(self, ename, v):
        if isinstance(v, str):
            number = self._numbers.get(ename, {}).get(v)
            if number is not None:
                return self.enums[ename][number]
            prefix = enum_prefix(_simple(ename))
            return v[len(prefix):] if v.startswith(prefix) and len(v) > len(prefix) else v
        if _is_int(v):
            return self.enums.get(ename, {}).get(v, v)   # an ordinal the layout does not know: as it is
        return v

    @staticmethod
    def _bytes(v):
        """proto3 JSON's base64 as the old decoder showed bytes: hex up to 32 bytes, else a count."""
        if not isinstance(v, str):
            return v
        try:
            b = base64.b64decode(v.encode("ascii"), validate=True)
        except (binascii.Error, ValueError, UnicodeEncodeError):
            try:
                b = base64.urlsafe_b64decode(v.encode("ascii") + b"=" * (-len(v) % 4))
            except (binascii.Error, ValueError, UnicodeEncodeError):
                return v
        return b.hex() if len(b) <= 32 else "<%d bytes>" % len(b)

    def field_type(self, mname, name):
        """The full type name of field `name` of message `mname`, or None."""
        f = self._by_name.get(mname, {}).get(name)
        return f.type_name if f is not None and f.type_name else None

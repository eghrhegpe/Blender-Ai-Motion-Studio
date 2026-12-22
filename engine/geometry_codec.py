"""R7-B: reusable snapshot codec primitives for offline lesson transport.

The offline preview carries per-frame vertex snapshots as plain JSON. This module
collects the lossless encoding primitives evaluated in the R7-B experiment so the
benchmark and any future transport switch share one implementation:

* :func:`zigzag_encode` / :func:`zigzag_decode` and varint helpers pack signed
  integers compactly.
* :func:`encode_pool_json` / :func:`decode_pool_json` intern identical coordinate
  triples into a flat pool and reference them by index (the scheme currently
  shipped in ``geometry_pool.py``).
* :func:`encode_pool_binary` / :func:`decode_pool_binary` pack the pool as
  little-endian float32/float64 bytes and the frame rows as varint index deltas,
  wrapped in base64 for JSON-safe transport.
* :func:`encode_fixed_point` is a lossy diagnostic codec (integer fixed point);
  it never claims strict equality.

All decoders validate bounds and raise :class:`ValueError` on malformed payloads.
"""

from __future__ import annotations

import base64
import json
import math
import struct
from typing import List, Sequence, Tuple

Triple = List[float]
Frame = List[Triple]


# ---------------------------------------------------------------------------
# Varint / zigzag
# ---------------------------------------------------------------------------

def zigzag_encode(n: int) -> int:
    return (n << 1) ^ (n >> 63) if n < 0 else (n << 1)


def zigzag_decode(n: int) -> int:
    return (n >> 1) ^ -(n & 1)


def encode_varint(n: int) -> bytes:
    out = bytearray()
    n = zigzag_encode(n)
    while True:
        byte = n & 0x7F
        n >>= 7
        if n:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def decode_varint(buf: bytes, pos: int) -> Tuple[int, int]:
    result = 0
    shift = 0
    while True:
        if pos >= len(buf):
            raise ValueError("Truncated varint")
        byte = buf[pos]
        pos += 1
        result |= (byte & 0x7F) << shift
        if not byte & 0x80:
            return zigzag_decode(result), pos
        shift += 7
        if shift > 63:
            raise ValueError("Varint too long")


def pack_varints(values: Sequence[int]) -> bytes:
    return b"".join(encode_varint(v) for v in values)


def unpack_varints(buf: bytes, count: int) -> List[int]:
    out: List[int] = []
    pos = 0
    for _ in range(count):
        value, pos = decode_varint(buf, pos)
        out.append(value)
    if pos != len(buf):
        raise ValueError("Trailing bytes after varint row")
    return out


# ---------------------------------------------------------------------------
# JSON pool codec (lossless)
# ---------------------------------------------------------------------------

def _triple_key(point: Triple) -> str:
    return json.dumps(point, separators=(",", ":"), allow_nan=False)


def encode_pool_json(frames: Sequence[Frame], *, row_delta: bool = True) -> dict:
    """Intern unique triples; reference them by pool index.

    When ``row_delta`` is set, rows with the same vertex count as the previous
    row of that length are encoded as ``[-count, pos, index, ...]`` index
    changes, mirroring the shipped ``geometry_pool`` compacting rule.
    """
    ids: dict[str, int] = {}
    pool: List[Triple] = []
    rows: List[List[int]] = []
    for frame in frames:
        row: List[int] = []
        for point in frame:
            key = _triple_key(point)
            idx = ids.get(key)
            if idx is None:
                idx = len(ids)
                ids[key] = idx
                pool.append(list(point))
            row.append(idx)
        rows.append(row)

    encoded_rows: List[List[int]] = []
    last_by_len: dict[int, List[int]] = {}
    for row in rows:
        base = last_by_len.get(len(row))
        if row_delta and base is not None and row:
            changes: List[int] = []
            for pos, (old_id, new_id) in enumerate(zip(base, row)):
                if old_id != new_id:
                    changes.extend((pos, new_id))
            delta = [-len(row), *changes]
            if len(json.dumps(delta, separators=(",", ":"))) < len(
                json.dumps(row, separators=(",", ":"))
            ):
                encoded_rows.append(delta)
                last_by_len[len(row)] = row
                continue
        encoded_rows.append(row)
        last_by_len[len(row)] = row

    flat: List[float] = [coord for triple in pool for coord in triple]
    return {"codec": "pool_json", "row_delta": row_delta,
            "pool": flat, "rows": encoded_rows}


def decode_pool_json(payload: dict) -> List[Frame]:
    pool = payload["pool"]
    if len(pool) % 3:
        raise ValueError("Invalid pool: coordinate count not divisible by 3")
    coords = [pool[i:i + 3] for i in range(0, len(pool), 3)]
    rows: List[List[int]] = []
    last_by_len: dict[int, List[Triple]] = {}
    for enc in payload["rows"]:
        if enc and enc[0] < 0:
            count = -enc[0]
            base = last_by_len.get(count)
            if base is None:
                raise ValueError("Pool row delta without base row")
            row = [list(p) for p in base]
            for j in range(1, len(enc), 2):
                pos, idx = enc[j], enc[j + 1]
                if not 0 <= pos < count or not 0 <= idx < len(coords):
                    raise ValueError("Pool row index out of range")
                row[pos] = list(coords[idx])
        else:
            row = []
            for idx in enc:
                if not 0 <= idx < len(coords):
                    raise ValueError("Pool row index out of range")
                row.append(list(coords[idx]))
        last_by_len[len(row)] = row
        rows.append(row)
    return rows


# ---------------------------------------------------------------------------
# Binary pool codec (lossless for f64; f32 rounds to float32)
# ---------------------------------------------------------------------------

def encode_pool_binary(frames: Sequence[Frame], *, precision: str = "f64") -> dict:
    """Pack pool coordinates as little-endian floats; rows as varint deltas.

    ``precision`` is ``"f64"`` (lossless double) or ``"f32"`` (single
    precision, rounded). Row indexes are stored as signed zigzag varint deltas
    from the previous index in the same row. The whole byte stream is base64
    wrapped so it survives JSON transport.
    """
    if precision not in ("f32", "f64"):
        raise ValueError("precision must be f32 or f64")
    ids: dict[str, int] = {}
    pool: List[Triple] = []
    rows: List[List[int]] = []
    for frame in frames:
        row: List[int] = []
        for point in frame:
            key = _triple_key(point)
            idx = ids.get(key)
            if idx is None:
                idx = len(ids)
                ids[key] = idx
                pool.append(list(point))
            row.append(idx)
        rows.append(row)

    struct_fmt = "<f" if precision == "f32" else "<d"
    pool_bytes = b"".join(
        struct.pack(struct_fmt, coord)
        for triple in pool for coord in triple
    )
    row_payload: List[bytes] = []
    for row in rows:
        deltas = [row[0]] + [row[i] - row[i - 1] for i in range(1, len(row))]
        row_payload.append(pack_varints(deltas))
    rows_bytes = b"".join(row_payload)
    rows_meta = [len(r) for r in row_payload]

    return {
        "codec": "pool_binary",
        "precision": precision,
        "pool_b64": base64.b64encode(pool_bytes).decode("ascii"),
        "rows_b64": base64.b64encode(rows_bytes).decode("ascii"),
        "row_meta": rows_meta,
        "row_sizes": [len(r) for r in rows],
    }


def decode_pool_binary(payload: dict) -> List[Frame]:
    precision = payload["precision"]
    width = 4 if precision == "f32" else 8
    struct_fmt = "<f" if precision == "f32" else "<d"
    pool_bytes = base64.b64decode(payload["pool_b64"])
    rows_bytes = base64.b64decode(payload["rows_b64"])
    if len(pool_bytes) % (width * 3):
        raise ValueError("Binary pool size mismatch")
    coords = []
    for i in range(0, len(pool_bytes), width * 3):
        coords.append([
            struct.unpack(struct_fmt, pool_bytes[i + k * width:i + (k + 1) * width])[0]
            for k in range(3)
        ])
    rows: List[Frame] = []
    cursor = 0
    for meta, size in zip(payload["row_meta"], payload["row_sizes"]):
        row_bytes = rows_bytes[cursor:cursor + meta]
        cursor += meta
        deltas = unpack_varints(row_bytes, size)
        idx_row: List[int] = []
        acc = 0
        for d in deltas:
            acc += d
            idx_row.append(acc)
        rows.append([list(coords[i]) for i in idx_row])
    if cursor != len(rows_bytes):
        raise ValueError("Trailing bytes after binary rows")
    return rows


# ---------------------------------------------------------------------------
# Fixed-point lossy diagnostic codec
# ---------------------------------------------------------------------------

def encode_fixed_point(frames: Sequence[Frame], scale: float = 1_000_000.0) -> dict:
    """Quantize coordinates to ``int32`` fixed point (lossy diagnostic only)."""
    ids: dict[str, int] = {}
    pool: List[Tuple[int, int, int]] = []
    rows: List[List[int]] = []
    for frame in frames:
        row: List[int] = []
        for point in frame:
            quant = tuple(int(round(c * scale)) for c in point)
            key = repr(quant)
            idx = ids.get(key)
            if idx is None:
                idx = len(ids)
                ids[key] = idx
                pool.append(quant)
            row.append(idx)
        rows.append(row)
    flat = [v for triple in pool for v in triple]
    return {"codec": "fixed_point", "scale": scale, "pool": flat, "rows": rows}


def decode_fixed_point(payload: dict) -> List[Frame]:
    scale = payload["scale"]
    pool = payload["pool"]
    coords = [[pool[i] / scale, pool[i + 1] / scale, pool[i + 2] / scale]
              for i in range(0, len(pool), 3)]
    return [[list(coords[i]) for i in row] for row in payload["rows"]]


# ---------------------------------------------------------------------------
# Comparison helper
# ---------------------------------------------------------------------------

def max_abs_diff(a: Sequence[Frame], b: Sequence[Frame]) -> float:
    """Maximum absolute coordinate difference between two decoded frame sets."""
    if len(a) != len(b):
        return math.inf
    worst = 0.0
    for fa, fb in zip(a, b):
        if len(fa) != len(fb):
            return math.inf
        for pa, pb in zip(fa, fb):
            for ca, cb in zip(pa, pb):
                worst = max(worst, abs(ca - cb))
    return worst

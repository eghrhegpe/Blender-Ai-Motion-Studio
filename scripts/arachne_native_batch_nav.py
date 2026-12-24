"""Presentation-only index of original native CLI batch receipts.

No operation is synthesized or rerun. Unit ranges are [start,end) seconds of
the existing full film (one source-state per second). Repetition is only an
observed parameter pattern, never a claimed duplicate/array or GUI action.
"""
from collections import defaultdict
from pathlib import PurePosixPath
import json
import math
import re

HEX = re.compile(r"[0-9a-f]{64}")
TOL_M = 1e-5


def require(ok, message):
    if not ok:
        raise ValueError("Native batch navigation: " + message)


def position(step):
    p = step["params"].get("position")
    if (isinstance(p, list) and len(p) == 3
            and all(type(v) in (int, float) and math.isfinite(v) for v in p)):
        return p
    return None


def signature(step):
    return json.dumps({k: v for k, v in step["params"].items()
                       if k not in ("name", "position")},
                      sort_keys=True, allow_nan=False, separators=(",", ":"))


def linear_repetitions(steps, offset):
    """Recognize adjacent runs of >=3 same-param placements on one source axis.

    Do not reorder objects, merge across receipts, infer an array modifier,
    or treat matching source parameters as geometric/UV equivalence.
    """
    signatures = [signature(s) for s in steps]
    positions = [position(s) for s in steps]
    runs = []
    i = 0
    while i + 2 < len(steps):
        p, q = positions[i], positions[i+1]
        if p is None or q is None or signatures[i] != signatures[i+1]:
            i += 1
            continue
        d = [b-a for a, b in zip(p, q)]
        axes = [k for k, v in enumerate(d) if abs(v) > TOL_M]
        if len(axes) != 1:
            i += 1
            continue
        axis = axes[0]
        delta = d[axis]
        j, worst = i+2, max(abs(d[k]) for k in range(3) if k != axis)
        while j < len(steps) and positions[j] is not None and signatures[j] == signatures[i]:
            expected = list(p)
            expected[axis] += delta * (j-i)
            err = max(abs(x-y) for x, y in zip(expected, positions[j]))
            if err > TOL_M:
                break
            worst = max(worst, err)
            j += 1
        if j-i >= 3:
            runs.append({"start": offset+i, "end": offset+j, "count": j-i,
                         "axis": "XYZ"[axis], "spacingM": round(delta, 9),
                         "maxResidualM": round(worst, 12)})
            i = j
        else:
            i += 1
    return runs


def native_batch_navigation(spec):
    """Read the already verified full source projection; retain exact chronology."""
    if "batches" not in spec:
        # Older/synthetic fixtures may have only per-part data. Do not invent
        # batches and do not block their existing verified per-part player.
        return None
    batches, steps = spec["batches"], spec["steps"]
    require(isinstance(batches, list) and len(batches) > 1, "missing original batches")
    create = batches[0]
    require(create["chapter"] == create["ordinal"] == 0
            and create["argv"][:3] == ["--json", "project", "create"]
            and create["receipt"]["revision"] == create["receipt"]["partCount"] == 0,
            "invalid empty-project receipt")
    chapters = spec["chapters"]
    units, cursor, ordinals = [], 0, defaultdict(int)
    for i, b in enumerate(batches[1:], 1):
        chapter = b["chapter"]
        ordinal = b["ordinal"]
        n = b["partCount"]
        payload = b["payload"]
        require(type(chapter) is int and 1 <= chapter < len(chapters)
                and chapters[chapter]["index"] == chapter
                and type(ordinal) is int and ordinal == ordinals[chapter]
                and type(n) is int and n > 0 and cursor+n <= len(steps)
                and isinstance(payload, str) and isinstance(b["payloadSha256"], str)
                and HEX.fullmatch(b["payloadSha256"]), "invalid batch range/provenance")
        end = cursor+n
        start_chapter = chapters[chapter-1]["endPartCount"]
        require(start_chapter <= cursor < end <= chapters[chapter]["endPartCount"]
                and (chapter == (units[-1]["chapter"] if units else 1)
                     or units and chapter == units[-1]["chapter"]+1),
                "batch crosses or reorders chapters")
        argv, receipt = b["argv"], b["receipt"]
        require(isinstance(argv, list) and len(argv) == 7
                and argv[:6] == ["--json", "part", "add", "--file", "room.json", "--from"]
                and argv[-1] == PurePosixPath(payload).name
                and receipt["revision"] == i and receipt["partCount"] == end,
                "native receipt does not bind cumulative state")
        for j, s in enumerate(steps[cursor:end]):
            provenance = s["provenance"]
            require(s["chapter"] == chapter and provenance["batch"] == i
                    and provenance["row"] == j and provenance["source"] == payload
                    and provenance["historicalRevision"] == i
                    and s["teaching"]["commandIndices"] == [ordinal],
                    "source part identity/order differs from batch")
        units.append({"index": i, "kind": "native-batch", "chapter": chapter,
                      "start": cursor, "end": end, "count": n, "revision": i,
                      "chapterOrdinal": ordinal+1, "payload": payload,
                      "payloadSha256": b["payloadSha256"],
                      "repetitions": linear_repetitions(steps[cursor:end], cursor)})
        ordinals[chapter] += 1
        cursor = end
        if cursor == chapters[chapter]["endPartCount"]:
            require(chapters[chapter]["revision"] == i, "chapter receipt mismatch")
    require(cursor == len(steps) and set(ordinals) == set(range(1, len(chapters))),
            "batch sequence incomplete")
    annex = spec.get("glassAnnex")
    if annex:
        require(annex["kind"] == "material-transform-not-native-part-add"
                and annex["chapter"] == len(chapters), "invalid material-only annex")
        # This final state remains addressable, but is not counted as a native
        # part-add receipt or described as a geometry-creation transaction.
        units.append({"index": len(batches), "kind": "material-annex",
                      "chapter": annex["chapter"], "start": cursor, "end": cursor+1,
                      "count": 0, "revision": None, "repetitions": []})
    return {"nativeBatchCount": len(batches)-1, "units": units}

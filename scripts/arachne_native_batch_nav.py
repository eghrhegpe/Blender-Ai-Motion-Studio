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


def observation_rates(spec, navigation):
    """Optional viewing cadence, not a shortened lesson or a new source log.

    Only numbered families in the same verified add receipt may accelerate.
    Exact case: same non-position parameters and mesh-count/attribute evidence.
    Variant case: cubes with identical operation fields and mesh counts, at most
    one variable dimension, with every material's first appearance and dimension
    extrema preserved. No inference of a duplicate, array or equivalent GUI.
    """
    steps = spec["steps"]
    rates = [1] * (len(steps) + int(bool(spec.get("glassAnnex"))))
    if not navigation:
        return rates

    def normalized(value):
        if isinstance(value, float):
            return round(value, 9)
        if isinstance(value, list):
            return [normalized(v) for v in value]
        if isinstance(value, dict):
            return {k: normalized(v) for k, v in value.items()}
        return value

    def key(value):
        return json.dumps(normalized(value), sort_keys=True, allow_nan=False)

    for unit in navigation["units"]:
        if unit["kind"] != "native-batch":
            continue
        start, end = unit["start"], unit["end"]
        exact, variants = defaultdict(list), defaultdict(list)
        for i in range(start, end):
            s = steps[i]
            p = s["params"]
            family = re.sub(r"[ ._-]+\d+(?:[._-]\d+)*$", "", s["name"])
            if family == s["name"] or not family or position(s) is None:
                continue
            geo = s.get("teaching", {}).get("geometry", {})
            if not all(k in geo for k in ("vertexCount", "triangles", "attributes")):
                continue
            mesh = {k: geo[k] for k in ("vertexCount", "triangles", "attributes")}
            fields = {k: v for k, v in p.items() if k not in ("name", "position")}
            exact[key([family, mesh, fields])].append(i)
            size = p.get("size")
            if (p.get("shape") == "cube" and isinstance(size, list) and len(size) == 3
                    and all(type(v) in (float, int) and math.isfinite(v) and v > 0 for v in size)
                    and isinstance(p.get("material"), dict)):
                variants[key([family, mesh, {k: v for k, v in fields.items()
                                             if k not in ("material", "size")}])].append(i)

        for indices in exact.values():
            if len(indices) >= 3:
                for i in indices[1:-1]:
                    rates[i] = 4
        for indices in variants.values():
            if len(indices) < 5:
                continue
            sizes = [normalized(steps[i]["params"]["size"]) for i in indices]
            axes = [a for a in range(3) if len({v[a] for v in sizes}) > 1]
            if len(axes) > 1:
                continue
            keep = {indices[0], indices[-1]}
            materials = set()
            for i in indices:
                material = key(steps[i]["params"]["material"])
                if material not in materials:
                    materials.add(material)
                    keep.add(i)
            for a in axes:
                keep.add(indices[min(range(len(sizes)), key=lambda j: sizes[j][a])])
                keep.add(indices[max(range(len(sizes)), key=lambda j: sizes[j][a])])
            for i in indices:
                rates[i] = 1 if i in keep else 4
        rates[start] = rates[end-1] = 1
    return rates

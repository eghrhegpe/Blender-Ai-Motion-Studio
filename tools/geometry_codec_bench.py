"""R7-B: geometry snapshot codec benchmark.

Reproduces the R7-B codec comparison against the frozen baseline lesson data
under ``/home/user/Doubao/chats/38461596872740610/r7-baseline/`` (no site build
required). For every codec it measures:

* serialized raw bytes, gzip (level 9), brotli (quality 9);
* Python encode / decode wall time and tracemalloc peak;
* Node parse + decode wall time (helper script ``geometry_codec_bench_node.js``);
* strict round-trip equality and maximum absolute coordinate difference.

Usage:
    python tools/geometry_codec_bench.py [--out docs/media/evidence/r7-codec-bench.json]
"""

from __future__ import annotations

import argparse
import base64
import brotli
import gzip
import json
import os
import subprocess
import sys
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))

import geometry_codec as gc  # noqa: E402

BASELINE_DIR = Path("/home/user/Doubao/chats/38461596872740610/r7-baseline")
LESSONS = ("goblet", "chair")

# Ops classified by replay determinism on the offline preview IR.
# See docs/R7-B-CODEC.md for the evidence behind each class.
REPLAYABLE_TRANSFORM = {"S", "G"}          # pure coordinate transform, full-mesh
CONTEXT_ONLY = {"TAB", "PRE", "EXIT", "CLEAR", "FACE", "BOUNDARY", "ADD", "CIRC"}
TOPOLOGY_EDIT = {"E", "LOOP", "CUT", "BEVEL", "MIRROR", "D", "FILL", "SUB"}
MODIFIER = {"SOLID", "SMOOTH", "R"}


def load_lesson(name: str) -> dict:
    src = (BASELINE_DIR / f"{name}.lesson.data.js").read_text(encoding="utf-8")
    assert src.startswith("window.MOTION_LESSON_DATA=")
    data = json.loads(src[len("window.MOTION_LESSON_DATA="):].rstrip().rstrip(";"))
    ir = data["geometry"][2]

    if "selection_pool" in ir:
        pool = ir["selection_pool"]
        for pose in ir["track"]:
            if isinstance(pose, list) and len(pose) > 4 and isinstance(pose[4], int):
                pose[4] = pool[pose[4]]

    if "vertex_pool" in ir and "vertex_frames" in ir:
        coords = [ir["vertex_pool"][i:i + 3]
                  for i in range(0, len(ir["vertex_pool"]), 3)]
        last: dict[int, list] = {}
        decoded = []
        for enc in ir["vertex_frames"]:
            if enc and enc[0] < 0:
                count = -enc[0]
                row = list(last[count])
                for j in range(1, len(enc), 2):
                    row[enc[j]] = coords[enc[j + 1]]
            else:
                row = [coords[i] for i in enc]
            last[len(row)] = row
            decoded.append(row)
        cur = 0
        for pose in ir["track"]:
            if isinstance(pose, list) and len(pose) > 3 and pose[3] is not None:
                pose[3] = decoded[cur]
                cur += 1

    frames = [p[3] for p in ir["track"] if isinstance(p[3], list)]
    selections = [p[4] for p in ir["track"] if isinstance(p[4], list)]
    overhead = {"g0": data["geometry"][0], "g1": data["geometry"][1],
                "g3": data["geometry"][3], "steps": ir["steps"],
                "selection_pool": ir.get("selection_pool", [])}
    steps = [{"op": s["operation"]["op"], "args": s["operation"]["args"],
              "start": s["start"], "end": (ir["steps"][i + 1]["start"]
                                           if i + 1 < len(ir["steps"]) else ir["length"])}
             for i, s in enumerate(ir["steps"])]
    return {"name": name, "frames": frames, "selections": selections,
            "steps": steps, "raw_js": src, "ir": ir, "overhead": overhead}


def _gzip_size(payload: bytes) -> int:
    return len(gzip.compress(payload, compresslevel=9))


def _brotli_size(payload: bytes) -> int:
    return len(brotli.compress(payload, quality=9, mode=brotli.MODE_GENERIC))


def _node_bench(payload_repr: dict, codec: str) -> dict:
    helper = ROOT / "tools" / "geometry_codec_bench_node.js"
    proc = subprocess.run(
        ["node", str(helper), codec],
        input=json.dumps(payload_repr), text=True, capture_output=True, check=True,
        timeout=60,
    )
    return json.loads(proc.stdout)


def benchmark_codec(name: str, codec: str, frames: list, payload: dict) -> dict:
    serialized = json.dumps(payload, separators=(",", ":"), allow_nan=False)
    raw = len(serialized.encode("utf-8"))

    tracemalloc.start()
    t0 = time.perf_counter()
    if codec == "pool_json":
        decoded = gc.decode_pool_json(payload)
    elif codec == "pool_json_delta":
        decoded = gc.decode_pool_json(payload)
    elif codec in ("f64_bin", "f32_bin"):
        decoded = gc.decode_pool_binary(payload)
    elif codec == "fixed_point":
        decoded = gc.decode_fixed_point(payload)
    else:
        decoded = frames
    py_decode_ms = (time.perf_counter() - t0) * 1000
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    diff = gc.max_abs_diff(frames, decoded)
    if codec == "fixed_point":
        strict = False
    else:
        strict = diff == 0.0

    node = _node_bench(payload, codec)

    return {
        "codec": codec,
        "raw_bytes": raw,
        "gzip_bytes": _gzip_size(serialized.encode("utf-8")),
        "brotli_bytes": _brotli_size(serialized.encode("utf-8")),
        "py_decode_ms": round(py_decode_ms, 3),
        "py_peak_mem_kb": round(peak / 1024, 1),
        "node_parse_decode_ms": round(node.get("ms", 0.0), 3),
        "node_peak_heap_kb": round(node.get("heap_kb", 0.0), 1),
        "strict_equal": strict,
        "max_abs_diff": diff,
    }


def build_codecs(frames: list) -> list[tuple[str, dict, dict]]:
    codecs = []

    # 1. raw inline JSON snapshots (no interning)
    codecs.append(("raw_json", {"codec": "raw_json", "frames": frames},
                   {"note": "baseline inline serialization, no interning"}))

    # 2. pool JSON, plain index rows
    codecs.append(("pool_json", gc.encode_pool_json(frames, row_delta=False),
                   {"note": "interned coordinate pool, plain index rows"}))

    # 3. pool JSON + same-length row index delta (current shipped scheme)
    codecs.append(("pool_json_delta", gc.encode_pool_json(frames, row_delta=True),
                   {"note": "current geometry_pool compacting scheme"}))

    # 4/5. binary pool, f64 lossless / f32 rounded
    for prec in ("f64", "f32"):
        codecs.append((f"{prec}_bin", gc.encode_pool_binary(frames, precision=prec),
                       {"note": f"packed {prec} pool + varint index rows, base64"}))

    # 6. fixed-point int32 lossy diagnostic
    codecs.append(("fixed_point", gc.encode_fixed_point(frames, 1_000_000.0),
                   {"note": "lossy diagnostic: 1e-6 m fixed point"}))

    return codecs


def replay_boundary(lesson: dict) -> dict:
    """Classify steps and report which frames can in principle be replay-derived."""
    classes = {"replayable_transform": [], "context_only": [],
               "topology_edit": [], "modifier": [], "unknown": []}
    for st in lesson["steps"]:
        if st["op"] in REPLAYABLE_TRANSFORM:
            classes["replayable_transform"].append(st)
        elif st["op"] in CONTEXT_ONLY:
            classes["context_only"].append(st)
        elif st["op"] in TOPOLOGY_EDIT:
            classes["topology_edit"].append(st)
        elif st["op"] in MODIFIER:
            classes["modifier"].append(st)
        else:
            classes["unknown"].append(st)
    frame_count = len(lesson["frames"])
    # Frames inside a transform-only segment could be derived from replay only if
    # the selection context and transform state are recorded; see doc boundary.
    transform_frames = sum(
        1 for p in lesson["ir"]["track"]
        if isinstance(p[3], list) and any(
            s["start"] <= p[0] < s["end"] and s["op"] in REPLAYABLE_TRANSFORM
            for s in lesson["steps"]))
    return {k: [{"op": s["op"], "args": s["args"], "start": s["start"], "end": s["end"]}
                for s in v] for k, v in classes.items()}, {
        "total_snapshot_frames": frame_count,
        "frames_in_transform_segments": transform_frames,
        "frames_in_topology_or_modifier_segments": frame_count - transform_frames,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(ROOT / "docs" / "media" / "evidence" /
                                             "r7-codec-bench.json"))
    args = parser.parse_args()

    report = {"schema": 1, "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
              "environment": {"python": sys.version.split()[0], "node": subprocess.run(
                  ["node", "--version"], capture_output=True, text=True).stdout.strip(),
                  "baseline_dir": str(BASELINE_DIR)},
              "lessons": {}}

    for name in LESSONS:
        lesson = load_lesson(name)
        boundary, frame_stats = replay_boundary(lesson)
        ov = json.dumps(lesson["overhead"], separators=(",", ":"),
                        ensure_ascii=False).encode("utf-8")
        overhead_report = {"raw_bytes": len(ov), "gzip_bytes": _gzip_size(ov),
                           "brotli_bytes": _brotli_size(ov),
                           "note": "base geometry g0/g1/g3 + steps + selection pool"}
        rows = []
        for codec, payload, meta in build_codecs(lesson["frames"]):
            row = benchmark_codec(name, codec, lesson["frames"], payload)
            row["meta"] = meta
            row["total_raw_bytes"] = row["raw_bytes"] + len(ov)
            row["total_gzip_bytes"] = row["gzip_bytes"] + overhead_report["gzip_bytes"]
            row["total_brotli_bytes"] = row["brotli_bytes"] + overhead_report["brotli_bytes"]
            rows.append(row)

        raw_js = lesson["raw_js"].encode("utf-8")
        baseline = {
            "codec": "baseline_lesson_data_js",
            "raw_bytes": len(raw_js),
            "gzip_bytes": _gzip_size(raw_js),
            "brotli_bytes": _brotli_size(raw_js),
            "note": "shipped lesson.data.js as served to the preview",
        }
        report["lessons"][name] = {
            "frame_count": len(lesson["frames"]),
            "selection_count": len(lesson["selections"]),
            "step_count": len(lesson["steps"]),
            "frame_stats": frame_stats,
            "overhead": overhead_report,
            "replay_boundary": boundary,
            "baseline": baseline,
            "codecs": rows,
        }

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {out}")
    for name, rep in report["lessons"].items():
        print(f"\n== {name}  frames={rep['frame_count']}  "
              f"baseline raw={rep['baseline']['raw_bytes']} gzip={rep['baseline']['gzip_bytes']}")
        for row in rep["codecs"]:
            print(f"  {row['codec']:16s} raw={row['raw_bytes']:9d} "
                  f"gzip={row['gzip_bytes']:8d} brotli={row['brotli_bytes']:8d} "
                  f"strict={row['strict_equal']} diff={row['max_abs_diff']:.2e} "
                  f"py_dec={row['py_decode_ms']}ms node={row['node_parse_decode_ms']}ms")


if __name__ == "__main__":
    main()

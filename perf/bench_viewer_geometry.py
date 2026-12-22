"""Estimate Viewer geometry upload choices from a generated offline page.

    python perf/bench_viewer_geometry.py build/cup/output/cup/index.html

These are deterministic byte/call estimates for chronological track rows, not GL
timings. Only dynamic position overrides and inactive-scene vertices/topology
are counted. Excludes bookends, base VBOs, seeks, selection and GPU overhead.
"""
from collections import OrderedDict
import argparse
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "engine"))
from geometry_pool import read_geometry

SPAN_LIMITS = (1, 2, 4, 8)


def static_index_width(vertices):
    # WebGL 2 reserves the all-ones index for fixed primitive restart. Match
    # the active Viewer index-width boundary; the largest usable ushort is 65534.
    return 2 if vertices <= 65535 else 4


def estimate_geometry(geometry, *, static_limit=4):
    pieces, frames, ir = geometry
    spans = {k: dict(bytes=0, calls=0) for k in SPAN_LIMITS}
    inactive = dict(cold_scenes=0, expanded_bytes=0, indexed_bytes=0,
                    peak_expanded_bytes=0, peak_indexed_bytes=0)
    scenes = OrderedDict()
    previous = None
    uploads = full_bytes = 0
    for _, _, snap, override, _ in ir["track"]:
        if snap:
            key = tuple(k for k, _ in frames[snap-1][:-1])
            if key and key not in scenes:
                nv = sum(len(pieces[k][0]) for k in key)
                ni = sum(2*len(pieces[k][1])+3*len(pieces[k][2]) for k in key)
                expanded, indexed = 12*ni, 12*nv+static_index_width(nv)*ni
                scenes[key] = expanded, indexed
                if len(scenes) > static_limit:
                    scenes.popitem(last=False)
                inactive["cold_scenes"] += 1
                inactive["expanded_bytes"] += expanded
                inactive["indexed_bytes"] += indexed
                for i, name in enumerate(("peak_expanded_bytes", "peak_indexed_bytes")):
                    inactive[name] = max(inactive[name], sum(shape[i] for shape in scenes.values()))
            if key:
                scenes.move_to_end(key)
        if override is None:
            continue  # Base vertices have their own buffer, not this override buffer.
        current = np.asarray(override, dtype=np.float32).view(np.uint32).reshape(-1)
        uploads += 1
        full_bytes += current.nbytes
        if previous is None or previous.shape != current.shape:
            for estimate in spans.values():
                estimate["bytes"] += current.nbytes
                estimate["calls"] += bool(current.size)
        else:
            dirty = np.flatnonzero(previous != current)
            if len(dirty):
                widths = np.diff(dirty)-1
                gaps = np.sort(widths[widths > 0])[::-1]
                extent = int(dirty[-1]-dirty[0]+1)
                # Omitting the k-1 largest interior unchanged gaps minimizes the
                # uploaded bytes among sets of at most k contiguous ranges.
                for k, estimate in spans.items():
                    estimate["bytes"] += 4*(extent-int(gaps[:k-1].sum()))
                    estimate["calls"] += 1+min(k-1, len(gaps))
        previous = current
    return dict(override=dict(track_rows=uploads, full_bytes=full_bytes, spans=spans),
                inactive=inactive)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pages", nargs="+", type=Path)
    args = parser.parse_args()
    report = [{"page": str(page), **estimate_geometry(read_geometry(page.read_text(encoding="utf8")))}
              for page in args.pages]
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

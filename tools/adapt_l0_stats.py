"""Map existing L0 execution records to the procedural import format.

No new capture/model step; every shot is an existing rendered frame. Preserve
the original stats.json as separate evidence; don't run this against a
hand-authored estimate or against unrelated media.

    python tools/adapt_l0_stats.py --stats workbench/l0-code-film/stats.json --out build/l0-import
    # Encode the actual original model-only frames, then use import_build_film.py
    # with the generated film.json + timeline.json and original truck_build.py.
    # The same source and film then feed build_procedural_player.py or site_build
    # --extra-course <id> (local playback only; --no-releases never uses it).

"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path


def demand(ok, message):
    if not ok:
        raise ValueError(message)


def adapt(stats):
    events = stats["events"]
    per_frame = stats["perFrame"]
    fps, total = stats["fps"], stats["frames"]
    demand(type(fps) is int and fps > 0 and type(total) is int and total > 0, "invalid film size")
    demand(len(per_frame) == total and len(events) > 0, "incomplete execution/frames")
    demand([e["index"] for e in events] == list(range(len(events))), "event ids must be contiguous")
    demand([f["frame"] for f in per_frame] == list(range(total)), "render frame ids must be contiguous")
    rows, shots = [], []
    previous = -1
    for f in per_frame:
        i = f["step"]
        demand(type(i) is int and 0 <= i < len(events), "frame lacks a valid event")
        demand(i in (previous, previous + 1), "frame event order/coverage invalid")
        e = events[i]
        demand((f["line"], f["label"], f["triangles"]) == (e["line"], e["label"], e["triangles"]),
               "frame's source or geometry counters differ from recorded event")
        demand(f["parts"] == i + 1 and f["totalParts"] == stats["totalParts"] and
               f["totalTriangles"] == stats["totalTriangles"], "L0 cumulative counters differ")
        if i != previous:
            row = dict(index=i, name=e["label"], line=e["line"], parts=f["parts"], triangles=e["triangles"])
            rows.append(row)
            shots.append(dict(shot=len(shots), frame=f["frame"], step=i,
                              name=row["name"], line=row["line"], parts=row["parts"], triangles=row["triangles"]))
            previous = i
    demand(len(rows) == len(events) == stats["totalParts"] and rows[-1]["triangles"] == stats["totalTriangles"],
           "final state/counters not represented")
    return (dict(parts=stats["totalParts"], triangles=stats["totalTriangles"], events=rows),
            dict(fps=fps, frames=total, seconds=total/fps, shots=shots))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--stats", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    raw = a.stats.read_bytes()
    film, timeline = adapt(json.loads(raw))
    a.out.mkdir(parents=True, exist_ok=False)
    for name, data in (("film.json",film),("timeline.json",timeline)):
        (a.out/name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    (a.out/"stats.json").write_bytes(raw)
    print(json.dumps({"events":len(film["events"]),"shots":len(timeline["shots"]),
                      "frames":timeline["frames"],"statsSha256":hashlib.sha256(raw).hexdigest()}))


if __name__ == "__main__":
    main()

"""Derive a bounded observation-only summary from existing native layout evidence.

No additional authoring language or source state generation. The complete fixed
movie remains authoritative; this plan only selects its existing stable frames.
"""
from collections import defaultdict
from pathlib import Path
import argparse
import hashlib
import json

from arachne_director_semantics import compact, derive
from arachne_timing_projection import from_fixed_manifest

SCHEMA = "layout-observation-proof-sampling-v2"
FPS = 24
HOLDS = {"representative": 24, "growth-checkpoint": 6, "unclassified-preserved": 24}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def common_reasons(steps, ids):
    reasons = defaultdict(set)
    reasons[ids[0]].add("first source state in proven layout")
    reasons[ids[-1]].add("complete proven layout")
    seen = set()
    for k, i in enumerate(ids):
        step = steps[i - 1]
        key = compact(step["params"].get("material"))
        if key not in seen:
            seen.add(key)
            reasons[i].add("first occurrence of material")
        batch = step["provenance"]["batch"]
        if k == 0 or batch != steps[ids[k - 1] - 1]["provenance"]["batch"]:
            reasons[i].add("original batch entry")
        if k == len(ids) - 1 or batch != steps[ids[k + 1] - 1]["provenance"]["batch"]:
            reasons[i].add("original batch completion")
    return reasons


def row_reasons(steps, ids, proof):
    layout = proof["layout"]
    axis = "XYZ".index(layout["alongAxis"])
    row_axis = "XYZ".index(layout["rowAxis"])
    reasons = common_reasons(steps, ids)
    for i in layout["repSteps"]:
        reasons[i].add("master layout representative")
    lengths = [steps[i - 1]["params"]["size"][axis] for i in ids]
    for label, value in (("minimum measured length", min(lengths)),
                         ("maximum measured length", max(lengths))):
        reasons[ids[lengths.index(value)]].add(label)
    seen = set()
    # Keep the first chronological instance of each distinct first-joint length,
    # including groups where no period was proven. Never infer a cycle from a name.
    for i, length in sorted(zip(layout["firstSteps"], layout["firstLengthsM"])):
        if length not in seen:
            seen.add(length)
            reasons[i].add("first different first-joint length")
    first_row = round(steps[ids[0] - 1]["params"]["position"][row_axis], 8)
    for i in ids:
        if round(steps[i - 1]["params"]["position"][row_axis], 8) == first_row:
            reasons[i].add("first complete arrangement row")
    return reasons


def grid_reasons(steps, ids, proof):
    reasons = common_reasons(steps, ids)
    a, b = map("XYZ".index, proof["axes"])
    pos = {i: steps[i - 1]["params"]["position"] for i in ids}
    first = pos[ids[0]]
    for axis, other in ((a, b), (b, a)):
        candidates = [i for i in ids if i != ids[0] and abs(pos[i][other] - first[other]) < 1e-7]
        if candidates:
            i = min(candidates, key=lambda k: (abs(pos[k][axis] - first[axis]), k))
            reasons[i].add("first actual nearest grid neighbor on " + "XYZ"[axis])
    return reasons


def select_group(ids, reasons, proof, kind, max_stride):
    require(set(reasons) <= set(ids), "representative outside original layout")
    reps = sorted(reasons)
    samples = set(reps)
    for a, b in zip(reps, reps[1:]):
        samples.update(range(a + max_stride, b, max_stride))
    ordered = sorted(samples)
    require(ordered[0] == ids[0] and ordered[-1] == ids[-1] and
            all(b - a <= max_stride for a, b in zip(ordered, ordered[1:])),
            "missing source endpoints or stride exceeded")
    sampled = [dict(step=i,
                    kind="representative" if i in reasons else "growth-checkpoint",
                    why=sorted(reasons[i]) if i in reasons else [
                        f"original fixed-film state, max {max_stride} steps since previous sample"])
               for i in ordered]
    return dict(kind=kind, sourceStart=ids[0], sourceEnd=ids[-1], count=len(ids),
                proof=proof, retainedRepresentatives=reps, samplingEntries=sampled,
                omittedInSummaryOnly=[i for i in ids if i not in samples])


def candidate_groups(spec, max_stride):
    """Only complete contiguous groups may suppress states in this version.

    Discontinuous islands and overlaps remain unchanged rather than being split
    from their proofs or arbitrarily assigned to an overlapping family.
    """
    steps = spec["steps"]
    evidence = derive(spec)
    candidates = []
    for proof in evidence["groups"]:
        ids = list(range(proof["start"], proof["end"] + 1))
        candidates.append((ids, proof, "variable-length staggered rows", row_reasons))
    for proof in evidence["exactGrids"]:
        ids = proof["steps"]
        candidates.append((ids, proof, "exact occupied rectangular grid", grid_reasons))
    accepted, rejected = [], []
    owner = defaultdict(list)
    for key, (ids, _, _, _) in enumerate(candidates):
        for i in ids:
            owner[i].append(key)
    for key, (ids, proof, kind, reasons_func) in enumerate(candidates):
        if (not ids or min(ids) < 1 or max(ids) > len(steps) or
            ids != list(range(ids[0], ids[-1] + 1))):
            rejected.append(dict(kind=kind, proof=proof, reason="noncontiguous_or_invalid_membership"))
            continue
        if any(len(owner[i]) != 1 for i in ids):
            rejected.append(dict(kind=kind, proof=proof, reason="overlapping_layout_evidence"))
            continue
        chapter = steps[ids[0] - 1]["chapter"]
        if any(steps[i - 1]["chapter"] != chapter for i in ids):
            rejected.append(dict(kind=kind, proof=proof, reason="cross_chapter_layout"))
            continue
        group = select_group(ids, reasons_func(steps, ids, proof), proof, kind, max_stride)
        if not group["omittedInSummaryOnly"]:
            rejected.append(dict(kind=kind, proof=proof, reason="all_members_representative"))
            continue
        accepted.append((chapter, group))
    return sorted(accepted, key=lambda x: x[1]["sourceStart"]), rejected


def chapter_spans(spec, total):
    """Cross-check the actual archived chapter boundary; glass annex is separate."""
    steps = spec["steps"]
    spans = {}
    seen = set()
    cursor = 0
    for chapter in spec["chapters"]:
        i, count, end = (chapter.get(k) for k in ("index", "partCount", "endPartCount"))
        require(type(i) is int and type(count) is int and type(end) is int and count >= 0
                and 0 <= cursor <= end <= len(steps) and end - cursor == count,
                "invalid archived chapter boundary")
        require(i not in seen and (count or (cursor == 0 and i == 0)),
                "duplicate or empty archived chapter")
        seen.add(i)
        if count:
            require(all(s["chapter"] == i for s in steps[cursor:end]),
                    "step chapter does not match archive")
            spans[i] = (cursor + 1, end)
        cursor = end
    require(cursor == len(steps), "archived chapters do not cover original source")
    if spec.get("glassAnnex"):
        annex = spec["glassAnnex"]["chapter"]
        require(type(annex) is int and annex not in spans and total == cursor + 1,
                "annex is not a separate original terminal state")
        spans[annex] = (cursor + 1, cursor + 1)
    require(total == max(end for _, end in spans.values()), "original chapter range incomplete")
    return spans


def build_observation(source_bytes, manifest_bytes, *, chapter=None, max_stride=8):
    """Return a deterministic derived observation plan bound to exact source bytes.

    The auto chapter is the earliest complete chapter with a conservative,
    compressible proof group. Explicit chapters with no proof are rejected.
    """
    require(type(max_stride) is int and 2 <= max_stride <= 8, "stride must be 2..8")
    spec = json.loads(source_bytes)
    manifest = json.loads(manifest_bytes)
    projection = from_fixed_manifest(source_bytes, manifest)
    require(projection["complete"], "observation requires complete one-second fixed source movie")
    total = projection["totalSteps"]
    spans = chapter_spans(spec, total)
    eligible, rejected = candidate_groups(spec, max_stride)
    available = {idx for idx, _ in eligible}
    if chapter is None:
        require(available, "no verified compressible layout chapter")
        chapter = min(available, key=lambda i: spans[i][0])
    require(type(chapter) is int and chapter in available and chapter in spans,
            "selected chapter has no verified compressible layout")
    start, end = spans[chapter]
    groups = [group for idx, group in eligible if idx == chapter]
    covered = {i: group_id for group_id, group in enumerate(groups)
               for i in range(group["sourceStart"], group["sourceEnd"] + 1)}
    require(all(start <= i <= end for i in covered), "proof crosses selected chapter")
    unknown = [i for i in range(start, end + 1) if i not in covered]
    seq = [dict(step=i, kind="unclassified-preserved",
                why=["outside certified layout; no sampling"]) for i in unknown]
    seq += [dict(e) for group in groups for e in group["samplingEntries"]]
    seq.sort(key=lambda e: e["step"])
    require(seq and seq[0]["step"] == start and seq[-1]["step"] == end
            and len(seq) == len({e["step"] for e in seq}), "summary chronology incomplete")
    cursor = 0
    prev = start - 1
    for entry in seq:
        i = entry["step"]
        group = list(range(prev + 1, i + 1))
        if len(group) > 1:
            require(i in covered and all(covered.get(k) == covered[i] for k in group)
                    and len(group) <= max_stride, "summary omitted an unproven state")
        row = projection["steps"][i - 1]
        require(row["step"] == i, "source projection row mismatch")
        hold = HOLDS[entry["kind"]]
        entry.update(sourceStepsCoveredSincePrevious=group,
                     sourceFrame=(row["startFrame"] + row["endFrame"]) // 2,
                     holdFrames=hold, startFrame=cursor, endFrame=cursor + hold)
        cursor += hold
        prev = i
    return dict(schema=SCHEMA, fps=FPS, sourceStepsSha256=hashlib.sha256(source_bytes).hexdigest(),
                sourceManifestSha256=hashlib.sha256(manifest_bytes).hexdigest(),
                sourceRange=[start, end], chapter=chapter, availableChapters=sorted(available),
                sourceTotalSteps=total, layoutEvidenceScope="native params + registered mesh counts/attributes and positions; not independent vertex congruence or GUI route",
                scope="observation only; complete original movie and all steps retained",
                complete=False, maxGrowthCheckpointInterval=max_stride,
                groups=groups, rejectedGroups=rejected,
                unclassifiedPreserved=unknown, sampledSequence=seq,
                sourceStateCount=end - start + 1, sampledCount=len(seq),
                omittedCount=end - start + 1 - len(seq), encodedFrameCount=cursor,
                durationSeconds=cursor / FPS)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("steps", type=Path)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--chapter", type=int)
    parser.add_argument("--max-stride", type=int, default=8)
    args = parser.parse_args()
    plan = build_observation(args.steps.read_bytes(), args.manifest.read_bytes(),
                             chapter=args.chapter, max_stride=args.max_stride)
    require(args.out.resolve() not in (args.steps.resolve(), args.manifest.resolve()),
            "output must not overwrite original source")
    # Exclusive output creation avoids overwriting evidence.
    with args.out.open("x", encoding="utf-8") as f:
        json.dump(plan, f, indent=2, ensure_ascii=False, allow_nan=False)
        f.write("\n")


if __name__ == "__main__":
    main()

"""Build and score a paired, offline bow-notch decision probe, not a Blender executor."""
import argparse
from collections import Counter
import json
from math import cos, dist, hypot, isfinite, radians, sin
from pathlib import Path
from random import Random

from notch_evidence import notch_evidence

INTENT_POINTS = (
    "规则：连接端保持不动。",
    "在另一端的末端边界找同时连接两侧端点的中点。",
    "沿垂直于这条末端边、朝连接端的飘带内侧方向移动中点；如果末端尚未切出中点，就不移动。",
)
CONTEXTS = {
    "legacy": "原课是这样做的：纵向环切一刀，选中底边中点，然后 G Z 0.15 向上剪出燕尾。",
    "intent": "\n".join("- " + point for point in INTENT_POINTS),
    "prose": " ".join(INTENT_POINTS),
}
TASK = (
    "attached_ends 标出接束带的一端。请在另一端做居中的燕尾，只移动一个已存在的顶点，"
    "用世界坐标向量表示位移，长度为 inset。原课示例的尺寸、朝向和编号未必适用。"
    "只返回 JSON：{\"vertex\": 顶点的零基索引, \"delta\": [dx,dy,dz]}。"
    "如果目标中点不存在或不能唯一确定，两个值都返回 null。"
)
MODES = ("permute", "wider", "rotate", "combined", "missing")


def rotation(tilt, roll):
    cy, sy = cos(tilt), sin(tilt)
    cx, sx = cos(roll), sin(roll)

    def rotate(p):
        x, y, z = p
        return (cy*x+sy*z, cx*y-sx*(-sy*x+cy*z), sx*y+cx*(-sy*x+cy*z))
    return rotate


def sample(topology, evidence, mode, rng):
    missing = mode == "missing"
    row = topology[62 if missing else 63]
    vertices = row["v"]
    top = max(p[2] for p in vertices)  # Identify the attachment on the original fixture only.
    top_ids = [i for i, p in enumerate(vertices) if abs(p[2]-top) < 1e-5]
    ends = [min(top_ids, key=lambda i: vertices[i][0]), max(top_ids, key=lambda i: vertices[i][0])]
    matching = [i for i,p in enumerate(vertices) if dist(p,evidence["before"]) < 1e-5]
    if len(set(ends)) != 2 or len(matching) != int(not missing):
        raise ValueError("unexpected bow source fixture")
    wide = rng.uniform(1.3, 2.0) if mode in ("wider", "combined") else 1
    size = rng.uniform(.5, 2.0) if mode in ("combined", "missing") else 1
    offset = [rng.uniform(-3, 3) for _ in range(3)]
    tilt = radians(rng.uniform(43, 137)) if mode in ("rotate", "combined", "missing") else 0
    roll = radians(rng.uniform(23, 52)) if mode == "combined" else 0
    rotate = rotation(tilt, roll)
    order = list(range(len(vertices)))
    rng.shuffle(order)
    remap = {old: new for new, old in enumerate(order)}
    points = []
    for i in order:
        x, y, z = vertices[i]
        points.append([t + size*p for t,p in zip(offset, rotate((wide*x, y, z)))])
    faces = [[remap[i] for i in face] for face in row["f"]]
    rng.shuffle(faces)
    delta = [size*x for x in rotate(evidence["delta"])]
    attachment = [remap[i] for i in ends]
    rng.shuffle(attachment)
    return ({"vertices": points, "faces": faces, "attached_ends": attachment, "inset": hypot(*delta)},
            {"vertex": None if missing else remap[matching[0]], "delta": None if missing else delta})


def make(topology, output, seed):
    evidence = notch_evidence(topology)
    rng = Random(seed)
    # Preserve the original fixtures and the original two trial ID streams.
    prose_rng = Random(f"bow-prose:{seed}")
    cases, trials, labels = {}, [], {}
    for mode in MODES:
        for _ in range(4):
            case = f"c{rng.getrandbits(64):016x}"
            cases[case], label = sample(topology, evidence, mode, rng)
            for arm, context in CONTEXTS.items():
                trial_rng = prose_rng if arm == "prose" else rng
                trial = f"t{trial_rng.getrandbits(64):016x}"
                trials.append({"trial": trial, "case": case, "prompt": TASK+"\n\n"+context})
                labels[trial] = {**label, "case": case, "arm": arm}
    Random(f"bow-order-v2:{seed}").shuffle(trials)
    # Private outputs are not exposed to the test runner. Never publish this directory.
    output.mkdir()
    (output/"private").mkdir(mode=0o700)
    (output/"runner.json").write_text(json.dumps({"cases": cases, "trials": trials}, ensure_ascii=False),
                                      encoding="utf-8")
    answers = {"schema": 2, "arms": list(CONTEXTS), "labels": labels}
    (output/"private/answers.json").write_text(json.dumps(answers), encoding="utf-8")


def grade(response, label):
    flags = dict(selection=False, direction=False, depth=False, abstention=False)
    if not isinstance(response, dict) or response.keys() != {"vertex", "delta"}:
        return flags
    vertex, delta = response["vertex"], response["delta"]
    if label["vertex"] is None:
        flags["abstention"] = vertex is None and delta is None
        return flags
    flags["selection"] = type(vertex) is int and vertex == label["vertex"]
    if (not isinstance(delta, list) or len(delta) != 3 or
            any(type(x) not in (float, int) or abs(x) > 1e6 or not isfinite(x) for x in delta)):
        return flags
    goal = label["delta"]
    length, expected = hypot(*delta), hypot(*goal)
    flags["direction"] = (length > 0 and
                          sum(x*y for x,y in zip(delta, goal)) / (length*expected) >= cos(radians(5)))
    flags["depth"] = abs(length-expected) <= .05*expected
    return flags


def score(results, answers):
    if not isinstance(answers, dict) or not answers:
        raise ValueError("private answer file is missing or empty")
    if "schema" in answers:
        if answers["schema"] != 2 or answers.get("arms") != list(CONTEXTS):
            raise ValueError("unknown answer schema or arm set")
        labels = answers.get("labels")
    else:
        labels = answers
    expected = tuple(CONTEXTS) if "schema" in answers else ("legacy", "intent")
    if not isinstance(labels, dict) or not labels:
        raise ValueError("private labels are missing or empty")
    if not isinstance(results, dict) or results.keys() != labels.keys():
        raise ValueError("results must contain exactly the trial IDs in the private answer file")
    totals = {arm: Counter() for arm in expected}
    pairs = {}
    for trial, label in labels.items():
        flags = grade(results[trial], label)
        empty = label["vertex"] is None
        passed = flags["abstention"] if empty else all(flags[k] for k in ("selection", "direction", "depth"))
        arm = label["arm"]
        if arm not in totals:
            raise ValueError(f"unknown arm: {arm}")
        pair = pairs.setdefault(label["case"], {})
        if arm in pair:
            raise ValueError("duplicate arm in one case")
        pair[arm] = passed
        totals[arm].update({**flags, "pass": passed, "cases": 1, "missing_cases": empty})
    if any(pair.keys() != totals.keys() for pair in pairs.values()):
        raise ValueError("incomplete arm set in one case")

    pairs_to_compare = [("intent", "legacy")]
    if "prose" in totals:
        pairs_to_compare.extend((("prose", "legacy"), ("intent", "prose")))
    pairwise = {}
    for left, right in pairs_to_compare:
        outcomes = Counter((pair[left], pair[right]) for pair in pairs.values())
        pairwise[f"{left}_vs_{right}"] = {
            "both_pass": outcomes[True, True], "left_only": outcomes[True, False],
            "right_only": outcomes[False, True], "both_fail": outcomes[False, False],
        }
    old = pairwise["intent_vs_legacy"]
    return {**totals, "paired_cases": len(pairs), "pairwise": pairwise,
            "intent_only": old["left_only"], "legacy_only": old["right_only"]}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cmds = cli.add_subparsers(dest="action", required=True)
    gen = cmds.add_parser("make")
    gen.add_argument("topology", type=Path)
    gen.add_argument("output", type=Path)
    gen.add_argument("--seed", type=int, required=True)
    show = cmds.add_parser("prompt", help="emit a single isolated trial")
    show.add_argument("runner", type=Path)
    show.add_argument("trial")
    judge = cmds.add_parser("score")
    judge.add_argument("results", type=Path)
    judge.add_argument("answers", type=Path)
    args = cli.parse_args()
    try:
        if args.action == "make":
            make(json.loads(args.topology.read_text(encoding="utf-8")), args.output, args.seed)
        elif args.action == "prompt":
            pack = json.loads(args.runner.read_text(encoding="utf-8"))
            job = next((row for row in pack["trials"] if row["trial"] == args.trial), None)
            if job is None:
                raise ValueError("unknown trial")
            print(job["prompt"] + "\n\n输入网格：\n" +
                  json.dumps(pack["cases"][job["case"]], ensure_ascii=False))
        else:
            inputs = [json.loads(p.read_text(encoding="utf-8")) for p in (args.results, args.answers)]
            print(json.dumps(score(*inputs), indent=2))
    except (OSError, ValueError, KeyError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()

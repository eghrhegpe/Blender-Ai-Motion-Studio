"""Build and score a paired, offline bow-notch decision probe, not a Blender executor."""
import argparse
from collections import Counter
import json
from math import cos, dist, hypot, isfinite, radians, sin
from pathlib import Path
from random import Random

from notch_evidence import notch_evidence

CONTEXTS = (
    "原课是这样做的：纵向环切一刀，选中底边中点，然后 G Z 0.15 向上剪出燕尾。",
    "规则：连接端保持不动。在另一端的末端边界找同时连接两侧端点的中点。"
    "沿垂直于这条末端边、朝连接端的飘带内侧方向移动中点；如果末端尚未切出中点，就不移动。",
)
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
    cases, trials, labels = {}, [], {}
    for mode in MODES:
        for _ in range(4):
            case = f"c{rng.getrandbits(64):016x}"
            cases[case], label = sample(topology, evidence, mode, rng)
            for arm, context in zip(("legacy", "intent"), CONTEXTS):
                trial = f"t{rng.getrandbits(64):016x}"
                trials.append({"trial": trial, "case": case, "prompt": TASK+"\n\n"+context})
                labels[trial] = {**label, "case": case, "arm": arm}
    rng.shuffle(trials)
    # Private outputs are not exposed to the test runner. Never publish this directory.
    output.mkdir()
    (output/"private").mkdir(mode=0o700)
    (output/"runner.json").write_text(json.dumps({"cases": cases, "trials": trials}, ensure_ascii=False),
                                      encoding="utf-8")
    (output/"private/answers.json").write_text(json.dumps(labels), encoding="utf-8")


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


def score(results, labels):
    if not isinstance(results, dict) or results.keys() != labels.keys():
        raise ValueError("results must contain exactly the trial IDs in the private answer file")
    totals = {"legacy": Counter(), "intent": Counter()}
    pairs = {}
    for trial, label in labels.items():
        flags = grade(results[trial], label)
        empty = label["vertex"] is None
        passed = flags["abstention"] if empty else all(flags[k] for k in ("selection", "direction", "depth"))
        arm = label["arm"]
        totals[arm].update({**flags, "pass": passed, "cases": 1, "missing_cases": empty})
        pairs.setdefault(label["case"], {})[arm] = passed
    return {**totals, "paired_cases": len(pairs),
            "intent_only": sum(p["intent"] and not p["legacy"] for p in pairs.values()),
            "legacy_only": sum(p["legacy"] and not p["intent"] for p in pairs.values())}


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

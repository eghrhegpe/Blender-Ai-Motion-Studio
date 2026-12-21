"""Exercise the experiment on fresh Blender topology and score controlled answers."""
import argparse
from collections import Counter
import json
from math import dist, hypot
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
BENCH = ROOT/"courses/bow/transfer_benchmark.py"


def run(*command):
    return subprocess.run(command, check=True, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=120).stdout


def geometric_control(case):
    # Independent geometry-only reference: project out the attachment edge tangent.
    v, faces, attached = (case[k] for k in ("vertices", "faces", "attached_ends"))
    edges = Counter(tuple(sorted(pair)) for f in faces for pair in zip(f, f[1:]+f[:1]))
    boundary = {i for e, count in edges.items() if count == 1 for i in e}
    p, q = (v[i] for i in attached)
    tangent = [b-a for a,b in zip(p,q)]
    tangent = [x/hypot(*tangent) for x in tangent]
    center = [(a+b)/2 for a,b in zip(p,q)]
    towards_attach = [a-b for a,b in zip(center, [sum(axis)/len(v) for axis in zip(*v)])]
    across = sum(a*b for a,b in zip(towards_attach, tangent))
    along = [a-across*b for a,b in zip(towards_attach, tangent)]
    along = [x/hypot(*along) for x in along]
    projected = [sum(a*b for a,b in zip(p, along)) for p in v]
    far = min(projected[i] for i in boundary)
    hem = [i for i in boundary if abs(projected[i]-far) < 1e-5]
    assert all(projected[i] > far for i in attached)
    if len(hem) == 2:
        return {"vertex": None, "delta": None}
    assert len(hem) == 3
    lo, hi = max(((i,j) for i in hem for j in hem), key=lambda ij: dist(v[ij[0]], v[ij[1]]))
    mid = [sum(axis)/2 for axis in zip(v[lo], v[hi])]
    center = min(hem, key=lambda i: dist(mid, v[i]))
    assert dist(mid, v[center]) < 1e-5
    return {"vertex": center, "delta": [x*case["inset"] for x in along]}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--blender", default=shutil.which("blender"), required=not shutil.which("blender"))
    args = cli.parse_args()
    with TemporaryDirectory(prefix="bow-transfer-test-") as tmp:
        root = Path(tmp)
        lesson = root/"bow.json"
        shutil.copy2(ROOT/"courses/bow/bow.json", lesson)
        run(args.blender, "-b", "--factory-startup", "-t", "2", "--python-exit-code", "1",
            "--python", ROOT/"engine/export.py", "--", lesson)
        topology = root/"output/bow/topology.json"
        target = root/"jobs"
        run(sys.executable, BENCH, "make", topology, target, "--seed", "441")
        pack = json.loads((target/"runner.json").read_text(encoding="utf-8"))
        key = json.loads((target/"private/answers.json").read_text(encoding="utf-8"))
        cases = pack["cases"]
        assert len(cases) == 20 and len(pack["trials"]) == 40
        assert all(set(case) == {"vertices","faces","attached_ends","inset"}
                   for case in cases.values())
        assert all("arm" not in job and "answer" not in job for job in pack["trials"])
        answers = {}
        wrong = {}
        for job in pack["trials"]:
            trial, case = job["trial"], cases[job["case"]]
            answers[trial] = geometric_control(case)
            vertex = answers[trial]["vertex"]
            wrong[trial] = {"vertex": vertex if vertex is not None else 0,
                            "delta": [0, 0, case["inset"]]}
        first = pack["trials"][0]
        prompt = run(sys.executable, BENCH, "prompt", target/"runner.json", first["trial"])
        assert first["prompt"] in prompt and first["case"] not in prompt
        assert "attached_ends" in prompt and "private" not in prompt
        results = root/"results.json"
        results.write_text(json.dumps(answers), encoding="utf-8")
        scores = json.loads(run(sys.executable, BENCH, "score", results, target/"private/answers.json"))
        assert scores["paired_cases"] == 20
        assert scores["legacy"]["pass"] == scores["intent"]["pass"] == 20, scores
        results.write_text(json.dumps(wrong), encoding="utf-8")
        scores = json.loads(run(sys.executable, BENCH, "score", results, target/"private/answers.json"))
        assert (scores["intent"]["pass"], scores["intent"]["selection"], scores["intent"]["abstention"]) == (8, 16, 0), scores
        assert scores["intent"]["depth"] == 16 and scores["intent"]["direction"] == 8, scores
        print("20 paired cases; geometry-informed control 20/20, rote world Z 8/20 per arm")


if __name__ == "__main__":
    main()

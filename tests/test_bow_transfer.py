# test-suite: opt-in research order=3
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

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "engine"))
from toolchain import BLENDER_ENV, blender_command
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
    cli.add_argument("--blender", default=blender_command(), help=f"defaults to {BLENDER_ENV} or the standard install")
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
        private = json.loads((target/"private/answers.json").read_text(encoding="utf-8"))
        assert private["schema"] == 2
        key = private["labels"]
        cases = pack["cases"]
        assert len(cases) == 20 and len(pack["trials"]) == 60
        assert all(set(case) == {"vertices","faces","attached_ends","inset"}
                   for case in cases.values())
        assert all("arm" not in job and "answer" not in job for job in pack["trials"])
        answers = {}
        wrong = {}
        by_case = {}
        for job in pack["trials"]:
            trial, case = job["trial"], cases[job["case"]]
            arms = by_case.setdefault(job["case"], {})
            arm = key[trial]["arm"]
            assert arm not in arms and key[trial]["case"] == job["case"]
            arms[arm] = job
            answers[trial] = geometric_control(case)
            vertex = answers[trial]["vertex"]
            wrong[trial] = {"vertex": vertex if vertex is not None else 0,
                            "delta": [0, 0, case["inset"]]}
        for arms in by_case.values():
            assert arms.keys() == {"legacy", "intent", "prose"}
            prose_task, prose = arms["prose"]["prompt"].split("\n\n", 1)
            card_task, card = arms["intent"]["prompt"].split("\n\n", 1)
            assert prose_task == card_task == arms["legacy"]["prompt"].split("\n\n", 1)[0]
            assert prose != card and all(line.startswith("- ") for line in card.splitlines())
            assert prose == " ".join(line.removeprefix("- ") for line in card.splitlines())
        payloads = []
        for job in next(iter(by_case.values())).values():
            prompt = run(sys.executable, BENCH, "prompt", target/"runner.json", job["trial"])
            assert job["prompt"] in prompt and job["case"] not in prompt
            assert "attached_ends" in prompt and "private" not in prompt
            payloads.append(prompt.split("\n\n输入网格：\n", 1)[1])
        assert len(set(payloads)) == 1
        results = root/"results.json"
        results.write_text(json.dumps(answers), encoding="utf-8")
        scores = json.loads(run(sys.executable, BENCH, "score", results, target/"private/answers.json"))
        assert scores["paired_cases"] == 20
        assert scores["legacy"]["pass"] == scores["intent"]["pass"] == scores["prose"]["pass"] == 20, scores
        results.write_text(json.dumps(wrong), encoding="utf-8")
        scores = json.loads(run(sys.executable, BENCH, "score", results, target/"private/answers.json"))
        assert (scores["intent"]["pass"], scores["intent"]["selection"], scores["intent"]["abstention"]) == (8, 16, 0), scores
        assert scores["intent"]["depth"] == 16 and scores["intent"]["direction"] == 8, scores
        assert scores["prose"]["pass"] == 8
        labels_file = target/"private/answers.json"
        mixed = {trial: (wrong[trial] if label["arm"] == "legacy" else answers[trial])
                 for trial, label in key.items()}
        results.write_text(json.dumps(mixed), encoding="utf-8")
        scores = json.loads(run(sys.executable, BENCH, "score", results, labels_file))
        assert scores["pairwise"]["prose_vs_legacy"] == {
            "both_pass": 8, "left_only": 12, "right_only": 0, "both_fail": 0}, scores
        assert scores["pairwise"]["intent_vs_prose"]["both_pass"] == 20
        assert scores["intent_only"] == 12 and scores["legacy_only"] == 0
        historical = {trial: label for trial, label in key.items() if label["arm"] != "prose"}
        labels_file.write_text(json.dumps(historical), encoding="utf-8")
        results.write_text(json.dumps({trial: mixed[trial] for trial in historical}), encoding="utf-8")
        old = json.loads(run(sys.executable, BENCH, "score", results, labels_file))
        assert old["paired_cases"] == 20 and old["intent_only"] == 12 and "prose" not in old
        incomplete = dict(key)
        incomplete.pop(next(trial for trial, label in key.items() if label["arm"] == "prose"))
        for invalid, message in ((incomplete, "incomplete arm set"),
                                 (historical, "incomplete arm set"),
                                 ({**key, "extra": next(iter(key.values()))}, "duplicate arm")):
            labels_file.write_text(json.dumps({**private, "labels": invalid}), encoding="utf-8")
            results.write_text(json.dumps({trial: mixed.get(trial) for trial in invalid}), encoding="utf-8")
            proc = subprocess.run([sys.executable, BENCH, "score", results, labels_file],
                                  capture_output=True, text=True, timeout=10)
            assert proc.returncode == 2 and message in proc.stderr, proc.stderr
        print("20 matched cases / 60 trials; geometry-informed control 20/20, rote world Z 8/20 per arm")


if __name__ == "__main__":
    main()

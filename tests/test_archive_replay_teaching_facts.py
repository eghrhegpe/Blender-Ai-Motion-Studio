# test-suite: unit
"""First archive releases are not incomplete authoring receipts or GUI tests."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine.procedural_contract import load_bound
from scripts.teaching_facts import archive_replay_context, procedural_fact
from tools.build_procedural_player import player_event, LEGACY_EVENT_EVIDENCE_POLICY, ARCHIVE_EVENT_EVIDENCE_POLICY


def source(course="n24-native-radio"):
    path = ROOT / "courses" / course / (course + ".json")
    return path, load_bound(path)


def rewritten_context(path, bound, edit):
    """Synthetic fully re-hashed metadata mutations test the relational checks.

    No modified source is persisted; policy still requires load_bound on the
    actual course in production. These are not replay/GUI receipts.
    """
    data = deepcopy(bound)
    names = ("events.json", "native-report.json", "checkpoint-comparison.json")
    payload, capture, comparison = [json.loads((path.parent / n).read_bytes()) for n in names]
    edit(payload, capture, comparison, data["timeline"])
    encoded = lambda obj: json.dumps(obj, ensure_ascii=False).encode("utf-8")
    sha = lambda raw: hashlib.sha256(raw).hexdigest()
    cap, comp = encoded(capture), encoded(comparison)
    payload["nativeEvidence"]["captureReportSha256"] = data["timeline"]["nativeReportSha256"] = sha(cap)
    payload["nativeEvidence"]["checkpointComparisonSha256"] = sha(comp)
    ep = encoded(payload)
    data["course"]["evidence"]["events"].update(sha256=sha(ep), bytes=len(ep))
    data["events"] = payload["events"]
    patches = dict(zip(names, (ep, cap, comp)))
    read = Path.read_bytes
    def patched(p):
        return patches[p.name] if p.parent == path.parent and p.name in patches else read(p)
    with patch.object(Path, "read_bytes", patched):
        return archive_replay_context(path, data)


class ArchiveReplayTeachingFacts(unittest.TestCase):
    def test_actual_archive_courses_and_legacy_projection(self):
        for cid, count in (("n22-native-espresso", 48), ("n23-native-lamp", 37),
                           ("n24-native-radio", 58), ("n25-native-fan", 111)):
            with self.subTest(course=cid):
                path, bound = source(cid)
                checked = archive_replay_context(path, bound)
                lines = bound["script"].splitlines()
                self.assertEqual(len(checked), count)
                self.assertEqual(player_event(bound["events"][0], lines)["teachingFact"]["granularity"], "source-event")
                for event in bound["events"]:
                    fact = player_event(event, lines, checked[event["index"]])["teachingFact"]
                    self.assertEqual(fact["granularity"], "native-archive-replay")
                    self.assertEqual(fact["routeLevel"], "recorded-programmatic")
                    self.assertIsNone(fact["source"]["receiptSha256"])
                    self.assertIsNone(fact["source"]["requestSha256"])
                    self.assertNotIn("keys", fact)
        path, bound = source("n29-native-pleated-skirt")
        self.assertFalse(archive_replay_context(path, bound))
        self.assertEqual(procedural_fact(bound["events"][0], bound["script"].splitlines())["granularity"],
                         "native-event-record")

    def test_rehashed_but_wrong_state_capture_recipe_and_runtime(self):
        path, bound = source()
        for edit in (
            lambda p, n, c, t: c["states"][1].update(byteExact=False),
            lambda p, n, c, t: c["states"][1].update(freshSha256="a"*64),
            lambda p, n, c, t: n["frames"][1].update(nativeCaptureSha256="b"*64),
            lambda p, n, c, t: p["events"][0].update(sourceText="fabricated source"),
            lambda p, n, c, t: p["events"][0].update(nativeType="fabricated"),
            lambda p, n, c, t: p["events"][0].update(receiptSha256="c"*64),
            lambda p, n, c, t: n.update(freshRuntimeBindingSha256="d"*64),
            lambda p, n, c, t: p["nativeEvidence"].update(allCheckpointsByteExact=False),
        ):
            with self.subTest(edit=edit):
                self.assertFalse(rewritten_context(path, bound, edit))

    def test_first_archive_endpoint_evidence_shape_is_explicit_and_not_mixed(self):
        path, bound = source()
        def endpoint(p, n, c, t):
            n["cameraBasis"] = "fresh fitted-oblique camera; no historical camera report"
            n.pop("historicalNativeReportSha256")
            t.pop("historicalFilmReportSha256")
            for s in c["states"]:
                s["originalEndpointSha256"] = s.pop("historicalSha256")
        self.assertEqual(len(rewritten_context(path, bound, endpoint)), len(bound["events"]))
        def mixed(p, n, c, t):
            endpoint(p,n,c,t)
            c["states"][1]["historicalSha256"] = c["states"][1].pop("originalEndpointSha256")
        self.assertFalse(rewritten_context(path, bound, mixed))
        def wrong(p, n, c, t):
            endpoint(p,n,c,t)
            c["states"][1]["originalEndpointSha256"] = "a"*64
        self.assertFalse(rewritten_context(path, bound, wrong))

    def test_wrong_context_cannot_advance_a_different_event(self):
        path, bound = source()
        checked = archive_replay_context(path, bound)
        event = deepcopy(bound["events"][1]);event["verifiedGui"] = True;event["keys"] = ["G"]
        fact = procedural_fact(event,bound["script"].splitlines(),checked[0])
        self.assertEqual(fact["granularity"], "source-event")
        self.assertEqual(fact["routeLevel"], "recorded-programmatic")
        self.assertNotIn("keys", fact)

    def test_frozen_release_default_policy_and_pages_only_label(self):
        template = (ROOT/"tools/procedural_player_template.html").read_text()
        self.assertEqual(template.count("__EVENT_EVIDENCE_POLICY__"),1)
        self.assertEqual(LEGACY_EVENT_EVIDENCE_POLICY,
            ' el("event-evidence").textContent=fact?.granularity==="native-event-record"?"原生事件记录 · GUI 未核验":\n'
            '  ev?.nativeType?"原生事件 · 证据不完整":"构建事件 · 非 GUI 操作";')
        self.assertNotIn("原生存档复现",LEGACY_EVENT_EVIDENCE_POLICY)
        self.assertIn("原生存档复现 · GUI 未核验",ARCHIVE_EVENT_EVIDENCE_POLICY)


if __name__ == "__main__": unittest.main()

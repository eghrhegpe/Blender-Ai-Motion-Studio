"""Read-only teaching projection of already checked sources.

This is not a source format, interpreter, operation translator or new verifier.
Callers first use the existing course, trace or native archive validation.
No new persisted source is created. Missing evidence remains unknown.
"""
import ast
import hashlib
import json
from pathlib import Path
import re

SHA = re.compile(r"[0-9a-f]{64}")


def _sha(value):
    return value if isinstance(value, str) and SHA.fullmatch(value) else None


def _nonnegative(value):
    return value if type(value) is int and value >= 0 else None


def _fact(engine, operation, granularity, level, source, target=None, state=None):
    return {"engine": engine, "operation": operation, "granularity": granularity,
            "routeLevel": level, "source": source, "target": target, "state": state}


def archive_replay_context(course_file, bound):
    """Read the published archive-only course's digest-linked report metadata.

    The course/event/timeline bytes were already checked by load_bound. The
    additional local reports are content-addressed from those bytes. Verify
    their exact per-state links before projecting a distinct archive-replay
    fact. This is not a second native executor, a fresh independent replay,
    proof of historical authoring receipts, or a GUI verification.
    Missing or inconsistent metadata intentionally keeps the old coarse label.
    """
    try:
        course = bound["course"]
        if course["source"].get("entry") != "archived_recipe":
            return {}
        folder = Path(course_file).resolve().parent
        def report(name, expected, size=None):
            path = folder / name
            if not _sha(expected) or path.is_symlink() or path.resolve() != path or not path.is_file():
                raise ValueError("unbound archive report")
            raw = path.read_bytes()
            if hashlib.sha256(raw).hexdigest() != expected or (size is not None and len(raw) != size):
                raise ValueError("archive report bytes changed")
            return json.loads(raw)
        record = course["evidence"]["events"]
        payload = report("events.json", record["sha256"], record["bytes"])
        events, timeline, script = bound["events"], bound["timeline"], bound["script"]
        if payload["events"] != events or not events:
            return {}
        proof = payload["nativeEvidence"]
        archive, glb = proof["archiveSha256"], proof["registeredGlbSha256"]
        capture_sha, comparison_sha = proof["captureReportSha256"], proof["checkpointComparisonSha256"]
        runtime_sha = proof["freshRuntimeBindingSha256"]
        if not (proof["sourceOnlyReplay"] is True and proof["allCheckpointsByteExact"] is True
                and type(proof["checkpointCount"]) is int and proof["checkpointCount"] == len(events)+1
                and all(_sha(x) for x in (archive, glb, runtime_sha, capture_sha, comparison_sha,
                                          payload["replayReportSha256"], timeline["sourcePlanSha256"]))
                and payload["sourceArchiveSha256"] == archive
                and timeline["nativeReportSha256"] == capture_sha):
            return {}
        capture = report("native-report.json", capture_sha)
        comparison = report("checkpoint-comparison.json", comparison_sha)
        frames, states, shots = capture["frames"], comparison["states"], timeline["shots"]
        if not (capture["status"] == comparison["status"] == "passed"
                and capture["sourceOnly"] is True
                and comparison["schema"] == "bams-native-first-checkpoints-v1"
                and set(comparison) == {"schema", "status", "sourceArchiveSha256", "states"}
                and capture["sourceArchiveSha256"] == comparison["sourceArchiveSha256"] == archive
                and capture["sourceGLBSha256"] == glb
                and capture["replayReportSha256"] == payload["replayReportSha256"]
                and capture["freshRuntimeBindingSha256"] == runtime_sha
                and capture["runtimeVersion"] == proof["runtimeVersion"]
                and capture["runtimeCommit"] == proof["runtimeCommit"]
                and _sha(capture["rawCaptureReportSha256"])
                and len(frames) == len(states) == len(events)+1 and len(shots) == len(events)):
            return {}
        # The first-course verifier emits one of two explicitly different
        # report shapes under the same normalized comparison schema: original
        # camera/history, or original endpoints and a newly fitted camera.
        # Never infer the latter from arbitrary row names or a missing report.
        if (capture.get("cameraBasis") == "fresh fitted-oblique camera; no historical camera report"
                and "historicalNativeReportSha256" not in capture and "historicalFilmReportSha256" not in timeline):
            original_key = "originalEndpointSha256"
        elif ("cameraBasis" not in capture and _sha(capture.get("historicalNativeReportSha256"))
                and _sha(timeline.get("historicalFilmReportSha256"))):
            original_key = "historicalSha256"
        else:
            return {}
        if any(not isinstance(state, dict) or set(state) != {"index", original_key, "freshSha256", "byteExact"}
               for state in states):
            return {}
        initial = frames[0]["inputSha256"]
        if not (_sha(initial) and _nonnegative(frames[0]["index"]) == _nonnegative(states[0]["index"]) == 0
                and frames[0]["empty"] is True and frames[0]["nativeCaptureSha256"] is None
                and states[0]["byteExact"] is True
                and states[0][original_key] == states[0]["freshSha256"] == initial):
            return {}
        # The projected code line is the actual literal archived recipe, not
        # a claim about a recorded historical authoring callsite.
        tree = ast.parse(script)
        if (len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef)
                or tree.body[0].name != "archived_recipe" or len(tree.body[0].body) != 1
                or not isinstance(tree.body[0].body[0], ast.Return)
                or not isinstance(tree.body[0].body[0].value, ast.List)):
            return {}
        literals = tree.body[0].body[0].value.elts
        if len(literals) != len(events):
            return {}
        lines, checked = script.splitlines(), {}
        for i, (event, frame, state, shot, literal) in enumerate(
                zip(events, frames[1:], states[1:], shots, literals, strict=True), 1):
            checkpoint, native_capture = event["checkpointSha256"], frame["nativeCaptureSha256"]
            if not (_nonnegative(event["index"]) == i-1
                    and _nonnegative(event["nativeStateIndex"]) == _nonnegative(event["nativeRevision"]) == i
                    and _nonnegative(frame["index"]) == _nonnegative(state["index"]) == _nonnegative(shot["nativeStateIndex"]) == i
                    and _nonnegative(shot["step"]) == _nonnegative(shot["shot"]) == i-1 and frame["empty"] is False
                    and frame["nativeTriangleInventoryMatchesReplay"] is True
                    and state["byteExact"] is True and _sha(checkpoint) and _sha(native_capture)
                    and state[original_key] == state["freshSha256"] == frame["inputSha256"] == checkpoint
                    and shot["nativeCaptureSha256"] == native_capture
                    and frame["geometry"]["triangles"] == event["triangles"]
                    and event["sourceLineOrigin"] == "archived native recipe literal; not historical Python callsite"
                    and event["line"] == literal.lineno and event["sourceText"] == lines[literal.lineno-1]
                    and ast.literal_eval(literal)["type"] == event["nativeType"]
                    and "requestSha256" not in event and "receiptSha256" not in event):
                return {}
            checked[i-1] = {"eventIndex": i-1, "nativeRevision": i,
                            "checkpointSha256": checkpoint,
                            "archiveSha256": archive, "nativeCaptureSha256": native_capture,
                            "captureReportSha256": capture_sha,
                            "checkpointComparisonSha256": comparison_sha}
        return checked if events[-1]["checkpointSha256"] == glb else {}
    except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, SyntaxError):
        return {}


def procedural_fact(event, script_lines, archive_replay=None):
    """Use checked trace metadata; a source-line label is not an object ID.

    Complete native digests here are references within a bound events log, not
    independently verified checkpoint/receipt bytes or actual GUI evidence.
    """
    rev, state = (_nonnegative(event.get(k)) for k in ("nativeRevision", "nativeStateIndex"))
    hashes = {k: _sha(event.get(k)) for k in
              ("checkpointSha256", "requestSha256", "receiptSha256")}
    op = event.get("nativeType")
    native = isinstance(op, str) and bool(op)
    complete = native and rev is not None and state is not None and all(hashes.values())
    direct = event.get("directNativeOperationLine")
    direct = (direct if type(direct) is int and 1 <= direct <= len(script_lines)
              and event.get("directNativeOperationText") == script_lines[direct-1] else None)
    # Carry actual recorded metadata even when some references are unavailable.
    # Do not fabricate a name-to-node binding from the event's human label.
    source = {"eventIndex": event["index"], "line": event["line"]}
    if native:
        source.update(nativeRevision=rev, directLine=direct, **hashes)
    granularity = "native-event-record" if complete else "source-event"
    archive_keys = ("archiveSha256", "nativeCaptureSha256", "captureReportSha256", "checkpointComparisonSha256")
    if (native and not complete and isinstance(archive_replay, dict)
            and archive_replay.get("eventIndex") == event["index"]
            and archive_replay.get("nativeRevision") == rev == state
            and _sha(archive_replay.get("checkpointSha256")) == hashes["checkpointSha256"]
            and hashes["checkpointSha256"] is not None
            and all(_sha(archive_replay.get(k)) for k in archive_keys)):
        # The caller supplies only rows from archive_replay_context above.
        source.update({k: archive_replay[k] for k in archive_keys})
        granularity = "native-archive-replay"
    return _fact("arachne" if native else "procedural",
                 op if native else event["name"],
                 granularity,
                 "recorded-programmatic", source,
                 state={"index": state, "parts": event["parts"], "triangles": event["triangles"]})


def formal_fact(step, level, index):
    """Use the level already checked by shared_teaching.operation_steps."""
    if level not in ("recorded-programmatic", "equivalent-derived"):
        raise ValueError("unsupported formal operation grade")
    return _fact("blender", step["op"], "compiled-course-step", level,
                 {"step": index})


def native_reveal_fact(step, historical_batch=None):
    """One archive visibility state, NOT one historical native transaction.

    historical_batch is the checked native_batch_navigation unit. The
    independently verified micro recipe does not change original granularity.
    """
    source = {}
    if historical_batch is not None:
        p = step["provenance"]
        source = {"batch": historical_batch["index"], "row": p["row"],
                  "historicalRevision": historical_batch["revision"],
                  "payloadSha256": historical_batch["payloadSha256"]}
    return _fact("arachne", "part add", ("derived-batch-part" if historical_batch is not None else "derived-part"), "recorded-programmatic",
                 source, target={"name": step["name"], "node": step["node"]})


def native_annex_fact(annex):
    return _fact("arachne", annex["kind"], "derived-material-state", "recorded-programmatic",
                 {}, target={"affectedNodes": len(annex["nodeIndices"])})

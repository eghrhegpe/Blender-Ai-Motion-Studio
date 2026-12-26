"""Read-only teaching projection of already checked sources.

This is not a source format, interpreter, operation translator or new verifier.
Callers first use the existing course, trace or native archive validation.
No new persisted source is created. Missing evidence remains unknown.
"""
import re

SHA = re.compile(r"[0-9a-f]{64}")


def _sha(value):
    return value if isinstance(value, str) and SHA.fullmatch(value) else None


def _nonnegative(value):
    return value if type(value) is int and value >= 0 else None


def _fact(engine, operation, granularity, level, source, target=None, state=None):
    return {"engine": engine, "operation": operation, "granularity": granularity,
            "routeLevel": level, "source": source, "target": target, "state": state}


def procedural_fact(event, script_lines):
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
    return _fact("arachne" if native else "procedural",
                 op if native else event["name"],
                 "native-event-record" if complete else "source-event",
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

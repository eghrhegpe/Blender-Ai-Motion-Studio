"""Read-only, stdlib-only measurement projection of approved archive sources.

This does not execute native modeling or read renderer pixels. A published
archive-only course has already matched all fresh checkpoint bytes to an
approved historical source. Its pinned historical replay report gives
glTF Y-up world axis-aligned bounds for the *same* checkpoint. Preserve that
scope: these are world AABBs, not local primitive parameters or fitted size.
"""
from __future__ import annotations

import ast
import hashlib
import io
import json
import math
from pathlib import Path
import re
import stat
import zipfile

SHA = re.compile(r"[0-9a-f]{64}")
SLUG = re.compile(r"[a-z0-9][a-z0-9-]*")
SOURCE_SCHEMA = "bams-pinned-native-first-source-v1"
PIN_SCHEMA = "bams-approved-first-source-pins-v1"
AXIS = "glTF right-handed Y up"


def _require(ok):
    if not ok:
        raise ValueError("unbound archive measurement")


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _is_sha(value):
    return isinstance(value, str) and SHA.fullmatch(value) is not None


def _file(root, name):
    root = Path(root).resolve()
    p = root / name
    _require(p.is_relative_to(root) and p.resolve() == p and p.is_file() and not p.is_symlink())
    return p


def _vec3(value):
    return (isinstance(value, list) and len(value) == 3
            and all(type(x) in (int, float) and math.isfinite(x) for x in value))


def _bounds(value):
    lo, hi = value["min"], value["max"]
    _require(_vec3(lo) and _vec3(hi) and all(a <= b for a,b in zip(lo,hi,strict=True)))
    return lo, hi


def _nodes(state):
    g = state["geometry"]
    _require(g["axis"] == AXIS and type(g["meshNodes"]) is int and type(g["triangleCount"]) is int
             and isinstance(g["nodes"], list) and len(g["nodes"]) == g["meshNodes"])
    result = {}
    for node in g["nodes"]:
        k = node["node"]
        _require(type(k) is int and k >= 0 and k not in result and type(node["triangleCount"]) is int
                 and node["triangleCount"] >= 0 and isinstance(node["primitives"], list))
        _bounds(node["bounds"])
        matrix = node["worldMatrix"]
        _require(isinstance(matrix, list) and len(matrix) == 16
                 and all(type(x) in (int,float) and math.isfinite(x) for x in matrix))
        result[k] = node
    _require(sum(n["triangleCount"] for n in result.values()) == g["triangleCount"])
    return result


def _close(a,b):
    return len(a) == len(b) and all(abs(x-y) <= 1e-7 for x,y in zip(a,b,strict=True))


def _signature(node):
    """The report's own POSITION/index identity, not a new mesh verifier."""
    return [{k:p[k] for k in ("primitive", "material", "triangleCount", "positionRows",
                              "positionAndIndexSha256")} for p in node["primitives"]]


def _targets(op, before, after, state):
    source = op.get("nodes") or [op["node"]]
    _require(isinstance(source,list) and source and all(type(k) is int and k >= 0 for k in source)
             and len(set(source)) == len(source))
    if op["type"] != "duplicateObjects":
        _require(all(k in after for k in source))
        return source, []
    # The archived instruction selects the SOURCE, not the newly appended
    # target. Bind the append inventory to the actual before/after reports.
    added = sorted(set(after) - set(before))
    _require(len(added) == len(source) and set(before) <= set(after)
             and all(k in before for k in source)
             and added == list(range(len(before),len(after)))
             and state["visibleDifference"]["added"] == added
             and state["visibleDifference"]["removed"] == []
             and all(before[k] == after[k] for k in before))
    offset = op.get("offset")
    _require(_vec3(offset))
    # Report coordinates are glTF; recorded native offset is X, Y, Z.
    delta = [offset[0], offset[2], -offset[1]]
    for src,dst in zip(source,added,strict=True):
        a,b = before[src],after[dst]
        _require(_signature(a) == _signature(b))
        expected_matrix = a["worldMatrix"].copy()
        expected_matrix[12:15] = [x+y for x,y in zip(expected_matrix[12:15],delta,strict=True)]
        _require(_close(expected_matrix,b["worldMatrix"]))
        for side in ("min","max"):
            _require(_close([x+y for x,y in zip(a["bounds"][side],delta,strict=True)],b["bounds"][side]))
    return added, source


def _extent(nodes, ids):
    boxes = [_bounds(nodes[k]["bounds"]) for k in ids]
    lo = [min(a[i] for a,b in boxes) for i in range(3)]
    hi = [max(b[i] for a,b in boxes) for i in range(3)]
    # Signed mapping from glTF to native is X,-Z,Y. Extents are unsigned,
    # hence only the axis order changes to X, Z, Y. No claim of local size.
    return [round((hi[i]-lo[i])*1000, 3) for i in (0,2,1)]


def _target_names(author):
    parts = author.get("parts")
    if not isinstance(parts, dict):
        return {}
    inverse = {}
    for name, node in parts.items():
        if not isinstance(name, str) or not name.strip() or type(node) is not int or node < 0:
            return {}
        inverse.setdefault(node, []).append(name)
    return {node:names[0] for node,names in inverse.items() if len(names) == 1}


def _existing_material_color(op, before, after, targets):
    """Display swatch from the report's actual, unambiguous material binding."""
    if (op.get("type") != "assignMaterial" or op.get("mode") != "existing"
            or "color" in op or op.get("parts") or op.get("source") is not None):
        return None
    name = op.get("name")
    if not isinstance(name, str) or not name:
        return None
    def matches(nodes):
        found = set()
        for node in nodes.values():
            for pr in node["primitives"]:
                if pr.get("materialName") != name:
                    continue
                rgba = pr.get("baseColorFactor")
                if not (type(pr.get("material")) is int and isinstance(rgba,list) and len(rgba) == 4
                        and all(type(x) in (int,float) and math.isfinite(x) and 0 <= x <= 1 for x in rgba)):
                    return set()
                found.add((pr["material"],tuple(rgba)))
        return found
    old,new = matches(before),matches(after)
    if len(old) != 1 or old != new:
        return None
    index,rgba = next(iter(new))
    if not all(after[k]["primitives"] and all(pr.get("material") == index
               and pr.get("materialName") == name and tuple(pr["baseColorFactor"]) == rgba
               for pr in after[k]["primitives"]) for k in targets):
        return None
    # Same linear PBR display conversion used in archive_prefix_plan.
    def srgb(x):
        return round(255*(12.92*x if x<=.0031308 else 1.055*x**(1/2.4)-.055))
    return "#"+"".join(f"{srgb(x):02X}" for x in rgba[:3])


def _read_report(course_file, payload):
    course_file = Path(course_file).resolve()
    root, slug = course_file.parents[2], course_file.parent.name
    _require(SLUG.fullmatch(slug) and course_file == _file(root, f"courses/{slug}/{slug}.json"))
    config = json.loads(_file(root, "scripts/native_first_source_pins.json").read_bytes())
    _require(config["schema"] == PIN_SCHEMA)
    pin = config["courses"][slug]
    rel = f"workbench/arachne-course/source-recovery/{slug}-V1.zip"
    _require(pin["bundle"] == rel and type(pin["size"]) is int and pin["size"] > 0
             and type(pin["unpacked"]) is int and pin["unpacked"] > 0
             and type(pin["operations"]) is int and pin["operations"] > 0
             and _is_sha(pin["sha256"]) and _is_sha(pin["manifestSha256"]))
    path = _file(root, rel)
    _require(path.stat().st_size == pin["size"])
    data = path.read_bytes()
    _require(_sha(data) == pin["sha256"])
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        infos = z.infolist()
        names = [i.filename for i in infos]
        expected_names = pin["members"]
        _require(isinstance(expected_names,list) and len(names) == len(set(names)) == len(expected_names)
                 and set(names) == set(expected_names)
                 and sum(i.file_size for i in infos) == pin["unpacked"]
                 and all(i.orig_filename == i.filename and not i.is_dir() and not i.flag_bits & 1
                         and stat.S_IFMT(i.external_attr >> 16) in (0,stat.S_IFREG) for i in infos))
        # Never extract or decompress unrelated members; both selected reads
        # verify ZIP member CRC as well as their existing digest bindings.
        raw_manifest = z.read("source-manifest.json")
        _require(_sha(raw_manifest) == pin["manifestSha256"])
        manifest = json.loads(raw_manifest)
        _require(manifest["schema"] == SOURCE_SCHEMA and manifest["course"] == slug
                 and manifest["operations"] == pin["operations"] == len(payload["events"])
                 and manifest["states"] == pin["operations"]+1
                 and manifest["archiveSha256"] == payload["sourceArchiveSha256"] == payload["nativeEvidence"]["archiveSha256"]
                 and manifest["glbSha256"] == payload["nativeEvidence"]["registeredGlbSha256"])
        report = z.read("replay-report.json")
        digest = _sha(report)
        _require(digest == payload["historicalReplayReportSha256"]
                 and manifest["files"]["replay-report.json"] == {"sha256":digest,"size":len(report)})
        names = {}
        if "author-report.json" in expected_names:
            raw_author = z.read("author-report.json")
            author_sha = _sha(raw_author)
            if (author_sha == payload.get("authorReportSha256")
                    and manifest["files"].get("author-report.json") == {"sha256":author_sha,"size":len(raw_author)}):
                author = json.loads(raw_author)
                if (author.get("finalArchiveSha256") == manifest["archiveSha256"]
                        and author.get("finalGlbSha256") == manifest["glbSha256"]):
                    names = _target_names(author)
    return json.loads(report), digest, names


def _historical_release(course_file, registered_entry):
    """Use the same selected canonical registry entry as the archive input."""
    course_file = Path(course_file).resolve()
    root, slug = course_file.parents[2], course_file.parent.name
    _require(SLUG.fullmatch(slug) and course_file == _file(root, f"courses/{slug}/{slug}.json"))
    r = registered_entry["entry"]
    _require(r["course"] == slug and r["native_archive_in_release"] is True
             and r["course_sha256"] == _sha(course_file.read_bytes()))
    raw = _file(course_file.parent, "events.json").read_bytes()
    _require(r["assets"]["events.json"] == {"sha256":_sha(raw), "size":len(raw)})
    return root, slug, r


def _historical_evidence(course_file, payload, native_ops, registered_entry):
    root, slug, release = _historical_release(course_file, registered_entry)
    assets = release["assets"]
    archive, glb = assets["final.arcd"]["sha256"], assets["final.glb"]["sha256"]
    _require(archive == payload["sourceArchiveSha256"] and _is_sha(glb))
    if "historical-recovery.zip" in assets:
        # The same already-public recovery package is bound BOTH by the
        # original exact pin and the sole published V2 registry record.
        pins = json.loads(_file(root,"scripts/native_recovery_pins.json").read_bytes())
        pin = pins[slug]
        rel = f"workbench/arachne-course/source-recovery/{slug}-V1.zip"
        raw = _file(root,rel).read_bytes()
        _require(assets["historical-recovery.zip"] == {"sha256":_sha(raw),"size":len(raw)}
                 == {"sha256":pin["zipSha256"],"size":pin["zipBytes"]})
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            infos = z.infolist()
            members = {"recovery-manifest.json","final.arcd","final.glb","native-report.json",
                       "checkpoint-comparison.json","replay-report.json","source-proof.json","author-report.json"}
            _require(len(infos)==len(members) and {i.filename for i in infos}==members
                     and sum(i.file_size for i in infos)==pin["unpackedBytes"]
                     and all(i.orig_filename==i.filename and not i.is_dir() and not i.flag_bits & 1
                             and stat.S_IFMT(i.external_attr>>16) in (0,stat.S_IFREG) for i in infos))
            mr = z.read("recovery-manifest.json")
            _require(_sha(mr)==pin["manifestSha256"])
            m = json.loads(mr)
            _require(m["schema"]=="bams-private-historical-recovery-v1" and m["course"]==slug
                     and m["historicalRelease"]==pin["tag"]
                     and m["historicalCourseSha256"]==release["course_sha256"]
                     and m["historicalEventsSha256"]==assets["events.json"]["sha256"]
                     and m["recovered"]["final.arcd"]==assets["final.arcd"]
                     and m["recovered"]["final.glb"]==assets["final.glb"]
                     and pin["operations"]==len(payload["events"]))
            e=m["nativeEvidence"]
            def report(name, expected):
                raw=z.read(name)
                _require(_sha(raw)==expected and m["recovered"][name]=={"sha256":expected,"size":len(raw)})
                return json.loads(raw)
            capture=report("native-report.json",e.get("captureReportSha256",e.get("nativeReportSha256")))
            comparison=report("checkpoint-comparison.json",m["recovered"]["checkpoint-comparison.json"]["sha256"])
            replay=report("replay-report.json",payload["replayReportSha256"])
            author=report("author-report.json",payload["authorReportSha256"])
            _require(author["finalArchiveSha256"]==archive and author["finalGlbSha256"]==glb)
            names=_target_names(author)
            digest=payload["replayReportSha256"]
    else:
        e=payload["nativeEvidence"]
        def report(name, expected):
            raw=_file(Path(course_file).resolve().parent,name).read_bytes()
            _require(_sha(raw)==expected)
            return json.loads(raw)
        capture=report("native-report.json",e["captureReportSha256"])
        comparison=report("checkpoint-comparison.json",e["checkpointComparisonSha256"])
        replay,names,digest=None,{},e["captureReportSha256"]
    _require(e["archiveSha256"]==archive and e["registeredGlbSha256"]==glb
             and e["sourceOnlyReplay"] is True and e["allCheckpointsByteExact"] is True
             and e.get("checkpointCount",e.get("checkpoints"))==len(payload["events"])+1
             and capture["status"]=="passed" and capture["sourceOnly"] is True
             and capture["sourceArchiveSha256"]==archive and capture["sourceGLBSha256"]==glb
             and capture["replayReportSha256"]==payload["replayReportSha256"]
             and capture["runtimeVersion"]==e["runtimeVersion"] and capture["runtimeCommit"]==e["runtimeCommit"]
             and comparison["status"]=="passed"
             and comparison["statesMatched"]==len(payload["events"])+1
             and comparison["sourceOnlyFinalArchiveSha256"]==archive)
    events=payload["events"]
    frames,comp=capture["frames"],comparison["comparisons"]
    _require(len(frames)==len(events)+1 and len(comp)==len(events)
             and frames[0]["index"]==0 and frames[0]["empty"] is True
             and frames[0]["inputSha256"]==comparison["initialSha256"]
             and events[-1]["checkpointSha256"]==glb)
    if replay:
        _require(replay["status"]=="passed" and replay["sourceOnly"] is True
                 and replay["finalByteExact"] is True and replay["registeredRecipeFinalByteExact"] is True
                 and replay["sourceArchiveSha256"]==archive and replay["sourceGLBSha256"]==glb
                 and len(replay["states"])==len(events)+1
                 and replay["states"][0]["sha256"]==comparison["initialSha256"]
                 and replay["states"][-1]["sha256"]==glb)
    result={}
    before={}
    prior=None
    for i,(event,frame,c) in enumerate(zip(events,frames[1:],comp,strict=True),1):
        _require(event["index"]==i-1 and event["nativeRevision"]==event["nativeStateIndex"]==frame["index"]==c["index"]==i
                 and event["checkpointSha256"]==frame["inputSha256"]==c["sha256"]
                 and c["match"] is True and frame["nativeTriangleInventoryMatchesReplay"] is True
                 and frame["geometry"]["triangles"]==event["triangles"]
                 and all(c[k]==event[k] for k in ("requestSha256","receiptSha256"))
                 and c["sourceLine"]==event["line"])
        op=native_ops.get(i-1) if native_ops is not None else None
        if replay:
            st=replay["states"][i]
            oldop=st["nativeNormalizedTail"]
            _require(st["index"]==i and st["sha256"]==event["checkpointSha256"]
                     and oldop["type"]==event["nativeType"] and (op is None or op==oldop))
            op=oldop
            after=_nodes(st)
            _require(len(after)==event["parts"] and st["geometry"]["triangleCount"]==event["triangles"])
            try:
                target,source=_targets(op,before,after,st)
                row={"targetNodes":target,"boundsMm":_extent(after,target)}
                if all(k in names for k in target): row["targetNames"]=[names[k] for k in target]
                if source:
                    row["sourceNodes"]=source
                    row["sourceBoundsMm"]=_extent(before,source)
                elif all(k in before for k in target):
                    row["beforeBoundsMm"]=_extent(before,target)
                try:
                    swatch=_existing_material_color(op,before,after,target)
                    if swatch is not None: row["existingMaterialColor"]=swatch
                except (ValueError,TypeError,KeyError,IndexError): pass
            except (ValueError,TypeError,KeyError,IndexError):
                row=None
            before=after
        else:
            # The capture report has only the scene-wide box. Do NOT
            # manufacture a component box for a multi-part state.
            g=frame["geometry"]
            row=None
            if event["parts"]==g["meshCount"]==1 and op is not None and op.get("node")==0 and op.get("nodes", [0]) == [0]:
                lo,hi=_bounds(g)
                row={"targetNodes":[0],"boundsMm":[round((hi[j]-lo[j])*1000,3) for j in (0,2,1)]}
                if prior is not None and prior["meshCount"]==1:
                    pl,ph=_bounds(prior)
                    row["beforeBoundsMm"]=[round((ph[j]-pl[j])*1000,3) for j in (0,2,1)]
            prior=g
        if row:
            row.update(reportSha256=digest,checkpointSha256=event["checkpointSha256"],
                       axis="native X, -glTF Z, glTF Y",boundsScope="world-aabb")
            result[i-1]=row
    return result


def archive_replay_measurements(course_file, bound, checked, *, native_ops=None, registered_entry=None):
    """Project a compact actual world-AABB summary per checked native event.

    A missing or inconsistent pinned report cannot manufacture numbers. A
    caller must supply the already verified archive_replay_context result.
    """
    try:
        course, events = bound["course"], bound["events"]
        if not events:
            return {}
        folder = Path(course_file).resolve().parent
        raw = _file(folder,"events.json").read_bytes()
        evidence = course["evidence"]["events"]
        _require(_sha(raw) == evidence["sha256"] and len(raw) == evidence["bytes"])
        payload = json.loads(raw)
        _require(payload["events"] == events)
        if course["source"].get("entry") != "archived_recipe":
            return (_historical_evidence(course_file,payload,native_ops,registered_entry)
                    if native_ops and registered_entry else {})
        _require(set(checked) == set(range(len(events))))
        report, report_sha, names = _read_report(course_file,payload)
        states = report["states"]
        _require(report["status"] == "passed" and report["sourceOnly"] is True
                 and report["finalByteExact"] is True and report["registeredRecipeFinalByteExact"] is True
                 and report["sourceArchiveSha256"] == payload["sourceArchiveSha256"]
                 and report["sourceGLBSha256"] == payload["nativeEvidence"]["registeredGlbSha256"]
                 and len(states) == len(events)+1 and states[0]["index"] == 0)
        before = {}  # The archive prefix begins with the recorded empty state.
        _require(states[0]["geometry"]["meshNodes"] == states[0]["geometry"]["triangleCount"] == 0)
        result = {}
        for i,(event,state) in enumerate(zip(events,states[1:],strict=True),1):
            proof = checked[i-1]
            op = ast.literal_eval(event["sourceText"].strip().rstrip(","))
            _require(event["index"] == proof["eventIndex"] == i-1
                     and event["nativeRevision"] == event["nativeStateIndex"] == proof["nativeRevision"] == state["index"] == i
                     and event["checkpointSha256"] == proof["checkpointSha256"] == state["sha256"]
                     and proof["archiveSha256"] == report["sourceArchiveSha256"]
                     and isinstance(op,dict) and op == state["nativeNormalizedTail"]
                     and op["type"] == event["nativeType"])
            after = _nodes(state)
            _require(len(after) == event["parts"] and state["geometry"]["triangleCount"] == event["triangles"])
            try:
                target, source = _targets(op,before,after,state)
                row = {"targetNodes":target,"boundsMm":_extent(after,target),
                       "reportSha256":report_sha,"checkpointSha256":state["sha256"],
                       "axis":"native X, -glTF Z, glTF Y","boundsScope":"world-aabb"}
                if all(k in names for k in target):
                    row["targetNames"] = [names[k] for k in target]
                if source:
                    row["sourceNodes"] = source
                    row["sourceBoundsMm"] = _extent(before,source)
                    if all(k in names for k in source):
                        row["sourceNames"] = [names[k] for k in source]
                elif all(k in before for k in target):
                    row["beforeBoundsMm"] = _extent(before,target)
                try:
                    swatch = _existing_material_color(op,before,after,target)
                    if swatch is not None:
                        row["existingMaterialColor"] = swatch
                except (ValueError,TypeError,KeyError,IndexError):
                    pass  # An unavailable optional color never blocks the dimensions.
                result[i-1] = row
            except (ValueError,TypeError,KeyError,IndexError):
                # A target mapping that cannot be supported by this old report
                # must not fall back to the whole scene or the selected source.
                pass
            before = after
        _require(states[-1]["sha256"] == report["sourceGLBSha256"])
        return result
    except (OSError,ValueError,TypeError,KeyError,IndexError,AttributeError,SyntaxError,zipfile.BadZipFile,RuntimeError):
        return {}

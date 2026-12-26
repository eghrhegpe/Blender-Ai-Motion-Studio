"""Project verified formal operation grades into the existing viewer, not new routes."""
import hashlib,json
from collections import Counter
from pathlib import Path

LABELS={"equivalent-derived":"等效推导","recorded-programmatic":"程序化操作"}

def need(ok,message):
    if not ok:raise ValueError("shared teaching proof: "+message)

def operation_steps(steps, evidence):
    """A pure projection of checked operation evidence; preserve all known keys."""
    levels=evidence["steps"]
    need([r["step"] for r in levels]==list(range(1,len(steps)+1)),"missing or reordered operation grades")
    counts=Counter(r["level"] for r in levels)
    need(set(counts)<=set(LABELS) and dict(counts)==evidence["counts"]["steps"],"operation grade counts differ")
    recorded={r["step"]:r for r in evidence["recorded"]}
    need(len(recorded)==len(evidence["recorded"]) and set(recorded)=={r["step"] for r in levels if r["level"]=="recorded-programmatic"},"recorded rows differ")
    out=[]
    for i,(step,row) in enumerate(zip(steps,levels),1):
        level=row["level"]
        projected={**step,"evidenceLevel":level}
        if level=="recorded-programmatic":
            r=recorded[i]
            command=" ".join([step["op"],*step["args"]])
            need(r["compiledCommand"]==command and r["args"]==step["args"],"recorded command differs from source")
            projected.update(keys="",hints=[],recordedCommand=command,
                narration="程序化操作 · "+command+"（未验证手动操作路线，仅复盘实际结果）")
        out.append(projected)
    return out

def formal_steps(path,course,steps,expected_timeline):
    """Only complete, source-bound formal render proof can populate release pages."""
    proof=json.loads(Path(path).read_text(encoding="utf8"))
    digest=hashlib.sha256(Path(course).read_bytes()).hexdigest()
    need(proof.get("schema")=="bams.formal.shared.v1" and proof.get("verifiedGui") is False,"not a complete formal proof")
    need(proof.get("export",{}).get("source")=={f"courses/{Path(course).stem}/{Path(course).name}":digest},"different course source")
    need(proof.get("timeline")==expected_timeline,"different complete film timeline")
    evidence=proof["operationEvidence"]
    frame_counts=evidence["counts"]["frames"]
    need(set(frame_counts)==set(evidence["counts"]["steps"]) and all(type(v) is int and v>0 for v in frame_counts.values())
        and sum(frame_counts.values())==expected_timeline["outroStart"]-expected_timeline["introEnd"],"incomplete operation frame coverage")
    records=proof.get("records",[])
    start,end,total=(expected_timeline[k] for k in ("introEnd","outroStart","totalFrames"))
    need([r.get("sourceFrame") for r in records]==list(range(total)),"incomplete composed timeline")
    levels={r["step"]:r["level"] for r in evidence["steps"]}
    operation=records[start:end]
    need(all(r.get("kind")=="operation" and r.get("step") in levels for r in operation)
        and all(r.get("kind")=="intro" for r in records[:start])
        and all(r.get("kind")=="outro" for r in records[end:]),"composed operation records differ")
    need(Counter(levels[r["step"]] for r in operation)==frame_counts
        and set(r["step"] for r in operation)==set(levels),"operation frame grades differ")
    need(proof.get("operationManifestSha256")==evidence.get("sharedManifestSha256"),"operation evidence source binding differs")
    lesson=Path(course).parent/"output"/Path(course).stem/"lesson.mp4"
    need(lesson.is_file(),"formal lesson missing")
    with lesson.open("rb") as stream:actual=hashlib.file_digest(stream,"sha256").hexdigest()
    need(actual==proof.get("lessonSha256"),"formal lesson bytes differ")
    return operation_steps(steps,evidence)

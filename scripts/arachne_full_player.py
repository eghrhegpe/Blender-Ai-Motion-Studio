"""Read-only navigation for a verified V8 merged film, never the old short timeline.

The generated data is a presentation projection of the archived native steps.
It contains no executable geometry instruction or inferred keyboard sequence.
"""
import hashlib
from html import escape
import json
from pathlib import Path
import re
import sys

from arachne_native_batch_nav import native_batch_navigation, observation_rates
from arachne_timing_projection import check_duration, FIXED_MERGED, DIRECTED_MERGED, MAX_EVIDENCE_BYTES
from attribution_display import attribution_summary_text

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from scripts.teaching_facts import native_reveal_fact, native_annex_fact
from scripts.film_timing_query import project_arachne
HEX = re.compile(r"[0-9a-f]{64}")


def require(ok, message):
    if not ok:
        raise ValueError("Full-film navigation: " + message)


def read_hashed_bytes(path, expected):
    require(isinstance(expected, str) and HEX.fullmatch(expected), "invalid evidence digest")
    path = Path(path)
    require(not path.is_symlink() and path.is_file() and path.stat().st_size <= MAX_EVIDENCE_BYTES,
            "invalid evidence file")
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == expected, "evidence digest mismatch")
    return raw


def read_hashed(path, expected):
    return json.loads(read_hashed_bytes(path, expected))


def navigation(row, manifest_path, steps_path):
    """Bind presentation timing to the actual verified published video and state order."""
    manifest = read_hashed(manifest_path, row.get("manifestSHA256"))
    total = row["totalSteps"]
    require(manifest.get("schema") in (FIXED_MERGED, DIRECTED_MERGED)
            and manifest["schema"] == row.get("timingSchema", FIXED_MERGED)
            and manifest.get("scene") == row["scene"] and manifest.get("layout") == row["format"]
            and manifest.get("mode") == "full" and manifest.get("complete") is True
            and manifest.get("video") == row["video"]
            and manifest.get("totalSteps") == manifest.get("renderedSteps") == total
            and manifest.get("fps") == row["fps"] == 24
            and (manifest.get("width"), manifest.get("height")) == (row["width"], row["height"]),
            "wrong manifest scene, media or timing")
    source = manifest["source"]
    require(source["archiveSha256"] == row["sourceArchiveSha256"], "wrong archive")
    step_sha = source["stepsSha256"]
    spec_raw = read_hashed_bytes(steps_path, step_sha)
    spec = json.loads(spec_raw)
    require(spec.get("schema") == "arachne-full-derived-v1" and spec.get("scene") == row["scene"]
            and spec["sourceArchive"]["sha256"] == row["sourceArchiveSha256"],
            "wrong step source")
    steps, annex = spec["steps"], spec["glassAnnex"]
    require(type(spec["perPartReplayVerified"]) is bool, "invalid CLI proof status")
    require(len(steps) + int(bool(annex)) == total, "wrong step count")
    if manifest["schema"] == DIRECTED_MERGED:
        require(manifest.get("publicReleaseEligible") is True,
                "directed proof-only artifact is not a verified public film")
    timing = project_arachne(spec_raw, manifest)
    require(timing["complete"] and timing["sourceStart"] == 1 and timing["sourceEnd"] == total,
            "wrong projected source range")
    check_duration(row["durationSeconds"], timing["encodedFrameCount"])
    if manifest["schema"] == DIRECTED_MERGED or "encodedFrameCount" in row:
        require(type(row.get("encodedFrameCount")) is int and
                row["encodedFrameCount"] == timing["encodedFrameCount"], "wrong indexed encoded frame count")
    if "cover" in row:
        intro = manifest.get("introProof", {})
        require(row["introFrameCount"] == timing["introFrameCount"]
                and row["bodyFrameCount"] == timing["encodedFrameCount"] - timing["introFrameCount"]
                and intro.get("coverFrame") == row["cover"]["frame"] == 0
                and intro.get("coverSha256") == row["cover"]["sha256"],
                "registered production intro/cover differs from film manifest")
    # The directed manifest may contain multiple captures of the same step.
    # The shared timing projection verifies contiguous half-open intervals;
    # native source identity must still match on EVERY captured source row.
    frames_by_step = [[] for _ in range(total)]
    for f in manifest["frames"]:
        require(type(f.get("step")) is int and 1 <= f["step"] <= total, "frame step outside source")
        frames_by_step[f["step"]-1].append(f)
    require(all(frames_by_step), "missing original state capture")
    locator_evidence={}
    for shard in manifest.get('shards',[]):
        report=shard.get('exactAnchorProof')
        if report is None:continue
        require(manifest['schema']==DIRECTED_MERGED and report.get('policy')=='exact-pixel-v1',
                'unexpected exact locator evidence')
        hit=report.get('pixelFirstHitSteps');missing=report.get('missingRepresentativeSteps')
        r=shard['range']
        require(isinstance(hit,list) and isinstance(missing,list)
                and all(type(i) is int and r['start']<=i<=r['end']<=len(steps) for i in hit+missing)
                and len(set(hit+missing))==len(hit+missing)
                and not set(hit+missing)&locator_evidence.keys(),'invalid exact locator summary')
        locator_evidence.update({i:'pixel-first-hit-confirmed' for i in hit})
        locator_evidence.update({i:'representative-no-confirmed-locator' for i in missing})
    chapters, parts, notes = [], [], []
    note_index = {}
    cursor = 0
    for n, c in enumerate(spec["chapters"]):
        require(c["index"] == n and type(c["partCount"]) is int
                and c["endPartCount"] == cursor + c["partCount"], "non-contiguous chapter")
        if n == 0:
            require(c["partCount"] == 0, "first chapter is not empty")
            continue
        require(c["partCount"] > 0 and c["endPartCount"] <= len(steps), "invalid chapter range")
        end = c["endPartCount"]
        chapters.append({"index": n, "title": c["title"], "cue": c["chapterCue"],
                         "start": cursor, "end": end})
        for i in range(cursor, end):
            s = steps[i]
            require(s["chapter"] == n and s["chapterTitle"] == c["title"] and
                    all(f["step"] == f["visible"] == i + 1 and
                        f["name"] == s["name"] and f["node"] == s["node"] and
                        f["glassApplied"] is False and f["hasHistoricalKeys"] is False
                        for f in frames_by_step[i]),
                    "frame does not match native step")
            p, gui, teaching = s["params"], s["gui"], s["teaching"]
            require(gui["status"] == "candidate-not-executed" and teaching["status"] == gui["status"]
                    and "keys" not in gui and teaching["perPartReplayVerified"] is spec["perPartReplayVerified"],
                    "unsupported promotion of GUI evidence")
            require(p["name"] == s["name"], "part name mismatch")
            # Only the fields visible in the player are retained. Use the archived
            # candidate values verbatim; do not convert coordinates in JavaScript.
            ids = []
            for note in gui.get("notes", []):
                require(isinstance(note, str), "invalid GUI note")
                if note not in note_index:
                    note_index[note] = len(notes)
                    notes.append(note)
                ids.append(note_index[note])
            parts.append({"name": s["name"], "chapter": n,
                          **({"locatorEvidence":locator_evidence[i+1]} if i+1 in locator_evidence else {}),
                          "params": {k: v for k, v in p.items() if k != "name"},
                          "gui": {k: gui[k] for k in ("menu", "status", "positionXYZ_Zup_m", "dimensionsXYZ_Zup_m",
                                                     "rotationXYZ_Zup_deg") if k in gui},
                          "guiNoteIds": ids, "cli": teaching["singlePartCLI"]["shell"],
                          "teaching": {"perPartReplayVerified": teaching["perPartReplayVerified"],
                                       "geometry": {"sourcePart": teaching.get("geometry", {}).get("sourcePart")},
                                       "singlePartCLI": teaching["singlePartCLI"]}})
        cursor = end
    require(cursor == len(steps), "chapter ranges do not cover all parts")
    if annex:
        # The final native material import is an independent fixed one-second
        # state, not a director repetition or another hand-modeled part.
        final_span = timing["steps"][-1]
        require(annex["kind"] == "material-transform-not-native-part-add"
                and annex["chapter"] == len(spec["chapters"])
                and final_span["endFrame"] - final_span["startFrame"] == timing["fps"]
                and all(f["step"] == total and f["visible"] == len(steps)
                        and f["node"] is None and f["glassApplied"] is True and f["hasHistoricalKeys"] is False
                        for f in frames_by_step[-1]),
                "derived material state is not a separate final state")
        c = annex["chapter"]
        chapters.append({"index": c, "title": annex["chapterTitle"], "cue": annex["status"],
                         "start": len(steps), "end": total})
        parts.append({"name": annex["chapterTitle"], "chapter": c, "annex": True,
                      "params": {"affectedPanels": len(annex["nodeIndices"]),
                                 "opaqueMaterial": annex["opaqueMaterial"],
                                 "derivedMaterial": annex["derivedMaterial"]}})
    require(len(parts) == total, "step projection incomplete")
    require(all(isinstance(c["title"], str) and isinstance(c["cue"], str) for c in chapters)
            and all(isinstance(s["name"], str) for s in parts), "invalid display labels")
    batch_navigation = native_batch_navigation(spec)
    batch_units = ({u["index"]: u for u in batch_navigation["units"]
                    if u["kind"] == "native-batch"} if batch_navigation else {})
    for i, step in enumerate(steps):
        batch = batch_units[step["provenance"]["batch"]] if batch_units else None
        parts[i]["teachingFact"] = native_reveal_fact(step, batch)
    if annex:
        parts[-1]["teachingFact"] = native_annex_fact(annex)
    return {"scene": row["scene"], "stepsSha256": step_sha, "fps": timing["fps"], "totalSteps": total,
            "timing": timing,
            "coordinateFrame": spec["coordinateFrame"], "perPartReplayVerified": spec["perPartReplayVerified"],
            "chapters": chapters, "parts": parts, "guiNotes": notes,
            "batchNavigation": batch_navigation,
            "observationRates": ([1] * total if manifest["schema"] == DIRECTED_MERGED
                                 else observation_rates(spec, batch_navigation))}


def ready_entries(entries):
    return [entry for entry in entries if entry.get("mirror") is not None and entry.get("navigation") is not None]


def preferred_entry(entries):
    """One ordering for the player, detail page and directory cover."""
    candidates = ready_entries(entries) or entries
    return min(candidates, key=lambda e: (e["row"].get("timingSchema", FIXED_MERGED) != DIRECTED_MERGED,
                                           e["row"]["format"] != "portrait", e["row"]["format"])) if candidates else None


def player_output(scene):
    return f"arachne/full/{scene}.html"


def build_player(item, entries, attribution=None):
    """Return generated files for one scene. Never alter any old course/media asset."""
    ready = ready_entries(entries)
    if not ready:
        return {}
    # Only source-identical and time-identical verified mirrors can switch format.
    # A different full source remains downloadable in its own gallery row.
    # Prefer the verified semantic production film over a legacy portrait.
    # Never promise cross-format sync between different timing contracts.
    preferred = preferred_entry(ready)
    data = dict(preferred["navigation"])
    data["formats"] = {
        e["row"]["format"]: {"src": Path(e["out"]).name, "width": e["row"]["width"], "height": e["row"]["height"],
                             "download": e["download"],
                             **({"poster": Path(e["coverOut"]).name} if e.get("cover") is not None else {})}
        for e in ready if e["navigation"] == preferred["navigation"]
        and e["row"].get("timingSchema", FIXED_MERGED) == preferred["row"].get("timingSchema", FIXED_MERGED)
    }
    data["defaultFormat"] = preferred["row"]["format"]
    scene = item["id"]
    data["sourceCommit"] = preferred["row"]["sourceCommit"]
    derived = (preferred.get("observation") if preferred["row"].get("timingSchema", FIXED_MERGED) == FIXED_MERGED
               else None)
    observation_html = observation_button = observation_script = ""
    if derived is not None:
        plan = derived["plan"]
        chapter = next(c for c in data["chapters"] if c["index"] == plan["chapter"])
        data["observation"] = {
            "src": Path(derived["out"]).name, "receipt": Path(derived["receiptOut"]).name,
            "chapter": chapter["title"], "sourceRange": plan["sourceRange"],
            "fps": plan["fps"], "frames": plan["encodedFrameCount"],
            "durationSeconds": plan["durationSeconds"], "sampledCount": plan["sampledCount"],
            "samples": [{"step": x["step"], "kind": x["kind"], "startFrame": x["startFrame"],
                         "endFrame": x["endFrame"], "covered": [x["sourceStepsCoveredSincePrevious"][0],
                                                                x["sourceStepsCoveredSincePrevious"][-1]]}
                        for x in plan["sampledSequence"]],
        }
        secs = f"{plan['durationSeconds']:g}"
        observation_button = f'<button type="button" id="openObservation" aria-pressed="false">布局观摩 · {secs}秒</button>'
        observation_html = f'''<section id="layout-observation" class="scene-workspace" hidden>
<section class="scene-card-panel"><div class="scene-panel-head">布局观摩 · {escape(chapter['title'])}</div>
<div class="stage"><video id="observationVideo" controls playsinline preload="none" src="{escape(Path(derived['out']).name)}" aria-label="已验证布局观摩摘要"></video></div></section>
<section class="operation scene-card-panel"><div class="scene-panel-head">原片对应状态</div>
<p id="observationState">正在读取对应状态…</p><h2 id="observationPart"></h2><p id="observationCoverage"></p>
<p class="note">节选仅覆盖有布局证明的完整一章；代表件与未分类状态保留，重复生长采用原片真实检查点。它不是完整逐件教程。</p>
<div class="row"><button id="observationJump" type="button" disabled>回到该件完整步骤</button><button id="closeObservation" type="button">返回完整逐件</button></div>
<p class="note"><a href="{escape(Path(derived['receiptOut']).name)}">查看实际帧映射与证据</a></p><p id="observationStatus" role="status"></p>
</section></section>'''
        observation_script = '<script src="observation-player.js"></script>'
    data_script = ("globalThis.ARACHNE_FULL = " + json.dumps(data, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
                   .replace("\u2028", "\\u2028").replace("\u2029", "\\u2029") + ";\n")
    title = escape(item["title"])
    formats = "".join(f'<button type="button" data-format="{fmt}" aria-pressed="{str(fmt == data["defaultFormat"]).lower()}">'
                      + ("竖屏" if fmt == "portrait" else "横屏") + "</button>" for fmt in data["formats"]) if len(data["formats"]) > 1 else ""
    label = "横屏原片 · 完整画幅" if data["defaultFormat"] == "landscape" and not formats else "已验证完整成片"
    url = escape(data["formats"][data["defaultFormat"]]["src"], quote=True)
    poster = data["formats"][data["defaultFormat"]].get("poster")
    poster_attr = f' poster="{escape(poster, quote=True)}"' if poster else ""
    download = escape(preferred["download"], quote=True)
    batch = data.get("batchNavigation")
    batch_controls = (
        '<div class="row"><label for="batch">原生批次</label><select id="batch" disabled></select>'
        '<button type="button" id="batchEnd" disabled>批次完成态</button></div>'
    ) if batch else ""
    observe_control = ('' if preferred["row"].get("timingSchema", FIXED_MERGED) == DIRECTED_MERGED
                       else '<label><input type="checkbox" id="observe" disabled>智能观摩（重复件快进）</label>')
    pause_label = "自动暂停" if batch else "逐件自动暂停"
    pause_unit = (
        '<label for="pauseUnit">暂停单位</label><select id="pauseUnit" disabled>'
        '<option value="part" selected>逐件</option><option value="batch">原始批次</option></select>'
    ) if batch else ""
    html = f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} · 完整逐件回放</title><link rel="stylesheet" href="../scene-theme.css"><link rel="stylesheet" href="full-player.css">
<main><header><a href="../index.html">← 课程</a><span class="studio-brand">MOTION STUDIO / ARACHNE</span><h1>{title}</h1><span>{label} · {data['totalSteps']} 状态 · {len(data['chapters'])} 章</span></header>
<div class="source-credit">{escape(attribution_summary_text(attribution))} · 原生 CLI {observation_button}</div>
{observation_html}
<div id="fullWorkspace" class="scene-workspace"><section class="scene-card-panel"><div class="scene-panel-head">操作演示</div><div class="stage"><video id="video" controls playsinline preload="metadata" src="{url}"{poster_attr} aria-label="{title} 完整影片"></video></div></section>
<section class="operation scene-card-panel" aria-label="当前部件"><div class="scene-panel-head">当前操作与参数</div>
<div class="step-line"><span id="evidence"></span><span id="counter"></span></div>
<h2 id="partName">载入逐件记录…</h2>
<div id="teachingHUD" class="teaching-hud" aria-label="当前操作与参数"></div>
<details id="detail"><summary>查看真实参数、候选界面值与 CLI</summary><div id="params"></div></details></section></div>
<nav id="fullNavigation" aria-label="逐件跟练控制">
<div class="row"><label for="chapter">章节</label><select id="chapter" disabled></select></div>
{batch_controls}
<div class="row"><button id="prev" disabled aria-label="上一个部件">−1 步</button><button id="next" disabled aria-label="下一个部件">+1 步</button>
<label for="stepInput">第</label><input id="stepInput" type="number" min="1" max="{data['totalSteps']}" step="1" value="1" disabled><button id="go" disabled>跳转</button></div>
<div class="row"><button id="play" disabled>播放</button><label><input type="checkbox" id="practice" disabled>{pause_label}</label>{pause_unit}
{observe_control}
<label for="speed">速度</label><select id="speed" disabled><option value=".5">0.5×</option><option value="1" selected>1×</option><option value="1.5">1.5×</option><option value="2">2×</option><option value="3">3×</option></select>{formats}</div>
<p class="note" id="observeInfo"></p>
<p class="note" id="status" role="status">GUI 等效步骤未实证；不是原始键鼠录屏。</p>
</nav>
<footer><a id="fullDownload" href="{download}">下载完整 MP4</a><a href="../../docs/media/arachne/{scene}/tutorial.zip" download>完整离线 CLI 跟练包</a><a href="../../docs/media/arachne/{scene}/view.html">阶段导览</a><a href="../../docs/media/arachne/{scene}/player.html">历史窄窗版</a></footer>
</main><script src="{scene}-data.js"></script><script src="native-route.js"></script><script src="full-player.js"></script>{observation_script}</html>
"""
    files = {player_output(scene): html.encode(), f"arachne/full/{scene}-data.js": data_script.encode(),
            "arachne/full/full-player.js": (HERE / "media_frame_cursor.js").read_bytes() + b"\n" + (HERE / "arachne_full_player.js").read_bytes(),
            "arachne/full/full-player.css": (HERE / "arachne_full_player.css").read_bytes(),
            "arachne/full/native-route.js": (HERE / "arachne_native_route.js").read_bytes()}
    if derived is not None:
        files["arachne/full/observation-player.js"] = (HERE / "arachne_observation_player.js").read_bytes()
    return files

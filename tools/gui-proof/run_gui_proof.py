#!/usr/bin/env python3
"""Isolated Xvfb + real X input proof experiment. No publishing/CI side effects."""
from pathlib import Path
import argparse, hashlib, json, math, os, re, secrets, shutil, subprocess as sp, sys, time
HERE=Path(__file__).resolve().parent

def write(p,obj):
    p.write_text(json.dumps(obj, indent=2, allow_nan=False)+"\n")
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def require(c,msg):
    if not c: raise RuntimeError(msg)

def face_cycle(f):
    return min(tuple(f[i:]+f[:i]) for i in range(len(f)))
def canon(obj):
    # Ordered local data need not use identical vertex indexing.
    # Quantize only for comparison (raw full precision remains in evidence).
    vs=[tuple(round(v,6) for v in p) for p in obj["worldVertices"]]
    require(all(math.isfinite(v) for p in vs for v in p),"nonfinite geometry")
    fs=sorted(face_cycle([vs[j] for j in f]) for f in obj["faces"])
    es=sorted(tuple(sorted(vs[j] for j in e)) for e in obj["edges"])
    return dict(vertices=sorted(vs),faces=fs,edges=es)
def compare(actual,expected):
    ao,eo=actual["objects"],expected["objects"]
    checks={"sameVersion":actual["version"]==expected["version"] and actual["buildHash"]==expected["buildHash"],
            "sameObjectCount":len(ao)==len(eo),"guiNotBackground":not actual["background"]}
    if len(ao)==len(eo):
        checks["sameWorldMesh"]=all(canon(a)==canon(e) for a,e in zip(ao,eo))
        checks["sameMode"]=all(a["mode"]==e["mode"] for a,e in zip(ao,eo))
        checks["sameScale"]=all(all(abs(x-y)<1e-7 for x,y in zip(a["scale"],e["scale"])) for a,e in zip(ao,eo))
        checks["sameMatrix"]=all(all(abs(x-y)<1e-7 for ra,re in zip(a["matrix"],e["matrix"]) for x,y in zip(ra,re)) for a,e in zip(ao,eo))
    return checks

def probe(args):
    p=Path(args.out).resolve()
    nonce=os.environ["BAMS_GUI_NONCE"]
    env={**os.environ,"BAMS_GUI_ROOT":str(p),"LANG":"C.UTF-8","LC_ALL":"C.UTF-8"}
    sourceHashes={f:sha(HERE/f) for f in ("observer.py","reference.py","run_gui_proof.py")}
    actual_version=sp.check_output([args.blender,"--version"],text=True).splitlines()[0].replace("Blender ","")
    events=[]; receipt=None; proc=None; logs=[]; capture=None; capture_proc=None; capture_log=None
    def run(argv,record=False):
        start=time.monotonic_ns()
        r=sp.run(argv,env=env,stdout=sp.PIPE,stderr=sp.PIPE,text=True,timeout=10)
        if record:
            rec={"command":"xdotool","argv":argv,"monotonicNs":start,"completedNs":time.monotonic_ns(),
                 "exitCode":r.returncode,"stdout":r.stdout,"stderr":r.stderr}
            events.append(rec)
            with (p/"input-events.jsonl").open("a") as log: log.write(json.dumps(rec)+"\n")
        require(r.returncode==0,f"{argv} failed: {r.stderr}")
        return r.stdout.strip()
    def wait(pred,secs=20):
        end=time.monotonic()+secs
        while time.monotonic()<end:
            require(proc is None or proc.poll() is None,"Blender exited before ACK")
            require(not (p/"observer-error.json").exists(),"observer failure")
            v=pred()
            if v:return v
            time.sleep(.1)
        raise RuntimeError("timed out waiting for GUI")
    def request(id,op="snapshot"):
        tmp=p/"request.tmp"; write(tmp,{"id":id,"op":op,"nonce":nonce}); tmp.replace(p/"request.json")
        path=p/(id+".json")
        if op=="save":
            end=time.monotonic()+20
            while time.monotonic()<end and not path.is_file():
                require(proc.poll() in (None,0),"Blender crashed while saving")
                time.sleep(.1)
            require(path.is_file(),"save ACK timeout")
        else: wait(lambda:path.is_file())
        data=json.loads(path.read_text()); require(data["nonce"]==nonce and not data["background"],"invalid GUI ACK")
        return data
    def focus(wid,point):
        run(["xdotool","windowfocus","--sync",str(wid)])
        require(run(["xdotool","getwindowfocus"])==str(wid),"cannot prove focused Blender window")
        run(["xdotool","mousemove","--window",str(wid),str(point[0]),str(point[1])])
    def key(k):run(["xdotool","key",k],True)
    def type_text(t):run(["xdotool","type","--delay","70",t],True)
    def start_capture(wid):
        nonlocal capture,capture_proc,capture_log
        if not args.record:return
        capture=dict(status="not-verified",source="isolated real X11 Blender window",windowId=int(wid),display=env["DISPLAY"],audio=False)
        try:
            require(shutil.which("ffmpeg") and shutil.which("ffprobe"),"ffmpeg/ffprobe unavailable")
            argv=["ffmpeg","-hide_banner","-loglevel","warning","-f","x11grab","-draw_mouse","1",
                  "-framerate","24","-window_id",str(wid),"-i",env["DISPLAY"],"-an",
                  "-c:v","libx264","-preset","veryfast","-pix_fmt","yuv420p","-movflags","+faststart",
                  "-y",str(p/"scale-real.mp4")]
            capture.update(argv=argv,startMonoNs=time.monotonic_ns())
            capture_log=(p/"capture.log").open("w")
            capture_proc=sp.Popen(argv,env=env,stdin=sp.PIPE,stdout=capture_log,stderr=sp.STDOUT)
            time.sleep(.4)
            require(capture_proc.poll() is None,"ffmpeg x11grab failed early")
            capture["status"]="running"
        except Exception as e:
            capture.update(status="failed",reason=repr(e))
    def stop_capture(after=None):
        nonlocal capture_proc,capture_log
        if capture is None:return
        if capture_proc is not None:
            try:
                if capture_proc.poll() is None:
                    if after is not None: time.sleep(.4)
                    capture["stopMonoNs"]=time.monotonic_ns()
                    capture_proc.stdin.write(b"q\n"); capture_proc.stdin.flush()
                rc=capture_proc.wait(timeout=8)
                capture["exitCode"]=rc
                require(rc==0,"ffmpeg recording process exited nonzero")
                require(after is not None,"capture interrupted before GUI ACK")
                path=p/"scale-real.mp4"
                probe=json.loads(sp.check_output(["ffprobe","-v","error","-show_streams","-show_format","-of","json",str(path)],env=env,text=True,timeout=10))
                streams=probe["streams"]; duration=float(probe["format"]["duration"])
                require(len(streams)==1 and streams[0]["codec_type"]=="video" and streams[0]["codec_name"]=="h264","recording missing H264-only stream")
                require(1<=duration<=8,"recording unexpectedly short/long")
                capture.update(status="captured",path=path.name,sha256=sha(path),durationSeconds=duration,
                               width=streams[0]["width"],height=streams[0]["height"],afterAckMonoNs=after["monoNs"])
            except Exception as e:
                capture.update(status="failed",reason=repr(e))
            finally:
                if capture_proc.poll() is None:
                    capture_proc.kill(); capture_proc.wait()
                if capture_proc.stdin is not None:capture_proc.stdin.close()
                capture_proc=None
        if capture_log is not None:
            capture_log.close(); capture_log=None
        write(p/"capture.json",capture)
    try:
        require(actual_version==args.version,f"version mismatch: expected {args.version}; found {actual_version}")
        with (p/"reference.log").open("w") as log:
            sp.run([args.blender,"--background","--factory-startup","--python-exit-code","1","--python",str(HERE/"reference.py")],env=env,stdout=log,stderr=sp.STDOUT,check=True,timeout=60)
        for f in ["expected-start.json","expected-cube.json","expected-scale.json"]: require((p/f).is_file(),f"reference missing {f}")
        log=(p/"blender.log").open("w"); logs.append(log)
        proc=sp.Popen([args.blender,"--factory-startup","--window-geometry","0","0","1200","800","--python",str(HERE/"observer.py")],env=env,stdout=log,stderr=sp.STDOUT)
        def find_window():
            r=sp.run(["xdotool","search","--onlyvisible","--pid",str(proc.pid)],env=env,capture_output=True,text=True)
            if r.returncode!=0:return None
            ids=r.stdout.strip().splitlines()
            return ids[-1] if ids else None
        wid=wait(find_window,45)
        initial=request("initial")
        focus(wid,initial["viewportCenter"]); key("Escape"); time.sleep(1)
        start=request("start")
        require(start["objects"]==[],"not empty scene")
        focus(wid,start["viewportCenter"]); setup_index=len(events)
        key("F3"); time.sleep(.8); type_text("Add Cube"); time.sleep(.5); key("Return"); time.sleep(1)
        before=request("before")
        setup_events=events[setup_index:]
        setup_result=compare(before,json.loads((p/"expected-cube.json").read_text()))
        require(all(setup_result.values()),f"cube setup failed geometry comparison: {setup_result}")
        require(len(before["objects"])==1 and before["active"]==before["objects"][0]["name"],"wrong selected object")
        run(["import","-window",str(wid),str(p/"before.png")])
        focus(wid,before["viewportCenter"]); scale_index=len(events)
        start_capture(wid)
        key("s"); time.sleep(.5); type_text("0.25"); time.sleep(.4); key("Return"); time.sleep(.9)
        after=request("after")
        run(["import","-window",str(wid),str(p/"after.png")])
        stop_capture(after)
        scale_events=events[scale_index:]
        expected=json.loads((p/"expected-scale.json").read_text())
        checks=compare(after,expected)
        a,b=after["objects"][0],before["objects"][0]
        checks["localTopologyAndCoordinatesUnchanged"]=all(a[k]==b[k] for k in ("vertices","edges","faces"))
        checks["selectionUnchanged"]=after["active"]==before["active"] and all(a[k]==b[k] for k in ("selected","selectedVertices","selectedEdges","selectedFaces"))
        checks["exactRealInput"]=len(scale_events)==3 and all(e["exitCode"]==0 for e in scale_events)
        require(all(checks.values()),f"scale proof failed: {checks}")
        final=request("saved","save"); require(final["objects"]==after["objects"],"save changed mesh")
        require(proc.wait(timeout=15)==0,"GUI exited nonzero")
        require((p/"actual.blend").is_file(),"actual blend missing")
        receipt=dict(schema="bams.gui.evidence.v1",case="cube-scale",sessionNonce=nonce,blenderVersion=after["version"],buildHash=after["buildHash"],sourceSha256=sourceHashes,
            result="pass",setup=dict(inputEvents=setup_events,before=start,after=before,comparison=setup_result),
            steps=[dict(id=1,command="S 0.25",inputEvents=scale_events,before=before,after=after,expected=expected,comparison=checks,images={"before":{"path":"before.png","sha256":sha(p/"before.png")},"after":{"path":"after.png","sha256":sha(p/"after.png")}})])
        write(p/"receipt.json",receipt)
        write(p/"events.json",scale_events)
        print("PASS: genuine X input scale geometry matches independent Blender reference",flush=True)
    finally:
        if capture_proc is not None: stop_capture()
        if proc is not None and proc.poll() is None:
            proc.terminate()
            try:proc.wait(timeout=10)
            except sp.TimeoutExpired:proc.kill();proc.wait()
        for l in logs:l.close()
        if receipt is None: write(p/"failure.json",{"result":"not-verified","version":actual_version})
        manifest={f.name:sha(f) for f in sorted(p.iterdir()) if f.is_file() and f.name!="SHA256SUMS.json"}
        write(p/"SHA256SUMS.json",manifest)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--out",required=True)
    ap.add_argument("--blender",default="blender")
    ap.add_argument("--version",required=True,help="Exact version of independently selected Blender binary")
    ap.add_argument("--record",action="store_true",help="Optionally capture actual isolated X11 window during scale; recording failure does not invalidate geometry")
    ap.add_argument("--nonce",help="Externally supplied lowercase hex32 session nonce; defaults to a fresh random nonce")
    ap.add_argument("--_isolated",action="store_true",help=argparse.SUPPRESS)
    args=ap.parse_args()
    if args.nonce is not None and re.fullmatch(r"[0-9a-f]{32}",args.nonce) is None:
        ap.error("--nonce must be exactly 32 lowercase hexadecimal digits")
    if args._isolated:
        require(args.nonce and os.environ.get("BAMS_GUI_NONCE")==args.nonce and os.environ.get("DISPLAY"),"must use own Xvfb wrapper with matching nonce")
        probe(args); return
    out=Path(args.out).resolve(); out.mkdir(parents=True,exist_ok=False)
    missing=[v for v in ("xvfb-run","Xvfb","xdotool","xauth","import",args.blender) if not shutil.which(v)]
    if missing:
        write(out/"failure.json",{"result":"not-verified","missing":missing})
        raise SystemExit("Missing real GUI dependencies: "+", ".join(missing))
    nonce=args.nonce or secrets.token_hex(16)
    env={**os.environ,"BAMS_GUI_NONCE":nonce}
    cmd=["xvfb-run","-a","-s","-screen 0 1440x900x24 -nolisten tcp",sys.executable,str(Path(__file__).resolve()),
         "--out",str(out),"--blender",args.blender,"--version",args.version,"--nonce",nonce,"--_isolated"]
    if args.record: cmd.append("--record")
    raise SystemExit(sp.run(cmd,env=env,timeout=150).returncode)
if __name__=="__main__":main()

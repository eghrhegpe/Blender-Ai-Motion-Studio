#!/usr/bin/env python3
"""Native Arachne 0.4.0 parameterized source for Meridian 48.
Usage: python3 build.py OUTPUT_DIRECTORY [ARACHNE_EXECUTABLE]
Each invocation requires a new output directory; no archive bytes are rewritten.
"""
import hashlib, json, math, os, pathlib, subprocess, sys, time, zipfile
from datetime import datetime, timezone

DEFAULT = '/tmp/opus-shared/runtime/opt/arachne/resources/workspace/workbench/console/arachne'
out = pathlib.Path(sys.argv[1]).resolve()
cli = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else DEFAULT).resolve()
out.mkdir(parents=True)
env = dict(os.environ, ARACHNE_DATA_DIR=str(out/'data'))
receipts = out/'receipts'
receipts.mkdir()
calls = []
started = time.perf_counter()

def write(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False)+'\n')

def run(label, *args, record=True):
    cmd = [str(cli), *args]
    start = time.perf_counter()
    with (receipts/(label+'.stdout')).open('wb') as stdout, (receipts/(label+'.stderr')).open('wb') as stderr:
        p = subprocess.run(cmd, stdout=stdout, stderr=stderr, env=env, cwd=out)
    calls.append(dict(label=label, command=cmd, returncode=p.returncode, seconds=time.perf_counter()-start))
    write(receipts/'commands.json', calls)
    p.check_returncode()

brass = dict(name='Satin brass', color='#C69444', metallic=0.82, roughness=0.37)
blue = dict(name='Blued steel', color='#172D3B', metallic=0.48, roughness=0.42)
parts = [dict(name='Meridian brass annulus', shape='ring', size=[0.180,0.008,0.180], radius=0.070, material=brass)]
for i in range(48):
    major = i % 4 == 0
    angle_deg = i*7.5
    a = math.radians(angle_deg)
    length = 0.012 if major else 0.006
    r = 0.088 - length/2
    parts.append(dict(
        name=f'Tick {i:02d} '+('major' if major else 'minor'),
        shape='cube', size=[length,0.0015,0.0016],
        position=[r*math.cos(a),0.00475,r*math.sin(a)], rotation=[0,-angle_deg,0],
        material=blue,
    ))
write(out/'parts.json', parts)
run('00_version','--version')
run('01_parts_schema','studio','schema','parts')
run('02_create','project','create','--name','Meridian 48','--file','design.json','--json')
run('03_add','part','add','--file','design.json','--from','parts.json','--json')
run('04_list_source','part','list','--file','design.json','--json')
run('05_save','project','save','--file','design.json','--output','final.arcd','--json')
with zipfile.ZipFile(out/'final.arcd') as z:
    assert z.testzip() is None
    glb_path = 'registration/model.glb'
    (out/'final.glb').write_bytes(z.read(glb_path))
run('06_list_archive','part','list','--archive','final.arcd','--json')
write(out/'build.summary.json', dict(
    elapsed_seconds=time.perf_counter()-started,
    completed_utc=datetime.now(timezone.utc).isoformat(),
    command_seconds=sum(call['seconds'] for call in calls),
    successful_cli_calls=len(calls), native_modeling_cli_calls=1,
    native_source='design.json', archive_payload=glb_path,
    sha256={k:hashlib.sha256((out/k).read_bytes()).hexdigest() for k in ('parts.json','design.json','final.arcd','final.glb')},
))

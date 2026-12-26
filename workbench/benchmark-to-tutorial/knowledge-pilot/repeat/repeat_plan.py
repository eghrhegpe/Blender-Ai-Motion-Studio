"""Select teaching shots, not observations. Evidence contains every loop iteration."""
import argparse,json,hashlib
from pathlib import Path
P=argparse.ArgumentParser(description=__doc__)
P.add_argument("trace",type=Path);P.add_argument("root",type=Path);P.add_argument("out",type=Path)
P.add_argument("--choose",action="append",required=True,help="sourceLine[:column]=label, human selection of family only")
a=P.parse_args()
t=json.loads(a.trace.read_bytes())
assert t["prefix"]["ok"]
s=t["source"]
source=(a.root/s["file"]).read_bytes();assert hashlib.sha256(source).hexdigest()==s["sha256"]
lines=source.decode().splitlines()
plans=[]
for option in a.choose:
 loc,title=option.split("=",1);ls=loc.split(":")
 matches=[(i,m) for i,m in enumerate(t["loops"]) if m["line"]==int(ls[0]) and (len(ls)==1 or m["column"]==int(ls[1])) and m["function"]==s["export"]]
 assert len(matches)==1,(loc,matches)
 i,m=matches[0]; iterations=[ev for ev in t["iterations"] if ev["loop"]==i]
 assert len(iterations)>1 and len({tuple(q["sourceStack"]) for q in iterations})==1
 plans.append(dict(loop=i,title=title,site=m,indices=[ev["id"] for ev in iterations],excerpt="\n".join(lines[m["line"]-1:m["endLine"]])))
a.out.write_text(json.dumps({"source":s,"plans":plans},ensure_ascii=False,indent=2))

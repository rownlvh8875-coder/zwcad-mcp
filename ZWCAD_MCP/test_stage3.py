import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent))
from codex_client import Codex
import ZWCAD_MCP_2026 as m
if "--run-test" not in sys.argv:sys.exit("Explicit test only. Read the manual first.")
from pathlib import Path
import os,sys,json,math,hashlib,time,shutil

import ZWCAD_MCP_2026 as m
a,base=m.connect()
f=Path(base.FullName)
assert f.name=="HJ_ZWCAD_MCP_TEST.dwg" and f.parent.parent==Path.home()/"Documents/ZWCAD_MCP/Drawings"
assert base.ModelSpace.Count==9 and base.ModelSpace.Item(6).TextString=="HJ중공업 토목영업팀 MCP 테스트" and base.Saved
digest=hashlib.sha256(f.read_bytes()).digest()
with Codex("civil_"+m.new_id()[:8]+".jsonl") as x:
    s=x.tool("summary");did=s["drawing_id"]
    assert s["drawing"]==f.name and set(x.tools)==set(m.BY_NAME)
    assert [e["handle"] for e in x.tool("entities",drawing_id=did)["entities"]][:7]==["64","65","66","67","68","69","6A"],"Handle set mismatch"
    def call(name,**kw):return x.tool(name,drawing_id=did,**kw)
    def survey(**kw):
        r=call("survey",**kw)
        while not r["complete"]:r=call("survey",resume=r["resume"])
        return r
    assert not any(r["xref"] for r in call("context")["blocks"])
    assert survey(box=[[350,100],[650,400]])["summary"]["types"]=={"circle":1}
    seg=call("stations",handle="64",origin=100)
    assert [r["length"] for r in seg["rows"]]==[1000,500,1000,500] and seg["rows"][-1]["to_station"]==3100
    snap=survey(mapping=[{"layer":"HJ_BOUNDARY","structure":"시험 경계"}])["snapshot"]
    for section,n in [("layers",5),("structures",1),("texts",1),("dimensions",2),("problems",0),("blocks",0),("objects",9)]:
        assert call("results",snapshot=snap,section=section)["total"]==n
    out=call("export",snapshot=snap,formats=["csv","xlsx","plan"],title="토목영업팀 MCP 시험 도면",confirmed=True)
    if "basic" in sys.argv:sys.exit(0)
    copy=call("work",mode="copy");did=copy["drawing_id"]
    assert copy["editable_work"] and copy["drawing"].startswith("Copy_")
    a,w=m.connect()
    assert w.Name==copy["drawing"]
    def plan(op,**args):return call("plan",action=dict(op=op,**args))["plan_id"]
    def act(op,**args):
        token=plan(op,**args)
        return call("apply",plan_id=token,confirmed=True)["applied"]
    token=plan("set_color",handle="65",color=2)
    base.Activate();time.sleep(.45);w.Activate();time.sleep(.45)
    call("apply",plan_id=token,confirmed=True,expect="STALE")
    arc=act("arc",center=[260,250],radius=75,start_deg=0,end_deg=180,layer="HJ_STRUCTURE")
    assert math.isclose(arc["length"],math.pi*75)
    assert call("stations",handle=arc["handle"])["rows"][0]["shape"]=="arc"
    txt=act("mtext",point=[690,425],width=220,height=18,value="구조물 시험",korean=True,layer="HJ_TEXT")
    assert act("replace_text",handle=txt["handle"],value="구조물 변경 시험")["TextString"]=="구조물 변경 시험"
    line=act("polyline",vertices=[[100,120],[200,120],[200,180]],closed=False,layer="HJ_STRUCTURE")
    assert math.isclose(line["length"],160) and "area" not in line
    act("line",start=[175,70],end=[75,70],layer="HJ_STRUCTURE")
    act("rotate",base=[825,70],degrees=90,handle="69")
    assert math.isclose(act("scale",factor=1.2,base=[825,70],handle="69")["length"],120)
    rows=act("style_many",handles=["65","66"],layer="HJ_CENTER",color=5,linetype="Continuous",lineweight=35)["objects"]
    assert all(r["color"]==5 and r["Lineweight"]==35 for r in rows)
    assert act("layer_visibility",layer="HJ_DIM",on=False)["on"] is False
    assert act("layer_visibility",layer="HJ_DIM",on=True)["on"] is True
    lab=act("length_label",handle="69",point=[730,205],height=14,layer="HJ_TEXT",prefix="연장")
    assert "120" in lab["TextString"]
    hatch=act("hatch",handle="67",pattern_scale=4,layer="HJ_STRUCTURE")
    assert "hatch" in hatch["type"].lower()
    after=call("save",confirmed=True)
    did=after["drawing_id"]
    assert hashlib.sha256(f.read_bytes()).digest()==digest
    cur=survey()
    now=cur["snapshot"]
    print(cur,flush=True)
    issues=cur["summary"]["issue_counts"]
    assert issues["OPEN"]==1 and issues["DUPLICATE_CANDIDATE"]==1
    assert call("results",snapshot=now,section="problems")["total"]>=2
    diff=call("compare",before=snap,after=now,confirmed_same_basis=True)
    assert diff["counts"]["added"]==6 and diff["counts"]["modified"]>=3
    call("results",snapshot=now,section="changes")
    call("results",snapshot=now,section="delta")
    out2=call("export",snapshot=now,formats=["csv","xlsx","changes"],title="시험 도면 변경 비교",confirmed=True)
    call("forget")
    call("results",snapshot=now,section="objects",expect="SNAPSHOT")
    print("ALL PASS")

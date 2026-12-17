import sys
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent))
from codex_client import Codex
import ZWCAD_MCP_2026 as m
if "--run-test" not in sys.argv:sys.exit("Explicit test only. Read the manual first.")
import math,sys,os,shutil,json
from pathlib import Path
log="draw_"+m.new_id()[:8]+".jsonl"
name="HJ_ZWCAD_MCP_TEST"
text="HJ중공업 토목영업팀 MCP 테스트"
with Codex(log) as x:
    s=x.tool("summary")
    assert s["drawing"]==sys.argv[2] and not s["editable_work"]
    x.tool("plan",expect="ORIGINAL_PROTECTED",drawing_id=s["drawing_id"],action={"op":"line","start":[0,0],"end":[1,1]})
    w=x.tool("work",drawing_id=s["drawing_id"],mode="blank")
    assert w["editable_work"] and not w["model_entities"]
    did=w["drawing_id"]
    def act(op,**args):
        pid=x.tool("plan",drawing_id=did,action=dict(op=op,**args))["plan_id"]
        return x.tool("apply",drawing_id=did,plan_id=pid,confirmed=True)["applied"]
    for layer,aci in [("BOUNDARY",1),("CENTER",2),("STRUCTURE",3),("TEXT",7),("DIM",4)]:
        act("new_layer",name="HJ_"+layer,color=aci)
    r=act("rectangle",p1=[0,0],p2=[1000,500],layer="HJ_BOUNDARY")
    h=act("line",start=[-25,200],end=[1025,200],layer="HJ_STRUCTURE")["handle"]
    act("set_layer",handle=h,layer="HJ_CENTER")
    act("set_color",handle=h,color=2)
    act("move",handle=h,delta=[0,50])
    act("line",start=[500,-25],end=[500,525],layer="HJ_CENTER")
    c=act("circle",center=[500,250],radius=100,layer="HJ_STRUCTURE")
    # Matched short structure marks, mirrored by copying the left one.
    mark=act("line",start=[75,70],end=[175,70],layer="HJ_STRUCTURE")
    act("copy",handle=mark["handle"],delta=[750,0])
    act("text",point=[5,550],value=text,height=34,korean=True,layer="HJ_TEXT")
    for end,location in [([1000,0],[500,-80]),([0,500],[-80,250])]:
        act("aligned_dim",start=[0,0],end=end,location=location,height=22,layer="HJ_DIM")
    act("fit")
    def check(did):
        l=x.tool("layers",drawing_id=did)
        assert {a["name"]:a["color"] for a in l["layers"] if a["name"].startswith("HJ_")}==dict(HJ_BOUNDARY=1,HJ_CENTER=2,HJ_STRUCTURE=3,HJ_TEXT=7,HJ_DIM=4)
        rows=x.tool("entities",drawing_id=did,details=True)["entities"]
        print(json.dumps(rows,ensure_ascii=False),flush=True)
        assert len(rows)==9
        assert rows[0]["closed"]
        assert rows[1]["Layer" if "Layer" in rows[1] else "layer"]=="HJ_CENTER" and rows[1]["color"]==2 and rows[1]["StartPoint"][1]==250
        assert rows[5]["StartPoint"][0]==825
        assert rows[6]["TextString"]==text and rows[6]["StyleName"]=="HJ_Malgun"
        assert [e["Measurement"] for e in rows[-2:]]==[1000,500]
        for i,m in ((0,[500000,3000]),(3,[math.pi*10000,math.tau*100])):
            assert all(math.isclose(rows[i][k],j,abs_tol=1e-6) for k,j in zip(("area","length"),m))
        assert x.tool("measure",drawing_id=did)["complete"]
    check(did)
    assert x.tool("summary")["drawing_id"]==did
    save=x.tool("save",drawing_id=did,test_name=name,confirmed=True)
    assert save["drawing"]==name+".dwg"
    check(save["drawing_id"])
    dest=Path.home()/save["folder"]/save["drawing"]
    print("DWG",dest)

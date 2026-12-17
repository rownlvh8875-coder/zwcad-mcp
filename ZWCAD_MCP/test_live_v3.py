"""Explicit end-to-end check. Only edit new blank drawings created by this session."""
from pathlib import Path
import sys,math,json,time,hashlib,shutil,csv
sys.path.insert(0,str(Path(__file__).resolve().parent))
import ZWCAD_MCP_2026 as m
from codex_client import Codex
if not __debug__ or len(sys.argv)!=3 or sys.argv[1]!="--run-test":
    sys.exit('Run with --run-test "active tab name.dwg" after checking the manual.')
a,original=m.connect()
def state():
    return [original.ModelSpace.Count,original.Layers.Count,original.GetVariable("DBMOD"),original.Saved]
assert original.Name==sys.argv[2] and original.GetVariable("CMDACTIVE")==0
before=state()
dest=Path.cwd()/("HJ_v3_"+m.new_id()[:10])
dest.mkdir(exist_ok=False)
print(dest,flush=True)
saved=[]; report={"time":m.now().isoformat(),"version":m.VERSION}
def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def test(x):
    assert set(x.tools)==set(m.BY_NAME)
    summary=x.tool("summary")
    assert summary["drawing"]==original.Name and not summary["editable_work"]
    did=summary["drawing_id"]
    def call(tool_name,/,**args):return x.tool(tool_name,drawing_id=did,**args)
    call("plan",action={"op":"fit"},expect="ORIGINAL_PROTECTED")
    def draw(op,**kw):
        plan=call("plan",action={"op":op,**kw})
        assert plan["preview"]["action"]==dict(op=op,**kw)
        return call("apply",plan_id=plan["plan_id"],confirmed=True)["applied"]
    def survey(**args):
        r=call("survey",**args)
        while not r["complete"]:r=call("survey",resume=r["resume"])
        return r
    def verify_context():
        r=call("context")
        while True:
            assert all(b["xref"] is False for b in r["blocks"])
            if r["next_offset"] is None:break
            r=call("context",offset=r["next_offset"])
        assert r["insunits"]==4 and r["variables"]["WORLDUCS"]==1
    def points(*pts):return [[1000*xx,1000*yy] for xx,yy in pts]
    opts=dict(conversion=dict(verified=True,metres_per_unit=.001,sqm_per_pyeong=400/121),
              mapping=[dict(layer="HJ_ALIGNMENT",structure="시험 중심선")])
    def build(revised):
        nonlocal did
        w=call("work",mode="blank")
        did=w["drawing_id"]
        assert w["editable_work"] and w["model_entities"]==0
        app,doc=m.connect()
        assert doc.Name==w["drawing"] and m.identity(doc)!=m.identity(original) and not doc.FullName and doc.GetVariable("DWGTITLED")==0
        x.log=dest/"synthetic.jsonl"
        verify_context()
        for layer,color in [("HJ_A",3),("HJ_B",4),("HJ_CUT",1),("HJ_ALIGNMENT",5),("HJ_HATCH",2),("HJ_NOTE",7)]:
            draw("new_layer",name=layer,color=color)
        if revised:draw("new_layer",name="HJ_REVISION",color=5)
        outer=points((0,0),(100,0),(100,60),(0,60))
        if revised:outer=[outer[i] for i in (2,1,0,3)]
        p=draw("polyline",vertices=outer,closed=True,layer="HJ_A")
        q=draw("rectangle",p1=[80000,10000],p2=[160000 if revised else 145000,70000],layer="HJ_B")
        tri=draw("polyline",vertices=points((20,10),(50,10),(35,30)),closed=True,layer="HJ_CUT")
        box=draw("rectangle",p1=[150000,40000],p2=[170000,55000],layer="HJ_CUT")
        route=draw("polyline",vertices=points((5,36),(60,36),(100,36),(152,36)),closed=False,
                   bulges=[0,-math.tan(math.pi/8),0],layer="HJ_ALIGNMENT")
        expected=107000+math.pi*10000*math.sqrt(2)
        assert math.isclose(route["length"],expected,rel_tol=1e-10),route
        if revised:draw("set_color",handle=route["handle"],color=1)
        hatch=draw("hatch",handle=tri["handle"],layer="HJ_HATCH",pattern_scale=650)
        assert "hatch" in hatch["type"].lower()
        draw("text",point=[4800,51000],height=3600,value="시험 사업구역",korean=True,layer="HJ_NOTE")
        draw("fit")
        assert doc.ModelSpace.Count==7
        call("plan",action=dict(op="hatch",handle=route["handle"],layer="HJ_HATCH",pattern_scale=500),expect="BOUNDARY")
        result=call("save",confirmed=True);did=result["drawing_id"]
        source=Path.home()/result["folder"]/result["drawing"]
        assert source.is_file() and source.samefile(doc.FullName) and doc.Saved
        saved.append((doc,source,digest(source)))
        target=dest/("변경후.dwg" if revised else "변경전.dwg")
        shutil.copyfile(source,target)
        assert digest(target)==digest(source)
        verify_context()
        inventory=call("inventory")
        assert inventory["scanned"]==7 and inventory["types"]==dict(polyline=5,hatch=1,text=1)
        r=survey(**opts);sid=r["snapshot"]
        assert r["summary"]["count"]==7
        objects=call("results",snapshot=sid,section="objects")["rows"]
        ids=[v["handle"] for v in (p,q,tri,box,route)]
        assert [obj["handle"] for obj in objects[:5]]==ids
        actual=objects[4]
        assert math.isclose(actual["bulges"][1],-math.tan(math.pi/8)) and actual["bulges"]==[doc.HandleToObject(route["handle"]).GetBulge(i) for i in range(3)]
        assert math.isclose(objects[5]["Area"],300000000,rel_tol=1e-7),objects[5]
        assert objects[6]["TextString"]=="시험 사업구역"
        seg=call("stations",handle=route["handle"])
        assert [u["shape"] for u in seg["rows"]]==["line","arc","line"]
        area=call("net_area",name="시범 부지",snapshot=sid,include=ids[:2],exclude=ids[2:4])
        expect=[10800,1000,9800,450,150,9350] if revised else [9900,1000,8900,300,300,8600]
        assert all(math.isclose(area[k]/1e6,v) for k,v in zip(("gross","overlap","union","deduction","outside","net"),expect)),area
        assert math.isclose(area["net_sqm"],expect[-1]) and math.isclose(area["net_pyeong"],expect[-1]*121/400)
        call("net_area",name="오류",snapshot=sid,include=ids[-1:],expect="BOUNDARY")
        call("net_area",name="오류",snapshot=sid,include=ids[:1],exclude=ids[:1],expect="HANDLES")
        print("fixture",revised,"saved",ids,"net",area["net_sqm"],flush=True)
        report["after" if revised else "before"]=dict(objects=len(objects),handles=ids,net=area["net_sqm"],pyeong=area["net_pyeong"],cad_length=route["length"],cad_hatch_area=objects[5]["Area"],sha256=digest(source))
        return sid,ids
    old,left=build(False)
    new,right=build(True)
    assert all(a!=b for a,b in zip(left,right))
    checked=call("compare",before=old,after=new,method="geometry",confirmed_same_basis=True,
                 area_pairs=[dict(before_name="시범 부지",after_name="시범 부지")])
    assert checked["area_delta"][0]["net_sqm_delta"]==750
    report["area_delta"]=checked["area_delta"][0]
    assert checked["counts"]==dict(added=1,removed=1,modified=1,unsupported=4) and checked["matched_pairs"]==4,checked
    delta=call("results",snapshot=new,section="delta")["rows"]
    assert next(r for r in delta if r["layer"]=="HJ_B")["area_delta"]==900000000
    report["compare"]=checked["counts"];report["matches"]=checked["matched_pairs"]
    r=call("chainage",snapshot=new,name="시험 중심선",handle=right[-1],interval=10000,origin=0,lateral=2500,limit=5)
    rows=list(r["rows"])
    while r["next_offset"] is not None:
        r=call("chainage",snapshot=new,name="시험 중심선",offset=r["next_offset"],limit=5)
        rows.extend(r["rows"])
    assert len(rows)==17 and rows[0]["offset_y"]==38500 and rows[-1]["x"]==152000
    assert math.isclose(rows[-1]["distance"],report["after"]["cad_length"])
    assert math.isclose(math.hypot(rows[7]["x"]-80000,rows[7]["y"]-16000),20000*math.sqrt(2))
    report["stations"]=len(rows)
    print("verified stations and comparison",report["compare"],flush=True)
    exports=call("export",snapshot=new,formats=["takeoff","changes","csv","xlsx"],area_name="시범 부지",route_name="시험 중심선",confirmed=True)
    out=Path.home()/exports["folder"]
    for name in exports["files"]:shutil.copyfile(out/name,dest/name)
    for name,n in [("측점",17),("순면적",1),("순면적 증감",1),("변경",7),("객체",7)]:
        with (dest/(name+".csv")).open(encoding="utf-8-sig",newline="") as f:
            assert len(list(csv.reader(f)))==n+1
    assert (dest/"HJ.xlsx").stat().st_size>8000 and (dest/"takeoff.pdf").exists()
    call("forget")
    call("chainage",snapshot=new,name="시험 중심선",expect="SNAPSHOT")
    x.log=None
    report["files"]=exports["files"]
    print("verified reports",exports["files"],flush=True)

try:
    with Codex(None,timeout=420) as x:
        test(x)
finally:
    for doc,path,h in reversed(saved):
        if doc.Saved and not doc.GetVariable("DBMOD") and Path(doc.FullName)==path and digest(path)==h:
            doc.Close(False)
    if m.identity(a.ActiveDocument)!=m.identity(original):
        print("Check active tab before proceeding.")
assert state()==before
m.assert_active(a,original)
report["original_unchanged"]=True
report["finished"]=m.now().isoformat()
(dest/"verification.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf8")
print("ALL PASS",flush=True)


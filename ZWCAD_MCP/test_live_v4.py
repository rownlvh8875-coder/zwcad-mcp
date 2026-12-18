"""Opt-in integration test. Only a NEW hidden COM process may receive fixture writes."""
import sys,math,json,os,time,shutil,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import ZWCAD_MCP_2026 as m
from win32com.client import dynamic
import win32process,pythoncom,pywintypes

def pid(app):return win32process.GetWindowThreadProcessId(app.HWND)[1]

def isolated():
    previous=set(win32process.EnumProcesses())
    for attempt in range(2):
        app=dynamic.Dispatch(pythoncom.CoCreateInstance(pywintypes.IID("ZWCAD.Application.2026"),None,pythoncom.CLSCTX_LOCAL_SERVER,pythoncom.IID_IDispatch))
        current=pid(app)
        if current not in previous:break
    if current in previous or app.Visible or not str(app.Version).startswith("2026"):
        raise RuntimeError("No separate hidden ZWCAD. No writes permitted.")
    print("New hidden ZWCAD",current,flush=True)
    return app

def build(a,dest,extend=None):
    assert not a.Visible and a.Documents.Count<=1
    d=a.ActiveDocument if a.Documents.Count else a.Documents.Add()
    def empty(doc):
        m.assert_active(a,doc)
        assert not doc.FullName and doc.ModelSpace.Count==0 and doc.GetVariable("CMDACTIVE")==0 and not a.Visible
        assert doc.GetVariable("INSUNITS")==4 and doc.GetVariable("WORLDUCS")==1
    def pt(x,y):return m.vector([1000*x,1000*y,0])
    def rect(b,x,y,w,h,layer):
        e=b.AddLightWeightPolyline(m.vector([1000*t for t in [x,y,x+w,y,x+w,y+h,x,y+h]]))
        e.Closed=True;e.Layer=layer
        return e
    def line(b,x,y,u,v,layer):
        e=b.AddLine(pt(x,y),pt(u,v));e.Layer=layer
        return e
    def insert(b,name,x,y,scale,theta=0,layer="0"):
        e=b.InsertBlock(pt(x,y),name,float(scale),float(scale),float(scale),float(theta));e.Layer=layer
        return e
    def save(doc,path):
        assert not a.Visible and not path.exists()
        m.assert_active(a,doc)
        doc.SaveAs(str(path));assert doc.Saved and path.samefile(doc.FullName)
    empty(d)
    for name in ["S4_PIPE","S4_PAD"]:d.Layers.Add(name)
    sub=d.Blocks.Add(pt(0,0),"S4_UNIT")
    rect(sub,0,0,6,4,"S4_PAD")
    line(d.ModelSpace,0,0,30,0,"S4_PIPE")
    insert(d.ModelSpace,"S4_UNIT",10,5,1)
    path=dest/"S4_DRAIN.dwg"
    save(d,path)
    doc=a.Documents.Add();empty(doc)
    assert m.identity(d)!=m.identity(doc)
    d.Close(False)
    m.assert_active(a,doc)
    for j,name in enumerate(["LOT_A","LOT_B","LOT_C","S4_RAIL","S4_PIPE","S4_PAD","S4_MISC"]):
        l=doc.Layers.Add(name);l.color=j+1
    u=doc.Blocks.Add(pt(2,1),"S4_PIER")
    line(u,2,1,14,1,"S4_PIPE");rect(u,2,2,3,4,"S4_PAD")
    b=doc.Blocks.Add(pt(0,0),"S4_PAIR")
    insert(b,"S4_PIER",0,0,1)
    insert(b,"S4_PIER",60,5,2,math.pi/2)
    space=doc.ModelSpace
    insert(space,"S4_PAIR",200,30,1,0,"LOT_A")
    insert(space,"S4_PAIR",1100,680,1.5,-math.pi/2,"LOT_B")
    save(doc,dest/"Build.dwg")
    ext=space.AttachExternalReference(".\\S4_DRAIN.dwg","S4_DRAIN",pt(1800,1430),2.,2.,2.,math.pi/4,False)
    ext.Layer="LOT_C"
    line(space,1810,1375,1825,1375,"LOT_C")
    line(space,160,95,180,95,"S4_MISC")
    rail=[line(space,0,0,800,0,"S4_RAIL")]
    arc=space.AddArc(pt(800,400),400000.,1.5*math.pi,2*math.pi);arc.Layer="S4_RAIL";rail.append(arc)
    rail.append(line(space,1200,1000,1200,400,"S4_RAIL"))
    last=space.AddLightWeightPolyline(m.vector([1200000,1000000,1600000,1400000,2100000,1400000]))
    last.SetBulge(0,-math.tan(math.pi/8));last.Layer="S4_RAIL";last.Update();rail.append(last)
    assert space.Count==9
    if extend:extend(doc,space,rect,line,pt,insert)
    expected=space.Count
    doc.Regen(1)
    # ZoomExtents requires a visible view. Keep the test process hidden.
    vp=doc.ActiveViewport
    vp.Center=m.vector([1050000,700000]);vp.Height=2000000.;vp.Width=3300000.
    doc.ActiveViewport=vp
    save(doc,dest/"S4_RAIL.dwg")
    assert not Path(doc.Blocks.Item("S4_DRAIN").Path).is_absolute()
    doc.Close(False)
    reopened=a.Documents.Open(str(dest/"S4_RAIL.dwg"),True)
    m.assert_active(a,reopened)
    assert reopened.ReadOnly and reopened.ModelSpace.Count==expected
    return reopened,[reopened.ModelSpace.Item(i).Handle for i in range(5,9)]

def probe(doc):
    for i in [0,1,2]:
        e=doc.ModelSpace.Item(i)
        print({k:m.optional(e,k) for k in ("Name","ObjectName","Normal","Rotation","XScaleFactor","XEffectiveScaleFactor","InsUnitsFactor","IsDynamicBlock","HasExtensionDictionary")},flush=True)
        b=doc.Blocks.Item(e.Name)
        print("block",b.IsXRef,b.Count,b.Origin,b.Units,b.IsDynamicBlock,flush=True)
        if b.IsXRef:
            db=b.XRefDatabase
            print("xref",db.ModelSpace.Count,db.ModelSpace.Origin,db.Blocks.Count)
            for coll in (b,db.ModelSpace):
                for j in range(coll.Count):
                    v=coll.Item(j)
                    print(v.ObjectName,v.Layer,m.optional(v,"Name"),m.optional(v,"Length"),flush=True)
def verify(app,doc,ids,dest,extra=None):
    # Route only this test client's in-memory JSON-RPC messages to the isolated COM process.
    def bind():
        assert not app.Visible
        m.assert_active(app,doc)
        return app,doc
    server=m.Server(); seq=0
    def rpc(method,params):
        nonlocal seq
        seq+=1
        msg=dict(jsonrpc="2.0",method=method,params=params)
        if not method.startswith("notifications/"):msg["id"]=seq
        reply=server.rpc(json.loads(m.js(msg)))
        if reply is not None:return json.loads(m.js(reply))["result"]
    rpc("initialize",{"protocolVersion":m.PROTOCOLS[0],"capabilities":{},"clientInfo":{"name":"stage4","version":"4"}})
    rpc("notifications/initialized",{})
    def call(name,/,expect=None,**kw):
        if name!="summary":kw["drawing_id"]=did
        old=m.connect
        try:
            m.connect=bind
            ans=rpc("tools/call",dict(name="zwcad_"+name,arguments=kw))
        finally:m.connect=old
        ret=ans["structuredContent"]
        assert json.loads(ans["content"][0]["text"])==ret
        with (dest/"test.jsonl").open("a",encoding="utf8") as f:f.write(m.js(dict(method=name,params=kw,result=ret))+"\n")
        assert (ret["ok"] if not expect else ret.get("code")==expect),ret
        return ret
    did=call("summary")["drawing_id"]
    ctx=call("context",limit=100)
    assert ctx["next_offset"] is None and sum(w["xref"] is True for w in ctx["blocks"])==1
    r=call("survey",capture_tables=True,references="loaded_xrefs",conversion=dict(verified=True,metres_per_unit=.001))
    while not r["complete"]:r=call("survey",resume=r["resume"])
    sid=r["snapshot"]
    def rows(key):return call("results",snapshot=sid,section=key,limit=100)["rows"]
    if extra:
        extra(call,sid,ids,rows,dest,server.cad.snapshots[sid]);assert doc.Saved;return
    print(r["summary"]["references"],rows("reference_issues"),flush=True)
    measured=rows("internals")
    print([(x["layer"],x["length"],x.get("area")) for x in measured],flush=True)
    assert len(measured)==10 and len(rows("instances"))==8 and not rows("reference_issues")
    assert math.isclose(sum(x["length"] for x in measured if x["kind"]=="line"),150000)
    assert math.isclose(sum(x.get("area",0) for x in measured),291000000)
    assert measured[0]["StartPoint"]==[200000,30000,0]
    exercise(call,sid,ids,rows,dest,server.cad.snapshots[sid])
    assert doc.Saved

def exercise(call,sid,ids,rows,dest,s):
    rules=[]
    for j,letter in enumerate("ABC",1):
        for kind,item,measure in (("line","배수관","length"),("polyline","기초","area")):
            rules.append(dict(root_layer="LOT_"+letter,kind=kind,measure=measure,lot=str(j)+"공구",item=item))
    result=call("lots",snapshot=sid,rules=rules)
    assert result["assigned"]==11 and result["issues"]=={"UNMAPPED":5}
    values={(r["lot"],r["item"]):r["total"] for r in rows("lots")}
    for i,(length,area) in enumerate([(36,60),(54,135),(75,96)],1):
        assert math.isclose(values[str(i)+"공구","배수관"],length)
        assert math.isclose(values[str(i)+"공구","기초"],area)
    args=dict(snapshot=sid,name="시험 본선",interval_m=50,parts=[{"path":v} for v in ids],
        lots=[dict(name="1공구",from_m=0,to_m=1000),dict(name="2공구",from_m=1000,to_m=2200),dict(name="3공구",from_m=2200)],
        structures=[dict(name="토공",from_m=0,to_m=300),dict(name="교량",from_m=300,to_m=900),
                    dict(name="토공",from_m=900,to_m=1400),dict(name="터널",from_m=1400,to_m=2450),dict(name="토공",from_m=2450)])
    call("rail",expect="DISCONNECTED",**dict(args,parts=[args["parts"][0],args["parts"][2]]))
    r=call("rail",**args)
    print("rail",r,flush=True)
    assert math.isclose(r["length_m"],1900+400*math.pi) and r["stations"]==65 and r["curves"]==2
    assert r["kink_count"]==0 and r["gap_count"]==0 and math.isclose(r["min_radius_m"],400)
    assert rows("rail_segments")[2]["reverse"] and len(rows("rail_stations"))==65
    assert math.isclose(sum(v["length_m"] for v in rows("rail_spans") if v["structure"]=="터널"),1050)
    assert math.isclose(sum(v["length_m"] for v in rows("rail_lots")),r["length_m"])
    (dest/"snapshot.json").write_text(m.js(s),encoding="utf8")
    import hj_reports
    if not (Path(hj_reports.__file__).parent/"node_modules").exists():
        hj_reports.setup_excel(Path(hj_reports.__file__).resolve().parent)
    for tool,settings in [("export",dict(formats=["xlsx","csv"])),("review",dict(title="가상 철도사업 수주심의"))]:
        if tool=="review" and "--data-test" in sys.argv:continue
        result=call(tool,snapshot=sid,confirmed=True,**settings)
        for f in result["files"]:shutil.copyfile(Path.home()/result["folder"]/f,dest/f)
        print(tool,result["files"],flush=True)

def main():
    if not __debug__ or sys.argv[1:] not in (["--run-test"],["--probe"],["--data-test"]):sys.exit("Use --run-test, --data-test or --probe. Requires a separate hidden CAD process.")
    dest=(Path.cwd()/("HJ_v4_"+m.new_id()[:10])).resolve();dest.mkdir()
    print(dest,flush=True)
    app=isolated()
    try:
        doc,ids=build(app,dest)
        print("built",ids,flush=True)
        if "--probe" in sys.argv:probe(doc)
        else:verify(app,doc,ids,dest)
    finally:
        if not app.Visible and app.Documents.Count<=2:
            docs=[app.Documents.Item(i) for i in range(app.Documents.Count)]
            if all((not w.FullName and not w.GetVariable("DWGTITLED")) or Path(w.FullName).parent==dest for w in docs):
                for w in reversed(docs):w.Close(False)
                if not app.Visible:app.Quit()
    print("PASS",flush=True)

if __name__=="__main__":main()

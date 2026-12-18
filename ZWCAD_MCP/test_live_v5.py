"""Opt-in, isolated real-CAD example. All design and financial inputs are synthetic."""
from pathlib import Path
import sys,math,json,shutil
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_live_v4 as fixture
import ZWCAD_MCP_2026 as m

L=1900+400*math.pi
X=800+400*math.sin(.5)
Y=1600-400*math.cos((2200-1400-200*math.pi)/400)
def extend(doc,space,rect,line,pt,insert):
    for i,(x,y) in enumerate([(-100.,X),(X,Y),(Y,2300.)],1):
        name="S5_ZONE_"+str(i)
        layer=doc.Layers.Add(name);layer.Color=i+1
        rect(space,x,-100.,y-x,1800.,name)
    line(space,X-30,120,Y+30,120,"S4_PIPE")
    rect(space,X-10,210,30,8,"S4_PAD")
    insert(space,"S4_DRAIN",Y-15,300,1,0,"LOT_C")

def inputs(zones,ids):
    rules=[dict(item="배수관",measure="length",kind="line",layer="S4_PIPE"),
           dict(item="배수관",measure="length",kind="line",layer="LOT_C",source="model"),
           dict(item="기초",measure="area",kind="polyline",layer="S4_PAD")]
    rules+=[dict(item=w["item"],measure=w["measure"],kind=w["kind"],layer="S4_DRAIN|"+w["layer"],source="xref") for w in [rules[0],rules[2]]]
    split=dict(zones=[dict(lot=f"{j}공구",path=k) for j,k in enumerate(zones,1)],rules=rules)
    rail=dict(name="가상 철도 본선",parts=[dict(path=v) for v in ids],interval_m=50,
          lots=[dict(name="1공구",from_m=0,to_m=1000),dict(name="2공구",from_m=1000,to_m=2200),dict(name="3공구",from_m=2200)],
          structures=[dict(name="토공",from_m=0,to_m=300),dict(name="교량",from_m=300,to_m=900),dict(name="토공",from_m=900,to_m=1400),
                      dict(name="터널",from_m=1400,to_m=2450),dict(name="토공",from_m=2450)])
    trans=[];cant=[dict(station_m=0,cant_mm=0)]
    for pc,sign in [(800,1),(1400+200*math.pi,-1)]:
        for x,before,after in [(pc,0,sign),(pc+200*math.pi,sign,0)]:
            trans.append(dict(from_m=x-50,to_m=x+50,start_radius_m=400*before,end_radius_m=400*after))
            cant.extend([dict(station_m=x-50,cant_mm=100*before),dict(station_m=x+50,cant_mm=100*after)])
    cant.append(dict(station_m=L,cant_mm=0))
    profile=dict(basis="가상 종단·캔트 입력표",vertical=[dict(station_m=x,elevation_m=z,curve_m=l) for x,z,l in [(0,80,0),(1000,90,300),(2200,78,400),(L,78+.005*(L-2200),0)]],
                 speed_kmh=80,cant_factor=11.8,transitions=trans,cant=cant)
    rates=[dict(source="quantity" if i<2 else "structure",item=name,unit="㎡" if i==1 else "m",price_won=p,direct_won=b)
           for i,(name,p,b) in enumerate([("배수관",200000,140000),("기초",350000,265000),("토공",10000000,7700000),
                 ("교량",45000000,36500000),("터널",52000000,43200000)])]
    budget=dict(basis="가상 일위대가 및 공구별 가정",scenario="example",ex_vat=True,confirmed=True,include_structures=True,rates=rates,
                overheads=[dict(lot=f"{i}공구",indirect_pct=7,fixed_won=500000000) for i in range(1,4)],cost_changes_pct=[-5,5,10,15,20])
    return dict(split=split,rail=rail,profile=profile,budget=budget)

def exercise(call,sid,ids,rows,dest,s):
    boundaries=sorted((v for v in rows("objects") if v["layer"].startswith("S5_ZONE_")),key=lambda v:v["layer"])
    args=inputs([v["handle"] for v in boundaries],ids)
    (dest/"inputs.json").write_text(json.dumps(args,ensure_ascii=False,indent=2),encoding="utf8")
    assert not rows("reference_issues")
    for name,kw in args.items():
        res=call(name,snapshot=sid,**kw)
        print(name,res,flush=True)
        if name=="split":
            print(rows("lot_issues"),rows("lots"),flush=True)
            assert res["split_objects"]==4 and res["objects"]==15 and res["assigned"]==20 and res["issues"]=={"UNMAPPED":5}
            checks=rows("split_checks")
            assert all(not v["outside"] and not v["border"] and abs(v["error"])<1e-7 for v in checks)
            values={(r["lot"],r["item"]):r["total"] for r in rows("lots")}
            for j,(pipe,area) in enumerate([(66,140),(54+Y-X+15,315),(120,100)],1):
                assert math.isclose(values[str(j)+"공구","배수관"],pipe) and math.isclose(values[str(j)+"공구","기초"],area)
        if name=="rail":assert math.isclose(res["length_m"],L)
        if name=="profile":
            assert res["vertical_curves"]==2 and res["transitions"]==4 and res["curvature_jumps"]==0
            assert math.isclose(res["highest"]["value"],89.25) and math.isclose(res["max_deficiency"]["value"],88.8)
            assert all(math.isclose(v["A_m"],200) for v in rows("transitions"))
        if name=="budget":
            assert res["line_count"]==12 and res["profit_won"]==res["revenue_won"]-res["cost_won"]
            assert sum(v["profit_won"] for v in rows("budget_lots"))==res["profit_won"]
            assert rows("scenarios")[-1]["profit_won"]<0
    (dest/"snapshot.json").write_text(m.js(s),encoding="utf8")
    if "--data-only" in sys.argv:return
    import hj_reports
    hj_reports.setup_excel(Path(hj_reports.__file__).resolve().parent)
    for name,opts in [("export",dict(formats=["xlsx","csv"])),("review",dict(title="가상 철도사업 수주심의"))]:
        ret=call(name,snapshot=sid,confirmed=True,**opts)
        for f in ret["files"]:shutil.copyfile(Path.home()/ret["folder"]/f,dest/f)
        print(name,ret["files"],flush=True)

def main():
    if not __debug__ or sys.argv[1:] not in (["--run-test"],["--data-only"]):sys.exit("Opt in with --run-test or --data-only.")
    dest=(Path.cwd()/("HJ_v5_"+m.new_id()[:10])).resolve();dest.mkdir()
    print(dest,flush=True)
    app=fixture.isolated()
    try:
        doc,ids=fixture.build(app,dest,extend)
        fixture.verify(app,doc,ids,dest,exercise)
    finally:
        if not app.Visible and app.Documents.Count<=2:
            docs=[app.Documents.Item(i) for i in range(app.Documents.Count)]
            if all((not v.FullName and not v.GetVariable("DWGTITLED")) or Path(v.FullName).parent==dest for v in docs):
                for v in reversed(docs):v.Close(False)
                if not app.Visible:app.Quit()
    print("PASS",flush=True)
if __name__=="__main__":main()

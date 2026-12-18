"""Isolated real CAD test with two native tables and a grid of drawing text."""
from pathlib import Path
import sys,json,math,shutil
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_live_v4 as fixture
import test_live_v5 as old
import ZWCAD_MCP_2026 as m

def extend(doc,space,rect,line,pt,insert):
    old.extend(doc,space,rect,line,pt,insert)
    p=old.inputs([],[])["profile"]
    def sta(n):
        return f"{int(n//1000)}+{n%1000:010.6f}"
    def word(n):return "직선" if n==0 else str(n)
    for j,(title,headers,rows) in enumerate([
        ("종단선형표",["측점(m)","교점고(m)","종곡선장(m)"],[[sta(x["station_m"]),f'{x["elevation_m"]:.8f}',str(x["curve_m"])] for x in p["vertical"]]),
        ("완화곡선표",["시점","종점","시점반경(m)","종점반경(m)"],[[sta(t["from_m"]),sta(t["to_m"]),word(t["start_radius_m"]),word(t["end_radius_m"])] for t in p["transitions"]])]):
        name="S6_TABLE_"+str(j+1);doc.Layers.Add(name)
        table=space.AddTable(pt(50+j*810,1670),len(rows)+2,len(headers),30000.,170000.)
        table.Layer=name;table.SetText(0,0,title)
        for i,row in enumerate([headers]+rows,1):
            for k,value in enumerate(row):table.SetText(i,k,value)
        table.Update()
    doc.Layers.Add("S6_CANT")
    for i,row in enumerate([["측점(m)","설정캔트(mm)"]]+[[sta(t["station_m"]),str(t["cant_mm"])] for t in p["cant"]]):
        for j,val in enumerate(row):
            at=pt(1650+195*j,1660-25*i)
            if j==1 and i%2==1:
                ent=space.AddMText(at,140000.,val);ent.Height=7000.
            else:ent=space.AddText(val,at,7000.)
            ent.Layer="S6_CANT"
def terms():
    members=[dict(name=n,borrow_pct=b,annual_pct=y,months=t,fee_pct=.3) for n,b,y,t in [
        ("당사",25,5,18),("A사",20,4.5,16),("B사",30,5.5,14)]]
    lots=[dict(lot=f"{i}공구",inflation_pct=5,exposed_pct=70,recover_pct=40,
          shares=[dict(name=m["name"],pct=v) for m,v in zip(members,weights)]) for i,weights in enumerate([(50,30,20),(40,35,25),(30,40,30)],1)]
    return dict(members=members,lots=lots,ours="당사",basis="가상 지분·누적 물가·평균 차입 가정",confirmed=True)
def assumptions():
    cash=dict(start="2027-01",basis="가상 12개월 자금계획. 월별 기성 2개월 후 수금, 유보금은 준공 3개월 후 반환",
        progress_pct=[2,3,5,7,9,12,14,14,12,10,8,4],spend_pct=[5,6,8,9,11,12,13,11,9,7,5,4],
        collection_months=[2]*12,retention_pct=5,release_months=3,opening_won=0,confirmed=True)
    bid=dict(reference_name="가상 예정가격",reference_won=110000000000,notice_won=112000000000,
        rates_pct=[75,80,82,84,86,88,90,92],target_pct=8,step_won=10000,floor_pct=75,ceiling_pct=100,
        basis="가상 예정가격 대비 투찰률. 공구별 도급액 비중과 원가 고정",ex_vat=True,confirmed=True)
    return dict(cashflow=cash,bid=bid)

def exercise(call,sid,ids,rows,dest,s):
    boundaries=sorted((v for v in rows("objects") if v["layer"].startswith("S5_ZONE_")),key=lambda v:v["layer"])
    args=old.inputs([v["handle"] for v in boundaries],ids);args.pop("profile")
    args.update(standards=dict(edition="2025-244",design_kmh=80,slowest_kmh=60,track="ballast",service="mixed",scope="ordinary_new_main",transition_shape="unknown",confirmed=True),finance=terms())
    args.update(assumptions())
    (dest/"inputs.json").write_text(json.dumps(args,ensure_ascii=False,indent=2),encoding="utf8")
    assert not rows("reference_issues")
    for k in ("split","rail"):call(k,snapshot=sid,**args[k])
    layers=["S6_TABLE_1","S6_TABLE_2","S6_CANT"]
    result=call("tables",snapshot=sid,action="read",layers=layers)
    print("tables",result,rows("table_issues"),flush=True)
    if not result["ready"]:
        (dest/"bad.json").write_text(m.js([r for r in s["rows"] if r["layer"] in layers]),encoding="utf8")
    assert result["ready"] and result["cells"]==48
    assert len(rows("table_rows"))==48
    v=call("tables",snapshot=sid,action="apply",candidate=result["candidate"],speed_kmh=80,cant_factor=11.8,confirmed=True)
    assert math.isclose(v["highest"]["value"],89.25) and v["transitions"]==4 and math.isclose(v["max_deficiency"]["value"],88.8)
    check=call("standards",snapshot=sid,**args["standards"])
    print("criteria",check,flush=True)
    assert check["counts"]["미충족"] and check["counts"]["확인 필요"]
    assert call("budget",snapshot=sid,**args["budget"])["revenue_won"]==96960522773
    fin=call("finance",snapshot=sid,**args["finance"])
    print("finance",fin["ours"],flush=True)
    assert sum(v["profit_won"] for v in rows("member_totals"))==fin["project"]["profit_won"]
    cf=call("cashflow",snapshot=sid,**args["cashflow"])
    assert cf["final_won"]==fin["ours"]["profit_won"] and len(rows("cash_months"))==18
    b=call("bid",snapshot=sid,**args["bid"])
    assert b["candidate"]["our_margin"]>=.08 and b["candidate"]["project_margin"]>=.08
    assert len(rows("bid_points"))==4 and len(rows("bid_scenarios"))==8
    (dest/"snapshot.json").write_text(m.js(s),encoding="utf8")
    if "--data-only" in sys.argv:return
    import hj_reports
    hj_reports.setup_excel(Path(hj_reports.__file__).resolve().parent)
    ret=call("link",snapshot=sid,confirmed=True,title="가상 철도사업 수주심의",watch=False,company_form="--company-test" in sys.argv)
    print(ret,flush=True)
    for f in ret["files"]:shutil.copyfile(Path.home()/ret["folder"]/f,dest/f)
    v=call("export",snapshot=sid,confirmed=True,formats=["csv"])
    for f in v["files"]:shutil.copyfile(Path.home()/v["folder"]/f,dest/f)
def main():
    if not __debug__ or sys.argv[1:] not in (["--run-test"],["--data-only"],["--company-test"]):sys.exit("Opt in with --run-test or --data-only.")
    dest=(Path.cwd()/("HJ_v7_"+m.new_id()[:10])).resolve();dest.mkdir()
    print(dest,flush=True);app=fixture.isolated()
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

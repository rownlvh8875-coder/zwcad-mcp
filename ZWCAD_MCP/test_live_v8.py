"""Explicit opt-in real CAD and fictional tender, cost and financing fixtures."""
from pathlib import Path
import sys,json,shutil
sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_live_v7 as previous,test_inputs8 as inputs,hj_stage8
from test_live_v7 import extend,fixture,m
def exercise(call,sid,ids,rows,dest,s):
    sys.argv.append("--data-only")
    try:previous.exercise(call,sid,ids,rows,dest,s)
    finally:sys.argv.pop()
    key="TEST8_"+m.new_id()[:12]
    inputs.create(s,key);print("inputs",key,flush=True)
    args=json.loads((dest/"inputs.json").read_bytes());args.update(inputs.inputs(key))
    (dest/"inputs.json").write_text(json.dumps(args,ensure_ascii=False,indent=2),encoding="utf8")
    def run(name,**kw):return call(name,snapshot=sid,**args[name],**kw)
    t=run("tender");assert t["hints"]["min_share_pct"]==10 and not t["conflicts"]
    u=call("costlink",snapshot=sid,**args["cost_read"])
    assert u["issues"]==0 and len(rows("cost_rows"))==12
    b=call("costlink",snapshot=sid,candidate=u["candidate"],**args["cost_apply"])
    assert b["revenue_won"]==96960522773
    for name in ["finance","cashflow","bid"]:run(name)
    assert run("award",candidate=t["candidate"])["score"]==89.2
    assert run("liquidity")["base"]["interest"]==414372829
    assert run("allocation")["best"]["split"]==[40,25,35]
    assert run("participation")["status"]=="참여 보류"
    for sec in hj_stage8.SECTIONS:assert rows(sec)==s[sec],sec
    print("decision",s["decision"],flush=True)
    (dest/"snapshot.json").write_text(m.js(s),encoding="utf8")
    if "--data-only" in sys.argv:return
    import hj_reports
    hj_reports.setup_excel(Path(hj_reports.__file__).resolve().parent)
    ret=call("link",snapshot=sid,confirmed=True,title="가상 철도사업 수주심의",watch=False,dossier=True,company_form="--company-test" in sys.argv)
    (dest/"report.json").write_text(m.js(ret),encoding="utf8")
    print(ret,flush=True)
    for f in ret["files"]:shutil.copyfile(Path.home()/ret["folder"]/f,dest/f)
    v=call("export",snapshot=sid,confirmed=True,formats=["csv"])
    for f in v["files"]:shutil.copyfile(Path.home()/v["folder"]/f,dest/f)
def main():
    if not __debug__ or sys.argv[1:] not in (["--run-test"],["--data-only"],["--company-test"]):sys.exit("Opt in with --run-test or --data-only.")
    dest=(Path.cwd()/("HJ_v8_"+m.new_id()[:10])).resolve();dest.mkdir()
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

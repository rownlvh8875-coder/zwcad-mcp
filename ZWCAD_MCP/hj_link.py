"""Local per-report Excel save watcher. No macros or supplied paths. Optional local Office draft copies only."""
import hashlib,io,json,os,posixpath,re,shutil,subprocess,sys,tempfile,time,zipfile
from contextlib import contextmanager
from decimal import Decimal as D
from pathlib import Path
from xml.etree import ElementTree as ET
sys.path.insert(0,str(Path(__file__).resolve().parent))
import hj_reports,hj_review,hj_budget,hj_finance,hj_stage7,hj_stage8,hj_dossier

BASE=Path.home()/"Documents/ZWCAD_MCP/Reports"
REPORTS=("review.pptx","review.pdf")
COMPANY=("committee.pptx","committee.pdf")
def report_names(p):
    f=p/".sync/state.json"
    meta=load(f) if f.is_file() else dict(company_form=(p/"committee.pptx").is_file(),dossier=(p/"decision.xlsx").is_file())
    company=meta.get("company_form")
    names=REPORTS+(COMPANY if company else ())
    if meta.get("dossier"):names+=hj_dossier.REPORTS+(hj_dossier.COPIES if company else ())
    return names
def digest(data):return hashlib.sha256(data).hexdigest()
def ensure(ok):
    if not ok:raise ValueError("Invalid linked package")
def safe(p):
    ensure(not p.is_symlink() and not p.is_junction() and p.resolve()==p.absolute())
    return p
def folder(k):
    ensure(re.fullmatch("[0-9a-f]{24}",k) and BASE.resolve().is_relative_to(Path.home().resolve()))
    p=safe(BASE/("Linked_"+k));safe(p/".sync")
    return p
def write(p,value):
    safe(p)
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
        tmp=Path(f.name);f.write(json.dumps(value,ensure_ascii=False,allow_nan=False).encode())
    try:os.replace(tmp,p)
    finally:tmp.unlink(missing_ok=True)
def load(p):return json.loads(safe(p).read_bytes())
def book(p):
    q=safe(p/"HJ.xlsx")
    ensure(q.stat().st_size<=50000000)
    return q.read_bytes()
def stamp(p):
    z=safe(p/"HJ.xlsx").stat()
    return (z.st_ino,z.st_size,z.st_mtime_ns)
def outputs(p):return [digest(safe(p/name).read_bytes()) for name in report_names(p)]
def xml(z,name):
    b=z.read(name)
    ensure(b"\0" not in b and b"<!DOCTYPE" not in b and b"<!ENTITY" not in b)
    return ET.fromstring(b)
def prices(raw,key,count):
    # Read literal amounts only. Do not evaluate formula caches or external relationships.
    locked=[];rates=[];seen=set()
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        ensure(len(z.namelist())==len(set(z.namelist()))<=3000 and sum(v.file_size for v in z.infolist())<150000000)
        ensure(not any("vbaproject" in n.lower() or "externallinks/" in n.lower() for n in z.namelist()))
        links={v.get("Id"):v.get("Target") for v in xml(z,"xl/_rels/workbook.xml.rels") if v.get("TargetMode")!="External"}
        def txt(x):return "".join(v.text or "" for v in x.findall(".//{*}t"))
        strings=[txt(v) for v in xml(z,"xl/sharedStrings.xml")] if "xl/sharedStrings.xml" in z.namelist() else []
        required={"월별 현금흐름","자금 조건","투찰 조건","입찰률 분석","투찰 역산","연동 정보","공사비 내역","공구 손익","물량 근거","구조물 연장","공구 물량","원가 민감도","지분 손익","수주 손익","구성사 손익"}
        for row in xml(z,"xl/workbook.xml").findall(".//{*}sheet"):
            name=row.get("name")
            if name not in required:continue
            ensure(name not in seen);seen.add(name)
            rel=next(v for k,v in row.attrib.items() if k.endswith("}id"))
            target=posixpath.normpath(posixpath.join("xl",links[rel])).lstrip("/")
            ensure(re.fullmatch(r"xl/worksheets/sheet\d+\.xml",target))
            cells={}
            for cell in xml(z,target).findall(".//{*}c"):
                ref=cell.get("r");m=re.fullmatch(r"([A-Z]+)(\d+)",ref)
                if not m or int(m[2])<6:continue
                ensure(ref not in cells)
                typ=cell.get("t","n");val=cell.findtext("{*}v")
                if cell.find("{*}f") is not None:val=("formula",)
                elif typ=="s":val=strings[int(val)]
                elif typ=="inlineStr":val=txt(cell)
                elif typ=="n" and val is not None:
                    val=D(val);ensure(val.is_finite() and abs(val)<D("1E20"))
                elif val is not None:ensure(typ=="str")
                if val not in (None,""):cells[ref]=val
            if name=="연동 정보":ensure(cells.get("B7")==key)
            if name=="공사비 내역":
                for i in range(7,7+count):
                    pair=[]
                    for col in "GH":
                        v=cells.pop(col+str(i),None)
                        ensure(isinstance(v,D) and v==v.to_integral_value() and 0<=v<=10**13)
                        pair.append(int(v))
                    rates.append(pair)
            for k,v in cells.items():
                locked.append([name,k,format(float(v),".12g") if isinstance(v,D) else v])
    ensure({"공사비 내역","공구 손익","물량 근거","공구 물량","연동 정보"}<=seen)
    return rates,digest(json.dumps(sorted(locked)).encode())
def recalc(c,packet,rates):
    b=packet["budget"];data=packet["brief"];lots=packet["lots"]
    for row,pair in zip(packet["lines"],rates,strict=True):
        row["price_won"],row["unit_cost_won"]=pair
    overrides=[dict(lot=v["lot"],item=v["item"],source=v["source"],unit=v["unit"],price_won=v["price_won"],direct_won=v["unit_cost_won"]) for v in packet["lines"]]
    state=dict(lot_items=[],lots=lots,lot_summary=dict(issues={"UNMAPPED":b["unmapped"]},reference_issues=int(b["partial"]),unused_rules=[],scale=1),
               rail=data["rail"],rail_lots=data["alignment"],rail_segments=[])
    args=dict(confirmed=True,ex_vat=True,accept_partial=True,scenario=b["scenario"],basis=b["basis"],include_structures=b["structures"],
              rates=overrides,overheads=packet["overheads"],cost_changes_pct=packet["stress"])
    hj_budget.budget(c,state,args)
    data.update(budget=state["budget"],finance=state["budget_lots"],scenarios=state["scenarios"])
    if packet.get("terms"):
        result=hj_finance.calculate(c,state,packet["terms"])
        data.update(consortium=result,members=state["member_totals"],ourTerms=[w for w in state["finance_lines"] if w["name"]==result["ours"]["name"]])
    for key,fn in [("cash_input",hj_stage7.cashflow),("bid_input",hj_stage7.bid)]:
        if packet.get(key):fn(c,state,packet[key])
    data.update(hj_stage7.report(state))
    if packet.get("v8"):
        packet["_state"]=hj_stage8.recalc(c,state,packet["v8"])
        data["stage8"]=brief8(state)
    return data
def record(c,p,result):
    a=p/".sync"
    state=load(a/"state.json")
    return dict(link_id=p.name[7:],folder=p.relative_to(Path.home()).as_posix(),revision=state["revision"],updated=state["time"],
                watching=running(a),result=result,**state["totals"])
def brief8(s):
    return dict(status=s["decision"]["status"],pending=s["decision"]["pending"],profit=s["risk"]["base"]["profit"],
        cases=s["risk_cases"],conditions=s["decision_rows"],agency=s["award"]["agency"],award=s["award"]["status"],observed=s["risk"]["observed"],
        margin=s["risk"]["base"]["margin"],low=min(r["margin"] for r in s["risk_cases"]),peak=s["risk"]["peak"])
def totals(data):
    result=dict(profit_won=data["budget"]["profit_won"],margin=data["budget"]["margin"])
    if data.get("stage8"):result["stage8"]={k:v for k,v in data["stage8"].items() if k not in ("cases","conditions")}
    if data["consortium"]:
        r=data["consortium"]["ours"];result.update(our_profit_won=r["profit_won"],our_margin=r["margin"])
    if data.get("cash_summary"):
        z=data["cash_summary"];result.update(peak_won=z["peak_won"],peak_month=z["peak_month"],closing_won=z["final_won"])
    if data.get("bid_summary"):
        z=data["bid_summary"];result.update(our_break=z["our_break"],target_bid=z["combined_min"] if z["feasible"] else None,feasible=z["feasible"])
    return result
def create(c,s,a):
    c.require(s.get("budget") and s.get("rail") and s.get("lots"),"LINK","본선·공구·공사비 분석을 먼저 완료하세요.")
    if a.get("company_form"):
        c.require(s.get("cash_summary") and s.get("bid_summary"),"FORM_DATA","회사 양식은 현금흐름 및 투찰 분석 후 생성하세요.")
        import hj_committee
        form_digest=hj_committee.identity(c)
    k=c.new_id();p=folder(k);p.mkdir(exist_ok=False,parents=True);d=p/".sync";d.mkdir()
    shot=dict(s,link_id=k)
    hj_reports.excel(c,hj_reports.data(shot),p)
    rates,lock=prices(book(p),k,len(s["budget_lines"]))
    data=hj_review.brief(s,a["title"]);data["revision"]=0;data["company_form"]=a.get("company_form",False)
    if data["company_form"]:data["form_digest"]=form_digest
    packet=dict(brief=data,cash_input=s.get("cash_input"),bid_input=s.get("bid_input"),budget=s["budget"],lots=s["lots"],lines=s["budget_lines"],terms=s.get("finance_inputs"),
                overheads=[dict(lot=v["lot"],indirect_pct=float(D(str(v["indirect_rate"]))*100),fixed_won=v["fixed_won"]) for v in s["budget_lots"]],
                stress=[float(D(str(v["change"]))*100) for v in s["scenarios"]],lock=lock)
    ensure(totals(recalc(c,packet,rates))==totals(hj_review.brief(s,a["title"])))
    if a.get("dossier"):
        packet["v8"]=hj_stage8.capture(c,s,data["company_form"])
        data["stage8"]=brief8(s)
    result=hj_review.generate(c,s,a,prepared=data,destination=p/"generated")
    if packet.get("v8"):
        result["files"].extend(hj_dossier.export(c,dict(s,**packet["v8"]),p/"generated",data["company_form"]))
    for f in result["files"]:(p/"generated"/f).rename(p/f)
    (p/"generated").rmdir()
    packet["images"]={n:digest((p/n).read_bytes()) for n in ("rail.png","profile.png") if (p/n).is_file()}
    write(d/"input.json",packet)
    write(d/"state.json",dict(company_form=data["company_form"],dossier=bool(packet.get("v8")),revision=0,time=c.now().isoformat(),book=digest(book(p)),prices=rates,hashes=outputs(p),totals=totals(data)))
    if a["watch"]:start(c,p)
    return dict(**record(c,p,"생성 완료"),files=["HJ.xlsx",*result["files"]],slides=result["slides"])
@contextmanager
def mutex(path):
    import msvcrt
    with safe(path).open("a+b") as f:
        if not f.tell():f.write(b"x");f.flush()
        f.seek(0)
        try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:yield False;return
        try:yield True
        finally:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
def running(d):
    with mutex(d/"monitor.lock") as free:return not free
def refresh(c,p):
    d=p/".sync"
    with mutex(d/"publish.lock") as free:
        c.require(free,"BUSY","이미 갱신 중입니다.")
        state=load(d/"state.json");raw=book(p);sha=digest(raw)
        c.require(outputs(p)==state["hashes"],"EDITED","직접 수정된 보고서는 보존합니다. 새 연동을 사용하세요.")
        packet=load(d/"input.json")
        if state.get("dossier"):
            ensure(packet.get("v8"))
            hj_stage8.fresh(c,packet["v8"])
            if state.get("company_form"):c.require(hj_dossier.verify(c)==packet["v8"]["template_hashes"],"FORM","양식 변경. 새로 연동하세요.")
        if sha==state["book"]:return "단가 변경 없음"
        try:rates,lock=prices(raw,p.name[7:],len(packet["lines"]))
        except Exception:raise c.Issue("BOOK","연동 ID와 단가 셀을 확인하세요. G·H열에는 0 이상인 원 단위 숫자만 입력합니다.")
        c.require(lock==packet["lock"],"LAYOUT","단가 외 기초 데이터 또는 표 구조 변경. 원본 입력을 복원하거나 새로 연동하세요.")
        if rates==state["prices"]:
            state["book"]=sha;write(d/"state.json",state);return "단가 변경 없음"
        data=recalc(c,packet,rates);data["revision"]=state["revision"]+1
        for n,h in packet["images"].items():
            ensure(n in ("rail.png","profile.png") and digest(safe(p/n).read_bytes())==h)
        with tempfile.TemporaryDirectory(dir=d) as td:
            tmp=Path(td)/"out"
            hj_review.generate(c,None,{},prepared=data,assets=p,destination=tmp)
            if packet.get("v8"):
                hj_dossier.export(c,packet["_state"],tmp,data["company_form"],data["revision"])
            c.require(sha==digest(book(p)),"RESAVED","저장 중입니다. 최신본으로 재검사합니다.")
            c.require(outputs(p)==state["hashes"],"EDITED","직접 수정된 보고서는 덮어쓰지 않습니다. 새 연동을 생성하세요.")
            previous=Path(td)/"previous";previous.mkdir()
            for name in report_names(p):shutil.copyfile(p/name,previous/name)
            moved=[]
            try:
                for name in report_names(p):
                    os.replace(tmp/name,p/name);moved.append(name)
                write(d/"state.json",dict(company_form=data.get("company_form",False),dossier=bool(packet.get("v8")),revision=data["revision"],time=c.now().isoformat(),book=sha,prices=rates,hashes=outputs(p),totals=totals(data)))
            except Exception:
                for n in moved:os.replace(previous/n,p/n)
                raise
        return "갱신 완료"
def watch(c,p):
    d=p/".sync"
    with mutex(d/"monitor.lock") as free:
        if not free:return
        last=None
        while not (d/"stop").exists():
            try:
                sig=stamp(p)
                if sig!=last:
                    time.sleep(1.3)
                    if sig!=stamp(p) or (d/"stop").exists():continue
                    msg=refresh(c,p);last=sig
                    write(d/"status.json",dict(ok=True,status=msg,time=c.now().isoformat()))
            except Exception as ex:
                code=ex.code if isinstance(ex,c.Issue) else "IO"
                write(d/"status.json",dict(ok=False,status=code,time=c.now().isoformat()))
                if code in ("LAYOUT","BOOK","EDITED","REVENUE","SIZE","PRECISION","FORM","FORM_DATA","BID","STALE"):last=sig
                time.sleep(5)
            time.sleep(1.2)
def start(c,p):
    d=p/".sync"
    if running(d):return
    safe(d/"stop").unlink(missing_ok=True)
    subprocess.Popen([sys.executable,"-I","-B",str(Path(__file__).resolve()),"--watch",p.name[7:]],cwd=Path(__file__).resolve().parent,
                     stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,close_fds=True,
                     creationflags=subprocess.CREATE_NO_WINDOW)
    for _ in range(70):
        time.sleep(.1)
        if running(d):return
    raise c.Issue("MONITOR","연동 폴더와 감시기 실행 상태를 확인하세요.")
def manage(c,a):
    p=folder(a["link_id"]);d=p/".sync";op=a["action"]
    c.require((d/"state.json").is_file(),"LINK","연동 번호를 확인하세요.")
    msg="상태 조회"
    if op=="stop":
        write(d/"stop",True);msg="중지 요청"
        for _ in range(30):
            if not running(d):msg="중지 완료";break
            time.sleep(.1)
    elif op=="start":start(c,p);msg="감시 중"
    elif op=="refresh":msg=refresh(c,p)
    status=load(d/"status.json") if (d/"status.json").exists() else None
    return dict(**record(c,p,msg),monitor_status=status)
if __name__=="__main__":
    if len(sys.argv)!=3 or sys.argv[1]!="--watch":sys.exit(2)
    import ZWCAD_MCP_2026 as core
    watch(core,folder(sys.argv[2]))

"""Local pre-review packet. Never populate votes, ratings, dates of approval or signatures."""
from pathlib import Path
from contextlib import contextmanager
import hashlib,json,subprocess,tempfile
import hj_reports,hj_sources

HOME=Path.home()/"Documents/ZWCAD_MCP"
TEMPLATES=HOME/"Templates/decision"
FORMS=("form.docx","board.xlsx","team.xlsx")
REPORTS=("decision.xlsx",)
COPIES=("checklist.docx","executive.xlsx","working.xlsx","checklist.pdf","executive.pdf","working.pdf")
def sha(b):return hashlib.sha256(b).hexdigest()
def check(b):
    with hj_sources.package(b) as z:
        for name in z.namelist():
            if any(k in name.lower() for k in ("vbaproject","activex/","embeddings/","externallinks/","macrosheets/","connections.xml","querytables/")):raise ValueError("active content")
            if name.endswith(".rels") and any(x.get("TargetMode")=="External" for x in hj_sources.xml(z,name)):raise ValueError("external")
def verify(c,dest=None):
    try:
        if TEMPLATES.resolve()!=TEMPLATES.absolute():raise ValueError()
        saved=json.loads((TEMPLATES/"manifest.json").read_bytes())
        for n in FORMS:
            p=TEMPLATES/n
            if p.resolve()!=p.absolute() or p.stat().st_size>15000000:raise ValueError()
            b=p.read_bytes()
            if saved[n]!=sha(b):raise ValueError()
            check(b)
            if dest:(dest/n).write_bytes(b)
        return saved
    except Exception:raise c.Issue("FORM","체크리스트와 두 의결서 등록 및 무결성을 확인하세요.") from None

def info(s):
    z=s["award"];d=s["decision"];x=s["risk"];v=x["base"];w=x["worst"];a=s.get("allocation") or {}
    opt=a.get("best");left=[r["item"] for r in s["decision_rows"] if r["status"]!="충족"]
    return dict(title=d["title"],agency=z["agency"],status=d["status"],pending=", ".join(left) or "위원회 심의 필요",
        score=f'{z["score"]:.2f}' if z["score"] is not None else "미확정",award=z["status"],
        best=opt["allocation"] if opt else "대안 협의 필요",our=f'{opt["ours"]}%' if opt else "미정",
        worst=w["name"],delay=max(r["delay"] for r in s["risk_cases"]),base=v["margin"],low=min(r["margin"] for r in s["risk_cases"]),
        peak=x["peak"],limit=x["limit"],obs=x["observed"],fin=v["finance"],profit=v["profit"],loss=w["profit"],rev=v["revenue"],cost=v["cost"])

def workbook(c,s,rev):
    tables=[]
    def table(name,header,rows,note):
        tables.append(dict(name=name,header=header.split("|"),rows=[[hj_reports.clean(x) for x in row] for row in rows],note=note))
    def listing(name,header,src,keys,note):
        table(name,header,[[v.get(k) for k in keys.split()] for v in s.get(src,[])],note)
    v=info(s);d=s["decision"];a=s["award"];x=s["risk"]
    listing("참여 판단","항목|판정|근거와 추가 확인 사항","decision_rows","item status reason",f'{d["status"]}    /    추가 검토 {d["pending"]}건    /    {d["note"]}')
    table("심의 요약","검토 항목|결과|기준 또는 단위",[
        ["사업",v["title"],d["basis"]],["종합 의견",v["status"],v["pending"]],["발주기관",a["agency"],a["profile"]],
        ["적용 근거",a["edition"],a["clause"]],["검토 점수",a["score"],a["status"]],["공고상 투찰액",a["offer_won"],s["award_input"]["price_basis"]],
        ["당사 예상 수입",v["rev"],"원, 물가보전 포함"],["당사 총원가",v["cost"],"원, 잔액 기준 금융비용 반영"],
        ["당사 기준 이익",v["profit"],f'{v["base"]:.2%}'],["이익 최저",v["loss"],v["worst"]],
        ["수익률 최저",f'{v["low"]:.2%}',f'심의 기준 {s["decision_input"]["min_margin_pct"]}%'],
        ["최대 소요 자금",v["peak"],f'한도 {v["limit"]:,}원'],["기준 금융비용",v["fin"],x["basis"]],
        ["공동이행 대안",v["best"],"기존 협약 변경 없음"],["심사자료 참조",a["source"] or "원공고 참조",a["note"]]],
        "당사 금액은 부가세 제외 원 단위. 기존 평균 차입 가정을 월별 잔액으로 대체한 8단계 검토안")
    listing("심사 기준","항목|검토|입력 및 판독|근거","award_rows","item status value basis",a["agency"]+"   /   "+a["edition"]+"   /   "+a["clause"])
    listing("손익 비교","시나리오|추가 재료비 원|순연 개월 수|연장비 원|보전액 원|이자 원|수수료 원|금융비 원|수입 원|원가 원|이익 원|수익률|조달정점 원|정점 월|기말차입 원|기말현금 원",
        "risk_cases","name material delay overhead refund interest fee finance revenue cost profit margin peak peak_month closing closing_cash","당사 기준. 차입잔액 반영 후 손익과 현금 대조")
    listing("차입 원장","시나리오|기준 월|차입 근거|수금 원|집행 원|기초 원|인출 원|상환 원|잔액 원|평잔 원|연 이자율|이자 원|수수료 원|기말현금 원|미조달 원|필요액 원",
        "loan_rows","case month basis inflow outflow opening draw repay balance avg annual interest fee cash unfunded need",x["note"])
    listing("자재 노출","시나리오|자재|사업 노출액 원|인상폭 %","materials","case item exposed_won rise_pct","사업 전체 노출액에 당사 기본원가 비중 적용. 기존 물가변동분과 중복 제외")
    table("지분 조합","공동이행 비율|당사 %|기준이익 원|최저이익 원|최저수익률|조달정점 원|제약 충족",
        [[v["allocation"],v["ours"],v["base"],v["worst"],v["margin"],v["peak"],"충족" if v["eligible"] else "제외"] for v in s.get("share_rows",[])],
        s.get("allocation",{}).get("note","공동이행 대안 없음"))
    listing("공고 근거","구분|판독값|파일 및 위치|본문 발췌","tender_rows","field value location raw","판독 후보. 적용 전 각 공고·안내서와 정정 여부 확인")
    rows=[dict(x,current_price=x.get("current_price",x["price"]),current_direct=x.get("current_direct",x["direct"])) for x in s["cost_rows"]]
    table("물량 대조","공구|공종|단위|CAD|설계수량|설계단가 원|원가단가 원|현재도급 원|현재실행 원|설계 위치|원가 위치|대조",
        [[r[k] for k in "lot item unit cad design price direct current_price current_direct design_ref cost_ref result".split()] for r in rows],
        "원본 대조와 연동본 단가 비교. 변동 시 재심의")
    table("분석 조건","항목|입력|설명",[["원가·설계","검산한 저장값 허용" if s["cost_ref"].get("recalculated") else "기초 입력값","수식 실행 안 함"]]+[[k,v,"원본 SHA-256"] for k,v in {**s["tender"]["hashes"],**s["cost_ref"]["hashes"]}.items()]+
        [[r["name"],r["recovery_pct"],"재료비 증가 보전율 %"] for r in s["risk_input"]["cases"]]+
        [[k,s["risk_input"][k],label] for k,label in [("pause_after","순연 직전 월차"),("monthly_delay_won","당사 월 연장비 원"),("annual_pct","예측 연 이율 %"),("fee_pct","인출 수수료 %")]],
        "검토용 조건과 원본 식별값")
    tables.insert(0,tables.pop())
    return dict(source=f'{v["title"]}   /   초안 R{rev}',scope="model",time=c.now().strftime("%Y-%m-%d %H:%M"),unit="원",tables=tables)

@contextmanager
def office(name):
    import pythoncom,pywintypes,win32process
    from win32com.client import dynamic
    old=set(win32process.EnumProcesses())
    app=dynamic.Dispatch(pythoncom.CoCreateInstance(pywintypes.IID(name+".Application"),None,pythoncom.CLSCTX_LOCAL_SERVER,pythoncom.IID_IDispatch))
    if app.Visible:raise ValueError("visible")
    excel=name=="Excel"
    if excel:
        if app.Workbooks.Count or win32process.GetWindowThreadProcessId(app.Hwnd)[1] in old:raise ValueError("session")
    elif app.Documents.Count:raise ValueError("session")
    try:
        app.DisplayAlerts=0;app.AutomationSecurity=3
        if excel:app.EnableEvents=False
        yield app
    finally:
        if excel:app.Quit()
        else:app.Quit(0)

def forms(c,s,tmp,rev):
    v=info(s);stamp=c.now().strftime("%Y.%m.%d");title=f'{v["title"]}  (검토 초안 R{rev})'
    args=dict(title=title,first={7:v["our"]+"\n대안",8:"확인",9:"확인",10:"확인",11:"별도",12:"확인",13:"가중",14:"대조",15:f'{v["base"]:.2%}'},
        second={2:"확인",3:"물가\n반영",4:"공동" if s["award"]["joint"] else "확인",5:"증빙",6:f'+{v["delay"]}월',7:"협의",11:"확인",12:"심의"})
    subprocess.run([str(hj_reports.RUNTIME.parent/"python/python.exe"),"-I","-B","-X","utf8",str(Path(__file__).with_name("hj_checkdoc.py"))],
        cwd=tmp,input=json.dumps(args).encode(),check=True,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW,timeout=35)
    with office("Word") as app:
        doc=app.Documents.Open(str(tmp/"checklist.docx"),False,True,False)
        try:doc.ExportAsFixedFormat(str(tmp/"checklist.pdf"),17)
        finally:doc.Close(0)
    def money(n):return f'{n/1e8:,.2f}억'
    financial=f'기준 이익 {money(v["profit"])}원 ({v["base"]:.2%})   /   당사 최저 수익률 {v["low"]:.2%}'
    with office("Excel") as app:
        for idx,(src,dst) in enumerate([("board.xlsx","executive"),("team.xlsx","working")]):
            book=app.Workbooks.Open(str(tmp/src),0,True)
            try:
                sheet=book.Worksheets.Item("실무_턴키" if idx else 1)
                sheet.Copy();target=app.ActiveWorkbook
                if app.Workbooks.Count!=2 or target.Worksheets.Count!=1:raise ValueError("copy")
                try:
                    ws=target.Worksheets.Item(1)
                    def put(cell,text,size=9,merge=False,center=False):
                        area=ws.Range(cell)
                        if merge:area.Merge()
                        area=area.Cells.Item(1,1).MergeArea
                        if str(area.Cells.Item(1,1).Value2 or '').strip():raise ValueError("occupied "+cell)
                        area.NumberFormat="@";area.WrapText=True;area.Font.Size=size;area.Font.Color=0x775612
                        area.VerticalAlignment=-4108;area.HorizontalAlignment=-4108 if center else -4131
                        area.Cells.Item(1,1).Value2=hj_reports.clean(text)
                    if not idx:
                        put("C4:E4",title,9,True);put("C6",stamp)
                        sections=[
                            ("안건",f'{v["agency"]}   /   {s["award"]["edition"]}   /   {s["award"]["clause"]}\n사전 검토 의견    {v["status"]}    ·    의결 전'),
                            ("입찰",f'심사 조건    {v["award"]}    /    설계·가격 가중점수 {v["score"]}\n공동이행 지분 대안    {v["best"]}    (협약 전)'),
                            ("손익",f'당사 수입 {money(v["rev"])}원    /    실행·금융비 포함 총원가 {money(v["cost"])}원\n{financial}'),
                            ("위험",f'최저 이익 시나리오    {v["worst"]}    /    당사 이익 {money(v["loss"])}원\n최장 {v["delay"]}개월 순연 검토    /    원자재 노출·보전 및 공기 연장비 반영'),
                            ("자금",f'차입 원장 {v["obs"]}개월 반영    /    기준 금융비용 {money(v["fin"])}원\n최대 조달 필요액 {money(v["peak"])}원    /    한도 {money(v["limit"])}원'),
                            ("확인","추가 검토    "+v["pending"]+"\n세부 근거는 참여 판단표 참조. 위원 의견과 찬반은 별도 기재")]
                        for j,(label,body) in enumerate(sections):
                            i=10+4*j;put(f"B{i}:B{i+3}",label,10,True,True);put(f"C{i}:H{i+3}",body,10,True)
                    else:
                        put("C2",title,8);put("C4",stamp,8)
                        put("H8","공동이행 대안\n"+v["best"].replace(" / ","\n"),8)
                        put("H13",f'{v["agency"]}\n가중점수 {v["score"]}\n조건 {v["award"]}\n자격·증빙 재확인',8)
                        for i,t in enumerate([f'수입 {money(v["rev"])}',f'원가 {money(v["cost"])}',f'이익 {money(v["profit"])}',f'기준 {v["base"]:.2%}',f'최저 {v["low"]:.2%}'],20):put("H"+str(i),t,8)
                        put("H25",f'금융비 {money(v["fin"])}\n최대 {money(v["peak"])}\n한도 {money(v["limit"])}',8)
                        put("H29",f'당사 이익 최저\n{v["worst"]}\n{money(v["loss"])}원\n\n최장 {v["delay"]}개월 순연\n차입 원장 {v["obs"]}개월\n이후 잔액 예측\n\n추가 확인\n'+v["pending"].replace(", ","\n"),8)
                        put("C52",f'사전 검토    {v["status"]}    /    {financial}\n추가 확인    {v["pending"]}\n위원 평가·찬반·서명은 심의 후 별도 기재',9)
                    target.SaveAs(str(tmp/(dst+".xlsx")),51)
                    ws.ExportAsFixedFormat(0,str(tmp/(dst+".pdf")))
                finally:target.Close(False)
            finally:book.Close(False)

def export(c,s,folder,company,revision=0):
    import hj_stage8
    names=REPORTS+(COPIES if company else ())
    folder=folder.resolve()
    with tempfile.TemporaryDirectory(dir=folder) as td:
        tmp=Path(td)
        if company:
            c.require(s["award"]["method"]=="weighted","FORM","등록된 국내 턴키 양식 적용 여부를 확인하세요.")
            h=verify(c,tmp)
            c.require(h==s.get("template_hashes",h),"FORM","연동 후 양식 변경. 새로 생성하세요.")
            try:forms(c,s,tmp,revision)
            except Exception:raise c.Issue("FORM","등록한 원본 서식의 입력칸, 시트와 Office 실행 상태를 확인하세요.") from None
            c.require(h==verify(c),"FORM","서식이 변경되었습니다.")
        hj_reports.excel(c,workbook(c,s,revision),tmp)
        (tmp/"HJ.xlsx").rename(tmp/"decision.xlsx")
        hj_stage8.fresh(c,s)
        for n in names:
            c.require((tmp/n).stat().st_size>0 and not (folder/n).exists(),"EXISTS","보고서 폴더를 확인하세요.")
        for n in names:(tmp/n).rename(folder/n)
    return list(names)
def create(c,s,a):
    root=HOME/"Reports"
    c.require(root.resolve()==root.absolute(),"FOLDER","보고서 폴더를 확인하세요.")
    root.mkdir(parents=True,exist_ok=True)
    dest=root/("Decision_"+c.new_id())
    with tempfile.TemporaryDirectory(dir=root) as td:
        p=Path(td)/"ready";p.mkdir()
        names=export(c,s,p,a["company_forms"])
        p.rename(dest)
    return dict(files=names,folder=dest.relative_to(Path.home()).as_posix(),decision=s["decision"])

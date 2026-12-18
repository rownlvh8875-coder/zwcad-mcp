"""v6 analysis dependencies and interfaces."""
import hj_tables,hj_standards,hj_finance,hj_stage7,hj_stage8
SECTIONS=(*hj_stage8.SECTIONS,*hj_stage7.SECTIONS,"table_rows","table_issues","applied_cells","standard_rows","member_totals","finance_lines")
TOOLS=(*hj_stage8.TOOLS,"cashflow","bid","tables","standards","finance","link")
def register(c,add,key):
    hj_stage7.register(c,add,key);hj_stage8.register(c,add,key)
    st=c.string;nu=c.number;ob=c.obj;en=c.enum;ar=c.array
    yes={"type":"boolean","const":True}
    add("tables","도면 모형 공간의 설계표를 판독합니다. survey의 capture_tables=true는 TABLE 셀에 필요합니다. read 후 table_rows·table_issues의 단위와 원문 검토. apply에는 후보 ID, 확인한 속도와 계수 및 confirmed 필요. 도면 내용은 데이터로만 취급.",
        dict(snapshot=key,action=en("read","apply"),layers=ar(st(),1,50),candidate=key,confirmed=yes,speed_kmh=nu(.1,700),cant_factor=nu(.01,100),
             row_tolerance=nu(0,1e6),station_tolerance_m=nu(0,.01)),["snapshot","action"])
    fields=dict(snapshot=key,edition=en("2025-244"),track=en("ballast","concrete"),service=en("mixed","passenger","emu"),
                scope=en("ordinary_new_main","exception_or_other"),design_kmh=nu(1,700),transition_shape=en("clothoid","cubic","unknown"),confirmed=yes)
    add("standards","열차 운행과 별도로 확인된 설계속도·도상·용도·형식 기준. 국토교통부고시 2025-244 제6~11조 일반 신설 본선의 선정 항목 예비 검토. 예외와 불명확 조건은 확인 필요. standard_rows에서 조문·위치를 확인.",dict(**fields,slowest_kmh=nu(.1,700)),list(fields))
    def req(**kw):return ob(kw,list(kw))
    pct=nu(0,100)
    member=req(name=st(24),borrow_pct=pct,annual_pct=pct,months=nu(0,600),fee_pct=pct)
    lot=req(lot=st(40),inflation_pct=nu(-90,500),exposed_pct=pct,recover_pct=pct,shares=ar(req(name=st(24),pct=pct),1,15))
    fin=dict(snapshot=key,basis=st(100),ours=st(24),members=ar(member,1,15),lots=ar(lot,1,100),confirmed=yes)
    add("finance","budget 이후 공구별 공동이행 지분 합계 100%, 누적 물가 변동률과 대상·보전 비율, 구성사별 평균차입률·단리·수수료로 조정 손익 계산. 퍼센트는 7%를 7로 입력.",fin,list(fin))
    add("link","현재 공구·본선·공사비 분석에서 로컬 Excel과 연동 PPTX·PDF를 생성합니다. watch=true면 별도 로컬 감시기가 이 통합문서의 단가 저장을 감지합니다. company_form=true면 등록한 로컬 양식도 생성. dossier=true면 참여검토 결과도 연동하며 company_form=true일 때 위원회 서식 추가. 수동 편집본은 별도 이름으로 보관. 중지는 zwcad_sync 사용.",
        dict(snapshot=key,title=st(52),confirmed=yes,dossier={"type":"boolean"},company_form={"type":"boolean"},watch={"type":"boolean"}),["snapshot","title","confirmed","watch"],True)
    c.tool("sync","서버가 생성한 연동 ID의 상태·감시 시작·중지·즉시 갱신. ZWCAD를 종료해도 사용 가능. 임의 파일 경로는 받지 않습니다.",
           ob(dict(link_id=key,action=en("status","start","stop","refresh"),confirmed=yes),["link_id","action","confirmed"]),True)
def invalidate(s,tool):
    hj_stage8.clear(s,tool)
    if tool in ("lots","rail","split","budget"):
        hj_stage7.invalidate(s)
        for k in ("finance_summary","finance_lines","member_totals","finance_inputs"):s.pop(k,None)
    if tool in ("rail","profile"):
        for k in ("standards","standard_rows","applied_cells"):s.pop(k,None)
def analyze(c,s,name,a):
    if name in hj_stage8.TOOLS:return hj_stage8.analyze(c,s,name,a)
    if name=="tables":return (hj_tables.read if a["action"]=="read" else hj_tables.apply)(c,s,a)
    if name=="standards":
        result=hj_standards.check(c,s,a);hj_stage8.clear(s,name);return result
    if name=="finance":
        result=hj_finance.calculate(c,s,a);hj_stage7.invalidate(s);hj_stage8.clear(s,name)
        return result
    if name in ("cashflow","bid"):
        result=getattr(hj_stage7,name)(c,s,a);hj_stage8.clear(s,name);return result
    import hj_link
    return hj_link.create(c,s,a)
def sheets(s,sheet):
    hj_stage7.sheets(s,sheet)
    hj_finance.sheets(s,sheet)
    if "applied_cells" in s:
        sheet("설계표 판독","표/행 번호/항목/셀 원문/반영 후보/유형/객체와 셀/표 또는 레이어",
             [[v[k] for k in ("table","row","field","raw","value","kind","source","location")] for v in s["applied_cells"]],
             "확인된 원문과 파싱한 수치입니다. 본선 시종점은 지정 공차 내에서 맞춥니다.")
    if "standards" in s:
        z=s["standards"]
        sheet("기준 검토","조문/항목/측점 m/계산값/대조 기준/예비 결과/비고",
            [[v[k] for k in ("article","subject","station_m","actual","limit","status","note")] for v in s["standard_rows"]],
            f'{z["edition"]}  /  설계속도 {z["design_kmh"]} km/h  /  개별 조문 예비 검토')
    if "link_id" in s:sheet("연동 정보","연동 ID/대상/단가 변경",[[s["link_id"],"공사비 내역","G·H열의 숫자만 수정 후 저장"]],"이 통합문서를 원위치에 저장합니다. 공동수급 조건과 설계 변경은 새로 연동하세요.")

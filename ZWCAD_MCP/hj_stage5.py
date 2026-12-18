"""Registration and snapshot dependencies for the additional read-only calculations."""
SECTIONS=("zones","split_checks","profile_points","vertical_segments","transitions","cant_input","vertical_input","budget_lines","budget_lots","scenarios")
def register(c,add,key,path,rule):
    st=c.string;nu=c.number;ar=c.array;ob=c.obj;en=c.enum
    yes={"type":"boolean","const":True}
    cond={k:v for k,v in rule["properties"].items() if k!="lot"}
    cond["measure"]=en("length","area")
    zone=ob(dict(lot=st(40),path=path),["lot","path"])
    add("split","도면의 직선 폐합 경량 폴리선 공구 경계로 WCS XY 기준 선·호·원·경량 폴리선 길이 및 직선 폐합·원 면적 자동 분할. 경계 경로는 핸들 또는 참조 내부 경로. 공유선과 잔량 제외. 기존 lots를 교체. split_checks 검산.",
        dict(snapshot=key,zones=ar(zone,1,100),rules=ar(ob(cond,["item","measure"]),1,200)),["snapshot","zones","rules"])
    vert=ob(dict(station_m=nu(),elevation_m=nu(-10000,10000),curve_m=nu(0,1e6)),["station_m","elevation_m"])
    tr=ob(dict(from_m=nu(),to_m=nu(),start_radius_m=nu(),end_radius_m=nu()),["from_m","to_m","start_radius_m","end_radius_m"])
    sup=ob(dict(station_m=nu(),cant_mm=nu(-1000,1000)),["station_m","cant_mm"])
    add("profile","rail 이후 확인된 종단 교점(양 끝 포함)과 대칭 포물선장, 클로소이드 구간, 속도, 평형캔트 계수와 부호 있는 캔트 표를 분석. 반경과 캔트는 좌곡선 양수·우곡선 음수, 직선 반경 0. 평면 좌표는 유지. 기준 적합성 판정 제외.",
        dict(snapshot=key,basis=st(100),vertical=ar(vert,2,500),transitions=ar(tr,0,500),speed_kmh=nu(.1,700),cant_factor=nu(.01,100),cant=ar(sup,2,2000)),
        ["snapshot","basis","vertical","transitions","speed_kmh","cant_factor","cant"])
    won=c.integer(0,10**13)
    price=ob(dict(source=en("quantity","structure"),lot=st(40),item=st(60),unit=en("m","㎡","개"),price_won=won,direct_won=won),
             ["source","item","unit","price_won","direct_won"])
    extra=ob(dict(lot=st(40),indirect_pct=nu(0,500),fixed_won=won),["lot","indirect_pct","fixed_won"])
    add("budget","검증한 공구 물량과 단가로 부가세 제외 원화 공사비·실행원가·이익·공사비 대비 수익률 산출. 직접비에 간접비율 적용 후 고정비 가산. 구조물 중복과 제외 항목을 확인. 실단가 추정 금지. example은 가상 시험 전용.",
        dict(snapshot=key,basis=st(100),scenario=en("estimate","example"),ex_vat=yes,confirmed=yes,include_structures={"type":"boolean"},
             accept_partial=yes,rates=ar(price,1,500),overheads=ar(extra,1,100),cost_changes_pct=ar(nu(-100,500),0,10)),
        ["snapshot","basis","scenario","ex_vat","confirmed","include_structures","rates","overheads"])

def analyze(c,name,s,a):
    import hj_lots,hj_rail,hj_split,hj_profile,hj_budget
    jobs=dict(lots=hj_lots.calculate,split=hj_split.split,rail=hj_rail.analyze,profile=hj_profile.profile,budget=hj_budget.budget)
    # Compute first. Never replace valid results with half of a failed calculation.
    result=jobs[name](c,s,a)
    stale=[]
    if name in ("lots","split","rail"):stale.extend(("budget","budget_lines","budget_lots","scenarios"))
    if name=="lots":stale.extend(("split_checks","zones"))
    if name=="rail":stale.extend(("profile","profile_points","vertical_segments","transitions","cant_input","vertical_input"))
    for k in stale:s.pop(k,None)
    import hj_stage6
    hj_stage6.invalidate(s,name)
    return result

"""Screen selected general main-line provisions from MOLIT Notice 2025-244. No exceptions inferred."""
import math
from collections import Counter
from bisect import bisect_right
URL="https://www.law.go.kr/LSW/admRulLsInfoP.do?admRulSeq=2100000259150"
EDITION="국토교통부고시 제2025-244호 (2025.5.16.)"
# Tables in arts 6(1), 7(1), 8(1),(4), 9 and 11(2), normal new main lines through 250 km/h.
SPEEDS=(70,120,150,200,250)
def limits(v,slab,mixed):
    def tab(values,other):return dict(zip(SPEEDS,values)).get(v,other)
    C,D=(180,130) if slab else (160,100)
    R=tab([400,600,900,1600,2400] if slab else [400,700,1100,1900,2900],max(400,11.8*v*v/(C+D)))
    band=[(70,100),(100,83),(120,69),(150,57),(200,40),(250,32)]
    delta=next(d+(v-a)*(e-d)/(b-a) for (a,d),(b,e) in zip(band,band[1:]) if a<=v<=b)
    return dict(R=R,C=C,D=D,trigger=tab([600,2500,5000,12000,24000],11.8*v*v/delta),
                c1=tab([.6,.9,1.1,1.45,1.85],max(.6,.00731*v)),c2=tab([.45,.75,.95,1.25,1.55],.00618*v),
                spacing=tab([40,60,80,100,130],max(20,.5*v)),g=25 if mixed else 35,
                min_grade=1.5*v/3.6,dg=5 if v<=70 else 4 if v<=200 else 1,
                rv=tab([1800,5000,8000,14000,22000],min(40000 if slab else 25000,max(1800,.35*v*v))))

def check(c,s,a):
    c.require(s.get("profile") and a["edition"]=="2025-244","PROFILE","먼저 적용 기준판과 종단·캔트 분석을 확인하세요.")
    p=s["profile"];v=a["design_kmh"];slab=a["track"]=="concrete";mixed=a["service"]=="mixed"
    standard=a["scope"]=="ordinary_new_main" and 70<=v<=250
    out=[]
    def test(article,subject,station,actual,bound,ok,comment=""):
        verdict="확인 필요" if ok is None or not standard else "충족" if ok else "미충족"
        out.append(dict(article=article,subject=subject,station_m=station,actual=actual,limit=bound,status=verdict,note=comment))
    if not standard:
        test("제6~11조","적용 범위",None,v,"일반 신설 본선 70~250km/h",None,"예외·특수구간 또는 속도 범위 밖")
    else:
        lim=limits(v,slab,mixed)
        seg=s["rail_segments"];ts=s["transitions"];cant=s["cant_input"]
        stations=[r["station_m"] for r in cant]
        def mm(x):
            i=max(0,min(len(cant)-2,bisect_right(stations,x)-1))
            u,w=cant[i:i+2]
            return u["cant_mm"]+(w["cant_mm"]-u["cant_mm"])*(x-stations[i])/(stations[i+1]-stations[i])
        def limit(art,name,x,actual,threshold,unit,minimum=False,allowed=True,note=""):
            ok=actual>=threshold-1e-7 if minimum else actual<=threshold+1e-7
            test(art,name,x,actual,("≥ " if minimum else "≤ ")+f"{threshold:.5f}".rstrip("0").rstrip(".")+" "+unit,ok if allowed else None,note)
        for row in seg:
            if row["radius_m"]:limit("제6조①","곡선반경",row["from_m"],row["radius_m"],lim["R"],"m",True)
        limit("제7조①","설정캔트 절댓값",None,p["max_cant_mm"],lim["C"],"mm")
        points=s["profile_points"]
        def deficit(w):
            k=w["curvature"]
            return (11.8*v*v*k-w["cant_mm"])*(1 if k>=0 else -1) if k else 0.
        worst=max(points,key=deficit)
        limit("제7조①","설계속도 부족캔트",worst["station_m"],max(0,deficit(worst)),lim["D"],"mm",allowed=not p["curvature_jumps"],
              note="완화구간의 점진적 변화 전제. 적용 속도는 설계속도.")
        if "slowest_kmh" in a:
            slow=a["slowest_kmh"]
            c.require(slow<=v,"SPEED","저속 열차의 속도를 확인하세요.")
            def excess(w):
                k=w["curvature"]
                return w["cant_mm"]*(1 if k>=0 else -1)-11.8*slow**2*abs(k) if k else abs(w["cant_mm"])
            z=max(points,key=excess)
            limit("제7조②","저속 초과캔트",z["station_m"],max(0,excess(z)),110,"mm",note="속도차 검토 요청 구간")
        else:test("제7조②","초과캔트",None,None,"저속 운행조건 필요",None)
        for prev,nxt in zip(seg,seg[1:]):
            x=prev["to_m"];r1,r2=prev["radius_m"],nxt["radius_m"]
            if not (r1 or r2):continue
            if r1 and r2 and abs(r1-r2)<1e-7 and prev["turn"]==nxt["turn"]:continue
            if not (r1 and r2) and (r1 or r2)>=lim["trigger"]:continue
            covered=any(t["from_m"]-1e-7<=x<=t["to_m"]+1e-7 for t in ts)
            test("제8조③" if r1 and r2 else "제8조①","완화곡선 삽입",x,"있음" if covered else "없음","필요",covered if not (r1 and r2) else None,"복합곡선 별도 확인" if r1 and r2 else "")
        for t in ts:
            x,y=t["from_m"],t["to_m"]
            u,w=mm(x),mm(y)
            dC=abs(w-u);dD=abs(11.8*v*v*(t["k1"]-t["k0"])-(w-u))
            required=max(lim["c1"]*dC,lim["c2"]*dD)
            limit("제8조④","완화곡선장",x,t["length_m"],required,"m",True,note="설정·부족캔트 변화량 중 지배값")
            pos=[x]+[n for n in stations if x<n<y]+[y]
            vs=[mm(n) for n in pos]
            ramp=all((b-a0)*(w-u)>0 for a0,b in zip(vs,vs[1:]))
            test("제7조④","캔트 체감",x,dC,"완화구간 전체",ramp if dC>0 else None)
        if ts:
            shape=a["transition_shape"]
            test("제8조⑤","완화곡선 형상",None,{"unknown":"미확인","clothoid":"클로소이드","cubic":"3차 포물선"}[shape],"3차 포물선",
                 None if shape=="unknown" else shape=="cubic","확인한 설계도서의 형상 표기 기준. 좌표 검증 별도")
        changes=[]
        for u,w in zip(cant,cant[1:]):
            x,y=u["station_m"],w["station_m"]
            if u["cant_mm"]!=w["cant_mm"]:
                if changes and abs(changes[-1][1]-x)<1e-8:changes[-1][1]=y
                else:changes.append([x,y])
                if not any(t["from_m"]-1e-6<=x and y<=t["to_m"]+1e-6 for t in ts):
                    test("제7조④","완화구간 외 체감",x,y-x,"위치 및 체감길이",None)
        for one,two in zip(changes,changes[1:]):
            limit("제9조","캔트 변화 사이 길이",one[1],two[0]-one[1],lim["spacing"],"m",True)
        if s["rail"]["kink_count"] or s["rail"]["gap_count"] or p["curvature_jumps"] or p["max_turn_delta_deg"]>1e-5:
            test("제8조","평면 접속",None,None,"도면과 곡률표 대조",None)
        limit("제10조①","본선 최대 기울기",None,p["max_grade_permille"],lim["g"],"‰")
        if not mixed:test("제10조①","연속 구간 기울기",None,None,"10km 평균 및 연속장",None,"구간 전후 자료 확인")
        for arc in seg:
            if not arc["radius_m"]:continue
            x,y=arc["from_m"],arc["to_m"]
            values=[]
            for b in s["vertical_segments"]:
                l,h=max(x,b["from_m"]),min(y,b["to_m"])
                if h<=l:continue
                values.extend(abs(b["grade_in"]+(n-b["from_m"])/b["length_m"]*(b["grade_out"]-b["grade_in"])) for n in (l,h))
            if values:limit("제10조②","곡선부 환산기울기",x,max(values),lim["g"]-700/arc["radius_m"],"‰",note="원도면 원곡선 투영 구간")
        pv=s["vertical_input"];grades=[]
        for u,w in zip(pv,pv[1:]):
            length=w["station_m"]-u["station_m"]
            grades.append(1000*(w["elevation_m"]-u["elevation_m"])/length)
            limit("제10조④","동일 기울기 구간",u["station_m"],length,lim["min_grade"],"m",True,note="교점 간격 기준")
        for i,row in enumerate(pv[1:-1],1):
            x=row["station_m"];L=row.get("curve_m",0);dg=abs(grades[i]-grades[i-1])
            if dg>=lim["dg"]-1e-8:test("제11조①","종곡선 설치",x,L,"필요",L>0)
            if not L:continue
            limit("제11조④","종곡선장",x,L,20,"m",True)
            if dg>1e-8:limit("제11조②","종곡선 환산반경",x,L*1000/dg,lim["rv"],"m",True,note="대칭 포물선 L/기울기 차. 실제 반경 별도 대조")
            hit=any(min(x+L/2,t["to_m"])-max(x-L/2,t["from_m"])>1e-6 for t in ts)
            same=any(t["from_m"]<=x-L/2 and t["to_m"]>=x+L/2 for t in seg)
            ok=(None if slab else False) if hit else True if same else None
            test("제11조⑤","종곡선 평면 위치",x,"완화구간 중첩" if hit else "단일 구간" if same else "복수 구간","직선 또는 단일 원",ok,"콘크리트도상 예외 근거 별도 확인" if hit and slab else "")
    result=dict(edition=EDITION,source=URL,design_kmh=v,track=a["track"],service=a["service"],scope=a["scope"],slowest_kmh=a.get("slowest_kmh"),
                counts=dict(Counter(w["status"] for w in out)),checked=len(out),note="선정 조문 예비 검토. 현장 예외, 개정·경과규정과 상세 도서 대조 필요. 전체 설계 적합 판정 아님.")
    s.update(standards=result,standard_rows=out)
    return result

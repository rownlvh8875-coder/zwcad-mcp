"""Confirmed procurement checks, financing using outstanding balances, and share enumeration."""
from decimal import Decimal as D,ROUND_CEILING
from copy import deepcopy
from math import ceil
from hj_budget import won
from hj_finance import ratio,calculate
from hj_stage7 import date
from hj_sources import AGENCIES

PROFILES={
 "KR":("국가철도공단 공사낙찰적격세부심사기준","공사 구분·금액별 별표, 평가기준과 특례","https://ebid.kr.or.kr/spt/bbs/pdsDetail.do?irBeonho=538&menuNo=64000"),
 "PPS":("조달청 시설공사 적격심사세부기준","공고일과 추정가격별 별표, 법정경비와 순공사원가","https://www.law.go.kr/admRulLsInfoP.do?admRulId=35043&efYd=0"),
 "LH":("한국토지주택공사 공사 입찰집행기준","일반·간이 구분, 공고별 시행판과 심사항목","https://ebid.lh.or.kr/ebid.cm.om.cmd.DataOutListCmd.dev"),
 "EX":("한국도로공사 공사 입찰공고별 심사기준","해당 공고 원문과 도로공사 평가표 대조 필수","")}
def award(c,s,a):
    t=s.get("tender");c.require(t and t["candidate"]==a["candidate"],"STALE","공고 후보를 확인하세요.")
    b=s.get("bid_summary");c.require(b,"BID","현재 투찰 분석이 필요합니다.")
    agency=a["agency"];method=a["method"];profile=PROFILES[agency];h=t["hints"]
    if method=="weighted":
        profile=(AGENCIES[agency]+" 공고별 가중치기준방식","설계·가격 배점, 적격 설계, 가격 환산표","https://www.law.go.kr/LSW/lsLinkCommonInfo.do?chrClsCd=010202&lsJoLnkSeq=1033531669")
    elif method=="comprehensive":
        profile=(AGENCIES[agency]+" 종합심사 공고","심사 유형, 금액 구간, 단가·균형가격","https://ebid.lh.or.kr/ebid.cm.om.cmd.DataOutListCmd.dev" if agency=="LH" else "")
    rows=[]
    def flag(k,ok,val,ref):rows.append(dict(item=k,status="보류" if ok is None else "충족" if ok else "미충족",value=str(val),basis=ref))
    flag("원문 대조",True if not t["warnings"] and not t["conflicts"] else None," / ".join(t["warnings"]+list(t["conflicts"])) or "충돌 없음","공고·안내서")
    for k in ["agency","method"]:
        flag(k,True if h.get(k)==a[k] else None,h.get(k,"미확정"),a[k])
    norm=a["edition"].strip()
    verified=a["edition_verified"] and a["clause"].strip() and norm and any(norm.replace(" ","") in r["raw"].replace(" ","") for r in s["tender_rows"])
    flag("적용판 확인",True if verified else None,norm,profile[1]+" / "+a["clause"])
    target={"PPS":"추정가격 구간·별표","KR":"철도 공사 구분·별표 또는 입찰방식","LH":"심사유형·적용 구간","EX":"해당 입찰공고 심사표"}[agency]
    evidence=a.get("agency_rule","").strip()
    scope=any(evidence.replace(" ","") in r["raw"].replace(" ","") for r in s["tender_rows"])
    flag(agency+" "+target,True if len(evidence)>=4 and scope and a.get("agency_checked") else None,evidence or "확인 필요",profile[0])
    if agency=="PPS":
        flag("공고일·추정가격",True if all(any(r["field"]==k and term in r["value"] for r in s["tender_rows"]) for k,term in [("공고일","공고일"),("기준금액","추정가격")]) else None,norm,"가격구간별 적용판 확인")
    if agency=="LH" and method=="comprehensive":flag("일반형·간이형",True if ("간이" in evidence or "일반" in evidence) else None,evidence,"공고별 심사유형")
    if agency=="EX":flag("도로공사 공고 원문",True if evidence and any(r["location"].startswith("notice.") and evidence in r["raw"] for r in s["tender_rows"]) else None,evidence,"안내서만으로 판정하지 않음")
    for k in ("floor_pct","design_weight","price_weight","pass_score","min_share_pct","max_members"):
        if k in h and k in a and h[k]!=a[k]:flag(k,None,a[k],"판독값과 상이")
    ref=a["reference_won"];offer=a["offer_won"];deduct=a.get("deduction_won",0)
    c.require(ref>deduct and offer>0,"PRICE","기준금액과 제외금액을 확인하세요.")
    rate=(offer-deduct)/(ref-deduct)
    flag("금액 기준",True if a["vat_aligned"] else None,a["price_basis"],"투찰액·예정가격·제외금액의 동일 세금 기준")
    flag("금액 상한",offer<=a["limit_won"] if "limit_won" in a else None,offer,a.get("limit_won","미확인"))
    if a.get("net_rule")=="apply":
        net=a.get("net_won")
        flag("순공사원가 하한",offer*100>=98*net if net else None,offer,(98*net+99)//100 if net else "근거 누락")
    elif a.get("net_rule")!="excluded":flag("순공사원가 적용",None,"미확정","계약 근거 확인")
    score=None;floor=None
    if method=="qualification" or "floor_pct" in a or "floor_pct" in h:
        limit=a.get("floor_pct",h.get("floor_pct"))
        if limit is not None:
            floor=deduct+int((D(ref-deduct)*ratio(limit)).to_integral_value(rounding=ROUND_CEILING))
        flag("조정 하한",offer>=floor if floor is not None and "deduction_won" in a else None,offer,floor if floor is not None else "하한율·제외액 필요")
    if method=="weighted":
        x=a.get("design_weight",h.get("design_weight"));y=a.get("price_weight",h.get("price_weight"))
        if x is not None and y is not None and x+y==100 and "design_score" in a and "price_score" in a:
            score=(x*a["design_score"]+y*a["price_score"])/100
        flag("가중 합산",True if score is not None else None,score,"설계·가격 환산점수와 가중치")
        if "design_min" in a:flag("설계 최소점수",a["design_score"]>=a["design_min"] if "design_score" in a else None,a.get("design_score"),a["design_min"])
        if "best_other" in a:
            flag("비교점수",None if score is None or abs(score-a["best_other"])<1e-9 else score>a["best_other"],score,a["best_other"])
    else:
        if "nonprice_points" in a and "price_points" in a:score=a["nonprice_points"]+a["price_points"]+a.get("adjustment",0)
    threshold=a.get("pass_score",h.get("pass_score"))
    if threshold is not None or method=="qualification":
        flag("통과점수",score>=threshold if score is not None and threshold is not None else None,score,threshold or "확인")
    if method=="comprehensive":
        flag("종합심사",None,score,"입찰자 분포·균형가격·단가 심사 및 순위 별도 확인")
    if not a["qualified"] and a["qualification_checked"]:flag("참가자격",False,"증빙 미충족","공고상 참가요건")
    flag("자격 증빙",True if a["qualification_checked"] and a["qualified"] else None,"면허·지역·실적·PQ",a["clause"])
    members=s["finance_inputs"];minimum=a.get("min_share_pct",h.get("min_share_pct"));maximum=a.get("max_members",h.get("max_members"))
    joint=a["joint_mode"]=="joint" and h.get("joint")=="공동이행"
    mismatched=any(k in t["conflicts"] or (k in a and k in h and a[k]!=h[k]) for k in ("min_share_pct","max_members"))
    if mismatched:joint=False
    flag("공동이행 범위",True if joint else None,a["joint_mode"],"분담·혼합은 분모와 별도 협약 확인")
    for lot in members["lots"]:
        vals=[x["pct"] for x in lot["shares"] if x["pct"]>0]
        flag(lot["lot"]+" 지분",min(vals)>=minimum and len(vals)<=maximum if joint and None not in (minimum,maximum) else None,min(vals),f"최소 {minimum}% / 최대 {maximum}사")
    status="미충족" if any(r["status"]=="미충족" for r in rows) else "보류" if any(r["status"]=="보류" for r in rows) else "입력 조건 충족"
    result=dict(agency=AGENCIES[agency],method=method,profile=profile[0],edition=norm,source=profile[2],clause=a["clause"],score=score,rate=rate,
        floor_won=floor,offer_won=offer,minimum=minimum,maximum=maximum,joint=joint,status=status,note="공고별 입력 조건과 점수 검토. 최종 순위와 실제 낙찰 여부는 별도 심사.")
    s.update(award=result,award_rows=rows,award_input=a)
    return result

def forecast(c,s,a,case,actual=False):
    # A scenario replaces the old average-loan fee/interest, never adds both.
    o=s["finance_summary"]["ours"];params=s["cash_input"];name=case["name"]
    cost=o["base_cost"]+o["rise"];revenue=o["revenue_won"]
    start=params["start"];n=len(params["progress_pct"])
    delay=int(case["delay"]);pause=int(a["pause_after"])
    c.require(pause<n and (not delay or 0<pause<n),"TIMING","순연 직전의 기성월을 확인하세요.")
    material=sum(won(D(r["exposed_won"])*ratio(r["rise_pct"])*D(o["base_cost"])/D(s["finance_summary"]["project"]["base_cost"])) for r in case["materials"]) if case["materials"] else 0
    overhead=delay*a["monthly_delay_won"]
    refund=won(D(material)*ratio(case["recovery_pct"]))
    int_rate=ratio(a["annual_pct"]);fee_rate=ratio(a["fee_pct"])
    actuals=a.get("observed",[]) if actual else []
    # Lock actual months. Incremental shocks affect only the remaining spend and billings.
    cutoff=min(len(a.get("observed",[])),n)
    left_p=sum((ratio(p) for p in params["progress_pct"][cutoff:]),D(0))
    left_v=sum((ratio(p) for p in params["spend_pct"][cutoff:]),D(0))
    c.require((not material or left_v>0) and (not refund or left_p>0),"HISTORY","추가 재료비와 보전액을 적용할 잔여 공정이 없습니다.")
    horizon=max(n+delay+int(params["release_months"]),max(i+1+int(lag)+(delay if i>=pause else 0) for i,lag in enumerate(params["collection_months"])),len(actuals))
    rows=[];payments=[0]*horizon;incurred=[0]*horizon
    cumulative=used=remaining_p=remaining_v=D(0);bill=paid=reserved=0
    for i,(p,v,lag) in enumerate(zip(params["progress_pct"],params["spend_pct"],params["collection_months"],strict=True)):
        j=i+(delay if i>=pause else 0)
        cumulative+=ratio(p);used+=ratio(v)
        if i>=cutoff:remaining_p+=ratio(p);remaining_v+=ratio(v)
        gross=won(revenue*cumulative)+(won(refund*remaining_p/left_p) if refund else 0);hold=won(gross*ratio(params["retention_pct"]))
        payments[j+int(lag)]+=gross-bill-hold+reserved
        new=won(cost*used)+(won(material*remaining_v/left_v) if material else 0);incurred[j]+=new-paid;bill,paid,reserved=gross,new,hold
    payments[n+delay+int(params["release_months"])-1]+=reserved
    for j in range(pause,pause+delay):incurred[j]+=a["monthly_delay_won"]
    cash=params["opening_won"];debt=0;peak=interest=fee=0;peak_month=None
    for i,(inflow,outflow) in enumerate(zip(payments,incurred,strict=True)):
        initial=debt;cash+=inflow-outflow
        if i<len(actuals):
            obs=actuals[i];c.require(obs["month"]==date(start,i) and obs["repay_won"]<=initial+obs["draw_won"],"LEDGER","실적 월순서와 원금상환액을 확인하세요.")
            draw=obs["draw_won"];repay=obs["repay_won"];avg=obs["avg_won"];basis="실적"
            c.require(max(0,initial-repay)<=avg<=initial+draw,"LEDGER","실적 평잔이 차입 범위를 벗어납니다.")
            rate=ratio(obs["annual_pct"])
        else:
            # Monthly cash received/paid before financing. Interest paid at month end.
            draw=max(0,-cash);repay=min(initial,max(0,cash));avg=D(2*initial+draw-repay)/2
            basis="예측";rate=int_rate
        charge=won(draw*fee_rate);intr=won(D(avg)*rate/12)
        cash+=draw-repay-intr-charge;debt+=draw-repay
        gap=max(0,-cash);interest+=intr;fee+=charge
        need=debt+gap
        if need>peak:peak=need;peak_month=date(start,i)
        rows.append(dict(case=name,month=date(start,i),basis=basis,inflow=inflow,outflow=outflow,opening=initial,draw=draw,repay=repay,
           balance=debt,avg=float(avg),annual=float(rate),interest=intr,fee=charge,cash=cash,unfunded=gap,need=need))
    profit=revenue+refund-cost-material-overhead-interest-fee
    c.require(cash-debt-params["opening_won"]==profit,"RECONCILE","미상환 차입금과 잔액을 확인하세요.")
    return dict(name=name,material=material,delay=delay,overhead=overhead,refund=refund,interest=interest,fee=fee,finance=interest+fee,
            revenue=revenue+refund,cost=cost+material+overhead+interest+fee,profit=profit,margin=profit/(revenue+refund),
            peak=peak,peak_month=peak_month,closing=debt,closing_cash=cash,limit_exceeded=peak>a["limit_won"]),rows

def risk(c,s,a):
    c.require(s.get("cash_input") and a["basis"].strip() and s["finance_summary"]["project"]["base_cost"]>0,"CASH","월별 현금흐름 및 조달 근거를 확인하세요.")
    base=dict(name="기준",delay=0,materials=[],recovery_pct=0);cases=[base,*a["cases"]]
    c.require(len({v["name"] for v in cases})==len(cases),"SCENARIO","시나리오 이름 중복")
    result=[];months=[];details=[]
    for v in cases:
        c.require(len({x["item"] for x in v["materials"]})==len(v["materials"]) and sum(x["exposed_won"] for x in v["materials"])<=s["finance_summary"]["project"]["base_cost"],"EXPOSURE","재료별 추가 노출액과 중복을 확인하세요.")
        c.require(not v["delay"] or len(a.get("observed",[]))<=a["pause_after"],"HISTORY","차입 실적 기간 이후에 지연을 반영하세요.")
        z,r=forecast(c,s,a,v,True);result.append(z);months.extend(r)
        for x in v["materials"]:details.append(dict(case=v["name"],**x))
    worst=min(result,key=lambda v:v["profit"])
    ans=dict(base=result[0],worst=worst,peak=max(x["peak"] for x in result),observed=len(a.get("observed",[])),limit=a["limit_won"],basis=a["basis"],
             note="실적은 월별 차입·상환·평잔 및 연율 입력 기준. 이후 월초·말 원금 평균 추정, 월말 이자·인출 수수료 지급. 미조달 현금 포함 한도 비교.")
    s.update(risk=ans,risk_input=a,risk_cases=result,loan_rows=months,materials=details)
    return ans

def shares(c,s,a):
    c.require(s.get("award") and s.get("risk") and s["award"]["joint"],"JOINT","공동이행에 한해 공고 검토와 자금 분석이 필요합니다.")
    z=s["award"];terms=s["finance_inputs"];names=[m["name"] for m in terms["members"]]
    lim={x["name"]:x for x in a["bounds"]};ours=terms["ours"]
    c.require(z["minimum"] is not None and z["maximum"] is not None and len(lim)==len(a["bounds"])==len(names)<=z["maximum"] and set(lim)==set(names),"BOUNDS","구성사 수, 공고상 상한과 최소 지분을 확인하세요.")
    step=int(a["step_pct"]);mins=[];maxs=[]
    for n in names:
        r=lim[n];lo=max(ceil(z["minimum"]),int(r["min_pct"]));hi=int(r["max_pct"])
        c.require(lo<=hi and lo>0,"BOUNDS","참여사별 지분 범위를 확인하세요.")
        mins.append(ceil(lo/step)*step);maxs.append(hi//step*step)
    options=[];checks=0
    def walk(i,left,path):
        nonlocal checks
        checks+=1;c.require(checks<80000,"GRID","지분 간격을 넓히거나 범위를 좁히세요.")
        if i==len(names):
            if left==0:options.append(path)
            return
        for x in range(mins[i],min(left,maxs[i])+1,step):
            if sum(mins[i+1:])<=left-x<=sum(maxs[i+1:]):walk(i+1,left-x,path+[x])
    walk(0,100,[])
    c.require(100%step==0,"GRID","지분 간격은 합계 100%를 구성할 수 있어야 합니다.")
    c.require(len(options)<=4000 and len(options)*len(s["loan_rows"])<=400000,"GRID","시나리오 수나 지분 구간을 줄이세요.")
    cfg=deepcopy(terms);rows=[]
    cases=[dict(name="기준",delay=0,materials=[],recovery_pct=0),*s["risk_input"]["cases"]]
    for vals in options:
        for unit in cfg["lots"]:unit["shares"]=[dict(name=n,pct=p) for n,p in zip(names,vals)]
        tmp=dict(s);f=calculate(c,tmp,cfg)
        outcomes=[forecast(c,tmp,s["risk_input"],v)[0] for v in cases]
        worst=min(outcomes,key=lambda v:v["profit"]);peak=max(v["peak"] for v in outcomes)
        ok=peak<=s["risk_input"]["limit_won"] and min(v["margin"] for v in outcomes)>=a["min_margin_pct"]/100 and all(v["base_price"]<=lim[v["name"]]["capacity_won"] for v in tmp["member_totals"])
        rows.append(dict(allocation=" / ".join(f"{n} {p}%" for n,p in zip(names,vals)),ours=vals[names.index(ours)],base=outcomes[0]["profit"],
            worst=worst["profit"],margin=min(v["margin"] for v in outcomes),peak=peak,eligible=ok,split=vals))
    rows.sort(key=lambda v:(v["eligible"],v["worst"],v["base"],-v["peak"]),reverse=True)
    eligible=sum(v["eligible"] for v in rows)
    ans=dict(tested=len(rows),eligible=eligible,best=rows[0] if eligible else None,step=step,
        note="전 공구 공통 지분을 격자 탐색. 각 사 도급 한도·당사 최저수익률·자금한도 충족 후 최악 시나리오 당사 이익 최대화. 대안은 전 기간 예측 차입으로 비교하며 기존 지분을 바꾸지 않습니다.")
    s.update(allocation=ans,share_rows=rows,share_input=a)
    return ans

def decide(c,s,a):
    c.require(all(k in s for k in ["risk","award","bid_summary","cost_ref","tender"]) and s["cost_ref"]["applied"] and s["cost_ref"]["key"]==s["tender"]["key"],"REVIEW","동일 사업의 내역 연동과 공고·현금흐름·투찰 검토를 먼저 완료하세요.")
    c.require(a["title"].strip() and a["basis"].strip(),"REVIEW","안건명과 검토 근거를 입력하세요.")
    rows=[]
    def add(k,v,why):rows.append(dict(item=k,status=v,reason=why))
    x=s["risk"];b=s["bid_summary"];z=s["award"];counts=s.get("standards",{}).get("counts",{})
    add("낙찰 조건",{"미충족":"제외","보류":"보류","입력 조건 충족":"충족"}[z["status"]],z["agency"]+" / "+z["clause"])
    add("입찰 기준가격","충족" if s["award_input"]["linked_offer_won"]==b["current"]["bid_won"] else "보류","부가세 제외 환산액과 현재 도급액 대조")
    add("현행 단가 대조","보류" if s.get("price_changed") else "충족","연동 단가 변경. 원본 내역과 차이 확인" if s.get("price_changed") else "설계·원가·도면 대조 완료")
    add("검토 범위","보류" if s["budget"]["partial"] or s.get("filtered") or s.get("options",{}).get("box") or s.get("options",{}).get("layers") or s.get("scope","model")!="model" else "충족","부분 집계·도면 선택 범위 확인")
    add("기술 검토","보류" if not s.get("standards") or counts.get("미충족") or counts.get("확인 필요") else "충족",f'미충족 {counts.get("미충족",0)}건, 확인 필요 {counts.get("확인 필요",0)}건. 상세 설계 별도')
    add("목표 투찰","제외" if not b["feasible"] else "보류" if b["current"]["bid_won"]<b["combined_min"] or not b["current"]["permitted"] else "충족",f'기존 원가안의 최소 {b["combined_min"]:,}원')
    add("최저 수익률","충족" if min(v["margin"] for v in s["risk_cases"])>=a["min_margin_pct"]/100 else "보류",f'전체 시나리오 당사 최저 {min(v["margin"] for v in s["risk_cases"]):.2%}')
    add("조달 한도","보류" if x["peak"]>x["limit"] else "충족",f'최대 {x["peak"]:,}원 / 한도 {x["limit"]:,}원')
    bounds={r["name"]:r["capacity_won"] for r in s.get("share_input",{}).get("bounds",[])}
    excess=[r["name"] for r in s["member_totals"] if r["base_price"]>bounds.get(r["name"],0)]
    add("현재 지분 한도","보류" if excess else "충족","도급 한도 재확인  "+", ".join(excess) if excess else "각 사 기본 도급액 한도 이내")
    add("대안 지분","충족" if s.get("allocation",{}).get("best") else "보류","대안은 별도 협의·자격 검토")
    add("잔여 검토","충족" if a["manual_checked"] else "보류","실적·평점·보증·계약·현장 조건 확인")
    status="참여 제외 검토" if any(r["status"]=="제외" for r in rows) else "참여 보류" if any(r["status"]=="보류" for r in rows) else "참여 검토 가능"
    result=dict(status=status,pending=sum(r["status"]!="충족" for r in rows),total=len(rows),title=a["title"],basis=a["basis"],note="사전 검토 초안. 위원회의 의결·서명 및 실제 투찰은 별도 절차입니다.")
    s.update(decision=result,decision_rows=rows,decision_input=a)
    return result

"""Monthly cash timing and exact discrete bid thresholds. All prices exclude VAT."""
from decimal import Decimal as D
from fractions import Fraction
from itertools import accumulate
import math,re
from hj_budget import won
from hj_finance import ratio

SECTIONS=("cash_months","bid_scenarios","bid_points")
KEYS=(*SECTIONS,"cash_summary","cash_input","bid_summary","bid_input")

def register(c,add,key):
    yes={"type":"boolean","const":True}
    pct=c.number(0,100);lag=c.integer(0,60);amount=c.integer(1,10**14)
    def series(item):return c.array(item,1,240)
    a=dict(snapshot=key,start=c.string(7),progress_pct=series(pct),spend_pct=series(pct),
           collection_months=series(lag),retention_pct=pct,release_months=lag,opening_won=c.integer(0,10**14),
           basis=c.string(140),confirmed=yes)
    add("cashflow","공동수급 분석 후 당사 월별 현금흐름. YYYY-MM 시작월과 월별 증분 공정률·원가 지출률(각 합계 100), 기성 회수 시차 개월 배열, 유보율과 준공 후 반환 개월, 기초 가용액. 입력한 금융비용을 한 번만 배분.",a,list(a))
    a=dict(snapshot=key,reference_won=amount,reference_name=c.string(32),rates_pct=c.array(c.number(.001,200),1,60),
           step_won=c.integer(1,10**9),target_pct=c.number(0,95),basis=c.string(140),confirmed=yes,ex_vat=yes)
    add("bid","공동수급 분석 후 기준금액 대비 입찰률별 손익과 원 단위 투찰 하한 역산. 목표는 보전액 포함 조정 공사비 대비 이익률. 요율은 5%를 5로 기입. 공고금액, 투찰률 상하한은 근거가 있을 때만 지정.",
        dict(**a,notice_won=amount,floor_pct=c.number(0,200),ceiling_pct=c.number(.001,200)),list(a))

def invalidate(s):
    for k in KEYS:s.pop(k,None)

def basis(c,s,a):
    c.require(s.get("finance_summary") and a["confirmed"] and a["basis"].strip(),"FINANCE","공동수급 분석과 가정의 근거를 확인하세요.")
    return s["finance_summary"]

def date(start,i):
    m=int(start[:4])*12+int(start[-2:])-1+i
    return f"{m//12:04d}-{m%12+1:02d}"

def cashflow(c,s,a):
    f=basis(c,s,a);o=f["ours"];start=a["start"]
    c.require(re.fullmatch(r"(?:19|20|21)[0-9]{2}-(?:0[1-9]|1[0-2])",start),"MONTH","시작월은 YYYY-MM입니다.")
    progress=list(accumulate(map(ratio,a["progress_pct"])))
    spend=list(accumulate(map(ratio,a["spend_pct"])))
    n=len(progress);lags=[int(x) for x in a["collection_months"]]
    c.require(n==len(spend)==len(lags) and progress[-1]==spend[-1]==1,"SCHEDULE","월별 공정률과 지출률은 각각 합계 100%, 회수 개월은 월별로 입력하세요.")
    member=next(m for m in s["finance_inputs"]["members"] if m["name"]==o["name"])
    term=D(str(member["months"]));hold=ratio(a["retention_pct"])
    release=n-1+int(a["release_months"])
    periods=max(n,max(i+1+j for i,j in enumerate(lags)),release+1 if hold else 0,math.ceil(term) if member["annual_pct"] and member["borrow_pct"] else 0)
    revenue=o["revenue_won"];cost=o["base_cost"]+o["rise"]
    # Allocate differences between cumulative amounts to prevent rounding drift.
    collected=[0]*periods
    bill=paid=interest=retained=received=0
    opening=a["opening_won"];bal=opening;rows=[]
    for i in range(periods):
        pr=progress[i] if i<n else D(1);out=spend[i] if i<n else D(1)
        new_bill=won(revenue*pr);new_paid=won(cost*out)
        new_hold=won(new_bill*hold)
        new_interest=won(o["interest"]*min(term,D(i+1))/term) if term else 0
        fee=o["charge"] if i==0 else 0
        gross=new_bill-bill;reserve=new_hold-retained
        if i<n:collected[i+lags[i]]+=gross-reserve
        back=new_hold if i==release else 0
        receipt=collected[i]+back
        received+=receipt
        expense=new_paid-paid;charge=new_interest-interest
        flow=receipt-expense-charge-fee;bal+=flow
        rows.append(dict(month=date(start,i),index=i+1,progress=a["progress_pct"][i]/100 if i<n else 0,
            spent=a["spend_pct"][i]/100 if i<n else 0,lag=lags[i] if i<n else 0,
            progress_total=float(pr),spend_total=float(out),earned=gross,held=reserve,collect_index=i+1+lags[i] if i<n else 0,
            due=gross-reserve,paid=collected[i],returned=back,receipts=receipt,expense=expense,interest=charge,
            fee=fee,net=flow,balance=bal,ar=new_bill-received,gap=max(0,-bal)))
        bill,paid,retained,interest=new_bill,new_paid,new_hold,new_interest
    c.require(received==revenue and bal==opening+o["profit_won"] and not any(r["ar"]<0 for r in rows),"RECONCILE","기성 회수·원가 대사를 확인하세요.")
    trough=min(rows,key=lambda v:v["balance"])
    last=next((r["index"] for r in reversed(rows) if r["gap"]),0)
    summary=dict(basis=a["basis"],start=start,end=rows[-1]["month"],opening=opening,months=n,periods=periods,
        collection_min=min(lags),collection_max=max(lags),hold=float(hold),release=release+1,release_months=a["release_months"],
        term=member["months"],member=o["member"],peak_won=trough["gap"],peak_month=trough["month"] if last else None,
        recovery=rows[last]["month"] if 0<last<len(rows) else None,receipts=received,final_won=bal,
        profit_won=o["profit_won"],finance_won=o["financing"],cost_won=cost,
        note="당사 월말 기준 자금조달 전 잔액. 약정 평균차입 이자를 첫 달부터 기간 배분하고 일회 수수료는 첫 달 지급. 유보액은 준공 기준 반환.")
    s.update(cash_input=a,cash_summary=summary,cash_months=rows)
    return summary

def round_ratio(n,d):
    return (2*n+d)//(2*d)

def ceildiv(n,d):
    return -(-n//d)

def bid(c,s,a):
    f=basis(c,s,a);o=f["ours"];p=f["project"]
    ref=int(a["reference_won"]);step=int(a["step_won"])
    base=p["base_price"];our=o["base_price"];target=Fraction(str(a["target_pct"]))/100
    low=Fraction(str(a.get("floor_pct",0)))/100
    high=Fraction(str(a["ceiling_pct"]))/100 if "ceiling_pct" in a else None
    c.require(a["ex_vat"] and a["reference_name"].strip() and (high is None or low<=high),"BID","기준금액 명칭과 허용 범위를 확인하세요.")
    floor=max(1,math.ceil(ref*low/step))*step
    cap=math.floor(ref*high/step)*step if high is not None else None
    def trial(v):
        own=round_ratio(v*our,base)
        def results(z,w):
            total=w+z["refund"];profit=total-z["cost_won"]
            return total,profit,profit/total if total>0 else None
        r,t,m=results(p,v);u,g,h=results(o,own)
        return dict(bid_won=v,rate=v/ref,our_price=own,project_revenue=r,project_profit=t,project_margin=m,
                our_revenue=u,our_profit=g,our_margin=h,permitted=v>=floor and (cap is None or v<=cap))
    def required(z,goal,is_ours):
        # Integer amount before recovery. A half-won tie belongs to the higher rounded share.
        adjusted=max(1,ceildiv(z["cost_won"]*goal.denominator,goal.denominator-goal.numerator))
        need=max(0,adjusted-z["refund"])
        raw=ceildiv((2*need-1)*base,2*our) if is_ours else need
        return max(step,ceildiv(raw,step)*step)
    points=[]
    for goal in [Fraction(0),target]:
        for who,z in [("전체",p),("당사",o)]:
            minimum=required(z,goal,who=="당사")
            c.require(minimum<10**15,"SIZE","역산 금액이 Excel 정밀도 범위를 초과합니다.")
            points.append(dict(subject=who,kind="손익분기" if len(points)<2 else "목표",goal=float(goal),**trial(minimum)))
    chosen=max(points[2]["bid_won"],points[3]["bid_won"],floor)
    c.require(chosen<10**15,"SIZE","금액 범위를 확인하세요.")
    scenarios=[]
    for rate in sorted(set(a["rates_pct"])):
        v=won(D(ref)*ratio(rate)/step)*step
        c.require(v>=step and v<10**15,"BID","입찰률과 투찰 단위를 확인하세요.")
        r=trial(v)
        scenarios.append(dict(input_rate=rate/100,**r))
    best=trial(chosen)
    summary=dict(reference=ref,reference_name=a["reference_name"],basis=a["basis"],notice=a.get("notice_won"),
        step=step,goal=float(target),floor_pct=a.get("floor_pct"),ceiling_pct=a.get("ceiling_pct"),floor_won=floor,cap_won=cap,
        project_break=points[0]["bid_won"],our_break=points[1]["bid_won"],project_target=points[2]["bid_won"],
        our_target=points[3]["bid_won"],combined_min=chosen,feasible=best["permitted"],candidate=best if best["permitted"] else None,
        current=trial(base),member=o["member"],share=our/base,
        note="부가세 제외. 기준 내역 공구별 도급액 비중 고정. 지분 환산액을 원 단위 반올림. 원가·물가 보전·금융비용 고정. 입력 상하한 외 낙찰 조건은 별도 검토.")
    s.update(bid_input=a,bid_summary=summary,bid_scenarios=scenarios,bid_points=points)
    return summary

def report(s):
    return {k:s.get(k) for k in ("cash_summary","cash_months","bid_summary","bid_scenarios","bid_points")}

def sheets(s,sheet):
    if "cash_summary" in s:
        v=s["cash_summary"];o=s["finance_summary"]["ours"]
        sheet("자금 조건","시작월/공사 개월/유보율/반환 월번호/기초 가용액 원/차입 개월/당사 행번호/조정 공사비 원/물가 포함 원가 원/이자 원/수수료 원/최대 부족액 원/최종 잔액 원/대사 차액 원",
            [[v["start"],v["months"],v["hold"],v["release"],v["opening"],v["term"],o["member"]+6,v["receipts"],v["cost_won"],o["interest"],o["charge"],v["peak_won"],v["final_won"],0]],v["basis"]+"  /  당사 귀속분. 대사 차액 = 최종 잔액 − 기초 가용액 − 조정 이익")
        keys="month index progress spent lag progress_total spend_total earned held collect_index due paid returned receipts expense interest fee net balance ar gap"
        sheet("월별 현금흐름","예상월/월번호/공정률/지출률/회수 개월/누적 공정률/누적 지출률/기성액 원/유보액 원/회수 월번호/회수 예정 원/기성 회수 원/유보 반환 원/총입금 원/원가 지급 원/이자 원/수수료 원/순현금 원/월말 잔액 원/미회수 원/필요 자금 원",
              [[r[k] for k in keys.split()] for r in s["cash_months"]],v["note"])
    if "bid_summary" in s:
        v=s["bid_summary"];f=s["finance_summary"];p=f["project"];o=f["ours"]
        sheet("투찰 조건","기준명/기준금액 원/투찰 단위 원/목표수익률/적용 하한 원/적용 상한 원/당사 행번호/전체 기초 원/당사 기초 원/전체 총원가 원/당사 총원가 원/전체 보전 원/당사 보전 원/동시 충족 하한 원/범위 내 투찰액 원",
              [[v["reference_name"],v["reference"],v["step"],v["goal"],v["floor_won"],v["cap_won"],o["member"]+6,p["base_price"],o["base_price"],p["cost_won"],o["cost_won"],p["refund"],o["refund"],v["combined_min"],v["combined_min"] if v["feasible"] else None]],
              v["basis"]+"  /  입력 범위를 벗어나면 투찰액은 공란입니다. 금액은 부가세 제외입니다.")
        keys="bid_won rate our_price project_revenue project_profit project_margin our_revenue our_profit our_margin"
        heads="투찰금액 원/실효 입찰률/당사 도급분 원/전체 조정액 원/전체 이익 원/전체 수익률/당사 조정액 원/당사 이익 원/당사 수익률"
        sheet("투찰 역산","검토/구분/목표수익률/"+heads,
            [[r["kind"],r["subject"],r["goal"],*[r[k] for k in keys.split()]] for r in s["bid_points"]],
            "수익률 = 조정 이익 ÷ 보전 포함 조정 공사비. 해당 목표를 충족하는 최소 투찰 단위로 계산합니다.")
        sheet("입찰률 분석","시나리오 입찰률/"+heads+"/허용 범위",
            [[r["input_rate"],*[r[k] for k in keys.split()],"범위 내" if r["permitted"] else "범위 밖"] for r in s["bid_scenarios"]],v["note"])

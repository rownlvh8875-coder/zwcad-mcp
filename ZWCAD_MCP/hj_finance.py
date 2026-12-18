"""Lot-specific joint performance, price exposure and explicitly assumed financing."""
from decimal import Decimal as D
from hj_budget import won,money

def ratio(v):return D(str(v))/100

def calculate(c,s,a):
    c.require(s.get("budget_lots") and a["basis"].strip(),"BUDGET","공구별 손익과 지분·금융 가정을 먼저 확인하세요.")
    parties={r["name"]:r for r in a["members"]}
    units={r["lot"]:r for r in a["lots"]}
    c.require(len(parties)==len(a["members"])==len({n.casefold() for n in parties}) and a["ours"] in parties and
              all(n.strip()==n and n for n in parties),"MEMBER","구성사 이름과 당사 지정을 확인하세요.")
    c.require(set(units)=={r["lot"] for r in s["budget_lots"]} and len(units)==len(a["lots"]),"SHARES","공구별 지분 입력을 확인하세요.")
    lines=[];names=list(parties)
    for idx,group in enumerate(s["budget_lots"],7):
        z=units[group["lot"]];shares={v["name"]:ratio(v["pct"]) for v in z["shares"]}
        c.require(set(shares)==set(names) and len(shares)==len(z["shares"]) and sum(shares.values())==1,"SHARES","각 공구 구성사 지분 합계가 100%여야 합니다. 미참여는 0으로 표시하세요.")
        totals=[group["revenue_won"],group["cost_won"]]
        left=totals.copy();participants=[n for n in names if shares[n]>0]
        for i,name in enumerate(participants):
            m=parties[name];last=i==len(participants)-1
            p,b=left if last else [won(v*shares[name]) for v in totals]
            left=[left[0]-p,left[1]-b]
            c.require(p>0 and b>=0,"PRECISION","공구별 지분 배정액을 확인하세요.")
            change,exposed,recover=map(ratio,[z["inflation_pct"],z["exposed_pct"],z["recover_pct"]])
            leverage,annual,fee=map(ratio,[m["borrow_pct"],m["annual_pct"],m["fee_pct"]])
            rise=won(b*exposed*change);refund=won(rise*recover)
            debt=won((b+rise)*leverage)
            interest=won(debt*annual*D(str(m["months"]))/12)
            charge=won(debt*fee)
            c.require(p+refund>0,"REVENUE","조정 후 공사비가 0 이하입니다.")
            lines.append(dict(lot=group["lot"],name=name,share=float(shares[name]),base_price=p,base_cost=b,
               inflation=float(change),exposure=float(exposed),recovery=float(recover),borrow=float(leverage),annual=float(annual),
               months=m["months"],fee=float(fee),rise=rise,refund=refund,debt=debt,interest=interest,charge=charge,
               idx=idx,member=names.index(name)+1,last=last,**money(p+refund,b+rise+interest+charge)))
    def total(rows):
        v={k:sum(r[k] for r in rows) for k in ("base_price","base_cost","rise","refund","debt","interest","charge","revenue_won","cost_won")}
        v.update(money(v["revenue_won"],v["cost_won"]))
        v.update(financing=v["interest"]+v["charge"],baseline_profit=v["base_price"]-v["base_cost"])
        return v
    roster=[dict(name=n,member=i,**total([v for v in lines if v["name"]==n])) for i,n in enumerate(names,1)]
    all_in=total(lines);ours=roster[names.index(a["ours"])]
    c.require(ours["base_price"] and max(all_in["cost_won"],all_in["revenue_won"])<10**15,"SHARE","당사 지분과 금액 범위를 확인하세요.")
    summary=dict(basis=a["basis"],ours=ours,project=all_in,parties=len(parties),
                 note="공동이행 비례 배분. 누적 물가율과 계약 보전 비율은 입력 가정. 금융비용은 평균차입 잔액의 단리 이자와 일회 수수료. 부가세 제외.")
    s.update(finance_summary=summary,member_totals=roster,finance_lines=lines,finance_inputs=a)
    return summary

def sheets(s,sheet):
    if "finance_summary" not in s:return
    title=s["finance_summary"]["basis"]
    keys="lot name share base_price base_cost inflation exposure recovery borrow annual months fee rise refund debt interest charge revenue_won cost_won profit_won margin idx member last"
    sheet("지분 손익","공구/구성사/지분율/기초 공사비 원/기초 원가 원/누적 물가율/변동 대상률/보전율/평균 차입률/연이율/개월/수수료율/물가증감 원/공사비 조정 원/평균차입 원/이자 원/수수료 원/조정 공사비 원/총원가 원/예상이익 원/수익률/공구 행 번호/회사 번호/잔여액 배정",
          [[r[k] if k!="last" else ("예" if r[k] else "아니오") for k in keys.split()] for r in s["finance_lines"]],title+"  /  공구별 원 단위 반올림 차이는 마지막 참여사에 반영합니다.")
    fields="name base_price base_cost rise refund interest charge revenue_won cost_won profit_won margin member"
    sheet("구성사 손익","구성사/기초 공사비 원/기초 원가 원/물가증감 원/공사비 조정 원/이자 원/수수료 원/조정 공사비 원/총원가 원/예상이익 원/수익률/회사 번호",
          [[v[k] for k in fields.split()] for v in s["member_totals"]],title+"  /  당사 "+s["finance_summary"]["ours"]["name"]+"  /  조정 공사비 대비 이익률")

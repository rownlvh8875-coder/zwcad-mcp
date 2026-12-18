"""Explicit ex-VAT KRW estimates. A missing price is never treated as zero."""
from decimal import Decimal, ROUND_HALF_UP
from collections import defaultdict

def won(v):return int(v.quantize(Decimal("1"),rounding=ROUND_HALF_UP))
def amount(q,price):return won(q*Decimal(str(price)))
def money(price,cost):
    return dict(revenue_won=price,cost_won=cost,profit_won=price-cost,margin=(price-cost)/price if price else None)

def budget(c,s,a):
    c.require(s.get("lots") and s["lot_summary"]["scale"],"QUANTITIES","먼저 환산한 공구 물량을 확인하세요.")
    c.require(a["basis"].strip() and a["confirmed"] and a["ex_vat"],"BASIS","부가세 제외 및 단가 근거를 확인하세요.")
    issues=s["lot_summary"]["issues"]
    c.require(not any(issues.get(k) for k in ("UNMEASURED","CONFLICT","DUPLICATE_CANDIDATE")),"UNRESOLVED","규칙 충돌, 중복 후보 또는 측정 불가를 정리하세요.")
    partial=bool(any(issues.get(k) for k in ("OUTSIDE","SHARED")) or s["lot_summary"]["reference_issues"] or s["lot_summary"]["unused_rules"])
    c.require(not partial or a.get("accept_partial"),"PARTIAL","제외 사유와 미배정 잔량을 확인한 뒤 부분 집계 여부를 지정하세요.")
    units=[("quantity",v["lot"],v["item"],v["unit"],v["total"],j) for j,v in enumerate(s["lots"],7)]
    if a.get("include_structures"):
        c.require(s.get("rail") and not s["rail"]["unclassified_m"] and not s["rail"]["unassigned_lot_m"],"RAIL","전체 공구 및 구조물 측점을 확정하세요.")
        keys={(lot,item) for _,lot,item,_,_,_ in units}
        j=7
        for z in s["rail_lots"]:
            for u in z["structures"]:
                c.require((z["lot"],u["name"]) not in keys,"DOUBLE_COUNT","동일 공구·공종이 물량과 구조물에 중복됩니다.")
                units.append(("structure",z["lot"],u["name"],"m",u["length_m"],j));j+=1
        paths={v["path"] for v in s["rail_segments"]}
        c.require(not any(v["path"] in paths for v in s["lot_items"]),"DOUBLE_COUNT","중심선 물량과 구조물 연장을 중복 계상할 수 없습니다.")
    rates={}
    for u in a["rates"]:
        k=(u["source"],u["item"],u["unit"],u.get("lot"))
        c.require(k not in rates,"RATES","중복 단가를 확인하세요.")
        rates[k]=u
    overhead={v["lot"]:v for v in a["overheads"]}
    names=sorted({u[1] for u in units})
    c.require(len(overhead)==len(a["overheads"]) and set(overhead)==set(names),"OVERHEAD","모든 공구에 간접비율과 고정비를 한 번씩 명시하세요.")
    used=set();lines=[];roll=[];sums=defaultdict(lambda:[0,0])
    for source,lot,item,unit,q,index in units:
        k=(source,item,unit,lot)
        if k not in rates:k=k[:3]+(None,)
        c.require(k in rates,"RATES","공종·단위·공구에 맞는 도급단가와 실행단가가 필요합니다.")
        used.add(k);u=rates[k]
        qty=Decimal(str(q)).quantize(Decimal("0.000001"),rounding=ROUND_HALF_UP)
        c.require(0<qty<=Decimal('999999999'),'QUANTITY','소수점 6자리 수량을 확인하세요.')
        p=amount(qty,u["price_won"]);b=amount(qty,u["direct_won"])
        sums[lot][0]+=p;sums[lot][1]+=b
        lines.append(dict(lot=lot,source=source,item=item,unit=unit,quantity=float(qty),row=index,group=names.index(lot)+1,
                          price_won=u["price_won"],unit_cost_won=u["direct_won"],revenue_won=p,direct_won=b))
    c.require(len(used)==len(rates),"RATES","미사용 단가가 있습니다. 공종명과 단위를 확인하세요.")
    for i,lot in enumerate(names,1):
        p,b=sums[lot];o=overhead[lot]
        rate=Decimal(str(o["indirect_pct"]))/100
        indirect=won(Decimal(b)*rate);fixed=int(o["fixed_won"])
        c.require(p>0,"REVENUE","공구별 공사비가 0이면 수익률을 계산할 수 없습니다.")
        roll.append(dict(lot=lot,group=i,direct_won=b,indirect_rate=float(rate),indirect_won=indirect,fixed_won=fixed,**money(p,b+indirect+fixed)))
    total={k:sum(x[k] for x in roll) for k in ("revenue_won","direct_won","indirect_won","fixed_won","cost_won")}
    c.require(max(total.values())<10**15,"SIZE","Excel 정밀도 범위 초과. 공구를 나눠 검토하세요.")
    total.update(money(total["revenue_won"],total["cost_won"]))
    stress=[]
    for pct in sorted(set([0,*a.get("cost_changes_pct",[])])):
        cost=won(Decimal(total["cost_won"])*(100+Decimal(str(pct)))/100)
        c.require(cost<10**15,"SIZE","변동 원가 범위 초과")
        stress.append(dict(change=pct/100,**money(total["revenue_won"],cost)))
    summary=dict(**total,basis=a["basis"],scenario=a["scenario"],partial=partial,structures=a.get("include_structures",False),
                 unmapped=issues.get("UNMAPPED",0),line_count=len(lines),lots=len(roll),currency="KRW",
                 note="부가세 제외. 입력 범위 공사비에서 직접비·직접비 비례 간접비·고정비를 차감. 예상수익률 분모는 공사비. 수량 6자리, 금액 행별 원 반올림.")
    s.update(budget=summary,budget_lines=lines,budget_lots=roll,scenarios=stress)
    return summary

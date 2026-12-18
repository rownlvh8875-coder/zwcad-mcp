"""Assign each measured leaf to at most one confirmed work lot and quantity."""
import math
from collections import defaultdict,Counter
import hj_quantity as q
import hj_references as refs

def code(r):return r.get("path",r["handle"])
def leaves(s):
    for r in s["rows"]:
        if r["kind"] not in refs.INSERT:yield r
    yield from s.get("internals",())

def matches(r,rule):
    props=dict(source=r.get("source","model"),layer=r["layer"],root_layer=r.get("root_layer",r["layer"]),
               block=r.get("block",""),kind=r["kind"],root_handle=r.get("root_handle",r["handle"]))
    for key,v in props.items():
        if key in rule and v.casefold()!=rule[key].casefold():return False
    return "layer_prefix" not in rule or r["layer"].casefold().startswith(rule["layer_prefix"].casefold())

def calculate(c,s,a):
    rules=a["rules"]
    c.require(all(set(r)&{"layer","root_layer","layer_prefix","block","root_handle"} for r in rules),
              "RULE","각 규칙에 레이어, 블록 또는 최상위 핸들 중 하나가 필요합니다.")
    c.require(all(r[k].strip()==r[k] and r[k] for r in rules for k in ("lot","item")),"RULE","공구와 공종명을 확인하세요.")
    scale=s["options"].get("conversion",{}).get("metres_per_unit")
    items=[];issues=[];assigned=defaultdict(list);seen={};hits=Counter()
    def issue(r,reason,other=""):
        issues.append(dict(path=code(r),layer=r["layer"],issue=reason,other=other))
    for r in leaves(s):
        candidates=[i for i,rule in enumerate(rules,1) if matches(r,rule)]
        if not candidates:
            issue(r,"UNMAPPED");continue
        if len(candidates)!=1:
            issue(r,"CONFLICT",",".join(map(str,candidates)));continue
        i=candidates[0];rule=rules[i-1];measure=rule["measure"]
        value=1 if measure=="count" else r.get(measure)
        if value is None or not math.isfinite(value):
            issue(r,"UNMEASURED");continue
        h=q.fingerprint(r)
        if h is not None:
            key=(h,measure)
            if key in seen:issue(r,"DUPLICATE_CANDIDATE",seen[key])
            else:seen[key]=code(r)
        hits[i]+=1
        factor=(scale**(2 if measure=="area" else 1) if scale else 1.) if measure!="count" else 1.
        unit={"count":"개","length":"m" if scale else "원단위","area":"㎡" if scale else "원단위²"}[measure]
        row=dict(lot=rule["lot"],item=rule["item"],measure=measure,unit=unit,raw=value,value=value*factor,
                 source=r.get("source","model"),layer=r["layer"],root_layer=r.get("root_layer",r["layer"]),
                 path=code(r),rule=i)
        items.append(row)
        assigned[(row["lot"],row["item"],measure,unit)].append(row)
    result=[]
    for (lot,item,measure,unit),rows in sorted(assigned.items()):
        result.append(dict(lot=lot,item=item,measure=measure,unit=unit,count=len(rows),
                           total=math.fsum(r["value"] for r in rows),sources=dict(Counter(r["source"] for r in rows))))
    unmatched=[i for i in range(1,len(rules)+1) if not hits[i]]
    counts=dict(Counter(r["issue"] for r in issues))
    summary=dict(lot_count=len({r["lot"] for r in result}),groups=len(result),assigned=len(items),
                 issues=counts,unused_rules=unmatched,reference_issues=len(s.get("reference_issues",[])),
                 references=s["options"].get("references","none"),scale=scale,
                 note="지정 규칙에 유일하게 맞는 객체만 포함. 중복 후보는 표시 후 포함. 미배정·충돌·측정 불가 제외. 선형 분석과 중복 합산 금지.")
    s.update(lots=result,lot_items=items,lot_issues=issues,lot_summary=summary,lot_rules=rules)
    return summary

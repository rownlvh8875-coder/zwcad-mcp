"""Allocate quantities in model XY without changing CAD entities or summing the same border twice."""
import math
from collections import defaultdict,Counter
import hj_lots as lots
import hj_quantity as q

def polygon(r):
    from shapely.geometry import Polygon
    if (r["kind"] not in q.PL or not r["closed"] or tuple(r["normal"] or ())!=(0,0,1)
        or r.get("coordinates_truncated") or not r.get("bulges") or any(r["bulges"])):raise ValueError
    a=r["coordinates"]
    if len(a)%2 or len(r["bulges"])!=len(a)//2:raise ValueError
    p=Polygon(zip(a[::2],a[1::2]))
    if not p.is_valid or p.area<=0 or not math.isclose(p.area,r["area"],rel_tol=1e-7):raise ValueError
    return p

def arc_parts(center,point,turn,zones):
    # Intersect each polygon edge with the supporting circle, then classify angular intervals.
    from shapely.geometry import Point
    x,y=center[:2];rad=math.dist((x,y),point[:2])
    if rad<=0 or not 0<abs(turn)<=math.tau:raise ValueError
    start=math.atan2(point[1]-y,point[0]-x)
    cuts={0.,abs(turn)}
    for _,poly in zones:
        ring=list(poly.exterior.coords)
        for (ax,ay),(bx,by) in zip(ring,ring[1:]):
            ax-=x;ay-=y;dx=bx-x-ax;dy=by-y-ay
            d=math.hypot(dx,dy)
            if not d:continue
            dx/=d;dy/=d
            mid=-(ax*dx+ay*dy);disc=rad*rad-(ax*dy-ay*dx)**2
            if disc<0:continue
            for h in (mid-math.sqrt(disc),mid+math.sqrt(disc)):
                if -1e-9<=h<=d+1e-9:
                    a=math.atan2(ay+h*dy,ax+h*dx)
                    k=((a-start) if turn>0 else (start-a))%math.tau
                    if 0<k<abs(turn):cuts.add(k)
    cuts=sorted(cuts)
    for a,b in zip(cuts,cuts[1:]):
        t=start+math.copysign((a+b)/2,turn)
        p=Point(x+rad*math.cos(t),y+rad*math.sin(t))
        yield [n for n,z in zones if z.covers(p)],(b-a)*rad

def disk_area(center,radius,p):
    # Integrate oriented triangles inside the disk and sectors outside the disk.
    x,y=center[:2];ring=list(p.exterior.coords);parts=[]
    for (ax,ay),(bx,by) in zip(ring,ring[1:]):
        ax-=x;ay-=y;dx=bx-x-ax;dy=by-y-ay;d=math.hypot(dx,dy)
        if not d:continue
        dx/=d;dy/=d
        u=-(ax*dx+ay*dy);disc=radius**2-(ax*dy-ay*dx)**2
        t=[0.,d]
        if disc>0:
            t.extend(z for z in (u-math.sqrt(disc),u+math.sqrt(disc)) if 0<z<d)
            t.sort()
        for l,h in zip(t,t[1:]):
            a,b=ax+l*dx,ay+l*dy;f,g=ax+h*dx,ay+h*dy
            cross=a*g-b*f
            inside=math.hypot((a+f)/2,(b+g)/2)<radius
            parts.append(cross if inside else radius**2*math.atan2(cross,a*f+b*g))
    amt=abs(math.fsum(parts))/2
    return 0. if amt<1e-14*radius**2 else amt

def portions(r,measure,zones,shared):
    from shapely.geometry import LineString
    if measure=="area":
        if r["kind"]=="circle":
            if tuple(r.get("normal") or ())!=(0,0,1) or not math.isclose(math.pi*r["Radius"]**2,r["area"],rel_tol=1e-8):raise ValueError
            for n,z in zones:yield [n],disk_area(r["Center"],r["Radius"],z)
            return
        p=polygon(r)
        for n,z in zones:yield [n],p.intersection(z).area
        return
    k=r["kind"]
    if k!="line" and tuple(r.get("normal") or ())!=(0,0,1):raise ValueError
    if k=="circle":
        x,y=r["Center"][:2]
        if not math.isclose(math.tau*r["Radius"],r["length"],rel_tol=1e-8):raise ValueError
        yield from arc_parts((x,y),(x+r["Radius"],y),math.tau,zones)
        return
    for v in q.stations(r)["segments"]:
        a,b=v["start"],v["end"]
        if k=="line" and a[2]!=b[2]:raise ValueError
        if v["angle_rad"]:
            if not math.isclose(v["length"],abs(v["angle_rad"])*math.dist(a[:2],v["center"][:2]),rel_tol=1e-8):raise ValueError
            yield from arc_parts(v["center"],a,v["angle_rad"],zones)
        else:
            if k=="arc":raise ValueError
            seg=LineString([a[:2],b[:2]])
            if not math.isclose(seg.length,v["length"],rel_tol=1e-8):raise ValueError
            if not shared.is_empty:
                yield [None,None],seg.intersection(shared).length
                seg=seg.difference(shared)
            for n,z in zones:yield [n],seg.intersection(z).length

def split(c,s,a):
    from shapely.ops import unary_union
    from shapely.errors import GEOSException
    scale=s["options"].get("conversion",{}).get("metres_per_unit")
    c.require(scale,"SCALE","도면 단위를 확인하고 환산을 지정하세요.")
    index={lots.code(r).upper():r for r in lots.leaves(s)}
    zones=[];borders=[];reserved=set();verts=0
    for z in a["zones"]:
        key=z["path"].upper();n=z["lot"]
        c.require(n.strip() and n==n.strip() and n.casefold() not in [m.casefold() for m,_ in zones] and key in index,
                  "ZONE","공구명 중복 또는 경계 경로를 확인하세요.")
        try:p=polygon(index[key])
        except (GEOSException,ValueError,TypeError,IndexError,KeyError):raise c.Issue("BOUNDARY","공구 경계는 유효한 직선 폐합 경량 폴리선이어야 합니다.")
        verts+=len(p.exterior.coords)
        c.require(verts<=20000,"SIZE","공구 경계 꼭짓점 합계 한도 초과")
        for _,other in zones:
            cut=p.intersection(other)
            c.require(cut.area==0,"OVERLAP","공구 경계의 내부가 겹칩니다. 중복 부분을 정리하세요.")
            if cut.length:borders.append(cut)
        reserved.add(key);zones.append((n,p))
    shared=unary_union(borders)
    rules=a["rules"]
    c.require(all(set(r)&{"layer","layer_prefix","block","root_layer","root_handle"} and r["item"].strip()==r["item"] and r["item"] for r in rules),
              "RULE","각 공종에 레이어·블록·최상위 핸들 조건 중 하나 이상을 지정하세요.")
    issues=[];items=[];checks=[];hits=Counter();seen={};work=0
    grouped=defaultdict(list)
    def issue(why,other=""):issues.append(dict(path=path,layer=r["layer"],issue=why,other=other))
    for path,r in index.items():
        if path in reserved:continue
        matches=[i for i,u in enumerate(rules,1) if lots.matches(r,u)]
        if not matches:issue("UNMAPPED");continue
        if len(matches)!=1:issue("CONFLICT",",".join(map(str,matches)));continue
        i=matches[0];rule=rules[i-1];measure=rule["measure"];item=rule["item"]
        unit="m" if measure=="length" else "㎡";factor=scale if unit=="m" else scale*scale
        work+=len(zones)*max(1,len(r.get("bulges") or []))
        if r["kind"] in ("circle","arc") or any(r.get("bulges") or []):work+=verts*max(1,sum(bool(b) for b in r.get("bulges") or []))
        c.require(work<=2000000,"SIZE","공구 분할 연산 한도 초과. 선택 범위를 좁히세요.")
        alloc=defaultdict(float);border=0.
        try:
            total=r[measure]*factor
            if total<=0 or not math.isfinite(total):raise ValueError
            for owners,v in portions(r,measure,zones,shared):
                if not math.isfinite(v):raise ValueError
                if len(owners)>1:border+=v*factor
                elif owners and v>0:alloc[owners[0]]+=v*factor
        except (ValueError,TypeError,IndexError,KeyError,GEOSException,ArithmeticError):
            issue("UNMEASURED");continue
        used=math.fsum(alloc.values());rest=total-used-border;eps=max(1e-10,total*1e-9)
        c.require(rest>=-eps,"BALANCE","공구 배정 합계가 원수량을 초과합니다.")
        if abs(rest)<=eps:rest=0.
        if rest:issue("OUTSIDE",f"{rest:.9g} {unit}")
        if border>eps:issue("SHARED",f"{border:.9g} {unit}")
        checks.append(dict(path=path,item=item,unit=unit,original=total,assigned=used,outside=rest,border=border,
                           error=total-used-rest-border,parts=len(alloc)))
        if not alloc:continue
        h=q.fingerprint(r)
        if h is not None:
            if (h,measure) in seen:issue("DUPLICATE_CANDIDATE",seen[h,measure])
            seen[h,measure]=path
        hits[i]+=1
        for lot,value in alloc.items():
            row=dict(lot=lot,item=item,measure=measure,unit=unit,raw=value/factor,value=value,source=r.get("source","model"),
                     layer=r["layer"],root_layer=r.get("root_layer",r["layer"]),path=path,rule=i)
            items.append(row);grouped[lot,item,measure,unit].append(row)
        c.require(len(items)<=100000,"SIZE","분할 행 수 한도 초과")
    result=[dict(lot=k,item=t,measure=m,unit=u,count=len(rows),total=math.fsum(w["value"] for w in rows),
                 sources=dict(Counter(w["source"] for w in rows))) for (k,t,m,u),rows in sorted(grouped.items())]
    summary=dict(lot_count=len({r["lot"] for r in result}),groups=len(result),assigned=len(items),objects=sum(bool(x["parts"]) for x in checks),
                 split_objects=sum(x["parts"]>1 for x in checks),issues=dict(Counter(w["issue"] for w in issues)),
                 unused_rules=[j for j in range(1,len(rules)+1) if not hits[j]],reference_issues=len(s.get("reference_issues",[])),
                 references=s["options"].get("references","none"),scale=scale,
                 note="WCS XY 투영 경계. 공유 경계 일치 선분과 공구 밖 잔량 제외. 중복 후보는 포함. 배정 행은 객체·공구별 1행.")
    s.update(lots=result,lot_items=items,lot_issues=issues,lot_summary=summary,lot_rules=rules,split_checks=checks,zones=a["zones"])
    return summary

"""Planar polygon takeoff and measured stations. Calculations only use an explicit survey."""
import math
from bisect import bisect_right
import hj_quantity as q

def boundary(c,r):
    try:
        from shapely.geometry import Polygon
    except ImportError:
        raise c.Issue("DEPENDENCY","순면적과 다각형 해치에는 로컬 Shapely가 필요합니다.")
    xy=r.get("coordinates") or []
    n=len(xy)//2
    c.require(r["kind"] in q.PL and r.get("closed") and 3<=n and n*2==len(xy)
              and not r.get("coordinates_truncated") and tuple(r.get("normal") or ())==(0,0,1)
              and r.get("elevation") is not None and r.get("bulges")==[0]*n,
              "BOUNDARY","WCS +Z 방향의 직선 폐합 경량 폴리선만 가능합니다.")
    pts=list(zip(xy[::2],xy[1::2]))
    c.require(len(set(pts))==n,"BOUNDARY","중복 꼭짓점이 있습니다.")
    poly=Polygon(pts)
    c.require(poly.is_valid and poly.area>0 and r.get("area",0)>0 and
              math.isclose(poly.area,r["area"],rel_tol=1e-8),
              "BOUNDARY","교차·퇴화 또는 CAD 면적 불일치로 중단했습니다.")
    return poly

def selected(c,s,handles):
    lookup={r["handle"].upper():r for r in s["rows"]}
    keys=[h.upper() for h in handles]
    c.require(len(set(keys))==len(keys) and all(k in lookup for k in keys),
              "HANDLES","중복 핸들 또는 분석에 없는 객체입니다.")
    return [lookup[k] for k in keys]

def remember(c,s,key,name,value):
    reg=s.setdefault(key,{})
    c.require(name not in reg,"NAME","같은 분석에 이미 사용한 계산명입니다. 다른 이름을 사용하세요.")
    c.require(len(reg)<20,"SIZE","분석당 각 계산은 20건까지 가능합니다.")
    reg[name]=value

def net(c,s,a):
    inc=a["include"]; exc=a.get("exclude",[])
    rows=selected(c,s,inc+exc)
    c.require(len({r.get("elevation") for r in rows})==1,"ELEVATION","서로 다른 고도의 경계를 합칠 수 없습니다.")
    c.require(sum(len(r.get("coordinates",[])) for r in rows)<=40000,"SIZE","경계 꼭짓점은 총 2만 개까지 가능합니다.")
    polys=[boundary(c,r) for r in rows]
    from shapely import union_all
    from shapely.errors import GEOSException
    try:
        positive=union_all(polys[:len(inc)])
        holes=union_all(polys[len(inc):])
        gross=math.fsum(p.area for p in polys[:len(inc)])
        overlap=gross-positive.area
        deducted=positive.intersection(holes).area
        outside=holes.difference(positive).area
        remainder=positive.difference(holes)
        area=remainder.area
        c.require(remainder.is_valid and math.isclose(area+deducted,positive.area,rel_tol=1e-9)
                  and math.isclose(outside+deducted,holes.area,rel_tol=1e-9)
                  and overlap>=-1e-10*gross,"TOPOLOGY","면적 수지 검산에 실패했습니다.")
    except GEOSException:
        raise c.Issue("TOPOLOGY","겹침 계산이 불안정합니다. 경계 좌표를 확인하세요.")
    result=dict(name=a["name"],include=inc,exclude=exc,gross=gross,overlap=max(0.,overlap),
                union=positive.area,deduction=deducted,outside=outside,net=area,
                elevation=rows[0]["elevation"],as_of=s["time"],unit=s["unit"],
                note="지정 경계 합집합에서 공제 합집합과 겹치는 부분만 한 번 차감. outside는 제외되지 않은 바깥 면적. 원단위².")
    scale=s["options"].get("conversion")
    if scale:
        result.update(conversion=scale,net_sqm=area*scale["metres_per_unit"]**2)
        if "sqm_per_pyeong" in scale:result["net_pyeong"]=result["net_sqm"]/scale["sqm_per_pyeong"]
    remember(c,s,"areas",a["name"],result)
    return result

def compare_areas(c,old,new,pairs):
    result=[]
    for key in ("before_name","after_name"):
        c.require(len({p[key] for p in pairs})==len(pairs),"PAIRS","각 비교 구역은 한 번만 지정하세요.")
    for pair in pairs:
        u=old.get("areas",{}).get(pair["before_name"])
        v=new.get("areas",{}).get(pair["after_name"])
        c.require(u and v,"NAME","순면적 비교 대상의 전후 계산명을 확인하세요.")
        c.require(u["elevation"]==v["elevation"] and u.get("conversion")==v.get("conversion"),
                  "BASIS","비교 경계의 고도나 환산 기준이 다릅니다.")
        d=dict(**pair,before_net=u["net"],after_net=v["net"],net_delta=v["net"]-u["net"],
               union_delta=v["union"]-u["union"],deduction_delta=v["deduction"]-u["deduction"])
        for k in ("net_sqm","net_pyeong"):
            if k in v:
                d["before_"+k]=u[k];d["after_"+k]=v[k];d[k+"_delta"]=v[k]-u[k]
        result.append(d)
    return result

def station_rows(r,origin,interval,reverse=False,lateral=0):
    # No sampling of arcs. At an interior vertex use the outgoing tangent.
    k=r["kind"]
    if k in q.PL+("arc",) and tuple(r.get("normal") or ())!=(0,0,1):raise ValueError
    if k in q.PL and r.get("elevation") is None:raise ValueError
    data=q.stations(r)
    length=data["length"]
    if k=="line" and not math.isclose(length,math.dist(r["StartPoint"],r["EndPoint"]),rel_tol=1e-8):raise ValueError
    if length<=0 or length/interval>9999:raise ValueError
    parts=data["segments"]
    if reverse:parts.reverse()
    ends=[];pos=0.
    for part in parts:
        if part["length"]<=0:raise ValueError
        pos+=part["length"];ends.append(pos)
        if k=="arc" and not part["angle_rad"]:raise ValueError
    distances=[0.]
    for i in range(1,math.ceil(length/interval)):
        d=i*interval
        if d<length and not math.isclose(d,length,rel_tol=1e-12):distances.append(d)
    distances.append(length)
    out=[]
    for d in distances:
        j=min(len(parts)-1,bisect_right(ends,d))
        seg=parts[j]
        p,t=seg["start"],seg["end"]
        a=seg["angle_rad"]
        if reverse:p,t=t,p;a=-a
        frac=min(1.,max(0.,(d-(ends[j-1] if j else 0.))/seg["length"]))
        if a:
            cx,cy=seg["center"][:2]
            theta=math.atan2(p[1]-cy,p[0]-cx)+frac*a
            radius=math.hypot(p[0]-cx,p[1]-cy)
            if not radius or not math.isclose(radius*abs(a),seg["length"],rel_tol=1e-8):raise ValueError
            if k=="arc":
                finish=math.atan2(p[1]-cy,p[0]-cx)+a
                if math.dist((cx+radius*math.cos(finish),cy+radius*math.sin(finish)),t[:2])>max(1e-7,radius*1e-8):raise ValueError
            x,y=cx+radius*math.cos(theta),cy+radius*math.sin(theta)
            direction=theta+math.copysign(math.pi/2,a)
        else:
            dx,dy=t[0]-p[0],t[1]-p[1]
            if not math.hypot(dx,dy):raise ValueError
            x,y=p[0]+frac*dx,p[1]+frac*dy
            direction=math.atan2(dy,dx)
        if d==0:x,y=p[:2]
        if d==length:x,y=t[:2]
        z=r["elevation"] if k in q.PL else p[2]+frac*(t[2]-p[2])
        out.append(dict(station=origin+d,distance=d,segment=seg["index"],shape=seg["shape"],
                        x=x,y=y,z=z,heading_deg=math.degrees(direction)%360,
                        offset_x=x-lateral*math.sin(direction),offset_y=y+lateral*math.cos(direction)))
    if any(v["station"]<=u["station"] for u,v in zip(out,out[1:])):raise ValueError
    return out

def chainage(c,s,a,page):
    name=a["name"]
    if "handle" in a:
        c.require("interval" in a and "offset" not in a,"PARAMS","최초 계산 시 간격을 지정하고 offset은 생략하세요.")
        row=selected(c,s,[a["handle"]])[0]
        opts={k:a.get(k,v) for k,v in dict(origin=0,reverse=False,lateral=0,interval=None).items()}
        try:points=station_rows(row,**opts)
        except (ValueError,TypeError,KeyError,IndexError,OverflowError):
            raise c.Issue("GEOMETRY","평면 경량 폴리선·호 또는 비수직 선과 유효한 간격이 필요합니다. 최대 1만 측점.")
        c.require(sum(len(t["points"]) for t in s.get("profiles",{}).values())+len(points)<=20000,
                  "SIZE","분석당 총 2만 측점까지 가능합니다.")
        remember(c,s,"profiles",name,dict(name=name,handle=row["handle"],points=points,**opts))
    else:
        c.require(set(a)<={"drawing_id","snapshot","name","offset","limit"},"PARAMS","후속 조회는 이름과 페이지 범위만 지정하세요.")
    entry=s.get("profiles",{}).get(name)
    c.require(entry,"NAME","해당 이름의 측점표가 없습니다.")
    return dict(**{k:v for k,v in entry.items() if k!="points"},as_of=s["time"],unit=s["unit"],
                **page(entry["points"],a),note="WCS 원단위. 양수 이격은 진행 방향 왼쪽. 접선각은 +X 기준 반시계 도, 꺾임점은 나가는 방향. 종점 포함. 공식 측점 보정 없음.")


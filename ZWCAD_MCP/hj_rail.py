"""Ordered horizontal alignment. Distances in metres, WCS coordinates in drawing units."""
import math
from bisect import bisect_right
from collections import defaultdict
import hj_quantity as q
import hj_lots as lots

EPS=1e-7
def angle(a):return (a+180)%360-180

def position(seg,station,scale):
    p,t=seg["p"],seg["q"]
    f=min(1.,max(0.,(station-seg["from_m"])/seg["length_m"]))
    if seg["angle_rad"]:
        x,y=seg["center"]
        theta=math.atan2(p[1]-y,p[0]-x)+seg["angle_rad"]*f
        radius=seg["radius_m"]/scale
        xy=[x+radius*math.cos(theta),y+radius*math.sin(theta)]
    else:xy=[p[i]+(t[i]-p[i])*f for i in (0,1)]
    if f<1e-14:xy=p
    if 1-f<1e-14:xy=t
    return xy,(seg["start_deg"]+math.degrees(seg["angle_rad"])*f)%360

def parse(c,r,scale,reverse):
    k=r["kind"]
    c.require(k in ("line","arc",*q.PL) and not r.get("closed"),"RAIL_TYPE","열린 경량 폴리선, LINE 또는 ARC를 지정하세요.")
    if k!="line":c.require(tuple(r.get("normal") or ())==(0,0,1),"RAIL_PLANE","수평 +Z 선형만 지원합니다.")
    raw=q.stations(r)["segments"]
    c.require(raw,"GEOMETRY","빈 중심선입니다.")
    out=[]
    for v in reversed(raw) if reverse else raw:
        p,t=v["start"],v["end"]; turn=v["angle_rad"]
        if reverse:p,t=t,p;turn=-turn
        L=v["length"]*scale
        if k in q.PL:z=r["elevation"]
        else:
            c.require(abs(p[2]-t[2])*scale<EPS,"RAIL_PLANE","경사 선형은 평면 투영 기준을 먼저 확인하세요.")
            z=p[2]
        c.require(z is not None and L>EPS and math.isfinite(L),"GEOMETRY","고도 또는 연장을 확인하세요.")
        if k=="arc" and not turn:raise ValueError
        p=list(p[:2]);t=list(t[:2])
        if turn:
            center=list(v["center"][:2])
            rad=math.dist(p,center)*scale
            theta=math.atan2(p[1]-center[1],p[0]-center[0])
            reconstructed=[center[0]+rad/scale*math.cos(theta+turn),center[1]+rad/scale*math.sin(theta+turn)]
            if not (math.isclose(abs(turn)*rad,L,rel_tol=1e-8) and math.dist(reconstructed,t)*scale<=max(EPS,L*1e-9)):
                raise ValueError
            heading=theta+math.copysign(math.pi/2,turn)
        else:
            center=None;rad=None;heading=math.atan2(t[1]-p[1],t[0]-p[0])
            if not math.isclose(math.dist(t,p)*scale,L,rel_tol=1e-8,abs_tol=1e-8):raise ValueError
        out.append(dict(path=lots.code(r),original_index=v["index"],reverse=reverse,p=p,q=t,z=z,
                        shape="arc" if turn else "line",turn="좌곡선" if turn>0 else "우곡선" if turn<0 else "직선",
                        angle_rad=turn,center=center,radius_m=rad,length_m=L,
                        start_deg=math.degrees(heading)%360,end_deg=math.degrees(heading+turn)%360))
    return out

def sections(c,values,origin,end):
    out=[];previous=origin
    for row in sorted(values,key=lambda v:v["from_m"]):
        a=row["from_m"];b=row.get("to_m",end)
        c.require(row["name"].strip() and a>=origin-EPS and b<=end+EPS and b-a>EPS and a>=previous-EPS,
                  "INTERVAL","공구·구조물의 중첩, 역전 또는 노선 범위 이탈을 확인하세요.")
        if abs(a-previous)<EPS:a=previous
        if abs(b-end)<EPS:b=end
        out.append((a,b,row["name"]));previous=b
    return out

def label(intervals,d):
    return next((n for a,b,n in intervals if a<=d<b),None)

def analyze(c,s,a):
    scale=s["options"].get("conversion",{}).get("metres_per_unit")
    c.require(scale,"SCALE","실제 축척을 확인한 후 conversion과 함께 survey를 실행하세요.")
    origin=a.get("origin_m",0.);pos=origin;tol=a.get("tolerance_m",1e-6)
    index={lots.code(r).upper():r for r in lots.leaves(s)}
    segments=[];seen=set();geoms=set();gaps=[];kinks=[]
    for part in a["parts"]:
        key=part["path"].upper()
        c.require(key in index and key not in seen,"ROUTE_ID","중심선 핸들 또는 참조 경로가 없거나 중복됐습니다.")
        r=index[key];seen.add(key)
        h=q.fingerprint(r)
        c.require(h is not None and h not in geoms,"ROUTE_DUPLICATE","동일 형상 중복 또는 형상 확인 불가")
        geoms.add(h)
        try:
            batch=parse(c,r,scale,part.get("reverse",False))
            if segments and "reverse" not in part:
                last=segments[-1]["q"]
                start_ok=math.dist(last,batch[0]["p"])*scale<=tol
                end_ok=math.dist(last,batch[-1]["q"])*scale<=tol
                c.require(not (start_ok and end_ok),"DIRECTION","양 끝이 모두 허용오차 안에 있습니다. 방향을 지정하세요.")
                if end_ok:batch=parse(c,r,scale,True)
        except (KeyError,TypeError,IndexError,ValueError,OverflowError):
            raise c.Issue("GEOMETRY","CAD 길이·원호·좌표를 검산할 수 없습니다.")
        c.require(len(segments)+len(batch)<=10000,"SIZE","노선 세부 구간은 1만 개까지입니다.")
        for v in batch:
            gap=0.;change=0.
            if segments:
                prev=segments[-1];gap=math.dist(prev["q"],v["p"])*scale
                c.require(gap<=tol and abs(v["z"]-segments[0]["z"])*scale<=EPS,"DISCONNECTED","연결 순서, 방향, 고도 또는 끝점 간격을 확인하세요. 빈 구간을 보간하지 않습니다.")
                change=angle(v["start_deg"]-prev["end_deg"])
                if gap>EPS:gaps.append(pos)
                if abs(change)>1e-5:kinks.append(pos)
            v.update(index=len(segments)+1,from_m=pos,to_m=pos+v["length_m"],gap_m=gap,heading_change_deg=change)
            pos=v["to_m"];segments.append(v)
    end=pos;length=end-origin
    packages=sections(c,a.get("lots",[]),origin,end)
    structures=sections(c,a.get("structures",[]),origin,end)
    cuts=sorted({origin,end,*[v["to_m"] for v in segments],*[x for lo,hi,_ in packages+structures for x in (lo,hi)]})
    ends=[r["to_m"] for r in segments]
    def at(d):return segments[min(len(segments)-1,bisect_right(ends,d))]
    spans=[];group=defaultdict(list)
    for start,stop in zip(cuts,cuts[1:]):
        if stop<=start:continue
        mid=(start+stop)/2;seg=at(mid)
        lot=label(packages,mid);structure=label(structures,mid)
        row=dict(lot=lot,structure=structure,from_m=start,to_m=stop,length_m=stop-start,
                 segment=seg["index"],turn=seg["turn"],radius_m=seg["radius_m"])
        spans.append(row);group[lot].append(row)
    rollup=[]
    for lot,rows in group.items():
        sub=defaultdict(list)
        for v in rows:sub[v["structure"]].append(v["length_m"])
        rollup.append(dict(lot=lot,length_m=math.fsum(v["length_m"] for v in rows),
                    straight_m=math.fsum(v["length_m"] for v in rows if v["radius_m"] is None),
                    curve_m=math.fsum(v["length_m"] for v in rows if v["radius_m"] is not None),
                    structures=[dict(name=n,length_m=math.fsum(z)) for n,z in sub.items()]))
    c.require(math.isclose(math.fsum(g["length_m"] for g in rollup),length,abs_tol=EPS),"BALANCE","공구 연장 검산 실패")
    step=a.get("interval_m",20.)
    c.require(length/step<=19999,"SIZE","측점 2만 개를 초과합니다. 간격을 늘리세요.")
    distances=[origin+i*step for i in range(math.ceil(length/step)) if origin+i*step<end-EPS]+[end]
    stations=[]
    for d in distances:
        seg=at(d);xy,heading=position(seg,d,scale)
        check=d if d<end else math.nextafter(d,-math.inf)
        stations.append(dict(station_m=d,x=xy[0],y=xy[1],z=seg["z"],heading_deg=heading,lot=label(packages,check),
                             structure=label(structures,check),segment=seg["index"]))
    curved=[v for v in segments if v["radius_m"] is not None]
    result=dict(name=a["name"],origin_m=origin,end_m=end,length_m=length,interval_m=step,stations=len(stations),
                straight_m=math.fsum(v["length_m"] for v in segments if v["shape"]=="line"),
                curve_m=math.fsum(v["length_m"] for v in curved),curves=len(curved),
                min_radius_m=min((v["radius_m"] for v in curved),default=None),segments=len(segments),
                unassigned_lot_m=math.fsum(x["length_m"] for x in spans if x["lot"] is None),
                unclassified_m=math.fsum(x["length_m"] for x in spans if x["structure"] is None),
                kink_count=len(kinks),gap_count=len(gaps),tolerance_m=tol,
                note="지정한 순서의 평면 중심선. 연결 공차 내 잔차는 연장에 더하지 않음. 공구·구조물은 지정한 측점 구간만 사용. 종단·완화곡선·단절측점 보정 없음.")
    s.update(rail=result,rail_segments=segments,rail_lots=rollup,rail_spans=spans,rail_stations=stations)
    return result

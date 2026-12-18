"""Station-based symmetric parabolic vertical curves and signed linear-curvature transitions."""
from bisect import bisect_right
import math
EPS=1e-7

def profile(c,s,a):
    c.require("rail" in s,"RAIL","먼저 평면 중심선을 분석하세요.")
    r=s["rail"];start,end=r["origin_m"],r["end_m"]
    pv=[(v["station_m"],v["elevation_m"],v.get("curve_m",0)) for v in a["vertical"]]
    c.require(abs(pv[0][0]-start)<EPS and abs(pv[-1][0]-end)<EPS and not pv[0][2] and not pv[-1][2],
              "PROFILE_END","종단 시작·끝 측점은 본선과 일치하고 양 끝 곡선장은 0이어야 합니다.")
    pv[0]=(start,pv[0][1],0);pv[-1]=(end,pv[-1][1],0)
    slopes=[]
    for (x,z,l),(y,w,h) in zip(pv,pv[1:]):
        c.require(y-x>EPS and y-x+EPS>=(l+h)/2,"VERTICAL","종단 측점 역전 또는 종곡선 중첩을 확인하세요.")
        slopes.append((w-z)/(y-x))
    c.require(a["basis"].strip(),"BASIS","종단과 캔트 입력 근거를 표시하세요.")
    pieces=[];xs={start,end}
    def push(x,y,z,g,h,mode):
        if y-x<EPS:return
        L=y-x
        def primitive(t):return (t*math.hypot(1,t)+math.asinh(t))/2
        distance=L*math.hypot(1,g) if abs(h-g)<1e-10 else L*(primitive(h)-primitive(g))/(h-g)
        pieces.append(dict(from_m=x,to_m=y,length_m=L,start_z=z,end_z=z+L*(g+h)/2,grade_in=g*1000,grade_out=h*1000,
                           slope_length_m=distance,shape=mode))
        xs.update([x,y])
        if g*h<0:xs.add(x-L*g/(h-g))
    for i,g in enumerate(slopes):
        x,z,l=pv[i];y,w,h=pv[i+1]
        push(x+l/2,y-h/2,z+g*l/2,g,g,"직선")
        if h:push(y-h/2,y+h/2,w-g*h/2,g,slopes[i+1],"볼록" if g>slopes[i+1] else "오목" if g<slopes[i+1] else "직선")
    segs=s["rail_segments"]
    def base(seg):return (math.copysign(1,seg["angle_rad"])/seg["radius_m"]) if seg["radius_m"] else 0.
    # Compare each proposed transition with the original deflection at the same stations.
    ts=[]
    for v in a.get("transitions",[]):
        x,y=v["from_m"],v["to_m"];L=y-x
        k0,k1=[1/v[k] if v[k] else 0. for k in ("start_radius_m","end_radius_m")]
        c.require(start<=x<y<=end and L>=.001 and (not ts or x>=ts[-1]["to_m"]) and k0!=k1 and
                  max(abs(k0),abs(k1))<=1,"TRANSITION","완화구간 순서, 중첩, 부호와 반경을 확인하세요. 직선은 반경 0으로 입력합니다.")
        target=(k0+k1)*L/2
        original=math.fsum(max(0.,min(y,v["to_m"])-max(x,v["from_m"]))*base(v) for v in segs)
        ts.append(dict(from_m=x,to_m=y,length_m=L,start_radius_m=v["start_radius_m"],end_radius_m=v["end_radius_m"],
                       k0=k0,k1=k1,A_m=math.sqrt(L/abs(k1-k0)),turn_deg=math.degrees(target),delta_deg=math.degrees(target-original)))
    def series(rows,key="from_m"):
        breaks=[v[key] for v in rows]
        return lambda d:rows[max(0,bisect_right(breaks,d)-1)]
    seg_at=series(segs);vertical_at=series(pieces);transition_at=series(ts) if ts else None
    def curvature(d):
        t=transition_at(d) if ts else None
        if t and t["from_m"]<=d<t["to_m"]:
            return lambda x:t["k0"]+(t["k1"]-t["k0"])*(x-t["from_m"])/t["length_m"]
        k=base(seg_at(d))
        return lambda x:k
    cant=a["cant"];speed=a["speed_kmh"];coef=a["cant_factor"]
    for u,v in zip(cant,cant[1:]):c.require(v["station_m"]-u["station_m"]>EPS,"CANT","캔트 측점은 오름차순으로 입력하세요.")
    c.require(abs(cant[0]["station_m"]-start)<EPS and abs(cant[-1]["station_m"]-end)<EPS,"CANT","전 구간의 캔트 값을 확인하세요.")
    cant_at=series(cant[:-1],"station_m")
    gradients={u["station_m"]:(v["cant_mm"]-u["cant_mm"])/(v["station_m"]-u["station_m"]) for u,v in zip(cant,cant[1:])}
    xs.update(v["station_m"] for v in s["rail_stations"])
    xs.update(v["station_m"] for v in cant[1:-1])
    for v in s["rail_spans"]+ts:xs.update((v["from_m"],v["to_m"]))
    xs.update(x for x,z,l in pv)
    cuts=sorted(xs)
    c.require(len(cuts)<=30000,"SIZE","측점 간격을 늘리세요.")
    samples=[];jumps=0;max_rate=0.
    def sample(d,k,side,direction=None):
        v=vertical_at(d);t=d-v["from_m"];g=v["grade_in"]/1000;dg=(v["grade_out"]-v["grade_in"])/(1000*v["length_m"])
        z=v["start_z"]+g*t+dg*t*t/2
        u=cant_at(d);mm=u["cant_mm"]+(d-u["station_m"])*gradients[u["station_m"]]
        eq=coef*speed**2*k
        deficit=(eq-mm)*(1 if k>=0 else -1)
        if not k:deficit=-abs(mm) if direction is None else -mm*math.copysign(1.,direction)
        samples.append(dict(station_m=d,side=side,elevation_m=z,grade_permille=(g+dg*t)*1000,curvature=k,
                            cant_mm=mm,equilibrium_mm=eq,deficiency_mm=max(0.,deficit),excess_mm=max(0.,-deficit)))
    prev=None
    for x,y in zip(cuts,cuts[1:]):
        mid=(x+y)/2;fn=curvature(mid);k,h=fn(x),fn(y)
        if prev is not None and abs(prev-k)>1e-10:
            c.require(not any(abs(x-t[v])<EPS for t in ts for v in ("from_m","to_m")),"TIE_IN","완화구간 양 끝의 곡률이 인접 구간과 다릅니다.")
            jumps+=1;sample(x,prev,"직전")
        sample(x,k,"시점" if x==start else "이후")
        if k*h<0:
            middle=x-(y-x)*k/(h-k)
            sample(middle,0.,"변곡 직전",k)
            sample(middle,0.,"변곡 이후",h)
        rate=gradients[cant_at(mid)["station_m"]]*speed/3.6
        max_rate=max(max_rate,abs(rate));prev=h
    sample(end,prev,"종점")
    def peak(key,mode=max):
        v=mode(samples,key=lambda row:row[key])
        return dict(station_m=v["station_m"],value=v[key])
    result=dict(speed_kmh=speed,cant_factor=coef,basis=a["basis"],vertical_curves=sum(1 for p in pieces if p["shape"]!="직선"),
                slope_length_m=math.fsum(p["slope_length_m"] for p in pieces),max_grade_permille=max(abs(g) for g in slopes)*1000,
                highest=peak("elevation_m"),lowest=peak("elevation_m",min),transitions=len(ts),curvature_jumps=jumps,
                transition_length_m=math.fsum(t["length_m"] for t in ts),max_cant_mm=max(abs(v["cant_mm"]) for v in cant),
                max_cant_rate_mm_s=max_rate,max_deficiency=peak("deficiency_mm"),max_excess=peak("excess_mm"),
                max_turn_delta_deg=max((abs(t["delta_deg"]) for t in ts),default=0.),stations=len(samples),
                note="입력 종단 교점과 대칭 포물선, 확인한 완화구간의 선형 곡률, 일정 속도·선형 캔트 보간. 좌곡선 양수. 평면 좌표 재설계 및 기준 적합성 판정 제외.")
    s.update(profile=result,profile_points=samples,vertical_segments=pieces,transitions=ts,vertical_input=a["vertical"],cant_input=cant)
    return result

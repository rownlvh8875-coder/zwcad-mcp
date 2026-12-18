"""Conservative model-space takeoff. Preserve measurements and geometry separately."""
import math,json,hashlib
from collections import Counter,defaultdict

PL=("polyline","lwpolyline")
NOTE="도면 원단위 단순합. 중복·겹침·공제 미반영. 블록 및 외부참조 내부, 배치 제외. 실제 축척과 분류는 별도 확인."
def read_entity(c,e,layer_state,doc):
    r=c.describe(e,True)
    k=r["kind"]=c.kind(e)
    r["visible"]=c.optional(e,"Visible")
    name=r["layer"]
    if name not in layer_state:
        l=doc.Layers.Item(name)
        layer_state[name]=dict(on=bool(l.LayerOn),frozen=bool(l.Freeze),color=int(l.color),locked=bool(l.Lock),
                               linetype=c.optional(l,"Linetype"),lineweight=c.optional(l,"Lineweight"))
    if k in PL:
        xy=list(e.Coordinates)
        if len(xy)>40000: raise c.Issue("SIZE","꼭짓점이 2만 개를 초과합니다. 분리된 도면에서 확인하세요.")
        r.update(coordinates=xy,coordinates_truncated=False)
        n=len(xy)//2
        try:r["bulges"]=[float(e.GetBulge(i)) for i in range(n if r["closed"] else n-1)]
        except Exception:r["bulges"]=None
    if k in ("circle","arc","blockreference","insert","text","mtext"):
        r["normal"]=c.optional(e,"Normal")
    if k in ("text","mtext"):r.update(Height=c.optional(e,"Height"),Rotation=c.optional(e,"Rotation"));r["TextString"]=str(e.TextString);r.pop("text_truncated",None)
    if k=="arc":
        for p in ("StartAngle","EndAngle","TotalAngle"):r[p]=c.optional(e,p)
    if k in ("blockreference","insert","externalreference","minsertblock"):
        for p in ("Name","EffectiveName","InsertionPoint","Rotation","XScaleFactor","YScaleFactor","ZScaleFactor"):
            r[p]=c.optional(e,p)
        try:r["xref"]=bool(doc.Blocks.Item(e.Name).IsXRef)
        except Exception:r["xref"]=None
    if k=="hatch":
        for p in ("PatternName","Area"):r[p]=c.optional(e,p)
    return r

def rotation(seq):
    """Lexicographically smallest cyclic rotation in linear time."""
    n=len(seq); i,j,k=0,1,0
    while i<n and j<n and k<n:
        a,b=seq[(i+k)%n],seq[(j+k)%n]
        if a==b:
            k+=1
            continue
        if a>b:
            i+=k+1
            if i==j:i+=1
        else:
            j+=k+1
            if i==j:j+=1
        k=0
    first=min(i,j)
    return seq[first:]+seq[:first]

def fingerprint(r):
    k=r["kind"]
    if k=="line" and r.get("StartPoint") and r.get("EndPoint"):
        v=sorted([tuple(r["StartPoint"]),tuple(r["EndPoint"])])
    elif k in ("circle","arc") and r.get("Center") and r.get("normal"):
        v=[r["Center"],r["Radius"],r["normal"]]
        if k=="arc":
            if r.get("StartAngle") is None or r.get("EndAngle") is None:return
            v.extend([r["StartAngle"],r["EndAngle"]])
    elif k in PL and r.get("bulges") is not None and r.get("normal") and r.get("elevation") is not None:
        if r.get("coordinates_truncated") or r["closed"] is None:return
        pts=r["coordinates"]
        vertices=list(zip(pts[::2],pts[1::2]))
        if r["closed"]:vertices+=vertices[:1]
        if not r["bulges"] or len(r["bulges"])!=len(vertices)-1:return
        edges=[(p,t,b or 0) for p,t,b in zip(vertices,vertices[1:],r["bulges"])]
        reverse=[(t,p,-b if b else 0) for p,t,b in reversed(edges)]
        if r["closed"]:edges,reverse=rotation(edges),rotation(reverse)
        v=[min(edges,reverse),r["closed"],r["elevation"],r["normal"]]
    else:return
    def normalize(x):
        if isinstance(x,(list,tuple)):return [normalize(z) for z in x]
        if isinstance(x,(float,int)):return float(x) if x else 0.
        return x
    return hashlib.sha256(json.dumps([k,normalize(v)],allow_nan=False).encode()).digest()

def grouped(rows,field="layer"):
    groups=defaultdict(list)
    for r in rows:
        if r.get(field):groups[r[field]].append(r)
    out=[]
    for name,rs in sorted(groups.items()):
        g={field:name,"count":len(rs),"types":dict(Counter(r["kind"] for r in rs)),
           "unmeasured":sum("length" not in r and "area" not in r for r in rs),
           "measurement_errors":sum(bool(r.get("measurement_unavailable")) for r in rs)}
        for f in ("length","area"):
            vals=[r[f] for r in rs if f in r]
            g[f]=math.fsum(vals) if vals else None
            g[f+"_count"]=len(vals)
        out.append(g)
    return out

def analyze(s):
    by_hash={};problems=[];counts=Counter();rows=s["rows"]
    mapping={a["layer"].casefold():a["structure"] for a in s.get("mapping",[])}
    for r in rows:
        layer=r["layer"]
        if layer.casefold() in mapping:r["structure"]=mapping[layer.casefold()]
        def warn(code,other=None):
            problems.append(dict(issue=code,handle=r["handle"],layer=layer,other=other))
            counts[code]+=1
        if r.get("closed") is False:warn("OPEN")
        if r.get("measurement_unavailable"):warn("MEASURE_ERROR")
        if r.get("coordinates_truncated"):warn("COORDINATES_TRUNCATED")
        if r["kind"] in PL and r.get("bulges") is None:warn("BULGE_UNKNOWN")
        if "xref" in r:warn("XREF" if r["xref"] else "BLOCK" if r["xref"] is False else "BLOCK_UNKNOWN")
        h=fingerprint(r)
        if h:
            if h in by_hash:warn("DUPLICATE_CANDIDATE",by_hash[h])
            else:by_hash[h]=r["handle"]
    s.update(layers=grouped(rows),structures=grouped(rows,"structure"),problems=problems)
    s["summary"]=dict(count=len(rows),types=dict(Counter(r["kind"] for r in rows)),issue_counts=dict(counts),
                      layers=len(s["layers"]),unmapped=sum("structure" not in r for r in rows),basis=NOTE,
                      duplicate_test="선, 원, 호, 경량 폴리선의 정확한 좌표 비교. 역방향 선·폴리선 및 폐합 시작점 이동 포함. 후보 자동 차감 없음.",
                      scale_verified=False,**{k:s[k] for k in ("insunits","unit","scope","drawing","time","id")})

def convert(s,conv):
    """Explicit calibrated conversion, never inferred from INSUNITS."""
    scale=conv["metres_per_unit"]
    s["summary"]["scale_verified"]="user_confirmed"
    s["summary"]["conversion"]=conv
    for group in ("layers","structures"):
        for g in s[group]:
            if g["measurement_errors"]:continue
            if g["length"] is not None:g["length_m"]=g["length"]*scale
            if g["area"] is not None:
                g["area_sqm"]=g["area"]*scale**2
                if "sqm_per_pyeong" in conv:g["area_pyeong"]=g["area_sqm"]/conv["sqm_per_pyeong"]

def poly_segments(r):
    if r.get("bulges") is None or r.get("coordinates_truncated"):raise ValueError
    coords=r["coordinates"]
    pts=list(zip(coords[::2],coords[1::2]))
    if r["closed"]:pts.append(pts[0])
    if len(r["bulges"])!=len(pts)-1:raise ValueError
    for p,q,b in zip(pts,pts[1:],r["bulges"]):
        chord=math.dist(p,q)
        if not chord:raise ValueError
        if not b:
            yield p,q,0.,None,chord
            continue
        angle=4*math.atan(b)
        scale=(1-b*b)/(4*b)
        center=((p[0]+q[0])/2-(q[1]-p[1])*scale,(p[1]+q[1])/2+(q[0]-p[0])*scale)
        yield p,q,angle,center,abs(angle)*chord*(1+b*b)/(4*abs(b))

def stations(r,origin=0):
    k=r["kind"]
    if k in PL:segs=poly_segments(r);basis="OCS XY";z=r.get("elevation")
    elif k in ("line","arc"):
        segs=[(r["StartPoint"],r["EndPoint"],r.get("TotalAngle",0),r.get("Center"),r["length"])]
        basis="WCS XYZ";z=None
    else:raise ValueError
    out=[];total=0.
    for i,(p,q,a,center,L) in enumerate(segs):
        out.append(dict(index=i+1,start=p,end=q,shape="arc" if a else "line",angle_rad=a,center=center,
                        length=L,from_station=origin+total,to_station=origin+total+L))
        total+=L
    if not math.isclose(total,r["length"],rel_tol=1e-8,abs_tol=1e-7):raise ValueError
    return dict(segments=out,length=total,basis=basis,normal=r.get("normal"),elevation=z,
                note="입력 기준 측점에서 객체 작성 방향으로 누적. 도면의 공식 측점 및 좌표계와 대조 필요.")

def geometry_changes(before,after):
    groups=defaultdict(lambda:[[],[]])
    changes=[];matched=0
    def record(u,v,status,fields=()):
        changes.append(dict(handle=(v or u)["handle"],status=status,fields=list(fields),
                            before_handle=(u or {}).get("handle"),after_handle=(v or {}).get("handle"),
                            before_layer=(u or {}).get("layer"),after_layer=(v or {}).get("layer")))
    for i,s in enumerate((before,after)):
        for r in s["rows"]:
            h=fingerprint(r)
            if h is None:record(r if not i else None,r if i else None,"unsupported")
            else:groups[h][i].append(r)
    for left,right in groups.values():
        if len(left)==len(right)==1:
            matched+=1
            u,v=left[0],right[0]
            fields=[k for k in ("layer","color","Linetype","Lineweight","visible") if u.get(k)!=v.get(k)]
            if fields:record(u,v,"modified",fields)
        elif len(left)>1 or len(right)>1:
            for r in left:record(r,None,"ambiguous")
            for r in right:record(None,r,"ambiguous")
        elif left:record(left[0],None,"removed")
        else:record(None,right[0],"added")
    return changes,matched

def compare(before,after,method="handle"):
    a,b=({r["handle"]:r for r in s["rows"]} for s in (before,after))
    changes=[]
    for h in sorted(a.keys()|b.keys()) if method=="handle" else ():
        old,new=a.get(h),b.get(h)
        keys=sorted(k for k in set(old or {})|set(new or {}) if k!="structure" and (old or {}).get(k)!=(new or {}).get(k))
        if keys:
            changes.append(dict(handle=h,status="added" if not old else "removed" if not new else "modified",
                           before_layer=(old or {}).get("layer"),after_layer=(new or {}).get("layer"),fields=keys if old and new else []))
    info={"method":method}
    if method=="geometry":
        changes,info["matched_pairs"]=geometry_changes(before,after)
    x,y=({r["layer"]:r for r in s["layers"]} for s in (before,after))
    delta=[]
    for layer in sorted(x.keys()|y.keys()):
        u=x.get(layer,{});v=y.get(layer,{})
        row={"layer":layer,"before_count":u.get("count",0),"after_count":v.get("count",0)}
        row["count_delta"]=row["after_count"]-row["before_count"]
        for f in ("length","area"):
            left,right=u.get(f),v.get(f)
            row["before_"+f]=left;row["after_"+f]=right
            row[f+"_delta"]=None if (left is None and right is None or u.get("measurement_errors") or v.get("measurement_errors")) else (right or 0)-(left or 0)
        delta.append(row)
    note=("같은 계보 DWG의 핸들과 추출 속성 비교." if method=="handle" else
          "동일 좌표의 유일한 선·원·호·경량 폴리선 쌍에 한해 레이어·색·선종류·선가중치·표시 속성 비교. 이동·형상 변화는 삭제 및 추가 후보. ambiguous·unsupported는 양쪽 개별 객체 건수.")
    return dict(changes=changes,delta=delta,counts=dict(Counter(c["status"] for c in changes)),**info,
                before=before["drawing"],after=after["drawing"],note=note+" 블록 정의·참조 내부·미지원 속성 변경은 확인 불가. 증감은 측정 가능한 형상 기준.")

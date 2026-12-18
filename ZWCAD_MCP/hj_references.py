"""Traverse actual insert instances in memory. No opening, resolving or reloading paths."""
import math
from collections import Counter
import hj_quantity as q

IDENTITY=(1.,0.,0.,1.,0.,0.,1.,0.)
INSERT=("blockreference","insert","externalreference","minsertblock")

def point(t,p):
    a,b,c,d,x,y,k,z=t
    return [a*p[0]+b*p[1]+x,c*p[0]+d*p[1]+y,k*p[2]+z]

def compose(t,r,origin):
    if tuple(r.get("normal") or ())!=(0.,0.,1.):raise ValueError("REFERENCE_PLANE")
    sx,sy,sz=[r[k+"ScaleFactor"] for k in "XYZ"]
    if not all(math.isfinite(v) and v for v in (sx,sy,sz)):raise ValueError("REFERENCE_SCALE")
    if not math.isclose(abs(sx),abs(sy),rel_tol=1e-12):raise ValueError("NONUNIFORM")
    if r.get("InsUnitsFactor")!=1:raise ValueError("UNIT_FACTOR")
    for k,scale in zip("XYZ",(sx,sy,sz)):
        effective=r.get(k+"EffectiveScaleFactor")
        if effective is not None and not math.isclose(abs(scale),abs(effective),rel_tol=1e-10):
            raise ValueError("UNIT_FACTOR")
    a,b,c,d,x,y,k,z=t
    u,v=math.cos(r["Rotation"]),math.sin(r["Rotation"])
    aa,bb,cc,dd=(a*u+b*v)*sx,(b*u-a*v)*sy,(c*u+d*v)*sx,(d*u-c*v)*sy
    X,Y,Z=point(t,r["InsertionPoint"])
    ox,oy,oz=origin
    out=(aa,bb,cc,dd,X-aa*ox-bb*oy,Y-cc*ox-dd*oy,k*sz,Z-k*sz*oz)
    if not all(math.isfinite(v) for v in out):raise ValueError("REFERENCE_SCALE")
    return out

def transform(r,t):
    k=r["kind"]
    if k not in (*q.PL,"circle","arc","line"):raise ValueError("UNSUPPORTED_ENTITY")
    if k!="line" and tuple(r.get("normal") or ())!=(0,0,1):raise ValueError("ENTITY_PLANE")
    if "length" not in r or r.get("measurement_unavailable"):raise ValueError("MEASURE_ERROR")
    s=math.hypot(t[0],t[2]);flip=t[0]*t[3]-t[1]*t[2]<0
    out=dict(r,length=r["length"]*s,xy_scale=s)
    if "area" in r:out["area"]=r["area"]*s*s
    if k in q.PL:
        if r.get("bulges") is None or r.get("coordinates_truncated") or r.get("elevation") is None:
            raise ValueError("MISSING_POLYLINE_DATA")
        pts=r["coordinates"];z=r["elevation"]
        out["coordinates"]=[v for x,y in zip(pts[::2],pts[1::2]) for v in point(t,(x,y,z))[:2]]
        out["elevation"]=t[6]*z+t[7]
        out["bulges"]=[-b if flip else b for b in r["bulges"]]
        q.stations(out)
    elif k=="line":
        out["StartPoint"],out["EndPoint"]=point(t,r["StartPoint"]),point(t,r["EndPoint"])
        out["length"]=math.dist(out["StartPoint"],out["EndPoint"])
    else:
        out.update(Center=point(t,r["Center"]),Radius=r["Radius"]*s)
        if k=="arc":
            if not r.get("TotalAngle"):raise ValueError("MISSING_ARC_DATA")
            p1,p2=point(t,r["StartPoint"]),point(t,r["EndPoint"])
            if flip:p1,p2=p2,p1
            x,y=out["Center"][:2]
            out.update(StartPoint=p1,EndPoint=p2,StartAngle=math.atan2(p1[1]-y,p1[0]-x)%math.tau,
                       EndAngle=math.atan2(p2[1]-y,p2[0]-x)%math.tau)
    if not all(math.isfinite(out[k]) for k in ("length","area") if k in out):raise ValueError("MEASURE_ERROR")
    return out

def reference_props(c,e,r):
    for key in ("Name","InsertionPoint","Rotation","Normal","IsDynamicBlock","InsUnitsFactor","HasExtensionDictionary",
                "XScaleFactor","YScaleFactor","ZScaleFactor","XEffectiveScaleFactor","YEffectiveScaleFactor","ZEffectiveScaleFactor"):
        v=c.optional(e,key)
        if v is not None:r[key if key!="Normal" else "normal"]=v
    return r

def read_leaf(c,e):
    k=c.kind(e)
    r=dict(handle=str(e.Handle),layer=str(e.Layer),kind=k)
    if k in INSERT:return reference_props(c,e,r)
    if k not in ("line","arc","circle",*q.PL):return r
    r.update(c.describe(e,True))
    if k in q.PL:
        xy=list(e.Coordinates)
        c.require(len(xy)<=40000,"SIZE","참조 내부 폴리선 꼭짓점 한도 초과")
        n=len(xy)//2
        r.update(coordinates=xy,coordinates_truncated=False,bulges=[float(e.GetBulge(i)) for i in range(n if r["closed"] else n-1)])
    elif k in ("circle","arc"):
        r["normal"]=e.Normal
        if k=="arc":r["TotalAngle"]=e.TotalAngle
    return r

def start(s):
    s.update(internals=[],reference_issues=[],instances=[],ref_cache={},steps=0,reference_bytes=0)

def expand(c,s,doc,root):
    """Yield between COM reads so the survey can suspend and check document events."""
    mode=s["options"]["references"]
    def walk(db,namespace,r,t,ancestry,chain,layers,depth):
        path=chain+[r["handle"]];name=r.get("Name","")
        layer=r["layer"] if r["layer"]!="0" else layers
        meta=dict(root_handle=root["handle"],root_layer=root["layer"],path="/".join(path),block=name,
                  depth=depth,source="xref" if namespace else "block")
        def problem(code,**items):
            issue={**meta,**items,"issue":code}
            c.require(len(s["reference_issues"])<20000,"SIZE","참조 예외 한도 초과")
            s["reference_issues"].append(issue)
        yield
        if depth>12:problem("DEPTH");return
        if not name or r["kind"]=="minsertblock":problem("ARRAY_OR_NAME");return
        if r.get("IsDynamicBlock") or name.startswith("*"):problem("DYNAMIC_OR_ANONYMOUS");return
        key=(namespace,name.casefold())
        if key in ancestry:problem("CYCLE");return
        if key not in s["ref_cache"]:
            try:
                definition=db.Blocks.Item(name)
                xref=bool(definition.IsXRef)
                if definition.IsLayout:problem("LAYOUT");return
                if c.optional(definition,"IsDynamicBlock"):problem("DYNAMIC_OR_ANONYMOUS");return
                origin=tuple(definition.Origin)
            except Exception:problem("DEFINITION_UNAVAILABLE");return
            if xref:
                meta["source"]="xref"
                if mode!="loaded_xrefs":problem("XREF_EXCLUDED");return
                try:
                    src=definition.XRefDatabase
                    coll=src.ModelSpace
                    size=int(coll.Count)
                    if not size:problem("XREF_EMPTY_OR_UNLOADED");return
                except Exception:problem("XREF_UNAVAILABLE");return
            else:
                src=db;coll=definition;size=int(coll.Count)
            c.require(size<=50000,"SIZE","참조 정의의 객체 수 한도 초과")
            children=[]
            for e in c.hj_fast.iterator(coll,0,size):
                try:leaf=read_leaf(c,e)
                except c.Issue:raise
                except Exception:
                    leaf=dict(kind="read_error",handle=str(c.optional(e,"Handle","?")),layer="")
                s["reference_bytes"]+=len(c.js(leaf))
                c.require(s["reference_bytes"]<=60000000,"SIZE","참조 정의 메모리 한도 초과")
                children.append(leaf)
                yield
            c.require(len(children)==size and int(coll.Count)==size,"CHANGED","참조 내용이 변경되었습니다.")
            s["ref_cache"][key]=(src,xref,origin,children)
        src,xref,origin,children=s["ref_cache"][key]
        if xref:meta["source"]="xref"
        try:tr=compose(t,r,origin)
        except (TypeError,ValueError,KeyError,IndexError) as ex:
            problem(str(ex) if isinstance(ex,ValueError) and str(ex) in ("REFERENCE_PLANE","REFERENCE_SCALE","NONUNIFORM","UNIT_FACTOR") else "TRANSFORM_UNKNOWN");return
        s["instances"].append(dict(**meta,layer=layer,xy_scale=math.hypot(tr[0],tr[2]),children=len(children),is_xref=xref,
                                   extension_dictionary=r.get("HasExtensionDictionary")))
        ns=namespace+(name.casefold(),) if xref else namespace
        for v in children:
            yield
            if v["kind"] in INSERT:
                yield from walk(src,ns,v,tr,ancestry|{key},path,layer,depth+1)
                continue
            eff=layer if v["layer"]=="0" else v["layer"]
            leafpath="/".join(path+[v["handle"]])
            try:w=transform(v,tr)
            except (ValueError,TypeError,KeyError,IndexError,OverflowError) as exc:
                code=str(exc) if isinstance(exc,ValueError) and str(exc) in ("UNSUPPORTED_ENTITY","MEASURE_ERROR","MISSING_POLYLINE_DATA","MISSING_ARC_DATA","ENTITY_PLANE") else "GEOMETRY"
                problem(code,path=leafpath,kind=v["kind"],layer=eff);continue
            w.update(meta);w.update(path=leafpath,layer=eff,definition_layer=v["layer"])
            s["size"]+=len(c.js(w))
            c.require(s["size"]<=150000000,"SIZE","분석 메모리 한도 초과")
            s["internals"].append(w)
    return walk(doc,(),root,IDENTITY,set(),[],root["layer"],1)

def finish(s):
    s.pop("ref_cache",None);s.pop("pending",None)
    counts=Counter(r["issue"] for r in s["reference_issues"])
    s["reference_layers"]=q.grouped(s["internals"])
    s["summary"]["references"]=dict(mode=s["options"]["references"],instances=len(s["instances"]),
        xref_instances=sum(v["is_xref"] for v in s["instances"]),measured=len(s["internals"]),
        by_source=dict(Counter(r["source"] for r in s["internals"])),issues=dict(counts),partial=bool(counts),
        basis="선택한 최상위 삽입의 전체 정의를 삽입별로 계산. 숨김·클리핑 반영 안 함. 로드된 참조만 대상. 기존 최상위 집계와 분리.")

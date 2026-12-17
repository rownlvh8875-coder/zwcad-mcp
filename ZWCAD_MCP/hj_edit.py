"""ZWCAD 2026 COM edits. No string-based command interface."""
import math
EXTRA={"copy","aligned_dim","fit","rectangle","arc","mtext","rotate","scale","style_many","layer_visibility","hatch","length_label"}
def schemas(core):
    global c
    c=core
    op,xy,pt,number=core.operation,core.xy,core.pt,core.number
    next(k for k in core.operations if k["properties"]["op"]["enum"]==["text"])["properties"]["korean"]={"type":"boolean"}
    core.operations.extend([
        op("copy",{"handle":c.handle,"delta":pt}),
        op("rectangle",{"p1":xy,"p2":xy,"layer":c.string()},["layer"]),
        op("aligned_dim",{"start":pt,"end":pt,"location":pt,"height":number(.001,1e6),"layer":c.string()},["layer"]),
        op("arc",{"center":pt,"radius":number(1e-9),"start_deg":number(0,360),"end_deg":number(0,360),"layer":c.string()},["layer"]),
        op("mtext",{"point":pt,"height":number(.001),"width":number(.001),"value":c.string(2000),"korean":{"type":"boolean"},"layer":c.string()},["layer","korean"]),
        op("rotate",{"handle":c.handle,"base":pt,"degrees":number(-360,360)}),
        op("scale",{"handle":c.handle,"base":pt,"factor":number(.000001,1000000)}),
        op("style_many",{"handles":c.array(c.handle,1,50),"layer":c.string(),"color":c.integer(1,256),
            "linetype":c.string(),"lineweight":{"type":"integer","enum":[-1,-2,-3,0,5,9,13,15,18,20,25,30,35,40,50,53,60,70,80,90,100,106,120,140,158,200,211]}},["layer","color","linetype","lineweight"]),
        op("layer_visibility",{"layer":c.string(),"on":{"type":"boolean"}}),
        op("hatch",{"handle":c.handle,"layer":c.string(),"pattern_scale":number(.01,100000)}),
        op("length_label",{"handle":c.handle,"point":pt,"height":number(.001),"layer":c.string(),"prefix":c.string(50)},["prefix"]),
        op("fit",{})
    ])

class Watch:
    """Track deactivation even when the user switches back before applying."""
    _public_methods_=["mark","ignore"]
    _dispid_to_func_={i:("mark" if i in (1,6,8,12,13,21,22,23,31,33,34) else "ignore") for i in range(1,35)}
    def __init__(self,doc):
        self.changed=False
        if not hasattr(doc,"_oleobj_"):return
        import pythoncom
        from win32com.client.connect import SimpleConnection
        self.CLSID=pythoncom.MakeIID("{EF920326-5A25-11E7-B72E-BC5FF42AC839}")

        self.link=SimpleConnection(doc,self)
    def _query_interface_(self,iid):
        from win32com.server.util import wrap
        if iid==self.CLSID:return wrap(self)
    def mark(self,*a): self.changed=True
    def ignore(self,*a): pass
    def selected(self,*a):
        if getattr(self,"selection",False): self.changed=True
    _dispid_to_func_[11]="selected"
    def close(self):
        if hasattr(self,"link"):
            self.link.Disconnect()
            del self.link

def validate(doc,a,view):
    op=a["op"]
    if op=="style_many":
        handles={h.upper() for h in a["handles"]}
        c.require(len(handles)==len(a["handles"]) and len(a)>2,"PARAMS","중복 핸들 또는 변경 항목 누락")
        if "linetype" in a:doc.Linetypes.Item(a["linetype"])
        view["before"]=[c.describe(c.target(doc,h),True) for h in a["handles"]]
    if op=="layer_visibility":
        c.require(a["on"] or doc.ActiveLayer.Name.casefold()!=a["layer"].casefold(),"CURRENT_LAYER","현재 레이어를 끌 수 없습니다.")
        view["on"]=bool(doc.Layers.Item(a["layer"]).LayerOn)
    if op=="arc":c.require((a["start_deg"]-a["end_deg"])%360!=0,"ZERO","호의 각도 확인 필요")
    if op=="length_label":
        c.require("length" in view["before"] and "%<" not in a.get("prefix",""),"LENGTH","검증 가능한 길이가 필요합니다.")
        view["label"]=(a.get("prefix","L")+" = "+format(view["before"]["length"],",.2f"))
    if op=="hatch":
        e=c.target(doc,a["handle"])
        k=c.kind(e)
        ok=k=="circle"
        if k in ("polyline","lwpolyline") and e.Closed and len(e.Coordinates)==8:
            xy=e.Coordinates
            pts=list(zip(xy[::2],xy[1::2]))
            ok=(len(set(pts))==4 and len(set(xy[::2]))==len(set(xy[1::2]))==2 and
                all((p[0]==q[0] or p[1]==q[1]) and e.GetBulge(i)==0 for i,(p,q) in enumerate(zip(pts,pts[1:]+pts[:1]))))
        c.require(ok and e.Area>0 and tuple(e.Normal)==(0.,0.,1.) and view["before"]["length"]/a["pattern_scale"]<5000,"BOUNDARY","XY 평면 원 또는 축 정렬 사각형과 적정 해치 간격 필요")
    if op=="rectangle":
        c.require(all(x!=y for x,y in zip(a["p1"],a["p2"])),"ZERO","가로·세로를 확인하세요.")
    if op=="aligned_dim":
        c.require(c.xyz(a["start"])!=c.xyz(a["end"]),"ZERO","치수 기준점이 동일합니다.")
    if op in ("move","copy"):
        c.require(any(a["delta"]),"ZERO","이동량을 확인하세요.")

def details(e,k,d,opt):
    for p in ("color","Linetype","Lineweight"):
        v=opt(e,p)
        if v is not None:d[p]=v
    if k.endswith("dimension"):
        for p in ("Measurement","TextOverride","TextPosition","ExtLine1Point","ExtLine2Point","StyleName","LinearScaleFactor"):
            v=opt(e,p)
            if v is not None:d[p]=v
    if k in ("text","mtext"):
        for p in ("Height","StyleName","Rotation"):
            v=opt(e,p)
            if v is not None:d[p]=v

def korean(doc,e):
    styles=doc.TextStyles
    name="HJ_Malgun"
    style=next((s for s in (styles.Item(i) for i in range(styles.Count)) if s.Name.casefold()==name.casefold()),None)
    if style is None:
        style=styles.Add(name)
        style.fontFile=str(c.Path(c.os.environ["WINDIR"])/"Fonts"/"malgun.ttf")
    c.require(c.Path(style.fontFile).name.lower()=="malgun.ttf","FONT","HJ_Malgun 글꼴 확인 필요")
    e.StyleName=style.Name
    e.Update()

def v(p):return c.vector(c.xyz(p))

def apply(doc,a):
    op=a["op"]; space=doc.ModelSpace
    if op=="fit":
        c.assert_active(doc.Application,doc)
        doc.Regen(1)
        doc.Application.ZoomExtents()
        doc.Application.ZoomScaled(.82,1)
        return {"zoom":"extents"}
    if op=="layer_visibility":
        l=doc.Layers.Item(a["layer"])
        l.LayerOn=a["on"]
        return {"layer":l.Name,"on":bool(l.LayerOn)}
    if op=="style_many":
        items=[c.target(doc,h) for h in a["handles"]]
        for e in items:
            if "layer" in a:e.Layer=a["layer"]
            if "color" in a:e.color=int(a["color"])
            if "linetype" in a:e.Linetype=a["linetype"]
            if "lineweight" in a:e.Lineweight=int(a["lineweight"])
            e.Update()
        return {"objects":[c.describe(e,True) for e in items]}
    if op=="arc":
        e=space.AddArc(v(a["center"]),float(a["radius"]),math.radians(a["start_deg"]),math.radians(a["end_deg"]))
    elif op=="mtext":
        e=space.AddMText(v(a["point"]),float(a["width"]),a["value"])
        e.Height=float(a["height"])
        if a.get("korean"):korean(doc,e)
    elif op=="length_label":
        e0=c.target(doc,a["handle"])
        label=a.get("prefix","L")+" = "+format(c.metric(e0,c.kind(e0))[0],",.2f")
        e=space.AddText(label,v(a["point"]),float(a["height"]))
        korean(doc,e)
    elif op in ("rotate","scale"):
        e=c.target(doc,a["handle"])
        if op=="rotate":e.Rotate(v(a["base"]),math.radians(a["degrees"]))
        else:e.ScaleEntity(v(a["base"]),float(a["factor"]))
    elif op=="hatch":
        import pythoncom
        from win32com.client import VARIANT
        loop=VARIANT(pythoncom.VT_ARRAY|pythoncom.VT_DISPATCH,[c.target(doc,a["handle"])])
        e=space.AddHatch(0,"ANSI31",False)
        e.AppendOuterLoop(loop)
        e.PatternScale=float(a["pattern_scale"])
        e.Evaluate()
    elif op=="copy":
        e=c.target(doc,a["handle"]).Copy()
        e.Move(v([0,0]),v(a["delta"]))
    elif op=="rectangle":
        x,y=a["p1"];u,w=a["p2"]
        e=space.AddLightWeightPolyline(c.vector([x,y,u,y,u,w,x,w]))
        e.Closed=True
    elif op=="aligned_dim":
        e=space.AddDimAligned(v(a["start"]),v(a["end"]),v(a["location"]))
        h=float(a["height"])
        e.ScaleFactor=1.
        e.TextHeight=h
        e.ArrowheadSize=h*.7
        e.TextGap=h*.25
        e.ExtensionLineExtend=h*.4
        e.ExtensionLineOffset=h*.3
        e.LinearScaleFactor=1.
        e.SuppressTrailingZeros=True
    else:raise c.Issue("OP","지원하지 않는 작업입니다.")
    if "layer" in a:e.Layer=a["layer"]
    e.Update()
    return c.describe(e,True)


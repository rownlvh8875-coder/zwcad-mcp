"""Draw a dimensionally proportional XY diagram, never an official CAD plot."""
import os,math,re
from pathlib import Path
from collections import Counter
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor
import pymupdf
from hj_quantity import PL,poly_segments
INK="#18314B"; MUTE="#526A7B"; BLUE="#006E80"
ACI={1:"#CA3844",2:"#AF7000",3:"#008061",4:"#057796",5:"#2D56B3",6:"#93388A",7:INK}
STATUS={"added":"#008360","removed":"#CE3E46","modified":"#315ECC","old":"#D98A13"}
def shape(r):
    k=r["kind"]
    if k!="line" and tuple(r.get("normal") or (0,0,1))!=(0,0,1):raise ValueError
    if k=="line":return ("path",[r["StartPoint"],r["EndPoint"]])
    if k=="circle":
        x,y=r["Center"][:2];R=r["Radius"]
        return ("circle",[(x-R,y-R),(x+R,y+R)])
    if k=="arc":
        x,y=r["Center"][:2];R=r["Radius"]
        return ("path",[(x+R*math.cos(t),y+R*math.sin(t)) for t in (r["StartAngle"]+r["TotalAngle"]*i/128 for i in range(129))])
    if k in PL:
        points=[]
        for p,q,a,m,L in poly_segments(r):
            points.append(p)
            if a:
                x,y=m;R=math.dist(p,m);t=math.atan2(p[1]-y,p[0]-x)
                points.extend((x+R*math.cos(t+a*i/96),y+R*math.sin(t+a*i/96)) for i in range(1,96))
        return ("path",points+[q])
    if k in ("text","mtext") and r.get("Rotation")==0 and r.get("Height") and len(r["TextString"])<=100:
        return ("text",[r["InsertionPoint"]])
    if k=="aligneddimension" and not r.get("TextOverride") and r.get("LinearScaleFactor")==1:
        return ("dim",[r["ExtLine1Point"],r["ExtLine2Point"],r["TextPosition"]])
    raise ValueError
def render(c,s,folder,opts,prev):
    for alias,name in (("MG","malgun.ttf"),("MB","malgunbd.ttf")):
        pdfmetrics.registerFont(TTFont(alias,str(Path(os.environ["WINDIR"])/"Fonts"/name)))
    hide={k.casefold() for k in opts.get("hide_layers",[])}
    palette={row["layer"].casefold():row["aci"] for row in opts.get("colors",[])}
    diff=s.get("diff",{})
    changed=diff.get("changes",[])
    stats=Counter();items=[]
    for src in ([prev,s] if prev else [s]):
        key="before_handle" if src is prev else "after_handle"
        changes={v.get(key,v["handle"]):v["status"] for v in changed if v["status"] in STATUS} if prev else {}
        for r in src["rows"]:
            flag=changes.get(r["handle"])
            if prev and src is prev:
                if flag not in ("removed","modified"):continue
                if flag=="modified":flag="old"
            state=src["layer_state"][r["layer"]]
            if r["layer"].casefold() in hide or state["frozen"] or not state["on"] or r["visible"] is False:
                stats["hidden"]+=1;continue
            try:mode,pts=shape(r)
            except (KeyError,ValueError,TypeError,UnboundLocalError):
                stats["unsupported"]+=1;continue
            aci=palette.get(r["layer"].casefold(),state["color"] if r.get("color")==256 else r.get("color"))
            color=STATUS.get(flag,"#9DAFB9") if prev else ACI.get(aci,INK)
            items.append((r,mode,pts,color,flag))
    c.require(items,"EMPTY","표현 가능한 평면 객체가 없습니다.")
    xs=[p[0] for _,_,pts,_,_ in items for p in pts];ys=[p[1] for _,_,pts,_,_ in items for p in pts]
    x0,x1=min(xs),max(xs);y0,y1=min(ys),max(ys)
    scale=min(1020/max(x1-x0,1e-8),514/max(y1-y0,1e-8))
    def xy(p):return 600+(p[0]-(x0+x1)/2)*scale,332+(p[1]-(y0+y1)/2)*scale
    base="changes" if prev else "plan"
    pdf=folder/(base+".pdf")
    g=canvas.Canvas(str(pdf),pagesize=(1200,675))
    title=opts.get("title","설계 변경 비교" if prev else "사업 구간 평면도")
    g.setTitle(title)
    def label(x,y,text,size=12,col=INK,font="MG",w=1080,align="left"):
        size=min(size,w/max(pdfmetrics.stringWidth(text,font,1),.01))
        g.setFillColor(HexColor(col));g.setFont(font,size)
        {"left":g.drawString,"right":g.drawRightString,"center":g.drawCentredString}[align](x,y,text)
    label(41,630,title,23,INK,"MB",675)
    label(1158,635,"HJ중공업   /   토목영업팀     "+("설계 변경" if prev else "평면 검토"),13,BLUE,"MB",390,"right")
    g.setStrokeColor(HexColor("#CCD9E1"))
    for y in (613,52):g.line(41,y,1158,y)
    g.setLineJoin(1)
    for r,mode,pts,color,flag in sorted(items,key=lambda row:(row[1]=="text",bool(row[4]))):
        P=list(map(xy,pts));g.setStrokeColor(HexColor(color));g.setLineWidth(2.7 if prev and flag else 1.5)
        g.setDash([5,4] if prev and flag in ("old","removed") else [])
        if mode=="path":
            path=g.beginPath();path.moveTo(*P[0])
            for p in P[1:]:path.lineTo(*p)
            g.drawPath(path)
        if mode=="circle":g.ellipse(*P[0],*P[1])
        if mode=="text":
            x,y=P[0];txt=r["TextString"].replace("\\P","  ")
            width=1155-x
            if pdfmetrics.stringWidth(txt,"MG",8)>width:
                stats["skipped_text"]+=1;continue
            label(x,y,txt,min(22,max(9,r["Height"]*scale)),color,"MG",width)
        if mode=="dim":
            p,q,t=P;L=math.dist(p,q)
            if not L:stats["degenerate"]+=1;continue
            u,v=(q[0]-p[0])/L,(q[1]-p[1])/L
            k=(t[1]-p[1])*u-(t[0]-p[0])*v
            a=(p[0]-k*v,p[1]+k*u);b=(q[0]-k*v,q[1]+k*u)
            g.setLineWidth(.8);g.line(*p,*a);g.line(*q,*b);g.line(*a,*b)
            for x,y in (a,b):g.line(x-3,y-3,x+3,y+3)
            g.saveState();g.translate((a[0]+b[0])/2,(a[1]+b[1])/2);g.rotate(math.degrees(math.atan2(v,u)))
            label(0,5,f'{r["Measurement"]:,.2f}'.rstrip("0").rstrip("."),14,color,"MB",max(15,L*.8),"center")
            g.restoreState()
    if prev:
        if diff.get("method")=="geometry":label(407,26,"형상 기준 · 이동은 삭제/추가 후보",11,MUTE,"MG",180)
        for i,(k,n) in enumerate([("added","추가"),("removed","삭제"),("old","변경 전"),("modified","변경 후")]):
            label(42+i*90,26,n,12,STATUS[k],"MB")
    else:label(42,26,s["drawing"],11,MUTE,"MG",445)
    note=f'XY 개략도   /   임의 축척   /   삽입 단위 {s["unit"]}   /   숨김 {stats["hidden"]}개   /   표현 제외 {sum(stats.values())-stats["hidden"]}개'
    label(1158,26,note,11,MUTE,"MG",630,"right")
    g.showPage();g.save()
    with pymupdf.open(pdf) as doc:
        doc[0].get_pixmap(matrix=pymupdf.Matrix(3.2,3.2),alpha=False).save(folder/(base+".png"))
    return dict(name=base,counts=dict(stats),note="XY 개략도. 곡선·문자·치수·색 단순화. 블록·해치 등 제외. 정식 플롯 아님.")

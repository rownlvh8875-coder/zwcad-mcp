"""Local 16:9 area check sheet with optional chainage overlay. No CAD plot settings."""
from pathlib import Path
import os, math
import pymupdf
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.lib.colors import HexColor
from shapely import union_all
import hj_engineering as eng
import hj_map

def render(c,s,folder,opts):
    v=s["areas"][opts["area_name"]]
    delta=next((d for d in s.get("diff",{}).get("area_delta",[]) if d["after_name"]==v["name"]),None)
    profile=s.get("profiles",{}).get(opts.get("route_name"))
    for alias,name in (("MG","malgun.ttf"),("MB","malgunbd.ttf")):
        pdfmetrics.registerFont(TTFont(alias,str(Path(os.environ["WINDIR"])/"Fonts"/name)))
    rows=eng.selected(c,s,v["include"]+v["exclude"])
    n=len(v["include"])
    polys=[eng.boundary(c,r) for r in rows]
    outlines,holes=polys[:n],polys[n:]
    land=union_all(outlines);cut=union_all(holes)
    route=[]
    if profile:
        record=eng.selected(c,s,[profile["handle"]])[0]
        route=hj_map.shape(record)[1]
    x0,y0,x1,y1=union_all(polys).bounds
    for x,y,*_ in route:
        x0,y0,x1,y1=min(x,x0),min(y,y0),max(x,x1),max(y,y1)
    scale=min(702/(x1-x0),402/(y1-y0))
    def xy(p):
        return 426+(p[0]-(x0+x1)/2)*scale,355+(p[1]-(y0+y1)/2)*scale
    file=folder/"takeoff.pdf"
    g=canvas.Canvas(str(file),pagesize=(1200,675))
    title=opts.get("title","사업구역 순면적 검토")
    g.setTitle(title)
    ink="#17324A";muted="#50687B";teal="#006D64";blue="#234FC0"
    red="#AC3C24";gold="#A55811";edge="#D4DFE3"
    def text(x,y,value,size=13,color=ink,bold=False,right=False,width=700):
        font="MB" if bold else "MG"
        size=min(size,width/max(.1,pdfmetrics.stringWidth(value,font,1)))
        g.setFillColor(HexColor(color));g.setFont(font,size)
        (g.drawRightString if right else g.drawString)(x,y,value)
    def rect(x,y,w,h,col):
        g.setFillColor(HexColor(col));g.rect(x,y,w,h,fill=1,stroke=0)
    def stroke(col,width):
        g.setStrokeColor(HexColor(col));g.setLineWidth(width)
    def draw(poly,fill,col,w=1):
        if poly.is_empty:return
        if hasattr(poly,"geoms"):
            for member in poly.geoms:draw(member,fill,col,w)
        elif poly.geom_type=="Polygon":
            path=g.beginPath()
            for ring in [poly.exterior,*poly.interiors]:
                coords=list(ring.coords)
                path.moveTo(*xy(coords[0]))
                for p in coords[1:]:path.lineTo(*xy(p))
                path.close()
            stroke(col,w)
            if fill:g.setFillColor(HexColor(fill))
            g.drawPath(path,stroke=1,fill=int(bool(fill)),fillMode=0)
    def num(a):return f"{a:,.3f}".rstrip("0").rstrip(".")
    def area(a):
        return num(a*v["conversion"]["metres_per_unit"]**2) if "conversion" in v else num(a)
    unit="㎡" if "conversion" in v else "원단위²"
    rect(0,666,1200,9,teal)
    text(42,623,title,25,ink,True,width=810)
    text(1158,627,"HJ중공업   /   토목영업팀      물량 검토",14,teal,True,True,300)
    rect(42,597,1116,1,edge)
    rect(42,112,766,464,"#F6F9FA")
    for i in range(1,20):rect(42+i*38.3,112,.35,464,"#E1EBEF")
    for j in range(1,12):rect(42,112+j*38.66,766,.35,"#E1EBEF")
    text(60,551,"경계 배치    /    WCS XY",11,muted,True)
    g.setLineJoin(1)
    draw(land,"#C9EBE1",teal,2)
    for p in outlines:draw(p,None,teal,1.4)
    draw(cut.intersection(land),"#FFCEAE",red,1.7)
    g.setDash([5,4]);draw(cut.difference(land),"#FCEFD0",gold,1.5);g.setDash([])
    if route:
        path=g.beginPath();path.moveTo(*xy(route[0]))
        for p in route[1:]:path.lineTo(*xy(p))
        stroke("#FFFFFF",6);g.drawPath(path)
        stroke(blue,3);g.drawPath(path)
        points=profile["points"];stride=max(1,math.ceil((len(points)-1)/100))
        shown=points[:-1:stride]+[points[-1]]
        for t in shown:
            x,y=xy([t["x"],t["y"]])
            g.setFillColor(HexColor("#FFFFFF"));stroke(blue,2);g.circle(x,y,3.2,stroke=1,fill=1)
        def station(value):
            return num(value*v["conversion"]["metres_per_unit"])+" m" if "conversion" in v else num(value)+" 원단위"
        for i,t in enumerate((points[0],points[-1])):
            x,y=xy([t["x"],t["y"]])
            if i and math.dist(xy([points[0]["x"],points[0]["y"]]),(x,y))<140:y-=44
            label=("시점  " if not i else "종점  ")+station(t["station"])
            left=min(653,max(52,x-55))
            rect(left,y+10,137,23,blue);text(left+8,y+16,label,12,"#FFFFFF",True,width=121)
        text(59,125,profile["name"]+"     /     측점 간격 "+station(profile["interval"])+"     /     "+str(len(points))+"점 중 "+str(len(shown))+"점 표시",12,blue,True,width=725)
    for i,(name,col) in enumerate([("대상 경계",teal),("실공제",red),("경계 밖 공제구역",gold)]+([("중심선 및 측점",blue)] if route else [])):
        x=50+i*175
        rect(x,80,12,12,col);text(x+19,80,name,12,ink,True)
    rect(832,451,326,125,ink)
    text(850,548,v["name"]+"   /   순면적",14,"#D0EAE6",True,width=288)
    text(1137,499,area(v["net"])+" "+unit,31,"#FFFFFF",True,True,286)
    sub=(num(v["net_pyeong"])+" 평" if "net_pyeong" in v else "대상 "+str(n)+"개   /   공제 "+str(len(holes))+"개")
    text(1137,469,sub,14,"#A3F0D8",True,True,280)
    if delta:
        change=delta["net_delta"]
        text(850,469,"전 회차 대비  "+("+" if change>0 else "")+area(change)+" "+unit,13,"#FFFFFF",True,width=159)
    text(835,421,"산출 내역",15,ink,True)
    text(1154,421,"단위   "+unit,12,muted,False,True)
    for i,(label,key,col) in enumerate([("포함 경계의 단순합","gross",ink),("중복·겹침","overlap",red),("합집합","union",teal),("실공제","deduction",red),("순면적","net",teal)]):
        y=381-i*41
        rect(835,y+25,320,1,edge)
        text(836,y,label,14,col,i in (2,4))
        text(1153,y,("−  " if i in (1,3) else "")+area(v[key]),15,col,True,True,176)
    rect(835,197,320,1,edge)
    text(836,171,"경계 밖 공제구역   "+area(v["outside"])+" "+unit,13,gold,True,width=310)
    text(836,147,"경계 안에서 겹친 공제 면적은 한 번만 차감합니다.",12,muted,width=320)
    conv=v.get("conversion")
    basis="1원단위 = "+str(conv["metres_per_unit"])+" m" if conv else "환산계수 미지정"
    if conv and "sqm_per_pyeong" in conv:basis+="   /   1평 = "+str(round(conv["sqm_per_pyeong"],9))+" ㎡"
    text(836,108,basis,12,muted,width=318)
    text(836,83,"대상 경계 "+str(n)+"개    /    공제 경계 "+str(len(holes))+"개",12,ink,True)
    rect(42,56,1116,1,edge)
    text(43,29,s["drawing"]+"     /     "+s["time"],11,muted,width=590)
    text(1157,29,"선택한 경계와 노선의 검토용 개략도    /    축척 임의    /    면적은 반올림 전 값으로 계산",11,muted,False,True,505)
    g.showPage();g.save()
    with pymupdf.open(file) as doc:
        doc[0].get_pixmap(matrix=pymupdf.Matrix(3.2,3.2),alpha=False).save(folder/"takeoff.png")
    return dict(name="takeoff",area_name=v["name"],route_name=opts.get("route_name"),note="지정 경계와 선택 노선만 표시. WCS XY 개략도이며 CAD 플롯과 다릅니다.")


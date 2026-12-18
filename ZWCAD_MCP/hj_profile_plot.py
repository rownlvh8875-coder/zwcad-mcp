"""A shared station axis for the profile and the two signed cant traces."""
from reportlab.pdfgen import canvas
from reportlab.lib.colors import HexColor
from reportlab.pdfbase import pdfmetrics
import pymupdf

def draw(s,folder):
    v=s["profile"];r=s["rail"];pts=s["profile_points"]
    x0,x1=r["origin_m"],r["end_m"]
    out=canvas.Canvas(str(folder/"profile.pdf"),pagesize=(1200,492))
    out.setTitle("종단 계획고와 캔트")
    def x(t):return 107+1051*(t-x0)/(x1-x0)
    ink="#15354F";muted="#405B72";teal="#007765";rust="#B34215";grid="#CCD9DF";blue="#2155AD"
    def label(a,b,txt,size=16,color=muted,bold=False,anchor="left",width=160):
        font="HJB" if bold else "HJR"
        out.setFillColor(HexColor(color))
        out.setFont(font,min(size,width/max(.01,pdfmetrics.stringWidth(txt,font,1))))
        {"left":out.drawString,"right":out.drawRightString,"center":out.drawCentredString}[anchor](a,b,txt)
    def line(xa,ya,xb,yb,col=grid,w=1):
        out.setLineWidth(w);out.setStrokeColor(HexColor(col));out.line(xa,ya,xb,yb)
    def plot(data,color):
        p=out.beginPath();p.moveTo(*data[0])
        for t in data[1:]:p.lineTo(*t)
        out.setLineJoin(1);out.setLineWidth(3.3);out.setStrokeColor(HexColor(color));out.drawPath(p)
    out.setFillColor(HexColor("#F4F8FA"));out.rect(0,0,1200,492,fill=1,stroke=0)
    lo=v["lowest"]["value"];hi=v["highest"]["value"];gap=max(.2,(hi-lo)*.12)
    lo-=gap;hi+=gap
    cap=max(10,max(abs(row[k]) for k in ("cant_mm","equilibrium_mm") for row in pts))*1.12
    label(22,453,"종단 계획고 (m)",20,ink,True,width=240)
    label(22,214,"캔트 (mm)",20,ink,True)
    for a,col,txt in [(697,teal,"설정 캔트"),(916,rust,"평형 캔트")]:
        line(a,220,a+44,220,col,4);label(a+57,214,txt,17,col,True)
    label(1158,453,"수평 측점 기준    /    좌곡선 양수    /    우곡선 음수",16,muted,False,"right",710)
    for i in range(7):
        t=x0+(x1-x0)*i/6;a=x(t)
        for l,h in ((56,188),(267,425)):line(a,l,a,h)
        label(a,30,f"{t:,.1f}",15,muted,False,"center",81)
    label(22,30,"측점 (m)",16,ink,True)
    for i in range(3):
        for y,n in [(56+66*i,(i-1)*cap),(267+79*i,lo+(hi-lo)*i/2)]:
            line(107,y,1158,y)
            label(95,y-5,f"{n:,.2f}",15,muted,False,"right",83)
    path=[]
    for p in s["vertical_segments"]:
        L=p["length_m"];count=1 if p["shape"]=="직선" else 48
        for i in range(count+1):
            t=i*L/count
            z=p["start_z"]+t*(p["grade_in"]+(p["grade_out"]-p["grade_in"])*t/L/2)/1000
            path.append((x(p["from_m"]+t),267+158*(z-lo)/(hi-lo)))
    plot(path,blue)
    for k,col in [("equilibrium_mm",rust),("cant_mm",teal)]:
        if k=="equilibrium_mm":out.setDash(9,4)
        plot([(x(row["station_m"]),122+66*row[k]/cap) for row in pts],col)
        out.setDash()
    out.showPage();out.save()
    with pymupdf.open(folder/"profile.pdf") as pdf:pdf[0].get_pixmap(matrix=pymupdf.Matrix(3.2,3.2),alpha=False).save(folder/"profile.png")

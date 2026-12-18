"""Offline adapter for the four-slide committee form. No document supplied over MCP."""
import hashlib,io,json,zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT=Path.home()/"Documents/ZWCAD_MCP/Templates"
FORM=ROOT/"committee.pptx"
META=ROOT/"committee.json"

def check(raw):
    if len(raw)>25_000_000:raise ValueError("size")
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        names=z.namelist()
        if len(names)!=len(set(names)) or sum(x.file_size for x in z.infolist())>100_000_000:raise ValueError("package")
        for n in names:
            if any(t in n.lower() for t in ("vbaproject","activex","embeddings/","externallinks/")):raise ValueError("active content")
            if n.endswith((".rels",".xml")):
                b=z.read(n)
                if any(v in b for v in (b"<!DOCTYPE",b"<!ENTITY",b"\0",b"ppaction://",b"vbaProject")):raise ValueError("action")
                if n.endswith(".rels") and any(v.get("TargetMode","").lower()=="external" for v in ET.fromstring(b)):raise ValueError("external")
        def xml(n):return ET.fromstring(z.read(n))
        if len(xml("ppt/presentation.xml").findall(".//{*}sldId"))!=4:raise ValueError("slides")
        for slide,h,w in [(2,3,8),(4,14,9)]:
            tables=xml(f"ppt/slides/slide{slide}.xml").findall(".//{*}tbl")
            if not any(len(t.findall("{*}tr"))==h and len(t.find("{*}tblGrid"))==w for t in tables):raise ValueError("table")

def read(c):
    try:
        for p in (ROOT,FORM,META):
            if p.is_symlink() or p.is_junction() or p.resolve()!=p.absolute():raise ValueError
        if META.stat().st_size>4096 or FORM.stat().st_size>25_000_000:raise ValueError
        raw=FORM.read_bytes();meta=META.read_bytes();a=json.loads(meta)
        if hashlib.sha256(raw).hexdigest()!=a["sha256"]:raise ValueError
        check(raw)
        return raw,a,hashlib.sha256(meta).hexdigest()
    except Exception:raise c.Issue("FORM","로컬 기본 양식 등록과 무결성을 확인하세요.") from None

def identity(c):return read(c)[2]

def amount(v):
    if v is None:return "미입력"
    from decimal import Decimal,ROUND_HALF_UP
    return f'{(Decimal(v)/1_000_000).quantize(Decimal(1),rounding=ROUND_HALF_UP):,}'
def pct(n):return "해당 없음" if n is None else f"{100*n:.2f}%"
def eok(n):return f"{n/1e8:,.2f}"
def items(collection):
    for i in range(1,collection.Count+1):yield collection.Item(i)
def leaves(shapes):
    for x in items(shapes):
        if x.Type==6:yield from leaves(x.GroupItems)
        else:yield x
def settext(shape,text,size=None):
    rng=shape.TextFrame.TextRange
    rng.Text=str(text)
    if size:rng.Font.Size=size
def fill(t,i,j,text,size=None):
    settext(t.Cell(i,j).Shape,text,size)
def rgb(h):return int.from_bytes(bytes.fromhex(h),"little")
def band(page,heading,topic):
    count=0
    for x in leaves(page.Shapes):
        if x.HasTextFrame and x.TextFrame.HasText:
            v=x.TextFrame.TextRange.Text.strip()
            if (v.startswith("1.") and len(v)>2) or v.startswith("3."):
                settext(x,heading);count+=1
            elif v.startswith("1."):
                settext(x,"       "+topic,17);x.TextFrame.TextRange.Font.Bold=-1;count+=1
    if count!=2:raise ValueError("headings")

def label(page,val,x,y,w,h,size=13):
    shape=page.Shapes.AddTextbox(1,x,y,w,h)
    settext(shape,val,size)
    tr=shape.TextFrame.TextRange;tr.Font.Name="Malgun Gothic";tr.Font.NameFarEast="맑은 고딕"
    tr.Font.Color.RGB=rgb("234A55")
    return shape

def grid(page,rows,widths,top=111,height=338,align=1):
    w=900
    if sum(widths)!=w or any(len(row)!=len(widths) for row in rows):raise ValueError("grid")
    t=page.Shapes.AddTable(len(rows),len(widths),30,top,w,height).Table
    for j,width in enumerate(widths,1):t.Columns.Item(j).Width=width
    for i,row in enumerate(rows,1):
        for j,value in enumerate(row,1):
            box=t.Cell(i,j).Shape;tr=box.TextFrame
            tr.MarginLeft=7;tr.MarginRight=7;tr.MarginTop=2;tr.MarginBottom=2;tr.VerticalAnchor=3
            tr.TextRange.Text=str(value)
            r=tr.TextRange;r.Font.Name="Malgun Gothic";r.Font.NameFarEast="맑은 고딕"
            r.Font.Size=13 if len(rows)<10 else 11
            r.Font.Bold=-1 if i==1 else 0
            r.Font.Color.RGB=rgb("FFFFFF" if i==1 else "193F50")
            r.ParagraphFormat.Alignment=2 if i==1 else 1 if j<=align else 3
            box.Fill.Solid();box.Fill.ForeColor.RGB=rgb("1F537B" if i==1 else "F1F6F8" if i%2==0 else "FFFFFF")
        t.Rows.Item(i).Height=height/len(rows)
    return t

def populate(deck,d,meta,folder):
    f=d["consortium"];o=f["ours"];p=f["project"]
    v=d["cash_summary"];b=d["bid_summary"];points=d["bid_points"]
    def slide(i):return deck.Slides.Item(i)
    for x in leaves(slide(1).Shapes):
        if x.HasTextFrame and x.TextFrame.HasText:
            if x.Width>400:settext(x,d["title"],30 if len(d["title"])<=30 else 21)
            else:
                x.Left=370;x.Width=220;x.TextFrame.TextRange.ParagraphFormat.Alignment=2
                settext(x,d["time"][:10].replace("-",". ")+".",14)
    for x in items(slide(1).CustomLayout.Shapes):
        if x.HasTable and x.Table.Rows.Count==1:fill(x.Table,1,1,meta["division"],16)
    for idx in (2,3,4):
        for x in items(slide(idx).CustomLayout.Shapes):
            if x.HasTextFrame and x.TextFrame.HasText:
                t=x.TextFrame.TextRange.Text.strip()
                if t.endswith("사업본부"):settext(x,meta["division"])
                elif t.endswith("영업팀"):settext(x,meta["team"])
    contents=next(x.Table for x in items(slide(2).Shapes) if x.HasTable)
    for j,t in enumerate(("1. 노선 현황\r2. 분석 조건","1. 손익분기점\r2. 목표 투찰액","1. 당사 손익\r2. 현금흐름","1. 회수 조건\r2. 설계 검토")):
        fill(contents,3,2*j+2,t,14)
        lines=contents.Cell(3,2*j+2).Shape.TextFrame.TextRange
        lines.Font.NameFarEast="맑은 고딕";lines.Font.Color.RGB=rgb("213F4C")
    # Preserve the original merged cost table, unit caption, headers and borders.
    t=next(x.Table for x in items(slide(4).Shapes) if x.HasTable and x.Table.Rows.Count==14)
    fill(t,1,7,"당사분("+pct(b["share"])+")",12)
    for row,desc in enumerate(["기초 실행원가","물가 원가 증감","기타 별도 원가","추가 예비비"],5):fill(t,row,2,desc,11)
    for row,desc in [(3,"입력 공고금액" if b["notice"] else "공고금액 미입력"),(4,"물가 보전 가정 포함"),(5,"직접비·간접비·고정비"),(6,"누적 물가변동 적용"),(7,"별도 계상 없음"),(8,"별도 계상 없음"),(10,"별도 입력 없음"),(11,"이자 및 일회 수수료")]:
        fill(t,row,9,desc,10)
    for j,z in [(5,p),(7,o)]:
        revenue=z["revenue_won"];cost=z["base_cost"]+z["rise"]
        ann=b["notice"] if j==5 else None
        for i,money in enumerate((ann,revenue,z["base_cost"],z["rise"],0,0,cost,0,z["financing"],z["financing"],revenue-cost,z["profit_won"]),3):
            fill(t,i,j,"—" if i==3 and j==7 else amount(money),11)
            fill(t,i,j+1,"—" if i==3 else pct(money/revenue),10)
    fill(t,13,9,"당사 원가율 "+pct((o["base_cost"]+o["rise"])/o["revenue_won"]),10)
    fill(t,14,9,"당사 원가율 "+pct(o["cost_won"]/o["revenue_won"]),10)
    # Duplicate the blank body before filling it. Slide numbers stay native.
    def duplicate(pos):
        s=slide(3).Duplicate().Item(1);s.MoveTo(pos);return s
    strategy=duplicate(4);rates=duplicate(5);cash=duplicate(7);risk=duplicate(8)
    page=slide(3);band(page,"1. 사업개요","1. 노선과 검토 조건")
    r=d["rail"];idx=d.get("revision",0)
    page.Shapes.AddPicture(str(folder/"rail.png"),0,-1,30,124,509,286)
    label(page,"노선 개략도   /   "+r["name"],30,414,510,32,12)
    sheet=[("검토 범위",d["title"]),("본선 연장",f'{r["length_m"]:,.3f} m'),("공구 수",str(len(d["finance"]))+"개"),
           ("당사 도급 비중",pct(b["share"])),("공정 기간",str(v["months"])+"개월"),("자금 분석",v["start"]+" ~ "+v["end"]),
           ("단가 반영",str(idx)+"회")]
    for i,(key,val) in enumerate(sheet):
        yy=123+i*45
        label(page,key,550,yy,107,42,13);label(page,val,660,yy,265,42,12 if len(val)<28 else 10)
    tag="가상 시나리오" if d["budget"]["scenario"]=="example" else "입력 자료 기준"
    if d.get("stage8"):tag+="   /   투찰 역산은 평균 차입 가정"
    label(page,tag+"   /   "+b["reference_name"]+" "+eok(b["reference"])+"억원   /   부가세 제외",30,469,900,32)
    band(strategy,"2. 추진 전략","1. 손익분기점과 목표수익률")
    rows=[["검토 기준","대상","투찰액 (백만원)","입찰률","전체 이익률","당사 이익률"]]
    for z in points:
        rows.append([z["kind"]+(" "+pct(z["goal"]) if z["kind"]=="목표" else ""),z["subject"],amount(z["bid_won"]),f'{100*z["rate"]:.4f}%',pct(z["project_margin"]),pct(z["our_margin"])])
    grid(strategy,rows,[200,100,180,140,140,140],height=252,align=2)
    cap=b["candidate"]
    msg=("두 목표를 충족하는 최소 투찰액은 "+format(cap["bid_won"],",")+"원입니다.") if cap else "입력한 투찰 범위에서 두 목표를 동시에 충족할 수 없습니다."
    label(strategy,msg,30,382,900,46,18)
    label(strategy,"공구별 도급액 비중과 총원가·보전액을 고정했습니다. 투찰 단위는 "+format(b["step"],",")+"원입니다.",30,443,900,50)
    band(rates,"2. 추진 전략","2. 입찰률별 손익")
    scenarios=d["bid_scenarios"]
    rows=[["입찰률","투찰액 (백만원)","전체 이익률","당사 이익 (백만원)","당사 이익률","입력 범위"]]
    for z in scenarios[:10]:rows.append([pct(z["input_rate"]),amount(z["bid_won"]),pct(z["project_margin"]),amount(z["our_profit"]),pct(z["our_margin"]),"범위 내" if z["permitted"] else "범위 밖"])
    grid(rates,rows,[120,177,148,186,145,124])
    label(rates,("앞 10건을 표시했습니다. " if len(scenarios)>10 else "")+"입찰률 분모는 "+b["reference_name"]+"입니다. 낙찰 조건과 실제 공고문은 별도 확인합니다.",30,462,900,44)
    band(cash,"3. 수익성 분석","2. 당사 현금흐름")
    cf=d["cash_months"]
    keyrows=sorted(set([0,len(cf)-1,v["months"]-1]+[i for i,x in enumerate(cf) if x["month"] in (v["peak_month"],v["recovery"]) or x["returned"]]+[i for i in range(2,len(cf),3)][:3]))
    rows=[["예상월","누적 공정률","기성 등 입금","원가·금융 지급","순현금","월말 잔액"]]
    for i in keyrows:
        x=cf[i];rows.append([x["month"],pct(x["progress_total"]),amount(x["receipts"]),amount(x["expense"]+x["interest"]+x["fee"]),amount(x["net"]),amount(x["balance"])])
    grid(cash,rows,[122,145,156,177,150,150],height=316)
    label(cash,"당사 자금조달 전 월말 기준, 백만원   /   최대 부족액 "+eok(v["peak_won"])+"억원"+(" ("+v["peak_month"]+")" if v["peak_month"] else ""),30,443,900,47,15)
    band(risk,"4. RISK 분석","1. 자금과 설계 검토사항")
    flags=d["design_flags"]
    lag=str(v["collection_min"]) if v["collection_min"]==v["collection_max"] else f'{v["collection_min"]}~{v["collection_max"]}'
    rows=[["검토 대상","확인한 값","점검 사항"],["기성 회수",lag+"개월 후 수금","지급 약정과 기성 승인 시점 확인"],
       ["유보금",pct(v["hold"])+" 유보","준공 "+str(v["release_months"])+"개월 후 반환 가정"],
       ["자금 부족",eok(v["peak_won"])+"억원","차입 한도와 지급일별 부족액 확인"],
       ["목표수익률",pct(b["goal"]),"원가·지분 변경 시 투찰액 재산정"]]
    if d.get("stage8"):
        z=d["stage8"]
        rows[2:]=[["잔액 기준 수익률",pct(z["margin"]),"시나리오 최저 "+pct(z["low"])],
            ["최대 조달 필요액",eok(z["peak"])+"억원","차입 실적 입력 "+str(z["observed"])+"개월과 이후 예측"],
            ["참여 사전 검토",z["status"],"미결 "+str(z["pending"])+"건. 참여 판단표 확인"]]
    for z in flags[:3]:
        rows.append([z["article"]+" "+z["status"],z["subject"],str(z["actual"])+"   /   "+z["limit"]])
    grid(risk,rows,[210,274,416],height=322,align=3)
    label(risk,"설계 검토사항 "+str(len(flags))+"건 중 최대 3건 표시. 전체 항목은 기준 검토 시트 참조." if d["checks_design"] else "설계기준 검토를 수행하지 않았습니다.",30,456,900,41)
    for page in items(deck.Slides):
        for shape in items(page.NotesPage.Shapes):
            if shape.Type==14 and shape.PlaceholderFormat.Type==2:
                settext(shape,"검토 근거   "+tag+"\r"+d["drawing"]+"   "+d["time"]+"\r"+b["basis"]+"\r"+v["basis"]+"\r상세 근거는 연동 통합문서의 구성사 손익, 월별 현금흐름, 투찰 역산 시트에서 확인합니다.")

def export(c,data,folder):
    c.require(data.get("bid_summary") and data.get("cash_summary"),"FORM_DATA","회사 양식에는 현금흐름과 투찰 역산이 필요합니다.")
    raw,meta,digest=read(c)
    c.require(digest==data.get("form_digest",digest),"FORM","양식 등록이 변경됐습니다. 새로 연동하세요.")
    import pythoncom,pywintypes,pymupdf
    from win32com.client import dynamic
    source=folder/"blank.pptx";source.write_bytes(raw)
    app=dynamic.Dispatch(pythoncom.CoCreateInstance(pywintypes.IID("PowerPoint.Application"),None,pythoncom.CLSCTX_LOCAL_SERVER,pythoncom.IID_IDispatch))
    deck=app.Presentations.Open(str(source),0,0,0)
    try:
        populate(deck,data,meta,folder)
        deck.SaveAs(str(folder/"committee.pptx"),24)
        deck.SaveAs(str(folder/"committee.pdf"),32)
    finally:
        deck.Saved=-1;deck.Close()
    with pymupdf.open(folder/"committee.pdf") as pdf:
        c.require(len(pdf)==8,"FORM","회사 양식 출력 페이지 수를 확인하세요.")

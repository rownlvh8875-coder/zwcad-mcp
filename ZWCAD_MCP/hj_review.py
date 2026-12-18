"""Private, local review deck. The CAD file never leaves the CAD process."""
import json,math,os,subprocess,tempfile,zipfile,shutil
from pathlib import Path
from collections import Counter
import hj_reports
from hj_rail import position
from hj_ledgers import ISSUES

def draw_route(s,folder):
    from reportlab.pdfgen import canvas
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.lib.colors import HexColor
    import pymupdf
    for suffix,file in [("R","malgun.ttf"),("B","malgunbd.ttf")]:
        pdfmetrics.registerFont(TTFont("HJ"+suffix,str(Path(os.environ["WINDIR"])/"Fonts"/file)))
    scale=s["options"]["conversion"]["metres_per_unit"]
    segments=s["rail_segments"]
    paths=[]
    for r in s["rail_spans"]:
        v=segments[r["segment"]-1]
        steps=max(1,math.ceil(80*abs(v["angle_rad"])*r["length_m"]/v["length_m"]))
        pts=[position(v,r["from_m"]+r["length_m"]*i/steps,scale)[0] for i in range(steps+1)]
        paths.append((r,pts))
    xmin,ymin=[min(p[i] for _,pts in paths for p in pts) for i in (0,1)]
    xmax,ymax=[max(p[i] for _,pts in paths for p in pts) for i in (0,1)]
    zoom=min(892/max(1e-9,xmax-xmin),465/max(1e-9,ymax-ymin))
    def xy(p):return 600+zoom*(p[0]-(xmin+xmax)/2),331+zoom*(p[1]-(ymin+ymax)/2)
    g=canvas.Canvas(str(folder/"rail.pdf"),pagesize=(1200,675))
    g.setTitle(s["rail"]["name"]+" 공구 배치")
    def label(x,y,text,size=22,color="#173750",bold=True,w=500):
        font="HJB" if bold else "HJR"
        g.setFillColor(HexColor(color));g.setFont(font,min(size,w/max(.01,pdfmetrics.stringWidth(text,font,1))))
        g.drawString(x,y,text)
    g.setFillColor(HexColor("#F1F6F8"));g.rect(0,0,1200,675,fill=1,stroke=0)
    palette=["#056E63","#2553AB","#AE4B1F","#8B3783","#426A13","#7A4920"]
    names=list(dict.fromkeys(r["lot"] for r,_ in paths))
    colors={name:palette[i%len(palette)] if name else "#768491" for i,name in enumerate(names)}
    label(29,625,s["rail"]["name"],27,w=630)
    label(795,627,"평면 중심선    /    WCS XY    /    임의 축척",18,"#435C72",False,380)
    g.setLineCap(1);g.setLineJoin(1)
    bounds=[]
    for i,(row,pts) in enumerate(paths):
        g.setStrokeColor(HexColor(colors[row["lot"]]));g.setLineWidth(11)
        p=g.beginPath();p.moveTo(*xy(pts[0]))
        for z in pts[1:]:p.lineTo(*xy(z))
        g.drawPath(p)
        if i==0 or paths[i-1][0]["lot"]!=row["lot"]:
            bounds.append((pts[0],row["from_m"],"시점" if i==0 else "경계"))
    bounds.append((paths[-1][1][-1],paths[-1][0]["to_m"],"종점"))
    labels=[]
    for pp,station,tag in [bounds[0],bounds[-1],*bounds[1:-1]]:
        x,y=xy(pp)
        g.setFillColor(HexColor("#FFFFFF"));g.setStrokeColor(HexColor("#173750"));g.setLineWidth(3)
        g.circle(x,y,9,fill=1,stroke=1)
        text=tag+"  "+f"{station:,.3f}".rstrip("0").rstrip(".")+" m"
        # Put boundary labels beside the centreline rather than masking its geometry.
        for dx,offset in [(-239,13),(20,-31),(-239,-36),(18,18),(-108,31),(-108,-53),(-108,65),(-108,-90)]:
            left=min(958,max(18,x+dx));bottom=y+offset
            if bottom<65 or bottom>576:continue
            if any(abs(left-l)<230 and abs(bottom-b)<35 for l,b in labels):continue
            if any(left-14<=xx<=left+228 and bottom-13<=yy<=bottom+34
                   for _,path in paths for xx,yy in map(xy,path)):continue
            labels.append((left,bottom))
            label(left,bottom,text,21,w=220);break
    width=1140/len(names)
    for i,name in enumerate(names):
        x=30+width*i
        g.setFillColor(HexColor(colors[name]));g.rect(x,26,23,12,fill=1,stroke=0)
        label(x+34,24,name or "미배정",20,colors[name],True,width-45)
    g.showPage();g.save()
    with pymupdf.open(folder/"rail.pdf") as doc:
        doc[0].get_pixmap(matrix=pymupdf.Matrix(3.2,3.2),alpha=False).save(folder/"rail.png")
    return len(bounds)-len(labels)

def brief(s,title):
    import hj_stage7
    r=s["rail"];summary=s["lot_summary"]
    paths={v["path"] for v in s["rail_segments"]}
    ignored=[v for v in s["lot_issues"] if v["issue"]=="UNMAPPED"]
    refs=s["summary"].get("references",{})
    totals=[]
    for unit in ("m","㎡"):
        checks=[v for v in s.get("split_checks",[]) if v["unit"]==unit]
        if checks:
            totals.append(dict(unit=unit,**{k:math.fsum(v[k] for v in checks) for k in ("original","assigned","outside","border")}))
    return dict(**hj_stage7.report(s),title=title,ourTerms=[x for x in s.get("finance_lines",[]) if x["name"]==s["finance_summary"]["ours"]["name"]],consortium=s.get("finance_summary"),members=s.get("member_totals",[]),
                checks_design=s.get("standards"),design_flags=[v for v in s.get("standard_rows",[]) if v["status"]!="충족"],
                read_count=len(s.get("applied_cells",[])),allocation=summary,checks=totals,profile=s.get("profile"),transitions=s.get("transitions",[]),
                budget=s.get("budget"),finance=s.get("budget_lots",[]),scenarios=s.get("scenarios",[]),drawing=s["drawing"],time=s["time"],rail=r,alignment=s["rail_lots"],lots=s["lots"],
                scale=summary["scale"],ref=refs,unmapped=len(ignored),unmapped_rail=sum(v["path"] in paths for v in ignored),
                issues=summary["issues"],unused=len(summary["unused_rules"]),assigned=summary["assigned"],
                reference_issues=summary["reference_issues"],reference_mode=summary["references"],
                sources=dict(Counter(v["source"] for v in s["lot_items"])),
                scope=s["scope"],filtered=bool(s["options"].get("layers") or s["options"].get("box")),
                segments=[{k:r[k] for k in ("index","from_m","to_m","length_m","turn","radius_m","heading_change_deg")} for r in s["rail_segments"]])

def generate(c,s,a,prepared=None,assets=None,destination=None):
    if prepared is None:
        c.require("rail" in s and s.get("lots"),"REVIEW","같은 분석에서 공구 물량과 노선을 먼저 확정하세요.")
        data=brief(s,a["title"])
        data["company_form"]=a.get("company_form",False)
    else:data=prepared
    if data.get("company_form"):
        c.require(data.get("cash_summary") and data.get("bid_summary"),"FORM_DATA","회사 양식은 현금흐름 및 투찰 분석 후 생성하세요.")
    c.require(len(data["members"])<=6 and len(data["design_flags"])<=70,"REVIEW_SIZE","보고서 한도는 구성사 6개, 설계 확인 항목 70건입니다. Excel을 사용하세요.")
    c.require(len(data["finance"])<=6 and len(data["transitions"])<=60,"REVIEW_SIZE","손익은 공구 6개, 완화곡선은 60개까지 지원합니다.")
    c.require(len(data["alignment"])<=6 and len(data["lots"])<=60 and len(data["segments"])<=120 and
              sum(len(v["structures"]) for v in data["alignment"])<=60,"REVIEW_SIZE","보고서 한도는 공구 6개, 물량·구조물 각 60행, 선형 120구간입니다. 범위를 좁히거나 Excel로 출력하세요.")
    home=Path(__file__).resolve().parent;node=hj_reports.RUNTIME
    exe=node/"bin/node.exe"
    c.require(exe.is_file() and (home/"node_modules").exists() and (home/"node_modules").samefile(node/"node_modules"),
              "RUNTIME","Codex 로컬 Node 모듈 연결을 확인하세요.")
    base=Path.home()/"Documents/ZWCAD_MCP/Reports"
    c.require(base.resolve().is_relative_to(Path.home().resolve()),"PATH","보고서 폴더를 확인하세요.")
    base.mkdir(exist_ok=True,parents=True)
    folder=destination or base/(c.now().strftime("%Y%m%d_%H%M%S_")+c.new_id()[:12])
    import pymupdf
    with tempfile.TemporaryDirectory(dir=base) as temp:
        td=Path(temp)
        files=["review.pptx","review.pdf"]
        if assets:
            omitted=data.get("omitted_labels",0)
            for name in (["rail.png","profile.png"] if data.get("profile") else ["rail.png"]):
                shutil.copyfile(assets/name,td/name)
        else:
            omitted=draw_route(s,td)
            data["omitted_labels"]=omitted
            files.extend(["rail.pdf","rail.png"])
            if data["profile"]:
                import hj_profile_plot
                hj_profile_plot.draw(s,td)
                files.extend(["profile.pdf","profile.png"])
        env={k:v for k,v in os.environ.items() if k.upper() in ("SYSTEMROOT","WINDIR","USERPROFILE","TEMP","TMP","LOCALAPPDATA","APPDATA")}
        cmd=[str(exe),str(home/"hj_review.mjs")]
        try:
            result=subprocess.run(cmd,cwd=td,input=json.dumps(data,allow_nan=False).encode(),capture_output=True,
                                  env=env,shell=False,creationflags=subprocess.CREATE_NO_WINDOW,timeout=95)
        except subprocess.TimeoutExpired:raise c.Issue("REVIEW_TIMEOUT","보고서 생성 시간 초과. 구간을 나누세요.")
        c.require(result.returncode==0 and (td/"review.pptx").is_file(),"REVIEW_EXPORT","PowerPoint 생성 실패. 글꼴, 표 길이, 로컬 Node 설치를 확인하세요.")
        with zipfile.ZipFile(td/"review.pptx") as package:
            c.require(package.testzip() is None,"PACKAGE","손상된 PowerPoint입니다.")
            slides=sum(f.startswith("ppt/slides/slide") and f.endswith(".xml") for f in package.namelist())
        images=sorted(td.glob("page-*.png"))
        c.require(len(images)==slides and slides>1,"PREVIEW","보고서 페이지 검증 실패")
        with pymupdf.open() as doc:
            for im in images:
                page=doc.new_page(width=960,height=540)
                page.insert_image(page.rect,filename=str(im))
            doc.save(td/"review.pdf",deflate=True)
        if data.get("company_form"):
            import hj_committee
            hj_committee.export(c,data,td)
            files.extend(["committee.pptx","committee.pdf"])
        folder.mkdir(exist_ok=False)
        for f in files:shutil.copyfile(td/f,folder/f)
    return dict(folder=folder.relative_to(Path.home()).as_posix(),files=sorted(f.name for f in folder.iterdir()),slides=slides,
                omitted_boundary_labels=omitted,as_of=data["time"],note="편집 가능한 표와 평면도 이미지. 검토 PDF는 슬라이드 미리보기입니다. 공구·노선 집계는 별도 검토하세요.")

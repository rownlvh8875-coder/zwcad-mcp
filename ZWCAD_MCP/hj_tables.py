"""Recognize tagged CAD cells and axis-aligned TEXT grids, preserving original evidence."""
import math,re,unicodedata
from collections import defaultdict
from copy import deepcopy

FIELDS={"vertical":("station_m","elevation_m","curve_m"),
        "transitions":("from_m","to_m","start_radius_m","end_radius_m"),
        "cant":("station_m","cant_mm")}
LABELS={"vertical":"종단선형표","transitions":"완화곡선표","cant":"캔트표"}
HEADERS={
 "station_m":"측점|측점m|누가거리|누가거리m|정거장거리|sta|station|chainage|ch|거리정",
 "elevation_m":"교점고|교점고m|종단교점고|계획고|계획고m|표고|표고m|elevation|pviel|el|계획높이",
 "curve_m":"종곡선장|종곡선장m|종곡선길이|종곡선길이m|vcl|vclm|vclength",
 "from_m":"시점|시점m|시점측점|시작측점|시점측점m|from|start|ts",
 "to_m":"종점|종점m|종점측점|종료측점|종점측점m|to|end|sc",
 "start_radius_m":"시작반경|시작반경m|시점반경|시점반경m|시점곡선반경|r1|r1m|r시점",
 "end_radius_m":"끝반경|끝반경m|종점반경|종점반경m|종료반경|종점곡선반경|r2|r2m|r종점",
 "cant_mm":"캔트|설정캔트|설정캔트mm|캔트mm|cant|cantmm|부설캔트|실캔트|cmm"}
HEAD={name:key for key,names in HEADERS.items() for name in names.split("|")}
def norm(t):
    t=unicodedata.normalize("NFKC",str(t)).replace("−","-").replace("–","-")
    return re.sub(r"\\[A-Za-z][^;{}]*;","",t).strip(" {}").strip()
def header(t):return HEAD.get(re.sub(r"[\s.\[\]()_]+","",norm(t).casefold()))
def number(text,f):
    v=norm(text)
    if f in ("station_m","from_m","to_m"):
        v=re.sub(r"^(STA\.?|CH\.?|KM)\s*","",v,flags=re.I)
        m=re.fullmatch(r"(\d+)\s*(?:\+|[Kk])\s*(\d{1,3}(?:\.\d+)?)\s*m?",v)
        if m:return int(m[1])*1000+float(m[2])
    if f.endswith("radius_m") and v.upper() in ("∞","직선","TAN","INF"):return 0.
    unit="mm" if f=="cant_mm" else "m"
    v=re.sub(r"(?i)\s*"+unit+"$","",v)
    if not re.fullmatch(r"[+-]?(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?",v):raise ValueError
    n=float(v.replace(",",""))
    if not math.isfinite(n) or abs(n)>1e9:raise ValueError
    return n

def capture(c,e,r):
    try:
        h,w=int(e.Rows),int(e.Columns)
        if h<=0 or w<=0 or h*w>6000:raise ValueError
        cells=[]
        for i in range(h):
            row=[]
            for j in range(w):
                raw=str(e.GetText(i,j) or "")
                if len(raw)>512:raise ValueError
                row.append(raw)
            cells.append(row)
        r["cad_cells"]=cells
    except Exception:r["table_error"]=True

def identify(row):
    keys=defaultdict(list)
    for i,cell in enumerate(row):
        key=header(cell[0])
        if key:keys[key].append(i)
    for name,fields in FIELDS.items():
        if all(k in keys for k in fields):
            if any(len(keys[k])!=1 for k in fields):raise ValueError
            return name,{k:keys[k][0] for k in fields}

def read(c,s,a):
    layers={v.casefold() for v in a.get("layers",[])}
    groups=defaultdict(list);blocks=[];candidates={};evidence=[];warnings=[]
    def warn(loc,msg):warnings.append(dict(location=loc,reason=msg))
    for r in s["rows"]:
        if layers and r["layer"].casefold() not in layers:continue
        h=r["handle"]
        if r.get("table_error"):warn(h,"표를 읽지 못했거나 셀 수 한도 초과")
        if "cad_cells" in r:
            grid=[[(t,f"{h}/R{i+1}C{j+1}",j) for j,t in enumerate(row)] for i,row in enumerate(r["cad_cells"])]
            blocks.append((h,grid,True))
        if r["kind"] in ("text","mtext") and r.get("InsertionPoint"):
            if abs(math.remainder(r.get("Rotation") or 0,math.tau))>1e-5:
                if header(r.get("TextString","")):warn(h,"회전 표 머리글")
                continue
            x,y=r["InsertionPoint"][:2]
            groups[r["layer"]].append((x,y,r["TextString"],h,float(r.get("Height") or 0)))
    for name,values in groups.items():
        c.require(len(values)<=30000,"SIZE","설계표 레이어만 선택하세요.")
        rows=[]
        for x,y,t,h,height in sorted(values,key=lambda v:(-v[1],v[0])):
            tol=a.get("row_tolerance",max(1e-7,height*.4))
            if not rows or abs(rows[-1][0]-y)>tol:rows.append((y,[]))
            rows[-1][1].append((t,h,x))
        blocks.append((name,[sorted(row,key=lambda v:v[2]) for _,row in rows],False))
    for loc,grid,native in blocks:
        for j,head in enumerate(grid):
            try:info=identify(head)
            except ValueError:warn(loc,"같은 행에 중복 머리글이 있습니다. 표별 레이어를 선택하세요.");continue
            if not info:continue
            name,cols=info;values=[]
            if name in candidates:warn(loc,LABELS[name]+" 중복");continue
            gap=min((b[2]-p[2] for p,b in zip(head,head[1:])),default=0.)
            if gap<=0:warn(loc,"열 좌표 중복");continue
            for row in grid[j+1:]:
                if any(header(x[0]) for x in row):break
                picked={};failed=False
                for k,i in cols.items():
                    hits=[x for x in row if abs(x[2]-head[i][2])<=gap*.48]
                    if len(hits)!=1 or not norm(hits[0][0]):failed=True;continue
                    picked[k]=hits[0]
                if not picked and not any(norm(x[0]) for x in row):continue
                if not native and len(row)==1 and any(v in row[0][0] for v in LABELS.values()):break
                if failed:warn(row[0][1] if row else loc,"누락 또는 중복 셀");break
                try:parsed={f:number(x[0],f) for f,x in picked.items()}
                except ValueError:warn(row[0][1],"숫자 형식 또는 단위 확인");break
                values.append(parsed)
                for f,(t,ref,_) in picked.items():
                    evidence.append(dict(table=LABELS[name],row=len(values),field=f,raw=t,value=parsed[f],source=ref,
                                         kind="TABLE" if native else "문자",location=loc))
            if len(values)<(1 if name=="transitions" else 2):warn(loc,LABELS[name]+" 데이터 부족")
            candidates[name]=values
    for k in FIELDS:
        if k not in candidates:warn(LABELS[k],"머리글을 찾지 못했습니다.")
    c.require(len(evidence)<15000 and len(warnings)<3000,"SIZE","표 범위를 좁혀 주세요.")
    token=c.new_id() if not warnings else None
    s.update(table_rows=evidence,table_issues=warnings,table_candidate=candidates,table_token=token)
    return dict(candidate=token,ready=bool(token),rows={k:len(v) for k,v in candidates.items()},cells=len(evidence),
                issues=len(warnings),note="table_rows의 셀 원문과 출처를 대조한 뒤 apply를 실행하세요. 판독만으로 기존 분석을 변경하지 않습니다.")

def apply(c,s,a):
    import hj_stage5
    from jsonschema import Draft202012Validator
    c.require(s.get("table_token") and s["table_token"]==a.get("candidate") and a.get("confirmed"),"TABLE","판독 후보와 확인 여부를 점검하세요.")
    c.require("rail" in s and "speed_kmh" in a and "cant_factor" in a,"PROFILE","본선과 속도 및 계수를 확인하세요.")
    values=deepcopy(s["table_candidate"]);end=s["rail"]["end_m"]
    tol=a.get("station_tolerance_m",.001)
    for key in ("vertical","cant"):
        for idx,d in [(0,s["rail"]["origin_m"]),(-1,end)]:
            if abs(values[key][idx]["station_m"]-d)<=tol:values[key][idx]["station_m"]=d
    opts=dict(**values,basis="도면 설계표 판독",speed_kmh=a["speed_kmh"],cant_factor=a["cant_factor"],snapshot=a["snapshot"],drawing_id=a["drawing_id"])
    c.require(Draft202012Validator(c.BY_NAME["zwcad_profile"]["inputSchema"]).is_valid(opts),"PROFILE","표의 수치 범위 또는 행 수를 확인하세요.")
    result=hj_stage5.analyze(c,"profile",s,opts)
    s["applied_cells"]=deepcopy(s["table_rows"])
    return dict(result,verified_cells=len(s["applied_cells"]),endpoint_tolerance_m=tol)

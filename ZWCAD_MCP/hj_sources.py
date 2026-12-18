"""Bounded, read-only tender and cost imports under a dedicated local input root."""
import hashlib,io,math,posixpath,re,zipfile,zlib,unicodedata
from pathlib import Path
from decimal import Decimal as D
from xml.etree import ElementTree as ET

ROOT=Path.home()/"Documents/ZWCAD_MCP/Inputs"
DOCS=(".pdf",".docx",".hwpx",".hwp")
def require(b,msg="source"):
    if not b:raise ValueError(msg)
def read_file(key,stem,extensions):
    require(re.fullmatch("[A-Za-z0-9_-]{1,48}",key))
    d=ROOT/key
    require(d.resolve()==d.absolute() and d.is_dir() and not d.is_junction())
    items=[d/(stem+x) for x in extensions if (d/(stem+x)).is_file()]
    require(len(items)==1)
    p=items[0]
    require(p.resolve()==p.absolute() and not p.is_symlink() and p.stat().st_nlink==1 and 0<p.stat().st_size<=50000000)
    raw=p.read_bytes()
    return p.name,raw,hashlib.sha256(raw).hexdigest()
def files(key,items):
    return [read_file(key,k,ext) for k,ext in items]
def hashes(rows):return {k:h for k,_,h in rows}
def package(raw):
    z=zipfile.ZipFile(io.BytesIO(raw))
    require(len(z.namelist())==len(set(z.namelist()))<=4500 and sum(v.file_size for v in z.infolist())<=150000000)
    return z
def xml(z,n):
    b=z.read(n)
    require(not any(x in b for x in (b"\0",b"<!DOCTYPE",b"<!ENTITY")))
    return ET.fromstring(b)
def paragraphs(name,raw):
    if name.endswith(".pdf"):
        import pymupdf
        with pymupdf.open(stream=raw,filetype="pdf") as doc:
            require(not doc.needs_pass and 0<len(doc)<=1000)
            for i,p in enumerate(doc,1):
                yield f"p.{i}",p.get_text(sort=True)
    elif name.endswith(".hwp"):
        import olefile
        with olefile.OleFileIO(io.BytesIO(raw)) as obj:
            h=obj.openstream("FileHeader").read()
            require(h.startswith(b"HWP Document File") and not h[36]&6)
            names=sorted([v for v in obj.listdir() if v[0]=="BodyText" and re.fullmatch("Section[0-9]+",v[-1])],key=lambda v:int(v[-1][7:]))
            total=0
            for n in names:
                b=obj.openstream(n).read()
                if h[36]&1:
                    dec=zlib.decompressobj(-15);b=dec.decompress(b,16000000)
                    require(dec.eof)
                total+=len(b);require(total<=65000000)
                i=j=0
                while i+4<=len(b):
                    head=int.from_bytes(b[i:i+4],"little");i+=4;size=head>>20
                    if size==4095:size=int.from_bytes(b[i:i+4],"little");i+=4
                    require(i+size<=len(b))
                    if head&1023==67:
                        j+=1;t=b[i:i+size].decode("utf-16le",errors="replace")
                        t=re.sub(r"[\x01-\x09\x0b\x0c\x0e-\x17].{7}"," ",t,flags=re.S)
                        yield n[-1]+f"/문단{j}",re.sub(r"[\x00-\x1f]"," ",t)
                    i+=size
    else:
        with package(raw) as z:
            sections=["word/document.xml"] if name.endswith(".docx") else sorted([n for n in z.namelist() if re.fullmatch(r"Contents/section\d+\.xml",n)],key=lambda n:int(re.search(r"\d+",n)[0]))
            for n in sections:
                root=xml(z,n)
                for i,r in enumerate(root.findall(".//{*}tr"),1):
                    cells=["".join(x.text or "" for x in tc.findall(".//{*}t")) for tc in r.findall("{*}tc")]
                    if cells:yield f"{Path(n).stem}/표행{i}"," | ".join(cells)
                for j,p in enumerate(root.findall(".//{*}p"),1):
                    if not p.findall(".//{*}tbl"):yield f"{Path(n).stem}/문단{j}","".join(x.text or "" for x in p.findall(".//{*}t"))
AGENCIES={"KR":"국가철도공단","PPS":"조달청","EX":"한국도로공사","LH":"한국토지주택공사"}
METHODS={"weighted":"가중치기준|가중치방식|기술가격가중","qualification":"적격심사|낙찰적격","comprehensive":"종합심사낙찰제|종합심사제|종심제"}
TERMS={"사업명":"입찰공고명|공사명|사업명|입찰건명","공고번호":"공고번호|입찰공고번호","공고일":"공고일|공고일자",
 "발주기관":"발주기관|수요기관|발주처|공고기관|계약담당기관","심사방식":"낙찰자결정방법|낙찰방식|낙찰자결정|평가방식",
 "기준판":"적용기준|심사기준|평가기준|적용규정","기준금액":"예정가격|기초금액|추정금액|추정가격|공사예산",
 "마감":"입찰서제출마감|입찰마감|입찰서접수마감|가격입찰서제출|입찰일시","공사기간":"공사기간|공사기한|공사예정기간",
 "공동수급":"공동수급|공동계약|공동이행|분담이행|혼합방식","참여자격":"입찰참가자격|지역의무|실적제한|면허",
 "원가":"순공사원가|보험료|법정경비","기성":"기성금|기성대가|선급금|유보금","물가":"물가변동|에스컬레이션",
 "기타조건":"지체상금|보증금|공사손해보험|안전관리|설계보상|공사비상한"}
NUMERIC={"floor_pct":"낙찰하한율|투찰하한율","min_share_pct":"최소(?:참여|출자|지분)(?:지분)?(?:율|비율)|구성원최소지분",
 "design_weight":"설계(?:점수|평가)?(?:가중치|배점|비중)|기술(?:점수|평가)?(?:가중치|배점|비중)",
 "price_weight":"(?:입찰)?가격(?:점수|평가)?(?:가중치|배점|비중)","pass_score":"적격통과점수|통과점수|종합평점|통과기준점수",
 "max_members":"구성원수|구성원은|구성원수를|최대구성원수"}
def tender(c,s,a):
    sources=files(a["key"],[("notice",DOCS),("guide",DOCS)])
    evidence=[];found={};warnings=[];seen=set()
    def put(k,v,loc,raw):
        k1=(k,str(v),loc,raw[:220])
        if k1 in seen:return
        seen.add(k1);found.setdefault(k,set()).add(v)
        evidence.append(dict(field=k,value=v,location=loc,raw=raw[:360]))
        require(len(evidence)<12000)
    for name,raw,_ in sources:
        count=0;size=0
        for loc,part in paragraphs(name,raw):
            size+=len(part);require(size<20000000)
            if not part.strip() and name.endswith(".pdf"):warnings.append(name+" "+loc+" 문자 없음")
            for i,txt in enumerate(part.splitlines(),1):
                if not txt.strip():continue
                count+=1;where=f"{name} {loc}:{i}"
                line=re.sub(r"[\s|·]","",unicodedata.normalize("NFKC",txt))
                if not line:continue
                for k,pattern in TERMS.items():
                    m=re.search(pattern,line)
                    if m:put(k,line[m.start():m.start()+115],where,txt)
                for k,pat in NUMERIC.items():
                    v=re.search("(?:"+pat+r")\(?%?\)?[:=]?(?:은|는|각각|각)?(\d+(?:\.\d+)?)(?:%|점|개사|인|개업체|이상|이내|$)",line)
                    if v:put(k,float(v[1]),where,txt)
                for k,agency in AGENCIES.items():
                    if agency in line or (k=="LH" and re.search(r"발주(?:처|기관):?LH",line,re.I)):
                        put("agency",k,where,txt)
                for k,method in METHODS.items():
                    if re.search(method,line):put("method",k,where,txt)
                if "공동이행" in line:put("joint","공동이행",where,txt)
                if "분담이행" in line:put("joint","분담이행",where,txt)
        if count==0:warnings.append(name+" 추출 불가. 원문 또는 OCR 필요")
    conflicts={k:sorted(v) for k,v in found.items() if len(v)>1 and k in {*NUMERIC,"agency","method","joint"}}
    hints={k:next(iter(v)) for k,v in found.items() if len(v)==1 and k in {*NUMERIC,"agency","method","joint"}}
    ref=dict(key=a["key"],hashes=hashes(sources),candidate=c.new_id(),hints=hints,conflicts=conflicts,warnings=warnings[:50],rows=len(evidence))
    from hj_stage8 import clear
    clear(s,"tender");s.update(tender=ref,tender_rows=evidence)
    return ref
def current(s):
    for k,fields in (("tender",[("notice",DOCS),("guide",DOCS)]),("cost_ref",[("design",(".xlsx",)),("cost",(".xlsx",))])):
        if k in s and hashes(files(s[k]["key"],fields))!=s[k]["hashes"]:return False
    return True

HEADERS={
 "lot":"공구|공구명|구간","item":"공종|품명|공종명|항목|세부공종","unit":"단위","quantity":"수량|설계수량|설계물량",
 "price_won":"도급단가|단가|설계단가|계약단가","direct_won":"실행단가|원가단가|실행원가단가|직접단가",
 "indirect_pct":"간접비율|간접률|간접비요율","fixed_won":"고정비|공구고정비","source":"구분|산출원|물량구분"}
def header(v):
    h=re.sub(r"[\s()\[\]원%]","",str(v))
    return next((k for k,p in HEADERS.items() if h in re.sub("원","",p).split("|")),None)
def number(v,integral=True):
    t=str(v).strip()
    require(re.fullmatch(r"(?:\d+|\d{1,3}(?:,\d{3})+)(?:\.\d+)?",t))
    x=D(t.replace(",",""));require(x.is_finite() and 0<=x<=10**13)
    if integral:require(x==int(x));return int(x)
    return float(x)
def books(data,design,cache=False):
    import openpyxl
    with package(data) as z:
        require(not any(any(k in n.lower() for k in ("vbaproject","externallinks/","connections.xml","querytables/","macrosheets/")) for n in z.namelist()))
        for n in z.namelist():
            if re.fullmatch(r"xl/worksheets/sheet\d+.xml",n):
                require(z.getinfo(n).file_size<=30000000)
                # Formula caches are opt-in after the operator verifies a recalculated copy.
    wb=openpyxl.load_workbook(io.BytesIO(data),read_only=True,data_only=cache,keep_links=False)
    needed={"lot","item","unit"}|({"price_won","quantity"} if design else {"direct_won","indirect_pct","fixed_won"})
    results={}
    try:
        for sh in wb.worksheets:
            if sh.sheet_state!="visible":continue
            cols={};require((sh.max_row or 1)<=50000 and (sh.max_column or 1)<=500)
            for i,row in enumerate(sh.iter_rows(max_col=min(150,sh.max_column or 150)),1):
                require(i<=50000)
                if not cols:
                    if i>50:break
                    pairs=[(header(v.value),j) for j,v in enumerate(row) if v.value is not None and header(v.value)]
                    if not needed<=set(dict(pairs)):continue
                    require(len(pairs)==len(dict(pairs)));cols=dict(pairs);continue
                if all(row[cols[k]].value is None for k in needed):continue
                if any(str(row[cols[k]].value).replace(" ","") in ("합계","소계","총계") for k in ("lot","item")):continue
                cells={k:row[j] for k,j in cols.items()}
                require(all(cells[k].value is not None and cells[k].data_type not in ("f","e","b") for k in needed))
                def text(k):return str(cells[k].value).strip()
                unit=text("unit").replace("m²","㎡").replace("m2","㎡")
                key=(text("lot"),text("item"),unit)
                require(all(key) and key not in results and all(len(q)<=60 for q in key))
                obj={"ref":sh.title+"!"+",".join(cells[k].coordinate for k in sorted(needed))}
                if design:obj.update(quantity=number(text("quantity"),False),price_won=number(text("price_won")))
                else:
                    rate=cells["indirect_pct"]
                    pct=number(str(rate.value).rstrip("%"),False)
                    if "%" in rate.number_format and isinstance(rate.value,(float,int)):pct=float(D(str(pct))*100)
                    require(pct<=100)
                    obj.update(direct_won=number(text("direct_won")),indirect_pct=pct,fixed_won=number(text("fixed_won")))
                results[key]=obj
                require(len(results)<=5000)
    finally:wb.close()
    require(results)
    return results

def costs(c,s,a):
    import hj_stage5
    from hj_stage8 import clear
    c.require(s.get("lots"),"QUANTITIES","먼저 도면 물량을 공구별로 확정하세요.")
    key=a["key"];raw=files(key,[("design",(".xlsx",)),("cost",(".xlsx",))])
    if a["action"]=="apply":
        prior=s.get("cost_ref",{})
        c.require(prior.get("candidate") and prior["candidate"]==a.get("candidate") and prior["hashes"]==hashes(raw) and prior["key"]==key and a.get("confirmed") and a.get("ex_vat"),"STALE","두 내역과 부가세 기준을 다시 대조하세요.")
        c.require(a.get("scenario") and a.get("basis","").strip(),"COST_INPUT","단가 근거와 시나리오를 지정하세요.")
        c.require(not prior["issues"],"COST_MISMATCH","수량·공종·단위 또는 간접비 불일치를 먼저 해소하세요.")
        import jsonschema
        args=dict(s["cost_args"],scenario=a.get("scenario","example"),confirmed=True,ex_vat=True,basis=a.get("basis",""))
        check=dict(args,snapshot=a["snapshot"],drawing_id=a["drawing_id"])
        c.require(jsonschema.Draft202012Validator(c.BY_NAME["zwcad_budget"]["inputSchema"]).is_valid(check),"COST_INPUT","단가·공구 수와 근거를 확인하세요.")
        summary=hj_stage5.analyze(c,"budget",s,args)
        prior["applied"]=True;s["cost_ref"]=prior
        return summary
    cache=a.get("recalculated",False)
    design,cost=[books(b,i==0,cache) for i,(_,b,_) in enumerate(raw)]
    cad=[((r["lot"],r["item"],r["unit"]),r["total"],"quantity") for r in s["lots"]]
    if a.get("structures"):
        c.require(s.get("rail_lots"),"RAIL","구조물 연장을 대조할 본선이 필요합니다.")
        cad.extend(((lot["lot"],v["name"],"m"),v["length_m"],"structure") for lot in s["rail_lots"] for v in lot["structures"])
    quantities={k:(v,n) for k,v,n in cad}
    c.require(len(cad)==len(quantities),"DUPLICATE","중복된 공구·공종·단위를 확인하세요.")
    diff=[];rates=[];over={};issues=0
    for k in sorted(set(design)|set(cost)|set(quantities)):
        lot,item,unit=k;d=design.get(k,{});v=cost.get(k,{});q,source=quantities.get(k,(None,None))
        reason="일치"
        if not d or not v or q is None:reason="원가·설계·도면 중 누락"
        elif abs(q-d["quantity"])>a.get("tolerance",.000001):reason="수량 차이"
        else:
            z=dict(lot=lot,indirect_pct=v["indirect_pct"],fixed_won=v["fixed_won"])
            if over.setdefault(lot,z)!=z:reason="공구 고정비·간접비율 불일치"
            rates.append(dict(lot=lot,item=item,unit=unit,source=source,price_won=d["price_won"],direct_won=v["direct_won"]))
        issues+=int(reason!="일치")
        diff.append(dict(lot=lot,item=item,unit=unit,cad=q,design=d.get("quantity"),price=d.get("price_won"),direct=v.get("direct_won"),
                         design_ref=d.get("ref"),cost_ref=v.get("ref"),result=reason))
    ref=dict(candidate=c.new_id(),hashes=hashes(raw),rows=len(diff),issues=issues,key=key,applied=False,recalculated=cache)
    clear(s,"costs")
    s.update(cost_ref=ref,cost_rows=diff,cost_args=dict(rates=rates,overheads=list(over.values()),include_structures=a.get("structures",False),cost_changes_pct=[-5,5,10]))
    return ref

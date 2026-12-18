"""Fixed-format local exports. CAD names never select a file or a process."""
import csv,os,json,subprocess,re,tempfile
from pathlib import Path

RUNTIME=Path.home()/".cache/codex-runtimes/codex-primary-runtime/dependencies/node"
def setup_excel(folder):
    import _winapi
    link=folder/"node_modules"; src=RUNTIME/"node_modules"
    if not (src/"@oai/artifact-tool").is_dir():return False
    if not link.exists():_winapi.CreateJunction(str(src),str(link))
    if not link.samefile(src):raise ValueError("Unexpected module root")
    return True

def clean(x):
    if not isinstance(x,str):return x
    x=re.sub(r"[\x00-\x08\x0b-\x1f]"," ",x)
    return "'"+x if x.lstrip().startswith(("=","+","-","@")) else x

def data(s):
    issues={}
    for p in s["problems"]:issues.setdefault(p["handle"],[]).append(p["issue"])
    rows=[]
    for r in sorted(s["rows"],key=lambda r:r["layer"]):
        point=next((r.get(k) for k in ("StartPoint","Center","InsertionPoint","TextPosition","coordinates") if r.get(k)),[None,None])
        rows.append([r["layer"],r["handle"],r["kind"],r.get("length"),r.get("area"),r.get("Measurement"),
            r.get("structure"),r.get("TextString") or r.get("TextOverride") or r.get("EffectiveName") or r.get("Name"),
            point[0],point[1],", ".join(issues.get(r["handle"],[]))])
    tables=[dict(name="객체",header=["레이어","핸들","객체 유형","길이","면적","치수값","구조물 분류","문자 또는 블록명","기준 X","기준 Y","확인 사항"],rows=rows)]
    for key,field,name in (("layers","layer","레이어"),("structures","structure","구조물")):
        if s[key]:
            tables.append(dict(name=name,header=[name,"객체 수","길이 합계","면적 합계","길이 측정 수","면적 측정 수","미산출 수","측정 오류 수"],
                rows=[[r[field],r["count"],r["length"],r["area"],r["length_count"],r["area_count"],r["unmeasured"],r["measurement_errors"]] for r in s[key]]))
    if s.get("areas"):
        tables.insert(1,dict(name="순면적",header=["구역","단순합","겹침","합집합","실공제","외부 공제구역","순면적","㎡","평","m/원단위","㎡/평","포함 핸들","공제 핸들","고도"],
            note="원단위² 기준   /   순면적 = 합집합 − 실공제   /   경계 밖은 미공제   /   환산값은 확인된 계수만 적용",
            rows=[[v["name"],v["gross"],v["overlap"],v["union"],v["deduction"],v["outside"],v["net"],v.get("net_sqm"),v.get("net_pyeong"),
                   v.get("conversion",{}).get("metres_per_unit"),v.get("conversion",{}).get("sqm_per_pyeong"),", ".join(v["include"]),", ".join(v["exclude"]),v["elevation"]] for v in s["areas"].values()]))
    if s.get("profiles"):
        tables.append(dict(name="측점",header=["노선","핸들","측점","누적거리","원구간","선형","중심 X","중심 Y","고도 Z","접선각 °","이격","이격 X","이격 Y","방향","간격"],
            note="WCS 원단위   /   접선각은 +X 기준 반시계   /   왼쪽 이격이 양수   /   꺾임점은 다음 구간 기준   /   종점 포함",
            rows=[[v["name"],v["handle"],p["station"],p["distance"],p["segment"],"직선" if p["shape"]=="line" else "원호",p["x"],p["y"],p["z"],
                   p["heading_deg"],v["lateral"],p["offset_x"],p["offset_y"],"역방향" if v["reverse"] else "정방향",v["interval"]]
                  for v in s["profiles"].values() for p in v["points"]]))
    if "diff" in s:
        d=s["diff"]
        if d.get("area_delta"):
            tables.insert(2,dict(name="순면적 증감",header=["변경 전 구역","변경 후 구역","합집합 증감","실공제 증감","이전 순면적","이후 순면적","순면적 증감","이전 ㎡","이후 ㎡","증감 ㎡","증감 평"],
                note="명시한 구역 쌍의 원단위²와 환산값   /   순면적 증감 = 합집합 증감 − 실공제 증감   /   증감은 변경 후 − 변경 전",
                rows=[[r.get(k) for k in ("before_name","after_name","union_delta","deduction_delta","before_net","after_net","net_delta","before_net_sqm","after_net_sqm","net_sqm_delta","net_pyeong_delta")] for r in d["area_delta"]]))
        tables.extend([dict(name="증감",header=["레이어","변경 전 수","변경 후 수","수량 증감","이전 길이","이후 길이","길이 증감","이전 면적","이후 면적","면적 증감"],
            rows=[[r[k] for k in ("layer","before_count","after_count","count_delta","before_length","after_length","length_delta","before_area","after_area","area_delta")] for r in d["delta"]]),
            dict(name="변경",header=["이전 핸들","이후 핸들","구분","변경 전 레이어","변경 후 레이어","변경 속성","비교 기준"],
                note="형상 비교에서 이동·형상 변화는 삭제 및 추가 후보로 분리. 중복 후보와 미지원 객체는 개별 확인." if d["method"]=="geometry" else "동일 계보 도면의 핸들과 추출 속성 비교",
                rows=[[r.get("before_handle",r["handle"] if r["before_layer"] else None),r.get("after_handle",r["handle"] if r["after_layer"] else None),
                       {"added":"추가","removed":"삭제","modified":"변경","unsupported":"미지원","ambiguous":"중복 후보"}[r["status"]],r["before_layer"],r["after_layer"],", ".join(r["fields"]),
                       "형상" if d["method"]=="geometry" else "핸들"] for r in d["changes"]])])
    import hj_ledgers
    hj_ledgers.add(s,tables)
    for t in tables:t["rows"]=[[clean(v) for v in row] for row in t["rows"]]
    return dict(tables=tables,source=clean(s["drawing"]),unit=s["unit"],time=s["time"],scope=s["scope"],
                previous=clean(s.get("diff",{}).get("before","")),filtered=bool(s["options"].get("box") or s["options"].get("layers")))

def excel(c,d,folder):
    home=Path(__file__).resolve().parent
    exe=RUNTIME/"bin/node.exe"
    c.require(exe.is_file() and (home/"node_modules").exists() and (home/"node_modules").samefile(RUNTIME/"node_modules"),
              "RUNTIME","Codex 로컬 Node 번들 확인 후 설치를 다시 실행하세요.")
    c.require(all(len(t["rows"])<=20000 for t in d["tables"]) and sum(len(t["rows"]) for t in d["tables"])<=50000 and all(len(x)<=32000 for t in d["tables"] for row in t["rows"] for x in row if isinstance(x,str)),
        "EXCEL_LIMIT","시트당 2만 행, 총 5만 행 및 셀당 32,000자까지 지원합니다. CSV를 사용하세요.")
    env={k:v for k,v in os.environ.items() if k.upper() in ("SYSTEMROOT","WINDIR","USERPROFILE","TEMP","TMP","LOCALAPPDATA","APPDATA")}
    cmd=[str(exe),str(home/"hj_excel.mjs")]
    with tempfile.TemporaryDirectory(dir=folder) as td:
        out=subprocess.run(cmd,cwd=td,input=json.dumps(d,allow_nan=False).encode(),shell=False,env=env,
                           capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW,timeout=85)
        file=Path(td)/"HJ.xlsx"
        c.require(out.returncode==0 and file.is_file(),"EXCEL","엑셀 내보내기 실패. 해당 폴더의 파일은 사용하지 마세요.")
        file.rename(folder/"HJ.xlsx")
def export(c,s,a,previous):
    fm=set(a["formats"])
    c.require(s["rows"],"EMPTY","객체가 없습니다.")
    if "takeoff" in fm:
        c.require(a.get("area_name") in s.get("areas",{}) and ("route_name" not in a or a["route_name"] in s.get("profiles",{})),
                  "NAME","현재 분석에서 계산한 순면적과 측점표 이름을 확인하세요.")
    c.require("changes" not in fm or previous and "diff" in s,"COMPARE","동일 세션에서 전후 도면을 비교하세요.")
    base=Path.home()/"Documents/ZWCAD_MCP/Reports"
    c.require(base.resolve().is_relative_to(Path.home().resolve()),"PATH","내보내기 위치 확인 필요")
    folder=base/(c.now().strftime("%Y%m%d_%H%M%S_")+c.new_id()[:12])
    folder.mkdir(parents=True,exist_ok=False)
    out=[]
    if "takeoff" in fm:
        import hj_takeoff_map
        out.append(hj_takeoff_map.render(c,s,folder,a))
    if fm&{"csv","xlsx"}:
        d=data(s)
        if "csv" in fm:
            for t in d["tables"]:
                with (folder/(t["name"]+".csv")).open("x",encoding="utf-8-sig",newline="") as f:
                    w=csv.writer(f,quoting=csv.QUOTE_ALL);w.writerow(t["header"]+["도면","삽입 단위","기준 시각","범위"])
                    for row in t["rows"]:w.writerow(row+[d["source"],d["unit"],d["time"],"필터 적용" if d["filtered"] else d["scope"]])
        if "xlsx" in fm:excel(c,d,folder)
    for key in ("plan","changes"):
        if key in fm:
            import hj_map
            out.append(hj_map.render(c,s,folder,a,previous if key=="changes" else None))
    return dict(folder=folder.relative_to(Path.home()).as_posix(),files=sorted(f.name for f in folder.iterdir()),
                snapshot_time=s["time"],maps=out,note="레이어 및 구조물 단순합과 별도로 지정 경계만 순면적 반영. "+s["summary"]["basis"] if s.get("areas") else s["summary"]["basis"])

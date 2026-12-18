"""Stand-alone installer. No configuration tools are exposed over MCP."""
import sys, os, hashlib, tempfile, re
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent))
from ZWCAD_MCP_2026 import NAME, VERSION, Issue, require, arguments, js, now, check
def package(folder):
    items={p.name:p.read_bytes() for p in folder.glob("hj_*.py") if p.is_file()}
    items["ZWCAD_MCP_2026.py"]=(folder/"ZWCAD_MCP_2026.py").read_bytes()
    for name in ("hj_excel.mjs","hj_review.mjs"):
        if (folder/name).is_file():items[name]=(folder/name).read_bytes()
    return items
def digest(items):
    h=hashlib.sha256()
    for n,b in sorted(items.items()):
        h.update(n.encode("ascii")+b"\0"+hashlib.sha256(b).digest())
    return h.hexdigest()[:20]
def codex_home():
    p=Path(os.environ.get("CODEX_HOME") or Path.home()/".codex").expanduser()
    require(p.is_absolute() and p.is_dir(),"CONFIG","기존 Codex 설정 폴더를 찾을 수 없습니다.")
    return p

def settings(script):
    return dict(command=sys.executable,args=arguments(script),enabled=True,
                startup_timeout_sec=30,tool_timeout_sec=120,default_tools_approval_mode="writes")

def block(script):
    s="\n# ZWCAD MCP · managed v1\n[mcp_servers.zwcad]\n"
    for k,v in settings(script).items(): s+=k+" = "+js(v)+"\n"
    return (s+"# End ZWCAD MCP\n").encode("utf-8")

def parse(buf):
    import tomllib
    return tomllib.loads(buf.decode("utf-8-sig"))

def prepare(buf,script,remove=False):
    after=parse(buf)
    servers=after.setdefault("mcp_servers",{})
    config=settings(script)
    existing=servers.get(NAME)
    if remove:
        require(existing==config and buf.count(block(script))==1,"CONFLICT","직접 수정된 항목은 자동 제거하지 않습니다. 설정에서 zwcad만 제거하세요.")
        del servers[NAME]
        new=buf.replace(block(script),b"",1)
        if "mcp_servers" not in parse(new) and not servers: del after["mcp_servers"]
    else:
        if existing==config: return buf
        require(existing is None,"CONFLICT","이미 다른 zwcad 항목이 있습니다. 기존 설정은 그대로 두었습니다.")
        servers[NAME]=config
        new=buf+block(script)
    require(parse(new)==after,"CONFIG","기존 설정과 충돌해 변경하지 않았습니다.")
    return new

def update(root,source,remove=False):
    config=root/"config.toml"
    require(config.is_file() and not config.is_symlink(),"CONFIG","기존 config.toml 파일이 필요합니다.")
    original=config.read_bytes()
    files=package(source.parent)
    folder=root/"zwcad_mcp"
    require(folder.resolve().is_relative_to(root.resolve()),"CONFIG","서버 설치 폴더를 확인하세요.")
    dst=folder/("v8_"+digest(files))/"ZWCAD_MCP_2026.py"
    require(dst.resolve().is_relative_to(folder.resolve()),"PATH","설치 폴더 경로 확인")
    old=parse(original).get("mcp_servers",{}).get(NAME)
    buf=original
    if old and old!=settings(dst):
        args=old.get("args",[])
        require(len(args)==4 and not remove,"CONFLICT","다른 zwcad 등록은 변경하지 않습니다.")
        prior=Path(args[2])
        known=prior==folder/"server_627e4191ff005a7b.py" and hashlib.sha256(prior.read_bytes()).hexdigest()=="627e4191ff005a7b933e70d8d04e84deeb2ceccc5c8ad5f1acbe6ddfcf27e835"
        if prior.name=="ZWCAD_MCP_2026.py" and prior.parent.parent==folder:
            known=prior.parent.name in {p+digest(package(prior.parent)) for p in ("v2_","v3_","v4_","v5_","v6_","v7_","v8_")}
        require(known,"CONFLICT","다른 서버는 교체하지 않습니다.")
        buf=prepare(original,prior,True)
    replacement=prepare(buf,dst,remove)
    require(not dst.is_symlink(),"CONFIG","연결된 파일에는 설치하지 않습니다.")
    if not remove:
        dst.parent.mkdir(parents=True,exist_ok=True)
        for name,payload in files.items():
            f=dst.parent/name
            require(not f.is_symlink(),"PATH","연결 파일에는 설치하지 않습니다.")
            if not f.exists():
                with f.open("xb") as stream: stream.write(payload)
        require(package(dst.parent)==files,"DIGEST","설치 파일 검증 실패")
        if "hj_excel.mjs" in files:
            from hj_reports import setup_excel
            setup_excel(dst.parent)
        report=check(dst)
    else: report={"checked_at":now().isoformat(timespec="seconds")}
    if replacement!=original:
        stamp=now().strftime("%Y%m%d_%H%M%S_%f")
        backup=root/f"config.toml.zwcad-{stamp}.bak"
        with backup.open("xb") as stream: stream.write(original)
        require(backup.read_bytes()==original,"BACKUP","기존 설정 백업 검증 실패")
        with tempfile.NamedTemporaryFile(dir=root,prefix=".zwcad-",suffix=".tmp",delete=False) as tmp:
            path=Path(tmp.name)
            tmp.write(replacement); tmp.flush(); os.fsync(tmp.fileno())
        try:
            require(path.read_bytes()==replacement and config.read_bytes()==original,"RACE","등록 중 기존 설정이 바뀌었습니다. 다시 실행하세요.")
            os.replace(path,config)
        finally:
            if path.exists(): path.unlink()
        report["backup"]=backup.name
    current=parse(config.read_bytes()).get("mcp_servers",{}).get(NAME)
    require(current==(None if remove else settings(dst)),"VERIFY","설정 파일 상태를 확인하세요.")
    report.update(registered=not remove,changed=original!=replacement,version=VERSION)
    return report

def interactive(remove=False):
    import ctypes
    title="ZWCAD 2026  |  Codex MCP "+("등록 해제" if remove else "설치 및 점검")
    popup=lambda msg,flag: ctypes.windll.user32.MessageBoxW(0,msg,title,flag)
    try:
        if sys.version_info<(3,11): raise Issue("PYTHON","Python 3.11 이상으로 실행하세요.")
        prompt=("zwcad 등록만 해제합니다. 도면과 백업은 유지됩니다." if remove else
                "현재 Windows 계정의 Codex에 zwcad 서버를 등록하고 활성 도면을 조회합니다.\n\n"
                "• 기존 설정을 백업하고 zwcad 항목만 추가합니다.\n"
                "• 기존 도면은 읽기 전용입니다. 새 도면·작업 복사본만 편집할 수 있습니다.\n"
                "• 설치 점검은 도면을 수정하거나 저장하지 않습니다.\n"
                "• 서버는 로컬 표준 입출력을 사용합니다. 대화에서 조회한 내용은 Codex에 전달됩니다.\n\n"
                "점검 결과는 이 프로그램 옆에 JSON 파일로 저장됩니다.")
        if popup(prompt+"\n\n계속하시겠습니까?",0x24)!=6: return
        report=update(codex_home(),Path(__file__).resolve(),remove)
        parts=["MCP 등록 해제 완료" if remove else "MCP 설정 등록 확인   /   도구 "+str(report["tools"])+"개"]
        if not remove:
            info=report["summary"]
            if info["ok"]:
                parts.append("활성 도면   {drawing}\n레이어   {layers:,}개     모형 공간 객체   {model_entities:,}개".format(**info))
                parts.append("검사   "+"  ·  ".join(title+(" 성공" if report[k]["ok"] else " 확인 필요")
                                        for k,title in (("layers","레이어"),("entities","객체"),("measure","집계"))))
            else: parts.append("실제 도면 조회 미확인   "+info["code"]+"\n"+info["message"])
        if "backup" in report: parts.append("기존 설정 백업   "+report["backup"])
        result=Path(__file__).resolve().with_name("ZWCAD_setup_"+now().strftime("%Y%m%d_%H%M%S_%f")+".json")
        try:
            with result.open("x",encoding="utf-8") as f: json.dump(report,f,ensure_ascii=False,indent=2)
            parts.append("결과 파일   "+result.name)
        except OSError: parts.append("결과 파일을 저장할 수 없어 창에만 표시합니다.")
        parts.append("Codex에서 새 대화를 열어 확인하세요. 목록에 없으면 앱을 완전히 종료한 뒤 다시 실행하세요.")
        popup("\n\n".join(parts),64)
    except Issue as exc: popup(exc.code+"\n"+exc.message,48)
    except ImportError as exc: popup("Python 3.14 환경의 모듈을 확인하세요.\n"+str(exc.name),48)
    except Exception as exc: popup("설치 결과를 확인할 수 없습니다. 오류 종류   "+type(exc).__name__+"\n기존 설정과 백업 파일을 확인하세요.",48)


if __name__=="__main__":
    if sys.argv[1:]==["--install"]: print(js(update(codex_home(),Path(__file__).resolve())))
    elif sys.argv[1:]==["--remove"]: interactive(True)
    elif not sys.argv[1:]: interactive()
    else: sys.exit("Use --install or --remove")

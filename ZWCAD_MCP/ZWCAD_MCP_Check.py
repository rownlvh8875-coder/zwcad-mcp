"""Read-only check using both registered stdio settings and Codex App Server."""
import sys,json,ctypes,datetime
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parent))
import install, ZWCAD_MCP_2026 as m
from codex_client import Codex
def run():
    root=install.codex_home()
    report={"time":m.now().isoformat(timespec="seconds"),"ok":False,"version":m.VERSION}
    cfg=install.parse((root/"config.toml").read_bytes())["mcp_servers"].get("zwcad")
    files=install.package(Path(__file__).resolve().parent)
    dst=root/"zwcad_mcp"/("v2_"+install.digest(files))/"ZWCAD_MCP_2026.py"
    if cfg!=install.settings(dst) or install.package(dst.parent)!=files:
        return dict(report,error="등록 경로 또는 설치본 불일치. install.py로 점검하세요.")
    report["registered"]=True
    report["stdio"]=m.check(dst)
    if not report["stdio"]["summary"]["ok"]:return report
    with Codex(None) as x:
        s=x.tool("summary")
        sample=x.tool("layers",drawing_id=s["drawing_id"],limit=1)
        s.pop("drawing_id")
        report.update(codex=s,tools=sorted(x.tools),server=x.server_info,layer_sample_count=sample["scanned"])
        report["ok"]=s==report["stdio"]["summary"] and set(x.tools)==set(m.BY_NAME) and all(report["stdio"][k]["ok"] for k in ("layers","entities","measure"))
    return report
if __name__=="__main__":
    try:report=run()
    except Exception as e:report=dict(ok=False,error=type(e).__name__,message="Codex 명령, 사용자 설정, ZWCAD 활성 탭과 Python 패키지를 확인하세요.")
    if "--json" in sys.argv:print(m.js(report))
    else:
        filename="ZWCAD_check_"+m.now().strftime("%Y%m%d_%H%M%S_%f")+".json"
        with Path(__file__).resolve().with_name(filename).open("x",encoding="utf8") as f:json.dump(report,f,ensure_ascii=False,indent=2)
        s=report.get("codex",{})
        body=("Codex와 ZWCAD 연결 성공\n{drawing}\n레이어 {layers:,}개     모형 공간 {model_entities:,}개".format(**s)
            if report["ok"] else "연결 확인 필요\n"+report.get("error",report.get("stdio",{}).get("summary",{}).get("message","점검 결과를 확인하세요.")))
        ctypes.windll.user32.MessageBoxW(0,body+"\n\n점검 결과   "+filename,"ZWCAD MCP",64 if report["ok"] else 48)
    sys.exit(0 if report["ok"] else 1)

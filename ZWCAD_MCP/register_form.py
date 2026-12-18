"""Interactive-user-only registration of a blank four-page PPTX. Never called by MCP."""
import sys,argparse,json,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import hj_committee as form

def main():
    opt=argparse.ArgumentParser()
    opt.add_argument("blank_pptx",type=Path)
    opt.add_argument("--division",required=True)
    opt.add_argument("--team",required=True)
    a=opt.parse_args()
    if a.blank_pptx.suffix.lower()!=".pptx" or a.blank_pptx.stat().st_size>25_000_000:opt.error("Expected a blank PPTX under 25 MB.")
    if not all(x.isprintable() and 0<len(x.strip())<=12 for x in [a.division,a.team]):opt.error("Check labels.")
    raw=a.blank_pptx.read_bytes();form.check(raw)
    meta=json.dumps(dict(division=a.division,team=a.team,sha256=hashlib.sha256(raw).hexdigest()),ensure_ascii=False).encode()
    if form.ROOT.resolve()!=form.ROOT.absolute():opt.error("Check local folder.")
    form.ROOT.mkdir(parents=True,exist_ok=True)
    for path,data in [(form.FORM,raw),(form.META,meta)]:
        if path.is_symlink() or path.is_junction() or (path.exists() and path.read_bytes()!=data):
            opt.error("Existing template registration differs. Back up and move the old files manually first.")
    for path,data in [(form.FORM,raw),(form.META,meta)]:
        if not path.exists():
            with path.open("xb") as f:f.write(data)
    print("Registered local blank template.")
if __name__=="__main__":main()

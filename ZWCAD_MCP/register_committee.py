"""Local only. Supply three trusted blank OOXML committee forms, in checklist/executive/working order."""
import io,sys,json,tempfile,zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from hj_dossier import TEMPLATES,FORMS,sha,check,verify
import ZWCAD_MCP_2026 as c

def clean(raw):
    # Strip obsolete Word .dotx attachment without touching source or following the link.
    from lxml import etree as et
    stream=io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw)) as src,zipfile.ZipFile(stream,"w",zipfile.ZIP_DEFLATED) as dst:
        if sum(x.file_size for x in src.infolist())>50000000:raise ValueError("size")
        for n in src.namelist():
            b=src.read(n)
            if n in ("word/_rels/settings.xml.rels","word/settings.xml"):
                root=et.fromstring(b,et.XMLParser(resolve_entities=False,no_network=True))
                for child in list(root):
                    if child.tag.endswith("}attachedTemplate") or child.get("Type","").endswith("/attachedTemplate"):
                        root.remove(child)
                b=et.tostring(root,encoding="UTF-8",xml_declaration=True,standalone=True)
            dst.writestr(n,b)
    return stream.getvalue()
def register(files):
    base=TEMPLATES
    if base.resolve()!=base.absolute() or base.exists():raise ValueError("등록 경로 또는 기존 양식을 확인하세요. 기존 파일은 교체하지 않습니다.")
    base.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=base.parent) as tmp:
        work=Path(tmp)/"ready";work.mkdir();manifest={}
        for name,path in zip(FORMS,files,strict=True):
            if path.suffix.lower()!=Path(name).suffix or path.stat().st_size>15000000:raise ValueError("format")
            b=path.read_bytes()
            if name.endswith(".docx"):b=clean(b)
            check(b);(work/name).write_bytes(b);manifest[name]=sha(b)
        (work/"manifest.json").write_text(json.dumps(manifest),encoding="ascii")
        work.rename(base)
    verify(c);print("등록 완료")
if __name__=="__main__":
    if len(sys.argv)!=4:sys.exit("register_committee.py checklist.docx executive.xlsx working.xlsx")
    register(list(map(Path,sys.argv[1:])))

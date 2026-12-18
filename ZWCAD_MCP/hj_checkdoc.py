"""Populate the notes column in the two domestic checklist tables."""
import json,sys
from docx import Document
from docx.shared import Pt,RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH

def main():
    args=json.load(sys.stdin)
    doc=Document("form.docx")
    for ix,n,key in [(1,17,"first"),(3,13,"second")]:
        table=doc.tables[ix]
        if len(table.rows)!=n or "비고" not in table.rows[0].cells[-1].text:raise ValueError("layout")
        for i,value in args[key].items():
            cell=table.rows[int(i)].cells[-1]
            if cell.text.strip():raise ValueError("occupied")
            para=cell.paragraphs[0];para.alignment=WD_ALIGN_PARAGRAPH.CENTER
            fmt=para.paragraph_format;fmt.space_before=fmt.space_after=fmt.first_line_indent=fmt.left_indent=fmt.right_indent=Pt(0)
            fmt.line_spacing=Pt(9)
            span=para.add_run(value);span.font.size=Pt(7);span.bold=True;span.font.color.rgb=RGBColor.from_string("125677")
    for para in doc.paragraphs:
        if "수주심의 대상" in para.text.replace("  "," "):
            run=para.add_run("   /   "+args["title"])
            run.font.size=Pt(8);run.font.color.rgb=RGBColor.from_string("125677")
            break
    doc.core_properties.title=args["title"]
    doc.core_properties.author="";doc.core_properties.last_modified_by=""
    doc.save("checklist.docx")
if __name__=="__main__":main()

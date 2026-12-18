"""Fictional sources for explicit integration tests only."""
import sys,json,subprocess,shutil,os
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import hj_reports,hj_sources,ZWCAD_MCP_2026 as c
def create(s,key):
    from reportlab.pdfgen import canvas
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    root=hj_sources.ROOT/key;root.mkdir(parents=True,exist_ok=False)
    pdfmetrics.registerFont(TTFont("kr",str(Path(os.environ["WINDIR"])/"Fonts/malgun.ttf")))
    pdf=canvas.Canvas(str(root/"notice.pdf"))
    for i,t in enumerate(["모의 입찰공고  /  실제 조달공고가 아닙니다","입찰공고번호   TEST-008",
        "공사명   가상 철도사업","발주기관   국가철도공단","공고일   2026.12.18.",
        "입찰마감   2027.01.20. 14:00","공사기간   착공 후 12개월","예정가격   110,000,000,000원 (부가세 제외)",
        "낙찰자 결정방법   일괄입찰 가중치기준방식","적용기준   모의기준 제8호","공동수급   공동이행",
        "구성원 최소참여비율 10%","최대 구성원수 3개사","입찰참가자격   실적과 면허 증빙 별도 확인"]):
        pdf.setFont("kr",17 if i==0 else 12);pdf.drawString(50,780-38*i,t)
    pdf.showPage();pdf.save()
    py=hj_reports.RUNTIME.parent/"python/python.exe"
    subprocess.run([str(py),"-I","-B","-X","utf8","-c",
        'from docx import Document;d=Document();d.add_heading("가상 입찰안내서",0);[d.add_paragraph(x) for x in ["적용기준 모의기준 제8호","공동이행 최소참여비율 10%","제5조 설계 가중치 70%","제5조 가격 가중치 30%","기성금 2개월 후 지급, 유보금 5%","물가변동은 모의 계약조건 적용"]];d.save("guide.docx")'],
        check=True,cwd=root,creationflags=subprocess.CREATE_NO_WINDOW)
    hj_reports.setup_excel(Path(hj_reports.__file__).resolve().parent)
    for name,headers in [("design","공구 공종 단위 설계수량 도급단가"),("cost","공구 공종 단위 실행단가 간접비율 고정비")]:
        rows=[]
        for v in s["budget_lines"]:
            rows.append([v["lot"],v["item"],v["unit"]]+([v["quantity"],v["price_won"]] if name=="design" else [v["unit_cost_won"],.07,500000000]))
        data=dict(source="가상 단가표",scope="model",unit="m",time="2026-12-18",tables=[dict(name="내역",note="가상 단가, 부가세 제외. 간접비율은 % 단위",header=headers.split(),rows=rows)])
        hj_reports.excel(c,data,root)
        (root/"HJ.xlsx").rename(root/(name+".xlsx"))
    return root
def inputs(key):
    price=96960522773
    materials=[dict(item=x,exposed_won=v,rise_pct=p) for x,v,p in [("철근",9000000000,12),("레미콘",6000000000,8),("유류",2000000000,15)]]
    return dict(tender=dict(key=key),cost_read=dict(key=key,action="read",structures=True),
        cost_apply=dict(key=key,action="apply",scenario="example",confirmed=True,ex_vat=True,basis="가상 설계내역 및 실행원가"),
        award=dict(agency="KR",method="weighted",edition="모의기준 제8호",clause="가상 입찰안내서 제5조",edition_verified=True,agency_rule="일괄입찰 가중치기준방식",agency_checked=True,qualified=True,qualification_checked=False,
           joint_mode="joint",price_basis="모의 조건. 부가세 제외",vat_aligned=True,net_rule="excluded",confirmed=True,reference_won=110000000000,offer_won=price,
           linked_offer_won=price,limit_won=110000000000,design_score=88,price_score=92,design_min=80),
        liquidity=dict(pause_after=6,monthly_delay_won=65000000,annual_pct=5,fee_pct=.3,limit_won=15500000000,confirmed=True,basis="가상 차입 원장 2개월과 이후 예측. 물가 반영 후 미보전 추가 노출분",
           observed=[dict(month="2027-01",draw_won=2100000000,repay_won=0,avg_won=1150000000,annual_pct=4.8),
                     dict(month="2027-02",draw_won=2300000000,repay_won=100000000,avg_won=3200000000,annual_pct=5.1)],
           cases=[dict(name="자재 인상",delay=0,materials=materials,recovery_pct=20),dict(name="3개월 지연",delay=3,materials=[],recovery_pct=0),
                  dict(name="자재 인상 및 지연",delay=3,materials=materials,recovery_pct=20)]),
        allocation=dict(step_pct=5,min_margin_pct=4,bounds=[dict(name=x,min_pct=lo,max_pct=hi,capacity_won=ceiling) for x,lo,hi,ceiling in
              [("당사",20,60,55000000000),("A사",20,50,40000000000),("B사",10,40,35000000000)]],confirmed=True),
        participation=dict(title="가상 철도사업",manual_checked=False,min_margin_pct=6,basis="시험용 심의기준. 실제 심의 및 입찰 아님",confirmed=True))

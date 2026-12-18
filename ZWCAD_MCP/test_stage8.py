"""Fictional data only. No user documents, Office, CAD or external service required."""
import io,sys,unittest,zipfile,tempfile
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parent))
import hj_strategy as calc,hj_sources as src,hj_stage8 as api,hj_link as link
import ZWCAD_MCP_2026 as c
import test_stage7
from test_inputs8 import inputs

class Strategy(unittest.TestCase):
    def setUp(self):
        self.tmp=test_stage7.Models();self.tmp.setUp();self.tmp.flow();self.tmp.price()
        self.s=s=self.tmp.s
        s["tender"]=dict(key="qa",candidate="x",warnings=[],conflicts={},hints=dict(agency="KR",method="weighted",joint="공동이행",min_share_pct=20,max_members=2,design_weight=70,price_weight=30))
        s["tender_rows"]=[dict(raw="모의기준 제8호 일괄입찰 가중치기준방식",location="notice.pdf p.1",field="기준판",value="")]
        self.a=dict(inputs("qa")["award"],candidate="x",qualification_checked=True,offer_won=9000,reference_won=10000,limit_won=10000)
        self.r=dict(pause_after=1,monthly_delay_won=20,annual_pct=12,fee_pct=1,limit_won=9000,basis="mock",
            observed=[dict(month="2027-12",draw_won=3000,repay_won=0,avg_won=2000,annual_pct=6)],
            cases=[dict(name="combined",materials=[dict(item="A",exposed_won=1000,rise_pct=20)],recovery_pct=10,delay=2)])
        self.b=dict(step_pct=10,min_margin_pct=0,bounds=[dict(name=n,min_pct=10,max_pct=80,capacity_won=10000) for n in "ab"])
    def award(self,**kw):return calc.award(c,self.s,dict(self.a,**kw))
    def risk(self,**kw):return calc.risk(c,self.s,dict(self.r,**kw))
    def test_weights(self):
        self.assertEqual(self.award()["score"],89.2)
        self.assertEqual(self.award()["status"],"입력 조건 충족")
        self.assertEqual(self.award(best_other=89.2)["status"],"보류")
        self.assertEqual(self.award(best_other=91)["status"],"미충족")
        self.assertEqual(self.award(edition="new")["status"],"보류")
        self.assertEqual(self.award(agency_checked=False)["status"],"보류")
        self.assertEqual(self.award(net_rule="apply",net_won=9200)["status"],"미충족")
    def test_scope(self):
        for agency in ("EX","PPS","LH"):
            self.s["tender"]["hints"].update(agency=agency,method="comprehensive")
            self.assertEqual(self.award(agency=agency,method="comprehensive")["status"],"보류")
        self.s["tender"]["hints"]["joint"]="분담이행"
        self.award(joint_mode="divided");self.risk()
        with self.assertRaises(c.Issue):calc.shares(c,self.s,self.b)
    def test_price(self):
        self.s["tender"]["hints"].update(method="qualification",floor_pct=87.745,pass_score=95)
        self.a.update(method="qualification",deduction_won=1000,price_points=85,nonprice_points=10)
        self.assertEqual(self.award()["floor_won"],8898)
        self.assertEqual(self.award(offer_won=8898)["status"],"입력 조건 충족")
        self.assertEqual(self.award(offer_won=8897)["status"],"미충족")
        self.assertEqual(self.award(adjustment=-1)["status"],"미충족")
    def test_history(self):
        z=self.risk()
        rows=self.s["loan_rows"];r=rows[0]
        self.assertEqual((r["avg"],r["interest"],r["balance"],r["fee"]),(2000,10,3000,30))
        first=next(x for x in rows if x["case"]=="combined")
        for k in ("cash","interest","fee","inflow","outflow"):self.assertEqual(first[k],r[k])
        for v in self.s["risk_cases"]:
            self.assertEqual(v["closing_cash"]-v["closing"]-100,v["profit"])
        self.assertEqual((z["worst"]["material"],z["worst"]["refund"],z["worst"]["overhead"]),(100,10,40))
        self.assertEqual(self.risk(observed=[],fee_pct=0,annual_pct=0)["base"]["finance"],0)
    def test_invalid_ledger(self):
        for item in [dict(month="2028-01"),dict(repay_won=3001),dict(avg_won=4000)]:
            with self.assertRaises(c.Issue):self.risk(observed=[dict(self.r["observed"][0],**item)])
        with self.assertRaises(c.Issue):self.risk(pause_after=0)
        self.r["cases"][0]["materials"]*=2
        with self.assertRaises(c.Issue):self.risk()
    def test_grid(self):
        self.award();self.risk()
        z=calc.shares(c,self.s,self.b)
        self.assertEqual(z["tested"],7)
        self.assertTrue(z["eligible"])
        self.assertEqual(z["best"]["worst"],max(x["worst"] for x in self.s["share_rows"] if x["eligible"]))
        self.assertEqual(self.s["finance_inputs"]["lots"][0]["shares"][0]["pct"],50)
        self.risk(limit_won=1)
        self.assertIsNone(calc.shares(c,self.s,self.b)["best"])
    def test_dependencies(self):
        self.award();self.risk();calc.shares(c,self.s,self.b)
        self.s["cost_ref"]=dict(key="qa",applied=True)
        self.assertEqual(calc.decide(c,self.s,inputs("qa")["participation"])["status"],"참여 보류")
        api.clear(self.s,"budget")
        self.assertFalse(self.s["cost_ref"]["applied"])
        self.assertFalse(any(k in self.s for k in ("risk","decision","allocation","award")))
    def test_edited(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/"decision.xlsx").touch();(p/"committee.pptx").touch()
            self.assertEqual(len(link.report_names(p)),11)
            (p/"decision.xlsx").unlink();self.assertEqual(len(link.report_names(p)),4)

class Import(unittest.TestCase):
    def test_inputs(self):
        with tempfile.TemporaryDirectory() as td,patch.object(src,"ROOT",Path(td).resolve()):
            p=Path(td)/"qa";p.mkdir()
            for name,t in [("notice","최소참여비율 10%"),("guide","최소참여비율 15%")]:
                with zipfile.ZipFile(p/(name+".hwpx"),"w") as z:z.writestr("Contents/section0.xml",f"<sec><p><t>{t}</t></p></sec>")
            s={};r=src.tender(c,s,dict(key="qa"))
            self.assertEqual(r["conflicts"]["min_share_pct"],[10,15])
            self.assertTrue(src.current(s))
            (p/"guide.hwpx").write_bytes(b"x")
            with self.assertRaises(c.Issue):api.fresh(c,s)
            with self.assertRaises(ValueError):src.read_file("../qa","notice",src.DOCS)
    def test_workbooks(self):
        import openpyxl
        w=openpyxl.Workbook();sh=w.active
        sh.append("공구 공종 단위 실행단가 간접비율 고정비".split())
        sh.append(["B","A","m",15,.07,100]);sh["E2"].number_format="0%"
        def parse():
            stream=io.BytesIO();w.save(stream);return src.books(stream.getvalue(),False)
        self.assertEqual(parse()["B","A","m"]["indirect_pct"],7)
        sh["D2"]="=1+1"
        with self.assertRaises(ValueError):parse()
        sh["D2"]=15;sh.append(["B","A","m",15,7,100])
        with self.assertRaises(ValueError):parse()
if __name__=="__main__":unittest.main()

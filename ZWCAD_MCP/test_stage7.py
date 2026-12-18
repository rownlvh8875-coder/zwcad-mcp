"""Deterministic, offline tests. No production workbook, template, or Office instance."""
from pathlib import Path
import sys,unittest,copy,io,zipfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_stage5 import setup,money,run
from test_stage6 import terms
import ZWCAD_MCP_2026 as c
import hj_stage6 as api,hj_stage7 as mod,hj_committee as form

class Models(unittest.TestCase):
    def setUp(self):
        self.s=setup();run(self.s,"budget",money())
        api.analyze(c,self.s,"finance",terms())
        self.cash=dict(start="2027-12",progress_pct=[25,75],spend_pct=[70,30],collection_months=[2,1],
            retention_pct=10,release_months=2,opening_won=100,basis="fixture",confirmed=True)
        self.bid=dict(reference_name="ref",reference_won=10000,step_won=10,rates_pct=[80,90,100],
            target_pct=8,ex_vat=True,basis="fixture",confirmed=True)
    def flow(self,**kw):return mod.cashflow(c,self.s,dict(self.cash,**kw))
    def price(self,**kw):return mod.bid(c,self.s,dict(self.bid,**kw))
    def test_schedule(self):
        v=self.flow();r=self.s["cash_months"]
        self.assertEqual((r[0]["earned"],r[0]["held"],r[0]["expense"]),(1271,127,3051))
        self.assertEqual((r[2]["paid"],r[3]["returned"],r[3]["ar"]),(4576,508,0))
        self.assertEqual((v["end"],v["receipts"],v["final_won"]),("2028-11",5084,586))
        self.assertEqual(v["peak_month"],"2028-01")
        self.assertEqual(sum(x["interest"]+x["fee"] for x in r),240)
        self.assertEqual(sum(x["net"] for x in r),486)
    def test_full_retention(self):
        self.flow(retention_pct=100,release_months=0)
        r=self.s["cash_months"]
        self.assertEqual(r[1]["returned"],5084)
        self.assertEqual(sum(x["paid"] for x in r),0)
    def test_no_gap(self):
        v=self.flow(opening_won=10000)
        self.assertEqual((v["peak_won"],v["peak_month"],v["recovery"]),(0,None,None))
    def test_delayed(self):
        v=self.flow(collection_months=[0,18])
        self.assertEqual(v["periods"],20)
        self.assertEqual(self.s["cash_months"][-1]["ar"],0)
    def test_zero_interest(self):
        x=terms();x["members"][0]["months"]=0
        api.analyze(c,self.s,"finance",x)
        z=self.flow(collection_months=[0,0],retention_pct=0)
        self.assertEqual(z["periods"],2)
        self.assertEqual(sum(t["interest"] for t in self.s["cash_months"]),0)
    def test_partial_month(self):
        x=terms();x["members"][0]["months"]=1.5
        api.analyze(c,self.s,"finance",x)
        self.flow()
        self.assertEqual(sum(v["interest"] for v in self.s["cash_months"]),self.s["finance_summary"]["ours"]["interest"])
    def test_bad_month(self):
        for bad in ("2027-00","2027-13","2027/10","03-2027"):
            with self.assertRaises(c.Issue):self.flow(start=bad)
    def test_totals(self):
        for kw in (dict(progress_pct=[25,74.99]),dict(spend_pct=[99,2]),dict(collection_months=[1]),dict(spend_pct=[100])):
            with self.assertRaises(c.Issue):self.flow(**kw)
    def test_money(self):
        v=self.price()
        self.assertEqual((v["project_break"],v["our_break"],v["combined_min"]),(9030,9030,9830))
        self.assertAlmostEqual(v["candidate"]["our_margin"],401/4999)
        self.assertEqual(self.s["bid_scenarios"][-1]["our_profit"],486)
        self.assertLess(self.s["bid_scenarios"][0]["our_profit"],0)
    def test_discrete_threshold(self):
        for share in (17,41,50,73,100):
            a=terms()
            for lot in a["lots"]:
                lot["shares"][0]["pct"]=share;lot["shares"][1]["pct"]=100-share
            api.analyze(c,self.s,"finance",a)
            for step in (1,10,100):
                for goal in (0,5,9.5,25):
                    z=self.price(step_won=step,target_pct=goal);f=self.s["finance_summary"]
                    for r in self.s["bid_points"]:
                        own=r["subject"]=="당사";scope=f["ours" if own else "project"]
                        def ok(b):
                            raw=(b*f["ours"]["base_price"]+5000)//10000 if own else b
                            base=raw+scope["refund"]
                            return base>0 and (base-scope["cost_won"])*10000>=round(r["goal"]*10000)*base
                        self.assertTrue(ok(r["bid_won"]))
                        self.assertFalse(ok(r["bid_won"]-step))
    def test_limit(self):
        x=self.price(ceiling_pct=98.29)
        self.assertFalse(x["feasible"]);self.assertIsNone(x["candidate"])
        self.assertTrue(self.price(ceiling_pct=98.3)["feasible"])
    def test_floor(self):
        self.assertEqual(self.price(floor_pct=98.31)["combined_min"],9840)
        with self.assertRaises(c.Issue):self.price(floor_pct=90,ceiling_pct=80)
    def test_zero_target(self):
        z=self.price(target_pct=0)
        self.assertEqual(z["our_break"],z["our_target"])
    def test_different_reference(self):
        x=self.price(reference_won=20000)
        self.assertEqual(x["combined_min"],9830)
        self.assertEqual(x["candidate"]["rate"],9830/20000)
    def test_missing_finance(self):
        self.s.pop("finance_summary")
        for fn in [self.price,self.flow]:
            with self.assertRaises(c.Issue):fn()
    def test_invalidation(self):
        for name,fn in [("finance",lambda:api.analyze(c,self.s,"finance",terms())),("budget",lambda:run(self.s,"budget",money()))]:
            self.price();self.flow();fn()
            self.assertFalse(set(mod.KEYS)&self.s.keys(),name)
    def test_failed_replacement(self):
        self.price();self.flow();old=copy.deepcopy(self.s["cash_months"])
        with self.assertRaises(c.Issue):self.flow(spend_pct=[1])
        self.assertEqual(self.s["cash_months"],old)
    def test_controlled_input(self):
        from jsonschema import Draft202012Validator
        self.assertEqual(len(c.TOOLS),31)
        for name,args in [("bid",self.bid),("cashflow",self.cash)]:
            v=Draft202012Validator(c.BY_NAME["zwcad_"+name]["inputSchema"])
            p=dict(args,snapshot="0"*24,drawing_id="0"*24)
            self.assertTrue(v.is_valid(p))
            for kw in [dict(confirmed=False),dict(path="a.pptx"),dict(target_pct=100),dict(collection_months=[-1])]:
                self.assertFalse(v.is_valid(dict(p,**kw)))
    def test_template_rejection(self):
        for name in ["ppt/vbaProject.bin","ppt/embeddings/oleObject1.bin","ppt/activeX/activeX1.bin"]:
            stream=io.BytesIO()
            with zipfile.ZipFile(stream,"w") as f:f.writestr(name,b"")
            with self.assertRaises(ValueError):form.check(stream.getvalue())

if __name__=="__main__":unittest.main()

"""Regression cases without CAD, Office or a running monitor."""
from pathlib import Path
import io,sys,unittest,zipfile,tempfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
from test_stage5 import setup,params,money,run
import hj_tables as tab,hj_standards as standards,hj_finance as finance,hj_link as link
import ZWCAD_MCP_2026 as c

def grids():
    def table(h,rows):
        return dict(handle=h,layer="DESIGN",kind="table",cad_cells=rows)
    s=dict(rows=[
        table("A",[["측점","계획고","종곡선장(m)"],["0+000","5","0"],["0+100","4","0"]]),
        table("B",[["시점","종점","R1","R2"],["5","95","직선","-500"]])])
    for y,row in enumerate([["STA","설정 캔트(mm)"],["0","0"],["100","-80"]]):
        for x,t in enumerate(row):
            s["rows"].append(dict(kind="mtext" if x else "text",handle=f"E{y}{x}",layer="CANT",
                             InsertionPoint=[x*20,-y*5+.1*x,0],Height=1,TextString=t))
    return s

def terms():
    return dict(ours="a",basis="fixture",members=[
        dict(name=n,borrow_pct=50,annual_pct=10,months=12,fee_pct=1) for n in "ab"],
        lots=[dict(lot=k,inflation_pct=10,exposed_pct=50,recover_pct=40,
                shares=[dict(name=n,pct=50) for n in "ab"]) for k in "BC"])

def screen(s,**kwargs):
    a=dict(edition="2025-244",design_kmh=80,track="ballast",scope="ordinary_new_main",
           transition_shape="unknown",service="mixed")
    return standards.check(c,s,dict(a,**kwargs))

class Schedule(unittest.TestCase):
    def test_notation(self):
        self.assertEqual(tab.number("STA. 12+032.50","station_m"),12032.5)
        self.assertEqual(tab.number("−1,500 m","start_radius_m"),-1500)
        self.assertEqual(tab.number("∞","end_radius_m"),0)
        for value in ("12 m","1,23","1e2","=2+2","-",""):
            with self.assertRaises(ValueError):tab.number(value,"cant_mm")
    def test_read(self):
        s=grids();result=tab.read(c,s,{})
        self.assertTrue(result["ready"]);self.assertEqual(result["cells"],14)
        self.assertEqual(s["table_rows"][-1]["source"],"E21")
        self.assertEqual(s["table_rows"][1]["source"],"A/R2C2")
        self.assertEqual(s["table_candidate"]["cant"][-1]["cant_mm"],-80)
        self.assertNotIn("profile",s)
    def test_duplicates(self):
        s=grids();s["rows"].append(s["rows"][0])
        self.assertFalse(tab.read(c,s,{})["ready"])
        s=grids();s["rows"][0]["cad_cells"][0].append("표고")
        self.assertFalse(tab.read(c,s,{})["ready"])
    def test_incomplete(self):
        s=grids();s["rows"].pop()
        self.assertIsNone(tab.read(c,s,{})["candidate"])
        self.assertFalse(tab.read(c,grids(),dict(layers=["CANT"]))["ready"])
    def test_bad_unit(self):
        s=grids();s["rows"][-1]["TextString"]="8 cm"
        self.assertFalse(tab.read(c,s,{})["ready"])
    def test_stale(self):
        s=grids();first=tab.read(c,s,{})
        tab.read(c,s,{})
        with self.assertRaises(c.Issue) as e:tab.apply(c,s,dict(confirmed=True,candidate=first["candidate"]))
        self.assertEqual(e.exception.code,"TABLE")

class Rules(unittest.TestCase):
    def setUp(self):
        self.s=setup();run(self.s,"profile",params())
    def test_bounds(self):
        for speed in (69,251):
            self.assertEqual(screen(self.s,design_kmh=speed)["counts"],{"확인 필요":1})
        self.assertEqual(screen(self.s,scope="exception_or_other")["counts"],{"확인 필요":1})
    def test_tables(self):
        self.assertEqual(standards.limits(120,False,True)["R"],700)
        self.assertEqual(standards.limits(120,True,True)["R"],600)
        self.assertEqual(standards.limits(250,True,False)["rv"],22000)
    def test_vertical(self):
        screen(self.s)
        rows={v["subject"]:v for v in self.s["standard_rows"]}
        self.assertEqual(rows["종곡선 환산반경"]["actual"],500)
        self.assertEqual(rows["종곡선 환산반경"]["status"],"미충족")
        self.assertEqual(rows["초과캔트"]["status"],"확인 필요")
    def test_speed(self):
        with self.assertRaises(c.Issue):screen(self.s,slowest_kmh=90)
    def test_invalidate(self):
        screen(self.s);self.s["applied_cells"]=[]
        run(self.s,"profile",params())
        self.assertFalse({"standards","standard_rows","applied_cells"}&self.s.keys())

class Costs(unittest.TestCase):
    def setUp(self):
        self.s=setup();run(self.s,"budget",money())
    def test_reconcile(self):
        result=finance.calculate(c,self.s,terms());r=result["ours"]
        self.assertEqual((r["base_price"],r["base_cost"],r["rise"],r["refund"]),(5000,4150,208,84))
        self.assertEqual((r["debt"],r["interest"],r["charge"]),(2180,218,22))
        self.assertEqual(r["profit_won"],486)
        self.assertAlmostEqual(r["margin"],486/5084)
        self.assertEqual(result["project"]["profit_won"],972)
    def test_remainder(self):
        a=terms()
        for z in a["lots"]:
            for v,p in zip(z["shares"],[33.33,66.67]):v["pct"]=p
        r=finance.calculate(c,self.s,a)["project"]
        self.assertEqual((r["base_price"],r["base_cost"]),(10000,8300))
    def test_incomplete(self):
        for bad in ("lot","sum","duplicate","ours"):
            a=terms()
            if bad=="lot":a["lots"].pop()
            if bad=="sum":a["lots"][0]["shares"][0]["pct"]=49.99
            if bad=="duplicate":a["members"][1]["name"]="A"
            if bad=="ours":a["ours"]="c"
            with self.assertRaises(c.Issue):finance.calculate(c,self.s,a)
        self.assertNotIn("finance_summary",self.s)
    def test_decline(self):
        a=terms()
        for v in a["lots"]:v.update(inflation_pct=-10,recover_pct=0)
        r=finance.calculate(c,self.s,a)["ours"]
        self.assertEqual((r["rise"],r["refund"]),(-208,0))
    def test_invalidate(self):
        finance.calculate(c,self.s,terms())
        run(self.s,"budget",money())
        self.assertFalse({"finance_summary","finance_inputs","member_totals","finance_lines"}&self.s.keys())

class Linked(unittest.TestCase):
    def test_local_only(self):
        for bad in ("../test","0"*23,"a"*24+"/x"):
            with self.assertRaises(ValueError):link.folder(bad)
    def test_bad_file(self):
        with self.assertRaises(zipfile.BadZipFile):link.prices(b"not a workbook","x",2)
        for name in ("xl/vbaProject.bin","xl/externalLinks/externalLink1.xml"):
            f=io.BytesIO()
            with zipfile.ZipFile(f,"w") as z:z.writestr(name,b"x")
            with self.assertRaises(ValueError):link.prices(f.getvalue(),"x",2)
    def test_no_overwrite(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp).resolve();d=p/".sync";d.mkdir()
            for file in [*link.REPORTS,"HJ.xlsx"]:(p/file).write_bytes(b"original")
            link.write(d/"state.json",dict(hashes=link.outputs(p)))
            (p/link.REPORTS[0]).write_bytes(b"human edit")
            with self.assertRaises(c.Issue) as e:link.refresh(c,p)
            self.assertEqual(e.exception.code,"EDITED")
            self.assertEqual((p/link.REPORTS[0]).read_bytes(),b"human edit")

if __name__=="__main__":unittest.main()

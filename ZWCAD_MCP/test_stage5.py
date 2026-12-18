"""Offline edge cases independent of the live fixture and the installed server."""
from pathlib import Path
import unittest,sys,math
sys.path.insert(0,str(Path(__file__).resolve().parent))
import ZWCAD_MCP_2026 as c
from test_stage4 import seg,sample,route
from hj_stage5 import analyze
def box(key,x,y,w,h):
    return dict(kind="polyline",handle=key,closed=True,normal=[0,0,1],layer="Z",elevation=0,bulges=[0]*4,
                coordinates=[x,y,x+w,y,x+w,y+h,x,y+h],area=w*h,length=2*(w+h))
def zones(*rows):return sample(box("B",0,-10,50,20),box("C",50,-10,50,20),*rows)
def opts(measure="length"):
    return dict(zones=[dict(lot=k,path=k) for k in "BC"],rules=[dict(layer="A",item="pipe",measure=measure)])
def run(s,name,a):return analyze(c,name,s,a)
def setup():
    s=zones(seg("A"))
    run(s,"split",opts())
    run(s,"rail",route("A",lots=[dict(name="B",from_m=0,to_m=50),dict(name="C",from_m=50)],structures=[dict(name="bridge",from_m=0)]))
    return s
def params():
    return dict(vertical=[dict(station_m=i,elevation_m=v,curve_m=l) for i,v,l in ((0,0,0),(50,1,20),(100,0,0))],
                cant=[dict(station_m=0,cant_mm=0),dict(station_m=100,cant_mm=20)],transitions=[],speed_kmh=72,cant_factor=11.8,basis="test")
def money():
    return dict(basis="test",confirmed=True,ex_vat=True,include_structures=False,scenario="example",rates=[dict(source="quantity",item="pipe",unit="m",price_won=100,direct_won=75)],
                overheads=[dict(lot=k,indirect_pct=10,fixed_won=25) for k in "BC"],cost_changes_pct=[-10,25])
class V5(unittest.TestCase):
    def failwith(self,code,s,tool,a):
        with self.assertRaises(c.Issue) as ex:run(s,tool,a)
        self.assertEqual(ex.exception.code,code)
    def test_tools(self):
        self.assertEqual(len(c.TOOLS),24)
        from jsonschema import Draft202012Validator as V
        for tool in c.TOOLS:V.check_schema(tool["inputSchema"])
        schema=c.BY_NAME["zwcad_budget"]["inputSchema"]
        p=dict(money(),snapshot="a"*24,drawing_id="b"*24)
        self.assertTrue(V(schema).is_valid(p))
        for q in (dict(ex_vat=False),dict(confirmed=False),dict(file="a.csv")):self.assertFalse(V(schema).is_valid(dict(p,**q)))
    def test_shared(self):
        s=zones(seg("A",50,-15,50,15));run(s,"split",opts())
        row=s["split_checks"][0]
        self.assertEqual((row["outside"],row["border"],row["assigned"]),(10,20,0))
    def test_strip(self):
        s=zones(seg("A",-10,0,120,0));d=run(s,"split",opts())
        self.assertEqual(d["split_objects"],1);self.assertEqual(s["split_checks"][0]["outside"],30)
        self.failwith("PARTIAL",s,"budget",money())
    def test_overlap(self):
        s=zones();s["rows"][1]=box("C",49,-10,50,20);self.failwith("OVERLAP",s,"split",opts())
    def test_invalid(self):
        s=zones();s["rows"][1]["closed"]=False;self.failwith("BOUNDARY",s,"split",opts())
    def test_area(self):
        p=box("F",35,0,20,2);p["layer"]="A";s=zones(p)
        run(s,"split",opts("area"));self.assertEqual([v["value"] for v in s["lot_items"]],[30,10])
    def test_circle(self):
        p=dict(handle="F",layer="A",kind="circle",Center=[50,0,0],Radius=4,normal=[0,0,1],length=8*math.pi,area=16*math.pi)
        for mode in ("length","area"):
            s=zones(p);run(s,"split",opts(mode))
            self.assertEqual(len(s["lot_items"]),2)
            for v in s["lot_items"]:self.assertAlmostEqual(v["value"],p[mode]/2)
    def test_arc(self):
        r=dict(handle="F",layer="A",kind="arc",StartPoint=[54,0,0],EndPoint=[46,0,0],TotalAngle=math.pi,Center=[50,0,0],Radius=4,normal=[0,0,1],length=4*math.pi)
        s=zones(r);run(s,"split",opts())
        for row in s["lots"]:self.assertAlmostEqual(row["total"],math.tau)
        self.assertEqual(len(s["lots"]),2)
    def test_bulge(self):
        s=zones(dict(handle="F",layer="A",kind="polyline",closed=False,normal=[0,0,1],elevation=0,coordinates=[46,0,54,0],bulges=[-1.],length=4*math.pi))
        run(s,"split",opts());self.assertEqual(len(s["lots"]),2)
        for row in s["lots"]:self.assertAlmostEqual(row["total"],math.tau)
    def test_duplicates(self):
        s=zones(seg("A"),seg("D"));run(s,"split",opts());self.failwith("UNRESOLVED",s,"budget",money())
    def test_grade(self):
        v=run(setup(),"profile",params());self.assertAlmostEqual(v["highest"]["value"],.9)
        self.assertEqual(v["max_grade_permille"],20);self.assertGreater(v["slope_length_m"],100)
        self.assertAlmostEqual(v["max_cant_rate_mm_s"],4);self.assertEqual(v["max_excess"]["value"],20)
    def test_valley(self):
        a=params();a["vertical"][1]["elevation_m"]=-1;v=run(setup(),"profile",a)
        self.assertAlmostEqual(v["lowest"]["value"],-.9)
    def test_overlap_vertical(self):
        a=params();a["vertical"][1]["curve_m"]=101;self.failwith("VERTICAL",setup(),"profile",a)
    def test_cant_coverage(self):
        a=params();a["cant"][1]["station_m"]=99;self.failwith("CANT",setup(),"profile",a)
    def test_wrong_transition(self):
        a=params();a["transitions"]=[dict(from_m=10,to_m=20,start_radius_m=0,end_radius_m=500)]
        self.failwith("TIE_IN",setup(),"profile",a)
    def test_clothoid(self):
        a=params();a["transitions"]=[dict(from_m=0,to_m=100,start_radius_m=0,end_radius_m=-400)]
        s=setup();v=run(s,"profile",a)
        self.assertAlmostEqual(s["transitions"][0]["A_m"],200)
        self.assertAlmostEqual(v["max_deficiency"]["value"],11.8*72**2/400+20)
        self.assertAlmostEqual(v["max_turn_delta_deg"],math.degrees(.125))
    def test_missing_price(self):
        a=money();a["rates"][0]["unit"]="㎡";self.failwith("RATES",setup(),"budget",a)
    def test_revenue(self):
        a=money();a["rates"][0]["price_won"]=0;self.failwith("REVENUE",setup(),"budget",a)
    def test_overhead(self):
        a=money();a["overheads"].pop();self.failwith("OVERHEAD",setup(),"budget",a)
    def test_double_count(self):
        self.failwith("DOUBLE_COUNT",setup(),"budget",dict(money(),include_structures=True))
    def test_result(self):
        s=setup();v=run(s,"budget",money())
        self.assertEqual((v["revenue_won"],v["cost_won"],v["profit_won"],v["margin"]),(10000,8300,1700,.17))
        self.assertEqual(s["scenarios"][-1]["profit_won"],-375)
    def test_override(self):
        a=money();a["rates"].append(dict(a["rates"][0],lot="C",direct_won=100))
        self.assertEqual(run(setup(),"budget",a)["cost_won"],9675)
    def test_cleanup(self):
        s=setup();run(s,"profile",params());run(s,"budget",money());run(s,"rail",route("A"))
        self.assertFalse(any(k in s for k in ("profile_points","scenarios","budget","profile")))
        run(s,"budget",money());run(s,"lots",dict(rules=[dict(opts()["rules"][0],lot="B")]))
        self.assertFalse(any(k in s for k in ("zones","split_checks","budget_lines","budget")))
if __name__=="__main__":unittest.main(verbosity=2)

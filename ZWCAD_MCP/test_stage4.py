"""Offline v4 edge cases, no CAD connection or file writes."""
import sys,math,unittest
from pathlib import Path
from types import SimpleNamespace as Obj
sys.path.insert(0,str(Path(__file__).resolve().parent))
import ZWCAD_MCP_2026 as c
import hj_references as refs,hj_rail as rail,hj_lots as lots,hj_ledgers
def seg(h,x=0,y=0,u=100,v=0):
    return dict(kind="line",handle=h,layer="A",StartPoint=[x,y,0],EndPoint=[u,v,0],length=math.hypot(u-x,v-y))
def sample(*rows):
    return dict(rows=list(rows),options={"conversion":{"metres_per_unit":1}})
def ref(**kw):
    return {**dict(kind="blockreference",handle="C",layer="B",Name="TEST",normal=[0,0,1],Rotation=0,XScaleFactor=2,YScaleFactor=2,ZScaleFactor=2,InsertionPoint=[100,0,0],InsUnitsFactor=1),**kw}
def route(*paths,**kw):return dict(name="Test",parts=[dict(path=p) for p in paths],**kw)
rule=dict(item="Pipe",measure="length",lot="1",layer="A")
class V4(unittest.TestCase):
    def fails(self,code,fn,*args):
        with self.assertRaises(c.Issue) as ex:fn(c,*args)
        self.assertEqual(ex.exception.code,code)
    def test_nested_base_rotation(self):
        t=refs.compose(refs.IDENTITY,ref(Rotation=math.pi/2),(1,2,0))
        self.assertAlmostEqual(refs.point(t,(3,2,0))[1],4)
        n=refs.compose(t,ref(InsertionPoint=[1,2,0]),(0,0,0))
        self.assertEqual(refs.transform(seg("A"),n)["length"],400)
    def test_reflection(self):
        p=dict(kind="polyline",normal=[0,0,1],closed=False,bulges=[1.],coordinates=[0,0,2,0],length=math.pi,elevation=0)
        v=refs.transform(p,refs.compose(refs.IDENTITY,ref(XScaleFactor=-2),(0,0,0)))
        self.assertEqual(v["bulges"],[-1])
        self.assertAlmostEqual(v["length"],math.tau)
    def test_bad_unit_and_scale(self):
        for arg in (dict(XScaleFactor=3),dict(InsUnitsFactor=1000),dict(InsUnitsFactor=None),dict(normal=[1,0,0])):
            with self.assertRaises(ValueError):refs.compose(refs.IDENTITY,ref(**arg),(0,0,0))
    def test_cycle(self):
        s=sample();s["options"]["references"]="blocks";refs.start(s)
        s["ref_cache"][((),"test")]=(None,False,[0,0,0],[ref()])
        list(refs.expand(c,s,None,ref()))
        self.assertEqual(s["reference_issues"][0]["issue"],"CYCLE")
    def test_unloaded_xref(self):
        b=Obj(IsXRef=True,IsLayout=False,Origin=(0,0,0),XRefDatabase=None)
        for mode,error in [("blocks","XREF_EXCLUDED"),("loaded_xrefs","XREF_UNAVAILABLE")]:
            s=sample();s["options"]["references"]=mode;refs.start(s)
            list(refs.expand(c,s,Obj(Blocks=Obj(Item=lambda n:b)),ref()))
            self.assertEqual(s["reference_issues"][0]["issue"],error)
            self.assertEqual(s["internals"],[])
    def test_ambiguous_rules(self):
        s=sample(seg("A"),dict(seg("B"),layer="C"))
        u=lots.calculate(c,s,dict(rules=[rule,dict(rule,lot="2")]))
        self.assertEqual(u["issues"],dict(UNMAPPED=1,CONFLICT=1));self.assertEqual(s["lots"],[])
    def test_unmeasured_area(self):
        s=sample(seg("A"))
        r=lots.calculate(c,s,dict(rules=[dict(rule,measure="area")]))
        self.assertEqual(r["issues"],{"UNMEASURED":1})
    def test_duplicates_flagged(self):
        s=sample(seg("A"),seg("B",100,0,0,0))
        r=lots.calculate(c,s,dict(rules=[rule]))
        self.assertEqual(r["issues"]["DUPLICATE_CANDIDATE"],1)
        self.assertEqual(s["lots"][0]["total"],200)
        self.fails("ROUTE_DUPLICATE",rail.analyze,s,route("A","B"))
    def test_source_path(self):
        s=sample();s.update(internals=[dict(seg("4"),path="A/B/4",root_layer="L1",source="xref",block="A")])
        self.assertEqual(lots.calculate(c,s,dict(rules=[dict(rule,source="xref",root_layer="L1")]))["assigned"],1)
        self.assertEqual(rail.analyze(c,s,route("A/B/4"))["length_m"],100)
    def test_station_splits(self):
        s=sample(seg("A"),seg("B",200,0,100,0))
        r=rail.analyze(c,s,route("A","B",origin_m=50,interval_m=25,lots=[dict(name="L1",from_m=50,to_m=125),dict(name="L2",from_m=125)],structures=[dict(name="bridge",from_m=90,to_m=185)]))
        self.assertEqual(r["unclassified_m"],105)
        self.assertTrue(s["rail_segments"][1]["reverse"])
        self.assertEqual(s["rail_stations"][3]["lot"],"L2")
        self.assertEqual(s["rail_stations"][-1]["station_m"],250)
        self.assertEqual([g["length_m"] for g in s["rail_lots"]],[75,125])
    def test_missing_conversion(self):
        self.fails("SCALE",rail.analyze,dict(options={}),route("A"))
    def test_disconnected(self):
        self.fails("DISCONNECTED",rail.analyze,sample(seg("A"),seg("B",105,0,200,0)),route("A","B"))
    def test_no_bridge_over_gap(self):
        s=sample(seg("A"),seg("B",100.005,0,200,0))
        out=rail.analyze(c,s,route("A","B",tolerance_m=.01))
        self.assertAlmostEqual(out["length_m"],199.995)
        self.assertEqual(out["gap_count"],1)
    def test_wrong_grade(self):
        self.fails("RAIL_PLANE",rail.analyze,sample(dict(seg("A"),EndPoint=[100,0,1])),route("A"))
    def test_overlap_reject(self):
        s=sample(seg("A"))
        self.fails("INTERVAL",rail.analyze,s,route("A",lots=[dict(name="1",from_m=0,to_m=70),dict(name="2",from_m=50)]))
    def test_route_reverse_arc(self):
        a=dict(kind="arc",handle="B",layer="B",normal=[0,0,1],Center=[0,0,0],StartPoint=[1,0,0],EndPoint=[0,1,0],length=math.pi/2,TotalAngle=math.pi/2,Radius=1,StartAngle=0,EndAngle=math.pi/2)
        s=sample(a)
        rail.analyze(c,s,dict(name="rev",parts=[dict(path="B",reverse=True)],interval_m=math.pi/4))
        self.assertEqual(s["rail_segments"][0]["turn"],"우곡선")
        self.assertAlmostEqual(s["rail_stations"][1]["x"],math.sqrt(.5))
    def test_section_bounds(self):
        self.fails("SIZE",rail.analyze,sample(seg("A")),route("A",interval_m=.001))
    def test_mcp_no_paths(self):
        from jsonschema import Draft202012Validator
        for tool in ("review","rail","lots","survey"):
            schema=c.BY_NAME["zwcad_"+tool]["inputSchema"]
            self.assertFalse(Draft202012Validator(schema).is_valid(dict(drawing_id="a"*24,path="p")))
        self.assertEqual(len(c.TOOLS),21)
if __name__=="__main__":unittest.main(verbosity=2)

"""Offline regression checks for v3 civil calculations. No CAD operations."""
import sys,math,random,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import ZWCAD_MCP_2026 as m
import hj_engineering as eng, hj_quantity as q, hj_reports as rep
from hj_civil_tools import page

def poly(h,x=0,y=0,w=10,height=10):
    return dict(kind="polyline",closed=True,elevation=0,normal=[0,0,1],layer="A",handle=h,
                coordinates=[x,y,x+w,y,x+w,y+height,x,y+height],bulges=[0]*4,area=w*height,length=2*(w+height))

def snap(*rows):
    return dict(options={},time="t",unit="mm",rows=list(rows),layers=q.grouped(rows),drawing="test.dwg")
class TestEngineering(unittest.TestCase):
    def rejected(self,code,fn,*args):
        with self.assertRaises(m.Issue) as caught:fn(*args)
        self.assertEqual(caught.exception.code,code)
    def test_overlap_and_cut_union(self):
        s=snap(poly("A"),poly("B",5),poly("C",8,0,4),poly("D",10,0,7))
        opts=dict(name="all",include=["A","b"],exclude=["C","D"])
        v=eng.net(m,s,opts)
        self.assertEqual([v[k] for k in ("gross","overlap","union","deduction","net","outside")],[200,50,150,70,80,20])
        self.assertNotIn("net_sqm",v)
        self.rejected("NAME",eng.net,m,s,opts)
        s["options"]["conversion"]=dict(metres_per_unit=.1,verified=True,sqm_per_pyeong=3.3)
        v=eng.net(m,s,dict(opts,name="scaled"))
        self.assertAlmostEqual(v["net_sqm"],.8)
        self.assertAlmostEqual(v["net_pyeong"],.8/3.3)
    def test_area_edge_cases(self):
        s=snap(poly("A"),poly("B"),poly("C",-1,-1,20,20))
        self.assertEqual(eng.net(m,s,dict(name="1",include=["A","B"]))["net"],100)
        self.assertEqual(eng.net(m,s,dict(name="2",include=["A"],exclude=["C"]))["net"],0)
        for bad in (["A","a"],["A","X"]):self.rejected("HANDLES",eng.net,m,s,dict(name="x",include=bad))
        self.rejected("ELEVATION",eng.net,m,snap(poly("A"),dict(poly("B"),elevation=1)),dict(name="e",include=["A","B"]))
    def test_geometry_rejected(self):
        for kwargs in [dict(closed=False),dict(normal=[0,1,0]),dict(area=2),dict(bulges=[1,0,0,0]),
                       dict(coordinates=[0,0,3,2,1,2,4,0]),dict(coordinates=[0,0,1,0,1,1,0,0])]:
            self.rejected("BOUNDARY",eng.boundary,m,dict(poly("1"),**kwargs))
    def test_explicit_area_comparison(self):
        a,b=snap(poly("1")),snap(poly("2",w=12))
        eng.net(m,a,dict(name="a",include=["1"]))
        eng.net(m,b,dict(name="b",include=["2"]))
        p=dict(before_name="a",after_name="b")
        v=eng.compare_areas(m,a,b,[p])[0]
        self.assertEqual(v["net_delta"],20)
        self.assertNotIn("net_sqm_delta",v)
        self.rejected("PAIRS",eng.compare_areas,m,a,b,[p,p])
        self.rejected("NAME",eng.compare_areas,m,a,b,[dict(p,after_name="c")])
        b["areas"]["b"]["elevation"]=5
        self.rejected("BASIS",eng.compare_areas,m,a,b,[p])
    def test_rotation(self):
        rng=random.Random(25)
        for _ in range(500):
            arr=[rng.randrange(4) for k in range(rng.randint(1,100))]
            self.assertEqual(q.rotation(arr),min(arr[i:]+arr[:i] for i in range(len(arr))))
    def test_polyline_reverse(self):
        p=dict(poly("A"),bulges=[1,0,0,0])
        r=dict(p,coordinates=[10,10,10,0,0,0,0,10],bulges=[0,-1,0,0])
        self.assertEqual(q.fingerprint(p),q.fingerprint(r))
        self.assertNotEqual(q.fingerprint(p),q.fingerprint(dict(r,bulges=[0,1,0,0])))
    def test_geometry_compare(self):
        u=poly("1");v=dict(poly("2"),layer="B")
        a,b=snap(u,poly("2",15)),snap(v,poly("1",17))
        result=q.compare(a,b,"geometry")
        self.assertEqual(result["counts"],dict(added=1,removed=1,modified=1))
        self.assertEqual(result["matched_pairs"],1)
        self.assertEqual(q.compare(a,b)["counts"],dict(modified=2))
        amb=q.compare(snap(u,poly("3")),snap(v,dict(kind="text",layer="A",handle="4")),"geometry")
        self.assertEqual(amb["counts"],dict(ambiguous=3,unsupported=1))
    def test_curve_and_reverse(self):
        for sign in (-1,1):
            p=dict(poly("1"),closed=False,coordinates=[0,0,2,0,2,2],bulges=[sign,0],length=math.pi+2)
            a=eng.station_rows(p,100,math.pi/2,lateral=1)
            self.assertAlmostEqual(a[1]["x"],1)
            self.assertAlmostEqual(a[1]["y"],-sign)
            self.assertAlmostEqual(a[1]["offset_y"],1-sign)
            self.assertEqual(a[2]["segment"],2)
            self.assertAlmostEqual(a[-1]["station"],102+math.pi)
            b=eng.station_rows(p,0,2,True)
            self.assertEqual((b[0]["y"],b[-1]["x"]),(2,0))
            self.assertEqual(len(eng.station_rows(p,0,20)),2)
    def test_3d_and_paging(self):
        line=dict(kind="line",StartPoint=[0,0,0],EndPoint=[3,0,4],length=5,layer="L",handle="A")
        self.assertEqual(eng.station_rows(line,0,2.5)[1]["z"],2)
        s=snap(line)
        a=eng.chainage(m,s,dict(handle="A",name="line",interval=1,limit=3),page)
        b=eng.chainage(m,s,dict(name="line",offset=a["next_offset"]),page)
        self.assertEqual([p["distance"] for p in a["rows"]+b["rows"]],list(range(6)))
        self.assertRaises(ValueError,eng.station_rows,line,0,.0001)
        self.assertRaises(ValueError,eng.station_rows,dict(line,EndPoint=[0,0,5]),0,1)
    def test_arc_with_invalid_normal(self):
        arc=dict(kind="arc",length=math.pi,StartPoint=[1,0,0],EndPoint=[-1,0,0],Center=[0,0,0],TotalAngle=math.pi,normal=[0,0,1])
        self.assertAlmostEqual(eng.station_rows(arc,0,math.pi/2)[1]["y"],1)
        self.assertRaises(ValueError,eng.station_rows,dict(arc,normal=[0,1,0]),0,1)
    def test_schema(self):
        from jsonschema import Draft202012Validator
        self.assertEqual(len(m.TOOLS),18)
        for t in m.TOOLS:Draft202012Validator.check_schema(t["inputSchema"])
        self.assertEqual(rep.clean(" =bad"),"' =bad")
if __name__=="__main__":unittest.main(verbosity=2)


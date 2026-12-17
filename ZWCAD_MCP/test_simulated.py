import importlib.util as u,sys,math
import pathlib as p, tempfile, json, types, unittest.mock as mock
sys.path.append(str(p.Path(__file__).resolve().parent))
import ZWCAD_MCP_2026 as m
obj=types.SimpleNamespace
class Collection(list):
    @property
    def Count(self): return len(self)
    def Item(self,i):return self[i] if type(i)==int else next(x for x in self if x.Name==i)
    def AddLine(self,a,b):
        one,two=a.value,b.value
        e=entity("Line",Length=math.dist(one,two),StartPoint=one,EndPoint=two);self.append(e);return e
    def Add(self,name):
        e=layer(name);self.append(e);return e
    def AddCircle(self,center,r):
        e=entity("Circle",Radius=r,Circumference=math.tau*r,Area=math.pi*r*r);self.append(e);return e
    def AddLightWeightPolyline(self,coords):
        e=entity("Polyline",Coordinates=coords.value,Closed=False,Length=12,Area=6);self.append(e);return e
    def AddText(self,s,p,h):
        e=entity("Text",TextString=s,InsertionPoint=p.value,Height=h);self.append(e);return e
def layer(name='0'):
    return obj(Name=name,LayerOn=True,Lock=False,Freeze=False,color=7)
def entity(name,**kw):
    return obj(Handle='2A',ObjectName='ZcDb'+name,Layer='0',OwnerID=21,color=7,Move=lambda a,b:None,**kw)
def drawing(name):
    space=Collection()
    space.ObjectID=21
    ll=layer()
    d=obj(Name=name,FullName='',Path='',Active=True,ReadOnly=False,Saved=False,Layers=Collection([ll]),ModelSpace=space,GetVariable=lambda k:4 if k=='INSUNITS' else 0,
        ActiveLayer=ll,StartUndoMark=lambda:None,EndUndoMark=lambda:None,HandleToObject=lambda h:space[-1])
    return d
src=drawing('Old.dwg')
app=obj(Version="2026",ActiveDocument=src,Documents=obj(Count=1))
def add():
    app.Documents.Count+=1;app.ActiveDocument=drawing('New.dwg');return app.ActiveDocument
app.Documents.Add=add;app.Documents.Item=lambda i:src
m.connect=lambda:(app,app.ActiveDocument)
m.identity=lambda d:id(d)
c=m.Cad()
def call(name,fail=None,**kw):
    r=m.call(c,'zwcad_'+name,kw)
    assert (r['ok'] if fail is None else (not r['ok'] and r['code']==fail)),(name,r)
    return r
s=call('summary')
assert not s['editable_work']
did=s['drawing_id']
assert call('layers',drawing_id=did)['layers'][0]['name']=='0'
assert call('measure',drawing_id=did)['totals']==dict(length=0,area=0)
line={'op':'line','start':[0,0],'end':[3,4]}
for name,a in [('plan',dict(action=line)),('apply',dict(plan_id='0'*24,confirmed=True)),('save',dict(confirmed=True))]:
    call(name,fail="ORIGINAL_PROTECTED",drawing_id=did,**a)
call('work',fail='UNSAVED',drawing_id=did,mode='copy')
print("PASS empty model, original guard, unsaved-copy guard")
src.ModelSpace.extend([entity('Line',Length=5),entity('Polyline',Length=8,Closed=False,Area=100),
    entity('Polyline',Length=14,Area=12,Closed=True),entity('Circle',Circumference=10,Area=8),entity('BlockReference'),entity('Arc',ArcLength=2),entity('3dPolyline',Length=3)])
r=call('measure',drawing_id=did)
assert r['complete'] and r['totals']==dict(length=42.,area=20.) and r['by_layer']['0']['unmeasured']==1,r
r=call('measure',drawing_id=did,limit=2)
assert not r['complete'] and r['next_offset']==2 and r['totals']['area']==0
assert call('entities',drawing_id=did,limit=2,details=True)['matched']==2
src.ModelSpace.append(entity('Circle'))
assert call('measure',drawing_id=did)['failed']==1
print("PASS known geometry, open polyline area excluded, partial/failed flags")
w=call('work',drawing_id=did,mode='blank')
wd=w['drawing_id']; work=app.ActiveDocument
assert w['editable_work'] and w['drawing_id']!=did
call('layers',fail='TARGET',drawing_id=did)
def plan(a):return call('plan',drawing_id=wd,action=a)['plan_id']
def apply(pid,f=None):return call('apply',f,drawing_id=wd,plan_id=pid,confirmed=True)
pid=plan(line)
assert work.ModelSpace.Count==0
call('apply',fail='PARAMS',drawing_id=wd,plan_id=pid,confirmed=False)
assert apply(pid)['applied']['length']==5
apply(pid,"STALE")
print("PASS separate target, preview, confirmation and single-use plan")
for action in [dict(op='circle',center=[1,1],radius=2),dict(op='polyline',vertices=[[0,0],[3,0],[3,4]],closed=True),
               dict(op='text',point=[0,0],value='Name',height=1),dict(op='replace_text',value='Name2',handle='2A'),
               dict(op='set_color',color=1,handle='2A'),dict(op='move',handle='2A',delta=[1,0]),
               dict(op='new_layer',name='Test',color=7),dict(op='set_layer',handle='2A',layer='Test')]:
    assert apply(plan(action))['ok']
assert work.ModelSpace[-1].TextString=='Name2' and work.ModelSpace[-1].Layer=='Test'
print('PASS nine edit operations on simulated CAD objects')
call('plan','PARAMS',drawing_id=wd,action=dict(op='command',value='bad'))
call('plan','PARAMS',drawing_id=wd,action=dict(line,other=True))
call('plan','ZERO',drawing_id=wd,action=dict(line,start=[3,4]))
work.Layers.Item('Test').Lock=True
call('plan','LAYER',drawing_id=wd,action=dict(op='set_color',handle='2A',color=1))
pid=plan(line)
work.ModelSpace.append(entity("Line",Length=10))
apply(pid,'CHANGED')
pid=plan(line)
app.ActiveDocument=src
apply(pid,'TARGET')
app.ActiveDocument=work
call('save','PARAMS',drawing_id=wd,confirmed=True,path='test.dwg')
print("PASS invalid commands, locked layers, stale previews, drawing switch, arbitrary path blocked")
with tempfile.TemporaryDirectory() as td:
    root=p.Path(td).resolve()
    orig=root/'saved.dwg';orig.write_bytes(b'example-not-a-dwg')
    src.Saved=True;src.FullName=str(orig);src.Path=str(root);app.ActiveDocument=src
    def op(fn,ro):
        d=add();d.Name=p.Path(fn).name;d.FullName=fn;d.Path=str(p.Path(fn).parent);d.Saved=True
        return d
    app.Documents.Open=op
    with mock.patch.object(p.Path,'home',return_value=root):
        did=call('summary')['drawing_id']
        copy=call('work',drawing_id=did,mode='copy')
        assert copy['editable_work']
        dest=p.Path(app.ActiveDocument.FullName)
        assert dest!=orig and dest.read_bytes()==orig.read_bytes()
        def save(fn):
            app.ActiveDocument.FullName=fn;app.ActiveDocument.Name=p.Path(fn).name
            with open(fn,'xb') as f:f.write(b'copy')
        app.ActiveDocument.SaveAs=save
        ss=call('save',drawing_id=copy["drawing_id"],confirmed=True)
        assert p.Path(app.ActiveDocument.FullName).read_bytes()==b'copy' and orig.read_bytes()==dest.read_bytes()
print("PASS exclusive separate work copy, save-as without altering input")


import hj_quantity as q,hj_reports as rep,install
assert rep.clean("=1+2")=="'=1+2" and rep.clean(-3)==-3
assert rep.clean("   @cmd").startswith("'")
semi=dict(kind="polyline",closed=False,coordinates=[0,0,2,0,2,3],bulges=[1.,0.],length=math.pi+3)
segments=q.stations(semi,100)["segments"]
assert math.isclose(segments[0]["length"],math.pi) and segments[1]["shape"]=="line"
try:q.stations(dict(semi,length=1))
except ValueError:pass
else:raise AssertionError("unverified station")
assert q.compare({"drawing":"before","rows":[dict(handle="42",kind="line",layer="A")],"layers":[]},{"drawing":"after","rows":[],"layers":[]})["counts"]=={"removed":1}
print("PASS mixed arc stationing, bad lengths rejected, formula injection guard, deletion detection")
with tempfile.TemporaryDirectory() as tmp:
    root=p.Path(tmp);cfg=root/"config.toml"
    orig=b'# untouched\n[mcp_servers.existing]\ncommand="kept"\n'
    cfg.write_bytes(orig)
    with mock.patch.object(install,"check",return_value={"ok":True}),mock.patch.object(rep,"setup_excel",return_value=True):
        assert install.update(root,p.Path(install.__file__))["changed"]
        assert not install.update(root,p.Path(install.__file__))["changed"]
        assert install.update(root,p.Path(install.__file__),True)["changed"]
        assert cfg.read_bytes()==orig
        cfg.write_bytes(orig+b'[mcp_servers.zwcad]\ncommand="third-party"\n')
        try:install.update(root,p.Path(install.__file__))
        except m.Issue as ex:assert ex.code=="CONFLICT"
        else:raise AssertionError("conflicting server")
print("PASS isolated install, repeat, byte-identical restore and conflict guard")


import subprocess as sp,sys,os,json,shutil,threading,time,datetime,pathlib
from pathlib import Path
def ts(): return datetime.datetime.now().astimezone().isoformat(timespec="milliseconds")
class Codex:
    def __init__(self,log,timeout=180):
        self.log=Path(log) if log else None;self.seq=0
        self.p=sp.Popen([shutil.which("codex"),"app-server"],stdin=sp.PIPE,stdout=sp.PIPE,stderr=sp.DEVNULL,creationflags=sp.CREATE_NO_WINDOW)
        self.timer=threading.Timer(timeout,self.p.kill); self.timer.daemon=True;self.timer.start()
        self.rpc("initialize",clientInfo={"name":"hj_zwcad_check","version":"2.0"},capabilities={"experimentalApi":True})
        self.send({"method":"initialized","params":{}})
        self.thread=self.rpc("thread/start",ephemeral=True,cwd=os.getcwd())["thread"]["id"]
        for i in range(15):
            data=self.rpc("mcpServerStatus/list",serverName="zwcad",threadId=self.thread,detail="toolsAndAuthOnly")["data"]
            if data and data[0].get("tools"):break
            time.sleep(.5)
        self.server_info=data[0].get("serverInfo") if data else None
        self.tools=list(data[0]["tools"]) if data else []
        self.record("mcpServerStatus/list",{},{"pid":self.p.pid,"tools":self.tools})
        assert "zwcad_summary" in self.tools
    def record(self,method,args,r):
        if self.log is None:return
        with self.log.open("a",encoding="utf-8") as f:
            f.write(json.dumps(dict(time=ts(),method=method,args=args,result=r),ensure_ascii=False)+"\n")
        print(method,str(r)[:460],flush=True)
    def send(self,x):
        self.p.stdin.write((json.dumps(x)+"\n").encode());self.p.stdin.flush()
    def rpc(self,method,**kw):
        self.seq+=1
        self.send(dict(id=self.seq,method=method,params=kw))
        while True:
            row=self.p.stdout.readline()
            if not row:raise RuntimeError("Codex ended")
            v=json.loads(row)
            if "method" in v:
                if "id" in v: raise RuntimeError("Interactive request: "+v["method"])
            elif v.get("id")==self.seq:
                if "error" in v:raise RuntimeError(v["error"])
                return v["result"]
    def tool(self,k,expect=None,**kw):
        name="zwcad_"+k
        x=self.rpc("mcpServer/tool/call",threadId=self.thread,server="zwcad",tool=name,arguments=kw)
        r=json.loads(x["content"][0]["text"])
        assert x.get("structuredContent",r)==r
        self.record(name,kw,r)
        assert (r["ok"] if not expect else r.get("code")==expect),r
        return r
    def close(self):
        self.timer.cancel()
        self.p.stdin.close()
        try:self.p.wait(timeout=6)
        except sp.TimeoutExpired:self.p.kill();self.p.wait()
    def __enter__(self):return self
    def __exit__(self,*a): self.close()

"""Read-only batch access for ZWCAD IDispatch. No mutators or externally supplied names."""
class ReadProxy:
    __slots__=("raw","cache","kind","values")
    def __init__(self,raw,cache,kind=None):
        self.raw=raw
        self.cache=cache
        self.kind=kind
        self.values={}
    def __getattr__(self,key):
        if key in self.values:return self.values[key]
        if key=="GetBulge":
            k=(self.ObjectName,key)
            if k not in self.cache:self.cache[k]=self.raw.GetIDsOfNames(0,key)
            def bulge(i):
                try:return self.raw.Invoke(self.cache[k],0,1,True,int(i))
                except Exception:
                    from win32com.client import dynamic
                    return dynamic.Dispatch(self.raw).GetBulge(i)
            self.values[key]=bulge
            return bulge
        if key in ("GetBoundingBox","GetText"):
            from win32com.client import dynamic
            return getattr(dynamic.Dispatch(self.raw),key)
        if key.startswith("_"):raise AttributeError(key)
        if not self.kind and key not in ("Handle","ObjectName","Layer","OwnerID"):
            self.kind=self.ObjectName
        k=(self.kind,key)
        if k not in self.cache:
            self.cache[k]=self.raw.GetIDsOfNames(0,key)
        v=self.raw.Invoke(self.cache[k],0,2,True)
        self.values[key]=v
        return v

def iterator(collection,start,stop,kind=None):
    """Check the first handle at each batch boundary. Fall back to indexed reads."""
    import pythoncom
    cache={};current=start
    if start>=stop:return
    if hasattr(collection,"_oleobj_"):
        try:
            enum=collection._oleobj_.Invoke(-4,0,3,True).QueryInterface(pythoncom.IID_IEnumVARIANT)
            if start:enum.Skip(start)
            while current<stop:
                n=min(128,stop-current)
                items=enum.Next(n)
                if len(items)!=n:break
                group=[ReadProxy(getattr(v,"_oleobj_",v),cache,kind) for v in items]
                if group[0].Handle!=collection.Item(current).Handle or group[-1].Handle!=collection.Item(current+n-1).Handle:break
                for e in group:
                    current+=1
                    yield e
        except (pythoncom.com_error,AttributeError,TypeError):
            pass
    for i in range(current,stop):yield collection.Item(i)

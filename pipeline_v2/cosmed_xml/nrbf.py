"""Minimal MS-NRBF (.NET BinaryFormatter) reader, standard library only."""
import struct
PRIM={1:('?',1),2:('B',1),6:('d',8),7:('h',2),8:('i',4),9:('q',8),10:('b',1),11:('f',4),12:('q',8),13:('Q',8),14:('H',2),15:('I',4),16:('Q',8)}
class Ref:
    __slots__=('id',)
    def __init__(s,i): s.id=i
class Obj(dict):
    pass
class R:
    def __init__(s,b): s.b=b; s.p=0; s.objs={}; s.classes={}; s.root=None
    def u8(s): v=s.b[s.p]; s.p+=1; return v
    def i32(s): v=struct.unpack_from('<i',s.b,s.p)[0]; s.p+=4; return v
    def lps(s):
        n=0; sh=0
        while True:
            c=s.u8(); n|=(c&0x7f)<<sh; sh+=7
            if c<0x80: break
        v=s.b[s.p:s.p+n].decode('utf-8','replace'); s.p+=n; return v
    def prim(s,t):
        if t==18 or t==5: return s.lps()
        if t==3:  # char, utf8 single
            c=s.u8(); n=1 if c<0x80 else 2 if c<0xE0 else 3 if c<0xF0 else 4
            v=s.b[s.p-1:s.p-1+n].decode('utf-8','replace'); s.p+=n-1; return v
        f,n=PRIM[t]; v=struct.unpack_from('<'+f,s.b,s.p)[0]; s.p+=n; return v
    def classinfo(s):
        oid=s.i32(); name=s.lps(); n=s.i32(); names=[s.lps() for _ in range(n)]; return oid,name,names
    def mti(s,n):
        bt=[s.u8() for _ in range(n)]; add=[]
        for t in bt:
            if t in (0,7): add.append(s.u8())
            elif t==3: add.append(s.lps())
            elif t==4: add.append((s.lps(),s.i32()))
            else: add.append(None)
        return list(zip(bt,add))
    def values(s,oid,name,names,types):
        o=Obj(); o['__class']=name; s.objs[oid]=o
        for nm,(bt,ad) in zip(names,types):
            if bt==0: o[nm]=s.prim(ad)
            else: o[nm]=s.record()
        return o
    def nulls(s,k): s.pending_nulls=k
    def record(s):
        t=s.u8()
        if t==0: s.root=s.i32(); s.p+=12; return s.record()
        if t==12: s.i32(); s.lps(); return s.record()
        if t==5:
            oid,name,names=s.classinfo(); types=s.mti(len(names)); s.i32()
            s.classes[oid]=(name,names,types); return s.values(oid,name,names,types)
        if t==4:
            oid,name,names=s.classinfo(); types=s.mti(len(names))
            s.classes[oid]=(name,names,types); return s.values(oid,name,names,types)
        if t==3:
            oid,name,names=s.classinfo(); s.i32(); raise ValueError('ClassWithMembers (no types) not supported')
        if t==1:
            oid=s.i32(); mid=s.i32(); name,names,types=s.classes[mid]
            s.classes[oid]=(name,names,types); return s.values(oid,name,names,types)
        if t==6: oid=s.i32(); v=s.lps(); s.objs[oid]=v; return v
        if t==8: pt=s.u8(); return s.prim(pt)
        if t==9: return Ref(s.i32())
        if t==10: return None
        if t==13: return ('NULLS',s.u8())
        if t==14: return ('NULLS',s.i32())
        if t==15:
            oid=s.i32(); n=s.i32(); pt=s.u8(); a=[s.prim(pt) for _ in range(n)]; s.objs[oid]=a; return a
        if t in (16,17):
            oid=s.i32(); n=s.i32(); a=s.elems(n); s.objs[oid]=a; return a
        if t==7:
            oid=s.i32(); at=s.u8(); rank=s.i32(); lens=[s.i32() for _ in range(rank)]
            if at in (3,4,5): [s.i32() for _ in range(rank)]
            (bt,ad),=s.mti(1); n=1
            for L in lens: n*=L
            a=[s.prim(ad) for _ in range(n)] if bt==0 else s.elems(n)
            s.objs[oid]=a; return a
        if t==11: return 'END'
        raise ValueError(f'unknown record {t} at {s.p-1}')
    def elems(s,n):
        a=[]
        while len(a)<n:
            v=s.record()
            if isinstance(v,tuple) and v and v[0]=='NULLS': a.extend([None]*v[1])
            else: a.append(v)
        return a
    def parse(s):
        top=[]
        while s.p<len(s.b):
            v=s.record()
            if v=='END': break
        return s.objs.get(s.root)
def resolve(rd,x,depth=0,seen=None):
    if depth>60: return x
    if isinstance(x,Ref): x=rd.objs.get(x.id)
    if isinstance(x,Obj):
        if x.get('__class')=='System.Guid':
            a=x; import uuid
            b=struct.pack('<ihh8B',a['_a'],a['_b'],a['_c'],*[a['_'+c] for c in 'defghijk'])
            return str(uuid.UUID(bytes_le=b))
        return {k:resolve(rd,v,depth+1) for k,v in x.items()}
    if isinstance(x,list): return [resolve(rd,v,depth+1) for v in x]
    return x
def load(b):
    rd=R(b); root=rd.parse(); return rd,root

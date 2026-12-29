"""Translate measured Firehawk and AMPLIFi serial amp graphs to experimental Pro X records."""
from dataclasses import dataclass, replace
import hashlib
import math
from pathlib import Path
import struct

from firmware import Container, read_image, require, word

from tmf_names import NAMES, NATIVE, VERSIONS

PORTS = {128:(1,2), 256:(4,1,2,5,3), 257:(4,1,2,5,3), 258:(1,2,4,3),
         259:(4,3,2,9,5,6,7,8,1), 260:(2,1), 261:(1,2,3,4)}
END = struct.pack(">III",270,0,16)


def words(raw):
    return struct.unpack(f">{len(raw)//4}I",raw)


def data_pool(data):
    pos = 24
    for section in range(7):
        n = word(data,pos+16)*4
        require(word(data,pos)==section and pos+36+n<=len(data), "Invalid section.")
        pos += 36+n
    pool = data[pos-n+512:pos]
    require(pool[:4]==b"(&~^" and word(pool,20)*4==len(pool),"Invalid model data.")
    def at(index):
        require(index < word(pool,8), "Missing Firehawk model.")
        length, start = struct.unpack_from(">II",pool,24+index*8)
        require(0<length and start+length<=len(pool)//4,"Short model data.")
        return words(pool[start*4:(start+length)*4])
    return at


def graph(w,pool):
    sel = w[w[2]+1]
    require(sel>>16==96 and pool[:3]==(2,2,18),"Unknown graph type.")
    p = pool[13]+7*(sel&65535)
    n, start = pool[p+2:p+4]
    require(3<=n<=64 and start+20*n<=len(pool),"Invalid graph length.")
    nodes = [pool[k:k+20] for k in range(start,start+20*n,20)]
    for i,r in enumerate(nodes):
        require(r[0]==r[5]==i and r[7]==int(i>0) and r[9]==int(i+1<n)
                and (not i or r[8]==nodes[i-1][2]),"Non-serial amp graph.")
        require(r[4]==(4 if not i else 8 if i==n-1 else 0),"Invalid graph boundaries.")
    ops = tuple(r[6] for r in nodes[1:-1])
    require(set(ops)<=PORTS.keys() and ops[-1]==128,"Unsupported amp stage.")
    return ops


def expand_grid(knobs,points):
    """Represent a two-knob 3x3 surface as a 3x3x3 volume, invariant on the middle axis."""
    a,b=knobs
    require(a!=b and 0<=a<5 and 0<=b<5 and len(points)==9,"Invalid two-control grid.")
    # Keep both significant axes in their original order. Fill the spare axis
    # with identical rows so the third control cannot change the surface.
    spare=next(i for i in (1,2,0,4,3) if i not in knobs)
    volume=tuple(points[3*i+j] for i in range(3) for _ in range(3) for j in range(3))
    return [a,spare,b],volume


def controls(w,expanded=None):
    settings, tables = {}, {}
    for j in range(w[10],w[4],4):
        node,port,idx,n = w[j:j+4]
        dest = w[node+1]-1,port
        require(n==1 and node<w[2] and idx<w[2] and dest not in settings,"Invalid stage setting.")
        if dest[0]>0:
            settings[dest] = w[idx+1]
    t = w[w[6]:w[10]]
    links = [t[j:j+4] for j in range(t[10],t[12],4)]
    for j in range(t[8],t[8]+4*t[9],4):
        table,_,start,n = t[j:j+4]
        outputs = [b for a,b,_,_ in links if a==table]
        require(len(outputs)==1 and start+n<=len(t),"Invalid table output.")
        addr = t[t[6]+8*outputs[0]+5]
        node,port,flag = t[addr:addr+3]
        dest = w[node+1]-1,port
        inputs = sorted((order,k) for k,b,_,order in links if b==table)
        knobs = [k for _,k in inputs]
        points = t[start:start+n]
        if (len(knobs),n)==(2,9):
            require(t[t[6]+8*table+1]==6 and [order for order,_ in inputs]==[0,1],
                    "Unexpected two-control grid.")
            knobs,points=expand_grid(knobs,points)
            n=len(points)
            if expanded is not None:
                expanded.append(dest)
        fmt = {(1,9):0,(2,19):1,(3,27):4}.get((len(knobs),n))
        require(flag==1 and dest in settings and dest not in tables and fmt is not None
                and all(0<=k<=4 for k in knobs),"Unsupported control mapping.")
        descriptor = fmt<<24 | sum(k<<(16-8*i) for i,k in enumerate(knobs))
        require(all(math.isfinite(struct.unpack(">f",struct.pack(">I",x))[0]) for x in points),
                "Invalid control point.")
        tables[dest] = descriptor,points
    return settings,tables


def encode(ops,settings,tables):
    expected = {(i,j) for i,op in enumerate(ops,1) for j in PORTS[op]}
    require(settings.keys()==expected and tables.keys()<=expected,"Stage parameters disagree.")
    require(tables[len(ops),1][0]==3<<16,"Unknown drive curve.")
    # The final channel-volume response is common to the measured HD preamps.
    # Keep the Firehawk output trim intact. No extra gain.
    ops = ops+(128,)
    settings = {**settings,(len(ops),1):0,(len(ops),2):0}
    level = (-60.,-44.625,-31.5,-20.625,-12.,-5.625,-1.5,-.375,0.)
    tables = {**tables,(len(ops),1):(5<<16, words(struct.pack(">9f",*level)))}
    pairs = [(0x10000000,0),(0x10000001,0x211)]
    for i,op in enumerate(ops,1):
        for p in PORTS[op]:
            pairs.append((0x20000000 | i<<10 | p,settings[i,p]))
        for p in PORTS[op]:
            if (i,p) not in tables:
                continue
            desc, points = tables[i,p]
            pairs.append((0x40000000 | i<<10 | p,desc))
            for j in (list(range(1,19))+[0] if len(points)==19 else range(len(points))):
                pairs.append((0x50000000 | j<<22 | i<<10 | p,points[j]))
    pairs.extend((0x20010000|p,v) for p,v in ((1,0x3f800000),(7,0),(4,0),(5,1),(6,0)))
    pairs.extend((0x30000000+i,0x3f000000) for i in range(6))
    data = b"".join(struct.pack(">II",*pair) for pair in pairs)
    route = b"".join(struct.pack(">III",op,0,0) for op in ops)+END
    return data,route


@dataclass(frozen=True)
class Trial:
    name: str
    data: bytes
    route: bytes
    settings: int
    curves: int
    points: int
    tone: Path = None
    tone_hash: str = ""
    grids: int = 0
    preamp: bool = False

    @property
    def size(self):
        return len(self.data)

    def record(self,selector):
        return self.data[:4]+struct.pack(">I",selector)+self.data[8:]

    def with_tone(self,path,raw,values):
        data = bytearray(self.data)
        for i,value in enumerate(values):
            struct.pack_into(">I",data,len(data)-44+i*8,value)
        return replace(self, data=bytes(data), tone=path, tone_hash=hashlib.sha256(raw).hexdigest())


class Library:
    def preamp_view(self):
        # A TMF serial graph has no separate HD power stage. Keep the original
        # conversion, use the preamp descriptor and an independent chain.
        from copy import copy
        if not hasattr(self,"_pre"):
            view=copy(self)
            view.entries={key+" Pre":replace(t,name=t.name+" Pre",preamp=True) for key,t in self.entries.items()}
            self._pre=view
        return self._pre

    def __init__(self, path, tone_path=None):
        from catalogs import tmf_identifiers, farm_tone
        from bank import SOURCES
        from prox import reference
        self.source = Path(path)
        self.image = read_image(self.source)
        self.digest = hashlib.sha256(self.image).hexdigest()
        version = next((k for k in VERSIONS if SOURCES[k][1]==self.digest),None)
        require(version, "Choose Firehawk FX or 1500 v1.30, or AMPLIFi TT v2.61.")
        self.title = version
        data = Container.parse(self.image).unpack()
        at = data_pool(data)
        pool = at(0)
        self.entries = {}
        self.native = {}
        self.graphs = {}
        for i,key in tmf_identifiers(data,*VERSIONS[version], indexed=True):
            if key in NATIVE:
                self.native[key]=NATIVE[key]
                continue
            require(key in NAMES and key not in self.entries,"Unexpected TMF model.")
            w = at(i+1)
            ops = graph(w,pool)
            expanded=[]
            settings,tables = controls(w,expanded)
            if key in ("BritPlexiJumpLead", "CaliDiamondPlate"):
                self.graphs[key] = ops,settings,tables
            encoded,route = encode(ops,settings,tables)
            expected,length = reference()[1][key]
            require(len(route)==length and hashlib.sha256(encoded[8:]+route).hexdigest()==expected,
                    f"{NAMES[key]} differs from the verified offline reference.")
            self.entries[key] = Trial(NAMES[key],encoded,route,len(settings),len(tables),
                                      sum(len(pts) for _,pts in tables.values()),grids=len(expanded))
        require(self.entries.keys()==NAMES.keys(),"Missing source models.")
        require(self.native==({} if version.startswith("AMPLIFi") else NATIVE),"Incomplete HD directory.")
        self.farm_key = None
        tone = farm_tone(tone_path) if tone_path is not False else None
        if tone:
            trial = self.entries["MississippiCriminal"].with_tone(*tone)
            self.farm_key = "FarmCriminal-"+trial.tone_hash
            self.entries[self.farm_key] = trial

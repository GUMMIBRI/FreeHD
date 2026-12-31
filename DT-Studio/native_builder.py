"""Local DT50 Head experiment. Restricted to the validated Heavy 30 v1 layout."""
import collections,struct,math
from types import SimpleNamespace
from pathlib import Path
import codec
from dt_bank import Bank
from dt_nam import HEAVY, ORDER, LAB_BASE, capture, build
def words48(b,n):
    return [int.from_bytes(b[i:i+6],'little') for i in range(0,6*n,6)]
def read(bank):
 d=bank.dsp

 b=b''.join(d[i:i+4][::-1] for i in range(0,len(d),4))
 pm={};dm={};counts=collections.Counter()
 p=0x1614
 while p<0x80188:
    typ,n,a=struct.unpack_from('<III',b,p); counts[typ]+=1;p+=12
    dest=pm if typ in (2,5) else dm
    if typ==5:
        v=words48(b[p:p+6*n],n)
        p+=12*((n+1)//2)
    elif typ in (1,2): v=[0]*n
    elif typ==4: v=struct.unpack_from(f'<{n}I',b,p);p+=4*n
    elif typ==3: v=struct.unpack_from(f'<{n}H',b,p);p+=4*((n+1)//2)
    else: raise ValueError((typ,p))
    dest.update(enumerate(v,a))
 assert p==0x80188 and b[p:p+4]==bytes(4)
 pm.update(enumerate(words48(b[p+12:p+12+1536],256),0x90000))
 assert pm[0x90005]==0x063e00090496
 return pm,dm

def rev(b):
    assert len(b)%4==0
    return b''.join(b[i:i+4][::-1] for i in range(0,len(b),4))
def putpm(d,addr,old,new):
    q=0x1614
    while q<0x1800c:
        typ,n,base=struct.unpack_from('>III',d,q);q+=12
        if typ==5 and base<=addr<base+n:
            size=12*((n+1)//2)
            raw=bytearray(rev(d[q:q+size]));o=(addr-base)*6
            assert int.from_bytes(raw[o:o+6],'little')==old
            raw[o:o+6]=new.to_bytes(6,'little')
            d[q:q+size]=rev(raw)
            return
        q+=({1:0,2:0,3:4*((n+1)//2),4:4*n,5:12*((n+1)//2)}[typ])
    raise ValueError(addr)
def image(heavy,record,trim,title):
    if not __debug__ or heavy.hash!=HEAVY or heavy.pid!=2:
        raise ValueError("Choose DT50 Head Heavy 30 v1 as your base file.")
    if not -18<=trim<=12 or not 1<=len(title)<=48 or not title.isprintable():
        raise ValueError("Use a short name and an input trim between -18 and +12 dB.")
    def dormant(a,z):
        assert all(k.pos+4+k.size<=a or k.pos>=z for k in heavy.slots)
    from native_voice import emit,MODEL,PM,DM,RINGS,RANGES,RESET_TABLE,transpose

    w,table,co=parameters(heavy,record,dormant)
    ref=[v/32768 for v in w[-6:]]
    sec,s=emit(ref,trim)
    code=next(i.words for i in sec if i.kind=='pm')
    assert PM+len(code)<=0xc1555 and MODEL+2040<=0xe2000
    assert all(a.addr+len(a.words)<=0xbce00 for a in sec if a.kind=='dm')
    d=bytearray(heavy.dsp)
    # Split one continuous boot data load around two unused former full amps.
    start=0x4d7f0+4
    base=0x5d0faa
    end0=0x66628
    assert struct.unpack_from('>III',d,0x2662c)==(4,0xfffc,base)
    assert (end0-heavy.base)//4==0xfffc
    bootcode=rev(b''.join(v.to_bytes(6,'little') for v in code)+bytes(6*(len(code)%2)))
    insert=struct.pack('>III',5,len(code),PM)+bootcode
    insert+=struct.pack('>III',4,2040,MODEL)+struct.pack('>2040I',*(table+co[:-2]))
    end=start+len(insert)+12
    assert end<=0x505e0
    dormant(start,end)
    struct.pack_into('>I',d,0x26630,(start-heavy.base)//4)
    d[start:end]=insert+struct.pack('>III',4,(end0-end)//4,base+(end-heavy.base)//4)
    a=0x6b344
    assert a==0x6b344 and heavy.relocate(RESET_TABLE)==a
    dormant(a,a+680)
    struct.pack_into('>170I',d,a,*table)
    assert [i+1 for i,k in enumerate(heavy.slots) if k.selector==0x1005]==[23]
    putpm(d,0x93e78,0x063e0009098c,0x063e00000000+s['INIT'])
    putpm(d,0x90911,0xa00100000000,0x063e00000000+s['GATE'])
    label=title.encode("utf8")
    tag=b"DTNAM01"+bytes([len(label)])+label
    dormant(a+680,a+680+len(tag))
    d[a+680:a+680+len(tag)]=tag
    assert len(d)==len(heavy.dsp)
    pm,dm=read(SimpleNamespace(dsp=d))
    op,od=read(heavy)
    assert [i for i in sorted(op) if op[i]!=pm[i]]==[0x90911,0x93e78]
    assert [pm[PM+j] for j in range(len(code))]==code
    assert not any(a in od for a in range(MODEL,MODEL+2040))
    assert not any(a in od for a in range(DM,DM+512))
    assert not any(a in od for a in range(0xc18c0,0xc2000))
    assert [dm[MODEL+j] for j in range(2040)]==table+co[:-2]
    for k in heavy.slots:
        a=struct.unpack_from('>I',d,k.ptr)[0]
        assert heavy.relocate(a)==k.pos
        assert all(dm[a+i]==od[a+i] for i in range(k.size//4+1))
    return bytes(d),s

def make(base, path, title, points, trim):
    heavy=Bank(Path(base).read_bytes(),2)
    codec.check(heavy.hash==HEAVY, "Select the original Heavy 30 v1 for DT50 Head.")
    raw,name,cab,ok=capture(path)
    record=build(path,points)
    codec.check(ok and capture(path)[0]==raw,"Choose the same 48 kHz A2 Lite capture again.")
    d,s=image(heavy,record,trim,title)
    stream,pages=codec.rewrite(heavy.stream,d.translate(codec.REV))
    vaf=codec.wrap(heavy.raw,stream)
    result=Bank(vaf,2)
    codec.check(result.dsp==d and result.controller_ok and result.slots[22].name==title,"VAF readback failed")
    codec.check(result.stream[:156788]==heavy.stream[:156788] and
                [v.key for v in result.slots]==[v.key for v in heavy.slots],"Changed controller or model records")
    original,_=codec.rewrite(result.stream,heavy.dsp.translate(codec.REV))
    codec.check(original==heavy.stream,"Base reconstruction failed")
    doc=dict(format="DT50 Head A2 Lite experiment 1",source=name,includes_cab=cab,
             capture_sha256=codec.sha(raw),precision_bits=24,channels=3,
             title=title,normal_slot=23,base_sha256=heavy.hash,sha256=result.hash,
             hardware_verified=False,changed_pages=len(pages),input_trim_db=trim,
             reference=dict(zip(ORDER,points)),voice="A III",symbols={k:s[k] for k in ("INIT","GATE","VOICE")})
    return result,doc

def export(parent,base,path,title,points,trim):
    from nam_library import PAUSED
    raise ValueError(PAUSED)

def parameters(heavy,record,dormant):
    from native_voice import MODEL, RINGS, RANGES, transpose
    w=struct.unpack('>1584I',record)
    assert w[:4]==(0x41325034,2,1871,48000)
    table=list(w[4:174])
    def move(v):return MODEL+(v-LAB_BASE) if v<LAB_BASE+2040 else RINGS+(v-LAB_BASE-2040)
    for j in [2,3,4,6,8]+[9+7*i+k for i in range(23) for k in (0,2,6)]:
        assert LAB_BASE<=table[j]<LAB_BASE+21150
        table[j]=move(table[j])
    nxt=RINGS+48
    alloc={3588:iter(RANGES[1:4]),1518:iter(RANGES[4:])}
    for j in range(9,170,7):
        length=table[j+1]
        if length in alloc:
            base,n=next(alloc[length])
            assert n==length
        else:
            base=nxt
            nxt+=length
        table[j]=table[j+2]=base
    assert nxt==RINGS+3792
    for addr,n in RANGES:
        if addr>0x500000:
            a=heavy.relocate(addr)
            dormant(a,a+4*n)
    data=struct.pack('<1404I',*w[174:-6])
    co=[int.from_bytes(data[i:i+3],'little')<<8 for i in range(0,len(data),3)]
    table[5]=co[-2]
    assert len(co)==1872 and co[-1]==0

    transpose(table,co)
    return w,table,co

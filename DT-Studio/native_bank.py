"""DT50 Head offline candidate. No disk VAF writer and no MIDI calls."""
import struct

import codec
from nam_level import MIN_DB, MAX_DB
from dt_bank import Bank
from dt_nam import HEAVY
from native_builder import parameters, read, putpm, rev
from native_voice import emit, clears, PM, DM, MODEL, RANGES

# Spans in the exact Heavy 30 layout. Each is outside reachable model and ring storage.
REGIONS = (
    ((0x31fd8,0x32fc0),(0x35f70,0x37038)),
    ((0x38108,0x39030),(0x542f8,0x55a58)),
    ((0x27ff4,0x28f4c),(0x29d44,0x2a9fc),(0x30138,0x30ca8)),
)
HOSTS = (23,21,28)
HEADER = 0x6b344 + 680


def constructor(slot, selector, parts):
    src = [f"""
INIT_{slot}:
 DM(ITMP)=R0; DM(ITMP+1)=R1;
 R0=I0; R1=0xb8b9d; COMP(R0,R1); IF NE JUMP NORMAL;
 R0=DM(0x5d007b); R1={selector}; COMP(R0,R1); IF NE JUMP NORMAL;
 DM(ITMP+2)=I0; DM(ITMP+3)=I1; DM(ITMP+4)=M1;
 DM(ITMP+5)=L0; DM(ITMP+6)=L1;
 L0=0; L1=0; M1=1;
 I1={MODEL};
"""]
    for n,(addr,count) in enumerate(parts):
        src.append(f"""
 I0={addr};
 LCNTR={count}, DO COPY_{slot}_{n} UNTIL LCE;
 R0=DM(I0,M1);
 COPY_{slot}_{n}: DM(I1,M1)=R0;
""")
    src.append(f"""
 I1={DM+256};
 LCNTR=7, DO CAL_{slot} UNTIL LCE;
 R0=DM(I0,M1);
 CAL_{slot}: DM(I1,M1)=R0;
 JUMP CLEAN;
""")
    return "".join(src)


def finalize():
    return f"""
CLEAN:
 R0=0;
 {clears()}
 DM(FILTER)=R0; DM(FILTER+1)=R0; DM(FILTER+2)=R0;
 M1=DM(ITMP+4); L0=DM(ITMP+5); L1=DM(ITMP+6);
 I0=DM(ITMP+2); I1=DM(ITMP+3);
 R0=VOICE; DM(0x5d0079)=R0;
NORMAL:
 R0=DM(ITMP); R1=DM(ITMP+1);
 JUMP 0x9098c;
.section dm 0xbcd80
ITMP: .space 7
"""


def candidate(base, assignments):
    """Normal slot to (title, record, input dB[, output dB])."""
    if not __debug__ or base.pid!=2 or base.hash!=HEAVY:
        raise ValueError("Use the previous Heavy 30 v1 DT50 Head image.")
    if not assignments or not set(assignments).issubset(HOSTS):
        raise ValueError("Choose up to three distinct NAM hosts from Normal 21, 23 and 28.")
    d=bytearray(base.dsp)
    claimed=[]
    def dormant(a,z):
        assert 0x26638 <= a < z <= 0x6cc34
        assert all(k.pos+4+k.size<=a or k.pos>=z for k in base.slots)
        assert not a<base.split+12 or z<=base.split
    def claim(a,z):
        dormant(a,z)
        assert all(b<=a or z<=t for t,b in claimed)
        claimed.append((a,z))
    for a,n in RANGES:
        if a>0x500000:
            claim(base.relocate(a), base.relocate(a)+4*n)
    op,od=read(base)
    hooks={}
    ctors=[]
    tag=b"DTNAM02"+bytes([len(assignments)])
    for spans,(slot,entry_data) in zip(REGIONS,sorted(assignments.items())):
        title,record,trim,output = (*entry_data,0) if len(entry_data)==3 else entry_data
        if type(output) not in (float,int) or not MIN_DB <= output <= MAX_DB:
            raise ValueError("Invalid NAM output trim.")
        if not title.strip() or not title.isprintable() or len(title)>48 or not -18<=trim<=12:
            raise ValueError("Invalid capture name or input trim.")
        host=base.slots[slot-1]
        assert sum(s.selector==host.selector for s in base.slots)==1
        # Read the actual constructor pointer copied on module 8 recall.
        entry=od[0x5d0dc9+6*(host.selector-0x1000)]
        assert entry=={21:0x93e6d,23:0x93e76,28:0x93ecd}[slot]
        hooks[slot]=entry+2
        words,table,weights=parameters(base,record,dormant)
        refs=[v/32768 for v in words[-6:]]
        assert all(0<=x<=1 for x in refs) and refs[-1]>=0.099
        # Scale final Ch Vol after the network and tone stack, before the existing clamp.
        refs[-1]=10**(output/20)/max(.1,refs[-1])
        payload=struct.pack(">2040I7f",*(table+weights[:-2]),*refs,10**(trim/20))
        parts=[]
        for start,end in spans:
            count=min(len(payload),end-start)
            if not count:break
            claim(start,start+count)
            addr=0x5d0faa+(start-base.base)//4
            assert base.relocate(addr)==start and count%4==0
            d[start:start+count]=payload[:count]
            payload=payload[count:]
            parts.append((addr,count//4))
        assert not payload and parts[-1][1]>7
        a,n=parts[-1]
        parts[-1]=(a,n-7)
        ctors.append(constructor(slot,host.selector,parts))
        label=title.encode("utf8")
        tag+=bytes([slot,len(label)])+label
    claim(HEADER,HEADER+len(tag))
    d[HEADER:HEADER+len(tag)]=tag
    sec,s=emit([.5]*6,constructors="".join(ctors)+finalize())
    code=next(i.words for i in sec if i.kind=="pm")
    assert PM+len(code)<=0xc1555
    assert all(a.addr+len(a.words)<=0xbce00 for a in sec if a.kind=="dm")
    begin=0x4d7f4
    boot=rev(b"".join(v.to_bytes(6,"little") for v in code)+bytes(6*(len(code)%2)))
    insert=struct.pack(">III",5,len(code),PM)+boot
    end=begin+len(insert)+12
    assert end<=0x4ef0c
    claim(begin,end)
    assert struct.unpack_from(">III",d,0x2662c)==(4,0xfffc,0x5d0faa)
    struct.pack_into(">I",d,0x26630,(begin-base.base)//4)
    d[begin:end]=insert+struct.pack(">III",4,(base.split-end)//4,0x5d0faa+(end-base.base)//4)
    for slot,pc in hooks.items():
        putpm(d,pc,0x063e0009098c,0x063e00000000+s[f"INIT_{slot}"])
    assert len(d)==len(base.dsp)
    stream,_=codec.rewrite(base.stream,d.translate(codec.REV))
    result=Bank(codec.wrap(base.raw,stream),2)
    assert result.controller_ok and result.stream[:156788]==base.stream[:156788]
    assert result.dsp==d and [k.key for k in result.slots]==[k.key for k in base.slots]
    assert all(result.slots[n-1].name==v[0] for n,v in assignments.items())
    pm,dm=read(result)
    assert {i for i in op if pm[i]!=op[i]}==set(hooks.values())
    assert pm[0x90911]==op[0x90911]
    assert all(pm[PM+i]==v for i,v in enumerate(code))
    assert all(addr not in od for addr in range(MODEL,MODEL+2040))
    assert all(addr not in od for addr in range(DM,DM+512))
    for k in base.slots:
        a=struct.unpack_from(">I",d,k.ptr)[0]
        assert base.relocate(a)==k.pos
        assert all(dm[a+i]==od[a+i] for i in range(k.size//4+1))
    assert codec.rewrite(result.stream,base.dsp.translate(codec.REV))[0]==base.stream
    return result,s

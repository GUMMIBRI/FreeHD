"""DT50 Head Chamber replacement, applied after normal model allocation."""
import math
import struct
import dt_bank
from codec import check

c=dt_bank.c
DEFAULT="chamber"
EFFECTS={"chamber":"Chamber", "resonance":"Resonance", "boost":"Level boost"}
ORDER={"after":"After preamp","before":"Before preamp"}


def split(choice):
    if choice==DEFAULT:
        return DEFAULT,"after"
    check(choice in ("resonance-after","resonance-before","boost-after","boost-before"),
          "Unknown Chamber effect or position.")
    return choice.split("-")


def validate(choice,pid,mixed):
    kind,route=split(choice)
    check(choice==DEFAULT or pid==2,"Chamber replacement requires a DT50 Head.")
    check(mixed or route=="after","Before preamp requires a Heavy 30 or mixed NAM project.")
    return choice


def describe(choice):
    kind,route=split(choice)
    return "Chamber FX…" if kind==DEFAULT else EFFECTS[kind]+" · "+ORDER[route].split()[0]


def warning(choice):
    if choice==DEFAULT:return ""
    return ("Chamber → "+describe(choice)+" preamp on all voices using Chamber. "
            "Existing Reverb Mix can raise the level. Voice drafts are separate.\n\n")


def verify_choice(bank,choice):
    kind,route=split(choice)
    row=records(bank.dsp)[1][11]
    check(row[12:28].rstrip(bytes(1))==kind.title().encode("ascii"),
          "The Chamber effect differs from the project.")
    if kind!=DEFAULT:
        from native_builder import read
        pm,_=read(bank)
        check(row[395:]==params(kind) and pm[HOOK]==(JUMP+PM if route=="before" else 0x0f0100000023),
              "The Chamber controls or signal path differ from the project.")


def apply(src,choice,layout):
    """Only called on the verified output from the stock or Heavy 30 builder."""
    validate(choice,src.pid,layout in ("heavy","mixed"))
    if choice==DEFAULT:
        return src,{}
    kind,route=split(choice)
    bank,report=_replace(src,layout,kind)
    if route=="before":
        bank,report=_before(bank,report)
    report.update(placement=route,hardware_verified=False,
                  activation="Chamber enabled on the voice. Mix controls amount.",
                  dual_send="After preamp when both sends are active.")
    return bank,report

START=0x8a000
GRAPH=0x20b40
OLD=struct.pack('>6I',0x461,32,0,0x461,48,16)
PAIR=struct.pack('>6I',0x11c,0,0,0x11c,16,16)
def fletcher(data,bits):
    size=bits//8
    mask=(1<<bits)-1
    a=b=mask
    # The model library sums little-endian words, ignoring an odd trailing byte.
    for j in range(2*size,len(data)-size+1,size):
        a+=int.from_bytes(data[j:j+size],'little')
        b+=a
    return b''.join(((x%mask) or mask).to_bytes(size,'big')for x in (a,b))
def records(dsp):
    start=dsp[START:].translate(c.REV)
    n=int.from_bytes(start[4:8],'big')
    blob=start[:n]
    check(blob[8:16]==b'blobminf' and blob[:4]==fletcher(blob,16),'library checksum')
    offsets=struct.unpack_from('>20I',blob,32)
    check(offsets[0]==112 and offsets[-1]==n,'library directory')
    recs=[]
    for a,z in zip(offsets,offsets[1:]):
        rec=blob[a:z]
        check(len(rec)>=395 and rec[4:8]==b'l6md' and rec[:2]==fletcher(rec,8),'record checksum')
        count,head=struct.unpack_from('>HH',rec,40)
        check(head==395 and head+4*count==len(rec),'record size')
        recs.append(rec)
    return blob,recs
def params(kind,db=6.,freq=100.):
    check(kind in ('resonance','boost'),'unknown effect')
    check(math.isfinite(db) and 0<db<=6 and 60<=freq<=160,'out of preview range')
    def fl(v):return struct.unpack('<I',struct.pack('<f',v))[0]
    # 0x10e in place leaves the existing input intact. 0x462 selects two mono filters.
    rows=[(0x10000000,0x462 if kind=='resonance' else 0x10e),(0x10000001,0x123)]
    if kind=='resonance':
        for channel in (1,2):
            for k,v in enumerate((1,fl(freq),fl(0),fl(.707)),1):
                rows.append((0x20000000+(channel<<10)+k,v))
    rows.append((0x40010001,5<<16))
    for k in range(9):rows.append((0x50010001+(k<<22),fl(10**(db*k/160)-1)))
    rows.extend([(0x20010007,0),(0x20010004,0),(0x20010005,1),(0x20010006,0)])
    return b''.join(struct.pack('<II',*r) for r in rows)
def _replace(src,which,kind):
    db,freq=6.,100.
    sha=src.hash
    check(src.controller_ok and src.dsp[GRAPH:GRAPH+24]==OLD,'not the expected head')
    blob,rows=records(src.dsp)
    orig=rows.copy()
    check(rows[11][2:4]==b'\x05\0' and rows[11][12:20]==b'Chamber\0','wrong model')
    body=params(kind,db,freq)
    head=bytearray(rows[11][:395])
    label=kind.title().encode('ascii')
    head[12:28]=label.ljust(16,b'\0')
    head[28:38]=label.ljust(10,b'\0')
    struct.pack_into('>H',head,40,len(body)//4)
    rec=head+body
    rec[:2]=fletcher(rec,8)
    rows[11]=bytes(rec)
    new=bytearray(blob[:112])
    for i,row in enumerate(rows):
        struct.pack_into('>I',new,32+i*4,len(new))
        new.extend(row)
    check(len(new)<len(blob),'growth')
    for ofs in (4,108):struct.pack_into('>I',new,ofs,len(new))
    new[:4]=fletcher(new,16)
    dsp=bytearray(src.dsp)
    dsp[START:START+len(blob)]=new.ljust(len(blob),b'\0').translate(c.REV)
    if kind=='resonance':
        check(src.dsp.count(OLD)==1 and src.dsp.count(struct.pack('>II',0x10000000,0x462))==0,'selector references')
        check(not any(0x462 in [x[0] for x in struct.iter_unpack('>III',s.chain)] for s in src.slots),'shared filter')
        dsp[GRAPH:GRAPH+24]=PAIR
    stream,pages=c.rewrite(src.stream,bytes(dsp).translate(c.REV))
    out=dt_bank.Bank(c.wrap(src.raw,stream),2)
    check(out.dsp==dsp and out.stream[:156788]==src.stream[:156788],'container round trip')
    check(out.controller_ok and out.links==src.links and out.graphs==src.graphs and _slots(out)==_slots(src),'amp or controller difference')
    rebuilt,items=records(out.dsp)
    check(rebuilt==new and [i for i in range(19) if orig[i]!=items[i]]==[11],'unrelated effect changed')
    return out,dict(base=which,base_sha256=sha,sha256=out.hash,kind=kind,db=db,hz=freq if kind=='resonance' else None,
        changed_pages=len(pages),other_records_preserved=18,amp_positions_preserved=60,stock_controller=True)


def _slots(bank):
    # Local labels may have been applied to the source.
    return [(s.ptr,s.pos,s.selector,s.data,s.graph,s.start,s.countpos,s.chain) for s in bank.slots]


PM=0xc1300
HOOK=0x90521
JUMP=0x063e00000000
BASE=0x4d7f4
END=0x4ef0c
def program(pm,kind):
    # Select only the replacement module at run time. Keep all control IDs,
    # adjacent slots and stage state intact. I7 advances 5 words per dispatch.
    # Original loop uses the next row as a 2-word prefetch.
    check(pm[HOOK]==0x0f0100000023 and pm[0x90523]==0x0d010000000a,'dispatch layout')
    loop=[pm[i] for i in range(0x90522,0x9052e)]
    route=[]
    def run(start,count):
        route.extend([0x0f1700000000+0xb8528+start*5,0x0f0100000000+count,*loop])
    def branch(address,value,eq):
        route.extend([0x100000000000+address,0x0f0100000000+value,0x013e0000a001])
        route.append(0x060000000000 if eq else 0x062000000000)
        return len(route)-1
    def early(voice,gate,other,first):
        tag={'resonance':0x8462,'boost':0x810e}[kind]
        # Choose the entire order once per frame. If both sends are live,
        # keep the factory parallel arrangement. Never chain two boosts.
        skips=[branch(voice,tag,False),branch(gate,1,False),branch(other,0,False)]
        run(0,7)
        run(first,3)
        run(7,first-7)
        run(first+3,35-first-3)
        route.append(JUMP+0x9052e)
        for ix in skips:route[ix]+=PM+len(route)
    early(0x5d03df,0xb925a,0xb986e,13)
    early(0x5d0727,0xb986e,0xb925a,17)
    route.extend([pm[HOOK],JUMP+0x90522])
    return route

def _before(r,info):
    from native_builder import read,putpm,rev
    check(info['base'] in ('heavy','mixed') and r.hash==info['sha256'],'requires tested Heavy layout')
    pm,dm=read(r)
    code=program(pm,info['kind'])
    check(0x5d03d4==dm[0xb8b34+14] and 0x5d071c==dm[0xb8b34+18],'wrong module addresses')
    check(PM+len(code)<0xc1555 and max(pm)<PM,'program collision')
    d=bytearray(r.dsp)
    offset=BASE
    if info['base']=='heavy':
        check(struct.unpack_from('>III',d,0x2662c)==(4,0xfffc,0x5d0faa),'unexpected data segment')
        struct.pack_into('>I',d,0x26630,(offset-r.base)//4)
    else:
        typ,n,dest=struct.unpack_from('>III',d,BASE)
        check(typ==5 and dest==0xc1080,'no native bank')
        offset+=12+((n+1)//2)*12
        check(struct.unpack_from('>III',d,offset)==(4,(r.split-offset-12)//4,0x5d0faa+(offset+12-r.base)//4),'native segment changed')
    raw=rev(b''.join(x.to_bytes(6,'little')for x in code)+bytes(6*(len(code)%2)))
    end=offset+24+len(raw)
    check(end<=END and all(s.pos>=end or s.pos+s.size+4<=offset for s in r.slots),'not dormant')
    d[offset:end]=struct.pack('>III',5,len(code),PM)+raw+struct.pack('>III',4,(r.split-end)//4,0x5d0faa+(end-r.base)//4)
    putpm(d,HOOK,pm[HOOK],JUMP+PM)
    stream,pages=c.rewrite(r.stream,d.translate(c.REV))
    out=dt_bank.Bank(c.wrap(r.raw,stream),2)
    op,od=read(out)
    check([x for x in pm if pm[x]!=op[x]]==[HOOK] and op[HOOK]==JUMP+PM,'program change')
    check([op[PM+i]for i in range(len(code))]==code,'incomplete dispatch program')
    check(all(dm[x]==od[x] for x in od) and all(0x5d0faa+(offset-r.base)//4<=x<0x5d0faa+(end-r.base)//4 for x in dm.keys()-od.keys()),'unrelated data change')
    check(out.dsp==d and out.controller_ok and out.stream[:156788]==r.stream[:156788] and _slots(out)==_slots(r) and out.graphs==r.graphs and out.links==r.links,'verification')
    return out,dict(info,placement='before',post_hash=r.hash,sha256=out.hash,extra_pages=len(pages),extra_pm_words=len(code))

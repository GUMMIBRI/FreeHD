"""DT 2.00 power controls. POD settings and optional per-path MIDI choices."""
import json
import hashlib
from pathlib import Path

DT=(("Topology",("I   Tight","II   Loose","III   Zero NFB","IV   Resonant"),(0,1,2,3)),
    ("Class",("A","A/B"),(0,127)),("Tubes",("Triode","Pentode"),(0,127)))
VOICES=tuple(side+" "+roman for side in "AB" for roman in ("I","II","III","IV"))
EXTRAS=(("Voice",("Off",*VOICES)),("12AX7",("Keep","Normal","Boost")),
        ("B+",("Keep","Low","High")),("Cap",("Keep","X","Y")))
EMPTY_PATH=(0,0,0,0)
CLEAR=(EMPTY_PATH,EMPTY_PATH)
CC=((77,73,75,74,78,79),(114,115,116,117,86,87))
FORMAT="free-hd/dt-midi/1"

def check(ok,message):
    if not ok:raise ValueError(message)

def controls(data,side):
    check(side in (0,1) and len(data)==4096,"Invalid POD path.")
    p=3116+8*side
    values=tuple(data[p:p+3])
    check(all(x in f[2] for x,f in zip(values,DT)),"Set topology, class and tubes before sending.")
    return values

def preset_summary(data,side):
    try:values=controls(data,side)
    except ValueError:return "Unknown DT power settings"
    return "  ·  ".join((DT[0][1][values[0]],"Class "+DT[1][1][int(values[1]>0)],DT[2][1][int(values[2]>0)]))

def validate(paths):
    check(isinstance(paths,(list,tuple)) and len(paths)==2,"Invalid DT paths.")
    for path in paths:
        check(isinstance(path,(list,tuple)) and len(path)==len(EXTRAS)
              and all(type(x) is int and 0<=x<len(f[1]) for x,f in zip(path,EXTRAS)),
              "Invalid DT MIDI options.")
    return tuple(tuple(p) for p in paths)

def companion(path):
    return Path(str(path)+".dt.json")

def encode(raw,rows):
    entries={str(i):validate(v) for i,v in enumerate(rows) if v!=CLEAR}
    doc={"format":FORMAT,"preset_sha256":hashlib.sha256(raw).hexdigest(),"paths":entries}
    return (json.dumps(doc,indent=2)+"\n").encode()

def read(path,raw,count):
    empty=[CLEAR]*count
    if not path:return empty,""
    file=companion(path)
    if not file.exists():return empty,""
    try:
        with file.open("rb") as f:content=f.read(262145)
        check(len(content)<=262144,"DT settings file too large.")
        doc=json.loads(content)
        check(isinstance(doc,dict) and doc.get("format")==FORMAT,"Unknown DT settings.")
        check(doc.get("preset_sha256")==hashlib.sha256(raw).hexdigest(),"Preset changed.")
        rows=doc.get("paths")
        check(isinstance(rows,dict),"Missing DT settings.")
        result=empty.copy()
        for k,v in rows.items():
            check(k.isascii() and k.isdecimal() and int(k)<count and str(int(k))==k,"Invalid DT slot.")
            result[int(k)]=validate(v)
        return result,""
    except (ValueError,OSError,RecursionError):
        return empty,"DT companion missing valid matching data. MIDI choices were left off."

def messages(data,side,options,product,active,low):
    """Called only after fresh identity and active voice readback. Channel follows the voice."""
    v,*extra=validate((options,EMPTY_PATH))[0]
    check(v and active==v-1,"Recall the selected voice and verify it before applying.")
    check(product in range(5),"Unknown DT amplifier.")
    check(product<3 or not any(extra),"DT25 has no DT50 extras. Set 12AX7, B+ and Cap to Keep.")
    check(extra[0]!=2 or low is False,"Boost requires confirmed Normal volume mode.")
    values=controls(data,side)+tuple((x-1)*127 if x else None for x in extra)
    return [(n,val) for n,val in zip(CC[active//4],values) if val is not None]

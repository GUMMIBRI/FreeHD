"""Offline Pro X capture export and exact comparison with a local preset body."""
from dataclasses import dataclass
from pathlib import Path
import struct

from dt_power import DT,companion
from local_save import write_files
from model_map import text
from prox_usb import restore,validated_body
from rig_data import AMP,CABS,LANES,MIC,headers,offset,word

def save_preset(cap,path,approve=None):
    # Re-parse the original recording, independent of any GUI or firmware selection.
    verified=restore(cap.inbound)
    if cap!=verified:
        raise ValueError("Capture changed. Reopen the original recording.")
    path=Path(path)
    if path.suffix.lower()!=".pxe":
        raise ValueError("Choose a Pro X .pxe file.")
    if companion(path).exists():
        raise ValueError("This preset has local DT MIDI choices. Choose another filename to preserve them.")
    body=validated_body(verified)
    payload=headers("HD Pro X")[0]+body
    return write_files({path:payload},approve)

@dataclass(frozen=True)
class Row:
    section:str
    setting:str
    local:str
    captured:str
    changed:bool

def compare(rig,body):
    """Compare the two actual bodies, keeping unlabelled differences visible."""
    local=rig.data
    if rig.device!="HD Pro X" or len(local)!=4096 or len(body)!=4096:
        raise ValueError("Open a Pro X preset first.")
    rows=[]
    remaining={i for i,(a,b) in enumerate(zip(local,body)) if a!=b}
    def field(section,name,start,count,decode):
        end=start+count
        a,b=local[start:end],body[start:end]
        av,bv=decode(a),decode(b)
        if a!=b and av==bv:
            # E.g. a duplicate LCD name, very small float change or name padding.
            av+=" (different data)"
        rows.append(Row(section,name,av,bv,a!=b))
        remaining.difference_update(range(start,end))
    def selection(values):
        return lambda x: values[x[0]] if x[0]<len(values) else f"Other ({x[0]})"
    def percentage(x):
        v=struct.unpack(">f",x)[0]
        return f"{v:.2%}" if 0<=v<=1 else "Other value"
    def model(x):
        code=int.from_bytes(x,'big')
        if code&65535==65535:return "Empty"
        name=rig.names.get(code,"Unmapped model")
        if code in rig.amp_keys:
            return f"{rig.bank.numbers[rig.amp_keys[code]]:02}   {name}"
        return name
    def unknown(section,start,end):
        other={i for i in remaining if start<=i<end}
        if other:
            rows.append(Row(section,"Other data","",f"{len(other)} byte(s) differ",True))
            remaining.difference_update(other)

    field("Preset","Name",0,32,text)
    for side in range(2):
        for j,(label,choices,values) in enumerate(DT):
            field("DT "+"AB"[side],label,3116+side*8+j,1,
                  lambda x:choices[values.index(x[0])] if x[0] in values else "Other")
    for i in range(12):
        section=("Amp A","Amp B","Cab A","Cab B")[i] if i<4 else f"FX {i-3}"
        p=offset(i)
        field(section,"Model",p,4,model)
        if i<2 or i>=4:
            field(section,"State",p+8,1,selection(("Bypassed","On")))
        if i>=4:
            field(section,"Path",p+5,1,selection(LANES))
            field(section,"Position",p+6,2,lambda b:str(int.from_bytes(b,"big")+1))
            field(section,"Footswitch",p+12,1,selection(("None",*(f"FS {j}" for j in range(1,9)),"EXP toe")))
        if i in (2,3):
            field(section,"Microphone",4088+i-2,1,selection(MIC))
            field(section,"Early reflections",3404+8*(i-2),4,percentage)
        # Do not compare knobs belonging to different models or control IDs.
        code=word(body,p)
        if code==word(local,p) and code in rig.entries:
            for j in range(min(12,local[p+15],body[p+15])):
                pos=p+16+20*j
                key=word(body,pos)
                if key!=word(local,pos) or key>>16!=0x3f10:continue
                name=AMP.get(key&255) if i<2 else CABS[j] if i<4 and j<len(CABS) else None
                field(section,name or f"Control {j+1}",pos+4,4,percentage)
        unknown(section,p,p+256)
    unknown("Preset",0,4096)
    return rows

"""HD preset file editor. Format references and attribution in CREDITS.md."""
import struct
from pathlib import Path
from collections import Counter

from bank import pair_name, Bank, PRE
from local_save import write_files
from firmware import word, require, PRODUCT
from label_ids import OTHER_KEYS
from model_map import parse_tones,TONE,SET,BUNDLE,text
from patch_book import Profile

EMPTY=(0x7ffff,0x7ffff,0x107ffff,0x107ffff)+(0x20dffff,)*8
LANES=("Before split","Before A","Before B","After A","After B","After mixer")
MIC=("57 On Axis","57 Off Axis","409 Dynamic","421 Dynamic","4038 Ribbon","121 Ribbon","67 Condenser","87 Condenser")
AMP={0:"Bass",1:"Mid",2:"Treble",3:"Drive",4:"Presence",5:"Ch Vol",7:"Sag",8:"Hum",9:"Bias",10:"Bias X",11:"Master"}
import dt_power
from dt_power import DT
CABS=("Low cut","Resonance","Thump","Decay")
FX_START=1064
LOOP=0x02080000



def offset(i):
    require(i in range(12),"Unknown block.")
    return 40+i*256

def without_cabs(tone):
    """Use the No Cab ID and empty flags found in the P25/P26 factory presets."""
    copy=bytearray(tone)
    for i in (2,3):
        p=offset(i)
        require(copy[p+4:p+6]==bytes((5,5+i)) and word(copy,p)>>16==0x107,
                "Unrecognized cab block. Export cancelled without changing the file.")
        struct.pack_into(">I",copy,p,EMPTY[i])
        copy[p+8]=copy[p+11]=0
    return bytes(copy)

def file_body(raw):
    """Convert one PHF factory body to the mixed byte order of an Edit file."""
    require(len(raw)==4096,"Incomplete factory tone.")
    result=bytearray(raw)
    for p in range(0,len(raw),4):
        n=(p-40)%256
        if 32<=p<40 or 3400<=p<3460 or (40<=p<3112 and (n<8 or (n>=16 and (n-16)%20<16))):
            continue
        result[p:p+4]=raw[p:p+4][::-1]
    return bytes(result)

def headers(device):
    model=PRODUCT[device]
    serial={"HD Pro X":0x7d01002e,"HD500X":0x7d01002d}[device]
    single=struct.pack(">4s5I",b"H5EP",1,serial,0x02270000,model,0x02620000).ljust(40,b"\0")
    group=struct.pack(">4s5I",b"H5ES",1,model,0x02620000,0x02270000,serial).ljust(40,b"\0")
    return single,group

def options(bank):
    return {e.code:e for e in (*bank.targets.values(),*bank.blocks.values())}

class Rig:
    def __init__(self,path):
        self.bank=Bank(None,path)
        self.profile=Profile(path)
        require(self.profile.digest==self.bank.digest,"File changed while opening.")
        self.device=self.bank.device
        self.entries=options(self.bank)
        self.names={k:v.name for k,v in self.entries.items()}
        self.amp_keys={e.code:k for k,e in self.bank.targets.items()}
        self.cabs_off=False
        self.tray=[]
        self.duplicates=Counter(self.names.values())
        self.profile.fx_labels={key:self.names[k]+(f" [{k&65535:02}]" if self.duplicates[self.names[k]]>1 else "")
                                for k,key in OTHER_KEYS.items() if k in self.names}
        self.factory=[file_body(t[2]) for t in self.profile.factory]
        self.templates={}
        for data in self.factory:
            for i in range(12):
                p=offset(i)
                self.templates.setdefault(word(data,p),data[p:p+256])
        self.blank=next((d for d in self.factory if text(d[:32])=="New Tone"),None)
        self.history=[]
        self.open()

    def open(self,path=None):
        single,group=headers(self.device)
        tones=[]
        headers_out=[]
        groups=[]
        labels=[]
        if path:
            with Path(path).open("rb") as f:
                raw=f.read(BUNDLE+1)
            parsed=parse_tones(raw,self.device)
            for i,tone in enumerate(parsed):
                at=i*TONE+(96+(i//64)*56 if len(raw)==BUNDLE else 56 if len(raw)==SET else 0)
                if i%64==0 and len(raw)!=TONE:
                    groups.append(raw[at-56:at])
                    labels.append(text(raw[at-16:at]))
                headers_out.append(raw[at:at+40])
                tones.append(raw[at+40:at+TONE])
            if len(raw)==TONE:
                single=raw[:40]
                if self.blank:
                    tones=tones+[self.blank]*63
                    headers_out=[single]*64
                groups=[group+b"My Setlist".ljust(16,b"\0")]
                labels=["My Setlist"]
        else:
            for name,first in self.profile.setlists:
                tones.extend(self.factory[first:first+64])
                headers_out.extend([single]*64)
                labels.append(name)
                groups.append(group+name.encode("ascii").ljust(16,b"\0"))
        require(tones,"This image has no compatible presets. Open a complete HD firmware file.")
        self.tones,self.headers,self.groups,self.labels=tones,headers_out,groups,labels
        self.original=list(tones)
        self.dt_rows,self.dt_warning=dt_power.read(path,raw if path else b"",len(parsed) if path else len(tones))
        self.dt_rows.extend([dt_power.CLEAR]*(len(tones)-len(self.dt_rows)))
        self.dt_original=self.dt_rows.copy()
        self.path=Path(path) if path else None
        self.index=0
        self.history.clear()

    @property
    def data(self):
        return self.tones[self.index]

    def code(self,i):
        return word(self.data,offset(i))

    def name(self,i):
        code=self.code(i)
        if code & 0xffff==0xffff:
            return ("No amp" if i<2 else "No cab" if i<4 else "Empty")
        return self.names.get(code,f"Unknown {code:08X}")

    def pool(self,i):
        if i<2:
            return list(self.bank.targets.values())
        return [b for b in self.bank.blocks.values() if (b.group==3)==(i<4) and b.group!=16]

    def preamp(self,code):
        return self.amp_keys.get(code,"").endswith(PRE)

    def amp_choices(self,pre):
        return [entry for entry in self.bank.targets.values() if self.preamp(entry.code)==pre]

    def counterpart(self,i,pre):
        """Slot identity indicates type. Only the loaded model label can suggest a pair."""
        code=self.code(i)
        if code not in self.amp_keys:
            return None
        if self.preamp(code)==pre:
            return code
        base=pair_name(self.names[code],self.preamp(code)).casefold()
        candidates=[e.code for e in self.amp_choices(pre)
                    if pair_name(e.name,pre).casefold()==base]
        if len(candidates)==1:
            return candidates[0]
        # Duplicated display names can refer to different data. Let the user choose.
        return None

    def dirty(self,index=None):
        if index is None:
            return self.original!=self.tones or self.dt_original!=self.dt_rows
        return self.original[index]!=self.tones[index] or self.dt_original[index]!=self.dt_rows[index]

    def set_dt(self,side,field,value):
        require(side in (0,1) and field in range(4),"Invalid DT field.")
        rows=[list(path) for path in self.dt_rows[self.index]]
        rows[side][field]=value
        self.change(self.data,rows)

    def change(self,data,dt=None):
        require(len(data)==4096,"Wrong tone size.")
        data=bytes(data)
        old=self.dt_rows[self.index]
        dt=old if dt is None else dt_power.validate(dt)
        if data!=self.data or dt!=old:
            self.history.append((self.index,self.data,old))
            self.tones[self.index]=data
            self.dt_rows[self.index]=dt

    def undo(self):
        if self.history:
            self.index,old,dt=self.history.pop()
            self.tones[self.index]=old
            self.dt_rows[self.index]=dt

    def find_loop(self):
        return next((i for i in self.order() if self.code(i)==LOOP),None)

    def can_insert(self,i,code):
        if code==LOOP:
            require(self.find_loop() in (None,i),"This preset already has an FX Loop. Move that block instead.")
        if i in (2,3):
            require(not self.cabs_off,"Clear All cabs off to change cabinets.")

    def capture(self,i):
        require(i in range(2,12) and self.code(i) in self.entries,"Select a populated FX or cabinet first.")
        self.can_insert(i,self.code(i))
        p=offset(i)
        extra=()
        if i<4:
            extra=tuple(self.data[pos:pos+n] for pos,n in self.cab_fields(i))
        return self.name(i),self.data[p:p+256],extra

    @staticmethod
    def cab_fields(i):
        require(i in (2,3),"Choose a cabinet.")
        return [(3404+8*(i-2),4),(4088+i-2,1)]

    def preset_blocks(self,path,i):
        from copy import copy
        require(2<=i<12,"Choose an effect or cabinet.")
        with Path(path).open("rb") as f:
            raw=f.read(TONE+1)
        require(len(raw)==TONE,"Choose a single saved preset.")
        parse_tones(raw,self.device)
        source=copy(self)
        source.tones=[raw[40:]]
        source.index=0
        source.cabs_off=False
        items=[]
        for j in ([2,3] if i<4 else source.order()):
            if source.code(j) not in {b.code for b in self.pool(i)}:
                continue
            item=source.capture(j)
            tag=("Cab "+"AB"[j-2]) if i<4 else f"FX {j-3}"
            items.append((tag+"    /    "+item[0],item))
        require(items,"No matching populated blocks in that preset.")
        return items

    def keep(self,i,remove=False):
        item=self.capture(i)
        if remove:
            self.replace(i,EMPTY[i])
        if item in self.tray:
            self.tray.remove(item)
        self.tray.insert(0,item)
        del self.tray[64:]

    def put_item(self,data,i,item):
        name,raw,extra=item
        code=word(raw,0)
        require(2<=i<12 and (i<4)==bool(extra) and code in {b.code for b in self.pool(i)},
                "Choose a matching FX or cabinet slot.")
        self.can_insert(i,code)
        p=offset(i)
        # Keep the destination position and lane. FX footswitch and controller assignments travel with the effect.
        data[p:p+4]=raw[:4]
        data[p+8:p+256]=raw[8:]
        if extra:
            for (pos,n),field in zip(self.cab_fields(i),extra):
                data[pos:pos+n]=field

    def paste(self,i,item):
        previous=self.capture(i) if self.code(i) in self.entries else None
        data=bytearray(self.data)
        self.put_item(data,i,item)
        if previous and previous!=item:
            self.keep(i)
        self.change(data)

    def swap_cabs(self):
        require(not self.cabs_off,"Clear All cabs off before swapping.")
        data=bytearray(self.data)
        # Slot ID and parameters follow the cab, retaining each path's position header.
        for a,b,n in [(552,808,4),(560,816,248),(3404,3412,4),(4088,4089,1)]:
            data[a:a+n],data[b:b+n]=data[b:b+n],data[a:a+n]
        self.change(data)

    def move_lane(self,i,lane):
        require(i in range(4,12) and lane in range(6),"Choose an FX path.")
        if self.data[offset(i)+5]==lane:
            return
        # The path determines placement. Preserve order within every other path.
        self.move(i,i,lane)

    def replace(self,i,code):
        self.can_insert(i,code)
        if code==self.code(i):
            return
        require(code==EMPTY[i] or code in {b.code for b in self.pool(i)},"Choose the same kind of block.")
        data=bytearray(self.data)
        p=offset(i)
        old=self.code(i)
        new=self.templates.get(code)
        if code==EMPTY[i]:
            data[p+8]=data[p+11]=0
        elif i<2:
            switching=old in self.amp_keys and self.preamp(old)!=self.preamp(code)
            if switching or old not in self.amp_keys or not self.parameters(i) or self.entries[old].record-self.entries[old].start!=self.entries[code].record-self.entries[code].start:
                if new is None or new[15]>12:
                    count=6 if self.preamp(code) or self.entries[code].record-self.entries[code].start==560 else 11
                    new=next((v for k,v in self.templates.items() if k in self.profile.amps and v[15]==count),None)
                require(new is not None,"No compatible amp template.")
                data[p+13:p+256]=new[13:]
                if switching and self.data[p+15]<=12:
                    # Carry shared knob, expression and range values by ID, never by position.
                    old_fields={word(self.data,j):self.data[j:j+20] for j in range(p+16,p+16+20*self.data[p+15],20)}
                    for j in range(p+16,p+16+20*data[p+15],20):
                        key=word(data,j)
                        if key in old_fields and key>>16==0x3f10:
                            data[j:j+20]=old_fields[key]
            data[p+8]=self.data[p+8] if switching else 1
            data[p+11]=1
        elif i<4:
            data[p+8]=data[p+11]=1
        else:
            # Build the knob list from the actual PHF, including replaced FX.
            entry=self.entries[code]
            require(0<entry.controls<=12,"This effect has no editable control layout.")
            data[p+8]=data[p+11]=1
            data[p+13:p+16]=bytes((0,0,entry.controls))
            data[p+16:p+256]=bytes(240)
            for j,desc in enumerate(range(entry.start+80,entry.record,48)):
                key=word(self.bank.stream,desc+16)
                default=struct.unpack_from(">f",self.bank.stream,desc+32)[0]
                require(0<=default<=1,"Unsupported effect default.")
                struct.pack_into(">Ifff",data,p+16+20*j,key,default,default,default)
        struct.pack_into(">I",data,p,code)
        self.change(data)

    def parameters(self,i):
        if self.code(i) not in self.entries:
            return []
        base=offset(i)
        n=self.data[base+15]
        if n>12:
            return []
        fields=[]
        for j in range(n):
            p=base+16+20*j
            key,value=struct.unpack_from(">If",self.data,p)
            if key>>16!=0x3f10 or not 0<=value<=1:
                continue
            label=AMP.get(key&255) if i<2 else (CABS[j] if i<4 and j<4 else None)
            fields.append((label or f"Control {j+1}",p+4,value))
        return fields

    def write(self,pos,raw):
        require(0<=pos<=4096-len(raw),"Invalid setting.")
        data=bytearray(self.data)
        data[pos:pos+len(raw)]=raw
        self.change(data)

    def order(self):
        return sorted(range(4,12),key=lambda i:self.data[offset(i)+7])

    def move(self,source,dest,lane=None):
        order=self.order()
        require(source in order and dest in order,"Only effects can move on the grid.")
        require(all(self.data[offset(i)+4]==5 and self.data[offset(i)+5]<6 for i in order),
                "Unknown FX routing. This preset is read-only for moves.")
        data=bytearray(self.data)
        to=order.index(dest)
        order.remove(source)
        order.insert(to,source)
        lane=self.data[offset(dest)+5] if lane is None else lane
        require(lane in range(6),"Choose an FX path.")
        data[offset(source)+5]=lane
        for position,i in enumerate(order):
            struct.pack_into(">H",data,offset(i)+6,position)
        self.change(data)

    def rename(self,value):
        require(value.strip() and value.isascii() and value.isprintable() and len(value)<=16,"Use 1 to 16 printable characters.")
        if text(self.data[:32])!=value:
            self.write(0,value.encode().ljust(16)+bytes(16))

    def save(self,path,group=False,*,approve=None):
        path=Path(path)
        ext=(".px" if self.device=="HD Pro X" else ".5x")+("s" if group else "e")
        require(path.suffix.lower()==ext,"Choose a "+ext+" file.")
        first=self.index//64*64 if group else self.index
        indices=range(first,first+(64 if group else 1))
        require(indices.stop<=len(self.tones),"A full setlist needs 64 tones.")
        outputs={j:without_cabs(self.tones[j]) if self.cabs_off else self.tones[j] for j in indices}
        payload=(self.groups[first//64] if group else b"")+b"".join(self.headers[j]+outputs[j] for j in indices)
        parsed=parse_tones(payload,self.device)
        require(len(parsed)==len(indices) and all((t.name,t.a,t.b)==(text(self.tones[j][:32]),word(self.tones[j],40),word(self.tones[j],296)) for t,j in zip(parsed,indices)),"Preset verification failed.")
        if self.cabs_off:
            for n in range(len(indices)):
                start=(56 if group else 0)+n*TONE+40
                for i in (2,3):
                    pos=start+offset(i)
                    require(word(payload,pos)==EMPTY[i] and payload[pos+8]==payload[pos+11]==0,
                            "Could not verify both cabinet bypasses.")
        files={path:payload}
        extra=dt_power.companion(path)
        rows=[self.dt_rows[j] for j in indices]
        if any(v!=dt_power.CLEAR for v in rows) or extra.exists():
            files[extra]=dt_power.encode(payload,rows)
        if not write_files(files,approve):
            return False
        require(path.read_bytes()==payload,"Saved file did not verify.")
        for j in indices:
            self.dt_original[j]=self.dt_rows[j]
            if self.cabs_off:
                # Do not mark earlier, unsaved cabinet edits as saved in a bypassed copy.
                original=bytearray(self.tones[j])
                original[offset(2):offset(4)]=self.original[j][offset(2):offset(4)]
                self.original[j]=bytes(original)
            else:
                self.original[j]=self.tones[j]

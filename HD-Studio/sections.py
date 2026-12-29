"""Read the bounded 2.62 cab and effect directories, and the panel string fields."""
from dataclasses import dataclass
import struct
from firmware import require, word

GROUPS = {3:"Cab",5:"Dynamics",7:"Delay",8:"Modulation",9:"Reverb",10:"Distortion",
          11:"Wah",12:"Volume",13:"FX Loop",14:"Pitch",15:"Filter",16:"Internal",17:"EQ"}
COUNTS = (21,0,9,0,19,22,12,15,8,2,1,3,17,2,6,1)
REPAIR = "panel:"

def panel_field(stream,start):
    """The LCD string starts 48 bytes into the descriptor, stored in ARM word order."""
    field=stream[start+48:start+80]
    require(len(field)==32,"Missing display name.")
    return struct.pack("<8I",*struct.unpack(">8I",field))

def encode_name(name):
    require(name.isascii() and 0<len(name)<32 and name.strip()==name
            and all(32<=ord(c)<=122 for c in name),"Unsupported POD display name.")
    return struct.pack(">8I",*struct.unpack("<8I",name.encode("ascii").ljust(32,b"\0")))

def verify_name(stream,entry,expected):
    raw=panel_field(stream,entry.start)
    require(b"\0" in raw and raw.partition(b"\0")[0]==expected.encode("utf8"),
            "Panel label did not round-trip for "+expected)
    require(word(stream,entry.start)==entry.code,"Panel ID changed.")
    return expected

@dataclass(frozen=True)
class Block:
    code:int
    group:int
    index:int
    start:int
    record:int
    end:int
    name:str
    controls:int

    @property
    def size(self):
        return self.end-self.record-8

    @property
    def family(self):
        return GROUPS[self.group]

    @property
    def key(self):
        return f"block-{self.code:08x}"

    @property
    def number(self):
        return ("C" if self.group==3 else "F")+f"{self.index:02}"

    @property
    def editable(self):
        return self.group not in (13,16)

def read_blocks(stream):
    require(stream.count(b"L6TD")==1,"Unrecognized model directory.")
    base=stream.index(b"L6TD")
    require(word(stream,base+4)==0x02000001,"Unrecognized model table version.")
    bounds=[struct.unpack_from(">II",stream,base+24+8*g) for g in range(3,19)]
    require(tuple(c for c,p in bounds)==COUNTS and bounds[0][1]==word(stream,base+36)
            and base+bounds[-1][1]+16<=len(stream),"Unrecognized cab or effects layout.")
    result={}
    fx=0
    for j,(count,offset) in enumerate(bounds[:-1]):
        group=j+3
        directory=base+offset
        floor=directory+16*count
        limit=base+bounds[j+1][1]
        require(floor<=limit,"Overlapping effect directories.")
        for i in range(count):
            code,flags,desc,data=struct.unpack_from(">4I",stream,directory+16*i)
            h,r=base+desc,base+data
            require(flags==0 and floor<=h<=r-80 and r+16<=limit and word(stream,h)==code,
                    "Invalid cab or effect record.")
            controls=word(stream,h+8)
            end=r+8+word(stream,r+4)
            require(r-h==80+48*controls and controls<=5 and r+16<=end<=limit,
                    "Invalid controls or model size.")
            if group==3:
                require(code>>16==0x107 and controls==0 and stream[r:r+4]==b"6SCD" and r+48<=end,
                        "Invalid cabinet header.")
                floor=r+48
                for off in struct.unpack_from(">10I",stream,r+8):
                    p=r+off
                    require(floor<=p<=end-8 and stream[p:p+4]==b"6SMD","Invalid cabinet subrecord.")
                    floor=p+8+word(stream,p+4)
                require(floor<=end,"Cabinet data exceeds its slot.")
            else:
                fx+=1
                require(code>>16==0x200+group-5 and stream[r:r+4]==b"6SMD" and word(stream,r+8)==0x10000000,
                        "Invalid effect header.")
            field=panel_field(stream,h)
            require(b"\0" in field and field[0]!=0,"Missing cabinet or effect name.")
            name=field.partition(b"\0")[0].decode("ascii")
            block=Block(code,group,i+1 if group==3 else fx,h,r,end,name,controls)
            require(block.key not in result,"Duplicate cab or effect ID.")
            result[block.key]=block
            floor=end
    return result

def issue(dst,src):
    if not dst.editable or not src.editable:
        return "Internal and loop records are for reference only."
    if dst.group!=src.group:
        return "Choose a model in the same category."
    if dst.controls!=src.controls:
        return "This effect uses a different number of controls."
    if src.size>dst.size:
        return f"Needs {src.size-dst.size:,} more bytes. Choose a larger destination."
    return ""

def write_block(stream,dst,donor,src):
    reason=issue(dst,src)
    require(not reason,reason)
    data=donor.stream[src.start+4:src.end]
    stream[dst.start+4:dst.end]=data.ljust(dst.end-dst.start-4,b"\0")

def verify_blocks(bank,plan,after,reverse,changes):
    if not bank.blocks:
        return {}
    blocks=read_blocks(after)
    require(blocks.keys()==bank.blocks.keys(),"Cabinet or effect inventory changed.")
    for key,dst in bank.blocks.items():
        row=blocks[key]
        if key not in plan:
            require(row==dst,"Unselected cab or effect changed.")
            continue
        donor,source=bank.resolve(plan[key])
        src=donor.blocks[source]
        require((row.code,row.start,row.record,row.size)==(dst.code,dst.start,dst.record,src.size)
             and after[row.start+4:row.end]==donor.stream[src.start+4:src.end]
             and not any(after[row.end:dst.end]),"Effect or cabinet readback failed.")
        verify_name(after,row,src.name)
        reverse[dst.start+4:dst.end]=bank.stream[dst.start+4:dst.end]
        changes.append(dict(slot=key,category=dst.family,previous_name=dst.name,model=src.name,
                            donor_file=donor.source.name,donor_sha256=donor.digest,donor_slot=source,
                            parameter_bytes=src.size,padding_bytes=dst.size-src.size))
    return blocks

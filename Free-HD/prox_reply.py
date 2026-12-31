"""Offline Pro X reply inspection. No device or driver operations.
Interoperability references (baltitenger): l6-podhdprox/usb_transport.py,
usb_adapter.py, structs.py. Only inbound packets are accepted.
"""
from dataclasses import dataclass,field
import struct

def check(condition):
    if not condition:raise ValueError("Incomplete or unsupported Pro X reply.")

def replies(stream):
    """Input is consecutive inbound USB payload bytes, with transfer boundaries removed."""
    check(0<len(stream)<=2**20)
    pos=0
    pending=None
    while pos<len(stream):
        check(pos+4<=len(stream))
        count,res,flag,last=stream[pos:pos+4]
        pos+=4
        check(res==last==0 and 0<count<=252 and pos+count<=len(stream))
        raw=stream[pos:pos+count]
        pos+=count
        if pending is None:
            check(flag==1 and len(raw)>=4)
            words,magic=struct.unpack_from("<HH",raw)
            check(magic==0x90a and 1<=words<=1025)
            goal=words*4
            pending=bytearray(raw[4:])
        else:
            check(flag==4)
            pending.extend(raw)
        check(len(pending)<=goal)
        if len(pending)==goal:
            check(pending[1:3]==b'\x40\0')
            yield pending[3],bytes(pending[4:])
            pending=None
    check(pending is None)

def label(data):
    value=data.partition(b'\0')[0].rstrip()
    check(all(32<=b<127 for b in value))
    return value.decode('ascii')

@dataclass
class Snapshot:
    bank:int|None=None
    preset:int|None=None
    names:dict=field(default_factory=dict)
    tone:str|None=None
    ids:tuple=()
    def select(self,key,value):
        check(0<=value<(8 if key=='bank' else 64))
        if getattr(self,key)!=value:
            if key=='bank':self.preset=None
            self.tone=None
            self.ids=()
        setattr(self,key,value)
    def feed(self,op,payload):
        if op==0x22:
            check(len(payload)==12)
            parameter,value=struct.unpack_from('<ii',payload,4)
            if parameter in (8,9):self.select('bank' if parameter==9 else 'preset',value)
        elif op in (0x27,0x2c):
            check(len(payload)==4)
            self.select('bank' if op==0x2c else 'preset',int.from_bytes(payload,'little'))
        elif op==0x29:
            check(len(payload)==20)
            index=int.from_bytes(payload[:4],'little')
            check(index<8)
            self.names[index]=label(payload[4:])
        elif op==1:
            check(len(payload)==4096 and struct.unpack_from('<I',payload,32)[0]==0x1000c)
            self.tone=label(payload[:16])
            self.ids=tuple(struct.unpack_from('<I',payload,40+256*i)[0] for i in range(12))
        elif op==0x11:
            # A live module swap invalidates prior IDs until a fresh full record arrives.
            self.ids=()
            self.tone=None

def inspect(stream):
    state=Snapshot()
    for op,data in replies(stream):state.feed(op,data)
    if state.bank is None and state.preset is None and not state.ids:
        raise ValueError("No selection or complete preset in the reply.")
    return state

def describe(state,rig):
    from pod_link import address
    items=[]
    if state.bank is not None:items.append(state.names.get(state.bank,f"Setlist {state.bank+1}"))
    if state.preset is not None:items.append(address(state.preset))
    if state.ids:
        items.append(state.tone or 'Unnamed')
        for side,code in zip(('A','B'),state.ids):
            if code>>16 != 7:
                model='Unknown'
            elif code&65535==65535:model='Off'
            else:model=rig.names.get(code,'Unknown')
            items.append(side+'  '+model)
    return '    /    '.join(items)

"""Read-only POD HD Pro X control protocol. No OS or GUI dependencies.
Wire-format references: Linux sound/usb/line6/podhd.c and the public
baltitenger/l6-podhdprox usb_transport, usb_adapter and structs modules.
"""
from dataclasses import dataclass
import struct
import time
from prox_reply import Snapshot, replies

VID, PID = 0x0e41, 0x415a
CTRL, UP, DOWN = 1, 0x81, 0x01
# Model, bypass, tempo, parameter, expression, switch and preset-name changes.
EDIT_EVENTS = frozenset((0x11,0x13,0x14,0x16,0x2d,0x2e,0x2f,0x30,0x31,0x32,0x36))

def query(op, value):
    allowed = ((op == 0x21 and value in (0,8,9)) or
               (op == 0 and value == -1) or (op == 0x28 and 0 <= value < 8))
    if not allowed:
        raise ValueError("Only identification, selection and preset reads are supported.")
    return struct.pack("<BBBBHHBBBBi",12,0,1,0,2,0x400a,1,9,0,op,value)

class Reader:
    """Assemble fragmented inbound transfers without assuming USB packet boundaries."""
    def __init__(self, transport, cancel):
        self.io, self.cancel = transport, cancel
        self.limit = time.monotonic()+10
        self.buf = bytearray()
        self.state = Snapshot()
        self.trace = bytearray()
        self.frozen = False

    def guard(self):
        if self.cancel():
            raise InterruptedError("Read cancelled.")
        if time.monotonic() >= self.limit:
            raise TimeoutError("Timed out waiting for the POD. No draft changed.")

    def take(self,n):
        while len(self.buf)<n:
            self.guard()
            b=self.io.read()
            if not b or len(b)>4096:
                raise ValueError("Unexpected USB transfer size.")
            self.buf.extend(b)
        result=bytes(self.buf[:n])
        del self.buf[:n]
        return result

    def message(self):
        raw=bytearray()
        left=None
        while left is None or left:
            header=self.take(4)
            count=header[0]
            if not 0<count<=252 or header[1:]!=(b'\0\1\0' if left is None else b'\0\4\0'):
                raise ValueError("Unexpected Pro X USB framing.")
            body=self.take(count)
            if left is None:
                if count<4:raise ValueError("Truncated USB message.")
                words,tag=struct.unpack_from('<HH',body)
                if not 1<=words<=1025 or tag!=0x090a:raise ValueError("Unexpected reply header.")
                left=4+4*words
            left-=count
            if left<0:raise ValueError("Oversized reply.")
            raw.extend(header+body)
        if len(self.trace)+len(raw)>1024*1024:raise ValueError("Too much USB traffic.")
        self.trace.extend(raw)
        event,=replies(raw)
        return event

    def ask(self,cmd,value):
        self.guard()
        self.io.write(query(cmd,value))
        for _ in range(64):
            self.guard()
            op,data=self.message()
            previous=(self.state.bank,self.state.preset)
            previous_name=self.state.names.get(self.state.bank)
            if self.frozen and op==1 and cmd!=0:
                # A late tone can replace Snapshot.tone without replacing the
                # two verified bodies, even when all model IDs are identical.
                raise ValueError("Unexpected preset received. Pause edits and try again.")
            self.state.feed(op,data)
            renamed=previous_name is not None and previous_name!=self.state.names.get(self.state.bank)
            if self.frozen and (previous!=(self.state.bank,self.state.preset) or renamed or op in EDIT_EVENTS):
                raise ValueError("The preset changed while reading. Pause edits and try again.")
            if op!=cmd+1:continue
            if op==0x22 and struct.unpack_from('<i',data,4)[0]!=value:continue
            if op==0x29 and struct.unpack_from('<i',data)[0]!=value:continue
            return data
        raise ValueError("No matching reply. No draft changed.")

    def capture(self):
        self.ask(0x21,0)
        self.ask(0x21,9)
        self.ask(0x21,8)
        if self.state.bank is None or self.state.preset is None:
            raise ValueError("Missing active selection.")
        self.frozen=True
        self.ask(0x28,self.state.bank)
        first=self.ask(0,-1)
        second=self.ask(0,-1)
        self.ask(0x21,9)
        self.ask(0x21,8)
        if first!=second:raise ValueError("The two preset reads differed. Pause edits and retry.")
        if self.buf:
            raise ValueError("Extra data after the final selection. Pause edits and retry.")
        self.guard()
        return Capture(self.state,first,bytes(self.trace))

@dataclass(frozen=True)
class Capture:
    selection:Snapshot
    raw:bytes
    inbound:bytes

def editor_body(raw):
    """Translate a little-endian active preset to the mixed-endian Edit body."""
    if len(raw)!=4096 or raw[32:36]!=b'\x0c\x00\x01\x00':
        raise ValueError("Unknown preset layout.")
    out=bytearray(raw)
    def reverse(p):
        out[p:p+4]=raw[p:p+4][::-1]
    reverse(32)
    reverse(36)
    for i in range(12):
        base=40+256*i
        if raw[base+15]>12:raise ValueError("Invalid control count.")
        reverse(base)
        reverse(base+4)
        for j in range(12):
            for k in (0,4,8,12):reverse(base+16+20*j+k)
    for p in range(3400,3460,4):reverse(p)
    return bytes(out)

def restore(data):
    """Replay a complete capture, requiring two matching reads and a final address."""
    class Recording:
        def __init__(self):
            self.position=0
        def write(self,request):
            pass
        def read(self):
            pos=self.position
            self.position+=256
            return data[pos:self.position]
    reader=Reader(Recording(),lambda:False)
    capture=reader.capture()
    if capture.inbound!=data:
        raise ValueError("Unexpected data after the preset. Use a single Free HD USB capture.")
    return capture

def validated_body(capture):
    from rig_data import headers, offset
    from model_map import parse_tones
    body=editor_body(capture.raw)
    parse_tones(headers("HD Pro X")[0]+body,"HD Pro X")
    ids=tuple(struct.unpack_from(">I",body,offset(i))[0] for i in range(12))
    if ids!=capture.selection.ids:
        raise ValueError("Model IDs changed during capture.")
    for i in range(12):
        pos=offset(i)
        if body[pos+4]!=5 or (i in (2,3) and (body[pos+5]!=5+i or ids[i]>>16!=0x107)):
            raise ValueError("Unknown block layout. Keep the capture for inspection.")
        for j in range(body[pos+15]):
            key,v=struct.unpack_from('>If',body,pos+16+20*j)
            if key>>16==0x3f10 and not 0<=v<=1:
                raise ValueError("Control value outside its expected range.")
    return body

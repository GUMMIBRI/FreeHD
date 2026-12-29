"""Offline patch files. Resolve every reference by numeric ID from the selected PHF."""
from collections import Counter
from pathlib import Path
import struct

from bank import Bank, embedded_name, write_new
from firmware import word, require
from model_map import BUNDLE, SET, TONE, Tone, parse_tones, text, models

EMPTY = 0x0007ffff
PARAMS = (("Drive",3),("Bass",0),("Mid",1),("Treble",2),("Presence",4),("Volume",5))


def sections(stream):
    count = word(stream, 20)
    require(stream[:4] == b'L6IA' and 0 < count <= 512, "Unknown section layout.")
    cursor, parts = 24, {}
    for _ in range(count):
        key, size = word(stream,cursor), 4*word(stream,cursor+16)
        cursor += 36
        require(key not in parts and cursor + size <= len(stream), "Invalid section bounds.")
        parts[key] = stream[cursor:cursor+size]
        cursor += size
    return parts


def setlist_names(parts):
    """Read the two copies of the eight 16-character PHF display labels."""
    tables=set()
    anchor=b"RENAME SET LIST\0"
    for number in (0,1):
        raw=parts.get(number,b"")
        if not raw or len(raw)%4:
            continue
        data=bytearray(len(raw))
        for i in range(4):
            data[i::4]=raw[3-i::4]
        if data.count(anchor)!=1:
            continue
        start=data.index(anchor)+len(anchor)
        table=data[start:start+8*17]
        if len(table)!=8*17 or any(table[16::17]):
            continue
        names=[]
        for i in range(8):
            field=table[i*17:i*17+16].rstrip(b"\0 ")
            if not field or any(c<32 or c>126 for c in field):
                break
            names.append(field.decode("ascii"))
        if len(names)==8:
            tables.add(tuple(names))
    if len(tables)==1:
        return next(iter(tables))
    return tuple(f"Setlist {i+1}" for i in range(8))


class Profile:
    def __init__(self, path):
        bank = Bank(None, Path(path))
        self.device, self.path, self.digest = bank.device, bank.source, bank.digest
        self.rows = list(models(bank,{}))
        counts = Counter(r.code for r in self.rows)
        self.amps = {r.code:r for r in self.rows if counts[r.code] == 1}
        self.others = {}
        self.factory = []
        parts = sections(bank.stream)
        self.setlist_names=setlist_names(parts)
        self.setlists=[]
        directory = parts.get(13,b'')
        if directory.startswith(b'L6TD'):
            for offset in (48,64,*range(80,168,8)):
                count, start = word(directory,offset), word(directory,offset+4)
                if count > 4096 or start+16*count > len(directory):
                    continue
                for index in range(count):
                    pos = start+16*index
                    code, desc = word(directory,pos), word(directory,pos+8)
                    if desc+80 <= len(directory) and word(directory,desc) == code:
                        self.others[code] = embedded_name(directory,desc) if code not in self.others else "Ambiguous ID"
        for number,data in sorted(parts.items()):
            if number not in (*range(2,12),14) or len(data)!=64*4096:
                continue
            first=len(self.factory)
            for i in range(64):
                raw = data[i*4096:(i+1)*4096]
                if raw[44:46]!=b'\x05\x07' or raw[300:302]!=b'\x05\x08':
                    continue
                name = text(b''.join(raw[k:k+4][::-1] for k in range(0,32,4)))
                location = f"{number:02}.bin   {i//4+1:02}{'ABCD'[i%4]}"
                self.factory.append((location,name,raw))
            # Three extra copies of bank 2 appear in stock 2.62. Keep distinct
            # custom sections accessible without treating copies as device banks.
            if len(self.factory)-first==64:
                if 2<=number<=9:
                    self.setlists.append((self.setlist_names[number-2],first))
                elif data!=parts.get(2):
                    self.setlists.append((f"Extra {number:02}",first))

    def amp(self, code):
        if code == EMPTY:
            return "No amp"
        r = self.amps.get(code)
        return f"{r.number:02}   {r.name}" if r else f"Unknown / ambiguous  {code:08X}"

    def block(self, code):
        return self.others.get(code, "—" if code & 0xffff == 0xffff else f"ID {code:08X}")


class Book:
    def __init__(self, profile, path=None):
        self.profile = profile
        self.path = Path(path) if path else None
        self.changes = {}
        self.history = []
        self.extension = None
        if not path:
            self.items = profile.factory
            return
        with self.path.open("rb") as f:
            self.original = f.read(BUNDLE+1)
        tones = parse_tones(self.original,profile.device)
        kind = {TONE:"e",SET:"s",BUNDLE:"b"}[len(self.original)]
        self.extension = (".px" if profile.device == "HD Pro X" else ".5x")+kind
        self.offsets = []
        self.items = []
        for i,tone in enumerate(tones):
            offset = (96 + (i//64)*56 if kind=="b" else 56 if kind=="s" else 0)+i*TONE+40
            self.offsets.append(offset)
            self.items.append((tone.location,tone.name,self.original[offset:offset+4096]))

    def body(self,i):
        return self.changes.get(i,self.items[i][2])

    def tone(self,i):
        loc,name,_ = self.items[i]
        data = self.body(i)
        return Tone(loc,text(data[:32]) if self.path else name,word(data,40),word(data,296))

    def controls(self,i,side):
        data = self.body(i)
        pos = 40 + 256*side
        n = data[pos+15] if self.path else data[pos+12]
        if n>12 or word(data,pos) not in self.profile.amps:
            return {}
        fields = {}
        for j in range(n):
            p = pos+16+20*j
            key = word(data,p)
            value = struct.unpack_from(">f",data,p+4)[0]
            if key in fields:
                return {}
            if 0 <= value <= 1:
                fields[key] = (p+4,value)
        return {label:fields[0x3f100000+idx] for label,idx in PARAMS if 0x3f100000+idx in fields}

    def _store(self,i,raw):
        if raw == self.items[i][2]:
            self.changes.pop(i,None)
        else:
            self.changes[i] = raw

    def apply(self,i,name,codes,values):
        require(self.path is not None, "Open a saved patch file to edit.")
        before = self.body(i)
        data = bytearray(before)
        if name != self.tone(i).name:
            require(0 < len(name) <= 16 and name.isascii() and name.isprintable() and name.strip(),
                    "Use 1–16 printable characters for a patch name.")
            data[:32] = name.encode().ljust(16,b' ')+bytes(16)
        require(len(codes)==2 and len(values)==2, "Expected two amp blocks.")
        for side,code in enumerate(codes):
            pos = 40 + side*256
            if code != word(before,pos):
                require(code in self.profile.amps and word(before,pos) in self.profile.amps,
                        "Change an existing amp block with a known slot ID.")
                struct.pack_into(">I",data,pos,code)
            fields = self.controls(i,side)
            for label,value in values[side].items():
                require(label in fields and 0 <= value <= 1, "Unsupported parameter edit.")
                struct.pack_into(">f",data,fields[label][0],value)
        if data != before:
            self.history.append((i,before))
            self._store(i,bytes(data))

    def undo(self):
        if self.history:
            i,data = self.history.pop()
            self._store(i,data)
            return i

    def save(self,path):
        require(self.path is not None, "Firmware presets are a reference only.")
        path = Path(path)
        require(path.suffix.lower()==self.extension, "Use the file extension "+self.extension)
        output = bytearray(self.original)
        for i,data in self.changes.items():
            pos = self.offsets[i]
            output[pos:pos+4096] = data
        check = parse_tones(bytes(output),self.profile.device)
        require(check == [self.tone(i) for i in range(len(self.items))], "Patch verification failed.")
        write_new(path,output)
        require(path.read_bytes()==output, "Disk verification failed.")


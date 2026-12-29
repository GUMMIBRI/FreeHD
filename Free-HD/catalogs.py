"""Offline POD Farm and TMF catalogs. No vendor software is launched."""
from dataclasses import dataclass
from pathlib import Path
import hashlib
import os
import re
import struct

from firmware import Container, experimental_names, read_image, require, word
from bank import SOURCES

FARM = Path(os.environ.get("PROGRAMDATA", "C:/ProgramData")) / "Line 6/L6TWXY/data/res"
ROOT = FARM.parents[2]


@dataclass(frozen=True)
class Catalog:
    title: str
    path: Path
    names: tuple
    library: object = None
    choices: tuple = ()


def packages(folder):
    return sorted((*folder.glob("*.astwx"), *folder.glob("*.ast")))


def auto_farm():
    for path in (FARM, ROOT/"L6TWXG/data/resdl",ROOT/"L6TWXG/data/res",
                 Path(os.environ.get("ProgramFiles(x86)","C:/Program Files (x86)"))/"Line6/POD Farm 2",
                 Path(os.environ.get("ProgramFiles","C:/Program Files"))/"Line6/POD Farm 2",
                 ROOT/"POD Farm 2", ROOT/"POD Farm"):
        if path.is_dir():
            try:
                return farm_catalog(path)
            except (ValueError,OSError):
                continue
    return None


def farm_folder(path):
    root = Path(path)
    candidates = [root, root/"L6TWXY/data/res", root/"data/res", root/"res",
                  root.parent/"L6TWXY/data/res"]
    if root.is_dir() and root.name.lower() in ("pod farm", "pod farm 2", "line6", "line 6"):
        candidates.append(FARM)
    for folder in candidates:
        if folder.is_dir() and packages(folder):
            return folder
    raise ValueError("Choose the POD Farm installation or its folder of .astwx packages.")


def chunks(data, pos, limit):
    while pos < limit:
        require(pos + 8 <= limit, "Incomplete POD Farm chunk.")
        start = pos+8
        end = start + word(data,pos+4)
        require(end <= limit, "Invalid POD Farm chunk length.")
        yield data[pos:pos+4], start, end
        pos = end + (end & 1)
    require(pos == limit, "Invalid POD Farm alignment.")


def farm_catalog(path,save_resource=None):
    folder = farm_folder(path)
    amps = {}
    for file in packages(folder):
        data = read_image(file)
        if data[:4] != b"FORM" or data[8:12] != b"L6RB":
            continue
        require(word(data,4) == len(data)-8, f"Incomplete package {file.name}")
        assets = {}
        if save_resource:
            for kind,start,end in chunks(data,12,len(data)):
                if kind!=b"LIST" or data[start:start+4]!=b"RESD":
                    continue
                for tag,x,y in chunks(data,start+4,end):
                    if tag==b"RESI" and y-x>=84 and word(data,x+68)==y-x-84:
                        assets[data[x+4:x+68].rstrip(b" \0")] = x+84,y
        for tag,a,b in chunks(data,12,len(data)):
            if tag != b"LIST" or data[a:a+4] != b"LAYO":
                continue
            for group,c,d in chunks(data,a+4,b):
                if group != b"LIST" or data[c:c+4] != b"LOUT":
                    continue
                for kind,i,j in chunks(data,c+4,d):
                    if kind != b"LOUT" or j-i != 156 or word(data,i) >> 16 != 2:
                        continue
                    name = data[i+4:i+68].split(b"\0")[0].strip().decode("ascii","replace")
                    if name and name.isprintable():
                        amps.setdefault(word(data,i), name)
                        ref = data[i+68:i+132].rstrip(b" \0")
                        if save_resource and ref in assets:
                            start,end = assets[ref]
                            save_resource(name,word(data,i),file.name,data[start:end])
    require(amps, "No guitar amp names found in the POD Farm resources.")
    return Catalog("POD Farm", folder, tuple(sorted(amps.values(), key=str.casefold)))


def farm_tone(path=None):
    """Read the six amp controls from the local POD Farm factory Criminal tone."""
    path = path or ROOT/"POD Farm 2/Factory/Preset/Guitar/High Gain/Criminal.l6t"
    try:
        raw = read_image(path)
        def walk(a,b,depth=0):
            require(depth<12,"Invalid tone nesting.")
            for tag,i,j in chunks(raw,a,b):
                if tag in (b"LIST",b"FORM"):
                    yield from walk(i+4,j,depth+1)
                if tag!=b"MINF" or j-i<4 or word(raw,i)!=0x20049:
                    continue
                settings = {}
                for kind,x,y in chunks(raw,j,b):
                    if kind!=b"PARM" or y-x!=12:
                        break
                    key,fmt,v = struct.unpack_from(">IIf",raw,x)
                    if key>>16==0x3f10 and fmt==1 and key&65535<6 and 0<=v<=1:
                        settings[key&65535]=word(raw,x+8)
                if len(settings)==6:
                    yield tuple(settings[k] for k in (3,0,1,2,4,5))
        if raw[:4]==b"FORM" and raw[8:12] in (b"L6PA",b"L6P2") and word(raw,4)+8==len(raw):
            found = list(walk(12,len(raw)))
            if len(found)==1:
                return path,raw,found[0]
    except (ValueError,OSError):
        pass
    return None


def tmf_identifiers(data, first, stop, indexed=False):
    """Read the descriptor name directory for measured Firehawk/AMPLIFi versions."""
    require(data[:4] == b"L6IA" and word(data,20) == 10, "Unexpected TMF directory.")
    p = 24
    for section in range(6):
        length = 4 * word(data,p+16)
        require(word(data,p) == section and length >= 512, "Unexpected TMF section.")
        p += 36
        require(p+length <= len(data) and word(data,p+12) == length-512, "Incomplete TMF section.")
        p += length
    block = data[p-length+512:p]
    require(block[:4] == b"@#$^", "Missing TMF model table.")
    start, directory = word(block,12), word(block,24)
    count = word(block,start)
    strings = start+8+12*count
    require(strings <= directory <= len(block) and directory % 4 == 0, "Invalid TMF name pool.")
    pool = bytearray(directory)
    for i in range(4):
        pool[i::4] = block[3-i:directory:4]
    for row in range(first,stop):
        offset = directory + 56*row
        index = word(block,offset+8)
        require(index < count and word(block,offset+12) == row, "Invalid model name reference.")
        address = start+8+12*index
        pos = strings + word(block,address)
        end = pos + word(block,address+8)
        require(pos < end <= directory, "Invalid TMF name.")
        name = pool[pos:end].decode("ascii")
        if name != "Bypass":
            yield (row,name) if indexed else name


def paired(catalog,library):
    from firehawk_hd import NAMES
    if not library:
        return catalog
    choices = []
    for name in catalog.names:
        base = re.sub(r"^\d{4} ","",name)
        key = next((k for k,v in NAMES.items() if base==v),None)
        if catalog.title=="POD Farm" and key=="MississippiCriminal" and library.farm_key:
            key = library.farm_key
        choices.append((name,key))
    choices.sort(key=lambda pair:(pair[1] is None,"Mississippi Criminal" not in pair[0],pair[0].casefold()))
    return Catalog(catalog.title,catalog.path,catalog.names,library,tuple(choices))


def tmf_catalog(path,library=None):
    from firehawk_hd import NAMES, NATIVE, VERSIONS, Library
    raw = read_image(path)
    container = Container.parse(raw)
    data = container.unpack()
    digest = hashlib.sha256(raw).hexdigest()
    bounds = next((VERSIONS[k] for k,(_,sha) in SOURCES.items() if k in VERSIONS and sha == digest), None)
    if bounds:
        library = library or Library(path)
        require(library.digest==digest,"TMF source changed. Reopen it.")
        choices=[(NAMES[key],key) for key in NAMES]
        choices.sort(key=lambda p:(p[1]!="MississippiCriminal",p[0].casefold()))
        choices.extend(sorted(((v+" (HD)",k) for k,v in library.native.items()),key=lambda p:p[0].casefold()))
        return Catalog(container.device,Path(path),tuple(name for name,_ in choices),library,tuple(choices))
    keys = experimental_names(data)
    def display(key):
        if key in NAMES:
            return NAMES[key]
        clean = key.removeprefix("HD_Amp").replace("Line6","Line 6 ").replace("_"," ")
        return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", clean).strip() + (" (HD)" if key.startswith("HD_Amp") else "")
    names = tuple(sorted(map(display,keys), key=str.casefold))
    require(names, "No supported amp catalog found in this file.")
    return Catalog(container.device,Path(path),names)

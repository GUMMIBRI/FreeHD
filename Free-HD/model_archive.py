"""Persistent local source records for tests. No device I/O or downloaded content."""
from pathlib import Path
import os
import re
import struct
import json
import zipfile

from amp_store import sha, store_file, json_bytes
from catalogs import ROOT, FARM, chunks, packages, tmf_identifiers
from firehawk_hd import VERSIONS, data_pool
from firmware import Container, word, require, read_image
from vetta import Vetta, decode

FAMILIES = {2:"Amp",3:"Bass amp",4:"Preamp",258:"Cab",259:"Cab",
            512:"Dynamics",514:"Delay",515:"Modulation",516:"Reverb",
            517:"Distortion",518:"Wah",519:"Volume",522:"Filter",523:"Utility",524:"EQ"}
EDIT = Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)"))/"Line6/Line 6 Edit/Line 6 Edit.exe"
TABLES = {
    "PODxt":("podxt/L6PODxtParamMap", "3092741706674148563731965226cc7b56e8d1d1db55bbd1ddacf2f2bc3f4888"),
    "Bass PODxt":("basspodxt/L6BassPODxtParamMap","593101c09c3d4b47105b2ba7c18ac35713b3297fc9629d1baeffb1a84a493dd4"),
    "HD147":("hd147/L6HD147ParamMap","4742825783eb43eb1cc4833d7a559e7f4ae4e33ea7042f5dd3483f0bfdea76a5")
}


def edit_ids(path=EDIT):
    # Read only the known editor's model lists. No Java code is executed.
    with zipfile.ZipFile(path) as archive:
        for device,(key,digest) in TABLES.items():
            info=archive.getinfo("modules/sharctone/device/"+key+".class")
            require(info.file_size<8192,"Unexpected Line 6 Edit table.")
            raw=archive.read(info)
            require(sha(raw)==digest,"Unrecognized Line 6 Edit table.")
            ids=set()
            values={}
            p=10
            for n in range(1,int.from_bytes(raw[8:10],"big")):
                tag=raw[p]
                if tag==1:
                    break
                if tag==3:
                    values[n]=word(raw,p+1)
                p+=3 if tag in (7,8) else 5
            for table in re.findall(rb'\xbc\x0a((?:\x59.{1,6}?\x4f)+)\xb3',raw,re.S):
                for v in re.findall(rb'\x12(.)\x4f',table,re.S):
                    ids.add(values[v[0]])
            yield device,ids


def package_rows(raw):
    require(raw[:4]==b"FORM" and raw[8:12]==b"L6RB" and word(raw,4)==len(raw)-8,"Bad asset package.")
    assets={}
    for tag,a,b in chunks(raw,12,len(raw)):
        if tag==b"LIST" and raw[a:a+4]==b"RESD":
            for sub,i,j in chunks(raw,a+4,b):
                if sub==b"RESI" and j-i>=84 and word(raw,i+68)==j-i-84:
                    assets[raw[i+4:i+68].rstrip(b" \0")]=raw[i+84:j]
    for tag,a,b in chunks(raw,12,len(raw)):
        if tag!=b"LIST" or raw[a:a+4]!=b"LAYO":
            continue
        for group,c,d in chunks(raw,a+4,b):
            if group!=b"LIST" or raw[c:c+4]!=b"LOUT":
                continue
            for k,i,j in chunks(raw,c+4,d):
                if k!=b"LOUT" or j-i!=156:
                    continue
                code=word(raw,i)
                family=FAMILIES.get(code>>16)
                name=raw[i+4:i+68].rstrip(b" \0").decode("ascii","replace").strip()
                if family and name and name.isprintable():
                    yield code,family,name,assets.get(raw[i+68:i+132].rstrip(b" \0"),b"")


def tmf_rows(lib):
    raw=Container.parse(lib.image).unpack()
    pool=data_pool(raw)
    first,stop=VERSIONS[lib.title]
    count={"Firehawk FX 1.30":409,"Firehawk 1500 1.30":412,"AMPLIFi TT 2.61":351}[lib.title]
    for i,key in tmf_identifiers(raw,0,count,indexed=True):
        if first<=i<stop or i==0 or key.endswith("GuitarFlow") or key=="Tuner":
            continue
        cab=re.match(r'^(\d+x\d+.+?)(?:Live[24]x12|[24]x12|Studio(?:421|57OffAxis|57OnAxis|U67))$',key)
        title=cab[1] if cab else key
        name=re.sub(r'(?<=[a-z])(?=[A-Z])|(?<=\d)(?=[A-Z])',' ',title.replace('_',' '))
        family="Cab" if cab or key.startswith("NoCab") else "Effect"
        data=b""
        try:
            w=pool(i+1)
            if w[:2]==(3,2):
                data=struct.pack(">"+str(len(w))+"I",*w)
        except ValueError:
            pass
        yield family,name,key,data


def vetta_rows(lib):
    data=decode(lib.image)
    positions=[p for p in range(0x98be0,0xaf000,4)
               if word(data,p+36)==1 and word(data,p+32)<120
               and re.fullmatch(rb'[ -~][ -~\x00]{31}',data[p:p+32])]
    require(len(positions)==162,"Unknown Vetta effects layout.")
    for i,p in enumerate(positions):
        if 125<=i<=132 or (i<161 and positions[i+1]-p<40):
            continue
        name=data[p:p+16].split(b"\0")[0].decode("ascii").strip()
        family="Cab" if i<56 else "Effect"
        # Keep the source offset for future testing. Never guess a DSP record boundary.
        yield family,name,f"{name} @ {p:06x}",b""


class Archive:
    def __init__(self,root):
        self.root=Path(root)/"Test library"
        self.index=self.root/"Indexes"

    def add(self,title,origin,digest,rows):
        result=[]
        for family,name,detail,data in rows:
            if not name:
                continue
            kind=family if family in ("Cab","Amp","Preamp") else "Amp" if family=="Bass amp" else "Effect"
            token=sha(data) if data else ""
            if data:
                store_file(self.root/"Records"/token[:2]/(token+".bin"),data)
            result.append(dict(kind=kind,family=family,name=name,detail=detail,
                               size=len(data),record=token))
        if result:
            raw=json_bytes(dict(source=title,origin=origin,digest=digest,rows=result))
            store_file(self.index/(sha(raw)+".json"),raw)
        return len(result)

    def read(self):
        seen=set()
        for file in sorted(self.index.glob("*.json"),key=lambda f:f.stat().st_mtime_ns,reverse=True):
            raw=read_image(file)
            require(sha(raw)==file.stem,"Changed library index: "+file.name)
            doc=json.loads(raw)
            key=(doc["source"],doc["digest"])
            if key not in seen:
                seen.add(key)
                yield doc

    def companion(self,lib):
        rows=vetta_rows(lib) if isinstance(lib,Vetta) else tmf_rows(lib)
        return self.add(lib.title,lib.source.name,lib.digest,rows)

    def installed(self,folder=FARM):
        # Additional IDs in Line 6 Edit's L6AssetDefs_const with no local Farm layout.
        labels={0x30000:("Bass amp","Bass Bypass"),0x1030000:("Cab","No Bass Cabinet"),
                0x2030016:("Modulation","Stereo Chorus"),
                0x102001d:("Cab","2x10 1963 Vibroverb")}
        count=0
        for file in dict.fromkeys([*packages(folder),*packages(ROOT/"L6TWXG/data/res"),*packages(ROOT/"L6TWXG/data/resdl")]):
            if file.name.casefold()=="tw_app.ast":  # application UI resources
                continue
            raw=read_image(file)
            family="GearBox" if file.suffix.lower()==".ast" else "POD Farm"
            rows=[]
            for code,group,name,data in package_rows(raw):
                labels.setdefault(code,(group,name))
                rows.append((group,name,f"{file.stem} • {code:08X}",data))
            count+=self.add(family,file.name,sha(raw),rows)
        if EDIT.is_file():
            try:
                tables=list(edit_ids())
            except (ValueError,KeyError,zipfile.BadZipFile):
                # Do not try to interpret other versions as the measured Edit tables.
                tables=[]
            for device,ids in tables:
                rows=[(*labels.get(k,(FAMILIES.get(k>>16,"Utility"),f"Unidentified {k:08X}")),
                       f"Line 6 Edit • {k:08X}",b"") for k in sorted(ids)]
                count+=self.add(device,"Line 6 Edit",sha(json_bytes(sorted(ids))),rows)
        return count

    def extra(self,path):
        from dt_reader import Bank as DTBank
        from dt_models import load_labels,read_list
        path=Path(path)
        raw=read_image(path)
        digest=sha(raw)
        if path.suffix.lower()==".xtf":
            require(digest=="6412f282fb852812b74889e23473c40e33767361f80e975df84c7c9c82aaa6c5",
                    "Unknown PODxt file.")
            store_file(self.root/"Sources"/(digest+".xtf"),raw)
            return 0
        require(path.suffix.lower()==".vaf","Choose a DT .vaf or PODxt .xtf file.")
        bank=DTBank(raw,word(raw,28)-0x150000)
        for p in (path.with_suffix(".models.json"),Path(str(path)+".models.json")):
            if p.is_file():
                load_labels(bank,read_list(p))
                break
        report=path.parent/"inspection.json"
        table=path.parent/"30-pairs.csv"
        if report.is_file() and table.is_file() and json.loads(read_image(report)).get("sha256")==digest:
            import csv
            names=list(csv.DictReader(read_image(table).decode("utf-8-sig").splitlines()))
            if len(names)==30 and all(r["Slot"]==str(i+1) for i,r in enumerate(names)):
                for i,x in enumerate(bank.slots):
                    if x.origin=="Unknown":
                        label=names[i%30].get("Normal" if i<30 else "Low Volume","")
                        if label and label.isprintable():
                            x.name=label
        store_file(self.root/"Sources"/(digest+".vaf"),raw)
        rows=[]
        for i,x in enumerate(bank.slots):
            mode="Normal" if i<30 else "Low volume"
            name=x.name.removesuffix(" Pre") if x.origin!="Unknown" else x.name
            rows.append(("Preamp" if i<30 else "Amp", name,
                         f"{mode} {i%30+1:02} • {path.stem}",x.data+x.chain))
        return self.add(bank.title,path.name,digest,rows)

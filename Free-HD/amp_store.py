"""Local library for personal firmware snapshots and model data. No network access."""
from pathlib import Path
import hashlib
import json
import re
import tempfile
import os

from bank import Bank
from firmware import require, read_image
from catalogs import Catalog, farm_catalog, farm_tone, paired, tmf_catalog
from firehawk_hd import Library
from vetta import Vetta, VARIANTS


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def json_bytes(obj):
    return (json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode()


def store_file(path,raw):
    path.parent.mkdir(parents=True,exist_ok=True)
    if path.exists():
        require(path.stat().st_size==len(raw) and path.read_bytes()==raw,
                f"Different content already exists in the library at {path.name}.")
        return
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        temp = Path(f.name)
        f.write(raw)
    try:
        if path.exists():
            require(path.read_bytes()==raw,"Conflicting library file.")
        else:
            os.replace(temp,path)
    finally:
        temp.unlink(missing_ok=True)


class Store:
    def __init__(self,folder):
        self.root=Path(folder)
        self.sources=self.root/"Sources"
        self.warnings=[]
        self.library={}

    def save_amp(self,folder,name,raw):
        slug=re.sub(r'[^a-zA-Z0-9 +_().-]',"-",name)[:60].strip(" .") or "Amp"
        file=self.root/"Amps"/folder/f"{slug} - {sha(raw)[:16]}.amp"
        store_file(file,raw)
        return str(file.relative_to(self.root))

    def snapshot(self,source):
        if isinstance(source,Catalog) and source.title=="POD Farm":
            return self.store_farm(source)
        is_hd=isinstance(source,Bank)
        path=source.source if is_hd else source.path
        raw=source.image if is_hd else read_image(path)
        digest=sha(raw)
        base=self.sources/digest
        vetta = not is_hd and isinstance(source.library,Vetta)
        if vetta:
            template = source.library.template
            if template.digest not in self.library:
                self.snapshot(tmf_catalog(template.source,template))
        target=base/("source.phf" if is_hd else "source.syx" if vetta else "source.tmf")
        store_file(target,raw)
        meta=base/"source.json"
        if not meta.exists():
            store_file(meta,json_bytes(dict(filename=path.name)))
        if is_hd:
            for key,entry in source.entries.items():
                if not entry.shared:
                    self.save_amp("HD",entry.name,source.stream[entry.start:entry.end])
            for entry in source.blocks.values():
                if entry.editable:
                    folder="Cabs" if entry.group==3 else "Effects"
                    data=source.stream[entry.start:entry.end]
                    safe=re.sub(r"[^a-zA-Z0-9 +_().-]","-",entry.name)[:60]
                    store_file(self.root/folder/entry.family/f"{safe} - {sha(data)[:16]}.model",data)
            copy=Bank(None,target)
            copy.display_name=source.source.name if source.source!=target else getattr(source,"display_name",target.name)
        elif vetta:
            copy = Vetta(target,template).catalog()
            for k in VARIANTS:
                entry = copy.library.entries[k]
                self.save_amp("Vetta",entry.name,entry.data+entry.route)
        else:
            copy=tmf_catalog(target)
            if copy.library:
                for key,trial in copy.library.entries.items():
                    if not trial.tone:
                        self.save_amp("AMPLIFi TT" if copy.title.startswith("AMPLIFi") else "Firehawk",trial.name,trial.data+trial.route)
            store_file(base/"names-tmf-v2.json",json_bytes(copy.names))
        store_file(base/"complete",digest.encode())
        self.library[digest]=copy
        return copy

    def store_farm(self,catalog):
        resources=[]
        def save(name,model,package,data):
            file=self.save_amp("POD Farm",name,data)
            resources.append(dict(name=name,model=model,package=package,file=file,sha256=sha(data)))
        detected=farm_catalog(catalog.path,save)
        data=dict(names=list(detected.names),resources=resources)
        tone=farm_tone()
        if tone:
            _,raw,_=tone
            data["tone"]=sha(raw)
            store_file(self.root/"Tones"/sha(raw)/"Criminal.l6t",raw)
        lib=catalog.library
        if lib:
            companion=self.snapshot(tmf_catalog(lib.source,lib))
            data["companion"]=companion.library.digest
        raw=json_bytes(data)
        index=self.root/"POD Farm"/(sha(raw)+".json")
        store_file(index,raw)
        return self.read_farm(index)

    def read_farm(self,index):
        raw=read_image(index)
        require(sha(raw)==index.stem,"POD Farm library index changed.")
        data=json.loads(raw)
        names=data["names"]
        require(isinstance(names,list) and all(isinstance(n,str) for n in names),"Bad amp list.")
        catalog=Catalog("POD Farm",index,tuple(names))
        other=self.library.get(data.get("companion"))
        if not isinstance(other,Catalog) or not other.library:
            other=next((s for s in self.library.values() if isinstance(s,Catalog) and s.library and not isinstance(s.library,Vetta)),None)
        if not other:
            return catalog
        tone=False
        if "tone" in data:
            digest=data["tone"]
            require(re.fullmatch("[0-9a-f]{64}",digest),"Bad tone fingerprint.")
            tone=self.root/"Tones"/digest/"Criminal.l6t"
            require(sha(read_image(tone))==digest,"Cached tone changed.")
        lib=Library(other.path,tone)
        if lib.farm_key:
            t=lib.entries[lib.farm_key]
            self.save_amp("AMPLIFi TT" if lib.title.startswith("AMPLIFi") else "Firehawk",t.name+" - Farm controls",t.data+t.route)
        return paired(catalog,lib)

    def reopen(self):
        vetta_files = []
        for marker in sorted(self.sources.glob("*/complete")):
            folder=marker.parent
            try:
                if (folder/"source.syx").is_file():
                    vetta_files.append(folder/"source.syx")
                    continue
                hd=folder/"source.phf"
                path=hd if hd.is_file() else folder/"source.tmf"
                require(sha(read_image(path))==folder.name,"Source fingerprint differs.")
                if path==hd:
                    item=Bank(None,path)
                    item.display_name=json.loads(read_image(folder/"source.json"))["filename"]
                else:
                    item=tmf_catalog(path)
                    if item.library and not (folder/"names-tmf-v2.json").exists():
                        self.snapshot(item)
                self.library[folder.name]=item
                yield item
            except (ValueError,TypeError,KeyError,OSError) as exc:
                self.warnings.append(f"{folder.name[:8]} — {exc}")
        for path in vetta_files:
            try:
                require(sha(read_image(path))==path.parent.name,"Source fingerprint differs.")
                template = next((c.library for c in self.library.values() if isinstance(c,Catalog)
                                 and c.library and not isinstance(c.library,Vetta)),None)
                item = Vetta(path,template).catalog()
                self.library[path.parent.name] = item
                yield item
            except (ValueError,OSError) as exc:
                self.warnings.append(f"Vetta — {exc}")
        for path in sorted((self.root/"POD Farm").glob("*.json"),key=lambda f:f.stat().st_mtime):
            try:
                yield self.read_farm(path)
            except (ValueError,TypeError,KeyError,OSError) as exc:
                self.warnings.append(f"POD Farm — {exc}")

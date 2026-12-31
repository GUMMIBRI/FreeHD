"""Mixed DT50 projects. Firmware placement is independent of the eight live memories."""
from copy import copy, deepcopy
from pathlib import Path
import json, hashlib
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory

from workbench import Project, read_doc, encode, save_new, labels
from codec import check
from dt_bank import Bank
import mixed_bank as mix
import dt_chamber as fx
import nam_library as lib
from studio_widgets import fd, msg, GOLD, TEAL, DIM

FORMAT="DT50-mixed-project/2"
SUFFIX=".dtbank.json"


def find_base(current=None):
    for path in (current, Path.home()/"Desktop"/"DT50 - Previous Heavy 30 v1"/mix.BASE_NAME,
                 Path.home()/"Documents"/"DT Studio"/mix.BASE_NAME):
        if path and Path(path).is_file():
            try:
                return Path(path),mix.base_from(Path(path))
            except (ValueError,OSError):
                continue
    path=fd.askopenfilename(title="Locate the original Heavy 30 v1",filetypes=[("DT50 firmware","*.vaf")])
    if path:return Path(path),mix.base_from(Path(path))
    raise ValueError("Mixed bank needs the DT50 Head Heavy 30 v1 file.")


def decode(doc):
    check(doc.get("base")==mix.HEAVY,"This project requires the Heavy 30 v1 base.")
    if doc.get("format")==mix.FORMAT:
        placed,ids=mix.allocate(doc["selected"],doc["nam"])
        check(ids==doc["slots"],"Invalid voice assignments.")
        return {n-1:"nam:"+k for k,n in placed.items()},ids
    check(doc.get("format")==FORMAT,"Select a mixed bank project.")
    plan={int(n)-1:"nam:"+k for n,k in doc["hosts"].items()}
    for n,source in doc.get("links",{}).items():
        check(int(n)-1 not in plan and type(source) is int,"Invalid model link.")
        plan[int(n)-1]=f"slot:{source-1}"
    return plan,doc["settings"]["voices"]


class Mixed(Project):
    mixed=True
    def __init__(self,heavy,doc=None,image=None):
        self.image=heavy
        self.pid=2
        self.base=None
        self.donors={}
        self.problem=""
        self.history=[]
        self.dirty=False
        self.rows=lib.entries()
        self.plan={}
        self.ids=mix.DEFAULT.copy()
        self.defaults=[{} for _ in range(30)]
        self.personal=[None]*8
        self.low_rows=[None]*8
        self.low_ids=self.ids[:]
        self.bound={():heavy.hash}
        if doc:
            self.plan,self.ids=decode(doc)
            if doc["format"]==FORMAT:
                self.chamber=fx.validate(doc["settings"].get("chamber",fx.DEFAULT),2,True)
                self.original_chamber=self.chamber
            self.low_ids=self.ids[:]
            self.validate(self.plan)
            for code in self.captures.values():
                key=code[4:]
                check(self.rows[key]==doc["nam"][key],"The saved capture or calibration has changed. Restore it in NAM Library.")
            if doc["format"]==FORMAT:
                st=doc["settings"]
                self.validate_data(st)
                self.defaults=st["defaults"]
                self.personal=st["personal"]
                self.low_rows=st["low_rows"]
                self.low_ids=st["low_ids"]
            if image:
                check(image.hash==doc.get("verified_image_sha256") and image.controller_ok,"The firmware and project do not match.")
                fx.verify_choice(image,self.chamber)
                actual={i:s.name for i,s in enumerate(image.slots[:30]) if s.origin==lib.FAMILY}
                check(actual=={i:self.model(i).name for i in self.captures},"The NAM slots differ from the saved project.")
                self.bound[self.signature()]=image.hash
            elif doc.get("binding") and doc["binding"]==self.binding(doc["verified_image_sha256"]):
                digest=doc["verified_image_sha256"]
                check(isinstance(digest,str) and len(digest)==64 and all(x in "0123456789abcdef" for x in digest),"Invalid image reference.")
                self.bound[self.signature()]=digest
        self.start=self.plan.copy()

    def binding(self,digest):
        # Reuse the saved target fingerprint after moving a project, never infer what is installed.
        return hashlib.sha256(encode([self.signature(),digest])).hexdigest() if digest else None

    def signature(self):
        plan=tuple(sorted(self.plan.items()))
        return plan if self.chamber==fx.DEFAULT else plan+(("chamber",self.chamber),)

    @property
    def digest(self):
        return self.bound.get(self.signature())

    @property
    def captures(self):
        return {i:c for i,c in self.plan.items() if c.startswith("nam:")}

    def validate(self,plan):
        seen=set()
        for i,c in plan.items():
            check(type(i) is int and 0<=i<60 and isinstance(c,str),"Invalid destination.")
            if c.startswith("slot:"):
                src=int(c[5:])
                check(0<=src<60 and src//30==i//30 and src!=i,"Choose a different model in this mode.")
                check(not plan.get(src,"").startswith("nam:"),"That original amp hosts a capture. Restore it first.")
            else:
                check(c.startswith("nam:") and c[4:] in self.rows,"Save this capture in NAM Library first.")
                check(i+1 in mix.HOSTS,"NAM fits Normal 21, 23 and 28.")
                check(c not in seen,"Already in this bank. Assign the existing slot on Voices.")
                seen.add(c)

    def model(self,j):
        code=self.plan.get(j,"")
        if code.startswith("slot:"):return self.image.slots[int(code[5:])]
        item=self.image.slots[j]
        if code:
            item=copy(item)
            item.name=lib.model_name(self.rows[code[4:]])
            item.origin=lib.FAMILY
            item.changed=True
        return item

    def propose(self,j,code):
        plan=self.plan.copy()
        if code is None or code==f"slot:{j}":
            plan.pop(j,None)
        else:plan[j]=code
        self.validate(plan)
        return plan

    def host(self,key,voice):
        code="nam:"+key
        if code in self.plan.values():
            return next(i for i,k in self.plan.items() if k==code)+1
        occupied={n for i,n in enumerate(self.ids) if i!=voice}
        return next((n for n in mix.HOSTS if n-1 not in self.plan and n not in occupied and f"slot:{n-1}" not in self.plan.values()),None)

    def document(self):
        self.validate(self.plan)
        st=self.data(self.digest)
        st["plan"]={}
        return deepcopy(dict(format=FORMAT,base=mix.HEAVY,settings=st,
            hosts={str(i+1):v[4:] for i,v in self.captures.items()},
            links={str(i+1):int(c[5:])+1 for i,c in self.plan.items() if c.startswith("slot:")},
            nam={v[4:]:self.rows[v[4:]] for v in self.captures.values()},
            verified_image_sha256=self.digest,binding=self.binding(self.digest),hardware_verified=False))

    def save_settings(self,path):
        check(not path.with_name(path.name[:-len(SUFFIX)]+".vaf").exists(),"Choose a project name separate from the VAF.")
        files={path:encode(self.document())}
        if self.digest:
            for low,suffix in [(False,".voices.json"),(True,".low.voices.json")]:
                files[path.with_name(path.name[:-len(SUFFIX)]+suffix)]=encode(self.session(self.digest,low))
        check(not any(f.exists() for f in files),"Choose an unused project name.")
        for f,data in files.items():save_new(f,data)
        self.dirty=False


def build(heavy,doc,report=None):
    from native_bank import candidate
    check(heavy.pid==2 and heavy.hash==mix.HEAVY,"Use the original Heavy 30 v1 base.")
    placements,_=decode(doc)
    parts={}
    project=Mixed(heavy,doc)
    project.validate(placements)
    for i,code in placements.items():
        if code.startswith("slot:"):continue
        key=code[4:]
        row,path=lib.read(key)
        check(row==doc["nam"][key],"Capture changed. Open the project again.")
        record=lib.build(path,[row["reference"][k] for k in lib.ORDER])
        check(lib.digest(record)==row["model"],"Capture changed during conversion.")
        parts[i+1]=lib.model_args(row,record)
    result=candidate(heavy,parts)[0] if parts else heavy
    links={i:int(c[5:]) for i,c in placements.items() if c.startswith("slot:")}
    if links:
        import codec
        # Mirror the stock DT editor's existing model link. No donor data is moved.
        d=bytearray(result.dsp)
        for i,j in links.items():
            target,source=heavy.slots[i].ptr,heavy.slots[j].ptr
            d[target:target+4]=heavy.dsp[source:source+4]
        stream,_=codec.rewrite(result.stream,d.translate(codec.REV))
        linked=Bank(codec.wrap(result.raw,stream),2)
        check(linked.controller_ok and linked.dsp==d and linked.graphs==result.graphs and
              linked.links==result.links,"Failed model link verification.")
        for i,slot in enumerate(linked.slots):
            original=result.slots[links.get(i,i)]
            check((slot.key,slot.selector,slot.pos)==(original.key,original.selector,original.pos),
                  "A reference points to the wrong model.")
        check(codec.rewrite(linked.stream,result.dsp.translate(codec.REV))[0]==result.stream,
              "Model link round trip failed.")
        result=linked
    if project.chamber!=fx.DEFAULT:
        result,receipt=fx.apply(result,project.chamber,"mixed" if parts else "heavy")
        if report is not None:report.update(receipt)
    labels(result)
    return result


def write_build(p,dest,test):
    doc=p.document()
    report={}
    bank=build(p.image,doc,report)
    doc["verified_image_sha256"]=doc["settings"]["output"]=bank.hash
    doc["binding"]=p.binding(bank.hash) if test else None
    doc["models"]=mix.model_list(bank)
    stem=dest.name[:-4] if test else dest.name[:-len(SUFFIX)]
    def file(ext):return dest.with_name(stem+ext)
    header=["DT50 Head    /    Experimental. Previous trial had very loud output. Physical controls remain unverified.",
            "Voice assignments are separate DT Live drafts. Hardware behavior is unverified.",""]
    if report:
        header.extend(["Chamber = "+fx.describe(p.chamber)+" preamp. Enable Chamber on the desired voices.",
                       "Reverb Mix controls amount. Existing Mix values can increase level. Both sends on uses After.",""])
    for i,voice in enumerate(mix.VOICES):
        def label(low):
            n=p.assignments(low)[0][i]
            return f"{n:02}  {p.model(n-1+30*low).name}" if n else ("Keep" if n is None else "Off")
        header.append(f"{voice:5}   {label(False)}    /    Low   {label(True)}")
    files={file(SUFFIX):encode(doc),file(".models.json"):encode(doc["models"]),
           file(".voices.json"):encode(p.session(bank.hash)),file(".low.voices.json"):encode(p.session(bank.hash,True)),
           file(" - Voices.txt"):"\n".join(header).encode("utf-8-sig"),
           file(".vaf" if test else " - DO NOT FLASH.vaf.offline"):bank.raw}
    if report:files[file(".chamber.json")]=encode(report)
    check(not any(f.exists() for f in [*files,file(".vaf"),file(" - DO NOT FLASH.vaf.offline")]),"Choose a new name. Existing files were left alone.")
    with TemporaryDirectory(dir=dest.parent) as folder:
        for path,data in files.items():save_new(Path(folder)/path.name,data)
        for path in files:
            check(not path.exists(),"File already exists.")
            (Path(folder)/path.name).rename(path)
    return bank.hash


def open_mixed(app,path=None,step=1,empty=False):
    current=app.project
    if path is None and isinstance(current,Mixed):
        app.step=step
        app.show("craft")
        return current
    source,heavy=find_base(getattr(app,"source",None))
    doc=None
    image=None
    if path:
        path=Path(path)
        if path.suffix.lower()==".vaf":path=path.with_suffix(SUFFIX)
        doc=read_doc(path)
        file=path.with_name(path.name[:-len(SUFFIX)]+".vaf")
        if file.is_file() and doc.get("verified_image_sha256"):
            image=Bank(file.read_bytes(),2)
            labels(image)
    p=Mixed(heavy,doc,image)
    if not doc:
        chosen=mix.initial(p.rows)
        hosts,p.ids=mix.allocate(chosen,p.rows)
        p.plan={n-1:"nam:"+key for key,n in hosts.items()}
        if current and current.image.hash==heavy.hash:
            p.personal=deepcopy(current.personal)
            p.defaults=deepcopy(current.defaults)
            p.low_ids=current.low_ids[:]
            p.low_rows=deepcopy(current.low_rows)
            p.ids=[default if n is None else n for n,default in zip(current.ids,p.ids)]
            p.plan.clear()
        if empty:p.plan.clear()
        p.dirty=bool(p.plan)
    if app.changed() and not msg.askokcancel("Open mixed bank","Switch to this project and discard unsaved edits?",parent=app.win):return
    app.pid=2
    app.load(file if image else source,False,confirmed=True)
    app.project=p
    app.show_sources(({}, {}, {}, ""))
    app.step=step
    app.edit_voice=2
    app.idx=22
    app.show("craft")
    return p


def save(app):
    p=app.project
    path=fd.asksaveasfilename(parent=app.win,title="Save project and voice settings" if p.digest else "Save mixed project",
             filetypes=[("Mixed project","*.dtbank.json")],defaultextension=SUFFIX,initialfile="My DT50 voices.dtbank.json")
    if not path:return
    file=Path(path)
    check(file.name.lower().endswith(SUFFIX),"Use the .dtbank.json extension.")
    p.save_settings(file)
    app.note(("Saved project and both DT Live drafts. No firmware written.   " if p.digest else "Project saved. Build the new models before exporting voice drafts.   ")+file.name,TEAL)


def export(app,test=True):
    p=app.project
    if not p.needs_firmware:return save(app)
    if getattr(app,"writing_bank",False):return
    if test and not msg.askyesno("Experimental DT50 Head firmware",
            fx.warning(p.chamber)+"Export files only? The prior test produced extremely loud output. "
            "Timing and physical controls remain unverified. Installing may cause sudden high volume, lost settings or boot failure. "
            "Voice settings are separate DT Live drafts. Nothing will be flashed.",icon="warning",default="no",parent=app.win):return
    ext=".vaf" if test else SUFFIX
    path=fd.asksaveasfilename(parent=app.win,title="Export test files" if test else "Save offline preview",
        filetypes=[("DT50 test" if test else "Offline project","*"+ext)],defaultextension=ext,initialfile="DT50 Head - Mixed Bank"+ext)
    if not path:return
    dest=Path(path)
    check(dest.name.lower().endswith(ext),"Choose a file ending in "+ext)
    snap=copy(p)
    snap.plan=p.plan.copy()
    for key in ("ids","personal","low_ids","low_rows","defaults","rows","bound"):
        setattr(snap,key,deepcopy(getattr(p,key)))
    app.note("Building the selected models and checking all 60 positions...",TEAL)
    app.writing_bank=True
    app.update_mixed_status()
    pool=ThreadPoolExecutor(1)
    job=pool.submit(write_build,snap,dest,test)
    pool.shutdown(wait=False)
    def finish():
        if not job.done():app.win.after(80,finish);return
        app.writing_bank=False
        if app.page=="craft" and isinstance(app.project,Mixed):app.update_mixed_status()
        try:
            digest=job.result()
            if app.project is p:
                if test:
                    p.bound[snap.signature()]=digest
                    p.start=snap.plan.copy()
                    p.original_chamber=snap.chamber
                if snap.document()["settings"]|{"output":None}==p.document()["settings"]|{"output":None} and snap.plan==p.plan:p.dirty=False
                if app.page=="craft":app.update_mixed_status()
            app.note("Saved "+dest.name+" and both voice drafts. No device changes.",TEAL)
        except Exception as exc:app.error(exc)
    app.win.after(80,finish)

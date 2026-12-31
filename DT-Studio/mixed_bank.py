"""Heavy 30 project editor. Build and verify in RAM. Never install or send MIDI."""
import json
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

import nam_library as library
from studio_widgets import tk, frame, btn, label, combo, pack, fd, msg, BG, P, EDGE, FG, TEAL, GOLD, DIM
from workbench import labels
from dt_bank import Bank
from dt_nam import HEAVY
from dt_names import model_list

HOSTS=(23,21,28)
BASE_NAME="DT50-Head-Heavy-30-v1.vaf"
FORMAT="DT50-mixed-project/1"
DEFAULT=[13,24,23,17,10,12,26,5]
VOICES=["A I","A II","A III","A IV","B I","B II","B III","B IV"]


def base_from(path):
    if path.stat().st_size>2_000_000:
        raise ValueError("Select the previous DT50 Head Heavy 30 v1 VAF.")
    base=Bank(path.read_bytes(),2)
    if base.hash!=HEAVY or not base.controller_ok:
        raise ValueError("Select the original Heavy 30 v1. Earlier NAM trials cannot be used.")
    labels(base)
    return base


def initial(rows):
    selected=DEFAULT.copy()
    for pos,title in [(2,"5150 III Red - Amp Only"),(4,"5150 III Red Boost - Amp Only")]:
        selected[pos]=next((k for k,v in rows.items() if v["name"]==title and not v.get("output_trim_db")),selected[pos])
    return selected


def allocate(selected,rows):
    if len(selected)!=8:
        raise ValueError("Choose all eight Normal voices.")
    hosts=[n for n in HOSTS if n not in selected]
    used={}
    for key in selected:
        if type(key) is int and 1<=key<=30:
            continue
        if not isinstance(key,str) or key not in rows:
            raise ValueError("A capture is missing. Add it in NAM Library and reopen the project.")
        if key not in used:
            if not hosts:
                raise ValueError("NAM uses slots 23, 21 and 28. Free one of these or choose fewer captures.")
            used[key]=hosts.pop(0)
    return used,[used.get(x,x) for x in selected]


def preview(base,selected,rows,*,image=False):
    used,assigned=allocate(selected,rows)
    if not used:
        raise ValueError("Select at least one NAM capture for a mixed bank.")
    from native_bank import candidate
    parts={}
    for key,host in used.items():
        d,path=library.read(key)
        if d!=rows[key]:
            raise ValueError("Library changed. Refresh and choose the model again.")
        record=library.build(path,[d['reference'][k] for k in library.ORDER])
        if library.digest(record)!=d['model']:
            raise ValueError("Saved conversion no longer matches its source.")
        parts[host]=library.model_args(d,record)
    result,_=candidate(base,parts)
    labels(result)
    doc=dict(format=FORMAT,base=base.hash,selected=selected,slots=assigned,
                models=model_list(result),nam={k:rows[k] for k in used},
                verified_image_sha256=result.hash,hardware_verified=False,
                note="Offline project only. Reopen in Mixed bank. This is not a firmware update.")


    return (doc,result.raw) if image else doc


def output_files(path):
    if not path.name.lower().endswith(".dtbank.json"):
        raise ValueError("Use a .dtbank.json project.")
    stem=path.name[:-len(".dtbank.json")]
    return (path.with_name(stem+" - DO NOT FLASH.vaf.offline"),
            path.with_name(stem+" - Voices.txt"))


def card(doc):
    lines=["DT50 Head    /    Offline plan only    /    Do not flash",
           "These are planned assignments. No amp memories have been changed.", ""]
    for i,(voice,slot,key) in enumerate(zip(VOICES,doc["slots"],doc["selected"])):
        if i==4:lines.append("")
        model=doc["models"]["normal"][slot-1]
        low=doc["models"]["low"][slot-1]
        lines.append(f"{voice:5}   {slot:02}    {model['name']}    /    Low Volume   {low['name']}")
        if isinstance(key,str):
            item=doc["nam"][key]
            refs=item["reference"]
            values="   ".join(f"{label} {refs[k]:g}" for label,k in zip(
                ["Drive","Bass","Mid","Treble","Presence","Vol"],["Gain","Bass","Mid","Treble","Presence","Ch Vol"]))
            lines.extend([f"              NAM A2 Lite    /    {item['cab']}    /    Input {item['input_trim_db']:+g} dB    /    Output {item.get('output_trim_db',0):+g} dB",
                          "              "+values])
    return ("\n".join(lines)+"\n").encode("utf-8-sig")


def verify_offline(base,path):
    image,_=output_files(path)
    test=path.with_name(path.name[:-len(".dtbank.json")]+".vaf")
    if test.exists():
        if image.exists():raise ValueError("Ambiguous build name. Save the preview and the test export under separate names.")
        image=test
    rows=library.entries()
    doc=json.loads(path.read_bytes())
    if doc.get("format")=="DT50-mixed-project/2":
        import mixed_workspace as ws
        p=ws.Mixed(base,doc)
        result=ws.build(base,doc)
        if result.hash!=doc["verified_image_sha256"] or result.raw!=image.read_bytes() or model_list(result)!=doc["models"]:
            raise ValueError("The saved image or labels do not match the project.")
        return doc
    selected=reopen(path,rows)
    doc,raw=preview(base,selected,rows,image=True)
    if json.loads(path.read_bytes())!=doc:
        raise ValueError("The saved plan differs from the current models or settings. Save a fresh preview under a new name.")
    if image.stat().st_size!=len(raw) or image.read_bytes()!=raw:
        raise ValueError("The offline image differs from the project. Build a new preview.")
    return doc


def save_offline(path,doc,raw):
    # Keep the plain project separate from an explicitly non-installable offline test artifact.
    if library.digest(raw)!=doc["verified_image_sha256"] or doc["hardware_verified"] is not False:
        raise ValueError("Wrong offline preview image.")
    image,guide=output_files(path)
    if path.with_name(path.name[:-len(".dtbank.json")]+".vaf").exists():
        raise ValueError("A VAF uses this name. Save your preview under a new name.")
    library._write(image,raw)
    if library.digest(image.read_bytes())!=doc["verified_image_sha256"]:
        raise ValueError("Disk readback of the offline image failed.")
    library._write(guide,card(doc))
    library._write(path,json.dumps(doc,indent=2).encode())
    return image


def export_test(dest,doc,raw):
    """Export under a fresh name. Keep the binary last and never install it."""
    if dest.suffix.lower()!=".vaf" or not dest.stem.strip():
        raise ValueError("Choose a .vaf file name.")
    if doc["hardware_verified"] is not False or doc["base"]!=HEAVY or library.digest(raw)!=doc["verified_image_sha256"]:
        raise ValueError("Invalid candidate.")
    bank=Bank(raw,2)
    labels(bank)
    if not bank.controller_ok or model_list(bank)!=doc["models"] or allocate(doc["selected"],doc["nam"])[1]!=doc["slots"]:
        raise ValueError("The model list or voice map differs from the test build.")
    draft={"format":"DTS1","volume_view":"normal","product":2,"sha256":bank.hash,
           "plan":{},"globals":{},"edits":[{"model":n} for n in doc["slots"]]}
    files={dest.with_suffix(".models.json"):json.dumps(doc["models"],indent=2).encode(),
           dest.with_suffix(".voices.json"):json.dumps(draft,indent=2).encode(),
           dest.with_suffix(".dtbank.json"):json.dumps(doc,indent=2).encode(),
           dest.with_suffix(".txt"):card(doc).decode("utf-8-sig").replace(
               "Offline plan only    /    Do not flash",
               "EXPERIMENTAL    /    Physical controls and output level unverified\n"
               "Previous test lost Channel A controls and was extremely loud. This is a file export only."
           ).encode("utf-8-sig"),
           dest:raw}
    if any(f.exists() for f in files) or any(f.exists() for f in output_files(dest.with_suffix(".dtbank.json"))):
        raise ValueError("Choose an unused file name. An export or companion file already exists.")
    import tempfile
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        for f,data in files.items():
            stage=Path(tmp)/f.name
            stage.write_bytes(data)
            if stage.read_bytes()!=data:
                raise ValueError("Disk verification failed.")
        for f in files:
            if f.exists():raise FileExistsError(f)
            (Path(tmp)/f.name).rename(f)


def reopen(file,rows):
    if file.stat().st_size>250000:
        raise ValueError("Choose a mixed bank project.")
    doc=json.loads(file.read_text(encoding="utf8"))
    if doc.get("format")!=FORMAT or doc.get("base")!=HEAVY or not isinstance(doc.get("selected"),list):
        raise ValueError("Expected a DT50 mixed bank project.")
    selected=doc["selected"]
    allocate(selected,rows)
    return selected


def show(editor):
    current=getattr(editor,"mixed_window",None)
    if current is not None and current.winfo_exists():
        current.deiconify()
        current.lift()
        return current
    candidates=[getattr(editor,"source",None),
                Path.home()/"Desktop"/"DT50 - Previous Heavy 30 v1"/BASE_NAME,
                Path.home()/"Documents"/"DT Studio"/BASE_NAME]
    base=None
    for file in candidates:
        if file:
            try:
                base=base_from(Path(file))
                break
            except (ValueError,OSError):
                pass
    if base is None:
        file=fd.askopenfilename(parent=editor.win,title="Choose DT50 Head Heavy 30 v1",filetypes=[("DT50 firmware","*.vaf")])
        if not file:return
        try:base=base_from(Path(file))
        except Exception as exc:
            msg.showerror("DT50 mixed bank",str(exc),parent=editor.win)
            return
    top=tk.Toplevel(editor.win,bg=BG)
    editor.mixed_window=top
    top.title("DT50 Head  /  Mixed bank")
    top.transient(editor.win)
    box=pack(frame(top,BG),padx=18,pady=16,fill="both",expand=True)
    header=pack(frame(box,BG),fill="x")
    pack(label(header,"DT50 Head    /    Mixed bank",20,FG,True),side="left")
    def close(e=None):
        top.destroy()
        editor.mixed_window=None
    top.protocol("WM_DELETE_WINDOW",close)
    top.bind("<Escape>",close)
    pack(btn(header,"Close",close),side="right")
    pack(label(box,"Heavy 30 v1    /    Normal voices    /    Low Volume models stay in place",14,TEAL),pady=(2,10),fill="x")
    rows=library.entries()
    keys=[]
    picks=[]
    details=[]
    def selection():
        return [keys[p.current()] for p in picks]
    def status(event=None):
        try:
            chosen=selection()
            used,assigned=allocate(chosen,rows)
            for key,n,detail in zip(chosen,assigned,details):
                desc="NAM A2 Lite   /   "+rows[key]["cab"] if key in rows else base.slots[n-1].origin
                low=base.slots[n+29].name
                detail.configure(text=f"{n:02}   {desc}     |     Low   {low}",fg=TEAL if key in rows else DIM)
            summary.configure(text=f"{len(used)} of 3 captures    /    "+("    ".join(
                f"{n:02} replaces {base.slots[n-1].name.removesuffix(' Pre')}" for n in used.values()) or "Choose a NAM model"),fg=FG)
            for action in (save,export): action.configure(state="normal" if used else "disabled")
            notice.configure(text="Saves an offline image, a voice list and your editable project.",fg=DIM)
        except ValueError as exc:
            for detail in details: detail.configure(text="Check your selections",fg=GOLD)
            summary.configure(text=str(exc),fg=GOLD)
            for action in (save,export): action.configure(state="disabled")
    def fill(values):
        keys[:]=list(rows)+list(range(1,31))
        names=["NAM   /   "+library.display(d,rows) for d in rows.values()]
        names.extend(f"{i:02}   /   {item.name}" for i,item in enumerate(base.slots[:30],1))
        for p,v in zip(picks,values):
            p.configure(values=names)
            p.current(keys.index(v))
        status()
    def refresh():
        if str(picks[0]["state"])=="disabled":
            top.after(250,refresh)
            return
        previous=selection()
        updated=library.entries()
        if not all(type(k) is int or k in updated for k in previous):
            msg.showerror("NAM library","Restore missing captures before refreshing.",parent=top)
            return
        rows.clear()
        rows.update(updated)
        fill(previous)
    top.refresh_models=refresh
    def load():
        path=fd.askopenfilename(parent=top,filetypes=[("Mixed bank project","*.dtbank.json"),("JSON","*.json")])
        if not path:return
        try:
            refresh()
            fill(reopen(Path(path),rows))
        except Exception as exc:msg.showerror("Open project",str(exc),parent=top)
    tools=pack(frame(box,BG),fill="x",pady=(0,10))
    from dt_nam import show_lab
    pack(btn(tools,"NAM Library",lambda:show_lab(editor)),side="left")
    pack(btn(tools,"Refresh models",refresh),side="left",padx=6)
    pack(btn(tools,"Open project",load),side="right")
    pack(btn(tools,"Check saved build",lambda:check(True)),side="right",padx=6)
    area=pack(frame(box,BG),fill="x")
    area.columnconfigure((0,1),weight=1,uniform="channels")
    for channel in range(2):
        card=frame(area,P,padx=12,pady=10)
        card.grid(row=0,column=channel,padx=(6 if channel else 0,0 if channel else 6),sticky="ew")
        pack(label(card,"Channel "+"AB"[channel],16,GOLD,True),fill="x")
        for i in range(4):
            row=pack(frame(card),fill="x",pady=(10,0))
            pack(label(row,VOICES[channel*4+i],14,FG,True,width=5),side="left")
            item=pack(combo(row,[],37),side="left",expand=True,fill="x")
            item.bind("<<ComboboxSelected>>",status)
            picks.append(item)
            details.append(pack(label(card,"",12,DIM),fill="x",pady=(3,0)))
    summary=pack(label(box,"",14,FG,True),fill="x",pady=(12,4))
    pack(label(box,"Experimental    /    Previous test lost Channel A controls at high volume. Hardware behavior is unverified.",14,GOLD),fill="x")
    foot=pack(frame(box,BG),fill="x",pady=(10,0))
    def check(verify=False):
        if verify:
            file=fd.askopenfilename(parent=top,title="Check saved project and image",filetypes=[("Mixed bank project","*.dtbank.json")])
            if file:work(Path(file),True)
            return
        path=fd.asksaveasfilename(parent=top,title="Save mixed bank project",defaultextension=".dtbank.json",
            filetypes=[("Mixed bank project","*.dtbank.json")],initialfile="My DT50.dtbank.json")
        if not path:return
        dest=Path(path)
        if not dest.name.lower().endswith(".dtbank.json"):
            msg.showerror("Save project","Use the .dtbank.json project extension.",parent=top)
            return
        if not dest.exists() and any(f.exists() for f in output_files(dest)):
            if not msg.askyesno("Replace preview files?", "An offline image or voice list already exists for this name. Replace it?",parent=top):
                return
        work(dest,False)
    def ask_export():
        if not msg.askyesno("Experimental DT50 Head firmware",
                "Create test files only?\n\nThe previous test was extremely loud and Channel A controls failed. "
                "This revision has only been simulated. Its timing, output level and physical controls are unverified. "
                "Installing experimental firmware can cause sudden high output, lost settings or boot failure.\n\n"
                "The builder will create a VAF, project, voice list, model labels and DT Live draft. "
                "It will not connect to the amp or change its eight voice assignments.",icon="warning",default="no",parent=top):return
        path=fd.asksaveasfilename(parent=top,title="New DT50 Head test file",defaultextension=".vaf",
              filetypes=[("Experimental DT50 Head","*.vaf")],initialfile="DT50 Head - Mixed Test.vaf")
        if path:work(Path(path),False,True)
    def work(dest,verify,write_test=False):
        selected=selection()
        notice.configure(text="Checking the complete image and all 60 slots...",fg=TEAL)
        busy=[save,export,*tools.winfo_children(),*picks]
        for w in busy:w.configure(state="disabled")
        pool=ThreadPoolExecutor(max_workers=1)
        job=pool.submit(verify_offline,base,dest) if verify else pool.submit(preview,base,selected,rows.copy(),image=True)
        pool.shutdown(wait=False)
        def finish():
            if not job.done():
                top.after(60,finish)
                return
            for w in busy:w.configure(state="readonly" if w in picks else "normal")
            try:
                if verify:
                    checked=job.result()
                    notice.configure(text="Saved plan and image match. Hardware untested.",fg=TEAL)
                    msg.showinfo("Offline check passed",dest.name+"\n\nThe saved image matches a fresh build from the library. The plan includes eight voices and both banks of 30.\n\nDo not flash. Physical knob response and output level remain unverified.",parent=top)
                    status_after_check=checked["selected"]==selection()
                    if not status_after_check: notice.configure(text="Saved build matches its project. Current choices differ.",fg=GOLD)
                    return
                doc,raw=job.result()
                if write_test:
                    export_test(dest,doc,raw)
                    notice.configure(text="Test files saved. No device changes.",fg=TEAL)
                    return
                save_offline(dest,doc,raw)
                if reopen(dest,rows)!=selected:raise ValueError("Project verification failed.")
                notice.configure(text="Saved offline with voice list   /   "+dest.name,fg=TEAL)
            except Exception as exc:
                notice.configure(text="Offline check failed." if verify else "Build failed. Check your model selections.",fg=GOLD)
                msg.showerror("Check saved build" if verify else "Build preview",str(exc) or "Image validation failed.",parent=top)
        top.after(60,finish)
    save=pack(btn(foot,"Build preview and save",check,TEAL),side="right")
    export=pack(btn(foot,"Export test VAF...",ask_export,GOLD),side="right",padx=6)
    notice=pack(label(foot,"",13,DIM,wraplength=390),side="left")
    top.load_bank=lambda path:fill(reopen(path,rows))
    fill(initial(rows))
    return top

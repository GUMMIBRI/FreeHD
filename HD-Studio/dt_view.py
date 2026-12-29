"""Read-only DT profile selection for the Free HD editor."""
import json
import os
import struct
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import dt_models
from dt_reader import Bank, checked_read, PRODUCTS
from studio_ui import label,button,BG,INK,PANEL,MINT,SOFT,tree
from bank import APP,write_new

LOCAL=Path(os.environ.get("LOCALAPPDATA",str(Path.home())))/"Free HD"
BANKS=LOCAL.parent/"DT Studio"/"Banks"
ACTIVE=LOCAL/"selected.models.json"

def from_file(path):
    path=Path(path)
    if path.suffix.lower()==".json":
        doc=dt_models.read_list(path)
    else:
        raw=checked_read(path)
        pid=struct.unpack_from(">I",raw,28)[0]-0x150000
        image=Bank(raw,pid)
        pairs=Path(str(path)+dt_models.SUFFIX)
        if pairs.is_file():
            dt_models.load_labels(image,dt_models.read_list(pairs))
        names=BANKS/"custom-names.json"
        if names.is_file() and names.stat().st_size<250000:
            try:
                aliases=json.loads(names.read_text(encoding="utf-8-sig"))
            except (OSError,ValueError):
                aliases={}
            for entry in image.slots:
                row=aliases.get(entry.key) if isinstance(aliases,dict) else None
                if entry.origin=="Unknown" and isinstance(row,list) and len(row)==2:
                    title=row[1]
                    if isinstance(title,str) and title.isprintable() and 0<len(title)<=60 and title.strip():
                        entry.name=title
                        entry.origin="Local alias"
        doc=dt_models.model_list(image)
    if doc["device"]!=PRODUCTS[doc["product"]][0]:
        raise ValueError("DT product and name disagree.")
    return doc

def known():
    profiles={}
    if ACTIVE.exists():
        try:
            doc=from_file(ACTIVE)
            profiles[doc["sha256"]]=doc
        except (OSError,ValueError):
            pass
    for folder in (APP/"Model lists",APP/"DT Studio 0.4.0"/"Model lists",APP.parent/"DT Studio 0.4.0"/"Model lists"):
        for path in sorted(folder.glob("*.models.json")):
            try:
                doc=from_file(path)
                profiles.setdefault(doc["sha256"],doc)
            except (OSError,ValueError):
                pass
    return list(profiles.values())

def title(doc):
    return f'{doc["device"]}   /   {doc["sha256"][:8]}'

def show(live):
    win=tk.Toplevel(live.root,bg=BG,padx=15,pady=14)
    win.title("Free HD   /   DT model lists")
    win.geometry(f"{min(1170,win.winfo_screenwidth()-50)}x{min(760,win.winfo_screenheight()-75)}")
    win.minsize(820,570)
    win.transient(live.root)
    win.grab_set()
    header=tk.Frame(win,bg=BG)
    header.pack(fill="x",pady=(0,12))
    label(header,"DT models",INK,15,True).pack(side="left",padx=(0,14))
    selector=ttk.Combobox(header,state="readonly",width=26)
    selector.pack(side="left")
    docs=known()
    info=label(win,"Select a DT 2.00 VAF or a model list exported by DT Studio.",SOFT,10)
    info.pack(fill="x",pady=(0,10))
    footer=tk.Frame(win,bg=BG)
    footer.pack(side="bottom",fill="x",pady=(12,0))
    detail=label(footer,"A selected profile is a local reference. It does not change the amp or the HD preset.",SOFT,10,wraplength=635,justify="left")
    detail.pack(side="left",fill="x",expand=True)
    tables=[]
    for side in range(2):
        frame=tk.Frame(win,bg=PANEL,padx=5,pady=6)
        frame.pack(side="left",fill="both",expand=True,padx=(0,5) if not side else (5,0))
        view=tree(frame,("Slot","Normal","Low Volume"),(48,220,220))
        tables.append(view)

    def current():
        return docs[selector.current()]

    def render(event=None):
        doc=current()
        keys={x["key"] for mode in dt_models.MODES for x in doc[mode]}
        info.config(text=f'{doc["device"]}     /     30 Normal    +    30 Low Volume     /     {len(keys)} distinct model records     /     File reference')
        for v in tables:
            v.delete(*v.get_children())
        for n,(a,b) in enumerate(zip(doc["normal"],doc["low"])):
            tables[n//15].insert("","end",iid=str(n),values=(f"{n+1:02}",a["name"],b["name"]),tags=("alt",) if n%2 else ())
        detail.config(text="Click a row to see its source. The list cannot verify the installed firmware.")
        choose.config(state="normal")
        save.config(state="normal")

    def inspect(event):
        row=event.widget.selection()
        if not row:
            return
        i=int(row[0])
        a,b=[current()[key][i] for key in dt_models.MODES]
        detail.config(text=f'{i+1:02}     {a["name"]}  ({a["source"]})     /     {b["name"]}  ({b["source"]})')

    def browse():
        path=filedialog.askopenfilename(parent=win,title="Open DT firmware or model list",filetypes=[("DT firmware or list","*.vaf *.offline *.models.json *.json"),("All files","*")])
        if not path:
            return
        try:
            doc=from_file(path)
            docs.insert(0,doc)
            selector.config(values=[title(d) for d in docs])
            selector.current(0)
            render()
        except (ValueError,OSError,struct.error) as exc:
            messagebox.showerror("DT model list",str(exc),parent=win)

    def use():
        try:
            LOCAL.mkdir(parents=True,exist_ok=True)
            tmp=ACTIVE.with_suffix(f".{os.getpid()}.tmp")
            tmp.write_bytes(json.dumps(current(),ensure_ascii=False).encode())
            tmp.replace(ACTIVE)
            live.dt_btn.config(text=current()["device"]+"  30+30")
            live.status.config(text="Selected "+title(current())+" as a local reference. No device change.",fg=MINT)
            win.destroy()
        except OSError as exc:
            messagebox.showerror("Save selection",str(exc),parent=win)

    def export():
        path=filedialog.asksaveasfilename(parent=win,title="Save a new DT list",defaultextension=".json",
                                         initialfile=current()["device"]+dt_models.SUFFIX,confirmoverwrite=False)
        if path:
            try:
                write_new(Path(path),json.dumps(current(),indent=2,ensure_ascii=False).encode())
            except (OSError,ValueError) as exc:
                messagebox.showerror("Export list",str(exc),parent=win)

    for v in tables:
        v.bind("<<TreeviewSelect>>",inspect)
    selector.bind("<<ComboboxSelected>>",render)
    button(header,"Open DT file",browse).pack(side="left",padx=8)
    save=button(header,"Export list",export)
    save.pack(side="right")
    choose=button(footer,"Use this list",use,True)
    choose.pack(side="right")
    button(footer,"Close",win.destroy).pack(side="right",padx=6)
    if docs:
        selector.config(values=[title(d) for d in docs])
        selector.current(0)
        render()
    else:
        choose.config(state="disabled")
        save.config(state="disabled")
    win.tables=tables
    return win

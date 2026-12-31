"""One searchable, local library for HD assignments and future conversion tests."""
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import csv
import io
import re
import json

from amp_store import sha, json_bytes
from bank import Bank, PRE
from firmware import read_image
from local_save import write_files
from model_archive import Archive
from model_tools import dialog, apply
from studio_ui import BG,PANEL,SOFT,INK,AMBER,MINT,FONT,button,label,tree
from amp_browser import identity


@dataclass(frozen=True)
class Item:
    kind:str
    name:str
    source:str
    detail:str
    size:int
    status:str
    token:str
    donor:object=None
    key:str=""

    @property
    def group(self):
        if self.status=="NAM":
            return self.kind,"NAM:"+self.token
        name=self.name.lower()
        if self.kind in ("Amp","Preamp"):
            name=re.sub(r"^(?:19|20)\d{2} +","",name)
            name=name.removesuffix(" (firehawk trial)")
        return self.kind,re.sub(r"[^a-z0-9+]","",name)

    @property
    def mark(self):
        return sha(json_bytes([self.kind,self.name,self.token or self.detail,self.status]))


def inventory(inputs,archive=None):
    """Group visible names, retain alternate payloads and provenance in the detail picker."""
    banks=[b for b in inputs if isinstance(b,Bank)]
    for b in sorted(banks,key=lambda x:not x.is_stock):
        source=b.device+(" stock" if b.is_stock else " custom")
        file=getattr(b,"display_name",b.source.name)
        for k,e in b.entries.items():
            kind="Preamp" if k.endswith(PRE) else "Amp"
            yield Item(kind,e.name.removesuffix(PRE) if k.endswith(PRE) else e.name,
                       source,f"{file} • {b.numbers[k]:02}",e.size,
                       "Reference" if e.shared else "HD",identity(b,k).hex(),None if e.shared else b,k)
        for k,e in b.blocks.items():
            yield Item("Cab" if e.group==3 else "Effect",e.name,source,
                       f"{e.family} • {file} • {e.number}",e.size,"HD" if e.editable else "Reference",
                       sha(b.stream[e.start+4:e.end]),b if e.editable else None,k)
    for item in inputs:
        if isinstance(item,Bank):
            continue
        lib=item.library
        origin=lib.title if lib and item.title!="POD Farm" else item.title
        for name,k in item.choices or [(n,None) for n in item.names]:
            if lib and k in lib.native:
                # Native HD entries require the user's HD source, never infer compatibility by name.
                native=lib.native[k]
                for hd in banks:
                    if hd.is_stock and native in hd.entries:
                        yield Item("Amp",native,origin,"Native match • "+hd.device,hd.entries[native].size,
                                   "HD match",identity(hd,native).hex(),hd,native)
                continue
            if lib and k in lib.entries:
                t=lib.entries[k]
                title=origin
                for kind,suffix in (("Amp",""),("Preamp",PRE)):
                    yield Item(kind,name,title,("Farm controls • " if t.tone else "")+t.name,
                               t.size,"Conversion",sha(t.data+t.route),lib,k+suffix)
            else:
                yield Item("Amp",name,item.title,"Name only",0,"Reference","")
    if archive:
        for doc in archive.read():
            for r in doc["rows"]:
                status="Archived" if r["record"] else "Reference"
                yield Item(r["kind"],r["name"],doc["source"],r["detail"],r["size"],status,r["record"])


def group_rows(entries):
    result=defaultdict(dict)
    for x in entries:
        # Searching a source first retains that source's label and data.
        token=x.token or x.detail
        result[x.group].setdefault((x.source,x.status,token,x.key if not x.token else ""),x)
    return {k:list(v.values()) for k,v in result.items()}


def fits(bank,plan,item):
    if not bank or not item.donor:
        return []
    ref=bank.reference(item.donor,item.key)
    choices=[]
    blocks=item.kind in ("Cab","Effect")
    for slot,dst in (bank.blocks if blocks else bank.targets).items():
        if blocks:
            if (dst.group==3)!=(item.kind=="Cab"):
                continue
        elif slot.endswith(PRE)!=(item.kind=="Preamp"):
            continue
        if plan.get(slot,slot)==ref:
            continue
        if isinstance(item.donor,Bank) and slot not in plan:
            source=item.donor.blocks[item.key] if blocks else item.donor.entries[item.key]
            if (source.name==dst.name and
                item.donor.stream[source.start+4:source.end]==bank.stream[dst.start+4:dst.end]):
                continue
        if bank.issue(slot,ref,plan):
            continue
        number=dst.number if blocks else f"{bank.numbers[slot]:02}"
        choices.append((slot,ref,f"{number}   {bank.label(plan.get(slot,slot))}"))
    return choices


def table_bytes(entries,marks):
    out=io.StringIO(newline="")
    writer=csv.writer(out)
    writer.writerow(("Type","Name","Source","Details","Source bytes","Support","Listening","Record ID"))
    for variants in group_rows(entries).values():
        for x in variants:
            row=(x.kind,x.name,x.source,x.detail,x.size or "",x.status,marks.get(x.mark,""),x.token)
            writer.writerow(["'"+s if isinstance(s,str) and s.lstrip().startswith(("=","+","-","@")) else s for s in row])
    return out.getvalue().encode("utf-8-sig")



# Keep the detailed per-source inventory for exports, filtering and assignments.
# Only the display groups records by payload. Equal sizes do not establish equality.
USE = {"HD":"Native HD","HD match":"HD match","Conversion":"Experimental","NAM":"NAM A2 Lite",
       "Archived":"Saved data","Reference":"Catalog only"}
COLUMNS = ("Name","Type","Size","Devices","Availability","Result")


def availability(item):
    # Preserve the raw status in the CSV, listening keys and compatibility checks.
    if item.status=="Reference" and item.token:
        return "Read only"
    return USE[item.status]


def row_tags(index,item):
    tags=("alt",) if index%2 else ()
    return tags+("unavailable",) if item.status=="Reference" else tags


def family(source):
    source = re.sub(r" (?:stock|custom|\d+\.\d+)$", "", source)
    return re.sub(r"^(DT25|DT50) (?:Head|1×12|2×12)$", r"\1", source)


def prefer(x):
    return (x.donor is None, not bool(x.token), x.source.endswith("custom"),
            x.status!="HD", x.status=="Reference", x.source=="POD Farm",
            x.source.startswith("Vetta"), x.source, x.detail, x.key)


def copies(items):
    """One selectable copy per verified identity, retaining every matching source."""
    groups = {}
    for x in sorted(items,key=prefer):
        if x.token:
            groups.setdefault((x.group,x.token,x.size),[]).append(x)
    return list(groups.values())


def devices(items,limit=None):
    data = [x for x in items if x.token]
    names = sorted({family(x.source) for x in data or items},key=str.casefold)
    if limit and len(names)>limit:
        return ", ".join(names[:limit])+f"  +{len(names)-limit}"
    return ", ".join(names)


def size_range(items):
    sizes = [x.size for x in items if x.token and x.size]
    return (min(sizes),max(sizes)) if sizes else (0,0)


def size_label(bounds):
    lo,hi = bounds
    if not lo:
        return "—"
    return (f"{lo:,}" if lo==hi else f"{lo:,}–{hi:,}")+" B"


def result_label(items,marks):
    values={marks[x.mark] for x in items if x.mark in marks and marks[x.mark]!="Untested"}
    return next(iter(values)) if len(values)==1 else "Mixed" if values else "—"


def variation(x):
    # Describe source differences without exposing offsets, digests or device IDs.
    for tag,description in (("Studio57OffAxis","Studio · 57 off axis"),
                            ("Studio57OnAxis","Studio · 57 on axis"),
                            ("Studio421","Studio · 421"),("StudioU67","Studio · U67"),
                            ("Live2x12","Live · 2×12"),("Live4x12","Live · 4×12")):
        if x.kind=="Cab" and x.detail.endswith(tag):
            return description
    if x.source in ("POD Farm","GearBox"):
        return x.detail.split(" • ")[0].replace("BassPack","Bass pack").replace("HiGainPack","High gain pack")
    if x.source.endswith(" custom"):
        return "Custom HD"
    if x.source.endswith(" stock"):
        return "Stock HD"
    if x.detail.startswith("Farm controls"):
        return "POD Farm controls"
    if x.source.startswith(("DT25 ","DT50 ")):
        return x.detail.split(" • ")[0]
    return x.kind


def summary(items,marks):
    first=items[0]
    size=size_range(items)
    values=(first.name,first.kind,size_label(size),devices(items,2),
            availability(first),result_label(items,marks))
    return values,(first.name.casefold(),first.kind.casefold(),size,devices(items).casefold(),
                   values[4].casefold(),values[5].casefold())


class ColumnSort:
    """Sort rendered records without breaking the underlying item/slot mapping."""
    def __init__(self,view,columns):
        self.view,self.columns=view,columns
        view.tag_configure("unavailable",foreground="#9da3aa")
        self.column=None
        self.descending=False
        self.keys={}
        for i,col in enumerate(columns):
            view.heading(col,command=lambda j=i:self.click(j))
        view.bind("<Motion>",self.hover,add="+")
        view.bind("<Leave>",lambda e:view.configure(cursor=""),add="+")

    def hover(self,event):
        region=self.view.identify_region(event.x,event.y)
        self.view.configure(cursor="hand2" if region=="heading" else "sb_h_double_arrow" if region=="separator" else "")

    def click(self,i):
        self.descending=self.column==i and not self.descending
        self.column=i
        self.arrange()

    def arrange(self):
        if self.column is None:
            return
        i=self.column
        for index,col in enumerate(self.columns):
            arrow=("  ▼" if self.descending else "  ▲") if index==i else ""
            self.view.heading(col,text=col+arrow)
        missing,known=[],[]
        for iid,keys in self.keys.items():
            (missing if keys[i] in ((0,0),"—","") else known).append(iid)
        known.sort(key=lambda iid:self.keys[iid][i],reverse=self.descending)
        for j,iid in enumerate(known+missing):
            self.view.move(iid,"",j)
            keep=tuple(tag for tag in self.view.item(iid,"tags") if tag!="alt")
            self.view.item(iid,tags=keep+(("alt",) if j%2 else ()))
        self.view.yview_moveto(0)


class Shelf:
    def __init__(self,editor):
        self.e=editor
        self.archive=Archive(editor.store.root) if editor.store else None
        self.marks={}
        if self.archive:
            self.path=self.archive.root/"Listening.json"
            if self.path.is_file():
                self.marks=json.loads(read_image(self.path))
        self.win=w=dialog(editor,"Tone Library",1120)
        w.minsize(900,520)
        title=tk.Frame(w,bg=BG)
        title.pack(fill="x",pady=(6,9))
        self.kind="All"
        self.choice={}
        self.tabs={}
        kinds=["All","Amp","Preamp","Effect","Cab"]
        if hasattr(editor,"hub"):kinds.append("NAM")
        for kind in kinds:
            b=button(title,kind+("s" if kind not in ("All","NAM") else ""),lambda k=kind:self.choose(k))
            b.pack(side="left",padx=(0,5))
            self.tabs[kind]=b
        button(title,"Export CSV",self.save).pack(side="right")
        button(title,"+ Add files",self.add).pack(side="right",padx=6)
        if hasattr(editor,"hub"):
            button(title,"+ NAM",lambda:editor.hub.edit_nam(w)).pack(side="right")
            def lab():
                import nam_lab
                w.destroy()
                nam_lab.show(editor)
            self.lab_button=button(title,"NAM Lab",lab)
        if self.archive:
            button(title,"Scan installed",self.scan).pack(side="right")
        bar=tk.Frame(w,bg=BG)
        bar.pack(fill="x",pady=(0,10))
        label(bar,"Find",SOFT).pack(side="left")
        self.query=tk.StringVar()
        text=tk.Entry(bar,textvariable=self.query,bg=PANEL,fg=INK,insertbackground=INK,
                      relief="flat",font=(FONT,12),width=14)
        text.pack(side="left",fill="x",expand=True,padx=6,ipady=6)
        self.source=self.combo(bar,20,["All sources"])
        filters=["All formats","HD & conversions","Experimental","Saved data","Read only","Catalog only"]
        if self.e.bank:
            filters.append("Fits target")
        self.status=self.combo(bar,16,filters,self.format_changed)
        self.favorite=self.combo(bar,14,["Any result","Untested","Liked","Played","Silent","Cut out"])
        if self.e.bank:
            target=getattr(self.e.bank,"display_name",self.e.bank.source.name)
            label(w,"CFW draft   /   "+target,INK,10,True).pack(fill="x")
        else:
            targetbar=tk.Frame(w,bg=BG)
            targetbar.pack(fill="x")
            button(targetbar,"Open target firmware…",self.open_target).pack(side="left",padx=(0,8))
            label(targetbar,"Browse only   /   Open a CFW Builder target to assign models.",INK,10,True).pack(side="left")
        summary_bar=tk.Frame(w,bg=BG)
        summary_bar.pack(fill="x",pady=(0,4))
        self.hide_unsupported=tk.BooleanVar(w,value=getattr(editor,"hide_unsupported",False))
        self.hide_toggle=tk.Checkbutton(summary_bar,text="Hide unsupported",variable=self.hide_unsupported,
                      command=self.toggle_support,bg=BG,fg=INK,selectcolor=PANEL,
                      activebackground=BG,activeforeground=MINT,font=(FONT,10,"bold"),
                      cursor="hand2",highlightthickness=1,highlightbackground=BG,highlightcolor=MINT)
        self.hide_toggle.pack(side="right")
        self.count=label(summary_bar,"",SOFT,10)
        self.count.pack(side="left",fill="x",expand=True)
        bot=tk.Frame(w,bg=PANEL,padx=10,pady=9)
        bot.pack(side="bottom",fill="x",pady=(6,0))
        line=tk.Frame(bot,bg=PANEL)
        line.pack(fill="x")
        self.details=button(line,"Details",self.compare)
        self.details.pack(side="left",padx=(0,10))
        self.caption=label(line,"",INK,10,True,width=1,justify="left",wraplength=525)
        self.caption.pack(side="left",fill="x",expand=True)
        label(line,"Result",INK,10,True).pack(side="left")
        self.result=self.combo(line,12,["Untested","Liked","Played","Silent","Cut out"],self.listen)
        if not self.archive:
            self.result.configure(state="disabled")
        foot=tk.Frame(bot,bg=PANEL)
        foot.pack(fill="x",pady=(7,0))
        self.use=button(foot,"Replace in draft",self.assign,True)
        self.use.pack(side="right")
        self.slots=ttk.Combobox(foot,state="readonly",width=25,font=(FONT,10))
        self.slots.pack(side="right",padx=6)
        self.slots.bind("<<ComboboxSelected>>",lambda _:self.use.configure(state="normal"))
        self.hint=label(foot,"",SOFT,10,wraplength=378,justify="left")
        self.hint.pack(side="left")
        self.table=tree(w,COLUMNS,(211,81,133,220,124,90))
        self.sort=ColumnSort(self.table,COLUMNS)
        self.table.bind("<Double-1>",lambda e:self.compare() if self.table.identify_region(e.x,e.y)=="cell" else None)
        self.table.bind("<Return>",self.compare)
        self.table.bind("<<TreeviewSelect>>",self.select)
        self.query.trace_add("write",self.refresh)
        self.reload()
        text.focus_set()

    def combo(self,frame,width,values,callback=None):
        cb=ttk.Combobox(frame,state="readonly",width=width,values=values,font=(FONT,10))
        cb.pack(side="left",padx=4)
        if values:
            cb.current(0)
        cb.bind("<<ComboboxSelected>>",callback or self.refresh)
        return cb

    def reload(self):
        items=list(self.e.inputs.values())
        if self.e.bank:
            items.insert(0,self.e.bank)
        self.fit_cache={}
        self.entries=list(inventory(items,self.archive))
        if hasattr(self.e,"hub"):self.entries.extend(self.e.hub.extra_records())
        if not hasattr(self.e,"hide_unsupported"):
            self.hide_unsupported.set(not hasattr(self.e,"hub") and any(x.donor is not None for x in self.entries))
        self.records=group_rows(self.entries)
        self.source["values"]=["All sources"]+sorted({x.source for x in self.entries})
        self.source.current(0)
        self.choose(self.kind)

    def choose(self,kind):
        self.kind=kind
        if hasattr(self,"lab_button"):
            if kind=="NAM":self.lab_button.pack(side="right",padx=5)
            else:self.lab_button.pack_forget()
        if kind=="NAM":
            self.source.current(0)
            self.status.current(0)
            self.favorite.current(0)
            if self.query.get():self.query.set("")
        for key,b in self.tabs.items():
            b.config(bg=MINT if kind==key else BG)
        self.refresh()

    def fits_target(self,item):
        if not item.donor or not self.e.bank:
            return False
        ref=self.e.bank.reference(item.donor,item.key)
        if ref not in self.fit_cache:
            self.fit_cache[ref]=bool(fits(self.e.bank,self.e.plan,item))
        return self.fit_cache[ref]

    def toggle_support(self):
        self.e.hide_unsupported=self.hide_unsupported.get()
        if self.status.get() in ("HD & conversions","Saved data","Catalog only","Read only"):
            self.status.current(0)
        self.refresh()

    def format_changed(self,event=None):
        if self.status.get() in ("Saved data","Catalog only","Read only"):
            self.hide_unsupported.set(False)
            self.e.hide_unsupported=False
        self.refresh()

    def refresh(self,*args):
        q=self.query.get().strip().casefold()
        supported_only=self.hide_unsupported.get()
        def visible(x):
            return ((not supported_only or x.donor is not None or x.status=="NAM") and
                    (self.kind=="All" or self.kind==x.kind or (self.kind=="NAM" and x.status=="NAM")) and
                    (self.source.current()==0 or x.source==self.source.get()) and
                    (self.status.current()==0 or (self.status.current()==1 and x.donor) or availability(x)==self.status.get() or
                     (self.status.get()=="Fits target" and self.fits_target(x))) and
                    (self.favorite.current()==0 or self.marks.get(x.mark,"Untested")==self.favorite.get()) and
                    q in f"{x.kind} {x.name} {x.source} {x.detail}".casefold())
        self.filtered=[x for variants in self.records.values() for x in variants if visible(x)]
        self.rows=sorted(group_rows(self.filtered).values(),key=lambda v:(
            bool(q and all(x.name.casefold()!=q for x in v)), v[0].name.casefold()))
        self.table.delete(*self.table.get_children())
        self.sort.keys.clear()
        for i,v in enumerate(self.rows):
            v.sort(key=prefer)
            values,keys=summary(v,self.marks)
            self.sort.keys[str(i)]=keys
            self.table.insert("","end",iid=str(i),values=values,tags=row_tags(i,v[0]))
        self.sort.arrange()
        ready=sum(bool(v[0].donor) for v in self.rows)
        self.count.config(text=f"{len(self.rows):,} models    ·    {ready:,} with HD data or conversions    ·    Click any heading to sort")
        if self.kind=="NAM":
            self.count.config(text=f"{len(self.rows)} saved versions    ·    DT50 Head and PC    ·    Add files accepts .nam and .fhmodel")
        elif supported_only:
            self.count.config(text=(f"{len(self.rows):,} models   /   HD or NAM    /    Click a heading to sort" if self.rows else "No matches. Clear Hide unsupported to search the archive too."))
        if self.rows:
            top=self.table.get_children()[0]
            self.table.selection_set(top)
            self.table.focus(top)
            self.table.yview_moveto(0)
        self.select()

    def select(self,event=None):
        sel=self.table.selection()
        self.current=self.rows[int(sel[0])] if sel else []
        self.groups=copies(self.current)
        self.details.configure(state="normal" if self.current else "disabled")
        self.version()

    def version(self,event=None):
        self.use.configure(state="disabled",text="Replace in draft")
        self.slots.configure(state="disabled")
        self.slots.set("")
        self.slots["values"]=[]
        self.result.set("")
        self.item=None
        self.options=[]
        self.caption.config(text="")
        if not self.current:
            self.hint.config(text="Use + Add files to import captures, or + NAM to adjust levels." if self.kind=="NAM" else "No matching models. Try a different filter.")
            self.result.configure(state="disabled")
            return
        group=self.current[0].group
        choice=self.choice.get(group)
        self.selected=next((v for v in self.groups if v[0].token==choice),None)
        if self.selected is None:
            self.selected=self.groups[0] if self.groups else self.current
        x=self.item=self.selected[0]
        self.result.configure(state="readonly" if self.archive and x.status!="Reference" else "disabled")
        state=result_label(self.selected,self.marks)
        self.result.set("Untested" if state=="—" else state)
        parts=[x.name]
        if x.token:
            parts += [size_label(size_range(self.selected)),devices(self.selected,2)]
            if len(self.groups)>1:
                parts.append(f"Copy {self.groups.index(self.selected)+1} of {len(self.groups)}")
        else:
            parts += [devices(self.current,2)]
        self.caption.config(text="   ·   ".join(parts),fg=SOFT if x.status=="Reference" else INK)
        self.options=fits(self.e.bank,self.e.plan,x)
        self.slots["values"]=[title for _,_,title in self.options]
        if x.status=="NAM":
            msg=x.detail+"   /   DT50 Heavy 30 or NAM Slot on PC. HD firmware export unavailable."
            self.use.configure(state="normal",text="Edit NAM")
        elif x.source.startswith(("DT25","DT50")):
            msg="DT library model. Choose the matching bank in CFW Builder → DT to edit its slots."
        elif x.status=="Reference":
            msg=("Read only. This HD block cannot be assigned on its own." if x.token else
                 "Catalog only. These sources list a name without model data.")
        elif not x.donor:
            msg="Source data saved. HD conversion unavailable."
        elif not self.e.bank:
            msg="Open a target firmware to check slots."
        elif not self.options:
            msg="No compatible replacement slots in this target."
        else:
            msg=f"{len(self.options)} possible slots. Choose one to change the draft."
            self.slots.configure(state="readonly")
            self.slots.set("Choose a slot…")
        self.hint.config(text=msg,fg=MINT if self.options else SOFT)

    def compare(self,event=None):
        if not self.current:
            return
        win=tk.Toplevel(self.win,bg=BG,padx=16,pady=14)
        win.transient(self.win)
        win.title("Tone Workshop   /   Model details")
        win.geometry(f"{min(900,self.win.winfo_screenwidth()-50)}x{min(510,self.win.winfo_screenheight()-75)}")
        win.minsize(740,380)
        def close(*args):
            win.destroy()
            self.win.grab_set()
            self.table.focus_set()
        win.protocol("WM_DELETE_WINDOW",close)
        win.bind("<Escape>",close)
        label(win,self.item.name,INK,16,True).pack(fill="x")
        catalog=sorted({family(x.source) for x in self.current if not x.token})
        n=len(self.groups)
        text=(f"{n} distinct {'copy' if n==1 else 'copies'}    ·    Identical data is grouped across sources."
              if n else "This model is listed by name. No model data is available here.")
        label(win,text,SOFT,10).pack(fill="x",pady=(2,6))
        if catalog:
            label(win,"Catalog only    ·    "+", ".join(catalog),SOFT,10,wraplength=690,justify="left").pack(fill="x",pady=(0,6))
        bar=tk.Frame(win,bg=BG)
        bar.pack(side="bottom",fill="x",pady=(10,0))
        button(bar,"Close",close).pack(side="right")
        win.grab_set()
        if not n:
            return win
        columns=("Copy","Size","Devices","Source detail","Availability","Result")
        grid=tree(win,columns,(62,91,172,152,116,86))
        sorter=ColumnSort(grid,columns)
        self.detail_table=grid
        info=label(bar,"",SOFT,10,wraplength=430,justify="left")
        info.pack(side="left",fill="x",expand=True)
        for i,items in enumerate(self.groups):
            x=items[0]
            bounds=size_range(items)
            values=(i+1,size_label(bounds),devices(items,2),variation(x),availability(x),result_label(items,self.marks))
            sorter.keys[str(i)]=(i+1,bounds,devices(items).casefold(),*(v.casefold() for v in values[3:]))
            grid.insert("","end",iid=str(i),values=values,tags=row_tags(i,x))
        def preview(*args):
            if grid.selection():
                rows=self.groups[int(grid.selection()[0])]
                info.config(text="   ·   ".join(sorted({x.source for x in rows})))
        def pick(*args):
            if grid.selection():
                chosen=self.groups[int(grid.selection()[0])][0]
                self.choice[chosen.group]=chosen.token
                close()
                self.version()
        button(bar,"Select copy",pick,True).pack(side="right",padx=6)
        grid.bind("<<TreeviewSelect>>",preview)
        grid.bind("<Double-1>",lambda e:pick() if grid.identify_region(e.x,e.y)=="cell" else None)
        grid.bind("<Return>",pick)
        index=str(self.groups.index(self.selected))
        grid.selection_set(index)
        grid.focus(index)
        grid.see(index)
        grid.focus_set()
        preview()
        return win

    def assign(self):
        if self.item and self.item.status=="NAM":
            return self.e.hub.edit_nam(self.win,self.item.key)
        j=self.slots.current()
        if not self.item or j<0 or j>=len(self.options):
            return
        slot,ref,_=self.options[j]
        try:
            name=self.item.name
            apply(self.e,{slot:ref})
            self.fit_cache.clear()
            if self.status.get()=="Fits target":
                self.refresh()
            else:
                self.version()
            self.hint.config(text=f"Draft updated with {name}. Undo in CFW Builder.",fg=MINT)
        except ValueError as exc:
            self.hint.config(text=str(exc),fg=AMBER)

    def listen(self,event=None):
        if not self.item or not self.archive or self.item.status=="Reference":
            return
        result=self.result.get()
        self.archive.root.mkdir(exist_ok=True,parents=True)
        edits=self.marks.copy()
        for item in self.selected:
            edits[item.mark]=result
        try:
            write_files({self.path:json_bytes(edits)},approve=lambda _:True)
        except OSError as exc:
            messagebox.showerror("Save result",str(exc),parent=self.win)
            return
        self.marks=edits
        if self.favorite.current()>0:
            self.refresh()
        else:
            iid=self.table.selection()[0]
            values,self.sort.keys[iid]=summary(self.current,self.marks)
            self.table.item(iid,values=values)
            if self.sort.column==COLUMNS.index("Result"):
                self.sort.arrange()
                self.table.see(iid)

    def save(self):
        dest=filedialog.asksaveasfilename(parent=self.win,defaultextension=".csv",initialfile="Free HD models.csv",
                                         filetypes=[("Model list","*.csv")])
        if dest:
            try:
                write_files({Path(dest):table_bytes(self.filtered,self.marks)},approve=self.e.confirm_save)
            except (ValueError,OSError) as exc:
                messagebox.showerror("Export list",str(exc),parent=self.win)

    def scan(self):
        try:
            self.win.config(cursor="watch")
            self.win.update_idletasks()
            self.archive.installed()
            from catalogs import auto_farm
            if auto_farm() and not any(getattr(x,"title",None)=="POD Farm" for x in self.e.inputs.values()):
                self.e.add_farm()
            for obj in self.e.inputs.values():
                if not isinstance(obj,Bank) and obj.title!="POD Farm" and obj.library:
                    self.archive.companion(obj.library)
            self.reload()
        except (OSError,ValueError,KeyError) as exc:
            messagebox.showerror("Scan installed",str(exc),parent=self.win)
        finally:
            self.win.config(cursor="")

    def open_target(self):
        name=filedialog.askopenfilename(parent=self.win,title="Choose a CFW Builder target",
                                       filetypes=[("POD HD firmware","*.phf *.offline *.free")])
        if name:
            self.win.destroy()
            self.e.open_firmware(name)
            self.e.show_library()

    def add(self):
        paths=filedialog.askopenfilenames(parent=self.win,title="Add to Tone Library",
              filetypes=[("Models, firmware and installers","*.nam *.fhmodel *.phf *.offline *.tmf *.syx *.vaf *.xtf *.exe *.zip *.7z *.msi *.imb"),
                         ("NAM captures and Free HD models","*.nam *.fhmodel"),("All files","*")])
        if paths:
            keys=self.e.add_firmware(paths)
            self.reload()
            if keys and "NAM" in self.tabs:
                self.choose("NAM")
                for i,items in enumerate(self.rows):
                    if items[0].key in keys:
                        self.table.selection_set(str(i))
                        self.table.see(str(i))
                        self.select()
                        break

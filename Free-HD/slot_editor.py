"""Windows desktop editor for offline POD HD amp assignments."""
from pathlib import Path
import json, os, hashlib
import pre_space
from amp_store import Store
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from bank import Bank, NAMES, PACK_FAMILY, PRE, SOURCES, discover, write_new
from catalogs import Catalog, auto_farm, farm_catalog, tmf_catalog, paired
from firehawk_hd import Library
from tmf_names import NATIVE, VERSIONS
from firmware import inspect_file
from model_map import models, read_tones, preset_rows
from stock import MODELS

from studio_ui import BG, PANEL, EDGE, INK, SOFT, AMBER, MINT, DARK, FONT, label, button, tree, setup, welcome


class Editor:
    def __init__(self, root, tools=None, folders=None, library_dir=None, *, choose_target=False):
        self.root, self.tools, self.folders = root, tools, folders
        self.paths = discover(folders)
        self.plans = {model: {} for model in MODELS}
        self.saved = {model: {} for model in MODELS}
        self.history = {model: [] for model in MODELS}
        self.banks = {}
        self.inputs = {}
        self.store = Store(library_dir) if library_dir else None
        self.view_mode = "All"
        self.extra_refs = {}
        self.archived = set()
        if self.store:
            for obj in self.store.reopen():
                if isinstance(obj,Bank):
                    self.paths.setdefault(obj.device,obj.source)
                    self.archived.add(obj.digest)
                    self.inputs[obj.digest]=obj
                else:
                    self.inputs[obj.path]=obj
        self.source = None
        self.source_choices = []
        self.trial_keys = {}
        self.bank = None
        self.map_window = None
        self.device = next((m for m in ("HD Pro X", "HD500X") if m in self.paths), "HD Pro X")
        self.suffix = ""
        self.slot = NAMES[5]
        self.drag = None
        self.query = tk.StringVar()
        self.fit = tk.BooleanVar(value=False)
        self.changed = tk.BooleanVar()
        setup(self)
        root.bind("<Control-z>", lambda e: self.undo())
        root.bind("<Control-s>", lambda e: self.save() if self.bank else None)
        root.bind("<Control-o>", lambda e: self.open_firmware())
        root.bind("<Control-e>", lambda e:self.export() if self.bank else None)
        root.bind("<Control-f>", lambda e: self.search.focus_set() if self.bank else None)
        self.start_page = None
        if choose_target:
            welcome(self)
        else:
            self.select(self.device)
            self.slots.yview_moveto(0)
            self.donors.yview_moveto(0)

        if self.store and self.store.warnings:
            self.inspect(self.store.warnings,"Some library files could not be loaded")

    def cache(self,item):
        if not self.store:
            return item
        try:
            saved=self.store.snapshot(item)
            if isinstance(saved,Bank):
                self.archived.add(saved.digest)
            return saved
        except (ValueError,OSError) as exc:
            self.root.after_idle(lambda msg=str(exc):self.notify("Library copy failed. "+msg,AMBER))
            return item

    def folder(self):
        try:
            self.store.root.mkdir(parents=True,exist_ok=True)
            os.startfile(self.store.root)
        except OSError as exc:
            messagebox.showerror("Library folder",str(exc),parent=self.root)

    @staticmethod
    def check(parent, title, value, fn):
        widget = tk.Checkbutton(parent, text=title, variable=value, command=fn, bg=PANEL, fg=SOFT,
                       selectcolor=BG, activebackground=PANEL, activeforeground=INK,
                       cursor="hand2", font=(FONT, 10))
        widget.pack(side="right")
        return widget

    @property
    def plan(self):
        return self.plans[self.device]

    def notify(self, text, color=SOFT):
        self.status.config(text=text, fg=color)

    def columns(self):
        show = self.technical.get()
        self.slots.configure(displaycolumns="#all" if show else ("Slot","Amp"))
        self.donors.configure(displaycolumns="#all" if show else ("Amp name","Fit"))
        if self.bank:
            self.library()

    def menu(self):
        menu = tk.Menu(self.root, tearoff=False, font=(FONT,10))
        if self.store:
            menu.add_command(label="Open library folder",command=self.folder)
        menu.add_command(label="Open target firmware…",command=self.open_firmware, accelerator="Ctrl+O")
        menu.add_command(label="Open project…",command=self.load)
        menu.add_command(label="Save project…",command=self.save, accelerator="Ctrl+S")
        menu.add_separator()
        menu.add_checkbutton(label="Show size and DSP details",variable=self.technical,command=self.columns)
        menu.add_command(label="File details…",command=self.files)
        menu.add_command(label="Choose POD Farm folder…",command=lambda:self.add_farm(True))
        if self.tools:
            menu.add_command(label="Stock tools…",command=self.open_tools)
        try:
            menu.tk_popup(self.more.winfo_rootx(),self.more.winfo_rooty()+self.more.winfo_height())
        finally:
            menu.grab_release()
            menu.destroy()

    def file_label(self,path):
        return next((b.display_name for b in self.inputs.values()
                     if isinstance(b,Bank) and b.source == path and hasattr(b,"display_name")),path.name)

    def select(self, model):
        bank = self.banks.get(model)
        if not bank and model in self.paths:
            try:
                saved = next((b for b in self.inputs.values() if isinstance(b,Bank) and b.source==self.paths[model]),None)
                bank = self.banks[model] = saved or Bank(model,self.paths[model])
            except (ValueError, OSError) as exc:
                return messagebox.showerror("Open target firmware", str(exc), parent=self.root)
        if self.start_page is not None:
            if not bank:
                return
            self.start_page.destroy()
            self.start_page = None
        self.workspace.pack(fill="both",expand=True)
        self.drag = None
        self.slots.selection_remove(*self.slots.selection())
        self.donors.selection_remove(*self.donors.selection())
        self.device = model
        self.bank = bank
        self.changed.set(False)
        for name,btn in self.devices.items():
            btn.config(state="normal" if name in self.paths or name in self.banks else "disabled")
        if self.bank:
            if self.store and self.bank.digest not in self.archived:
                self.inputs[self.bank.digest]=self.cache(self.bank)
            for item in self.inputs.values():
                if isinstance(item, Bank):
                    self.bank.add_source(item)
                elif item.library:
                    self.bank.add_source(item.library)
            kind = "Stock" if self.bank.is_stock else "Custom"
            filename = getattr(bank,"display_name",bank.source.name)
            device = f"{model} ({MODELS[model][0]})"
            self.root.title(f"Free HD   •   {device}   •   {filename}")
            self.info.config(text=f"Editing   {device}    ·    {kind}    ·    {filename}", fg=INK)
            self.location.config(text=f"File details    ·    {bank.source.absolute()}")
        else:
            self.root.title("Free HD   •   Choose target firmware")
            self.info.config(text="Open target firmware to begin.", fg=AMBER)
            self.location.config(text="")
        self.list_sources(self.bank)
        self.mode("All")

    def list_sources(self, selected):
        self.source_choices = [self.bank]
        labels = [f"Target   ·   {getattr(self.bank,'display_name',self.bank.source.name)}" if self.bank else "Open target firmware first"]
        for source in self.inputs.values():
            if isinstance(source, Bank):
                if self.bank and source.digest == self.bank.digest:
                    continue
                title = f"{source.device}   •   {getattr(source,'display_name',source.source.name)}   •   {source.digest[:7]}"
            else:
                count = sum(bool(key) and key not in NATIVE for _,key in source.choices)
                title = (f"{source.title}   •   {count} trials   •   {len(source.names)} names" if count
                         else f"{source.title}   •   {len(source.names)} names   •   Catalog only")
            if isinstance(source,Catalog) and source.library and source.title!="POD Farm":
                title=f"{source.title}   /   {count} imports"
                if source.library.native:
                    title+=f" + {len(source.library.native)} HD matches"
            self.source_choices.append(source)
            labels.append(title)
        self.source_picker["values"] = labels
        index = next((i for i, s in enumerate(self.source_choices) if s is selected), 0)
        self.source_picker.current(index)
        self.source = self.source_choices[index]
        self.source_picker.configure(state="readonly" if self.bank else "disabled")

    def pick_source(self, event=None):
        self.drag = None
        self.source = self.source_choices[self.source_picker.current()]
        self.donors.selection_remove(*self.donors.selection())
        self.query.set("")
        self.library()
        if isinstance(self.source,Catalog) and self.source.library:
            self.notify(f"{self.source.library.title}   /   Pro X Full slots only. HD match uses POD firmware. Offline trials only. Do not flash.", AMBER)
        elif isinstance(self.source, Catalog):
            self.notify(f"{self.source.title}   •   {len(self.source.names)} amp names. Catalog only.", AMBER)
        elif self.source:
            self.notify("Drag an amp onto a slot or open Effects & cabs.", MINT)

    def tmf_sources(self):
        found=discover(self.folders)
        paths={}
        for version in VERSIONS:
            cached=next((c.path for c in self.inputs.values() if isinstance(c,Catalog)
                         and c.title!="POD Farm" and c.library and c.library.title==version
                         and c.path.is_file()),None)
            if cached or found.get(version):
                paths[version]=cached or found[version]
        return paths

    def tmf_menu(self):
        if getattr(self,"tmf_popup",None):
            self.tmf_popup.destroy()
        menu=self.tmf_popup=tk.Menu(self.root,tearoff=False,font=(FONT,10),bg=PANEL,fg=INK,
                                     activebackground=MINT,activeforeground=BG)
        paths=self.tmf_sources()
        for version,path in paths.items():
            menu.add_command(label=version,command=lambda p=path:self.add_firmware([p]))
        if paths:
            menu.add_separator()
        def browse():
            files=filedialog.askopenfilenames(parent=self.root,title="Firehawk 1.30 or AMPLIFi TT 2.61",
                    initialdir=str(Path.home()/"Downloads"),filetypes=[("Line 6 firmware","*.tmf"),("All files","*")])
            if files:
                self.add_firmware(files)
        if not paths:
            return browse()
        menu.add_command(label="Browse for TMF files...",command=browse)
        try:
            menu.tk_popup(self.tmf_btn.winfo_rootx(),self.tmf_btn.winfo_rooty()+self.tmf_btn.winfo_height())
        finally:
            menu.grab_release()

    def add_firmware(self,paths=None):
        paths = paths or filedialog.askopenfilenames(parent=self.root, title="Choose one or more files to import amps from",
                    filetypes=[("Firmware", "*.phf *.offline *.free *.tmf"), ("All files", "*")])
        failures = []
        selected = None
        for name in paths:
            path = Path(name)
            try:
                try:
                    item = Bank(None,path)
                except ValueError:
                    item = tmf_catalog(path)
                item=self.cache(item)
                if isinstance(item,Bank):
                    self.inputs[item.digest] = item
                    for bank in self.banks.values():
                        bank.add_source(item)
                else:
                    self.inputs[item.path] = item
                    if item.library:
                        for bank in self.banks.values():
                            bank.add_source(item.library)
                        for path,old in list(self.inputs.items()):
                            if isinstance(old,Catalog) and old.title=="POD Farm":
                                self.inputs[path] = paired(old,item.library)
                selected = item
            except (ValueError, OSError) as exc:
                failures.append(f"{path.name} — {exc}")
        if selected and not self.bank:
            self.notify("Imported. Open your target firmware to choose a slot.",MINT)
        elif selected:
            self.list_sources(selected)
            self.pick_source()
        if failures:
            self.inspect(failures, "Could not read these sources")

    def add_farm(self,browse=False):
        item = None if browse else auto_farm()
        if not item:
            folder = filedialog.askdirectory(parent=self.root,title="Choose POD Farm or its resource folder",
                                             initialdir="C:/",mustexist=True)
            if not folder:
                return
            try:
                item = farm_catalog(Path(folder))
            except (ValueError,OSError) as exc:
                return messagebox.showerror("POD Farm folder",str(exc),parent=self.root)
        companion = next((v.library for v in reversed(list(self.inputs.values()))
                          if isinstance(v,Catalog) and v.library and v.title.startswith(("Firehawk","AMPLIFi"))),None)
        if companion is None:
            for title,path in self.paths.items():
                if title in VERSIONS:
                    try:
                        companion = Library(path)
                        break
                    except (OSError,ValueError):
                        continue
        if companion:
            item = paired(item,companion)
        item = self.cache(item)
        if item.library:
            for bank in self.banks.values():
                bank.add_source(item.library)
            if self.store:
                saved=self.store.library.get(item.library.digest)
                if saved:
                    self.inputs[saved.path]=saved
        self.inputs[item.path]=item
        if not self.bank:
            return self.notify("POD Farm loaded. Open your target firmware to start.",MINT)
        self.list_sources(item)
        self.pick_source()
        if not companion:
            self.notify("POD Farm found. Add Firehawk 1.30 or AMPLIFi TT 2.61 for matching trials.",AMBER)

    def mode(self, suffix):
        self.slots.selection_remove(*self.slots.selection())
        self.view_mode = suffix
        if suffix!="All":
            self.suffix = "" if suffix=="Both" else suffix
        self.query.set("")
        self.refresh()

    def show_blocks(self,key=None):
        from model_tools import Blocks
        if self.bank and self.bank.blocks:
            return Blocks(self,key)
        if self.bank:
            messagebox.showinfo("Effects & cabs",self.bank.section_error,parent=self.root)

    def show_panel(self):
        from model_tools import Panel
        if self.bank:
            return Panel(self)

    def jump_review(self,event):
        key = self.review.identify_row(event.y)
        if key in self.plan:
            if key in self.bank.blocks:
                return self.show_blocks(key)
            self.slot = key.removesuffix(PRE)
            self.mode(PRE if key.endswith(PRE) else "")

    def refresh(self):
        for group, key in ((self.devices, self.device), (self.modes, self.view_mode)):
            for item, widget in group.items():
                widget.config(bg=MINT if item == key else EDGE, fg=DARK if item == key else INK)
        self.slots.delete(*self.slots.get_children())
        if self.bank:
            for number,code,embedded,target in self.bank.inventory:
                if not target:
                    if self.view_mode=="All" and not self.changed.get():
                        self.slots.insert("","end",iid=f"?{number}",values=(number,embedded,embedded+"   ·   Read only","—"),tags=("blocked",))
                    continue
                if self.view_mode=="Both":
                    if target.endswith(PRE) or target+PRE not in self.bank.targets:
                        continue
                elif self.view_mode!="All" and target.endswith(PRE)!=bool(self.view_mode):
                    continue
                if self.changed.get() and target not in self.plan and not (self.view_mode=="Both" and target+PRE in self.plan):
                    continue
                tags = ("alt",) if not number%2 else ()
                edited=target in self.plan or (self.view_mode=="Both" and target+PRE in self.plan)
                if edited:
                    tags += ("edited",)
                entry = self.bank.targets[target]
                assigned = self.bank.label(self.plan.get(target,target))
                marker = " •" if edited else ""
                if target in PACK_FAMILY:
                    assigned += "   ·   HD " + PACK_FAMILY[target]
                self.slots.insert("", "end", iid=target, values=(f" {number:02}{marker}", entry.name, assigned,
                                  "Shared" if entry.shared else f"{entry.capacity:,}"), tags=tags)
        rows = self.slots.get_children()
        if rows:
            key=self.slot+self.suffix
            if key not in rows:
                key=rows[0]
                self.slot,self.suffix=key.removesuffix(PRE),PRE if key.endswith(PRE) else ""
            self.slots.selection_set(key)
            self.slots.focus(key)
            self.slots.see(key)
        self.build_btn.config(state="normal" if self.bank and (self.plan or self.store) else "disabled")
        self.undo_btn.config(state="normal" if self.history[self.device] else "disabled")
        for control in (self.blocks_btn,self.panel_btn):
            control.config(state="normal" if self.bank else "disabled")
        self.map_btn.config(state="normal" if self.bank else "disabled")
        if self.map_window:
            self.map_window.refresh()
        dirty = "   •   Unsaved" if self.plan != self.saved[self.device] else ""
        count = len(self.plan)
        self.review.delete(*self.review.get_children())
        self.review_hint.config(text=("Double-click a change to review it. P marks a preamp." if count
                                      else "Your replacements will appear here before you save a copy."))
        for key,ref in self.plan.items():
            if key in self.bank.blocks:
                block=self.bank.blocks[key]
                self.review.insert("","end",iid=key,values=(block.number,block.name,self.bank.label(ref)))
                continue
            index = self.bank.numbers[key]
            self.review.insert("","end",iid=key,values=(f"{index:02}"+(" P" if key.endswith(PRE) else ""),
                                                       self.bank.label(key),self.bank.label(ref)))
        self.slot_hint.config(text=("Full + Preamp" if self.view_mode=="Both" else f"{len(rows)} of {len(self.bank.inventory)} slots") if self.bank else "Open target firmware to start.")
        _,shifts=pre_space.layout(self.bank,self.plan) if self.bank and self.plan else ({},{})
        moved=f"   •   Repack moves {len(shifts)} records" if shifts else ""
        self.notify(f"{count} change{'s' if count != 1 else ''}{dirty}{moved}   •   Offline only. Do not flash.")
        self.library()

    def on_slot(self, event=None):
        selection = self.slots.selection()
        if selection and selection[0] != self.slot+self.suffix:
            self.slot = selection[0].removesuffix(PRE)
            self.suffix = PRE if selection[0].endswith(PRE) else ""
            self.library()

    def hd_source(self):
        # A Firehawk HD label must never cause an arbitrary edited slot to be copied.
        return next((b for b in (self.bank,*self.bank.sources.values())
                     if isinstance(b,Bank) and b.device==self.bank.device and b.is_stock),None)

    def proposal(self,target,ref):
        if target not in self.bank.targets:
            raise ValueError("Choose a target slot.")
        edits={target:ref}
        if self.view_mode=="Both":
            if target+PRE not in self.bank.targets:
                raise ValueError("No paired preamp at this slot.")
            if ref!=target:
                try:
                    pre_name=self.bank.label(ref+PRE)
                except ValueError:
                    raise ValueError("This source has no matching preamp.") from None
                if pre_name!=self.bank.label(ref)+PRE:
                    raise ValueError("Source amp and preamp differ. Select them individually.")
            edits[target+PRE]=ref+PRE
        pending=self.plan.copy()
        for k,v in edits.items():
            if k==v:
                pending.pop(k,None)
            else:
                pending[k]=v
        for k,v in edits.items():
            if k!=v:
                issue=self.bank.issue(k,v,pending)
                if issue:
                    raise ValueError(("Preamp: " if k.endswith(PRE) else "")+issue)
        return pending

    def problem(self,target,ref):
        try:
            self.proposal(target,ref)
            return ""
        except ValueError as exc:
            return str(exc)

    def library(self):
        old = self.donors.selection()
        self.donors.delete(*self.donors.get_children())
        catalog = isinstance(self.source, Catalog)
        query = self.query.get().casefold().strip()
        self.trial_keys = {}
        self.names_btn.pack_forget()
        tmf=catalog and self.source.library and self.source.title!="POD Farm"
        if catalog and not tmf:
            self.fit_btn.pack_forget()
            if self.source.library:
                self.names_btn.pack(side="right",before=self.source_picker)
        elif not self.fit_btn.winfo_manager():
            self.fit_btn.pack(side="right",before=self.source_picker)
        current = None
        if catalog and self.bank:
            hd=self.hd_source() if tmf else None
            choices = self.source.choices or [(name,None) for name in self.source.names]
            for i,(name,key) in enumerate(choices):
                aliases={"DeitySon":"herbert","Line6ModernHiGain":"x88r soldano","MississippiCriminal":"5150 ii",
                         "BomberXTC":"ecstasy","AngelPBall":"powerball","DeityLead":"vh4","DeityCrunch":"vh4"}
                if query not in (name+" "+(key or "")+" "+aliases.get(key,"")).casefold() or (self.source.library and not key and not self.all_names.get() and not query):
                    continue
                iid = f"catalog-{i}"
                size,status = "—","Name only"
                tags = ("alt",) if i%2 else ()
                reason=""
                if key in NATIVE:
                    self.trial_keys[iid]=key
                    nk=NATIVE[key]+self.suffix
                    if not hd or nk not in hd.targets:
                        reason="Import a stock POD image."
                        status="Need HD file"
                    else:
                        size=f"{hd.entries[nk].size:,}"
                        reason=self.problem(self.slot+self.suffix,self.bank.reference(hd,nk))
                        status="HD match" if not reason else "HD / size"
                elif key:
                    self.trial_keys[iid] = key
                    size = f"{self.source.library.entries[key].size:,}"
                    ref = self.bank.reference(self.source.library,key+self.suffix)
                    reason = self.problem(self.slot+self.suffix,ref)
                    dest=self.slot+PRE
                    moves=(not reason and (self.suffix or self.view_mode=="Both") and dest in self.bank.targets
                           and self.source.library.entries[key].size>self.bank.targets[dest].capacity)
                    status = ("Pro X only" if self.device!="HD Pro X" else "Repack" if moves
                              else "Other slot" if reason else "Grid trial" if self.source.library.entries[key].grids else "Trial")
                    tags += ("edited",)
                else:
                    tags += ("blocked",)
                if tmf and self.fit.get() and reason and not query:
                    continue
                self.donors.insert("", "end", iid=iid, values=(name,size,"—",status),tags=tags)
        elif self.bank and self.source and self.slots.selection() and self.slot+self.suffix in self.bank.targets:
            target = self.slot + self.suffix
            current = self.bank.resolve(self.plan[target])[1].removesuffix(PRE) if target in self.plan else self.slot
            for source,entry in self.source.entries.items():
                if source.endswith(PRE) != bool(self.suffix):
                    continue
                name = source.removesuffix(PRE)
                number = self.source.numbers[source]
                family = PACK_FAMILY.get(source,"")
                display = entry.name
                if family:
                    display += f"   ·   HD {family}"
                if self.technical.get():
                    display += f"   ·   {number:02}"
                if query not in f"{display} {source} {number:02}".casefold():
                    continue
                excess = entry.size - self.bank.targets[target].capacity
                ref = self.bank.reference(self.source, source)
                problem = self.problem(target, ref)
                if self.fit.get() and problem and not query:
                    continue
                cost = (f"{self.source.costs[source]:.1f}" if self.device == "HD500X"
                        and source in self.source.costs else "—")
                fit = ("Current" if self.plan.get(target,target)==ref else
                       f"+{excess:,} B" if excess > 0 else "Other slot" if problem else "Fits")
                tags = ("alt",) if number%2==0 else ()
                self.donors.insert("", "end", iid=name, values=(display, f"{entry.size:,}", cost, fit),
                                   tags=tags + (("blocked",) if problem else ()))
        rows = self.donors.get_children()
        if isinstance(self.source,Bank):
            kind = "preamp" if self.suffix else "full"
            total = sum(k.endswith(PRE) == bool(self.suffix) for k in self.source.entries)
            self.source_count.config(text=f"{len(rows)}/{total} {kind}  ·  {len(self.source.inventory)} total")
        else:
            self.source_count.config(text=f"{len(rows)}/{len(self.source.names)} shown" if catalog else "")
        if rows:
            choice = old[0] if old and old[0] in rows else (current if current in rows else rows[0])
            self.donors.selection_set(choice)
            self.donors.focus(choice)
            self.donors.see(choice)
        self.preview_amp()

    def preview_amp(self, event=None):
        selected = self.donors.selection()
        target = self.slot + self.suffix
        slot = self.slots.selection()
        if slot:
            number, original = self.slots.item(slot[0],"values")[:2]
            kind = "Read only" if slot[0].startswith("?") else ("Preamp" if self.suffix else "Full amp")
            self.selection_label.config(text=f"Slot {number.strip(' •')}    ·    {kind}    ·    {original}")
        else:
            self.selection_label.config(text="No target slot selected")
        both=self.view_mode=="Both"
        if both and target in self.bank.targets and target+PRE in self.bank.targets:
            self.selection_label.config(text=f"Full {self.bank.numbers[target]:02} + Preamp {self.bank.numbers[target+PRE]:02}    /    "+self.bank.label(self.plan.get(target+PRE,target+PRE)))
        self.revert_btn.config(state="normal" if self.slots.selection() and (target in self.plan or (both and target+PRE in self.plan)) else "disabled")
        self.assign_btn.config(text="Replace both" if both else "Replace preamp" if self.suffix else "Replace amp")
        self.assign_btn.config(state="disabled")
        self.find_btn.pack_forget()
        if not self.assign_btn.winfo_manager():
            self.assign_btn.pack(side="right", before=self.revert_btn)
        self.suggestion = None
        if isinstance(self.source,Catalog) and selected and selected[0] in self.trial_keys:
            key = self.trial_keys[selected[0]]
            src = self.source.library
            if key in NATIVE:
                hd=self.hd_source()
                nk=NATIVE[key]+self.suffix
                self.preview.config(text=f"{nk}    /    Native POD match")
                if not hd or nk not in hd.targets:
                    self.capacity.config(text=f"Import the stock {self.bank.device} 2.62 PHF for this HD match.",fg=AMBER)
                    return
                if not self.slots.selection() or target not in self.bank.targets:
                    self.capacity.config(text="Select a target on the left.",fg=AMBER)
                    return
                ref=self.bank.reference(hd,nk)
                problem=self.problem(target,ref)
                self.capacity.config(text=problem or "Uses the matching stock POD model. Firehawk HD processing differs.",fg=AMBER)
                if not problem and self.proposal(target,ref)!=self.plan:
                    self.assign_btn.config(state="normal")
                return
            ref = self.bank.reference(src,key+self.suffix)
            trial = src.entries[key] if not self.suffix else src.preamp_view().entries[key+PRE]
            problem = self.problem(target,ref)
            current = self.plan.get(target,target)
            if not self.slots.selection() or target not in self.bank.targets:
                self.preview.config(text=trial.name)
                self.capacity.config(text="Choose an amp slot on the left.",fg=AMBER)
                return
            before = self.bank.label(current if current!=ref else target)
            self.preview.config(text=f"{before}   →   {trial.name}" if before!=trial.name else trial.name)
            if problem and self.device=="HD Pro X" and not self.suffix:
                fits = [k for k in self.bank.entries if not k.endswith(PRE) and k not in self.plan and not self.problem(k,ref)]
                if fits:
                    self.suggestion = min(fits,key=lambda k:self.bank.entries[k].capacity)
                    problem = f"Fits slot {self.bank.numbers[self.suggestion]:02} ({self.bank.label(self.suggestion)}). Select to review."
                    self.assign_btn.pack_forget()
                    self.find_btn.pack(side="right",before=self.revert_btn)
            if not problem:
                pending=self.proposal(target,ref)
                if pending!=self.plan:
                    self.assign_btn.config(state="normal")
                if self.suffix or both:
                    try:
                        need,shift=pre_space.layout(self.bank,pending)
                    except ValueError as exc:
                        self.assign_btn.config(state="disabled")
                        self.capacity.config(text=str(exc),fg=AMBER)
                        return
                    if shift:
                        self.capacity.config(text=f"Experimental repack moves {len(shift)} records. Check the preview before export.",fg=AMBER)
                        return
                    self.capacity.config(text="One serial model in both slots, separate controls." if both else "Experimental preamp for the DT. Test offline only.",fg=AMBER)
                    return
            elif self.suffix and "more bytes" in problem:
                if key=="MississippiCriminal" and self.bank.is_stock:
                    problem="Too large alone. Select Both and slot 13 to fit this model."
            info = " + POD Farm knob settings" if trial.tone else " amp data"
            if trial.grids and not problem:
                self.capacity.config(text=f"Grid trial   /   {trial.grids} expanded control grids   /   {trial.size:,} bytes. Knob response untested.",fg=AMBER)
                return
            self.capacity.config(text=problem or f"{src.title}{info}   •   {trial.size:,} bytes   •   Offline trial",fg=AMBER)
            return
        if isinstance(self.source, Catalog):
            name = self.donors.item(selected[0], "values")[0] if selected else "No matching amps"
            self.preview.config(text=f"{name}   •   Catalog only")
            self.capacity.config(text="Name only. No Pro X conversion for this item.", fg=AMBER)
            return
        if not selected or not self.slots.selection():
            hint = "Clear the search or turn off Fits only." if self.slots.selection() else "Turn off Changes only to see all slots."
            if not self.bank:
                hint = "Click Open target firmware and choose an HD image."
            elif target not in self.bank.targets:
                hint = "Unrecognized slot layout. This row is read-only."
            elif self.bank.targets[target].shared:
                hint = "Other slots share this record. Choose another destination."
            self.preview.config(text="No matching amps" if self.bank else "Firmware required")
            self.capacity.config(text=hint,fg=SOFT)
            return
        source = selected[0] + self.suffix
        ref = self.bank.reference(self.source, source)
        free = self.bank.targets[target].capacity - self.source.entries[source].size
        problem = self.problem(target, ref)
        fit = problem or f"{free:,} bytes spare"
        costs = self.bank.costs
        dsp = (f"HD500X reference DSP  {costs[target]:.1f} → {self.source.costs[source]:.1f} / 88.4"
               if self.device == "HD500X" and target in costs and source in self.source.costs else "DSP estimate unavailable")
        current = self.plan.get(target,target)
        same = (self.proposal(target,ref)==self.plan) if not problem else False
        before, after = self.bank.label(current), self.bank.label(ref)
        self.preview.config(text=f"{before}   →   {after}" if not same else before)
        hint = "Choose a different amp from the library." if same else "Click Replace amp to preview the swap. You can undo it."
        if same and target in self.plan:
            self.preview.config(text=f"{self.bank.label(target)}   →   {after}")
            hint = "Replaced in your preview. Save a copy when you’re ready."
        if problem:
            fits = [k for k in self.bank.entries if k not in self.plan and k.endswith(PRE)==bool(self.suffix) and not self.problem(k,ref)
                    and k != ref and self.bank.label(k) != after]
            if fits:
                self.suggestion = min(fits,key=lambda k:self.bank.entries[k].capacity)
                number = self.bank.numbers[self.suggestion]
                problem += f"   Try {number:02} ({self.bank.label(self.suggestion)})."
                self.assign_btn.pack_forget()
                self.find_btn.pack(side="right",before=self.revert_btn)
        if self.technical.get():
            hint = f"{fit}     •     {dsp}"
        self.capacity.config(text=problem or hint,fg=AMBER if problem else SOFT)
        if not problem and not same:
            self.assign_btn.config(state="normal")

    def find_slot(self):
        if self.suggestion:
            self.slot = self.suggestion.removesuffix(PRE)
            self.changed.set(False)
            self.refresh()

    def drag_start(self, event):
        self.drag = self.donors.identify_row(event.y)
        if isinstance(self.source,Catalog) and self.drag not in self.trial_keys:
            self.drag = None

    def drag_motion(self, event):
        if self.drag:
            self.donors.config(cursor="hand2")
            return "break"

    def drop(self, event):
        self.donors.config(cursor="")
        source, self.drag = self.drag, None
        x = event.x_root - self.slots.winfo_rootx()
        y = event.y_root - self.slots.winfo_rooty()
        if source and 0 <= x < self.slots.winfo_width() and 0 <= y < self.slots.winfo_height():
            row = self.slots.identify_row(y)
            if row:
                if row.endswith(PRE)!=bool(self.suffix):
                    return self.notify("Choose a destination of the same amp type.",AMBER)
                self.put(row.removesuffix(PRE),source)

    def double_click(self, event):
        self.drag = None
        name = self.donors.identify_row(event.y)
        if name and self.slots.selection():
            self.put(self.slot, name)
        return "break"

    def assign(self):
        if self.donors.selection() and self.slots.selection():
            self.put(self.slot, self.donors.selection()[0])

    def restore(self):
        self.put(self.slot, self.slot, self.bank)

    def put(self, slot, donor, origin=None):
        origin = origin or self.source
        if not self.bank:
            return
        target = slot + self.suffix
        if isinstance(origin,Catalog):
            if donor not in self.trial_keys:
                return self.notify("Name only. Select an amp marked Trial.",AMBER)
            key=self.trial_keys[donor]
            if key in NATIVE:
                hd=self.hd_source()
                if not hd or NATIVE[key]+self.suffix not in hd.entries:
                    return self.notify("Import the matching stock POD firmware for this HD model.",AMBER)
                source=self.bank.reference(hd,NATIVE[key]+self.suffix)
            else:
                source = self.bank.reference(origin.library,key+self.suffix)
        else:
            source = self.bank.reference(origin, donor + self.suffix)
        try:
            pending=self.proposal(target,source)
            if pending==self.plan:
                return
            self.bank.validate(pending)
        except ValueError as exc:
            return self.notify(str(exc),AMBER)
        self.history[self.device].append(self.plan.copy())
        self.plans[self.device] = pending
        self.slot = slot
        if origin is self.source and self.donors.exists(donor):
            self.donors.selection_set(donor)
        self.refresh()

    def undo(self):
        if self.history[self.device]:
            self.plans[self.device] = self.history[self.device].pop()
            self.refresh()

    def open_tools(self):
        win = tk.Toplevel(self.root)
        app = self.tools(win)
        app.select(self.device)
        if self.bank and self.bank.is_stock:
            app.attach(self.bank.source)

    def show_map(self):
        if self.bank and self.map_window is None:
            self.map_window = ModelWindow(self)
        if self.map_window:
            self.map_window.win.deiconify()
            self.map_window.win.lift()

    def open_firmware(self, filename=None):
        name = filename or filedialog.askopenfilename(parent=self.root, title="Open target firmware — HD Pro X or HD500X",
                filetypes=[("POD HD firmware", "*.phf *.offline *.free"),
                           ("All files", "*")])
        if not name:
            return
        path = Path(name)
        if filename is None and path.suffix.lower() in (".tmf", ".json"):
            return messagebox.showinfo("Choose a POD HD target",
                "Open your POD HD firmware first. Use Import amps for TMF files or More → Open project for JSON files.",
                parent=self.root)
        if path.suffix.lower() == ".json" and self.bank is None and self.start_page is not None:
            return messagebox.showinfo("Open project", "Choose the project’s target firmware, then use More → Open project.",parent=self.root)
        if path.suffix.lower() == ".json":
            return self.load(path)
        if path.suffix.lower()==".tmf" and self.store:
            return self.add_firmware([name])
        try:
            bank = Bank(None, path)
        except ValueError as exc:
            try:
                lines = inspect_file(path)
            except (OSError, ValueError) as error:
                return messagebox.showerror("Open firmware", str(error), parent=self.root)
            if str(exc) not in lines:
                lines.append(str(exc))
            lines.insert(0,"Your editing target is unchanged.\n" if self.bank else "No editing target was opened.\n")
            return self.inspect(lines, "Experimental • Read only")
        except OSError as exc:
            return messagebox.showerror("Open firmware", str(exc), parent=self.root)
        model = bank.device
        old = self.banks.get(model)
        if not old or old.digest != bank.digest:
            if self.plans[model] != self.saved[model] and not messagebox.askyesno(
                    "Unsaved changes", f"Discard unsaved edits for {model} and open {path.name}?",
                    parent=self.root):
                return
            self.plans[model], self.saved[model], self.history[model] = {}, {}, []
        self.paths[model] = path
        self.banks[model] = bank
        self.drag = None
        self.select(model)
        self.notify("Choose a target slot on the left and a replacement on the right.", MINT)

    def inspect(self, lines, title):
        win = tk.Toplevel(self.root, bg=BG, padx=16, pady=14)
        win.title(title)
        win.transient(self.root)
        label(win, title, AMBER, 14, True).pack(fill="x", pady=(0,8))
        text = tk.Text(win, bg=PANEL, fg=INK, font=(FONT, 10), relief="flat",
                       wrap="word", height=min(22,len(lines)+3), width=82, padx=10, pady=8)
        scroll = ttk.Scrollbar(win, command=text.yview)
        text.config(yscrollcommand=scroll.set)
        button(win, "Close", win.destroy).pack(side="bottom", pady=(8,0))
        scroll.pack(side="right", fill="y")
        text.pack(fill="both", expand=True)
        text.insert("1.0", "\n".join(lines))
        text.config(state="disabled")
        return win

    def inventory(self):
        lines = [self.bank.source.name, "Directory order  •  Name in file  •  Editing status", ""]
        for i, code, name, key in self.bank.inventory:
            status = "Preserved" if key is None else ("Shared" if self.bank.targets[key].shared else "Editable")
            lines.append(f"{i:03}     {name}    •    {status}")
        self.inspect(lines, "All records in this file")

    def files(self):
        win = tk.Toplevel(self.root, bg=BG, padx=18, pady=14)
        win.title("Firmware files")
        win.transient(self.root)
        label(win, "Local firmware", INK, 16, True).pack(fill="x")
        label(win, "Rescan finds missing files. Use Open target firmware to switch images.", SOFT).pack(fill="x", pady=6)
        def reload_files():
            self.paths = {**discover(self.folders), **{m:b.source for m,b in self.banks.items()}}
            self.select(self.device)
            win.destroy()
        def browse():
            win.destroy()
            self.open_firmware()
        for name in (*MODELS, *SOURCES):
            if name == next(iter(SOURCES)):
                label(win, "Other amp sources", AMBER, 12, True).pack(fill="x", pady=(12, 2))
                label(win, "Firehawk 1.30 and AMPLIFi TT 2.61 offer 83 Pro X trials. Choose Full, Preamp or Both.", SOFT, 9).pack(fill="x")
            label(win, name, INK, 10, True).pack(fill="x", pady=(6, 0))
            path = self.paths.get(name)
            label(win, str(path) if path else "Missing or unsupported version", MINT if path else SOFT,
                  9, wraplength=610, justify="left").pack(fill="x")
        button(win, "Rescan", reload_files, True).pack(side="left", pady=(15, 0))
        button(win, "Open target firmware…", browse).pack(side="left", padx=6, pady=(15, 0))
        if self.bank:
            button(win, "All records", self.inventory).pack(side="left", pady=(15,0))

    def save(self):
        if not self.bank:
            return self.files()
        name = filedialog.asksaveasfilename(parent=self.root, title="Save a new project", defaultextension=".json",
                                            initialfile=MODELS[self.device][0]+"-amps.json",
                                            filetypes=[("Amp project", "*.json")], confirmoverwrite=False)
        if name:
            try:
                if Path(name).suffix.lower() != ".json":
                    raise ValueError("Choose a .json project filename.")
                write_new(Path(name), json.dumps(self.bank.project(self.plan), indent=2).encode())
                self.saved[self.device] = self.plan.copy()
                self.notify("Project saved to " + Path(name).name, MINT)
            except (ValueError, OSError) as exc:
                messagebox.showerror("Save project", str(exc), parent=self.root)

    def load(self, path=None):
        if not self.bank:
            return self.notify("Open the project's source firmware first.", AMBER)
        name = path or filedialog.askopenfilename(parent=self.root, title="Open a project or build report",
                                          filetypes=[("Amp project", "*.json")])
        if name:
            try:
                def locate(filename):
                    return filedialog.askopenfilename(parent=self.root, title=f"Locate extraction firmware — {filename}",
                            filetypes=[("Source firmware", "*.phf *.offline *.free *.tmf"), ("All files", "*")])
                plan = self.bank.load(Path(name), locate)
                if plan is None:
                    return
                for digest,item in self.bank.sources.items():
                    if isinstance(item,Library):
                        self.inputs[item.source] = tmf_catalog(item.source,item)
                    else:
                        self.inputs[digest] = item
                self.history[self.device].append(self.plan.copy())
                self.plans[self.device] = plan
                self.saved[self.device] = plan.copy()
                self.changed.set(False)
                self.slots.selection_remove(*self.slots.selection())
                first_source = self.bank.resolve(next(iter(plan.values())))[0] if plan else self.bank
                if isinstance(first_source,Library):
                    first_source = self.inputs[first_source.source]
                    if next(iter(plan.values())).split("/",1)[-1].startswith("FarmCriminal-"):
                        catalog = auto_farm()
                        if catalog:
                            first_source = paired(catalog,first_source.library)
                            self.inputs[catalog.path] = first_source
                self.list_sources(first_source)
                self.query.set("")
                if plan:
                    first = next((k for k in plan if k in self.bank.targets),next(iter(self.bank.targets)))
                    self.slot = first.removesuffix(PRE)
                    self.suffix = PRE if first.endswith(PRE) else ""
                    self.view_mode="All"
                self.refresh()
            except (ValueError, OSError) as exc:
                messagebox.showerror("Open project", str(exc), parent=self.root)

    def export(self):
        name = filedialog.asksaveasfilename(parent=self.root, title=f"Export {self.device} to a new file — {getattr(self.bank,'display_name',self.bank.source.name)}",
                        initialfile=MODELS[self.device][0]+"-custom.phf.offline",
                        defaultextension=".phf.offline", filetypes=[("Offline preview","*.phf.offline"),("PHF file","*.phf")],
                        confirmoverwrite=False)
        if name:
            try:
                report=self.bank.export(self.plan, Path(name))
                self.saved[self.device] = self.plan.copy()
                moved=len(report.get("relocated_bytes_left",{}))
                if moved:
                    self.notify(f"Verified offline. {len(report['changes'])} edits, {moved} records moved. Do not flash.",AMBER)
                else:
                    self.notify(f"Exported {Path(name).name}   •   {len(report['changes'])} edits verified. Offline only.", MINT)
                return Path(name)
            except (ValueError, OSError) as exc:
                messagebox.showerror("Build offline image", str(exc), parent=self.root)

    def close(self):
        pending = [name for name in MODELS if self.plans[name] != self.saved[name]]
        if pending and not messagebox.askyesno("Unsaved changes", "Discard changes for " + ", ".join(pending) + "?",
                                              parent=self.root):
            return
        self.root.destroy()


class ModelWindow:
    """Non-modal view that follows the current target and the editor's undo history."""
    def __init__(self, editor):
        self.editor = editor
        self.win = tk.Toplevel(editor.root, bg=BG, padx=16, pady=14)
        self.win.title("Free HD   /   Model map")
        self.win.minsize(810, 480)
        self.win.geometry(f"{min(1050,self.win.winfo_screenwidth()-60)}x{min(690,self.win.winfo_screenheight()-90)}")
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.device = None
        self.tones = []
        self.preset_name = ""
        self.show_tones = False
        self.plan = tk.BooleanVar(self.win, True)
        self.only = tk.BooleanVar(self.win, False)
        self.query = tk.StringVar(self.win)
        head = tk.Frame(self.win, bg=BG)
        head.pack(fill="x", pady=(0, 10))
        self.title = label(head, "Model map", INK, 15, True)
        self.title.pack(side="left")
        self.open_btn = button(head, "Open presets…", self.open_presets, True)
        self.open_btn.pack(side="right")
        self.tabs = []
        for title, mode in (("Models", False), ("Presets", True)):
            btn = button(head, title, lambda m=mode: self.tab(m))
            btn.pack(side="left", padx=(12 if not mode else 3, 0))
            self.tabs.append(btn)
        self.info = label(self.win, "", MINT, 10, True)
        self.info.pack(fill="x")
        bar = tk.Frame(self.win, bg=PANEL, padx=10, pady=8)
        bar.pack(fill="x", pady=(10,4))
        label(bar, "Search", SOFT).pack(side="left")
        self.preview_btn = editor.check(bar, "Preview edits", self.plan, self.render)
        editor.check(bar, "Changes & unknowns", self.only, self.render)
        search = tk.Entry(bar, textvariable=self.query, bg=BG, fg=INK, insertbackground=INK,
                          font=(FONT,10), relief="flat", highlightthickness=1, highlightbackground=EDGE)
        search.pack(side="left", fill="x", expand=True, padx=10, ipady=5)
        search.bind("<Escape>", lambda _: self.query.set(""))
        self.count = label(self.win, "", INK, 10, True)
        self.count.pack(side="bottom", fill="x", pady=(7,0))
        self.help = label(self.win, "", SOFT, 9, wraplength=770, justify="left")
        self.help.pack(side="bottom", fill="x", pady=(8,0))
        self.frame = tk.Frame(self.win, bg=PANEL)
        self.frame.pack(fill="both", expand=True)
        self.query.trace_add("write", lambda *_: self.render())
        self.refresh()

    def close(self):
        self.editor.map_window = None
        self.win.destroy()

    def tab(self, tones):
        self.show_tones = tones
        for i, btn in enumerate(self.tabs):
            btn.config(bg=MINT if i == tones else EDGE, fg=DARK if i == tones else INK)
        for widget in self.frame.winfo_children():
            widget.destroy()
        if tones:
            self.table = tree(self.frame, ("Location", "Preset", "Amp A", "Amp B"), (165,205,160,160))
            self.help.config(text="Stored references only. A stored amp may be inactive. Brackets show a differing data match. * marks an unverified name. Preset files are read-only.")
        else:
            self.table = tree(self.frame, ("Row", "Original slot", "Model label", "Data match", "Status"),
                              (45,155,160,160,126))
            self.help.config(text="Data match compares model records with the 2.62 catalog. A dash means no match or no standard slot. This list does not indicate device availability.")
        self.query.set("")

    def refresh(self):
        device = self.editor.device
        if device != self.device:
            self.device = device
            self.tones = []
            self.preset_name = ""
            self.title.config(text=f"{device}   /   Model map")
            self.tab(False)
        self.open_btn.config(state="normal" if self.editor.bank else "disabled")
        self.preview_btn.config(state="normal" if self.editor.plan else "disabled")
        self.render()

    def open_presets(self):
        path = filedialog.askopenfilename(parent=self.win, title=f"Read {self.device} presets",
            filetypes=[("HD preset, setlist or bundle","*.pxe *.pxs *.pxb *.5xe *.5xs *.5xb"), ("All files","*")])
        if not path:
            return
        try:
            tones = read_tones(Path(path), self.device)
        except (OSError, ValueError) as exc:
            return messagebox.showerror("Open presets", str(exc), parent=self.win)
        self.tones = tones
        self.preset_name = Path(path).name
        self.only.set(False)
        self.tab(True)

    def render(self):
        bank = self.editor.bank
        scroll = self.table.yview()[0]
        selected = self.table.selection()
        self.table.delete(*self.table.get_children())
        if not bank:
            self.info.config(text="Open a target firmware in Free HD.")
            self.count.config(text="")
            return
        plan = self.editor.plan if self.plan.get() else {}
        preview = f"Previewing {len(plan)} edit{'s' if len(plan) != 1 else ''}" if plan else "As loaded"
        kind = "Stock" if bank.is_stock else "Custom"
        self.info.config(text=f"{kind}   •   {preview}   •   {bank.digest[:10]}   •   {bank.source.name}")
        rows = list(models(bank,plan))
        if self.show_tones:
            if not self.tones:
                self.count.config(text="Click Open presets to read a preset, setlist or bundle.")
                return
            items = list(preset_rows(self.tones,rows))
            detail = self.preset_name
        else:
            items = [((f"{row.number:02}", row.slot or "—", row.name, row.match or "—", row.state),
                      row.state != "Matched") for row in rows]
            detail = "Firmware records including read-only entries"
        query = self.query.get().strip().casefold()
        count = 0
        for i,(values,changed) in enumerate(items):
            if (self.only.get() and not changed) or query not in " ".join(values).casefold():
                continue
            tags = ("alt",) if count%2 else ()
            self.table.insert("", "end", iid=str(i), values=values, tags=tags+(("edited",) if changed else ()))
            count += 1
        if selected and self.table.exists(selected[0]):
            self.table.selection_set(selected[0])
        self.table.yview_moveto(scroll)
        self.count.config(text=f"{count} of {len(items)}   •   {detail}")

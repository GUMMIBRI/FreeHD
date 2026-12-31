"""Windows desktop editor for offline POD HD amp assignments."""
from pathlib import Path
import json, os, hashlib
import pre_space
import factory_restore
from amp_store import Store
from amp_browser import ALL, SORTS, collect, unique, genre, model_set
from vetta import Vetta, VARIANTS, IMAGES
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from bank import Bank, NAMES, PACK_FAMILY, PRE, SOURCES, discover, write_new
from catalogs import Catalog, auto_farm, farm_catalog, tmf_catalog, paired
from firehawk_hd import Library
from tmf_names import NATIVE, VERSIONS
from firmware import inspect_file
from model_map import models, read_tones, preset_rows
from stock import MODELS
from setup_sources import ARCHIVES

from studio_ui import BG, PANEL, EDGE, INK, SOFT, AMBER, MINT, DARK, FONT, label, button, tree, setup, welcome


class Editor:
    def __init__(self, root, tools=None, folders=None, library_dir=None, *, choose_target=False):
        self.root, self.tools, self.folders = root, tools, folders
        self.paths = discover(folders)
        self.plans = {model: {} for model in MODELS}
        self.saved = {model: {} for model in MODELS}
        self.history = {model: [] for model in MODELS}
        self.banks = {}
        self.last_export = {}
        self.inputs = {}
        self.store = Store(library_dir) if library_dir else None
        self.view_mode = "All"
        self.extra_refs = {}
        self.archived = set()
        self.cache_errors = []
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
            if isinstance(saved,Catalog):
                from model_archive import Archive
                archive=Archive(self.store.root)
                if saved.title=="POD Farm":
                    archive.installed(item.path)
                elif saved.library:
                    archive.companion(saved.library)
            if isinstance(saved,Bank):
                self.archived.add(saved.digest)
            return saved
        except (ValueError,OSError) as exc:
            self.cache_errors.append(str(exc))
            self.root.after_idle(lambda msg=str(exc):self.notify("Library copy failed. "+msg,AMBER))
            return item

    def remember_target(self, bank):
        """Keep a self-contained copy for either workspace without switching drafts."""
        if not self.store:
            return ""
        existing = self.store.library.get(bank.digest)
        if isinstance(existing,Bank) and existing.source.is_file():
            saved = existing
            message = "Already in library"
        else:
            saved = self.cache(bank)
            if bank.digest not in self.store.library:
                return "Library copy failed"
            message = "Added to library"
        if bank.source == saved.source:
            bank.display_name = getattr(saved,"display_name",saved.source.name)
        self.inputs[bank.digest] = saved
        self.archived.add(bank.digest)
        self.paths.setdefault(bank.device,saved.source)
        for target in self.banks.values():
            target.add_source(saved)
        return message

    def saved_targets(self):
        return sorted((b for b in self.store.library.values() if isinstance(b,Bank)),
                      key=lambda b:(b.device,getattr(b,"display_name",b.source.name).casefold()))

    def target_menu(self,widget,open_target=None):
        menu = tk.Menu(self.root,tearoff=False,font=(FONT,10),bg=PANEL,fg=INK,
                       activebackground=MINT,activeforeground=BG)
        action = open_target or self.open_firmware
        builds = tk.Menu(menu,tearoff=False,font=(FONT,10),bg=PANEL,fg=INK,
                         activebackground=MINT,activeforeground=BG)
        for b in self.saved_targets():
            if b.is_stock:
                menu.add_command(label=b.device+"  /  Stock",command=lambda path=b.source:action(path))
            else:
                name = getattr(b,"display_name",b.source.name)
                builds.add_command(label=f"{b.device}   ·   {name}   ·   {b.digest[:7]}",
                                   command=lambda path=b.source:action(path))
        if builds.index("end") is not None:
            menu.add_cascade(label="Saved builds",menu=builds)
        if menu.index("end") is not None:
            menu.add_separator()
        menu.add_command(label="Open another firmware…",command=action)
        menu.add_command(label="Open library folder",command=self.folder)
        try:
            menu.tk_popup(widget.winfo_rootx(),widget.winfo_rooty()+widget.winfo_height())
        finally:
            menu.grab_release()
            menu.destroy()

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
            menu.add_command(label="Open saved firmware…",command=lambda:self.target_menu(self.more))
            menu.add_command(label="Open library folder",command=self.folder)
        menu.add_command(label="Open target firmware…",command=self.open_firmware, accelerator="Ctrl+O")
        from studio_ui import open_dt_builder
        menu.add_command(label="Open DT Builder…",command=lambda:open_dt_builder(self))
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
        if hasattr(self,"hub"):
            self.hub.choose("HD")
        else:self.workspace.pack(fill="both",expand=True)
        self.drag = None
        self.slots.selection_remove(*self.slots.selection())
        self.donors.selection_remove(*self.donors.selection())
        self.device = model
        self.bank = bank
        self.changed.set(False)
        for name,btn in self.devices.items():
            btn.config(state="normal" if name in self.paths or name in self.banks else "disabled")
        if self.bank:
            self.archive_note = self.remember_target(self.bank)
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
        self.genre_filter.set("All genres")
        self.fit.set(False)
        self.list_sources(ALL if self.store and self.bank and any(isinstance(i,Catalog) for i in self.inputs.values()) else self.bank)
        self.mode("All")
        if self.bank and self.archive_note:
            self.notify(self.archive_note+"   ·   Choose a target slot and a replacement.",MINT)

    def list_sources(self, selected):
        # Keep every snapshot for project reload and the combined view.
        self.source_choices = [self.bank] if self.bank else []
        for item in self.inputs.values():
            if isinstance(item,Bank) and self.bank and item.digest==self.bank.digest:
                continue
            self.source_choices.append(item)
        banks = [item for item in self.source_choices if isinstance(item,Bank)]
        stock = [item for item in banks if item.is_stock]
        stock.sort(key=lambda b:b.device!=self.device)
        hd = stock[:1] or banks[:1]
        if not self.store and isinstance(selected,Bank):
            hd = [selected]
        catalogs = [item for item in self.source_choices if isinstance(item,Catalog)]
        catalogs.sort(key=lambda item:item is not selected)
        tmf = [c for c in catalogs if c.title!="POD Farm" and not isinstance(c.library,Vetta)]
        vetta = [c for c in catalogs if isinstance(c.library,Vetta)]
        farm = [c for c in catalogs if c.title=="POD Farm"]
        template = next((c.library for c in tmf if c.library),None)
        if not template and vetta:
            template = vetta[0].library.template
        if template:
            if self.bank and template.digest not in self.bank.sources:
                self.bank.add_source(template)
            from vetta import hd147_catalog
            vetta.append(hd147_catalog(template,variants_only=bool(vetta)))
        self.picker_groups = [[ALL],hd,tmf,vetta,farm]
        labels = [ALL, "HD models", "Firehawk / AMPLIFi", "Vetta / HD147", "POD Farm"]
        self.source_picker["values"] = labels
        index = next((i for i,items in enumerate(self.picker_groups)
                      if any(s is selected for s in items)),0)
        if selected is self.bank and self.bank:
            index = 1
        if isinstance(selected,Catalog) and selected.title=="HD147":
            index = 3
        self.source_picker.current(index)
        self.source = (self.picker_groups[index] or [labels[index]])[0] if self.bank else None
        self.sort_order.set("Name" if index==0 else "Source order")
        self.source_picker.configure(state="readonly" if self.bank else "disabled")

    def pick_source(self, event=None):
        self.drag = None
        index = self.source_picker.current()
        items = self.picker_groups[index]
        self.source = items[0] if items else self.source_picker.get()
        self.genre_filter.set("All genres")
        self.fit.set(False)
        if index==0 and self.sort_order.get()=="Source order":
            self.sort_order.set("Name")
        self.donors.selection_remove(*self.donors.selection())
        self.query.set("")
        if not items:
            self.notify("Add "+self.source_picker.get()+" to your library to see its models.",AMBER)
        elif index==0:
            self.notify("Identical copies are grouped. Genre is a suggested style.",MINT)
        elif index==1:
            text = "Factory models" if self.source.is_stock else "Models from the open firmware. Add a stock PHF for factory names."
            self.notify(text,MINT)
        elif index==2:
            self.notify("Shared Firehawk and AMPLIFi models. HD matches use stock POD firmware.",MINT)
        elif index==3:
            self.notify("Vetta trials and matching models. HD147 entries use TMF data.",AMBER)
        else:
            self.notify("POD Farm names and available settings. Matching amps use TMF processing.",MINT)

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
        vetta = {}
        roots = (Path.home()/"Downloads"/"Vetta 2.50", Path.home()/"Downloads")
        for root in roots:
            for p in root.glob("*.syx"):
                try:
                    if p.stat().st_size==872306:
                        variant=IMAGES.get(hashlib.sha256(p.read_bytes()).hexdigest())
                        if variant:
                            vetta.setdefault(variant,p)
                except OSError:
                    continue
        for variant,p in sorted(vetta.items()):
            menu.add_command(label="Vetta "+variant+" 2.50",command=lambda p=p:self.add_firmware([p]))
        for version,path in paths.items():
            menu.add_command(label=version,command=lambda p=path:self.add_firmware([p]))
        if paths or vetta:
            menu.add_separator()
        def browse():
            files=filedialog.askopenfilenames(parent=self.root,title="Vetta 2.50, Firehawk 1.30 or AMPLIFi TT 2.61",
                    initialdir=str(Path.home()/"Downloads"),filetypes=[("Line 6 firmware","*.tmf *.syx"),("All files","*")])
            if files:
                self.add_firmware(files)
        if not paths and not vetta:
            return browse()
        menu.add_command(label="Browse for SYX or TMF files...",command=browse)
        try:
            menu.tk_popup(self.tmf_btn.winfo_rootx(),self.tmf_btn.winfo_rooty()+self.tmf_btn.winfo_height())
        finally:
            menu.grab_release()

    def add_setup(self,path):
        from tempfile import TemporaryDirectory
        from gear_art import Bundle
        from setup_sources import model_packages
        from model_archive import Archive,package_rows
        from catalogs import packages
        from firmware import read_image
        art=getattr(self,"artwork",None)
        try:bundle=Bundle(path)
        except ValueError:
            if path.suffix.lower()==".imb":raise
        else:
            if art is None:raise ValueError("Open Live Editor to use HD Edit artwork.")
            art.path=bundle.path
            art.bundle=bundle
            art.choose(True)
            return "HD Edit pictures enabled in Live Editor. Keep the source file in place."
        if not self.store:raise ValueError("Installer import requires a local library.")
        with TemporaryDirectory() as d:
            folder=Path(d)
            source=model_packages(path,folder)
            archive=Archive(self.store.root)
            count=0
            has_amps=False
            for f in packages(folder):
                raw=read_image(f)
                family="GearBox" if f.suffix.lower()==".ast" else "POD Farm"
                rows=[(kind,name,f"{f.stem} • {code:08X}",data) for code,kind,name,data in package_rows(raw)]
                has_amps |= any(row[0]=="Amp" for row in rows)
                count+=archive.add(family,f.name,hashlib.sha256(raw).hexdigest(),rows)
            if has_amps:
                self.accept_farm(farm_catalog(folder),from_setup=True)
            if art and "GearBox" in source:
                art.gearbox=path
                art.faces=None
                art.save()
            return f"{source}  /  {count} model records read. See Tone Workshop for availability."

    def add_firmware(self,paths=None):
        paths = paths or filedialog.askopenfilenames(parent=self.root, title="Add to Tone Library",
                    filetypes=[("Models, firmware and installers", "*.nam *.fhmodel *.phf *.offline *.free *.tmf *.syx *.vaf *.xtf *.exe *.zip *.7z *.msi *.imb"),
                               ("NAM captures and Free HD models","*.nam *.fhmodel"), ("All files", "*")])
        failures = []
        if not paths:
            return
        import nam_catalog
        captures=[p for p in paths if Path(p).suffix.lower() in nam_catalog.SUFFIXES]
        found={}
        if captures:
            found,failures=nam_catalog.add(captures)
            paths=[p for p in paths if p not in captures]
        self.cache_errors.clear()
        existing = model_set(self.inputs.values())
        before = set(self.store.library) if self.store else set()
        selected = None
        for name in sorted(paths,key=lambda n:Path(n).suffix.lower()==".syx"):
            path = Path(name)
            try:
                if path.suffix.lower() in (*ARCHIVES,".imb"):
                    note=self.add_setup(path)
                    if self.start_page is not None and hasattr(self,"library_status"):
                        self.library_status.config(text=note)
                    self.notify(note,MINT)
                    continue
                if path.suffix.lower() in (".vaf",".xtf"):
                    if not self.store:
                        raise ValueError("DT and XT references need a local library.")
                    from model_archive import Archive
                    n=Archive(self.store.root).extra(path)
                    self.notify(f"{n} DT records saved in Tone Workshop." if n else
                                "XT image archived. Scan installed for Line 6 Edit names.",MINT)
                    continue
                if path.suffix.lower()==".syx":
                    companion = next((s.library for s in self.inputs.values() if isinstance(s,Catalog)
                                      and s.library and s.library.title in VERSIONS),None)
                    if companion is None:
                        candidate = next(iter(self.tmf_sources().values()),None)
                        if candidate:
                            companion = Library(candidate,False)
                    item = Vetta(path,companion).catalog()
                else:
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
                            if isinstance(old,Catalog) and old.title=="POD Farm" and not isinstance(item.library,Vetta):
                                self.inputs[path] = paired(old,item.library)
                selected = item
            except (ValueError, OSError) as exc:
                failures.append(f"{path.name} — {exc}")
        added = len(set(self.store.library)-before) if self.store else 0
        receipt = (f"Added {added} to library" if added else "Already in library") if self.store else "Imported"
        fresh = len(model_set(self.inputs.values())-existing)
        if self.store and selected and not fresh:
            receipt = "Already covered   ·   0 new models"
        if self.cache_errors:
            receipt = "Some copies failed"
            failures.extend(self.cache_errors)
        if selected and not self.bank:
            if self.start_page is not None and hasattr(self,"library_status"):
                self.library_status.config(text=receipt+"   ·   Open a target to choose a slot.")
            self.notify(receipt+"   ·   Open a target to choose a slot.",MINT)
        elif selected and self.store and not fresh:
            # Refresh source availability without moving the user's working selection.
            order = self.sort_order.get()
            current = self.source
            if isinstance(current,Catalog):
                current = self.inputs.get(current.path,current)
            self.list_sources(current)
            self.sort_order.set(order)
            self.notify(receipt,MINT)
        elif selected:
            self.list_sources(ALL if len(paths)>1 and isinstance(selected,Catalog) else selected)
            self.pick_source()
            self.notify(receipt+"   ·   "+self.status.cget("text"),MINT)
        if found:
            added=sum(found.values())
            note=f"Tone Library → NAM    /    {added} added    ·    {len(found)-added} already saved"
            self.notify(note,MINT)
            if self.start_page is not None and hasattr(self,"library_status"):
                self.library_status.config(text=note)
        if failures:
            self.inspect(failures, "Could not read these sources")
        return found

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
        self.accept_farm(item)

    def accept_farm(self,item,from_setup=False):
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
        item = self.store.snapshot(item) if from_setup else self.cache(item)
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

    def show_library(self):
        from model_shelf import Shelf
        try:
            return Shelf(self)
        except (ValueError, OSError, KeyError) as exc:
            return messagebox.showerror("Tone Workshop",str(exc),parent=self.root)

    def show_blocks(self,key=None):
        from model_tools import Blocks
        if self.bank and self.bank.blocks:
            return Blocks(self,key)
        if self.bank:
            messagebox.showinfo("Effects & cabs",self.bank.section_error,parent=self.root)

    def check_firmware(self):
        from firmware_review import show
        if self.bank:
            return show(self)

    def auto_place(self):
        from placement_ui import show
        return show(self)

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
        if self.bank:
            for key,restore in factory_restore.for_plan(self.bank,self.plan).items():
                if restore.aliases:
                    linked = ", ".join(str(self.bank.numbers[k]) for k in restore.aliases)
                    self.notify(f"Stock {self.bank.label(self.plan[key])}   ·   Slot {linked} retains its settings via a relocated chain. Offline trial.",AMBER)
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
        self.donor_rows = {}
        self.trial_keys = {}
        self.names_btn.pack_forget()
        self.fit_btn.pack_forget()
        if not self.bank or not self.source:
            self.source_count.config(text="")
            self.preview_amp()
            return
        combined = self.source == ALL
        catalog = isinstance(self.source,Catalog)
        if combined or (catalog and self.source.title=="POD Farm"):
            self.names_btn.pack(side="right",before=self.source_picker)
        self.fit_btn.pack(side="right",before=self.source_picker)
        query = self.query.get().casefold().strip()
        if query in {"nam",".nam","nam lab"}:
            self.source_count.config(text="Open NAM above" if hasattr(self,"hub") else "Open NAM Lab above")
            self.preview_amp()
            return
        target = self.slot+self.suffix
        sources = self.source_choices if combined else self.picker_groups[self.source_picker.current()]
        rows = [r for source in sources for r in collect(self,source)]
        if combined:
            rows = list(unique(rows,self.device,query))
        elif len(sources)>1:
            # A family view preserves the catalog identities including aliases.
            # Another copy of that family must never add or drop a named entry.
            rows = list({(r.key,r.name):r for r in reversed(rows)}.values())[::-1]
        if combined and not self.all_names.get() and not query:
            rows = [r for r in rows if r.key is not None]
        total = len(rows)
        order = self.sort_order.get()
        style = self.genre_filter.get()
        technical = self.technical.get()
        columns = ["Amp name"]
        if order=="Genre":
            columns.append("Genre")
        if technical or order in SORTS[3:]:
            columns.append("Bytes")
        if technical and order!="Genre":
            columns.append("DSP")
        self.donors.configure(displaycolumns=(*columns,"Fit"))
        rows.sort(key=lambda r:r.sort_key(order))
        current = None
        for i,r in enumerate(rows):
            category = genre(r.name)
            if query not in (r.search+" "+category).casefold():
                continue
            if style!="All genres" and category!=style:
                continue
            if self.fit.get() and r.issue:
                continue
            if r.key is None and (combined or r.origin.library) and not self.all_names.get() and not query:
                continue
            if combined:
                iid = "all-"+hashlib.sha256(repr(r.token or r.name).encode()).hexdigest()
            elif catalog:
                iid = "catalog-"+(r.key or r.name)
                if iid in self.donor_rows:
                    iid += "-"+str(i)
            else:
                iid = r.key
            if isinstance(r.origin,Catalog) and r.key:
                self.trial_keys[iid] = r.key
            if not catalog and self.plan.get(target,target)==r.ref:
                current = iid
            tags = ("alt",) if len(self.donor_rows)%2 else ()
            if not r.ref or (r.issue and isinstance(r.origin,Bank)):
                tags += ("blocked",)
            elif isinstance(r.origin,Catalog) and r.key not in NATIVE:
                tags += ("edited",)
            self.donor_rows[iid] = r
            size = f"{r.size:,}" if r.size is not None else chr(8212)
            self.donors.insert("", "end", iid=iid, values=(r.label,size,r.cost,category,r.status),tags=tags)
        shown = self.donors.get_children()
        self.source_count.config(text=f"{len(shown)}/{total} " + ("unique" if combined else "shown"))
        if shown:
            choice = old[0] if old and old[0] in shown else (current if current in shown else shown[0])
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
        draft = target in self.plan or (both and target+PRE in self.plan)
        can_restore = bool(slot and self.bank and target in self.bank.targets and not self.bank.is_stock)
        self.revert_btn.config(text="Discard edit" if draft else "Restore stock",
                               command=self.restore if draft else self.restore_stock,
                               state="normal" if slot and (draft or can_restore) else "disabled")
        self.assign_btn.config(text="Replace both" if both else "Replace preamp" if self.suffix else "Replace amp")
        self.assign_btn.config(state="disabled")
        self.find_btn.pack_forget()
        if not self.assign_btn.winfo_manager():
            self.assign_btn.pack(side="right", before=self.revert_btn)
        self.suggestion = None
        if self.query.get().casefold().strip() in {"nam",".nam","nam lab"}:
            self.preview.config(text="NAM Lab    /    24-bit simulator model",fg=MINT)
            self.capacity.config(text="Choose NAM above for saved models. HD firmware export unavailable." if hasattr(self,"hub") else "Click NAM Lab above. For the PC plug-in, use NAM Slot in Live Editor.",fg=SOFT)
            return
        row = self.donor_rows.get(selected[0]) if selected else None
        origin = row.origin if row else None
        if row and self.source == ALL:
            families = list(dict.fromkeys(s.split(" ")[0] if s.startswith(("Firehawk ","Vetta ","AMPLIFi ")) else s
                                          for s in row.source.split(" / ")))
            self.selection_label.config(text=self.selection_label.cget("text")+"    ·    "+" / ".join(families))
        if isinstance(origin,Catalog) and selected[0] in self.trial_keys:
            key = self.trial_keys[selected[0]]
            src = origin.library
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
                self.capacity.config(text=problem or "Uses the matching stock POD model from your library.",fg=AMBER)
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
            if not problem and not trial.preamp:
                from prox import prepare
                _,locations,adjusted = prepare(self.bank,target,self.bank.targets[target],trial)
                method = "Full-length route" if locations else "Native route"
                self.capacity.config(text=f"{method}   •   6 controls   •   {adjusted.size:,} bytes   •   Experimental",fg=AMBER)
                return
            if isinstance(src,Vetta) and not problem:
                self.capacity.config(text=("Vetta curves + "+src.template.title+" template. Experimental. Offline only."
                                     if key in VARIANTS else "Vetta catalog match. Uses "+src.template.title+" processing."),fg=AMBER)
                return
            info = " + POD Farm knob settings" if trial.tone else " amp data"
            if trial.grids and not problem:
                self.capacity.config(text=f"Grid trial   /   {trial.grids} expanded control grids   /   {trial.size:,} bytes. Knob response untested.",fg=AMBER)
                return
            self.capacity.config(text=problem or f"{src.title}{info}   •   {trial.size:,} bytes   •   Offline trial",fg=AMBER)
            return
        if isinstance(origin, Catalog):
            name = self.donors.item(selected[0], "values")[0] if selected else "No matching amps"
            self.preview.config(text=f"{name}   •   Catalog only")
            self.capacity.config(text="Name only. No Pro X conversion for this item.", fg=AMBER)
            return
        if self.bank and not self.picker_groups[self.source_picker.current()]:
            self.preview.config(text="No models loaded")
            self.capacity.config(text="Choose POD Farm to scan the installation." if self.source=="POD Farm" else
                                 "Use Add to library to choose a compatible firmware file.",fg=SOFT)
            return
        if not row or not self.slots.selection() or target not in self.bank.targets:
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
        source = row.key + self.suffix
        ref = row.ref
        free = self.bank.targets[target].capacity - origin.entries[source].size
        problem = self.problem(target, ref)
        fit = problem or f"{free:,} bytes spare"
        costs = self.bank.costs
        dsp = (f"HD500X reference DSP  {costs[target]:.1f} → {origin.costs[source]:.1f} / 88.4"
               if self.device == "HD500X" and target in costs and source in origin.costs else "DSP estimate unavailable")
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
        if self.drag and not self.donor_rows[self.drag].ref:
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

    def restore_stock(self):
        hd = self.hd_source()
        if not hd:
            return self.notify(f"Add the stock {self.device} 2.62 PHF to your library first.",AMBER)
        key = self.slot+self.suffix
        if key not in hd.targets:
            return self.notify("There is no matching stock slot.",AMBER)
        self.put(self.slot,self.slot,hd)

    def restore(self):
        self.put(self.slot, self.slot, self.bank)

    def put(self, slot, donor, origin=None):
        picked = origin is None
        if picked:
            row = self.donor_rows.get(donor)
            origin = row.origin if row else self.source
            if origin==ALL:
                return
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
            name = row.key if picked and row else donor
            source = self.bank.reference(origin, name + self.suffix)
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
        if picked and self.donors.exists(donor):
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
        if filename is None and path.suffix.lower() in (".syx", ".tmf", ".json"):
            return messagebox.showinfo("Choose a POD HD target",
                "Open your POD HD firmware first. Use Import firmware for SYX or TMF files or More → Open project for JSON files.",
                parent=self.root)
        if path.suffix.lower() == ".json" and self.bank is None and self.start_page is not None:
            return messagebox.showinfo("Open project", "Choose the project’s target firmware, then use More → Open project.",parent=self.root)
        if path.suffix.lower() == ".json":
            return self.load(path)
        if path.suffix.lower() in (".tmf",".syx") and self.store:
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
        if not self.store:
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

    def confirm_save(self,paths):
        from local_save import confirm
        return confirm(self.root,paths,self.store.root if self.store else None)

    def save(self):
        from local_save import write_files
        if not self.bank:
            return self.files()
        name = filedialog.asksaveasfilename(parent=self.root, title="Save project", defaultextension=".json",
                                            initialfile=MODELS[self.device][0]+"-amps.json",
                                            filetypes=[("Amp project", "*.json")], confirmoverwrite=False)
        if name:
            try:
                if Path(name).suffix.lower() != ".json":
                    raise ValueError("Choose a .json project filename.")
                if not write_files({Path(name):json.dumps(self.bank.project(self.plan), indent=2).encode()},self.confirm_save):
                    return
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
                            filetypes=[("Source firmware", "*.phf *.offline *.free *.tmf *.syx *.vaf *.xtf"), ("All files", "*")])
                plan = self.bank.load(Path(name), locate)
                if plan is None:
                    return
                for digest,item in self.bank.sources.items():
                    if isinstance(item,Library):
                        self.inputs[item.source] = item.catalog() if isinstance(item,Vetta) else tmf_catalog(item.source,item)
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

    def current_export(self):
        """A draft can be reused only while the exact exported file is still there."""
        record = self.last_export.get(self.device)
        if record and self.bank and (self.bank.digest,self.plan)==record[:2]:
            from firmware import read_image
            try:
                if hashlib.sha256(read_image(record[2])).hexdigest()==record[3]:
                    return record[2],record[3]
            except (ValueError,OSError):
                pass
        return None

    def export(self):
        if self.bank and self.bank.device=="HD Pro X":
            from pro_lcd import corrections
            fixes=corrections(self.bank,self.plan)
            if fixes:
                examples="\n".join(f"{self.bank.numbers[k]:02}   {self.bank.label(k)} → {self.bank.label(v)}"
                                    for k,v in list(fixes.items())[:5])
                decision=messagebox.askyesnocancel("Review amp names",
                    f"{len(fixes)} existing labels differ from recognized model data. Update them before export?\n\n"
                    +examples+"\n\nYes updates the draft. No keeps the labels. Cancel returns to the editor.",
                    parent=self.root,default="cancel")
                if decision is None:
                    return
                if decision:
                    from model_tools import apply
                    try:
                        apply(self,fixes)
                    except (ValueError,OSError) as exc:
                        return messagebox.showerror("Review amp names",str(exc),parent=self.root)
        name = filedialog.asksaveasfilename(parent=self.root, title=f"Export {self.device} — {getattr(self.bank,'display_name',self.bank.source.name)}",
                        initialfile=MODELS[self.device][0]+"-custom.phf.offline",
                        defaultextension=".phf.offline", filetypes=[("Offline preview","*.phf.offline"),("PHF file","*.phf")],
                        confirmoverwrite=False)
        if name:
            try:
                path = Path(name)
                report=self.bank.export(self.plan, path, approve=self.confirm_save)
                if report is None:
                    return
                self.saved[self.device] = self.plan.copy()
                self.last_export[self.device] = (self.bank.digest,self.plan.copy(),path,report["output_sha256"])
                if path.resolve()==self.bank.source.resolve():
                    self.open_firmware(path)
                moved=len(report.get("relocated_bytes_left",{}))
                checks=report.get("internal_checks")
                if checks and checks["status"]!="passed":
                    self.notify("Saved offline. "+checks["message"],AMBER)
                elif moved:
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
        return True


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
            self.help.config(text="Data match checks stock records and known imported models. A dash means no match or no standard slot. This list does not indicate device availability.")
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

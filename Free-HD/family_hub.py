"""One window, independent HD and DT drafts, and shared local source files."""
import sys
from pathlib import Path
import tkinter as tk
from tkinter import messagebox, filedialog
if not getattr(sys,"frozen",False):
    sys.path.append(str(Path(__file__).resolve().parents[1]/"DT-Studio"))

import dt_app, dt_bank, nam_library
from bank import Bank
from catalogs import Catalog
from tmf_names import VERSIONS
from studio_ui import BG, PANEL, EDGE, MINT, SOFT, INK, FONT, button, label
from model_shelf import Item, inventory, family
from model_archive import Archive
from amp_store import store_file


def canonical(name):
    return "".join(c for c in name.lower().removesuffix(" pre").replace(" (firehawk trial)","") if c.isalnum())


class Hub:
    def __init__(self,suite):
        self.s=suite
        self.e=suite.editor
        self.root=suite.root
        self.family="HD"
        self.dt_paused=False
        self.apps={}
        self.dt_role="builder"
        self.bar=tk.Frame(self.root,bg=PANEL,padx=14,pady=5)
        self.keys={}
        for k in ("DT","HD","Fi"):
            b=button(self.bar,"  "+k+"  ",lambda k=k:self.choose(k))
            b.pack(side="left",padx=(0,6))
            self.keys[k]=b
        self.hint=label(self.bar,"",SOFT,10)
        self.hint.pack(side="left",padx=10)
        button(self.bar,"Open firmware…",self.open_any).pack(side="right",padx=(6,0))
        self.role=button(self.bar,"DT Live",self.switch_role)
        self.fi=tk.Frame(self.root,bg=BG)
        self.e.hub=self
        self.e.nam_lab_btn.config(text="NAM")

    def choose(self,key):
        self.family=key
        self.s.tab(1)

    def open_any(self,path=None):
        name=path or filedialog.askopenfilename(parent=self.root,title="Open firmware",
            filetypes=[("DT, POD HD or Fi firmware","*.vaf *.phf *.tmf *.offline *.free"),("All files","*")])
        if not name:return
        path=Path(name)
        if path.suffix.lower()==".tmf":
            self.e.add_firmware([path])
            self.choose("Fi")
        elif path.suffix.lower()==".vaf" or path.name.lower().endswith(".vaf.offline"):
            raw=dt_bank.checked_read(path)
            pid=int.from_bytes(raw[28:32],"big")-0x150000
            if raw[:4]!=b"FORM" or not 0<=pid<len(dt_bank.PRODUCTS):
                raise ValueError("The firmware does not identify a supported DT chassis.")
            self.dt_role="builder"
            self.choose("DT")
            app=self.apps["builder"]
            previous=app.pid
            app.pid=pid
            try:
                if not app.load(path):app.pid=previous
            except Exception:
                app.pid=app.bank.pid if app.bank else previous
                raise
        else:
            self.choose("HD")
            self.e.open_firmware(path)

    def hide(self):
        self.bar.pack_forget()
        self.fi.pack_forget()
        for app in self.apps.values():
            if app.session and app.session.armed:
                app.session.armed=False
                if app.page=="live":app.redraw()
            app.win.pack_forget()

    def switch_role(self):
        self.dt_role="live" if self.dt_role=="builder" else "builder"
        self.choose("DT")

    def embedded(self,role):
        if role not in self.apps:
            frame=tk.Frame(self.root,bg=BG)
            app=dt_app.Studio(frame,role,host=self)
            self.apps[role]=app
        return self.apps[role]

    def show(self):
        key=self.family
        self.bar.pack(fill="x")
        for k,b in self.keys.items():b.config(bg=MINT if k==key else EDGE)
        self.hint.config(text={"HD":"POD HD    /    .phf","DT":"DT25  +  DT50    /    .vaf",
                               "Fi":"Firehawk  +  AMPLIFi    /    .tmf sources"}[key])
        self.role.pack_forget()
        if key=="DT":
            self.role.config(text="DT Live" if self.dt_role=="builder" else "DT Builder")
            self.role.pack(side="right")
            app=self.embedded(self.dt_role)
            if self.dt_role=="builder" and app.page=="craft" and app.step==0:
                self.index_models(app)
                app.nam_entries=nam_library.entries()
                app.library()
            frame=app.win
        elif key=="Fi":
            self.show_fi()
            frame=self.fi
        else:frame=self.e.start_page or self.e.workspace
        frame.pack(fill="both",expand=True)

    def open_voices(self,path,p):
        from simple_ui import fresh_path,bank_home
        import mixed_workspace as ws
        app=self.embedded("live")
        if app.scanning or app.finder:
            raise ValueError("Finish reading the DT first.")
        if app.changed() and not messagebox.askyesno("Open voice draft","Discard unsaved DT Live edits?",parent=self.root):return
        low=self.apps["builder"].step==2
        session=fresh_path(bank_home()/"Sessions",path.stem+(" Low" if low else " Normal"),".voices.json")
        ws.save_new(session,ws.encode(p.session(p.digest,low)))
        self.dt_paused=True
        app.pid=2
        app.offline_draft=True
        if not app.load(path,display=False,confirmed=True):return
        app.page="live"
        app.restore(session)
        self.dt_role="live"
        self.choose("DT")

    def shortcuts(self,event,action):
        if not self.s.active or self.family=="HD":return action()
        if self.family=="DT":
            a=self.apps[self.dt_role]
            if a.role=="builder":
                import builder_view
                if event=="o":builder_view.open_file(a)
                elif a.project and a.page=="craft":
                    if event=="s":a.quick_save()
                    elif event=="z":a.undo_step()
                    elif event=="f" and a.step==0:a.search.focus_set()
            elif a.bank and event in ("o","s"):
                (a.save if event=="s" else a.restore)()
        return "break"

    def shared_sources(self,paths):
        for obj in self.e.inputs.values():
            if isinstance(obj,Bank) and obj.digest==dt_bank.HD and obj.source.is_file():
                paths[1]=obj.source
            elif not paths[3] and isinstance(obj,Catalog) and obj.library and obj.library.title in VERSIONS:
                paths[3]=obj.path

    def remember_dt(self,path,bank):
        try:
            archive=Archive(self.e.store.root)
            store_file(archive.root/"Sources"/(bank.hash+".vaf"),bank.raw)
            archive.add(bank.title,path.name,bank.hash,[
                ("Preamp" if i<30 else "Amp",x.name.removesuffix(" Pre"),
                 f"{'Normal' if i<30 else 'Low volume'} {i%30+1:02} • {path.stem}",x.data+x.chain)
                for i,x in enumerate(bank.slots)])
        except (ValueError,OSError) as exc:
            messagebox.showwarning("Tone Library",f"The DT file opened, but its library copy failed. {exc}",parent=self.root)

    def extra_records(self):
        rows=nam_library.entries()
        for key,d in rows.items():
            yield Item("Amp",nam_library.display(d,rows),nam_library.FAMILY,d["cab"],6336,"NAM",key,None,key)
        if self.e.store:return
        seen=set()
        for app in self.apps.values():
            if app.bank and app.bank.hash not in seen:
                seen.add(app.bank.hash)
                for j,entry in enumerate(app.bank.slots):
                    yield Item("Preamp" if j<30 else "Amp",entry.name.removesuffix(" Pre"),app.bank.title,
                               f"DT slot {j%30+1:02}",entry.size,"Reference",str(entry.key))

    def index_models(self,app):
        # Keep references separate from usable donor records. Names never establish a match.
        inputs=list(self.e.inputs.values())
        archive=Archive(self.e.store.root) if self.e.store else None
        groups={}
        for x in inventory(inputs,archive):
            if x.kind not in ("Amp","Preamp"):continue
            title=family(x.source)
            idx=next((n for n,prefixes in [
                (4,("AMPLIFi","Firehawk")),(3,("POD Farm","GearBox")),
                (6,("Vetta","HD147")),(7,("Spider",)),(2,("HD","POD HD")),
                (1,("DT25","DT50"))] if title.startswith(prefixes)),8)
            k=canonical(x.name),idx
            if not k[0]:continue
            groups.setdefault(k,[x.name,set()])[1].add(title)
        app.shared_rows={}
        for (name,idx),(display,devices) in sorted(groups.items()):
            source={1:"DT",2:"HD",3:"Farm",4:"Fi",7:"Spider"}.get(idx,sorted(devices)[0])
            app.shared_rows[f"shared:{idx}:{name}"]=(display,source,", ".join(sorted(devices))+"   /   No DT import for this bank.",idx)

    def append_models(self,app):
        if app.filter.get()=="Fits slot" or app.kind==5:return
        t=app.library_tree
        seen={canonical(t.item(k,"values")[0]) for k in t.get_children()}
        query=app.search.get().casefold().strip()
        for k,(name,src,why,group) in app.shared_rows.items():
            n=canonical(name)
            if n in seen or app.kind not in (0,group) or query not in (name+" "+src+" "+why).casefold():continue
            t.insert("","end",iid=k,values=(name,src,"Library"),tags=("no",))
            seen.add(n)

    def show_fi(self):
        for w in self.fi.winfo_children():w.destroy()
        card=tk.Frame(self.fi,bg=PANEL,padx=32,pady=26)
        card.place(relx=.5,rely=.5,anchor="center",width=740)
        label(card,"Firehawk & AMPLIFi",INK,19,True).pack(fill="x")
        label(card,"Choose a source to browse its models. Fi firmware export is unavailable.",SOFT,11).pack(fill="x",pady=(5,20))
        for name in VERSIONS:
            row=tk.Frame(card,bg=PANEL,pady=9)
            row.pack(fill="x")
            x=next((c for c in self.e.inputs.values() if isinstance(c,Catalog) and c.library and c.library.title==name),None)
            label(row,name,INK,12,True).pack(side="left")
            if x:
                button(row,"Browse models",lambda n=name:self.browse(n)).pack(side="right")
                label(row,f"{len(x.names)} amps",MINT,10).pack(side="right",padx=14)
            else:
                button(row,"Add source…",lambda n=name:self.import_fi(n)).pack(side="right")
            tk.Frame(card,bg=EDGE,height=1).pack(fill="x")
        label(card,"AMPLIFi 30, 75, 150 and FX100 have no verified importer yet.",SOFT,10).pack(fill="x",pady=12)
        button(card,"+ Add .tmf files…",self.import_fi,True).pack(side="left")
        button(card,"Open HD Builder",lambda:self.choose("HD")).pack(side="right")

    def import_fi(self,name=None):
        paths=[self.e.paths[name]] if name in self.e.paths else filedialog.askopenfilenames(
            parent=self.root,title="Add Firehawk or AMPLIFi firmware",filetypes=[("Fi firmware","*.tmf")])
        if paths:
            self.e.add_firmware(paths)
            self.show_fi()

    def browse(self,name):
        shelf=self.e.show_library()
        if shelf:
            shelf.hide_unsupported.set(False)
            shelf.source.set(name)
            shelf.choose("Amp")
        return shelf

    def edit_nam(self,win,key=None):
        import dt_nam
        win.destroy()
        self.dt_role="builder"
        self.choose("DT")
        return dt_nam.show_lab(self.apps["builder"],key)

    def can_leave(self):
        if any(a.scanning or getattr(a,"writing_bank",False) for a in self.apps.values()):
            messagebox.showinfo("Free HD","Wait for the current DT operation to finish.",parent=self.root)
            return False
        return not any(a.changed() for a in self.apps.values()) or messagebox.askyesno(
            "Close Free HD","Discard unsaved DT edits?",parent=self.root)

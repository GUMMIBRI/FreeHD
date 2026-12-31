"""Free HD edits compatible POD HD images. The separate Stock tools utility verifies original copies."""
import os
from pathlib import Path
import subprocess
import tkinter as tk
from tkinter import filedialog, messagebox
from stock import MODELS, PACKS, AMPS, stock_file, check_image, export_stock, describe_file

BG, CARD, TEXT, MUTED, GOLD, BLUE = "#131719","#21272b","#f5f3ed","#b9c6cb","#f3be6b","#a1e4ce"
MANAGER = Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)"))/"Line6/Tools/Line 6 License Manager/L6LicenseManager.exe"

class Builder:
    def __init__(self, root):
        self.root=root
        root.title("POD HD   /   Stock builder")
        root.configure(bg=BG)
        root.resizable(True,True)
        self.model="HD Pro X"
        self.source=None
        self.active=False
        self.content=tk.Frame(root,bg=BG,padx=22,pady=14)
        self.content.pack(fill="both",expand=True)
        def row(host,bg=None,pad=0):
            frame=tk.Frame(host,bg=bg or host["bg"],padx=pad,pady=pad)
            frame.pack(fill="x",pady=4)
            return frame
        def label(host,text,color=TEXT,size=10,bold=False,**kw):
            l=tk.Label(host,text=text,fg=color,bg=host["bg"],font=("Segoe UI",size,"bold" if bold else "normal"),
                       justify="left",anchor="w",**kw)
            l.pack(fill="x",pady=1)
            return l
        def button(host,text,action,primary=False):
            bg=GOLD if primary else "#37444b"
            b=tk.Button(host,text=text,command=action,bg=bg,fg=BG if primary else TEXT,activebackground=BLUE,
                        activeforeground=BG,relief="flat",bd=0,padx=13,pady=6,font=("Segoe UI",10,"bold"),cursor="hand2",
                        disabledforeground="#8d979a",highlightthickness=0)
            b.pack(side="left",padx=(0,7))
            return b
        label(self.content,"POD HD     /     OFFLINE     /     2.62",GOLD,10,True)
        label(self.content,"Stock firmware builder",TEXT,20,True)
        devices=row(self.content)
        self.buttons={m:button(devices,m,lambda m=m:self.select(m)) for m in MODELS}
        self.snapshot=label(self.content,"",MUTED,10,wraplength=630)
        info=row(self.content,CARD,13)
        label(info,"HD model packs",TEXT,14,True)
        label(info,"Local file review only. Device licensing stays unchanged.",MUTED)
        bar=row(info)
        self.enable=button(bar,"Turn on HD check",self.turn_on,True)
        self.file=button(bar,"Choose CFG or AET",self.choose)
        self.file.config(state="disabled")
        self.result=label(info,"Off   ·   File review has not run.",GOLD,10,True,wraplength=605)
        self.lines=[]
        for pack,amp in zip(PACKS,AMPS):
            r=row(info)
            for txt,width,tint in [(pack,13,TEXT),(amp,18,MUTED),("",18,MUTED)]:
                l=tk.Label(r,text=txt,width=width,anchor="w",bg=CARD,fg=tint,font=("Segoe UI",10))
                l.pack(side="left")
            self.lines.append(l)
        label(info,"Reported CFG labels   ·   Hd1  Metal     /     Hd3  Bass     /     Hd2  Unconfirmed",MUTED,9,wraplength=605)
        self.manager=button(row(info),"Open Line 6 License Manager",self.open_manager)
        if not MANAGER.is_file():
            self.manager.config(state="disabled")
        stock=row(self.content,CARD,13)
        label(stock,"Main flash   /   Stock only",TEXT,14,True)
        label(stock,"Export requires an exact match to the original 2.62 image. No USB or device writes.",MUTED,9,wraplength=610)
        buttons=row(stock)
        button(buttons,"Choose PHF",self.pick)
        self.save=button(buttons,"Build stock copy",self.build)
        self.status=label(stock,"",BLUE,10,True,wraplength=605)
        self.select(self.model)

    def select(self,model):
        self.model=model
        for m,b in self.buttons.items():
            b.config(bg=BLUE if m==model else "#37444b",fg=BG if m==model else TEXT)
        pro=model=="HD Pro X"
        self.snapshot.config(text=("Dec 23, 2026   ·   Main flash 2.62   /   USB 1.04   ·   Saved Pro X observations" if pro
                                   else "HD500X   ·   No saved hardware reading. Firmware and USB versions unknown."))
        for l in self.lines:
            l.config(text="Absent in Edit" if pro else "No live check")
        self.attach(Path.home()/"Downloads"/stock_file(model))

    def attach(self,path):
        self.source=None
        self.save.config(state="disabled")
        try:
            check_image(self.model,path)
        except (OSError,ValueError) as exc:
            self.status.config(text=str(exc) if isinstance(exc,ValueError) else "Choose "+stock_file(self.model)+" to begin.")
            return
        self.source=Path(path)
        self.save.config(state="normal")
        self.status.config(text=self.source.name+"   ·   Original verified   ·   Byte-for-byte rebuild passed")

    def turn_on(self):
        self.active=True
        self.enable.config(text="HD check ON",state="disabled",bg=BLUE,disabledforeground=BG)
        self.file.config(state="normal")
        self.result.config(text="On   ·   Choose a file to identify its format. This check cannot activate packs.")
        self.choose()

    def choose(self):
        if not self.active:
            return
        path=filedialog.askopenfilename(title="Identify a local file",filetypes=[("Line 6 files","*.cfg *.aet")])
        if path:
            try:
                self.result.config(text=describe_file(path))
            except (OSError,ValueError) as exc:
                self.result.config(text=str(exc) if isinstance(exc,ValueError) else "File could not be read.")

    def open_manager(self):
        if not messagebox.askokcancel("Open Line 6 License Manager?",
            "This opens the installed legacy app separately. It may contact Line 6 or detect connected devices. No file will be passed to it."):
            return
        try:
            subprocess.Popen([str(MANAGER)],cwd=MANAGER.parent)
        except OSError:
            messagebox.showerror("License Manager","Could not open the installed application.")

    def pick(self):
        p=filedialog.askopenfilename(title="Choose "+stock_file(self.model),filetypes=[("Stock firmware","*.phf")])
        if p:
            self.attach(Path(p))

    def build(self):
        if not self.source:
            return
        p=filedialog.asksaveasfilename(title="Save a new, identical stock image",defaultextension=".phf",
                initialfile=stock_file(self.model).replace(".phf","-stock-copy.phf"),filetypes=[("Main firmware","*.phf")],confirmoverwrite=False)
        if p:
            try:
                if Path(p).suffix.lower()!=".phf":
                    raise ValueError("Choose a new filename ending in .phf.")
                export_stock(self.model,self.source,p)
                self.status.config(text="Verified stock copy saved   ·   "+Path(p).name)
            except FileExistsError:
                self.status.config(text="File already exists. Choose a new name. Nothing was replaced.")
            except (ValueError,OSError) as exc:
                self.status.config(text=str(exc))

if __name__=="__main__":
    import sys
    if sys.argv[1:2]==["--test-usb-capture"]:
        # Packaged, file-only regression check. Exit before starting the editor.
        from prox_usb import restore, validated_body
        if len(sys.argv)!=3:
            raise SystemExit(2)
        try:
            with Path(sys.argv[2]).open("rb") as source:
                payload=source.read(1048577)
            if len(payload)>1048576:
                raise ValueError("Capture too large.")
            from capture_review import save_preset
            from tempfile import TemporaryDirectory
            cap=restore(payload)
            with TemporaryDirectory() as tmp:
                dest=Path(tmp)/"recovered.pxe"
                if not save_preset(cap,dest) or dest.read_bytes()[40:]!=validated_body(cap):
                    raise ValueError("Recovery verification failed.")
        except (ValueError,OSError):
            raise SystemExit(3)
        raise SystemExit(0)
    from slot_editor import Editor
    root=tk.Tk()
    testing = any(x in sys.argv for x in ("--self-test","--test-import","--test-studio","--test-vetta"))
    if testing:
        root.withdraw()
    from bank import APP, PRE
    editor=Editor(root, Builder, library_dir=None if testing else APP/"Library", choose_target=not testing)
    if "--test-vetta" in sys.argv:
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from bank import Bank
        import prox
        from vetta import VARIANTS
        editor.select("HD Pro X")
        files = list((Path.home()/"Downloads"/"Vetta 2.50").glob("Vetta_*_2_50_firmware.syx"))
        assert len(files)==2
        def fail(lines,title):
            raise ValueError(str(lines))
        editor.inspect = fail
        editor.add_firmware([editor.paths["AMPLIFi TT 2.61"],*files])
        root.update()
        for slot,key in zip(("Tweed B-Man Nrm","Class A-30TB"),VARIANTS):
            editor.slot = slot
            editor.refresh()
            matches = [iid for iid,r in editor.donor_rows.items() if r.key==key]
            assert len(matches)==1
            editor.donors.selection_set(matches[0])
            editor.assign()
            root.update()
        with TemporaryDirectory() as folder:
            dest = Path(folder)/"Vetta.phf.offline"
            editor.bank.export(editor.plan,dest)
            result = Bank(None,dest)
            for slot,key in zip(("Tweed B-Man Nrm","Class A-30TB"),VARIANTS):
                assert prox.recognized(result,result.entries[slot])==key
        root.destroy()
    elif "--test-studio" in sys.argv:
        from studio import Studio
        from tempfile import TemporaryDirectory
        from model_map import read_tones
        s=Studio(root,editor,offline=True)
        root.update()
        # Also exercise the packaged DT resources and family switch without a driver.
        s.hub.choose("DT")
        dt=s.hub.apps["builder"]
        assert len(dt.products)==5 and not dt.session
        from dt_bank import find_file
        vaf=find_file("A25_HD_2.00.vaf")
        if vaf:
            s.hub.open_any(vaf)
            assert dt.bank.pid==2 and len(dt.bank.slots)==60
            dt.tab(5)
            assert len(dt.library_tree.get_children())==len(dt.nam_entries)
            import builder_view
            dlg=builder_view.chamber_dialog(dt)
            dlg.options[0,"resonance"].invoke()
            assert dlg.options[1,"before"]["state"]=="disabled"
            dlg.apply_button.invoke()
            assert dt.project.chamber=="resonance-after"
            assert dt.project.result({})[1]["chamber"]["placement"]=="after"
            dt.undo_step()
            assert dt.project.chamber=="chamber"
        s.hub.choose("Fi")
        s.tab(0)
        root.update()
        rig=s.live.rig
        assert rig and len(rig.bank.blocks)==137
        assert rig.labels[4:8]==["L6LINK <-> DT","Variax","User 1","User 2"]
        assert len(rig.tones)==512 and len(rig.labels)==8
        s.live.select(0)
        s.live.choose_type(True)
        assert len(s.live.model_picker["values"])==42
        s.live.select(4)
        rig.move(4,5)
        s.live.undo()
        import dt_view
        dialog=dt_view.show(s.live)
        if dt_view.known():
            assert all(len(t.get_children())==15 for t in dialog.tables)
        dialog.destroy()
        before=rig.data
        s.live.put_loop(4)
        assert rig.find_loop()==4
        s.live.route_to(2)
        s.live.route_to(6)
        assert rig.find_loop() is None
        s.live.paste(4,rig.tray[0])
        assert rig.find_loop()==4
        while rig.history and rig.data!=before:
            s.live.undo()
        assert before==rig.data
        with TemporaryDirectory() as d:
            dest=Path(d)/("set.pxs" if rig.device=="HD Pro X" else "set.5xs")
            s.live.cab_switch.invoke()
            assert rig.cabs_off
            rig.save(dest,True)
            assert len(read_tones(dest,rig.device))==64
            data=dest.read_bytes()
            assert all(data[96+4136*n+p:100+4136*n+p]==bytes.fromhex("0107ffff")
                       for n in range(64) for p in (552,808))
            s.live.cab_switch.invoke()
        s.transfer()
        root.update()
        assert editor.bank.digest==rig.bank.digest
        from firmware_review import review
        verified=review(editor.bank,{})
        assert len(verified.rows)==91 and verified.presets==512 and verified.unresolved==0
        editor.check_firmware().destroy()
        library=editor.show_library()
        import nam_library
        library.choose("NAM")
        assert len(library.rows)==len(nam_library.entries())
        assert all(x[0].status=="NAM" and not x[0].donor for x in library.rows)
        library.choose("Cab")
        assert len(library.rows)>=21
        library.choose("Effect")
        library.query.set("Screamer")
        root.update()
        assert library.item.name=="Screamer" and library.options
        library.win.destroy()
        panel=editor.show_panel()
        if rig.device=="HD Pro X":
            assert panel.font and len(panel.screens)==2
        panel.win.destroy()
        popup=editor.show_blocks()
        popup.mode(1)
        assert len(popup.dest.get_children())==21
        popup.win.destroy()
        root.destroy()
    elif "--test-import" in sys.argv:
        from catalogs import tmf_catalog
        editor.select("HD Pro X")
        root.update()
        for version,key in (("Firehawk 1500 1.30","MississippiCriminal"),
                            ("Firehawk FX 1.30","Line6ChemicalX"),("AMPLIFi TT 2.61","DeitySon")):
            catalog=tmf_catalog(editor.paths[version])
            assert len(catalog.names)==(83 if version.startswith("AMPLIFi") else 112)
            src=catalog.library
            editor.bank.add_source(src)
            trial=editor.bank.reference(src,key)
            plan={"Class A-30TB":trial}
            if key=="MississippiCriminal":
                plan["Class A-30TB Pre"]=trial+PRE
            _,report=editor.bank.assemble(plan)
            if key=="MississippiCriminal":
                assert report["changes"][1]["amp"]=="Mississippi Criminal Pre"
                assert len(report["relocated_bytes_left"])==50
            change=report["changes"][0]
            if change.get("routing_copies")!=2 or change["amp"]!=src.entries[key].name:
                raise SystemExit(3)
        root.destroy()
    elif testing:
        for device in MODELS:
            editor.select(device)
            root.update()
            if not editor.bank or len(editor.slots.get_children()) != 91 or len(editor.donors.get_children()) != 50:
                raise SystemExit(2)
            editor.modes[PRE].invoke()
            root.update()
            if len(editor.donors.get_children()) != 41 or not editor.donors.exists("PV Panama"):
                raise SystemExit(4)
            editor.modes[""].invoke()
            editor.put("Tweed B-Man Nrm", "Bomber Uber")
            editor.put("BF 'Lux Vib", "PV Panama")
            if editor.plan.get("BF 'Lux Vib") != "PV Panama":
                raise SystemExit(5)
            editor.bank.assemble(editor.plan)
        root.destroy()
    else:
        from studio import Studio
        profile=next((arg for arg in sys.argv[1:] if not arg.startswith("--")),None)
        studio=Studio(root,editor,profile,offline="--offline" in sys.argv)
        if "--builder" in sys.argv:
            studio.tab(1)
        root.mainloop()


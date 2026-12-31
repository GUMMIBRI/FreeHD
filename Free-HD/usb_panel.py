"""Integrated POD HD Pro X reader. No audio, preset sends or driver setup."""
import copy
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import messagebox, filedialog

from studio_ui import label, button, tree, BG, PANEL, INK, SOFT, AMBER, MINT
from pod_link import address
import prox_usb
import win_prox
import capture_review
from dt_power import preset_summary,CLEAR

def show(live):
    watch=getattr(getattr(live,"suite",None),"watch",None)
    if watch and watch.busy:
        watch.stop()
        live.status.config(text="USB diagnostics paused Follow. Your draft is unchanged.",fg=SOFT)
    panel=getattr(live,"usb_panel",None)
    if panel:
        panel.win.lift()
        return panel
    live.usb_panel=Panel(live)
    return live.usb_panel

class Panel:
    def __init__(self,live):
        self.live=live
        self.busy=False
        self.cap=self.body=None
        self.win=w=tk.Toplevel(live.root,bg=BG,padx=18,pady=14)
        w.title("Free HD USB   /   POD HD Pro X")
        w.transient(live.root)
        w.protocol("WM_DELETE_WINDOW",self.close)
        w.bind("<Escape>",lambda e:self.close())
        w.resizable(False,False)
        def row(bg=BG):
            f=tk.Frame(w,bg=bg)
            f.pack(fill="x",pady=4)
            return f
        r=row()
        label(r,"Free HD USB",INK,16,True).pack(side="left")
        label(r,"POD HD PRO X     /     READ ONLY",MINT,10,True).pack(side="right")
        self.status=label(w,"",SOFT,10,wraplength=620,justify="left")
        self.status.pack(fill="x",pady=(4,9))
        r=row()
        self.read=button(r,"Read POD",self.start,True)
        self.read.pack(side="left")
        self.scan=button(r,"Check USB",self.refresh)
        self.scan.pack(side="left",padx=6)
        self.load=button(r,"Open capture",self.open_file)
        self.load.pack(side="right")
        self.save=button(r,"Save capture",self.save_file)
        self.save.pack(side="right",padx=6)
        box=row(PANEL)
        self.origin=label(box,"",MINT,10,True)
        self.title=label(box,"",INK,14,True)
        self.blocks=label(box,"",INK,10,wraplength=590,justify="left")
        self.note=label(box,"",SOFT,10,wraplength=590,justify="left")
        for item in [self.origin,self.title,self.blocks,self.note]:
            item.pack(fill="x",padx=14,pady=6)
        self.hint=label(w,"",SOFT,10,wraplength=620,justify="left")
        self.hint.pack(fill="x",pady=6)
        r=row()
        self.export=button(r,"Save preset…",self.export_preset,True)
        self.export.pack(side="left")
        self.diff=button(r,"Compare",self.compare)
        self.diff.pack(side="left",padx=6)
        self.copy=button(r,"Copy to local slot",self.apply)
        self.copy.pack(side="left")
        self.edit=button(r,"Show in Live",self.view)
        self.edit.pack(side="left",padx=6)
        self.exit=button(r,"Close",self.close)
        self.exit.pack(side="right")
        self.refresh(scan=False)
        watch=getattr(getattr(live,"suite",None),"watch",None)
        if watch and watch.cap:
            self.render(watch.cap,"LAST VERIFIED READ")
            self.status.config(text="Two matching reads. Review before copying into your local slot.")
        w.update_idletasks()
        w.geometry(f"660x{max(421,w.winfo_reqheight()+34)}+{max(0,live.root.winfo_rootx()+60)}+{max(0,live.root.winfo_rooty()+60)}")
        if w.winfo_viewable():w.grab_set()

    def mapped(self):
        return self.live.rig and self.live.rig.device=="HD Pro X"

    def refresh(self,scan=True):
        self.cap=self.body=None
        self.diff.config(state="disabled")
        self.export.config(state="disabled")
        self.origin.config(text="ACTIVE PRESET")
        self.title.config(text="Waiting for a reading")
        self.blocks.config(text="Read the current setlist, preset, amps, cabs and effects.")
        self.note.config(text="Your local edits stay in place until you choose to copy a preset.")
        self.hint.config(text="Open the matching Pro X firmware in Live Editor for custom names." if not self.mapped()
                         else "Names come from "+self.live.rig.profile.path.name+". Check that this matches the POD.")
        self.copy.config(state="disabled")
        self.save.config(state="disabled")
        self.edit.config(state="disabled")
        self.scan.config(state="normal")
        self.load.config(state="normal")
        self.exit.config(text="Close")
        if not scan:
            self.status.config(text="Offline    /    Open a capture or choose Check USB to check the driver.",fg=SOFT)
            self.read.config(state="disabled")
            self.blocks.config(text="Open a saved .gbci capture to inspect the preset or save it as a Pro X .pxe file.")
            self.note.config(text="No hardware access is needed for saved captures.")
            return
        try:
            win_prox.identify()
        except (ValueError,OSError) as exc:
            self.status.config(text=str(exc),fg=AMBER)
            self.read.config(state="disabled")
            self.blocks.config(text="You can still open a saved Free HD USB capture (.gbci).")
            self.note.config(text="Check USB inspects Windows only. Free HD never installs drivers or starts audio.")
        else:
            self.status.config(text="WinUSB detected. Read POD checks the control interface and reads the preset twice.",fg=INK)
            self.read.config(state="normal")

    def view(self):
        if not self.body or self.busy or not self.mapped():return
        if not self.live.show_received(self.cap):
            self.status.config(text="Save the edited POD copy or return to local first.",fg=AMBER)
            return
        if self.origin["text"].startswith("SAVED CAPTURE"):
            self.live.source_title.config(text="Capture   /   "+self.live.rig.pod_address)
            self.live.status.config(text="Saved capture. No USB read was performed.",fg=SOFT)
        self.close()

    def start(self):
        if self.busy:return
        watch=getattr(getattr(self.live,"suite",None),"watch",None)
        if watch and watch.busy:
            self.status.config(text="The previous USB read is finishing. Try again in a moment.")
            return
        self.refresh()
        if self.read["state"]=="disabled":return
        self.busy=True
        self.stop=stop=threading.Event()
        self.out=out=queue.Queue()
        for b in (self.scan,self.read,self.load,self.edit):b.config(state="disabled")
        self.exit.config(text="Cancel")
        self.status.config(text="Reading the POD. Leave the selected preset and controls still.")
        def work():
            try:
                with win_prox.WinUSB() as io:
                    cap=prox_usb.Reader(io,stop.is_set).capture()
                out.put(cap)
            except Exception as e:
                out.put(str(e) or type(e).__name__)
        threading.Thread(target=work,daemon=True).start()
        self.win.after(60,self.poll)

    def poll(self):
        try:result=self.out.get_nowait()
        except queue.Empty:
            self.win.after(60,self.poll)
            return
        self.busy=False
        if self.stop.is_set():
            self.close()
            return
        self.refresh()
        if isinstance(result,str):
            self.status.config(text="Read stopped. "+result,fg=AMBER)
        else:
            self.status.config(text="Snapshot verified. Choose Show in Live to view this preset in the editor.",fg=INK)
            self.render(result,"POD SNAPSHOT")
            watch=getattr(getattr(self.live,"suite",None),"watch",None)
            if watch and self.body:
                watch.cap=result
                watch.status(True)

    def render(self,cap,source):
        self.cap=cap
        self.body=None
        self.copy.config(state="disabled")
        self.diff.config(state="disabled")
        self.export.config(state="disabled")
        self.save.config(state="normal")
        s=cap.selection
        bank=s.names.get(s.bank) or f"Setlist {s.bank+1}"
        self.origin.config(text=f"{source}    /    {bank}    /    {address(s.preset)}")
        self.title.config(text=s.tone or "Unnamed preset")
        self.blocks.config(text="Preset data unavailable")
        self.hint.config(text="Keep the original capture for later inspection.")
        try:
            self.body=prox_usb.validated_body(cap)
        except ValueError as exc:
            self.note.config(text=str(exc))
        else:
            self.export.config(state="normal")
            self.hint.config(text="Save preset writes the captured sound unchanged, including its cab choices. No local slot is replaced.")
            if not self.mapped():
                self.blocks.config(text="\n".join("DT preset "+side+"    "+preset_summary(self.body,i) for i,side in enumerate("AB")))
                self.note.config(text="Open the matching Pro X firmware in Live Editor and reopen this capture to see model names and compare.")
            else:
                r=copy.copy(self.live.rig)
                r.tones=[self.body]
                r.index=0
                lines=[]
                for i,side in enumerate("AB"):
                    lines.append(f"{side}     {r.name(i)}    /    {r.name(i+2)}")
                    lines.append("       DT preset    "+preset_summary(self.body,i))
                self.blocks.config(text="\n".join(lines))
                fx=[r.name(i) for i in range(4,12) if r.code(i)&65535!=65535]
                self.note.config(text="FX     "+("   /   ".join(fx) or "Empty"))
                self.edit.config(state="normal")
                self.copy.config(state="disabled" if self.live.local is not None else "normal")
                self.diff.config(state="normal")
                dest=self.live.rig
                slot=getattr(dest,"pod_address",address(dest.index%64))
                self.hint.config(text=f"Names from {dest.profile.path.name}. Show in Live keeps {dest.labels[dest.index//64]} {slot} separate from this read.")
        self.win.update_idletasks()
        self.win.geometry(f"660x{max(421,self.win.winfo_reqheight()+10)}")

    def export_preset(self):
        if self.body is None or self.busy:return
        name="Pro X "+address(self.cap.selection.preset)+".pxe"
        path=filedialog.asksaveasfilename(parent=self.win,title="Save captured Pro X preset",
            defaultextension=".pxe",filetypes=[("Pro X preset","*.pxe")],initialfile=name,confirmoverwrite=False)
        if not path:return
        try:
            if capture_review.save_preset(self.cap,path,self.live.suite.editor.confirm_save):
                self.status.config(text="Verified preset saved    /    "+Path(path).name,fg=MINT)
        except (OSError,ValueError) as exc:
            self.status.config(text=str(exc),fg=AMBER)

    def compare(self):
        if self.body is None or self.busy or not self.mapped():return
        r=self.live.rig
        rows=capture_review.compare(r,self.body)
        changes=[row for row in rows if row.changed]
        w=tk.Toplevel(self.win,bg=BG,padx=16,pady=14)
        w.title("Free HD   /   Compare presets")
        w.transient(self.win)
        w.geometry(f"{min(880,w.winfo_screenwidth()-40)}x{min(610,w.winfo_screenheight()-100)}")
        w.minsize(705,380)
        w.grab_set()
        head=tk.Frame(w,bg=BG)
        head.pack(fill="x",pady=(0,6))
        label(head,"Compare presets",INK,15,True).pack(side="left")
        button(head,"Close",w.destroy).pack(side="right")
        title=(f"{len(changes)} differences" if len(changes)!=1 else "1 difference") if changes else "Identical preset data"
        where="POD copy " if hasattr(r,"pod_address") else "Local "
        slot=getattr(r,"pod_address",address(r.index%64))
        label(w,title+"    /    "+where+r.labels[r.index//64]+" "+slot+"    /    "+self.origin["text"],MINT,10,True,wraplength=665).pack(fill="x")
        hint=label(w,"Local shows the draft before export. All cabs off and separate DT MIDI choices are excluded.",SOFT,10,wraplength=650,justify="left")
        hint.pack(side="bottom",fill="x",pady=(8,0))
        table=tree(w,("Block","Setting","Local draft","Capture"),(85,155,205,205))
        w.table=table
        only=tk.BooleanVar(w,bool(changes))
        def fill():
            table.delete(*table.get_children())
            for i,item in enumerate(changes if only.get() else rows):
                table.insert("","end",values=(item.section,item.setting,item.local,item.captured),
                             tags=("edited" if item.changed else "alt" if i%2 else "",))
        def explain(event):
            if not table.selection():return
            section,field,a,b=table.item(table.selection()[0],"values")
            hint.config(text=(f"{section}    /    {field}    ·    Draft   {a}    /    Capture   {b}" if a else
                       f"{section}    /    {b} outside comparable controls. Save preset preserves those bytes."))
        table.bind("<<TreeviewSelect>>",explain)
        toggle=tk.Checkbutton(head,text="Differences only",variable=only,command=fill,bg=BG,fg=INK,selectcolor=PANEL,activebackground=BG,activeforeground=MINT)
        toggle.pack(side="right",padx=10)
        if not changes:toggle.config(state="disabled")
        fill()
        def restore_grab(e):
            if e.widget==w and self.win.winfo_exists():self.win.grab_set()
        w.bind("<Destroy>",restore_grab)
        w.bind("<Escape>",lambda e:w.destroy())
        return w

    def apply(self):
        live=self.live
        if self.body is None or not self.mapped() or not live.commit():return
        r=live.rig
        dest=f"{r.labels[r.index//64]} {address(r.index%64)}"
        note="\nThis also clears local DT MIDI choices for the slot." if r.dt_rows[r.index]!=CLEAR else ""
        if not messagebox.askokcancel("Copy to local slot",f"Replace {dest} in the editor with this snapshot? The POD stays unchanged."+note,parent=self.win):return
        r.change(self.body,CLEAR)
        live.choose(r.index,True)
        live.status.config(text=f"Copied to {dest} locally. Use Undo to restore it or Save preset to keep a file.",fg=MINT)
        self.close()

    def open_file(self):
        path=filedialog.askopenfilename(parent=self.win,filetypes=[("Free HD USB capture","*.gbci")])
        if not path:return
        self.refresh(scan=False)
        try:
            with Path(path).open('rb') as f:
                data=f.read(1048577)
            if len(data)>1048576:raise ValueError("Capture exceeds 1 MB.")
            self.render(prox_usb.restore(data),"SAVED CAPTURE")
            self.status.config(text="Offline    /    Two matching preset reads in this file. No device opened.",fg=SOFT)
        except (OSError,ValueError,TimeoutError) as e:
            self.status.config(text=str(e),fg=AMBER)

    def save_file(self):
        if not self.cap:return
        path=filedialog.asksaveasfilename(parent=self.win,defaultextension=".gbci",filetypes=[("Free HD USB capture","*.gbci")])
        if path:
            try:
                with Path(path).open("xb") as f:f.write(self.cap.inbound)
                self.status.config(text="Capture saved locally.",fg=INK)
            except FileExistsError:self.status.config(text="Choose a new name to preserve your earlier capture.",fg=AMBER)
            except OSError as e:self.status.config(text=str(e),fg=AMBER)

    def close(self):
        if self.busy:
            self.stop.set()
            self.status.config(text="Waiting for the current USB request to finish.")
            return
        self.live.usb_panel=None
        self.win.destroy()

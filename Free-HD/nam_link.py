"""PC-side model bindings. Firmware and preset bytes are never changed here."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

from rig_data import offset
from nam_record import FAVORITES, LIMIT, capture

SCHEMA = "freehd-nam/1"
def write_local(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
        except BaseException:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


class Bindings:
    def __init__(self, root=None):
        self.root = Path(root) if root else Path(os.environ.get("LOCALAPPDATA",Path.home()))/"FreeHD/NAM"
        self.sent = {}
        self.enabled = root is not None or not any(arg.startswith("--test") or arg=="--self-test" for arg in sys.argv)

    def key(self, r, i):
        if i not in (0,1) or r.code(i) not in r.amp_keys:
            return None
        return self.root/"bindings"/r.bank.digest/f"{r.code(i):08x}.json"

    def read(self,r,i):
        key = self.key(r,i)
        if key is None or not key.exists():
            return {}
        try:
            row = json.loads(key.read_bytes())
            if (row.get("schema")==SCHEMA and row["firmware"]==r.bank.digest
                    and row["id"]==r.code(i) and row["mode"] in ("full","lite") and isinstance(row["name"],str)):
                return row
        except (ValueError, KeyError, AttributeError, TypeError):
            pass
        return {}

    def bind(self,r,i,path,mode):
        key = self.key(r,i)
        if not key:
            raise ValueError("Select an amp first.")
        raw, name, cab, lite = capture(path)
        if mode not in ("full","lite") or (mode=="lite" and not lite):
            raise ValueError("Lite needs the 1,871-weight A2 profile. Try Full.")
        digest = hashlib.sha256(raw).hexdigest()
        row = dict(schema=SCHEMA,firmware=r.bank.digest,id=r.code(i),name=name,cab=cab,
                   mode=mode,sha256=digest,slot=f"{r.bank.numbers[r.amp_keys[r.code(i)]]:02}  {r.name(i)}")
        write_local(self.root/(digest+".nam"),raw)
        write_local(key,json.dumps(row,ensure_ascii=False).encode())
        self.publish(r)

    def clear(self,r,i):
        key=self.key(r,i)
        if key:
            key.unlink(missing_ok=True)
        self.publish(r)

    def publish(self,r):
        if not self.enabled or not self.root.is_dir():
            return
        for i,side in enumerate("AB"):
            row = self.read(r,i)
            data = json.dumps(dict(row,schema=SCHEMA,active=bool(row and r.data[offset(i)+8]==1)),
                              ensure_ascii=False).encode()
            if self.sent.get(i)!=data:
                write_local(self.root/(side+".json"),data)
                self.sent[i]=data


def show(live,i):
    import tkinter as tk
    from tkinter import filedialog,messagebox
    from studio_ui import label,button,BG,PANEL,INK,SOFT,MINT,FONT
    r,b=live.rig,live.nam
    win=tk.Toplevel(live.root,bg=BG)
    win.title("Free HD   /   NAM Slot")
    win.transient(live.root)
    win.resizable(False,False)
    win.grab_set()
    box=tk.Frame(win,bg=BG,padx=22,pady=18)
    box.pack()
    row=b.read(r,i)
    slot=r.bank.numbers[r.amp_keys[r.code(i)]]
    label(box,f"AMP {'AB'[i]}    /    SLOT {slot:02}    /    {r.name(i)}",MINT,12,True).pack(fill="x")
    label(box,"Play this slot through Free HD NAM Slot in your DAW.",INK,11).pack(fill="x",pady=(7,0))
    label(box,"All presets using this model in this firmware share the choice.\nThe POD, preset file and firmware stay unchanged.",SOFT).pack(fill="x",pady=(3,12))
    files=[]
    listing=tk.Listbox(box,font=(FONT,11),width=52,height=8,bg=PANEL,fg=INK,
                        selectbackground=MINT,selectforeground=BG,highlightthickness=0,
                        exportselection=False,bd=0,activestyle="none")
    listing.pack(fill="x")
    hashes={}
    def add(path,title=None):
        raw,name,cab,lite=capture(path)
        key=hashlib.sha256(raw).hexdigest()
        if key in hashes:return hashes[key]
        hashes[key]=len(files)
        files.append(path)
        listing.insert("end","  "+(title or name)+("   /   includes cab" if cab else ""))
        if key==row.get("sha256"):
            listing.selection_clear(0,"end")
            listing.selection_set("end")
        return hashes[key]
    if hasattr(getattr(live,"suite",None),"hub"):
        import nam_library
        for key,d in nam_library.entries().items():
            try:
                _,path=nam_library.read(key,verify=True)
                add(path,d["name"]+"   /   NAM library")
            except (ValueError,OSError,TypeError,KeyError,AttributeError,IndexError,RecursionError):
                continue
    for path in sorted(FAVORITES.rglob("*.nam")) if FAVORITES.is_dir() else []:
        try:
            add(path)
        except (ValueError,OSError,TypeError,KeyError,AttributeError,IndexError,RecursionError):
            continue
    if files and not listing.curselection() and not row:
        listing.selection_set(0)
    def browse():
        path=filedialog.askopenfilename(parent=win,title="Choose a 48 kHz capture",filetypes=[("NAM models","*.nam")])
        if not path:
            return
        try:
            index=add(Path(path))
            listing.selection_clear(0,"end")
            listing.selection_set(index)
            listing.see(index)
        except Exception as exc:
            messagebox.showerror("Capture unavailable",str(exc),parent=win)
    lite=tk.BooleanVar(win,value=row.get("mode")=="lite")
    tk.Checkbutton(box,variable=lite,text="Use compact A2 network",font=(FONT,10),bg=BG,fg=INK,
                   activebackground=BG,activeforeground=INK,selectcolor=PANEL).pack(anchor="w",pady=6)
    label(box,"Current    /    "+row.get("name","No capture"),SOFT,wraplength=430).pack(fill="x")
    label(box,"48 kHz   /   Plug-in reads the left input. Bypassed or empty slots mute.",SOFT,9).pack(fill="x",pady=(3,12))
    actions=tk.Frame(box,bg=BG)
    actions.pack(fill="x")
    def save(remove=False):
        try:
            if remove:
                b.clear(r,i)
            else:
                if not listing.curselection():
                    raise ValueError("Choose a capture from the list or browse for a .nam file.")
                b.bind(r,i,files[listing.curselection()[0]],"lite" if lite.get() else "full")
        except Exception as exc:
            return messagebox.showerror("NAM Slot",str(exc),parent=win)
        win.destroy()
        live.select(i)
    button(actions,"Browse...",browse).pack(side="left")
    if row:
        button(actions,"Unlink",lambda:save(True)).pack(side="left",padx=6)
    button(actions,"Assign to slot",save,True).pack(side="right")
    return win

"""Free HD Patch Editor. Local patch files and a profile-specific Line 6 Edit launcher."""
from pathlib import Path
import sys
import subprocess
import live_names
from xml.etree.ElementTree import ParseError
import tkinter as tk
from tkinter import filedialog, ttk, messagebox
from studio_ui import BG, PANEL, INK, SOFT, ROW, BLUE, EDGE, MINT, AMBER, FONT, label, button, tree, brand
from patch_book import Profile, Book, PARAMS, word


def strip(parent, color=PANEL, **kw):
    line = tk.Frame(parent,bg=color,**kw)
    line.pack(fill="x")
    return line


class Editor:
    def __init__(self,root):
        self.root = root
        self.profile = self.book = self.index = None
        self.slots = False
        self.dirty = False
        self.loading = False
        root.configure(bg=BG)
        root.title("Free HD   /   Patch Editor")
        root.minsize(936,650)
        root.geometry(f"{min(1140,root.winfo_screenwidth()-36)}x{min(770,root.winfo_screenheight()-82)}")
        root.protocol("WM_DELETE_WINDOW",self.close)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure("Treeview",font=(FONT,10),background=PANEL,fieldbackground=PANEL,
                        foreground=INK,rowheight=32,borderwidth=0)
        style.map("Treeview",background=[("selected",BLUE)],foreground=[("selected",MINT)])
        style.configure("Treeview.Heading",font=(FONT,9,"bold"),background=ROW,foreground=SOFT,
                        padding=(2,6),borderwidth=0)
        style.configure("TCombobox",padding=(6,4),arrowsize=14,bordercolor=EDGE)
        style.map("TCombobox",fieldbackground=[("readonly",ROW)],selectbackground=[("readonly",ROW)],
                  selectforeground=[("readonly",INK)])
        root.option_add("*TCombobox*Listbox.font",(FONT,11))
        top = strip(root,padx=18,pady=10)
        brand(top)
        label(top,"Patch Editor",SOFT,14).pack(side="left",padx=10)
        self.live_process = None
        self.live_btn = button(top,"Live USB",self.launch_live,True)
        self.live_btn.pack(side="right",padx=(8,0))
        self.save_btn = button(top,"Save copy…",self.save)
        self.save_btn.pack(side="right")
        self.open_btn = button(top,"Open patches…",self.open_patch)
        self.open_btn.pack(side="right",padx=8)
        button(top,"Open firmware…",self.open_profile).pack(side="right")
        intro = strip(root,BG,padx=20,pady=10)
        self.file = label(intro,"Open the PHF you installed to read its model names.",INK,11,True)
        self.file.pack(side="left",fill="x",expand=True)
        self.total = label(intro,"Offline",MINT,10,True)
        self.total.pack(side="right")
        foot = tk.Frame(root,bg=BG,padx=18,pady=10)
        foot.pack(side="bottom",fill="x")
        self.undo_btn = button(foot,"Undo",self.undo)
        self.undo_btn.pack(side="right")
        self.status = label(foot,"Open a firmware file, then a preset, setlist or bundle from Edit.",SOFT,10)
        self.status.pack(fill="x",expand=True,side="left")
        middle = tk.Frame(root,bg=BG)
        middle.pack(fill="both",expand=True,padx=16)
        middle.columnconfigure(0,weight=47,uniform='col')
        middle.columnconfigure(1,weight=53,uniform='col')
        middle.rowconfigure(0,weight=1)
        self.left = tk.Frame(middle,bg=PANEL,padx=13,pady=12)
        self.left.grid(row=0,column=0,sticky="nsew",padx=(0,6))
        self.right = tk.Frame(middle,bg=PANEL,padx=16,pady=12)
        self.right.grid(row=0,column=1,sticky="nsew",padx=(6,0))
        bar = strip(self.left)
        self.tabs = []
        for title,flag in (("Patches",False),("Amp slots",True)):
            btn = button(bar,title,lambda x=flag:self.tab(x))
            btn.pack(side="left",padx=(0,5))
            self.tabs.append(btn)
        self.count = label(bar,"",SOFT)
        self.count.pack(side="right")
        bar = strip(self.left,pady=9)
        label(bar,"Find",SOFT).pack(side="left",padx=(0,8))
        self.q = tk.StringVar(root)
        search = tk.Entry(bar,textvariable=self.q,bg=ROW,relief="flat",font=(FONT,11),
                          highlightbackground=EDGE,highlightthickness=1)
        search.pack(side="left",fill="x",expand=True,ipady=4)
        search.bind("<Escape>",lambda _:self.q.set(""))
        self.q.trace_add("write",lambda *_:self.filter())
        self.source = label(self.left,"",MINT,9,True)
        self.source.pack(side="bottom",fill="x",pady=(8,0))
        self.table_area = tk.Frame(self.left,bg=PANEL)
        self.table_area.pack(fill="both",expand=True)
        self.table = None
        self.codes = []
        self.combos,self.base,self.vars = [],[],[]
        self.name = tk.StringVar(root)
        self.name.trace_add("write",self.touch)
        bar = strip(self.right)
        self.caption = label(bar,"Patch details",INK,13,True)
        self.caption.pack(side="left")
        self.apply_btn = button(bar,"Apply edits",self.apply,True)
        self.apply_btn.pack(side="right")
        self.name_box = tk.Entry(self.right,textvariable=self.name,relief="flat",font=(FONT,13,"bold"),
                                 bg=ROW,fg=INK,disabledforeground=INK,disabledbackground=ROW)
        self.name_box.pack(fill="x",ipady=5,pady=(6,2))
        self.orig = []
        for side in range(2):
            bar = strip(self.right,pady=5)
            label(bar,f"Amp {'AB'[side]}",MINT,11,True).pack(side="left")
            original = label(bar,"",SOFT,9)
            original.pack(side="right")
            self.orig.append(original)
            combo = ttk.Combobox(self.right,state="readonly",font=(FONT,11),height=17)
            combo.pack(fill="x")
            combo.bind("<<ComboboxSelected>>",lambda _,s=side:self.pick(s))
            combo.bind("<MouseWheel>",lambda _:"break")
            self.combos.append(combo)
            row = strip(self.right,pady=5)
            self.vars.append({})
            for j,(name,_) in enumerate(PARAMS):
                row.columnconfigure(j,weight=1,uniform="control")
                label(row,name,SOFT,9).grid(row=0,column=j)
                var = tk.StringVar(root)
                var.trace_add("write",self.touch)
                field = tk.Entry(row,textvariable=var,justify="center",font=(FONT,10),bg=ROW,fg=INK,
                                 disabledbackground=ROW,disabledforeground=SOFT,relief="flat",width=5)
                field.grid(row=1,column=j,sticky="ew",padx=2,ipady=3)
                self.vars[side][name] = var,field
        bar = strip(self.right,pady=5)
        label(bar,"Cabs and FX",INK,10,True).pack(side="left")
        label(bar,"Stored blocks   /   Read only",SOFT,9).pack(side="right")
        self.blocks = []
        grid = strip(self.right)
        for j in range(10):
            grid.columnconfigure(j%2,weight=1,uniform="block")
            line = tk.Frame(grid,bg=ROW if (j//2)%2==0 else PANEL,padx=5,pady=2)
            line.grid(row=j//2,column=j%2,sticky="ew",padx=2)
            label(line,("Cab A","Cab B")[j] if j<2 else f"FX {j-1}",SOFT,9,True,width=6).pack(side="left")
            value = label(line,"",INK,9)
            value.pack(side="left",fill="x",expand=True)
            self.blocks.append(value)
        self.help = label(self.right,"",SOFT,9,wraplength=435,justify="left")
        self.help.pack(fill="x",pady=3)
        self.tab(False)
        root.bind("<Control-o>",lambda _:self.open_patch())
        root.bind("<Control-s>",lambda _:self.save())
        root.bind("<Control-f>",lambda _:search.focus_set())

    def touch(self,*_):
        if not self.loading and self.book and self.book.path and self.index is not None:
            self.dirty = True
            self.buttons()

    def buttons(self):
        ready = bool(self.book and self.book.path)
        self.live_btn.config(state="normal" if self.profile and self.live_process is None else "disabled")
        self.open_btn.config(state="normal" if self.profile else "disabled")
        self.save_btn.config(state="normal" if ready else "disabled")
        self.apply_btn.config(state="normal" if ready and self.dirty else "disabled")
        self.undo_btn.config(state="normal" if ready and (self.dirty or self.book.history) else "disabled")

    def launch_live(self):
        if self.live_process is not None or not self.profile:
            return
        try:
            self.live_process = live_names.launch(self.profile)
        except (OSError,ValueError,ParseError,subprocess.SubprocessError) as exc:
            return messagebox.showerror("Live USB",str(exc),parent=self.root)
        self.buttons()
        self.live_btn.config(text="Edit open")
        self.status.config(text="Live controls are in Line 6 Edit   /   "+self.profile.digest[:8]+"   •   Check its Receive status before editing.")
        self.root.after(1000,self.poll_live)

    def poll_live(self):
        if self.live_process.poll() is None:
            self.root.after(1000,self.poll_live)
            return
        self.live_process = None
        self.live_btn.config(text="Live USB")
        self.buttons()
        self.status.config(text="Line 6 Edit closed. Local patch files remain separate from USB edits.")

    def can_leave(self):
        if self.dirty or (self.book and self.book.changes):
            return messagebox.askyesno("Unsaved changes","Discard your pending patch edits?",parent=self.root)
        return True

    def close(self):
        if self.can_leave():
            self.root.destroy()

    def open_profile(self,path=None):
        if self.live_process is not None:
            return messagebox.showinfo("Live USB","Close the live editor before changing its firmware name map.",parent=self.root)
        path = path or filedialog.askopenfilename(title="Choose installed firmware",filetypes=[
            ("POD firmware","*.phf *.phf.offline *.phf.free"),("All files","*")])
        if not path or not self.can_leave():
            return
        try:
            p = Profile(path)
            book = Book(p)
        except (OSError,ValueError) as e:
            return messagebox.showerror("Firmware",str(e))
        self.profile = p
        self.codes = list(p.amps)
        self.root.title(f"Free HD Patch Editor   •   {p.device}   •   {p.path.name}")
        self.file.config(text=f"{p.device}     /     {p.path.name}     •     {p.digest[:8]}")
        self.total.config(text=f"{len(p.rows)} amps    ·    {sum(r.name!=r.slot for r in p.rows)} changed labels")
        self.attach(book)

    def open_patch(self,path=None):
        if not self.profile:
            return
        types = "*.pxe *.pxs *.pxb" if self.profile.device=="HD Pro X" else "*.5xe *.5xs *.5xb"
        path = path or filedialog.askopenfilename(title="Open saved patch, setlist or bundle",
            filetypes=[(self.profile.device,types),("All files","*")])
        if not path or not self.can_leave():
            return
        try:
            self.attach(Book(self.profile,path))
        except (OSError,ValueError) as e:
            messagebox.showerror("Patches",str(e))

    def attach(self,book):
        self.book,self.index,self.dirty = book,None,False
        self.source.config(text=book.path.name if book.path else "Firmware presets    /    Read only")
        self.status.config(text="Local file. Save copy writes a file. Live USB opens a separate Line 6 Edit session." if book.path
                           else "Live USB opens Line 6 Edit with these names. Open patches edits a local file.")
        self.tab(False)
        self.show(0 if book.items else None)
        if not book.path:
            self.tab(True)

    def tab(self,slots):
        self.slots = slots
        for i,btn in enumerate(self.tabs):
            btn.config(bg=MINT if i==slots else EDGE)
        for child in self.table_area.winfo_children():
            child.destroy()
        self.table = (tree(self.table_area,("Slot","Firmware name","Original slot"),(50,178,149)) if slots
                      else tree(self.table_area,("Location","Patch","Amp A"),(96,129,151)))
        self.table.bind("<<TreeviewSelect>>",self.select)
        self.table.bind("<Double-1>",self.assign)
        self.q.set("")
        if self.index is None:
            self.show(None)
        self.buttons()

    def filter(self):
        if not self.book or self.table is None:
            return
        view = self.table
        view.delete(*view.get_children())
        q = self.q.get().strip().casefold()
        if self.slots:
            source = ((i,(f"{r.number:02}",r.name,r.slot or "—"),f"{r.code:08X}",r.name!=r.slot)
                      for i,r in enumerate(self.profile.rows))
        else:
            def patches():
                for i in range(len(self.book.items)):
                    t = self.book.tone(i)
                    changed = i in self.book.changes
                    loc = t.location
                    if self.book.path and len(self.book.items)>1:
                        loc = f"Set {1+i//64}   {1+i%64//4:02}{'ABCD'[i%4]}"
                    yield i,(loc,("• " if changed else "")+t.name,self.profile.amp(t.a)),t.location+" "+self.profile.amp(t.b),changed
            source = patches()
        n = 0
        for i,values,extra,changed in source:
            if q and q not in " ".join((*values,extra)).casefold():
                continue
            tags = (["alt"] if n%2 else [])+(["edited"] if changed else [])
            view.insert("","end",iid=str(i),values=values,tags=tags)
            n += 1
        self.count.config(text=f"{n} shown")
        if not self.slots and self.index is not None and view.exists(str(self.index)):
            view.selection_set(str(self.index))
            view.see(str(self.index))

    def select(self,event):
        if event.widget != self.table or not self.table.selection():
            return
        i = int(self.table.selection()[0])
        if self.slots:
            r = self.profile.rows[i]
            self.status.config(text=f"Slot {r.number:02}    ·    {r.name}    ·    ID {r.code:08X}    ·    {r.state}"
                               + ("     /     Double-click to set Amp A" if self.book.path else ""))
        elif i != self.index:
            if self.dirty and not self.apply():
                if self.table.exists(str(self.index)):
                    self.table.selection_set(str(self.index))
                return
            self.show(i)

    def assign(self,event):
        if not self.slots or not self.book or not self.book.path:
            return
        row = self.table.identify_row(event.y)
        if not row or self.combos[0].instate(["disabled"]):
            return
        code = self.profile.rows[int(row)].code
        if code in self.codes:
            self.combos[0].current(self.codes.index(code))
            self.pick(0)

    def pick(self,side):
        self.touch()
        self.describe(side)

    def describe(self,side):
        ix = self.combos[side].current()
        r = self.profile.amps[self.codes[ix]] if ix>=0 else None
        self.orig[side].config(text=(f"{r.slot or 'Custom'}   ·   {r.code:08X}" if r else ""))

    def show(self,i):
        self.loading,self.dirty,self.index = True,False,i
        edit = bool(i is not None and self.book.path)
        t = self.book.tone(i) if i is not None else None
        self.caption.config(text=("Patch   /   "+t.location if t else "Patch details"),font=(FONT,10 if t and len(t.location)>17 else 13,"bold"))
        self.name.set(t.name if t else "")
        self.name_box.config(state="normal" if edit else "disabled")
        self.base = [{},{}]
        for side,combo in enumerate(self.combos):
            code = (t.a,t.b)[side] if t else None
            combo.config(values=[self.profile.amp(k) for k in self.codes] if t else [],
                         state="readonly" if edit and code in self.codes else "disabled")
            combo.set(self.profile.amp(code) if t else "")
            self.describe(side)
            fields = self.book.controls(i,side) if t else {}
            for name,(var,field) in self.vars[side].items():
                val = f"{fields[name][1]*100:.2f}".rstrip("0").rstrip(".") if name in fields else "—"
                self.base[side][name] = val
                var.set(val)
                field.config(state="normal" if edit and name in fields else "disabled")
        for j,control in enumerate(self.blocks):
            control.config(text=self.profile.block(word(self.book.body(i),552+j*256)) if t else "—")
        self.help.config(text=("Values in %. Amp changes preserve existing control settings."
                               if edit else "Firmware reference only. Use the Live USB window for the rack."))
        if i is not None and not self.slots and self.table.exists(str(i)):
            self.table.selection_set(str(i))
            self.table.see(str(i))
        self.loading = False
        self.buttons()

    def apply(self):
        if not self.dirty:
            return True
        try:
            t = self.book.tone(self.index)
            ids,values = [],[]
            for side,combo in enumerate(self.combos):
                ix = combo.current()
                ids.append(self.codes[ix] if ix>=0 else (t.a,t.b)[side])
                changes = {}
                for key,(var,_) in self.vars[side].items():
                    if var.get()!=self.base[side][key]:
                        changes[key] = float(var.get())/100
                values.append(changes)
            self.book.apply(self.index,self.name.get(),ids,values)
        except ValueError as e:
            messagebox.showerror("Check the patch",str(e))
            return False
        self.show(self.index)
        self.filter()
        self.status.config(text=f"{len(self.book.changes)} patches changed in memory. Use Save copy to write a file.")
        return True

    def undo(self):
        i = self.index if self.dirty else self.book.undo()
        if i is not None:
            self.show(i)
            self.filter()
            self.status.config(text=f"Undone    /    {len(self.book.changes)} changed patches")

    def save(self):
        if not self.book or not self.book.path or not self.apply():
            return
        ext = self.book.extension
        path = filedialog.asksaveasfilename(title="Save a new patch file",defaultextension=ext,
            initialfile=self.book.path.stem+" - edited"+ext,filetypes=[("Patch copy","*"+ext)])
        if path:
            try:
                self.book.save(path)
                saved = Book(self.profile,path)
            except FileExistsError:
                return messagebox.showerror("Save copy","Choose a new filename. The existing file was left intact.")
            except (OSError,ValueError) as e:
                return messagebox.showerror("Save copy",str(e))
            i = self.index
            self.attach(saved)
            self.show(i)
            self.status.config(text="Saved and reloaded   /   "+Path(path).name)


if __name__=="__main__":
    root = tk.Tk()
    editor = Editor(root)
    if len(sys.argv)>1:
        editor.open_profile(sys.argv[1])
        if len(sys.argv)>2 and editor.profile:
            if sys.argv[2]=="--live":
                root.after(100,editor.launch_live)
            else:
                editor.open_patch(sys.argv[2])
    root.mainloop()


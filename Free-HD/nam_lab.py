"""Offline Pro X A2 model research format. Independent of the PHF exporter."""
from pathlib import Path
from nam_link import write_local
from nam_record import FAVORITES, capture, build, LAB_BASE, ORDER, KERNEL, DILATION
import nam_catalog

def show(editor):
    import tkinter as tk
    from tkinter import filedialog,messagebox,ttk
    from studio_ui import BG,PANEL,INK,SOFT,MINT,label,button
    top=tk.Toplevel(editor.root,bg=BG)
    top.title("Free HD   /   NAM Lab")
    top.transient(editor.root)
    top.grab_set()
    frame=tk.Frame(top,bg=BG,padx=22,pady=18)
    frame.pack()
    label(frame,"NAM Lab    /    Tone Library",MINT,14,True).pack(fill="x")
    label(frame,"Save an A2 Lite capture for DT50 Heavy 30 or PC use.\nModel exports also save to the library. HD firmware stays unchanged.",INK).pack(fill="x",pady=(5,12))
    files=[]
    names=[]
    refs=[]
    combo=ttk.Combobox(frame,width=43,state="readonly")
    def add(p,title=None,settings=(5,)*6):
        _,name,cab,ok=capture(p)
        if not ok: return False
        files.append(p)
        names.append((title or name)+("   /   includes cab" if cab else ""))
        refs.append(settings)
        combo.configure(values=names)
        return True
    for f in sorted(FAVORITES.rglob("*.nam")):
        try:add(f)
        except (TypeError,KeyError,IndexError,AttributeError,OSError,ValueError):continue
    library=nam_catalog.library
    saved=library.entries()
    for key,d in saved.items():
        try:
            _,path=library.read(key)
            add(path,library.display(d,saved)+"   /   Library",[d["reference"][k] for k in ORDER])
        except (TypeError,KeyError,IndexError,AttributeError,OSError,ValueError):continue
    if files:
        combo.current(next((i for i,p in enumerate(files) if p.stem.endswith("5150-G-7")),0))
    combo.pack(fill="x")
    def browse():
        path=filedialog.askopenfilename(parent=top,filetypes=[("NAM models","*.nam")])
        if path:
            try:
                if not add(Path(path)):raise ValueError("Choose a compact A2 capture at 48 kHz.")
                combo.current(len(files)-1)
                reset()
            except Exception as exc:messagebox.showerror("Capture",str(exc),parent=top)
    label(frame,"Capture settings",INK,11,True).pack(fill="x",pady=(14,0))
    label(frame,"At these knob positions the original capture plays unchanged.",SOFT).pack(fill="x")
    controls=tk.Frame(frame,bg=PANEL,padx=8,pady=7)
    controls.pack(fill="x",pady=9)
    points=[tk.DoubleVar(top,5.) for _ in ORDER]
    for row,key in enumerate((3,0,1,2,4,5)):
        label(controls,ORDER[key]).grid(row=row,column=0,sticky="w")
        tk.Scale(controls,variable=points[key],from_=1 if key==5 else 0,to=10,resolution=.1,
                 orient="horizontal",length=310,bg=PANEL,fg=INK,troughcolor=BG,
                 activebackground=MINT,highlightthickness=0,bd=0).grid(row=row,column=1)
    def reset(event=None):
        if combo.current()>=0:
            for v,x in zip(points,refs[combo.current()]):v.set(x)
    combo.bind("<<ComboboxSelected>>",reset)
    reset()
    def save(export=True):
        if combo.current()<0:return
        f=files[combo.current()]
        try:
            settings=[v.get() for v in points]
            model=build(f,settings)
            if export:
                target=filedialog.asksaveasfilename(parent=top,defaultextension=".fhmodel",
                            initialfile=(capture(f)[1] or f.stem)+".fhmodel",filetypes=[("Free HD simulation","*.fhmodel")])
                if not target:return
                if Path(target).suffix.lower()!=".fhmodel":raise ValueError("Use the .fhmodel extension.")
                write_local(Path(target),model)
            key,new=nam_catalog.store(f,settings,expected=model)
            entries=library.entries()
            status.config(text=("Saved" if new else "Already saved")+" in Tone Library → NAM    /    "+library.display(entries[key],entries),fg=MINT)
        except Exception as exc:messagebox.showerror("Model export",str(exc),parent=top)
    actions=tk.Frame(frame,bg=BG)
    actions.pack(fill="x")
    button(actions,"Browse...",browse).pack(side="left")
    button(actions,"All noon",lambda:[v.set(5) for v in points]).pack(side="left",padx=5)
    button(actions,"Gain 7",lambda:points[3].set(7)).pack(side="left")
    button(actions,"Save model...",save,True).pack(side="right")
    button(frame,"Save to Tone Library",lambda:save(False),True).pack(fill="x",pady=(9,0))
    status=label(frame,"Knob references only. Use Edit NAM in Tone Library for input and output trims.",SOFT,9,wraplength=420)
    status.pack(fill="x",pady=(12,0))
    return top

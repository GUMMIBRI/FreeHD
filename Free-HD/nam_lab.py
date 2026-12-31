"""Offline Pro X A2 model research format. Independent of the PHF exporter."""
from pathlib import Path
from nam_link import write_local
from nam_record import FAVORITES, capture, build, LAB_BASE, ORDER, KERNEL, DILATION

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
    label(frame,"NAM Lab    /    Pro X simulator",MINT,14,True).pack(fill="x")
    label(frame,"Prepare a compact 24-bit model for the offline test in slot 22.\nThe POD cannot load this file. Export firmware stays unchanged.",INK).pack(fill="x",pady=(5,12))
    files=[]
    names=[]
    combo=ttk.Combobox(frame,width=43,state="readonly")
    def add(p):
        _,name,cab,ok=capture(p)
        if not ok: return False
        files.append(p)
        names.append(name+("   /   includes cab" if cab else ""))
        combo.configure(values=names)
        return True
    for f in sorted(FAVORITES.rglob("*.nam")):
        try:add(f)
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
    def save():
        if combo.current()<0:return
        f=files[combo.current()]
        try:
            model=build(f,[v.get() for v in points])
            target=filedialog.asksaveasfilename(parent=top,defaultextension=".fhmodel",
                        initialfile=f.stem+".fhmodel",filetypes=[("Free HD simulation","*.fhmodel")])
            if target:
                if Path(target).suffix.lower()!=".fhmodel":raise ValueError("Use the .fhmodel extension.")
                write_local(Path(target),model)
                status.config(text="Saved for simulation    /    "+Path(target).name)
        except Exception as exc:messagebox.showerror("Model export",str(exc),parent=top)
    actions=tk.Frame(frame,bg=BG)
    actions.pack(fill="x")
    button(actions,"Browse...",browse).pack(side="left")
    button(actions,"All noon",lambda:[v.set(5) for v in points]).pack(side="left",padx=5)
    button(actions,"Gain 7",lambda:points[3].set(7)).pack(side="left")
    button(actions,"Save model...",save,True).pack(side="right")
    status=label(frame,"PC playback is available in Live Editor under NAM Slot.",SOFT,9,wraplength=420)
    status.pack(fill="x",pady=(12,0))
    return top

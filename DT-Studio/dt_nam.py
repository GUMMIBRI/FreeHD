"""Offline NAM import and library browser."""
import nam_library as library
import nam_level
import sys
from pathlib import Path

from studio_widgets import (tk, frame, btn, label, combo, pack, fd, msg, font,
                            BG, P, EDGE, FG, TEAL, GOLD, DIM, DEEP)

if not getattr(sys, "frozen", False):
    sys.path.append(str(Path(__file__).resolve().parents[1] / "Free-HD"))
from nam_record import LAB_BASE, FAVORITES, ORDER, build, capture

HEAVY = "7281fcb5783bc8ca924f89ac2ac00e19817b98242778bd69dc54f98b6143edaa"
RED = "5150 III Red"
DEFAULT = "model-686530-5150III-G-7.nam"
POINTS = (5,) * 6


def show_lab(editor, selected=None):
    current = getattr(editor, "nam_window", None)
    if current is not None and current.winfo_exists():
        current.deiconify()
        current.lift()
        current.focus_set()
        if selected:
            current.open_saved(selected)
        return current
    top = tk.Toplevel(editor.win, bg=BG)
    editor.nam_window = top
    top.title("DT CFW Builder  /  NAM Tone Library")
    top.transient(editor.win.winfo_toplevel())
    # Leave the parent interactive even if this window goes behind another app.
    def close_lab(event=None):
        editor.nam_window = None
        top.destroy()
        return "break"
    top.protocol("WM_DELETE_WINDOW", close_lab)
    top.bind("<Escape>", close_lab)
    box = pack(frame(top, BG), padx=20, pady=15, fill="both", expand=True)
    heading = pack(frame(box, BG), fill="x")
    pack(label(heading, "NAM Tone Library", 21, FG, True), side="left")
    pack(btn(heading, "Close", close_lab), side="right")
    def open_mix():
        from mixed_workspace import open_mixed as show
        close_lab()
        show(editor)
    pack(btn(heading, "Open voices", open_mix, TEAL), side="right", padx=6)
    pack(label(box, "A2 Lite    /    24-bit    /    48 kHz", 14, TEAL), fill="x", pady=(2, 10))
    pack(label(box, "Saved models", 14, FG, True), fill="x")
    saved = pack(combo(box, (), 55), fill="x", pady=(4, 10))
    row = pack(frame(box, BG), fill="x")
    pack(label(row, "Capture", 14, FG, True), side="left", padx=(0, 8))
    picker = pack(combo(row, (), 43), side="left", expand=True, fill="x")
    title = tk.StringVar(top)
    trim = tk.DoubleVar(top, 0)
    output = tk.DoubleVar(top, 0)
    controls = [tk.DoubleVar(top, v) for v in POINTS]
    paths, names, keys, fingerprints = [], [], [], {}
    def set_values(values):
        for c, v in zip(controls, values):
            c.set(v)

    def add(path, source=None):
        raw, name, _, ok = capture(path)
        if not ok:
            raise ValueError("Choose a 48 kHz A2 capture with a Lite network.")
        build(path)
        fingerprint = library.digest(raw)
        if fingerprint in fingerprints:
            i = fingerprints[fingerprint]
            if source:
                paths[i] = path
            return i
        fingerprints[fingerprint] = len(paths)
        paths.append(path)
        names.append((source or name) + "   /   " + library.cab_info(raw))
        picker.configure(values=names)
        return len(paths)-1

    def select(event=None):
        path = paths[picker.current()]
        saved.set("")
        title.set(RED if path.name == DEFAULT else names[picker.current()].rsplit("   /   ", 1)[0][:48])
        set_values(POINTS)
        trim.set(0)
        output.set(0)
        normalize.config(state="normal")
        status.config(text="Convert once and keep the model in All and NAM.", fg=DIM)
        save.config(state="normal")

    def browse():
        p = fd.askopenfilename(parent=top, filetypes=[("NAM capture", "*.nam")])
        if p:
            try:
                picker.current(add(Path(p)))
                select()
            except Exception as exc:
                msg.showerror("Capture", str(exc), parent=top)

    def refresh():
        rows = library.entries()
        keys[:] = rows
        saved.configure(values=[
            library.display(d, rows) + "   /   " + d["cab"]
            for d in rows.values()])
        if not keys:
            saved.set("No saved models yet")
            saved.configure(state="disabled")
        else:
            saved.configure(state="readonly")
        return rows

    def open_saved(key):
        try:
            if key not in keys:
                refresh()
            d, path = library.read(key)
            picker.current(add(path, d["source"]))
            saved.current(keys.index(key))
            title.set(d["name"])
            set_values([d["reference"][k] for k in ORDER])
            trim.set(d["input_trim_db"])
            output.set(d.get("output_trim_db",0))
            normalize.config(state="normal")
            save.config(state="normal")
            status.config(text="Changing trim or knob settings saves a new version.", fg=DIM)
        except Exception as exc:
            saved.set("")
            save.config(state="disabled")
            normalize.config(state="disabled")
            msg.showerror("Saved model", str(exc), parent=top)

    top.open_saved = open_saved
    saved.bind("<<ComboboxSelected>>", lambda e: open_saved(keys[saved.current()]))
    picker.bind("<<ComboboxSelected>>", select)
    pack(btn(row, "Browse...", browse), side="right", padx=(8, 0))
    row = pack(frame(box, BG), fill="x", pady=(6, 12))
    pack(label(row, "Display name"), side="left", padx=(0, 10))
    pack(tk.Entry(row, textvariable=title, bg=DEEP, fg=FG, insertbackground=FG,
                  relief="flat", font=font(15), width=26), side="left", ipady=5)
    pack(btn(row, "Gain 7", lambda: controls[3].set(7)), side="right")
    pack(btn(row, "All noon", lambda: (set_values(POINTS), trim.set(0))), side="right", padx=5)
    levels = pack(frame(box,P,padx=12,pady=8),fill="x")
    levels.columnconfigure(1,weight=1)
    hint = "Normalize tests this capture offline with the amp knobs at noon."
    reading = label(levels,hint,13,DIM)
    reading.grid(row=2,column=0,columnspan=5,sticky="w",pady=(5,0))
    def reset_hint(*_):
        reading.config(text=hint,fg=DIM)
    def auto_level():
        if picker.current()<0:return
        try:
            top.configure(cursor="watch")
            top.update_idletasks()
            db,reason,rms,peak = nam_level.measure(paths[picker.current()],
                                                    [v.get() for v in controls],trim.get())
            output.set(db)
            reading.config(text=f"{reason}   ·   RMS {rms:.1f} → {rms+db:.1f} dBFS   ·   Peak {peak+db:.1f} dBFS   ·   At noon",
                           fg=TEAL if reason=="Matched" else GOLD)
        except Exception as exc:
            reading.config(text="No adjustment made. Manual Output is available.",fg=GOLD)
            msg.showerror("Normalize",str(exc),parent=top)
        finally:
            top.configure(cursor="")
    for i,(name,var,lower,upper) in enumerate((("Input trim",trim,-18,12),
                                               ("Output level",output,nam_level.MIN_DB,nam_level.MAX_DB))):
        label(levels,name,14,TEAL,True).grid(row=i,column=0,sticky="w",pady=6)
        tk.Scale(levels,variable=var,from_=lower,to=upper,resolution=.5,orient="horizontal",
                 bg=P,fg=FG,troughcolor=BG,activebackground=TEAL,highlightthickness=0,
                 bd=0,showvalue=False,length=235).grid(row=i,column=1,sticky="ew",padx=10)
        value=label(levels,"",14,FG,True,width=9)
        value.grid(row=i,column=2,sticky="w")
        def update_db(*_,v=var,w=value):
            w.config(text=f"{v.get():+.1f} dB")
            reset_hint()
        var.trace_add("write",update_db)
        update_db()
        btn(levels,"Reset",lambda v=var:v.set(0)).grid(row=i,column=3,padx=5,pady=2)
    normalize = btn(levels,"Normalize",auto_level,GOLD,state="disabled")
    normalize.grid(row=1,column=4,sticky="ew")
    label(levels,"Before amp",13,DIM).grid(row=0,column=4)
    for v in controls:v.trace_add("write",reset_hint)
    pack(label(box, "Capture reference positions   /   5 is noon", 14, FG, True), fill="x",pady=(8,0))
    panel = pack(frame(box, P, padx=8, pady=5), fill="x", pady=6)
    for j, key in enumerate((3, 0, 1, 2, 4, 5)):
        r, col = j % 3, (j // 3) * 2
        label(panel, "Drive" if key == 3 else ORDER[key], 14).grid(row=r, column=col, sticky="w", padx=7)
        panel.columnconfigure(col+1, weight=1)
        tk.Scale(panel, variable=controls[key], from_=1 if key == 5 else 0, to=10, resolution=.1,
                 orient="horizontal", bg=P, fg=FG, troughcolor=BG, activebackground=TEAL,
                 length=210, highlightthickness=0, bd=0).grid(row=r, column=col+1, sticky="ew", padx=6)
    pack(label(box, library.PAUSED, 14, GOLD, True), fill="x", pady=5)

    def save_files():
        try:
            key = library.save(paths[picker.current()], title.get(), [v.get() for v in controls], trim.get(),output.get())
            rows = refresh()
            open_saved(key)
            mixed = getattr(editor, "mixed_window", None)
            if mixed is not None and mixed.winfo_exists():
                mixed.refresh_models()
            if editor.page=="craft" and editor.step==1 and editor.pid==2:
                editor.stage_page(1)
            tree = getattr(editor, "library_tree", None)
            if editor.page == "craft" and tree is not None and tree.winfo_exists():
                editor.tab(5)
                tree.selection_set("nam:" + key)
                tree.see("nam:" + key)
                editor.pick_source()
            status.config(text=library.model_name(rows[key]) + " saved. Place this version in Models to use it.", fg=TEAL)
        except Exception as exc:
            msg.showerror("Tone Library", str(exc), parent=top)

    actions = pack(frame(box, BG), fill="x", pady=(8, 0))
    save = pack(btn(actions, "Save to library", save_files, TEAL, state="disabled"), side="right")
    status = pack(label(actions, "Choose a .nam file with Browse...", 13, DIM, wraplength=480), side="left")
    refresh()
    folders=[FAVORITES]
    if getattr(editor,"host",None):
        folders.append(editor.host.s.live.nam.root)
    for path in sorted(p for folder in folders for p in folder.rglob("*.nam")):
        try:
            add(path)
        except (OSError, ValueError, AttributeError, TypeError, KeyError, IndexError, OverflowError):
            continue
    if selected or keys:
        open_saved(selected or keys[0])
    elif paths:
        picker.current(next((i for i, p in enumerate(paths) if p.name == DEFAULT), 0))
        select()
    return top

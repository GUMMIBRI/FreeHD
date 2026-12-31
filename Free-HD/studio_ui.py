"""Shared Windows controls and the two-column amp workspace."""
import tkinter as tk
from tkinter import font, ttk
from bank import PRE, APP
from stock import MODELS

BG, PANEL, ROW, EDGE = "#121519", "#21252a", "#292e34", "#373e46"
INK, SOFT, AMBER, MINT = "#f3f2ed", "#b9c0c9", "#ffc876", "#edb467"
BLUE, DARK = "#614527", "#141617"
FONT = "Segoe UI"


def label(parent, text, color=INK, size=10, bold=False, **options):
    return tk.Label(parent, text=text, bg=parent["bg"], fg=color, anchor="w",
                    font=(FONT, size, "bold" if bold else "normal"), **options)


def rounded(parent, width, height, radius, color, base):
    """Small antialiased corners for standard Tk buttons, without bitmap assets."""
    pic = tk.PhotoImage(master=parent, width=width, height=height)
    pic.put(color, to=(0,0,width,height))
    a, b = [tuple(x/257 for x in parent.winfo_rgb(c)) for c in (color,base)]
    for y in range(radius):
        for x in range(radius):
            d = ((radius-x-.5)**2 + (radius-y-.5)**2)**.5
            if d < radius-.5:
                continue
            k = min(1,max(0,d-radius+.5))
            rgb = "#%02x%02x%02x" % tuple(round(m*(1-k)+n*k) for m,n in zip(a,b))
            for i in (x,width-x-1):
                for j in (y,height-y-1):
                    pic.put(rgb, to=(i,j))
    return pic


class Action(tk.Button):
    def __init__(self, parent, text, fn, accent=False):
        self.accent = accent
        self.hot = False
        self.chosen = False
        self.base = parent["bg"]
        self.cache = {}
        family = font.Font(root=parent, family=FONT, size=10, weight="bold")
        self.w = family.measure(text)+28
        self.h = max(34,family.metrics("linespace")+15)
        super().__init__(parent, text=text, command=fn, bg=self.base, fg=INK, bd=0,
                         activebackground=self.base, relief="flat", overrelief="flat",
                         font=(FONT,10,"bold"), compound="center", cursor="hand2", padx=0, pady=0,
                         highlightthickness=0, disabledforeground="#758196", default="disabled")
        self.bind("<Enter>",lambda _: self.highlight(True))
        self.bind("<Leave>",lambda _: self.highlight(False))
        self.bind("<FocusIn>",lambda _: self.draw())
        self.bind("<FocusOut>",lambda _: self.draw())
        self.bind("<Return>",lambda _: self.invoke())
        self.draw()

    def highlight(self, hot):
        self.hot = hot
        self.draw()

    def config(self, **kw):
        if "bg" in kw:
            self.chosen = kw.pop("bg") == MINT
            kw.pop("fg",None)
        if kw:
            super().configure(**kw)
        self.draw()

    configure = config

    def draw(self):
        hot = self.hot or self.focus_get() is self
        if self["state"] == "disabled":
            fill, fg = "#292c30", SOFT
        elif self.accent or self.chosen:
            fill, fg = ("#ffd495" if hot else MINT), DARK
        else:
            fill, fg = ("#505863" if hot else EDGE), INK
        if fill not in self.cache:
            self.cache[fill] = rounded(self, self.w,self.h,10,fill,self.base)
        super().configure(image=self.cache[fill],fg=fg,activeforeground=fg)


def button(parent, text, fn, accent=False):
    return Action(parent,text,fn,accent)


def tree(parent, columns, widths):
    wrap = tk.Frame(parent, bg=PANEL)
    wrap.pack(fill="both", expand=True)
    view = ttk.Treeview(wrap, columns=columns, show="headings", selectmode="browse", height=10)
    for col,width in zip(columns,widths):
        view.heading(col, text=col, anchor="w")
        view.column(col, minwidth=45, width=width, stretch=width>120, anchor="w")
    scroll = ttk.Scrollbar(wrap, command=view.yview)
    view.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    view.pack(fill="both", expand=True)
    view.tag_configure("alt", background=ROW)
    view.tag_configure("edited", foreground=MINT)
    view.tag_configure("blocked", foreground="#778396")
    return view


def brand(parent):
    mark = tk.Canvas(parent,width=38,height=38,bg=PANEL,highlightthickness=0)
    mark.pack(side="left",padx=(0,9))
    mark.icon = rounded(mark,38,38,11,"#af692a",PANEL)
    mark.create_image(0,0,image=mark.icon,anchor="nw")
    for i,h in enumerate((5,14,23,10,17,6)):
        x = 9+i*4
        mark.create_line(x,19-h/2,x,19+h/2,fill=PANEL,width=2,capstyle="round")
    label(parent,"Free HD",INK,17,True).pack(side="left")


def dt_builder_version():
    for version in ("0.4.5","0.4.4"):
        if (APP/"DT Studio"/f"DT CFW Builder {version}.exe").is_file():
            return version
    return "0.4.2"


def open_dt_builder(e):
    if hasattr(e,"hub"):
        return e.hub.choose("DT")
    """Keep the HD draft intact while the standalone DT builder owns VAF files."""
    import subprocess
    from tkinter import messagebox
    exe = APP / "DT Studio" / f"DT CFW Builder {dt_builder_version()}.exe"
    try:
        if not exe.is_file():
            raise FileNotFoundError("DT CFW Builder is missing. Expected file\n" + str(exe))
        return subprocess.Popen([str(exe)], cwd=str(exe.parent))
    except OSError as exc:
        messagebox.showerror("Couldn’t open DT Builder", str(exc), parent=e.root)


def welcome(e):
    """Let the owner choose a file before opening or caching an editing target."""
    e.root.title("Free HD   •   Choose target firmware")
    e.start_page = tk.Frame(e.root,bg=BG)
    e.start_page.pack(fill="both",expand=True)
    card = tk.Frame(e.start_page,bg=PANEL,padx=34,pady=28)
    card.place(relx=.5,rely=.5,anchor="center",width=740)
    heading = tk.Frame(card,bg=PANEL)
    heading.pack(fill="x")
    brand(heading)
    label(heading,"CFW Builder",SOFT,11).pack(side="right")
    label(card,"Choose your POD HD firmware",INK,19,True).pack(fill="x",pady=(16,10))
    choice = tk.Frame(card,bg=PANEL)
    choice.pack(fill="x",pady=(0,15))
    e.hd_builder = button(choice,"HD   ·   Open Pro X / 500X…",e.open_firmware,True)
    e.hd_builder.pack(side="left",padx=(0,10))
    e.dt_builder = button(choice,"DT   ·   Open DT25 / DT50",lambda:open_dt_builder(e))
    e.dt_builder.pack(side="left")
    e.dt_builder.pack_forget()
    label(choice,"HD Pro X   /   HD500X     •     Firmware 2.62",SOFT,10).pack(side="left",padx=14)
    tk.Frame(card,height=1,bg=EDGE).pack(fill="x",pady=(0,12))
    label(card,"POD HD firmware",INK,12,True).pack(fill="x",pady=(0,3))
    e.library_status = label(card,"Opening a target also saves a copy in your library." if e.store else
                                "Open your target first. Then choose amps, effects and cabinets.",SOFT,11)
    e.library_status.pack(fill="x")
    actions = tk.Frame(card,bg=PANEL)
    actions.pack(fill="x",pady=(16,22))
    e.browse_target = e.hd_builder
    if e.store:
        saved = button(actions,"My firmware",lambda:e.target_menu(saved))
        saved.pack(side="left",padx=(0,8))
        button(actions,"+ Add to library…",e.add_firmware).pack(side="left")
    e.browse_target.focus_set()
    e.quick_targets = {}
    available = [m for m in MODELS if m in e.paths]
    if available:
        label(card,"Detected on this PC",INK,11,True).pack(fill="x",pady=(0,6))
    for model in available:
        path = e.paths[model]
        name = e.file_label(path)
        tk.Frame(card,height=1,bg=EDGE).pack(fill="x")
        row = tk.Frame(card,bg=PANEL,pady=10)
        row.pack(fill="x")
        btn = button(row,"Open "+model,lambda m=model:e.select(m))
        btn.pack(side="right",padx=(12,0))
        e.quick_targets[model] = btn
        label(row,f"{MODELS[model][0]}    {name}",INK,11,True).pack(fill="x")
        label(row,str(path.parent),SOFT,9).pack(fill="x")
    legacy=tk.Frame(card,bg=PANEL)
    legacy.pack(fill="x",pady=(16,0))
    label(legacy,"HD Desktop, HD300, HD400, HD500 and HD Pro   ·   File inspection only",SOFT,10).pack(side="left")
    button(legacy,"Inspect…",e.open_firmware).pack(side="right")


def setup(e):
    root = e.root
    root.title("Free HD   •   Amp editor")
    root.configure(bg=BG)
    root.minsize(900,610)
    root.geometry(f"{min(1110,root.winfo_screenwidth()-40)}x{min(800,root.winfo_screenheight()-90)}")
    root.protocol("WM_DELETE_WINDOW", e.close)
    style = ttk.Style(root)
    style.theme_use("clam")
    style.layout("Treeview",[("Treeview.treearea",{"sticky":"nswe"})])
    style.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=INK,
                    borderwidth=0, relief="flat", rowheight=32, font=(FONT,11))
    style.map("Treeview", background=[("selected",BLUE)], foreground=[("selected","#fff6d9")])
    style.configure("Treeview.Heading", background=ROW, foreground=SOFT, borderwidth=0,
                    relief="flat",padding=(3,6),font=(FONT,9,"bold"))
    style.map("Treeview.Heading", background=[("active",EDGE)])
    style.configure("Vertical.TScrollbar",background="#52595e",troughcolor=PANEL,
                    arrowcolor=SOFT,borderwidth=0,arrowsize=11)
    style.configure("TCombobox",foreground=INK,padding=(8,5),arrowsize=12,arrowcolor=SOFT,
                    background=ROW,bordercolor=EDGE,lightcolor=ROW,darkcolor=ROW)
    style.map("TCombobox",foreground=[("disabled",SOFT),("readonly",INK)],fieldbackground=[("readonly",ROW)],
              selectbackground=[("readonly",ROW)],selectforeground=[("readonly",INK)])
    root.option_add("*TCombobox*Listbox.background",PANEL)
    root.option_add("*TCombobox*Listbox.foreground",INK)
    root.option_add("*TCombobox*Listbox.selectBackground",BLUE)
    root.option_add("*TCombobox*Listbox.selectForeground",INK)
    root.option_add("*TCombobox*Listbox.font",(FONT,11))
    e.workspace = tk.Frame(root,bg=BG)
    canvas = tk.Frame(e.workspace,bg=BG)
    canvas.place(relx=.5,y=0,anchor="n",relheight=1,width=1100)
    top = tk.Frame(canvas,bg=PANEL,padx=22,pady=10)
    top.pack(fill="x")
    brand(top)
    tk.Frame(top,bg=EDGE,width=1,height=26).pack(side="left",padx=16)
    e.more = button(top,"More  ▾",e.menu)
    e.more.pack(side="right")
    e.map_btn = button(top,"Model map",e.show_map)
    e.map_btn.pack(side="right",padx=8)
    e.open_btn = button(top,"Open target firmware…",e.open_firmware)
    e.open_btn.pack(side="left",padx=(0,12))
    e.blocks_btn = button(top,"Effects & cabs",e.show_blocks)
    e.blocks_btn.pack(side="left",padx=(0,6))
    e.panel_btn = button(top,"Panel names",e.show_panel)
    e.panel_btn.pack(side="left")
    e.build_btn = button(top,"Export firmware…",e.export,True)
    e.build_btn.pack(side="right",padx=(2,0))
    target = tk.Frame(canvas,bg=BG,padx=22)
    target.pack(fill="x",pady=(11,0))
    switch = tk.Frame(target,bg=BG)
    switch.pack(side="right",padx=(10,0))
    e.place_btn = button(target,"Auto-place amps",e.auto_place,True)
    e.place_btn.pack(side="right",padx=5)
    e.devices = {m:button(switch,m,lambda m=m:e.select(m)) for m in MODELS}
    for btn in e.devices.values():
        btn.pack(side="left",padx=(5,0))
    e.info = label(target,"",INK,13,True)
    e.info.pack(fill="x")
    e.location = label(target,"",SOFT,9,cursor="hand2")
    e.location.pack(fill="x")
    e.location.bind("<Button-1>",lambda _:e.files())
    e.technical = tk.BooleanVar(root,False)

    footer = tk.Frame(canvas,bg=BG,padx=24,pady=13)
    footer.pack(side="bottom",fill="x")
    if e.store:
        saved = button(footer,"My firmware",lambda:e.target_menu(saved))
        saved.pack(side="right")
    button(footer,"Save project…",e.save).pack(side="right",padx=(6,0))
    e.undo_btn = button(footer,"Undo",e.undo)
    e.undo_btn.pack(side="right",padx=8)
    e.check_btn = button(footer,"Check firmware",e.check_firmware)
    e.check_btn.pack(side="right")
    e.status = label(footer,"",SOFT,10,wraplength=550,justify="left")
    footer.bind("<Configure>",lambda event:e.status.config(wraplength=max(230,event.width-540)))
    e.status.pack(side="left",fill="x",expand=True)

    detail = tk.Frame(canvas,bg=PANEL,padx=16,pady=9)
    detail.pack(side="bottom",fill="x",padx=22)
    e.assign_btn = button(detail,"Replace preamp",e.assign,True)
    e.assign_btn.pack(side="right")
    e.find_btn = button(detail,"Find a slot",e.find_slot,True)
    e.revert_btn = button(detail,"Restore original",e.restore)
    e.revert_btn.pack(side="right",padx=8)
    e.selection_label = label(detail,"",MINT,10,True)
    e.selection_label.pack(fill="x")
    e.preview = label(detail,"",INK,12,True)
    e.preview.pack(fill="x")
    e.capacity = label(detail,"",SOFT,10)
    e.capacity.pack(fill="x")

    body = tk.Frame(canvas,bg=BG,padx=22)
    body.pack(fill="both",expand=True,pady=(11,11))
    body.columnconfigure((0,1),weight=1,uniform="cols")
    body.rowconfigure(0,weight=1)
    left,right = [tk.Frame(body,bg=PANEL,padx=14,pady=12) for _ in range(2)]
    left.grid(row=0,column=0,sticky="nsew",padx=(0,7))
    right.grid(row=0,column=1,sticky="nsew",padx=(7,0))
    review = tk.Frame(body,bg=PANEL,padx=14,pady=12)
    label(review,"Review changes",INK,15,True).pack(fill="x",pady=(3,8))
    e.review_hint = label(review,"",SOFT,10,wraplength=355,justify="left")
    e.review_hint.pack(fill="x",pady=(0,12))
    e.review = tree(review,("Slot","Before","After"),(52,150,156))
    e.review.bind("<Double-1>",e.jump_review)
    def resize(event):
        if event.widget is not root:
            return
        canvas.place_configure(width=min(event.width,1820))
        if event.width>=1470 and not review.winfo_manager():
            body.columnconfigure(2,weight=1,uniform="cols")
            review.grid(row=0,column=2,sticky="nsew",padx=(14,0))
        elif event.width<1470 and review.winfo_manager():
            review.grid_remove()
            body.columnconfigure(2,weight=0,uniform="")
    root.bind("<Configure>",resize,add="+")
    a = tk.Frame(left,bg=PANEL)
    a.pack(fill="x")
    label(a,"Replace",INK,11,True).pack(side="left")
    e.modes = {}
    for suffix,title in [("Both","Both"),(PRE,"Preamp"),("","Full"),("All","All")]:
        btn = button(a,title,lambda s=suffix:e.mode(s))
        btn.pack(side="right",padx=(4,0))
        e.modes[suffix] = btn
    low = tk.Frame(left,bg=PANEL,height=36)
    low.pack(fill="x",pady=(9,11))
    low.pack_propagate(False)
    e.check(low,"Changes only",e.changed,e.refresh)
    e.slot_hint = label(low,"Select an amp to replace.",SOFT)
    e.slot_hint.pack(side="left")
    e.slots = tree(left,("Slot","Original","Amp","Space"),(52,126,147,65))
    e.slots.bind("<<TreeviewSelect>>", e.on_slot)

    b = tk.Frame(right,bg=PANEL)
    b.pack(fill="x")
    heading = label(b,"Amp source",INK,13,True)
    e.source_btn = button(b,"+ Add to library…" if e.store else "+ Import firmware…",e.add_firmware)
    e.source_btn.pack(side="right")
    e.farm_btn = button(b,"POD Farm…",e.add_farm)
    e.farm_btn.pack(side="right",padx=5)
    e.tmf_btn = button(b,"Vetta / TMF",e.tmf_menu)
    e.tmf_btn.pack(side="right")
    import nam_lab
    def nam_models():
        if not hasattr(e,"hub"):return nam_lab.show(e)
        shelf=e.show_library()
        if hasattr(shelf,"choose"):shelf.choose("NAM")
    e.nam_lab_btn = button(b,"NAM" if hasattr(e,"hub") else "NAM Lab",nam_models,True)
    e.nam_lab_btn.pack(side="left",padx=(0,6))
    def source_width(event):
        width=e.tmf_btn.winfo_reqwidth()+e.farm_btn.winfo_reqwidth()+e.source_btn.winfo_reqwidth()+e.nam_lab_btn.winfo_reqwidth()+26
        if event.width>=width+heading.winfo_reqwidth():
            heading.pack(side="left")
        else:
            heading.pack_forget()
    b.bind("<Configure>",source_width)
    source = tk.Frame(right,bg=PANEL,height=36)
    source.pack(fill="x",pady=(9,11))
    source.pack_propagate(False)
    e.fit_btn = e.check(source,"Fits only",e.fit,e.library)
    e.all_names = tk.BooleanVar(root,False)
    e.names_btn = e.check(source,"All names",e.all_names,e.library)
    e.names_btn.pack_forget()
    e.source_picker = ttk.Combobox(source,state="readonly",font=(FONT,10),width=14)
    e.source_picker.pack(side="left",fill="x",expand=True,padx=(0,5))
    e.source_picker.bind("<<ComboboxSelected>>",e.pick_source)
    from amp_browser import STYLES, SORTS
    filters = tk.Frame(right,bg=PANEL)
    filters.pack(fill="x",pady=(0,8))
    e.genre_filter = tk.StringVar(root,"All genres")
    e.sort_order = tk.StringVar(root,SORTS[0])
    for title,variable,values in [("Genre",e.genre_filter,["All genres",*sorted(STYLES),"Other"]),
                                  ("Sort",e.sort_order,SORTS)]:
        label(filters,title,SOFT,9).pack(side="left",padx=(0,4))
        picker = ttk.Combobox(filters,state="readonly",textvariable=variable,values=values,width=10,font=(FONT,10))
        picker.pack(side="left",expand=True,fill="x",padx=(0,6))
        picker.bind("<<ComboboxSelected>>",lambda _:e.library())
    e.donors = tree(right,("Amp name","Bytes","DSP","Genre","Fit"),(165,65,48,108,91))
    e.donors.heading("Fit",text="Status")
    e.donors.bind("<<TreeviewSelect>>",e.preview_amp)
    e.donors.bind("<Double-1>",e.double_click)
    e.donors.bind("<Return>",lambda _:e.assign())
    e.donors.bind("<ButtonPress-1>",e.drag_start)
    e.donors.bind("<B1-Motion>",e.drag_motion)
    e.donors.bind("<ButtonRelease-1>",e.drop)
    find = tk.Frame(right,bg=ROW,padx=10,pady=7)
    find.pack(side="bottom",fill="x",pady=(10,0),before=e.donors.master)
    label(find,"Search",SOFT,10).pack(side="left",padx=(0,8))
    e.source_count = label(find,"",SOFT,9)
    e.source_count.pack(side="right",padx=(8,0))
    e.search = tk.Entry(find,textvariable=e.query,bg=ROW,fg=INK,insertbackground=INK,bd=0,
                         font=(FONT,11),relief="flat",highlightthickness=0)
    clear = tk.Label(find,text="×",bg=ROW,fg=SOFT,cursor="hand2",font=(FONT,12,"bold"))
    clear.pack(side="right")
    clear.bind("<Button-1>",lambda _:e.query.set(""))
    e.search.pack(side="left",fill="x",expand=True)
    e.search.bind("<Escape>",lambda _:e.query.set(""))
    e.query.trace_add("write",lambda *_:e.library())
    e.columns()

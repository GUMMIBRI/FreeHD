"""DT builder workspace, sharing the Free HD button design and palette."""
import tkinter as tk
from tkinter import font,ttk
from studio_widgets import pack, label, frame, combo, fd, msg, m, catalog
import mixed_workspace as ws
import nam_library
import dt_chamber as fx
BG,PANEL,ROW,EDGE="#121519","#21252a","#292e34","#373e46"
INK,SOFT,AMBER,MINT="#f3f2ed","#b9c0c9","#ffc876","#edb467"
BLUE,DARK="#614527","#141617"
OK="#86e3ca"
FONT="Segoe UI"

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
        family = font.Font(root=parent, family=FONT, size=-14, weight="bold")
        self.w = family.measure(text)+28
        self.h = max(34,family.metrics("linespace")+15)
        super().__init__(parent, text=text, command=fn, bg=self.base, fg=INK, bd=0,
                         activebackground=self.base, relief="flat", overrelief="flat",
                         font=(FONT,-14,"bold"), compound="center", cursor="hand2", padx=0, pady=0,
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
        if kw.get("text")==self["text"]:kw.pop("text")
        if kw:
            super().configure(**kw)
            if "text" in kw:
                self.w=font.Font(root=self,family=FONT,size=-14,weight="bold").measure(kw["text"])+24
                self.cache.clear()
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



def configure(app):
    style=ttk.Style(app.win)
    style.layout("Treeview",[("Treeview.treearea",{"sticky":"nswe"})])
    style.configure("Treeview",background=PANEL,fieldbackground=PANEL,foreground=INK,rowheight=31,font=(FONT,-14))
    style.map("Treeview",background=[("selected",BLUE)],foreground=[("selected","#fff6d9")])
    style.configure("Treeview.Heading",background=ROW,foreground=SOFT,padding=(3,6),font=(FONT,-13,"bold"))
    style.map("TCombobox",foreground=[("readonly",INK)],fieldbackground=[("readonly",ROW)],
              selectbackground=[("readonly",ROW)],selectforeground=[("readonly",INK)])
    for key,val in [("background",PANEL),("foreground",INK),("selectBackground",BLUE),("selectForeground",INK)]:
        app.win.option_add("*TCombobox*Listbox."+key,val)
    app.win.configure(bg=BG)
    app.header.configure(bg=BG)
    left=pack(frame(app.header,BG),side="left",padx=(19,12),pady=9)
    pack(label(left,"DT",21,AMBER,True),side="left")
    pack(label(left," STUDIO",21,INK,True),side="left")
    app.nav={}
    for name,fn in [("1   Models",lambda:page(app,0)),("2   Voices",lambda:page(app,getattr(app,"voice_mode",1)))]:
        key="craft" if not app.nav else "voices"
        app.nav[key]=pack(button(app.header,name,fn),side="left",padx=3)
    app.open_btn=pack(button(app.header,"Open…",lambda:open_file(app)),side="left",padx=(14,4))
    app.nam_button=pack(button(app.header,"+ Add NAM",lambda:import_nam(app)),side="left",padx=2)
    app.more=pack(button(app.header,"More  ▾",lambda:menu(app)),side="right",padx=(4,18))
    app.mixed_button=button(app.header,"Heavy 30",lambda:ws.open_mixed(app,step=0))
    app.badge=pack(label(app.header,"Offline",13,SOFT,True),side="right",padx=6)
    app.body.configure(bg=BG)
    app.status.configure(bg=BG)


def page(app,step):
    if not app.bank:return app.show("setup")
    if app.page=="craft":app.stage_page(step)
    else:
        app.step=step
        app.show("craft")


def open_file(app):
    path=fd.askopenfilename(parent=app.win,title="Open firmware or project",
        filetypes=[("DT firmware or project","*.vaf *.dtbank.json *.vaf.offline"),("All files","*")])
    if not path:return
    from pathlib import Path
    path=Path(path)
    if path.name.lower().endswith(ws.SUFFIX):
        doc=ws.read_doc(path)
        if doc.get("format") in (ws.FORMAT,ws.mix.FORMAT):return ws.open_mixed(app,path,0)
        if app.project and not isinstance(app.project,ws.Mixed):
            if not app.project.dirty or msg.askokcancel("Open project","Replace the current edits?",parent=app.win):
                app.project.restore(doc)
                page(app,0)
            return
        raise ValueError("Open the matching DT firmware first, then select this project.")
    if getattr(app,"host",None):
        return app.host.open_any(path)
    if app.pid is None:
        app.note("Select the amplifier chassis and open the file again.",AMBER)
        return
    app.load(path)


def import_nam(app):
    from dt_nam import show_lab
    return show_lab(app)


def menu(app):
    popup=tk.Menu(app.win,tearoff=0,bg=PANEL,fg=INK,activebackground=BLUE,activeforeground=INK,font=(FONT,-14))
    popup.add_command(label="Choose amplifier",command=lambda:app.show("setup"))
    popup.add_command(label="DT50 Head   /   Heavy 30 + NAM",command=app.mixed_button.invoke)
    if app.bank:
        popup.add_command(label="All 30 + 30 slots",command=lambda:app.show("allslots"))
        if app.page=="craft":
            if isinstance(app.project,ws.Mixed):
                popup.add_command(label="Save offline preview…",command=lambda:ws.export(app,False))
            else:
                popup.add_command(label="Model sources…",command=app.sources)
                if not app.step:popup.add_command(label="Compare files…",command=app.compare_sources)
    popup.tk_popup(app.more.winfo_rootx()-130,app.more.winfo_rooty()+app.more.winfo_height())


def nav(app):
    editing=app.page=="craft"
    for k,w in app.nav.items():
        w.configure(state="normal" if app.bank else "disabled",
                    bg=MINT if editing and (k=="voices")==bool(app.step) else EDGE)
    app.badge.configure(text=app.bank.title if app.bank else "Offline")


def chamber_dialog(app):
    p=app.project
    if p.pid!=2 or getattr(app,"writing_bank",False):return
    mixed=isinstance(p,ws.Mixed)
    if not mixed and not p.base:
        msg.showinfo("Chamber FX","Open the matching project or the original DT50 Head firmware to edit Chamber.",parent=app.win)
        return
    win=tk.Toplevel(app.win,bg=BG,padx=20,pady=18)
    win.transient(app.win.winfo_toplevel())
    win.title("DT50 Head   /   Chamber FX")
    win.resizable(False,False)
    win.bind("<Escape>",lambda e:win.destroy())
    current=list(fx.split(p.chamber))
    controls={}
    def line(text,size=14,color=SOFT,bold=False):
        return pack(label(win,text,size,color,bold),fill="x",pady=3)
    line("DT50 HEAD    /    ALL VOICES",12,AMBER,True)
    line("What goes in the Chamber slot?",21,INK,True)
    line("This setting changes the firmware. Other reverb types stay in place.")
    def choose(index,key):
        current[index]=key
        kind,route=current
        if kind==fx.DEFAULT or not mixed:current[1]=route="after"
        for (i,k),w in controls.items():
            locked=i==1 and (kind==fx.DEFAULT or (k=="before" and not mixed))
            w.config(bg=MINT if current[i]==k else EDGE,state="disabled" if locked else "normal")
        knob.config(text={"chamber":"Original Chamber reverb. The knob adjusts the wet mix.",
                          "resonance":"Low-end lift. At 80 Hz, noon adds about 2 dB and full adds 4.4 dB.",
                          "boost":"Full-range level boost. Noon adds 3 dB and full adds 6 dB."}[kind])
        stages=["Preamp",fx.EFFECTS[kind]]
        if route=="before":stages.reverse()
        path.config(text="    →    ".join(["Input",*stages,"Output"]))
        note.config(text="Chamber keeps its original position." if kind==fx.DEFAULT else
                    "Before requires a Heavy 30 or mixed NAM project." if not mixed else
                    "With both sends active, the effect stays after the preamp." if route=="before" else
                    "After keeps the original processing order.")
    for i,options in enumerate((fx.EFFECTS,fx.ORDER)):
        row=pack(frame(win,BG),fill="x",pady=(12,4))
        for key,name in options.items():
            controls[i,key]=pack(button(row,name,lambda j=i,k=key:choose(j,k)),side="left",padx=(0,6))
        if i==0:knob=line("")
    path=line("",16,OK,True)
    note=line("")
    line("On Voices, select this effect and set Reverb state to Enabled.\nThe Reverb knob controls the amount. DT Live still calls it Chamber.")
    line("Experimental   /   Existing Mix settings can increase volume.",13,AMBER)
    def apply():
        kind,route=current
        p.set_chamber(kind if kind==fx.DEFAULT else kind+"-"+route)
        win.destroy()
        status(app)
        if app.step:refresh_voice_fx(app)
        app.note("Chamber restored." if kind==fx.DEFAULT else
                 fx.describe(p.chamber)+" preamp. Choose it in Voices and enable reverb. Voice settings are separate.",OK)
    actions=pack(frame(win,BG),fill="x",pady=(12,0))
    win.apply_button=pack(button(actions,"Apply to project",apply,True),side="right")
    pack(button(actions,"Cancel",win.destroy),side="right",padx=6)
    win.options=controls
    choose(0,current[0])
    win.grab_set()
    return win


def refresh_voice_fx(app):
    box=app.cfields.get("verb")
    if not box or not box.winfo_exists():return
    kind,_=fx.split(app.project.chamber)
    index=box.current()
    names=["Keep",*m.F["verb"].choices]
    chamber=names.index("Chamber")
    if kind!=fx.DEFAULT:names[chamber]=fx.EFFECTS[kind]+" (Chamber)"
    box.configure(values=names)
    box.current(index)
    special=kind!=fx.DEFAULT and index==chamber
    app.mix_label.config(text=fx.EFFECTS[kind]+" amount" if special else "Mix")
    for key in ("decay","delay","tone"):
        w=app.cfields[key]
        for child in w.winfo_children():
            child.configure(state="disabled" if special else "normal")
        if special:w.grid_remove()
        else:w.grid()
        app.fx_labels[key].configure(text="" if special else m.F[key].label)


def toolbar(app):
    nav(app)
    p=app.project
    app.body.configure(bg=BG)
    if app.step:app.voice_mode=app.step
    row=pack(frame(app.body,PANEL,padx=10,pady=9),fill="x",pady=(0,10))
    if isinstance(p,ws.Mixed):
        app.export_mixed=pack(button(row,"Export VAF…",lambda:ws.export(app),True),side="right")
        app.save_mixed=pack(button(row,"Save",app.quick_save),side="right",padx=6)
        app.live_draft_btn=pack(button(row,"DT Live…",lambda:open_draft(app)),side="right",padx=2)
        app.preview_mixed=None
    else:
        pack(button(row,"Build preview…",app.compile_project,True),side="right")
        pack(button(row,"Save project",app.quick_save),side="right",padx=6)
    pack(button(row,"Undo",app.undo_step),side="right",padx=(4,0))
    if p.pid==2:
        app.chamber_button=pack(button(row,fx.describe(p.chamber),lambda:chamber_dialog(app)),side="right",padx=(3,0))
    if app.step:
        for step,name in [(1,"Normal"),(2,"Low Volume")]:
            pack(button(row,name,lambda x=step:page(app,x),app.step==step),side="left",padx=(0,5))
    elif not isinstance(p,ws.Mixed):
        pack(button(row,"Sources…",app.sources),side="left",padx=(0,10))
    title=pack(frame(row,PANEL),side="left",fill="x",expand=True,padx=6)
    app.target_label=pack(label(title,app.source.name,15,INK,True,width=1),fill="x")
    app.mixed_status=pack(label(title,"",12,SOFT,width=1),fill="x")
    status(app)


def status(app):
    p=app.project
    if p.pid==2:
        app.chamber_button.config(text=fx.describe(p.chamber),state="disabled" if getattr(app,"writing_bank",False) else "normal")
    if isinstance(p,ws.Mixed):
        if p.digest and app.bank.hash!=p.digest:
            app.target_label.configure(text="DT50 Head    /    Saved bank "+p.digest[:8])
        elif app.bank.hash==p.digest:app.target_label.configure(text=app.source.name)
        else:app.target_label.configure(text="DT50 Head    /    Heavy 30 draft")
        app.live_draft_btn.configure(state="normal" if p.digest else "disabled")
        app.save_mixed.configure(text="Save voices…" if p.digest else "Save project…")
        app.export_mixed.configure(state="normal" if p.needs_firmware and not getattr(app,"writing_bank",False) else "disabled")
        app.mixed_status.configure(text=f"{len(p.captures)} / 3 NAM    •    "+(
            "Voice changes need no new firmware" if p.digest else "New build required"),fg=OK if p.digest else AMBER)
    else:
        app.mixed_status.configure(text=f"{len(p.plan)} model edits    /    "+("Original firmware" if app.bank.stock else "Custom firmware"))


def models(app):
    from drag_ui import hook,table
    p=app.project
    mixed=isinstance(p,ws.Mixed)
    app.csource=None
    app.kind=0
    app.nam_entries=nam_library.entries()
    app.which=0
    footer=pack(frame(app.body,PANEL,padx=14,pady=10),side="bottom",fill="x",pady=(10,0))
    app.place_button=pack(button(footer,"Place  →",app.place_selected,True),side="right",padx=(8,0))
    app.find_slot=pack(button(footer,"Find a slot",lambda:find_slot(app)),side="right",padx=(8,0))
    app.details_button=pack(button(footer,"Details",lambda:details(app)),side="right",padx=(8,0))
    app.pairline=pack(label(footer,"",16,INK,True,width=1),fill="x")
    app.hint=pack(label(footer,"",13,SOFT,width=1),fill="x")
    area=pack(frame(app.body,BG),fill="both",expand=True)
    area.columnconfigure(0,weight=43,uniform="split")
    area.columnconfigure(1,weight=57,uniform="split")
    area.rowconfigure(0,weight=1)
    left=frame(area,PANEL,padx=10,pady=9)
    right=frame(area,PANEL,padx=10,pady=9)
    left.grid(row=0,column=0,sticky="nsew",padx=(0,5))
    right.grid(row=0,column=1,sticky="nsew",padx=(5,0))
    bar=pack(frame(left,PANEL),fill="x",pady=(0,9))
    pack(label(bar,"Amp library",18,INK,True),side="left")
    app.sources_tab=[]
    options=["All","Bank","HD","POD Farm","Firehawk","NAM"]
    choices=[0,1,5] if mixed and not getattr(app,"host",None) else list(range(6))
    if getattr(app,"host",None):
        options[4]="Fi"
        options.extend(["Vetta / HD147","Spider","Other"])
        choices.extend([6,7,8])
        app.host.index_models(app)
    app.source_kind=pack(combo(bar,[options[i] for i in choices],12),side="right")
    app.source_kind.current(0)
    app.source_kind.bind("<<ComboboxSelected>>",lambda e:app.tab(choices[app.source_kind.current()]))
    app.kinds=choices
    bar=pack(frame(left,PANEL),fill="x",pady=(0,9))
    app.filter=pack(combo(bar,["Show all","Fits slot"],9),side="right",padx=(6,0))
    app.filter.current(0)
    app.filter.bind("<<ComboboxSelected>>",lambda e:app.library())
    pack(label(bar,"Search",13,SOFT),side="left",padx=(0,5))
    app.search=pack(tk.Entry(bar,bg=ROW,fg=INK,insertbackground=INK,relief="flat",font=(FONT,-14),width=6),
                    side="left",fill="x",expand=True,ipady=6)
    app.search.bind("<KeyRelease>",lambda e:app.library())
    app.library_tree=table(left,[("Model",140),("Source",-92),("Status",-90)])
    app.library_tree.bind("<<TreeviewSelect>>",app.pick_source)
    bar=pack(frame(right,PANEL),fill="x",pady=(0,8))
    pack(label(bar,"Firmware slots",18,INK,True),side="left")
    app.cmode=[]
    for i,name in enumerate(("Normal","Low Volume")):
        app.cmode.append(button(bar,name,lambda n=i:app.cmode_set(n)))
    for w in reversed(app.cmode):pack(w,side="right",padx=(4,0))
    bar=pack(frame(right,PANEL),fill="x",pady=(0,9))
    pack(button(bar,"Restore slot",lambda:app.drop(app.idx,None)),side="right")
    if not mixed:pack(button(bar,"Compare files",app.compare_sources),side="right",padx=5)
    app.ccount=pack(label(bar,"",13,SOFT,True,width=1),side="left",fill="x",expand=True)
    app.dest=table(right,[("Slot",-45),("Current amp",148),("Voice",-78),("Placement",-148)])
    app.dest.bind("<<TreeviewSelect>>",app.pick_dest)
    for tree in (app.library_tree,app.dest):
        tree.tag_configure("alt",background=ROW)
        tree.tag_configure("ok",foreground=OK)
        tree.tag_configure("no",foreground="#a4abb3")
        tree.tag_configure("new",foreground=AMBER)
    hook(app.library_tree,app.dest,app.drop,app.note,app.reason_for)
    app.dest.bind("<Double-1>",lambda e:app.place_selected() if app.dest.identify_row(e.y) else None)
    app.refresh_craft()
    app.note("Select a model on the left, choose a slot on the right, then click Place. You can also drag a model onto a slot.")


def describe(app,key):
    p=app.project
    if not key:return "Choose a model", ""
    if key.startswith("nam:"):
        d=app.nam_entries[key[4:]]
        return ws.lib.model_name(d),f"NAM A2 Lite    /    {d['cab']}    /    Input {d['input_trim_db']:+g} dB    /    Output {d.get('output_trim_db',0):+g} dB    /    Normal 21, 23 or 28"
    if key.startswith("slot:"):
        item=(p.base or p.image).slots[int(key[5:])]
        return catalog.short(item),f"{item.size:,} bytes    /    {item.nodes} stages    /    Uses a reference to existing audio"
    if key.startswith("hd:"):
        item=p.donors[int(key[3:])]
        return item.name,f"{item.size:,} bytes    /    {item.nodes} stages"
    return app.library_tree.item(key,"values")[0],app.reason_for(app.idx,key)


def outcome(app,j,key):
    p=app.project
    if not key:
        if isinstance(p,ws.Mixed) and j+1 in ws.mix.HOSTS:return ("NAM loaded" if j in p.captures else "NAM available"),"ok"
        return ("Edited","new") if p.plan.get(j)!=p.start.get(j) else ("","")
    reason=app.reason_for(j,key)
    if reason:
        if key.startswith("nam:") and app.pid==2 and not isinstance(p,ws.Mixed):return "Heavy 30 needed","new"
        if reason.startswith("Needs "):return reason,"new"
        if "already" in reason.lower():return "In bank","no"
        if "original amp hosts" in reason:return "NAM in use","no"
        return ("Unavailable" if key.startswith(("slot:","hd:","nam:")) else "Catalog only"),"no"
    if key==p.plan.get(j,f"slot:{j}"):return "Here","ok"
    if isinstance(p,ws.Mixed) and j in p.captures:return "Replace NAM","new"
    if key.startswith("nam:") and not isinstance(p,ws.Mixed):return "Heavy 30 needed","new"
    if key.startswith("slot:"):return "Fits · link","ok"
    return ("Replace NAM","new") if isinstance(p,ws.Mixed) and j in p.captures else ("Fits","ok")


def destinations(app,reset=False):
    p=app.project
    key=app.csource
    low=app.idx>=30
    first=30*low
    ids=p.assignments(low)[0]
    if reset:app.dest.delete(*app.dest.get_children())
    cnt=0
    for j in range(first,first+30):
        voices=[m.voice(i) for i,n in enumerate(ids) if n==j%30+1]
        result,tag=outcome(app,j,key)
        if result.startswith(("Fits","Replace")):cnt+=1
        row=(f"{j%30+1:02}",catalog.short(p.model(j))," ".join(voices) if len(voices)<3 else f"{len(voices)} set",result)
        tags=(tag,"alt") if j%2 else (tag,)
        if app.dest.exists(str(j)):app.dest.item(str(j),values=row,tags=tags)
        else:app.dest.insert("","end",iid=str(j),values=row,tags=tags)
    caption=f"{cnt} compatible slots" if key else "30 slots   /   Select a destination"
    if key and key.startswith("nam:") and isinstance(p,ws.Mixed):
        caption="NAM   /   21, 23, 28" if key not in p.captures.values() else f"Already in slot {next(j+1 for j,k in p.captures.items() if k==key):02}"
    app.ccount.configure(text=caption)
    app.find_slot.configure(state="normal" if cnt else "disabled")
    if reset:
        app.dest.selection_set(str(app.idx))
        app.dest.see(str(app.idx))
    status(app)


def find_slot(app):
    """Preview the next compatible destination. A separate Place action commits it."""
    if not app.csource:return
    p=app.project
    used=p.assignments(app.idx>=30)[0]
    fits=[int(j) for j in app.dest.get_children()
          if app.dest.item(j,"values")[3].startswith(("Fits","Replace"))]
    if not fits:return
    fits.sort(key=lambda j:(j in p.plan,j%30+1 in used,j))
    idx=fits[(fits.index(app.idx)+1)%len(fits)] if app.idx in fits else fits[0]
    app.dest.selection_set(str(idx))
    app.dest.see(str(idx))
    app.pick_dest()
    app.note("Preview only. Place applies this change. Undo restores the previous choice.",OK)


def details(app):
    p=app.project
    j=app.idx
    item=(p.base or p.image).slots[j]
    name,info=describe(app,app.csource)
    body=f"{name}\n{info}\n\nSlot {j%30+1:02}    /    {p.model(j).name}\n"
    if isinstance(p,ws.Mixed):
        body+=f"{len(p.captures)} of 3 NAM positions used. Captures use separate storage. Existing bank models use links."
    else:body+=f"Original record    /    {item.size:,} bytes    /    {item.nodes} processing stages"
    if app.csource:body+="\n\n"+(app.reason_for(j,app.csource) or "This placement fits.")
    msg.showinfo("Model and slot details",body.replace("\\n","\n"),parent=app.win)


def action(app,key):
    p=app.project
    j=app.idx
    if key and not app.library_tree.exists(key):key=None
    app.csource=key
    destinations(app)
    name,info=describe(app,key)
    target=catalog.short(p.model(j))
    app.pairline.configure(text=f"{name}    →    {j%30+1:02}   {target}")
    why=app.reason_for(j,key) if key else ""
    text=f"Place in {j%30+1:02}  →"
    command=app.place_selected
    enable=bool(key) and not why
    if not key:
        info="Pick a model on the left to see which slots fit."
        if app.kind==5:
            text="+ Add capture"
            command=app.nam_button.invoke
            enable=True
    elif key.startswith("tmf:"):
        item=app.tmf_entries[key[4:]]
        why=f"{item.source}   /   {item.size:,} bytes   /   {item.settings} settings   /   {item.curves} curves   /   {item.points} points"
        if item.stock and p.base:
            text=f"Show DT slot {item.stock:02}"
            command=lambda:app.locate_original(item.stock)
            enable=True
        else:text="Inspection only"
    elif key.startswith("nam:") and not isinstance(p,ws.Mixed):
        text="Edit NAM model" if app.pid!=2 else "Use Heavy 30…"
        command=app.edit_capture if app.pid!=2 else app.place_selected
        enable=True
    elif key==p.plan.get(j,f"slot:{j}") and key.startswith("nam:"):
        text="View on Voices →"
        command=lambda:show_voice(app,j)
        enable=True
    elif key==p.plan.get(j,f"slot:{j}"):
        text="Already here"
        enable=False
    if key and key.startswith("nam:") and key in getattr(p,"captures",{}).values() and p.plan.get(j)!=key:
        text="Assign to voice →"
        command=lambda:show_voice(app,next(i for i,c in p.captures.items() if c==key))
        enable=True
    app.hint.configure(text=why or info,fg=AMBER if why else SOFT)
    app.place_button.configure(text=text,state="normal" if enable else "disabled",command=command)

def open_draft(app):
    """Open a matching firmware and current Normal session offline with no automatic MIDI."""
    import sys, subprocess
    from pathlib import Path
    from simple_ui import fresh_path,bank_home
    p=app.project
    if not p.digest:raise ValueError("Export your model changes first.")
    path=app.source
    if app.bank.hash!=p.digest or not path.is_file():
        target=fd.askopenfilename(parent=app.win,title="Select the matching DT50 Head firmware",filetypes=[("Firmware","*.vaf")])
        if not target:return
        path=Path(target)
    if path.stat().st_size>2_000_000 or ws.lib.digest(path.read_bytes())!=p.digest:
        raise ValueError("Choose the VAF matching this project.")
    if getattr(app,"host",None):
        return app.host.open_voices(path,p)
    if getattr(sys,"frozen",False):
        live=Path(sys.executable).with_name("DT Live.exe")
        if not live.exists():raise ValueError("Put the matching DT Live.exe next to the builder.")
        command=[str(live)]
    else:command=[sys.executable,str(Path(__file__).with_name("DT-Live.py"))]
    low=app.step==2
    session=fresh_path(bank_home()/"Sessions",path.stem+(" Low" if low else " Normal"),".voices.json")
    ws.save_new(session,ws.encode(p.session(p.digest,low)))
    subprocess.Popen(command+["--voices",str(path),str(session)])
    app.note("Voice draft opened offline. DT Live reads the actual assignments when you connect.",OK)

def show_voice(app,j):
    if j+1 in app.project.ids:
        app.edit_voice=app.project.ids.index(j+1)
    page(app,1)
    app.voice_list.see(j)
    if j+1 not in app.project.ids:
        app.note(f"Choose a voice and click slot {j+1:02} on the left to assign it.",AMBER)

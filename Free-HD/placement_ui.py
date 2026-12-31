"""Optional, review-first batch placement in the existing CFW Builder."""
import tkinter as tk
from tkinter import ttk
from queue import Queue,Empty
from threading import Thread
from amp_browser import genre,STYLES
from slot_optimizer import (FULL,PAIR,PREONLY,PRE,columns,library,unchanged,
                            optimize,apply_to_editor,same)
from studio_ui import button,label,tree,BG,PANEL,EDGE,SOFT,AMBER,MINT,INK,FONT

def show(editor):
    if not editor.bank:
        editor.notify("Open target firmware first.",AMBER)
        return
    panel=getattr(editor,"placement",None)
    if panel and panel.win.winfo_exists():
        panel.win.lift()
        return panel
    editor.placement=Planner(editor)
    return editor.placement

class Planner:
    def __init__(self,e):
        self.e,self.bank=e,e.bank
        self.original=e.plan.copy()
        self.busy=False
        self.result=None
        self.cache={}
        self.selected={}
        self.allowed={}
        self.win=w=tk.Toplevel(e.root,bg=BG,padx=18,pady=14)
        w.title("Free HD   /   Auto-place amps")
        w.transient(e.root)
        w.protocol("WM_DELETE_WINDOW",self.close)
        w.bind("<Escape>",lambda _:self.close())
        w.minsize(850,535)
        width=min(1060,w.winfo_screenwidth()-30)
        height=min(720,w.winfo_screenheight()-80)
        w.geometry(f"{width}x{height}+{max(0,e.root.winfo_rootx()+(e.root.winfo_width()-width)//2)}+{max(0,e.root.winfo_rooty()+24)}")
        top=tk.Frame(w,bg=BG)
        top.pack(fill="x")
        label(top,"Auto-place amps",INK,17,True).pack(side="left")
        self.modebar=tk.Frame(top,bg=BG)
        self.modebar.pack(side="right")
        self.tabs={}
        for v in (FULL,PAIR,PREONLY):
            b=button(self.modebar,v,lambda v=v:self.switch(v))
            b.pack(side="left",padx=(6,0))
            self.tabs[v]=b
        self.help=label(w,"",SOFT,10,justify="left",wraplength=815)
        self.help.pack(fill="x",pady=(6,10))
        self.footer=foot=tk.Frame(w,bg=BG)
        foot.pack(side="bottom",fill="x",pady=(10,0))
        self.preview_button=button(foot,"Preview placement",self.start,True)
        self.apply_button=button(foot,"Apply to draft",self.apply,True)
        self.back=button(foot,"Back",self.edit)
        self.cancel=button(foot,"Cancel",self.close)
        self.cancel.pack(side="right",padx=(7,0))
        self.hint=label(foot,"",SOFT,10,justify="left",wraplength=525)
        self.hint.pack(side="left",fill="x",expand=True)
        self.notice=label(w,"",MINT,10,True,wraplength=800,justify="left")
        self.notice.pack(side="bottom",fill="x",pady=(9,0))
        self.input=tk.Frame(w,bg=BG)
        self.input.columnconfigure(0,weight=11,uniform="halves")
        self.input.columnconfigure(1,weight=10,uniform="halves")
        self.input.rowconfigure(0,weight=1)
        panes=[]
        for n,title in enumerate(("1    Choose your models","2    Allow replacement")):
            f=tk.Frame(self.input,bg=PANEL,padx=11,pady=10)
            f.grid(row=0,column=n,sticky="nsew",padx=(0,5) if not n else (5,0))
            label(f,title,INK,12,True).pack(fill="x")
            panes.append(f)
        left,right=panes
        search=tk.Frame(left,bg=PANEL)
        search.pack(fill="x",pady=7)
        label(search,"Find",SOFT).pack(side="left",padx=(0,6))
        self.q=tk.StringVar(w,"")
        self.name=tk.Entry(search,textvariable=self.q,font=(FONT,10),fg=INK,bg=BG,insertbackground=INK,
                           relief="flat",width=14)
        self.name.pack(side="left",fill="x",expand=True,ipady=5)
        self.genres=ttk.Combobox(search,state="readonly",values=["All styles",*STYLES,"Other"],width=15)
        self.genres.current(0)
        self.genres.pack(side="left",padx=(6,0),ipady=3)
        self.genres.bind("<<ComboboxSelected>>",lambda _:self.filter())
        self.q.trace_add("write",lambda *args:self.filter())
        leftbar=tk.Frame(left,bg=PANEL)
        leftbar.pack(side="bottom",fill="x",pady=(7,0))
        button(leftbar,"Add shown",self.add_shown).pack(side="left")
        button(leftbar,"Clear",self.clear).pack(side="left",padx=6)
        self.chosen_only=tk.BooleanVar(w,False)
        self.check(leftbar,"Chosen only",self.chosen_only,self.filter).pack(side="right")
        self.models=tree(left,("Add","Model","Source"),(47,179,138))
        buttons=tk.Frame(right,bg=PANEL)
        buttons.pack(fill="x",pady=6)
        for title,value in (("Stock only","stock"),("All","all"),("None","none")):
            button(buttons,title,lambda v=value:self.slots(v)).pack(side="left",padx=(0,5))
        self.repack=tk.BooleanVar(w,True)
        self.allow_shift=self.check(right,"Allow preamp repacking",self.repack,self.summary)
        self.allow_shift.pack(side="bottom",anchor="w",pady=(9,0))
        self.dest=tree(right,("Use","Slot","Current sound","Space"),(45,69,176,96))
        for t in (self.dest,self.models):
            t.bind("<ButtonRelease-1>",lambda event,v=t:self.click(v,v.identify_row(event.y)))
            t.bind("<space>",lambda event,v=t:self.click(v,v.focus()))
        self.output=tk.Frame(w,bg=PANEL,padx=10,pady=10)
        self.summary_text=label(self.output,"",INK,12,True)
        self.summary_text.pack(fill="x",pady=(0,7))
        self.details=label(self.output,"",SOFT,10,wraplength=805,justify="left")
        self.details.pack(side="bottom",fill="x",pady=(5,0))
        self.changes=tree(self.output,("Slots","Current","Replacement","Result"),(80,192,203,245))
        self.changes.bind("<<TreeviewSelect>>",self.detail)
        self.edit()
        self.switch(PAIR if e.view_mode=="Both" else PREONLY if e.suffix else FULL)
        w.grab_set()
        self.name.focus_set()

    def check(self,parent,text,var,fn):
        return tk.Checkbutton(parent,text=text,variable=var,command=fn,font=(FONT,10),
             bg=PANEL,fg=INK,selectcolor=BG,activebackground=PANEL,activeforeground=MINT,cursor="hand2")

    def switch(self,mode):
        if self.busy:return
        self.mode=mode
        if mode not in self.cache:
            gs=columns(self.bank,mode)
            rows=library(self.bank,mode)
            current={i for i,m in enumerate(rows) if any(same(self.bank,g,m,self.original) for g in gs)}
            usable=[g for g in gs if not set(g).intersection(self.original)]
            stock={g[0] for g in usable if unchanged(self.bank,g)}
            self.cache[mode]=(gs,rows,current,stock)
            self.selected[mode]={}
            self.allowed[mode]=stock.copy()
        self.gs,self.rows,self.current,self.stock=self.cache[mode]
        for k,b in self.tabs.items():b.config(bg=MINT if k==mode else EDGE)
        self.allow_shift.config(state="normal" if self.bank.device=="HD Pro X" else "disabled")
        self.help.config(text="Pick favorites first. Earlier choices win ties. Click a slot to keep it. Only slots marked Yes can be replaced.")
        self.chosen_only.set(False)
        self.genres.current(0)
        self.q.set("")
        self.show_slots()
        self.filter()

    def numbers(self,g):
        return " + ".join(f"{self.bank.numbers[k]:02}" for k in g)

    def names(self,g):
        names=[self.bank.label(self.original.get(k,k)) for k in g]
        return names[0] if len(names)==1 or names[1]==names[0]+PRE else " / ".join(names)

    def filter(self):
        q=self.q.get().lower().strip()
        self.models.delete(*self.models.get_children())
        ranks={i:str(n+1) for n,i in enumerate(self.selected[self.mode])}
        order=list(ranks) if self.chosen_only.get() else range(len(self.rows))
        for i in order:
            m=self.rows[i]
            style=genre(m.name)
            if self.genres.current()>0 and style!=self.genres.get():continue
            if q not in (m.name+" "+m.source+" "+style).lower():continue
            chosen=i in self.selected[self.mode]
            if self.chosen_only.get() and not chosen:continue
            self.models.insert("","end",iid=str(i),values=(
                ("Keep" if i in self.current else ranks[i]) if chosen else "Here" if i in self.current else "+",m.name,m.source),
                tags=("edited",) if chosen else ("blocked",) if i in self.current else ())
        self.summary()

    def show_slots(self):
        self.dest.delete(*self.dest.get_children())
        for g in self.gs:
            locked=bool(set(g).intersection(self.original))
            use=g[0] in self.allowed[self.mode]
            space=" / ".join(f"{self.bank.targets[k].capacity:,}" for k in g)
            self.dest.insert("","end",iid=g[0],values=("Lock" if locked else "Yes" if use else "Keep",
                       self.numbers(g),self.names(g),space),
                       tags=("blocked",) if locked else () if use else ("edited",))
        self.summary()

    def slots(self,choice):
        if self.busy:return
        self.allowed[self.mode]=self.stock.copy() if choice=="stock" else (
            {g[0] for g in self.gs if not set(g).intersection(self.original)} if choice=="all" else set())
        self.show_slots()

    def click(self,t,i):
        if not i or self.busy or not t.exists(i):return
        y=t.yview()[0]
        if t is self.models:
            selected=self.selected[self.mode]
            if int(i) in selected:del selected[int(i)]
            else:selected[int(i)]=None
            self.filter()
        else:
            if t.item(i,"values")[0]=="Lock":return
            self.allowed[self.mode].symmetric_difference_update({i})
            self.show_slots()
        t.yview_moveto(y)
        if t.exists(i):t.focus(i)
        return "break"

    def add_shown(self):
        if self.busy:return
        # A bulk click should not fill the POD with different cuts of one amp.
        # Users can still select distinct variants individually.
        names={self.rows[i].name.casefold() for i in self.selected[self.mode].keys()|self.current}
        for iid in self.models.get_children():
            i=int(iid)
            name=self.rows[i].name.casefold()
            if name not in names:
                self.selected[self.mode][i]=None
                names.add(name)
        self.filter()

    def clear(self):
        if not self.busy:
            self.selected[self.mode].clear()
            self.filter()

    def summary(self):
        if self.busy:return
        count=len(self.selected[self.mode])
        room=len(self.allowed[self.mode])
        self.notice.config(text=f"{count} chosen     /     {room} replaceable {'pairs' if self.mode==PAIR else 'slots'}     /     {self.bank.device}",fg=MINT)
        self.hint.config(text=("Add a source in the builder to see more compatible models." if len(self.current)==len(self.rows) else
            "Here means loaded. Click it to keep that model. Add shown picks one per new name."),fg=SOFT)
        self.preview_button.config(state="normal" if count and room else "disabled")

    def start(self):
        if self.busy or not self.selected[self.mode]:return
        self.busy=True
        self.preview_button.config(state="disabled")
        self.notice.config(text="Checking slot sizes and signal paths, then building a temporary image in memory…",fg=MINT)
        self.hint.config(text="No files will be written.")
        self.name.config(state="disabled")
        self.genres.config(state="disabled")
        self.allow_shift.config(state="disabled")
        self.out=out=Queue()
        args=(self.bank,self.original,self.mode,[self.rows[i] for i in self.selected[self.mode]],
              self.allowed[self.mode].copy(),self.repack.get())
        def work():
            try:out.put(optimize(*args))
            except Exception as exc:out.put(str(exc) or type(exc).__name__)
        Thread(target=work,daemon=True).start()
        self.win.after(80,self.poll)

    def poll(self):
        try:r=self.out.get_nowait()
        except Empty:
            self.win.after(80,self.poll)
            return
        self.busy=False
        self.name.config(state="normal")
        self.genres.config(state="readonly")
        self.allow_shift.config(state="normal" if self.bank.device=="HD Pro X" else "disabled")
        if getattr(self,"cancelled",False):
            self.close()
            return
        if isinstance(r,str):
            self.summary()
            self.notice.config(text="Preview stopped. "+r,fg=AMBER)
            return
        self.review(r)

    def review(self,r):
        self.result=r
        self.input.pack_forget()
        self.modebar.pack_forget()
        self.output.pack(fill="both",expand=True)
        self.preview_button.pack_forget()
        self.apply_button.pack(side="right")
        self.apply_button.config(state="normal" if r.placed else "disabled")
        self.back.pack(side="right",padx=7)
        self.help.config(text=f"{self.bank.device}     /     {self.mode}     /     These changes are local until you export.")
        self.summary_text.config(text=f"{len(r.placed)} placed     {len(r.already)} already loaded     {len(r.skipped)} skipped     {len(r.moved)} records moved")
        self.changes.delete(*self.changes.get_children())
        self.notes={}
        def row(cells,note,tag=""):
            key=self.changes.insert("","end",values=cells,tags=(tag,))
            self.notes[key]=note
        for m,o in r.placed:
            action="Repack" if o.overflow else "Fits"
            if m.trial:action+="  /  Experimental"
            row((self.numbers(o.keys),self.names(o.keys),m.name,action),
                f"{self.names(o.keys)} → {m.name}   /   {m.source}   /   {o.used:,} model bytes"+
                (f"   /   Requires {o.overflow:,} extra bytes" if o.overflow else ""), "edited")
        for m,g in r.already:
            row((self.numbers(g),self.names(g),m.name,"Kept"),"Already present. Its slot is reserved.")
        for m,msg in r.skipped:
            row(("—","",m.name,"Skipped   /   "+msg),m.name+"   /   "+msg,"blocked")
        for k,amount in r.moved.items():
            row((self.numbers((k,)),self.names((k,)),"","Moved in storage"),
                f"The record moves {amount:,} bytes earlier. Its slot number stays the same.")
        items=self.changes.get_children()
        if items:self.changes.selection_set(items[0])
        self.notice.config(text=("Repacking is experimental. Slot numbers stay fixed. Some converted preamps may ring or clip."
                                 if r.moved else "Offline preview only. Converted preamps may ring or clip. Audio and DSP load are untested."),fg=AMBER)
        self.hint.config(text="Apply changes the draft only. One Undo restores your previous plan." if r.placed else "Go back and allow more slots or choose different models.")

    def detail(self,*args):
        sel=self.changes.selection()
        if sel:self.details.config(text=self.notes.get(sel[0],""))

    def edit(self):
        self.output.pack_forget()
        self.input.pack(fill="both",expand=True)
        self.modebar.pack(side="right")
        self.apply_button.pack_forget()
        self.back.pack_forget()
        self.preview_button.pack(side="right")
        self.result=None
        if hasattr(self,"mode"):
            self.help.config(text="Pick favorites first. Earlier choices win ties. Only slots marked Yes can be replaced.")
            self.summary()

    def apply(self):
        if not self.result or self.busy:return
        try:apply_to_editor(self.e,self.result)
        except ValueError as exc:
            self.notice.config(text=str(exc),fg=AMBER)
            return
        self.e.notify(f"Auto-placed {len(self.result.placed)} models. Undo restores the whole batch.",MINT)
        self.close()

    def close(self):
        if self.busy:
            self.cancelled=True
            self.notice.config(text="Finishing the offline check. The preview will be discarded.")
            return
        self.e.placement=None
        self.win.destroy()

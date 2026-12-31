"""Companion views for the current editor draft. No device connection."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from bank import Bank, PRE
from studio_ui import BG, PANEL, SOFT, INK, MINT, AMBER, FONT, label, button, tree


def dialog(editor,title,width):
    win=tk.Toplevel(editor.root,bg=BG,padx=18,pady=14)
    win.title("Free HD   /   "+title)
    win.geometry(f"{min(width,win.winfo_screenwidth()-60)}x{min(665,win.winfo_screenheight()-85)}")
    win.minsize(755,470)
    win.transient(editor.root)
    head=tk.Frame(win,bg=BG)
    head.pack(fill="x",pady=(0,8))
    label(head,title,INK,16,True).pack(side="left")
    button(head,"Done",win.destroy,True).pack(side="right")
    hint = {"Tone Library":"Imported models are saved locally. Choose NAM to see your captures.",
            "Tone Workshop":"Select a model and open Details to compare sources.",
            "Effects & cabs":"Drag left to swap, or drag a replacement from the right.",
            "Check firmware":"Preset counts include stored amp references on either path."}
    label(head,hint.get(title,"Edits stay in your draft. Export in the main window."),SOFT,9).pack(side="right",padx=12)
    win.bind("<Escape>",lambda e:win.destroy())
    win.grab_set()
    return win


def apply(editor,changes):
    draft=editor.plan.copy()
    for key,value in changes.items():
        if value==key:
            draft.pop(key,None)
        else:
            draft[key]=value
    if draft!=editor.plan:
        editor.bank.validate(draft)
        editor.history[editor.device].append(editor.plan.copy())
        editor.plans[editor.device]=draft
        editor.refresh()


class Blocks:
    def __init__(self,editor,key=None):
        self.e=editor
        self.bank=editor.bank
        self.win=dialog(editor,"Effects & cabs",1010)
        bar=tk.Frame(self.win,bg=BG)
        bar.pack(fill="x",pady=(4,10))
        self.buttons=[button(bar,title,lambda i=i:self.mode(i)) for i,title in enumerate(("Effects","Cabs"))]
        for b in self.buttons:
            b.pack(side="left",padx=(0,5))
        button(bar,"+ Add HD firmware",self.add).pack(side="right")
        self.picker=ttk.Combobox(bar,state="readonly",font=(FONT,10),width=36)
        self.picker.pack(side="right",padx=9)
        self.picker.bind("<<ComboboxSelected>>",lambda e:self.donors())
        label(bar,"Source",SOFT,10).pack(side="right")
        foot=tk.Frame(self.win,bg=PANEL,padx=12,pady=10)
        foot.pack(side="bottom",fill="x",pady=(10,0))
        self.replace=button(foot,"Replace",self.assign,True)
        self.replace.pack(side="right")
        self.restore=button(foot,"Restore",lambda:self.assign(True))
        self.restore.pack(side="right",padx=8)
        self.hint=label(foot,"",INK,10,True,wraplength=490,justify="left")
        self.hint.pack(side="left")
        content=tk.Frame(self.win,bg=BG)
        content.pack(fill="both",expand=True)
        content.rowconfigure(0,weight=1)
        frames=[]
        for i in range(2):
            content.columnconfigure(i,weight=1,uniform="pair")
            frame=tk.Frame(content,bg=PANEL,padx=8,pady=9)
            frame.grid(row=0,column=i,sticky="nsew",padx=(0,5) if not i else (5,0))
            frames.append(frame)
        left,right=frames
        self.heading=label(left,"",INK,11,True)
        self.heading.pack(fill="x",pady=(0,7))
        self.dest=tree(left,("Slot","Group","In your firmware"),(61,109,202))
        self.source_heading=label(right,"",INK,11,True)
        self.source_heading.pack(fill="x",pady=(0,7))
        self.options=tree(right,("Model","Bytes","Fit"),(184,78,106))
        self.dest.bind("<<TreeviewSelect>>",lambda e:self.donors())
        self.options.bind("<<TreeviewSelect>>",lambda e:self.preview())
        self.options.bind("<Double-1>",lambda event:self.assign() if self.options.identify_row(event.y) else None)
        self.drag=None
        for treeview in (self.dest,self.options):
            treeview.bind("<ButtonPress-1>",self.grab_block,add="+")
            treeview.bind("<B1-Motion>",self.move_block,add="+")
            treeview.bind("<ButtonRelease-1>",self.drop_block,add="+")
        self.sources()
        self.mode(int(bool(key and self.bank.blocks[key].group==3)),key)

    def grab_block(self,event):
        key=event.widget.identify_row(event.y)
        self.drag=(event.widget,key,event.x_root,event.y_root) if key else None

    def placement(self,event):
        if not self.drag:
            return None
        widget,key,x,y=self.drag
        if abs(x-event.x_root)+abs(y-event.y_root)<6:
            return None
        dx=event.x_root-self.dest.winfo_rootx()
        dy=event.y_root-self.dest.winfo_rooty()
        target=self.dest.identify_row(dy) if 0<=dx<self.dest.winfo_width() else None
        if not target or widget==self.dest and target==key:
            return None
        if widget==self.dest:
            return {target:self.e.plan.get(key,key),key:self.e.plan.get(target,target)}
        return {target:self.bank.reference(self.origin,key)}

    def move_block(self,event):
        changes=self.placement(event)
        if changes:
            reason=next((why for k,v in changes.items() if v!=k and (why:=self.bank.issue(k,v))),None)
            key=next(iter(changes))
            msg=("Swap with " if len(changes)==2 else "Replace ")+self.bank.label(self.e.plan.get(key,key))
            self.hint.config(text=reason or msg,fg=AMBER if reason else MINT)
            return "break"

    def drop_block(self,event):
        changes=self.placement(event)
        self.drag=None
        if not changes:
            return
        try:
            apply(self.e,changes)
            self.mode(self.cabs,next(iter(changes)))
        except ValueError as exc:
            self.hint.config(text=str(exc),fg=AMBER)

    def sources(self,selected=None):
        self.banks=[self.bank]+[b for b in self.bank.sources.values() if isinstance(b,Bank) and b.blocks]
        self.picker["values"]=["Current firmware"]+[getattr(b,"display_name",b.source.name)+"   "+b.digest[:7] for b in self.banks[1:]]
        self.picker.current(self.banks.index(selected) if selected in self.banks else 0)

    def add(self):
        path=filedialog.askopenfilename(parent=self.win,title="Add an HD firmware source",
                        filetypes=[("POD HD firmware","*.phf *.offline *.free"),("All files","*")])
        if not path:
            return
        try:
            bank=Bank(None,path)
            if not bank.blocks:
                raise ValueError(bank.section_error)
            bank=self.e.cache(bank)
            self.e.inputs[bank.digest]=bank
            for current in self.e.banks.values():
                current.add_source(bank)
            self.e.list_sources(self.e.source)
            self.sources(bank)
            self.donors()
        except (OSError,ValueError) as exc:
            messagebox.showerror("Add firmware",str(exc),parent=self.win)

    def mode(self,cabs,key=None):
        self.cabs=cabs
        for i,b in enumerate(self.buttons):
            b.config(bg=MINT if i==cabs else BG)
        self.dest.delete(*self.dest.get_children())
        count=0
        for k,b in self.bank.blocks.items():
            if (b.group==3)!=cabs:
                continue
            tags=("edited",) if k in self.e.plan else (("blocked",) if not b.editable else ())
            self.dest.insert("","end",iid=k,values=(b.number+(" *" if k in self.e.plan else ""),b.family,
                               self.bank.label(self.e.plan.get(k,k))),tags=tags)
            count+=1
        self.heading.config(text=f"1   Choose a slot   /   {count} "+("cabs" if cabs else "effects"))
        k=key or self.dest.get_children()[0]
        self.dest.selection_set(k)
        self.dest.see(k)
        self.donors()

    def donors(self):
        if not self.dest.selection():
            return
        self.key=self.dest.selection()[0]
        b=self.bank.blocks[self.key]
        self.origin=self.banks[self.picker.current()]
        self.options.delete(*self.options.get_children())
        self.source_heading.config(text=f"2   Choose a replacement   /   {b.family}")
        first=None
        for key,src in self.origin.blocks.items():
            if src.group!=b.group:
                continue
            ref=self.bank.reference(self.origin,key)
            reason=self.bank.issue(self.key,ref)
            same=ref==self.e.plan.get(self.key,self.key)
            status=("Read only" if not b.editable else "Current" if same else "Controls" if src.controls!=b.controls
                    else "Too large" if reason else "Fits")
            self.options.insert("","end",iid=key,values=(src.name,f"{src.size:,}",status),
                                tags=("blocked",) if reason else ())
            if first is None and not reason and not same:
                first=key
        self.options.selection_set(first or self.options.get_children()[0])
        self.preview()

    def preview(self):
        self.replace.config(state="disabled")
        self.restore.config(state="normal" if self.key in self.e.plan else "disabled")
        if not self.options.selection():
            return
        ref=self.bank.reference(self.origin,self.options.selection()[0])
        old=self.e.plan.get(self.key,self.key)
        reason=self.bank.issue(self.key,ref)
        self.hint.config(text=reason or f"{self.bank.label(old)}   →   {self.bank.label(ref)}",fg=AMBER if reason else INK)
        if not reason and ref!=old:
            self.replace.config(state="normal")

    def assign(self,restore=False):
        if not restore and (not self.options.selection() or self.replace["state"]=="disabled"):
            return
        ref=self.key if restore else self.bank.reference(self.origin,self.options.selection()[0])
        try:
            apply(self.e,{self.key:ref})
            self.mode(self.cabs,self.key)
        except ValueError as exc:
            self.hint.config(text=str(exc),fg=AMBER)


class Panel:
    def __init__(self,editor):
        self.e=editor
        self.win=dialog(editor,"Panel names",990)
        label(self.win,"Full amps and preamps have separate names. The preset title stays unchanged.",
              SOFT,10,wraplength=710,justify="left").pack(fill="x",pady=(0,8))
        bar=tk.Frame(self.win,bg=BG)
        bar.pack(fill="x",pady=(0,8))
        self.buttons=[button(bar,name,lambda i=i:self.render(i)) for i,name in enumerate(("Amps","Effects","Cabs"))]
        for b in self.buttons:
            b.pack(side="left",padx=(0,5))
        self.fix=button(bar,"Use matched amp names",self.repair)
        self.fix.pack(side="right")
        self.font = None
        if editor.bank.device=="HD Pro X":
            from pro_lcd import font_and_directory
            try:
                self.font,_ = font_and_directory(editor.bank.stream)
            except ValueError:
                pass
        self.display = tk.Frame(self.win,bg=BG)
        self.screens = []
        if self.font:
            for i,title in enumerate(("Full amp","Preamp")):
                box=tk.Frame(self.display,bg=BG)
                box.pack(side="left",fill="x",expand=True,padx=4)
                name=label(box,title,SOFT,10,True)
                name.pack(fill="x",pady=(0,4))
                screen=tk.Canvas(box,height=45,width=320,bg="#b6d5ae",highlightthickness=0)
                screen.pack(fill="x")
                screen.bind("<Configure>",self.draw_lcd)
                self.screens.append((name,screen))
        self.note=label(self.win,"",SOFT,10,wraplength=720,justify="left")
        self.note.pack(side="bottom",fill="x",pady=(9,0))
        self.box=tk.Frame(self.win,bg=PANEL)
        self.box.pack(fill="both",expand=True)
        self.render(0)

    def render(self,tab):
        for i,b in enumerate(self.buttons):
            b.config(bg=MINT if i==tab else BG)
        for w in self.box.winfo_children():
            w.destroy()
        bank=self.e.bank
        plan=self.e.plan
        self.repairs={}
        self.display.pack_forget()
        if tab==0:
            from pro_lcd import corrections
            self.repairs=corrections(bank,plan)
            if self.font:
                self.display.pack(fill="x",before=self.box,pady=(0,10))
            self.list=tree(self.box,("Full","Full amp name","Pre","Preamp name","Suggested correction"),(48,181,48,191,180))
            seen=set()
            for k in bank.targets:
                if k in seen:
                    continue
                base=k.removesuffix(PRE)
                pair=[base,base+PRE]
                values=[]
                suggestions=[]
                changed=False
                for key in pair:
                    if key not in bank.targets:
                        values+=["","—"]
                        continue
                    seen.add(key)
                    ref=plan.get(key,key)
                    name=bank.label(ref)
                    number=f"{bank.numbers[key]:02}"
                    values+=[number,name]
                    changed |= name!=key
                    if key in self.repairs:
                        suggestions.append(number+" "+bank.label(self.repairs[key]))
                row=self.list.insert("","end",values=values+["  /  ".join(suggestions)],tags=("edited",) if changed else ())
                if self.e.slot==base:
                    self.list.selection_set(row)
                    self.list.see(row)
            if self.font:
                self.list.bind("<<TreeviewSelect>>",self.draw_lcd)
                self.draw_lcd()
            text=(f"{len(self.repairs)} labels differ from identified models. Review the suggestions before applying them. Undo restores the previous labels."
                  if self.repairs else "No name corrections found for identified models. Unknown data keeps its own label. Gold rows differ from the factory names.")
        else:
            self.list=tree(self.box,("Slot","Category","As opened","Panel name on export"),(80,141,210,230))
            for k,b in bank.blocks.items():
                if (b.group==3)!=(tab==2):
                    continue
                self.list.insert("","end",values=(b.number,b.family,b.name,bank.label(plan.get(k,k))),
                                 tags=("edited",) if k in plan else ())
            text=bank.section_error or "The panel name follows the selected record. Hardware display and audio are untested."
        self.note.config(text=text)
        self.fix.config(state="normal" if self.repairs else "disabled")

    def draw_lcd(self,event=None):
        from pro_lcd import columns
        if not self.display.winfo_manager() or not self.list.selection():
            return
        row=self.list.selection()[0]
        for i,(title,screen) in enumerate(self.screens):
            slot=self.list.set(row,2*i)
            name=self.list.set(row,2*i+1)
            head="Full amp" if not i else "Preamp"
            screen.delete("all")
            try:
                pixels=columns(self.font,name) if slot else b""
            except ValueError:
                pixels=b""
            caption=f"Amp Edit   /   {head}   {slot}    ·    {len(pixels)} px"
            if not pixels:
                caption=head+("   ·   No preview" if slot else "   ·   No paired slot")
            title.config(text=caption)
            scale=max(1,min(4,screen.winfo_width()//128))
            start=(screen.winfo_width()-128*scale)//2+max(0,min(8,128-len(pixels)))*scale
            top=(45-5*scale)//2
            for x,col in enumerate(pixels[:128]):
                for y in range(8):
                    if col&(128>>y):
                        left=start+x*scale
                        up=top+y*scale
                        screen.create_rectangle(left,up,left+scale,up+scale,fill="#132b29",outline="")

    def repair(self):
        if self.repairs:
            apply(self.e,self.repairs)
            self.render(0)

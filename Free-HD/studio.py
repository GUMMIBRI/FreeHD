"""One profile, two independent workspaces, and an explicit Live USB handoff."""
import os
import subprocess
import struct
import tkinter as tk
from tkinter import ttk,filedialog,messagebox
from pathlib import Path
from xml.etree.ElementTree import ParseError

from studio_ui import label,button,INK,SOFT,BG,PANEL,MINT,AMBER,FONT,EDGE
from bank import APP,discover
from gear import Grid,Knob
from gear_art import Artwork
import dt_view
import dt_panel,dt_power
from rig_data import Rig,LOOP,MIC,LANES,EMPTY,offset,text
import live_names
from midi_panel import midi
import pod_link
import usb_panel
import pod_follow
import nam_link

def bar(parent,bg=PANEL,**opts):
    row=tk.Frame(parent,bg=bg,**opts)
    row.pack(fill="x")
    return row

def combo(parent,values,index,callback,width):
    widget=ttk.Combobox(parent,state="readonly",values=values,width=width,font=(FONT,10))
    if 0<=index<len(values):
        widget.current(index)
    widget.bind("<<ComboboxSelected>>",lambda e:callback(widget.current()))
    widget.pack(side="left",padx=(0,9))
    return widget

def clear(frame):
    for child in frame.winfo_children():
        child.destroy()

class Live:
    def __init__(self,suite):
        self.suite=suite
        self.root=suite.root
        self.frame=tk.Frame(self.root,bg=BG)
        self.rig=None
        self.local=None
        self.nam=nam_link.Bindings()
        self.active=0
        self.cabs_off=tk.BooleanVar(self.root,False)
        self.amp_filter=None
        self.loading=False
        self.page=0
        self.process=None
        header=bar(self.frame,padx=14,pady=7)
        button(header,"Open firmware",self.open_profile).pack(side="left")
        if suite.editor.store:
            saved=button(header,"My firmware",lambda:suite.editor.target_menu(saved,self.open_profile))
            saved.pack(side="left",padx=(5,0))
        self.title=label(header,"Select your firmware",INK,10,True)
        self.title.pack(side="left",fill="x",expand=True,padx=10)
        self.actions=[]
        for name,cmd in [("USB",lambda:self.run(lambda:usb_panel.show(self))),("POD MIDI",lambda:self.run(lambda:pod_link.show(self))),("MIDI",lambda:self.run(lambda:midi(self))),
                          ("Save setlist",lambda:self.save(True)),("Save preset",self.save),("Open presets",self.open)]:
            b=button(header,name,cmd)
            b.pack(side="right",padx=(5,0))
            if name=="USB":self.usb_btn=b
            else:self.actions.append(b)
            if name=="Save setlist":self.save_group=b
            if name=="POD MIDI":self.pod_midi=b
        self.status=label(self.frame,"",SOFT,10,wraplength=910,padx=14,pady=6,justify="left")
        self.status.pack(side="bottom",fill="x")
        self.body=tk.Frame(self.frame,bg=BG,padx=12,pady=6)
        self.body.pack(fill="both",expand=True)
        self.sidebar=tk.Frame(self.body,bg=PANEL,padx=9,pady=9,width=225)
        self.sidebar.pack(side="left",fill="y",padx=(0,10))
        self.sidebar.pack_propagate(False)
        self.podbar=tk.Frame(self.sidebar,bg=PANEL)
        self.podbar.pack(fill="x",pady=(0,6))
        self.receive_btn=button(self.podbar,"Receive POD",lambda:self.suite.watch.receive(),True)
        self.receive_btn.pack(fill="x")
        self.follow=tk.BooleanVar(self.root,False)
        self.follow_btn=tk.Checkbutton(self.podbar,text="Follow POD",variable=self.follow,
            command=lambda:self.suite.watch.follow_toggle(),bg=PANEL,fg=INK,selectcolor=BG,
            activebackground=PANEL,activeforeground=MINT,font=(FONT,10,"bold"),anchor="w")
        self.follow_btn.pack(fill="x",pady=3)
        self.back_btn=button(self.podbar,"Back to local setlist",self.back_local)
        self.source_title=label(self.sidebar,"Local setlist",INK,12,True)
        self.source_title.pack(fill="x")
        self.add_btn=button(self.sidebar,"Import into slot",self.import_preset)
        self.add_btn.pack(side="bottom",fill="x",pady=(0,2))
        self.add_btn.config(state="disabled")
        self.group=ttk.Combobox(self.sidebar,state="readonly",font=(FONT,10))
        self.group.bind("<<ComboboxSelected>>",lambda e:self.choose(self.group.current()*64))
        self.group.pack(fill="x",pady=(5,6))
        stack=tk.Frame(self.sidebar,bg=PANEL)
        stack.pack(fill="both",expand=True)
        self.list=tk.Listbox(stack,bd=0,relief="flat",highlightthickness=0,bg=PANEL,fg=INK,
                             selectbackground=MINT,selectforeground=BG,exportselection=False,font=("Consolas",11),
                             activestyle="none")
        scroll=ttk.Scrollbar(stack,command=self.list.yview)
        scroll.pack(side="right",fill="y")
        self.list.config(yscrollcommand=scroll.set)
        self.list.pack(fill="both",expand=True)
        self.list.bind("<<ListboxSelect>>",self.pick)
        right=tk.Frame(self.body,bg=PANEL)
        right.pack(side="left",fill="both",expand=True)
        tone=bar(right,padx=12,pady=6)
        self.address=label(tone,"",MINT,11,True)
        self.address.pack(side="left")
        self.name=tk.Entry(tone,bg=BG,fg=INK,relief="flat",insertbackground=INK,font=(FONT,12,"bold"),width=18)
        self.name.pack(side="left",ipady=4,padx=10)
        self.name.bind("<Return>",lambda e:self.commit())
        self.name.bind("<FocusOut>",lambda e:self.commit())
        self.undo_btn=button(tone,"Undo",self.undo)
        self.undo_btn.pack(side="right")
        self.cab_switch=tk.Checkbutton(tone,text="All cabs off",variable=self.cabs_off,
                         command=self.toggle_cabs,bg=PANEL,fg=INK,selectcolor=BG,activebackground=PANEL,
                         activeforeground=MINT,font=(FONT,10,"bold"),cursor="hand2",state="disabled")
        self.cab_switch.pack(side="right",padx=12)
        self.art=Artwork(self,tone,suite.editor.store.root if suite.editor.store else None)
        self.grid=Grid(right,self)
        self.grid.pack(fill="x")
        self.tools=bar(right,padx=10,pady=3)
        self.section=bar(right,padx=10,pady=5)
        self.params=bar(right,padx=10)
        self.settings=bar(right,padx=10,pady=2)
        self.note=label(right,"",SOFT,9,padx=10,wraplength=700,justify="left")
        self.note.pack(fill="x")
        self.status.config(text="Open a local Pro X or HD500X firmware to edit presets offline. A device read never replaces your draft.")
        for control in self.actions:
            control.config(state="disabled")
        self.name.config(state="disabled")
        self.undo_btn.config(state="disabled")

    def run(self,action):
        try:
            return action()
        except (ValueError,OSError,ParseError,subprocess.SubprocessError,struct.error) as exc:
            self.status.config(text=str(exc),fg=AMBER)
            return False

    def can_leave(self):
        return self.commit() and (not any(r and r.dirty() for r in (self.rig,self.local)) or
            messagebox.askyesno("Unsaved presets","Discard unsaved preset edits, including any local setlist edits?",parent=self.root))

    def show_received(self,cap):
        if not self.commit():return False
        if self.local is not None and self.rig.dirty():return False
        r=pod_follow.preview(self.rig,cap)
        if self.local is None:
            self.local=self.rig
            self.local_selection=(self.active,self.page)
        self.rig=r
        self.active=0
        self.source_title.config(text="POD copy   /   "+r.pod_address,fg=MINT)
        self.back_btn.pack(fill="x",pady=(0,5))
        self.group.config(state="disabled")
        self.cabs_off.set(False)
        self.cab_switch.config(fg=INK)
        self.save_group.config(state="disabled")
        self.pod_midi.config(state="disabled")
        self.add_btn.config(state="disabled")
        self.attach()
        self.status.config(text=f"POD   /   {r.labels[0]}   /   {r.pod_address}    •    Edits stay on this PC. Save preset to keep them.",fg=MINT)
        return True

    def back_local(self):
        if self.local is None:return True
        if not self.commit():return False
        if self.rig.dirty() and not messagebox.askyesno("Unsaved POD copy",
            "Discard edits to this received copy and return to your local setlist?",parent=self.root):return False
        self.suite.watch.stop()
        self.rig,self.local=self.local,None
        self.source_title.config(text="Local setlist",fg=INK)
        self.back_btn.pack_forget()
        self.group.config(state="readonly",values=self.rig.labels)
        self.save_group.config(state="normal")
        self.pod_midi.config(state="normal")
        self.add_btn.config(state="normal")
        self.cabs_off.set(self.rig.cabs_off)
        self.cab_switch.config(fg=MINT if self.rig.cabs_off else INK)
        self.active,page=self.local_selection
        self.choose(self.rig.index,True)
        if page:self.select(self.active,page)
        self.status.config(text="Local setlist restored. Receive POD opens a separate copy.",fg=SOFT)
        return True

    def open_profile(self,path=None):
        path=path or filedialog.askopenfilename(parent=self.root,title="Choose the firmware used on your POD",
                  filetypes=[("POD HD firmware","*.phf *.offline *.free"),("All files","*")])
        if path:
            self.run(lambda:self.load(path))

    def load(self,path,expected=None):
        r=Rig(path)
        if not self.back_local():return False
        if expected and expected!=r.bank.digest:
            raise ValueError("The firmware changed. Reopen the file before transferring it.")
        if self.rig and self.rig.profile.digest==r.profile.digest:
            self.rig.profile.path=r.profile.path
            self.rig.bank.source=r.bank.source
            if self.suite.editor.store:
                note=self.suite.editor.remember_target(r.bank)
                self.status.config(text=note+"   ·   Current preset edits retained.",fg=SOFT)
            self.title.config(text=r.device+"    /    "+getattr(r.bank,"display_name",r.profile.path.name))
            return True
        if not self.can_leave():
            return False
        builder=self.suite.editor
        note=builder.remember_target(r.bank)
        if note and builder.bank:
            builder.list_sources(builder.source)
            builder.library()
        self.rig=r
        self.suite.watch.stop()
        for b in (self.receive_btn,self.follow_btn):b.config(state="normal" if r.device=="HD Pro X" else "disabled")
        self.rig.cabs_off=self.cabs_off.get()
        self.cab_switch.config(state="normal")
        self.add_btn.config(state="normal")
        self.name.config(state="normal")
        for b in self.actions:
            b.config(state="normal")
        self.title.config(text=r.device+"    /    "+getattr(r.bank,"display_name",r.profile.path.name))
        self.attach()
        self.status.config(text=(note+"   ·   " if note else "")+"Setlists from the firmware file. Open a saved bundle to see your own presets.",fg=SOFT)
        if r.cabs_off:
            self.toggle_cabs()
        return True

    def import_preset(self):
        path=filedialog.askopenfilename(parent=self.root,title="Replace the selected slot with a saved preset",
                                        filetypes=[("Preset","*.pxe *.5xe")])
        if not path or not self.commit():
            return
        def work():
            from model_map import TONE,parse_tones
            from firmware import require
            with Path(path).open("rb") as f:
                raw=f.read(TONE+1)
            require(len(raw)==TONE,"Choose one preset.")
            parse_tones(raw,self.rig.device)
            rows,warning=dt_power.read(path,raw,1)
            self.rig.change(raw[40:],rows[0])
            self.choose(self.rig.index,True)
            self.status.config(text=warning or "Imported into the selected slot. Use Undo to restore it or Save setlist to keep the edit.",fg=AMBER if warning else MINT)
        self.run(work)

    def attach(self):
        self.group.config(values=self.rig.labels)
        self.choose(0,True)

    def open(self,path=None):
        path=path or filedialog.askopenfilename(parent=self.root,title="Open preset, setlist or bundle",
                filetypes=[("POD HD","*.pxe *.pxs *.pxb *.5xe *.5xs *.5xb"),("All files","*")])
        if not path or not self.back_local() or not self.can_leave():
            return
        self.suite.watch.stop()
        def work():
            self.rig.open(path)
            self.attach()
            if self.rig.dt_warning:
                self.status.config(text=self.rig.dt_warning,fg=AMBER)
                return
            self.status.config(text="Editing a local copy of "+Path(path).name+
                (". The other 63 slots start blank." if len(self.rig.tones)==64 and Path(path).stat().st_size==4136 else ""),fg=SOFT)
        self.run(work)

    def pick(self,event=None):
        selected=self.list.curselection()
        if selected and not self.loading and self.rig:
            i=self.group.current()*64+selected[0]
            if self.rig.index!=i:
                self.choose(i)

    def commit(self):
        if not self.rig or self.loading:
            return True
        try:
            value=self.name.get()
            if value!=text(self.rig.data[:32]):
                self.rig.rename(value)
                self.sync()
            return True
        except ValueError as exc:
            self.status.config(text=str(exc),fg=AMBER)
            return False

    def sync(self):
        r=self.rig
        if self.local is not None and self.follow.get() and r.dirty():
            self.suite.watch.stop()
            self.status.config(text="Follow paused for local edits. Save preset to keep this copy.",fg=AMBER)
        try:
            self.nam.publish(r)
        except OSError as exc:
            self.status.config(text=f"NAM plug-in link unavailable    /    {exc}",fg=AMBER)
        self.loading=True
        self.group.current(r.index//64)
        top=self.list.yview()[0]
        self.list.delete(0,"end")
        first=r.index//64*64
        for n,t in enumerate(r.tones[first:first+64]):
            marker="*" if r.dirty(first+n) else " "
            number=getattr(r,"pod_address",f"{n//4+1:02}{'ABCD'[n%4]}")
            self.list.insert("end",f"{number}{marker} {text(t[:32])}")
        self.list.selection_set(r.index%64)
        self.list.yview_moveto(top)
        self.list.see(r.index%64)
        self.undo_btn.config(state="normal" if r.history else "disabled")
        self.loading=False

    def choose(self,index,force=False):
        if not force and not self.commit():
            self.sync()
            return
        r=self.rig
        r.index=index
        self.name.delete(0,"end")
        self.name.insert(0,text(r.data[:32]))
        self.address.config(text=getattr(r,"pod_address",f"{index%64//4+1:02}{'ABCD'[index%4]}"))
        self.sync()
        self.select(self.active)

    def undo(self):
        if self.rig:
            self.rig.undo()
            self.choose(self.rig.index,True)

    def save(self,group=False):
        if not self.rig or not self.commit():
            return
        ext=(".px" if self.rig.device=="HD Pro X" else ".5x")+("s" if group else "e")
        path=filedialog.asksaveasfilename(parent=self.root,title="Save "+("setlist" if group else "preset")+("  -  both cabs off" if self.rig.cabs_off else ""),
              filetypes=[("POD HD","*"+ext)],defaultextension=ext,confirmoverwrite=False)
        if path:
            def work():
                if self.rig.save(path,group,approve=self.suite.editor.confirm_save) is False:
                    return
                self.sync()
                note="DT choices saved in .dt.json    /    " if dt_power.companion(path).exists() else ""
                self.status.config(text=note+("Saved with both cabs off    /    " if self.rig.cabs_off else "Verified local copy    /    ")+str(path),fg=MINT)
            self.run(work)

    def toggle_cabs(self):
        if not self.rig:
            return
        self.rig.cabs_off=self.cabs_off.get()
        self.cab_switch.config(fg=MINT if self.rig.cabs_off else INK)
        self.select(self.active,self.page)
        self.status.config(text=("Both cabs are off for every preset and setlist you save. Clear the switch to restore this session’s cab choices."
                                 if self.rig.cabs_off else "Using individual cabinet settings for each preset."),fg=MINT)

    def choose_type(self,pre):
        r=self.rig
        i=self.active
        match=r.counterpart(i,pre)
        if match is not None:
            self.update(lambda:r.replace(i,match))
        else:
            self.select(i,filtered=pre)
            kind="preamp" if pre else "full amp"
            self.note.config(text=f"Choose a {kind} from the list. The current block stays in place until you pick one.",fg=AMBER)

    def usb(self):
        def open_editor():
            if self.process and self.process.poll() is None:
                raise ValueError("Line 6 Edit is already open.")
            self.process=live_names.launch(self.rig.profile)
            self.status.config(text="Use Receive and Send in Line 6 Edit. To transfer a local edit, save the preset and open it there.",fg=MINT)
        self.run(open_editor)

    def update(self,fn):
        self.run(fn)
        self.sync()
        self.select(self.active,self.page)

    def write(self,pos,value):
        self.rig.write(pos,bytes([value]))
        self.sync()
        self.grid.draw()

    def route_to(self,zone,source=None):
        r=self.rig
        i=self.active if source is None else source
        if zone==6:
            if i<2:
                self.status.config(text="Select a pedal or cab to remove it. For an amp, choose No amp in the model menu.",fg=AMBER)
                return
            self.keep(i,True)
        elif i>=4:
            if self.run(lambda:r.move_lane(i,zone)) is not False:
                self.select(i)
                self.status.config(text=f"FX {i-3}   /   {LANES[zone]}   /   Save preset to keep this route.",fg=MINT)
        else:
            self.status.config(text="Select a pedal first, or drag one onto a path. Drag a cabinet to the other cabinet to swap.",fg=AMBER)

    def keep(self,i,remove=False):
        name=self.rig.name(i)
        if self.run(lambda:self.rig.keep(i,remove)) is not False:
            self.select(i)
            self.status.config(text=name+" is in the tray. Select a matching slot in any preset, then open Tray to place it.",fg=MINT)

    def paste(self,i,item):
        if self.run(lambda:self.rig.paste(i,item)) is not False:
            self.select(i)
            self.status.config(text=item[0]+" placed. The previous block, if any, is in the tray.",fg=MINT)

    def popup(self,widget,items):
        if getattr(self,"menu",None):
            self.menu.destroy()
        self.menu=menu=tk.Menu(self.root,tearoff=False,font=(FONT,10),background=PANEL,foreground=INK,
                     activebackground=MINT,activeforeground=BG)
        for name,fn in items:
            if name is None:
                menu.add_separator()
            else:
                menu.add_command(label=name,command=fn,state="normal" if fn else "disabled")
        try:
            menu.tk_popup(widget.winfo_rootx(),widget.winfo_rooty()+widget.winfo_height())
        finally:
            menu.grab_release()

    def from_preset(self):
        i=self.active
        ext="*.pxe" if self.rig.device=="HD Pro X" else "*.5xe"
        file=filedialog.askopenfilename(parent=self.root,title="Copy a block from a preset",filetypes=[("Preset",ext)])
        if not file:
            return
        def read():
            choices=self.rig.preset_blocks(file,i)
            self.popup(self.tray_btn,[(name,lambda v=item:self.paste(i,v)) for name,item in choices])
        self.run(read)

    def tray(self):
        i=self.active
        items=[("Copy from saved preset...",self.from_preset),(None,None)]
        usable=[v for v in self.rig.tray if (i<4)==bool(v[2])]
        for n,item in enumerate(usable,1):
            items.append((f"{n:02}   {item[0]}",lambda v=item:self.paste(i,v)))
        if not usable:
            items.append(("Keep a cab here" if i<4 else "Keep an effect here",None))
        self.popup(self.tray_btn,items)

    def put_loop(self,i):
        r=self.rig
        current=r.find_loop()
        if current is not None:
            self.select(current)
            return
        def place():
            if r.code(i)!=EMPTY[i]:
                r.keep(i)
            r.replace(i,LOOP)
        if self.run(place) is not False:
            self.select(i)
            self.status.config(text="FX Loop added. Choose a path or drag SEND / RTN into place. Replaced effects stay in the tray.",fg=MINT)

    def loop(self):
        r=self.rig
        loop=r.find_loop()
        if loop is not None:
            self.select(loop)
            return
        targets=sorted(r.order(),key=lambda i:r.code(i)!=EMPTY[i])
        self.popup(self.loop_btn,[(f"FX {i-3}    "+("Add here" if r.code(i)==EMPTY[i] else "Replace "+r.name(i))
                              +"    /    "+LANES[r.data[offset(i)+5]],lambda i=i:self.put_loop(i)) for i in targets
                              if r.data[offset(i)+5]<6])

    def draw_tools(self):
        clear(self.tools)
        r,i=self.rig,self.active
        loop=r.find_loop()
        caption="+ FX Loop" if loop is None else f"FX Loop   /   FX {loop-3}"+("   Off" if not r.data[offset(loop)+8] else "")
        self.loop_btn=button(self.tools,caption,self.loop,loop is not None)
        self.loop_btn.pack(side="left",padx=(0,7))
        if i<2:
            label(self.tools,"Select a pedal or cab to copy it between presets.",SOFT,10).pack(side="left",padx=6)
            return
        blocked=i<4 and r.cabs_off
        b=button(self.tools,"Keep a copy",lambda:self.keep(i))
        b.pack(side="left",padx=(0,7))
        if blocked or r.code(i) not in r.entries:
            b.config(state="disabled")
        n=sum((i<4)==bool(v[2]) for v in r.tray)
        self.tray_btn=button(self.tools,("Cab tray" if i<4 else "FX tray")+f"  ({n})",self.tray,n>0)
        self.tray_btn.pack(side="left",padx=(0,7))
        if blocked:
            self.tray_btn.config(state="disabled")
        if not blocked and i<4:
            button(self.tools,"Swap cabs",lambda:self.update(r.swap_cabs)).pack(side="left")

    def select(self,i,page=0,filtered=None):
        if not self.rig:
            return
        self.active=i
        self.page=page
        self.sync()
        self.grid.draw()
        self.draw_tools()
        for f in (self.section,self.params,self.settings):
            clear(f)
        r=self.rig
        code=r.code(i)
        p=offset(i)
        name=("Amp A","Amp B","Cab A","Cab B")[i] if i<4 else f"FX {i-3}"
        label(self.section,name,INK,11,True).pack(side="left",padx=(0,8))
        if i in (2,3) and r.cabs_off:
            label(self.section,"Bypassed",MINT,11,True).pack(side="left",padx=8)
            label(self.params,"Saved choice in this session    /    "+r.name(i),INK,11,pady=15).pack(fill="x")
            self.note.config(text="Clear All cabs off to edit the original cabinet choices.",fg=SOFT)
            return
        self.note.config(fg=SOFT)
        pool=r.pool(i)
        if i<2:
            pre=r.preamp(code) if filtered is None else filtered
            self.amp_filter=combo(self.section,("Full amp","Preamp"),int(pre),lambda n:self.choose_type(bool(n)),10)
            pool=r.amp_choices(pre)
        values=[EMPTY[i]]
        legend=["No amp" if i<2 else "No cab" if i<4 else "Empty"]
        for j,entry in enumerate(pool):
            values.append(entry.code)
            prefix=(f"{r.bank.numbers[r.amp_keys[entry.code]]:02}   " if i<2 else entry.family+"   /   " if i>=4 else "")
            legend.append(prefix+entry.name+(f" [{j+1}]" if i>=2 and r.duplicates[entry.name]>1 else ""))
        def swap(index):
            if i>=2 and index==0 and code in r.entries:
                self.keep(i,True)
            else:
                self.update(lambda:r.replace(i,values[index]))
        picker=combo(self.section,legend,values.index(code) if code in values else -1,swap,26 if i<2 else 29)
        self.model_picker=picker
        if code not in values:
            picker.set(("Choose a preamp" if filtered else "Choose a full amp") if filtered is not None else r.name(i))
        if code in r.entries and (i<2 or i>=4):
            combo(self.section,["Bypass","On"],int(r.data[p+8]==1),lambda v:self.write(p+8,v),7)
            if i>=4:
                combo(self.section,LANES,r.data[p+5],lambda v:self.update(lambda:r.move(i,i,v)),13)
        if i<2:
            if code in r.amp_keys:
                try:
                    linked=self.nam.read(r,i)
                except OSError:
                    linked={}
                caption="NAM   /   "+linked["name"][:20] if linked else "NAM Slot"
                button(self.section,caption,lambda:nam_link.show(self,i),bool(linked)).pack(side="left")
            dt_panel.draw(self,i,bar,combo)
        if i in (2,3):
            label(self.settings,"Microphone",SOFT,10).pack(side="left",padx=(0,6))
            combo(self.settings,MIC,r.data[4088+i-2],lambda ix:self.write(4088+i-2,ix),18)
        if i>=4:
            label(self.settings,"Footswitch",SOFT,10).pack(side="left",padx=(0,6))
            combo(self.settings,["None"]+[f"FS {j}" for j in range(1,9)]+["EXP toe"],r.data[p+12],
                  lambda ix:self.write(p+12,ix),11)
            label(self.settings,"Move to",SOFT,10).pack(side="left",padx=(0,6))
            combo(self.settings,[f"Position {j+1}" for j in range(8)],r.order().index(i),
                  lambda ix:self.update(lambda:r.move(i,r.order()[ix])),12)
        params=r.parameters(i)
        if i in (2,3) and code in r.entries:
            pos=3404+8*(i-2)
            value=struct.unpack_from(">f",r.data,pos)[0]
            if 0<=value<=1:
                params.append(("E.R.",pos,value))
        def setparam(pos,val):
            r.write(pos,struct.pack(">f",val))
            self.sync()
        for title,pos,val in params:
            Knob(self.params,title,val,lambda v,p=pos:setparam(p,v)).pack(side="left",fill="x",expand=True)
        if not params:
            label(self.params,"Select a model above." if code not in r.entries else "No additional recorded controls.",
                  SOFT,10,pady=18).pack(fill="x")
        self.note.config(text="Voice selects a DT memory. Topology sets negative feedback. Boost, B+ and Cap are DT50 only." if i<2 else
                         "Drag knobs up or down. Remove sends a pedal or cab to the tray for this session. Save preset to keep edits.")

class Studio:
    def __init__(self,root,builder,profile=None,*,offline=True):
        from family_hub import Hub
        from device_watch import Watch
        self.root=root
        self.editor=builder
        self.active=0
        root.minsize(min(root.winfo_screenwidth()-24,1100),min(root.winfo_screenheight()-70,770))
        root.geometry(f"{min(1190,root.winfo_screenwidth()-30)}x{min(860,root.winfo_screenheight()-65)}")
        for widget in root.pack_slaves():
            widget.pack_forget()
        header=bar(root,bg="#131619",padx=16,pady=7)
        label(header,"FREE  HD",MINT,15,True).pack(side="left",padx=(0,23))
        self.tabs=[]
        for j,t in enumerate(("Live Editor","CFW Builder")):
            b=button(header,t,lambda j=j:self.tab(j))
            b.pack(side="left",padx=(0,6))
            self.tabs.append(b)
        self.switch=button(header,"Use this firmware",self.transfer)
        self.switch.pack(side="right")
        self.mode=label(header,"",SOFT,10)
        self.hub=Hub(self)
        self.live=Live(self)
        self.watch=Watch(self,header,offline)
        self.offline=offline
        root.report_callback_exception=lambda typ,e,tb:messagebox.showerror("Free HD",str(e) or typ.__name__,parent=root)
        builder.artwork=self.live.art
        dt_title="DT models  30+30"
        if dt_view.ACTIVE.exists():
            try:
                dt_title=dt_view.from_file(dt_view.ACTIVE)["device"]+"  30+30"
            except (ValueError,OSError):
                pass
        self.live.dt_btn=button(header,dt_title,lambda:dt_view.show(self.live))
        self.live.dt_btn.pack(side="left",padx=6)
        self.library_btn=button(header,"Tone Library",self.show_library)
        self.library_btn.pack(side="left",padx=4)
        helper=APP/"Free HD Tone Match.lnk"
        if helper.is_file():
            self.match_btn=button(header,"Tone Match",lambda:os.startfile(str(helper)))
            self.match_btn.pack(side="left",padx=4)
        self.tab(0)
        root.protocol("WM_DELETE_WINDOW",self.close)
        for event,fn in [("<Control-s>",lambda:self.live.save() if not self.active else builder.save() if builder.bank else None),
                         ("<Control-z>",lambda:self.live.undo() if not self.active else builder.undo()),
                         ("<Control-e>",lambda:builder.export() if self.active and builder.bank else None),
                         ("<Control-f>",lambda:builder.search.focus_set() if self.active and builder.bank else None),
                         ("<Control-o>",lambda:builder.open_firmware() if self.active else self.live.open_profile())]:
            root.bind(event,lambda e,fn=fn,key=event[-2]:self.hub.shortcuts(key,fn))
        if profile and Path(profile).suffix.lower()==".json":
            self.tab(1)
            builder.open_firmware(profile)
        else:
            candidates=discover()
            default=APP/"startup-profile.txt"
            preferred=None
            if default.is_file():
                try:
                    with default.open(encoding="utf-8-sig") as f:
                        location=Path(f.readline(1024).strip())
                    if location.is_absolute() and not location.drive.startswith("\\\\") and location.is_file():
                        preferred=location
                except (OSError,ValueError):
                    pass
            path=profile or preferred or candidates.get("HD Pro X") or candidates.get("HD500X")
            if not path and builder.store and builder.saved_targets():
                path=builder.saved_targets()[0].source
            if path:
                self.live.open_profile(path)

    def show_library(self):
        return self.editor.show_library()

    def tab(self,index):
        self.active=index
        self.hub.hide()
        self.live.frame.pack_forget()
        e=self.editor
        for f in (e.start_page,e.workspace):
            if f is not None:
                f.pack_forget()
        if index:self.hub.show()
        else:self.live.frame.pack(fill="both",expand=True)
        self.watch.reset()
        self.root.title("Free HD 0.5.3   /   "+("CFW Builder   ·   "+self.hub.family if index else "Live Editor"))
        for j,b in enumerate(self.tabs):
            b.config(bg=MINT if j==index else EDGE)
        self.mode.config(text="Builder to Live" if index else "Live to Builder")
        if not index or self.hub.family=="HD":self.switch.pack(side="right")
        else:self.switch.pack_forget()

    def transfer(self):
        e=self.editor
        if self.active:
            if not e.bank:
                return e.open_firmware()
            exported=e.current_export() if e.plan else None
            if exported:
                path,expected=exported
            elif e.plan:
                if not messagebox.askyesno("Use the draft in Live Editor",
                         "Export this draft and open its names in Live Editor?",parent=self.root):
                    return
                path=e.export()
                if not path:
                    return
                expected=e.last_export[e.device][3]
            else:
                path,expected=e.bank.source,e.bank.digest
            if self.live.run(lambda:self.live.load(path,expected)):
                self.tab(0)
        elif self.live.rig:
            from firmware import read_image
            import hashlib
            rig=self.live.rig
            try:
                if hashlib.sha256(read_image(rig.profile.path)).hexdigest()!=rig.bank.digest:
                    raise ValueError("File changed on disk. Open the updated firmware first.")
            except (ValueError,OSError) as exc:
                return messagebox.showerror("Open in CFW Builder",str(exc),parent=self.root)
            self.hub.choose("HD")
            e.open_firmware(rig.profile.path)
        else:
            self.live.open_profile()

    def close(self):
        if self.hub.can_leave() and self.live.can_leave():
            if self.editor.close():
                self.watch.cancel.set()
                for app in self.hub.apps.values():
                    if app.session:app.session.close()
                    if app.finder:app.finder.close()

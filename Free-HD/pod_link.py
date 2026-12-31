"""Optional DIN preset control. Only explicit sends. Incoming events never transmit."""
import ctypes as c
from ctypes import wintypes as w
from queue import SimpleQueue, Empty
import tkinter as tk
from tkinter import ttk,filedialog
import re
from midi_panel import ports, packet, send
from studio_ui import BG, PANEL, SOFT, MINT, AMBER, INK, FONT, button, label
from rig_data import text, offset, word

def address(n):
    if not 0<=n<64:raise ValueError("Invalid preset")
    return f"{n//4+1:02}{'ABCD'[n%4]}"

def incoming(data,ch):
    status=data&255
    key=(data>>8)&255
    value=(data>>16)&255
    if not 1<=ch<=16 or status&15!=ch-1:return
    if status>>4==12 and key<64:return "preset",key
    if status>>4==11 and key in (0,32) and value<8:return "bank",value

def commands(ch,preset,bank=None):
    address(preset)
    if bank is not None and not 0<=bank<8:raise ValueError("Invalid setlist")
    return ([] if bank is None else [packet(ch,0,0),packet(ch,32,bank)])+[packet(ch,preset)]

def display(rig,i):
    tone=rig.tones[i]
    def name(j):
        code=word(tone,offset(j))
        return "Off" if code&65535==65535 else rig.names.get(code,"Unknown")
    return f"{address(i%64)}   {text(tone[:32])}    •    A   {name(0)}    /    B   {name(1)}"

def adapter(name):
    return bool(re.fullmatch(r"(?:\d+- )?USB MIDI Interface(?: \[\d+\])?",name,re.I))

class InCaps(c.Structure):
    _fields_=[("mid",w.WORD),("pid",w.WORD),("version",w.DWORD),("name",w.WCHAR*32),("support",w.DWORD)]

def inputs():
    api=c.windll.winmm
    result=[]
    for i in range(api.midiInGetNumDevs()):
        cap=InCaps()
        if not api.midiInGetDevCapsW(i,c.byref(cap),c.sizeof(cap)) and adapter(cap.name):
            result.append((i,cap.name))
    return result

def unique(items):
    found=[p for p in items if adapter(p[1])]
    if len(found)!=1:raise ValueError("Connect one USB MIDI Interface. No other port will be used.")
    return found[0]

class Listener:
    def __init__(self):
        port=unique(inputs())
        self.events=SimpleQueue()
        self.handle=c.c_void_p()
        self.api=c.windll.winmm
        callback=c.WINFUNCTYPE(None,c.c_void_p,w.UINT,c.c_size_t,c.c_size_t,c.c_size_t)
        def receive(handle,msg,instance,p1,p2):
            if msg==0x3c3 and p1&0xf0 in (0xb0,0xc0):self.events.put(p1)
            elif msg in (0x3c2,0x3c5,0x3cc):self.events.put(None)
        self.callback=callback(receive)
        if self.api.midiInOpen(c.byref(self.handle),port[0],self.callback,0,0x30000):
            raise ValueError("Cannot open MIDI input. Close the other MIDI client and retry.")
        if self.api.midiInStart(self.handle):
            self.close()
            raise ValueError("Could not start MIDI input.")
    def close(self):
        if self.handle.value:
            self.api.midiInStop(self.handle)
            self.api.midiInReset(self.handle)
            self.api.midiInClose(self.handle)
            self.handle.value=None

class PodLink:
    def __init__(self,live):
        self.live=live
        self.rig=live.rig
        self.listener=None
        self.job=None
        self.received=None
        win=self.win=tk.Toplevel(live.root)
        win.title("Free HD   /   POD via MIDI")
        win.configure(bg=BG,padx=18,pady=16)
        win.transient(live.root)
        win.protocol("WM_DELETE_WINDOW",self.close)
        win.bind("<Destroy>",self.destroy,add="+")
        label(win,"POD HD Pro X    /    MIDI",MINT,14,True).pack(fill="x")
        label(win,"Connect POD OUT to adapter IN for following. Reverse the direction for recall.\nUse both cables for both functions. POD USB audio is unused.",SOFT,10).pack(fill="x",pady=(5,12))
        box=tk.Frame(win,bg=PANEL,padx=12,pady=10)
        box.pack(fill="x")
        label(box,"Local preset map",INK,10,True).pack(fill="x")
        self.summary=label(box,"",MINT,12,True,wraplength=580,justify="left")
        self.summary.pack(fill="x",pady=5)
        self.source=label(box,"",SOFT,10,wraplength=570)
        self.source.pack(fill="x")
        row=tk.Frame(win,bg=BG)
        row.pack(fill="x",pady=12)
        label(row,"Channel  ",SOFT).pack(side="left")
        self.channel=ttk.Combobox(row,width=4,state="readonly",values=list(range(1,17)))
        self.channel.current(0)
        self.channel.pack(side="left")
        self.follow=button(row,"Follow POD",self.toggle,True)
        self.follow.pack(side="left",padx=10)
        self.bank=tk.BooleanVar(win,False)
        self.include=tk.Checkbutton(row,text="Include setlist",bg=BG,fg=INK,selectcolor=PANEL,activebackground=BG,
                                     activeforeground=INK,variable=self.bank,font=(FONT,10))
        self.include.pack(side="left")
        self.recall=button(row,"Recall on POD",self.recall_one)
        self.recall.pack(side="right")
        self.log=label(win,"Idle. Select a preset in Free HD and click Recall, or click Follow and turn PRESETS on the POD.",SOFT,10,wraplength=580,justify="left",height=3)
        self.log.pack(fill="x")
        label(win,"Recall can discard unsaved POD changes. Follow changes the local selection only.\nNames and knob values come from your file. No patch or volume writes.",AMBER,9).pack(fill="x")
        button(win,"Inspect saved USB reply",self.inspect_file).pack(anchor="w",pady=(8,0))
        self.tick()
    def inspect_file(self):
        from prox_reply import inspect,describe
        path=filedialog.askopenfilename(parent=self.win,title="Inspect an inbound Pro X payload",filetypes=[("Raw inbound replies","*.bin *.gbci")])
        if not path:return
        try:
            with open(path,"rb") as stream:state=inspect(stream.read(2**20+1))
            self.log.config(text="Saved reply  /  "+describe(state,self.rig),fg=MINT)
        except (OSError,ValueError) as exc:self.log.config(text=str(exc),fg=AMBER)
    def stop(self):
        if self.listener:
            self.listener.close()
            self.listener=None
        self.received=None
    def destroy(self,event):
        if event.widget==self.win:
            if self.job is not None:self.win.after_cancel(self.job)
            self.stop()
            self.live.podlink=None
    def close(self):
        self.win.destroy()
    def idle(self,reason):
        self.stop()
        self.channel.config(state="readonly")
        self.follow.config(text="Follow POD")
        self.log.config(text=reason,fg=SOFT)
    def toggle(self):
        if self.listener:return self.idle("Following stopped.")
        try:self.listener=Listener()
        except (ValueError,OSError) as exc:return self.log.config(text=str(exc),fg=AMBER)
        self.channel.config(state="disabled")
        self.follow.config(text="Stop following")
        self.log.config(text="Listening. Select a setlist or preset on the POD. Until a bank arrives, the displayed local setlist is assumed.",fg=MINT)
    def recall_one(self):
        if self.rig is not self.live.rig:return self.close()
        try:
            if not self.live.commit():return
            r=self.rig
            i=r.index
            b=i//64 if self.bank.get() and len(r.tones)==512 else None
            send(unique(ports()),commands(self.channel.current()+1,i%64,b))
            which="current setlist" if b is None else f"setlist {b+1}"
            self.log.config(text=f"Sent {address(i%64)} in {which}. No readback. The POD recalls its stored version. Local edits stay here.",fg=AMBER)
            self.received=None
        except (ValueError,OSError) as exc:self.log.config(text=str(exc),fg=AMBER)
    def accept(self,data):
        if data is None:return self.idle("MIDI input lost. Check the cable and reconnect.")
        item=incoming(data,self.channel.current()+1)
        if item is None:return
        kind,n=item
        if kind=="bank":
            self.received=n
            self.log.config(text=f"Received setlist {n+1}. Waiting for a preset.",fg=MINT)
            return
        r=self.rig
        if len(r.tones)==64:
            idx=n
            source="Mapped to the single open setlist"
        else:
            bank=self.received if self.received is not None else r.index//64
            idx=64*bank+n
            source=f"Setlist {bank+1} "+("received" if self.received is not None else "assumed from Free HD")
        if idx>=len(r.tones) or not self.live.commit():return self.idle("Cannot map this selection. Check the local preset file.")
        self.live.choose(idx,True)
        self.log.config(text=f"Received {address(n)}. {source}. Check that your file matches the POD.",fg=MINT)
    def tick(self):
        self.job=None
        r=self.live.rig
        if r is not self.rig or getattr(self,'map_id',id(r.tones))!=id(r.tones):return self.close()
        self.map_id=id(r.tones)
        if self.listener:
            for _ in range(64):
                if not self.listener:break
                try:event=self.listener.events.get_nowait()
                except Empty:break
                self.accept(event)
        self.summary.config(text=display(r,r.index))
        self.source.config(text=f"{r.labels[r.index//64]}    /    "+(r.path.name if r.path else r.profile.path.name))
        self.include.config(state="normal" if len(r.tones)==512 else "disabled")
        self.job=self.win.after(90,self.tick)

def show(live):
    if hasattr(live.rig,"pod_address") or getattr(getattr(live.suite,"watch",None),"busy",False):
        raise ValueError("Finish receiving and return to the local setlist before using POD MIDI.")
    if getattr(live,'podlink',None):
        live.podlink.win.lift()
        return
    if live.rig.device!="HD Pro X":raise ValueError("Open an HD Pro X firmware file first.")
    live.podlink=PodLink(live)

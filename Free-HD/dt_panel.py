"""DT preset controls and user-initiated hardware review."""
import tkinter as tk
from tkinter import ttk,messagebox
from queue import Queue,Empty
from threading import Thread
from studio_ui import BG,SOFT,INK,MINT,AMBER,FONT,label,button
from dt_power import DT,EXTRAS,VOICES,controls,messages
import dt_link

def draw(live,side,bar,combo):
    r=live.rig
    row=bar(live.settings,pady=2)
    label(row,"DT  ·  "+"AB"[side],MINT,10,True,width=8).pack(side="left")
    live.dt_fields={}
    for j,(name,choices,values) in enumerate(DT):
        p=3116+8*side+j
        label(row,name,SOFT,9).pack(side="left",padx=(0,4))
        box=combo(row,choices,values.index(r.data[p]) if r.data[p] in values else -1,
                  lambda ix,p=p,v=values:live.write(p,v[ix]),(16,5,9)[j])
        live.dt_fields[name]=box
    button(row,"DT MIDI…",lambda:review(live,side)).pack(side="right")
    row=bar(live.settings,pady=2)
    label(row,"MIDI",MINT,10,True,width=8).pack(side="left")
    def update(j,ix):
        r.set_dt(side,j,ix)
        live.sync()
        live.note.config(text="Saved beside the preset in .dt.json. Use DT MIDI to recall a voice or apply power settings.")
    for j,(name,choices) in enumerate(EXTRAS):
        label(row,name,SOFT,9).pack(side="left",padx=(0,4))
        live.dt_fields[name]=combo(row,choices,r.dt_rows[r.index][side][j],
                                  lambda ix,j=j:update(j,ix),(7,9,7,6)[j])

def review(live,side):
    r=live.rig
    data=r.data
    options=r.dt_rows[r.index][side]
    voice=options[0]-1
    dest=VOICES[voice] if voice>=0 else "Off"
    w=tk.Toplevel(live.root,bg=BG,padx=18,pady=15)
    w.title("Free HD   /   DT MIDI")
    w.transient(live.root)
    w.grab_set()
    def line(s,color=SOFT,size=10,bold=False):
        l=label(w,s,color,size,bold,justify="left",wraplength=595)
        l.pack(fill="x",pady=4)
        return l
    line("Amp "+"AB"[side]+"    →    DT voice "+dest,MINT,16,True)
    try:
        values=controls(data,side)
        native=[f"{n}  {c[v.index(x)]}" for (n,c,v),x in zip(DT,values)]
    except ValueError:native=["Unknown preset values"]
    line("   ·   ".join(native+[f"{n}  {c[x]}" for (n,c),x in zip(EXTRAS[1:],options[1:])]),INK,10,True)
    line("Voice recalls one of the eight DT memories. Topology sets negative feedback separately. Recall alone leaves stored power settings intact.")
    line("12AX7 boost works in Normal volume mode. B+ selects phase inverter voltage. Cap selects the feedback capacitor. These three controls are DT50 only.")
    line("Connect both MIDI cables directly to the DT. The POD USB connection is separate.")
    handles=[]
    for name in ("MIDI IN","MIDI OUT"):
        f=tk.Frame(w,bg=BG)
        f.pack(fill="x",pady=3)
        label(f,name,INK,10,True,width=12).pack(side="left")
        box=ttk.Combobox(f,state="readonly",width=45,font=(FONT,10))
        box.pack(side="left",expand=True,fill="x")
        handles.append(box)
    line("DT readback",MINT,11,True)
    report=line("Scan ports, choose the DT adapter and click Read DT.",INK)
    info=line("Keep Master down and the amp in standby. Changes may persist on the amp. Never switch channels during a send.",AMBER)
    buttons=tk.Frame(w,bg=BG)
    buttons.pack(fill="x",pady=(6,0))
    result=None
    busy=False
    queue=Queue()
    def refresh(*args):
        nonlocal result
        result=None
        report.config(text="Choose both ports and read the DT.")
        enable()
    def enable():
        valid=all(x.get() for x in handles)
        ok=result is not None and voice>=0
        can_apply=False
        if ok:
            try:messages(data,side,options,*result[:3])
            except ValueError as exc:info.config(text=str(exc))
            else:can_apply=True
        for b,on in ((scan,True),(read,valid),(recall,ok and result[1]!=voice),(apply,can_apply),(close,True)):
            b.config(state="normal" if on and not busy else "disabled")
        for x in handles:x.config(state="disabled" if busy else "readonly")
    def poll(action):
        nonlocal busy,result
        try:reply=queue.get_nowait()
        except Empty:
            w.after(65,poll,action)
            return
        busy=False
        result=None
        if isinstance(reply,Exception):
            report.config(text=str(reply) or "MIDI operation failed.")
            info.config(text="No automatic retry. Check the amp before continuing.")
        elif action=="scan":
            for x,names in zip(handles,reply):
                x.set("")
                x.config(values=names)
            report.config(text="Choose the MIDI input and output." if all(reply) else "MIDI input or output unavailable.")
        else:
            result=reply
            report.config(text=dt_link.summary(result))
            info.config(text=("Confirmed on readback. " if action!="read" else "")+
                        ("Select a voice in the editor to enable recall." if voice<0 else "Apply writes the shown settings to this voice. Keep leaves that control unchanged."))
        enable()
    def run(action):
        nonlocal busy
        if busy:return
        if action in ("recall","apply"):
            prompt=("Recall DT "+dest+" only?" if action=="recall" else "Write Amp "+"AB"[side]+" power settings to DT "+dest+"? The amp can remember these changes.")
            if not messagebox.askokcancel("DT MIDI",prompt+"\nKeep Master down, amp in standby and do not switch voices.",parent=w,icon="warning",default="cancel"):return
        args=(*(x.get() for x in handles),action,data,side,options,result[0] if result else None)
        def task():
            try:queue.put(dt_link.ports() if action=="scan" else dt_link.transfer(*args))
            except Exception as exc:queue.put(exc)
        busy=True
        enable()
        report.config(text="Scanning ports…" if action=="scan" else "Checking DT identity and voice…")
        Thread(target=task,daemon=True).start()
        w.after(65,poll,action)
    for x in handles:x.bind("<<ComboboxSelected>>",refresh)
    def action(title,name,accent=False):
        b=button(buttons,title,lambda:run(name),accent)
        b.pack(side="left",padx=(0,6))
        return b
    scan=action("Scan ports","scan")
    read=action("Read DT","read",True)
    recall=action("Recall voice","recall")
    apply=action("Apply power settings","apply")
    close=button(buttons,"Close",w.destroy)
    close.pack(side="right")
    w.protocol("WM_DELETE_WINDOW",lambda:None if busy else w.destroy())
    enable()
    return w

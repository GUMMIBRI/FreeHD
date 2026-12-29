"""One explicit MIDI Out operation per button press. No port held while editing."""
import ctypes as c
from ctypes import wintypes as w
import tkinter as tk
from tkinter import ttk, messagebox
from studio_ui import BG, SOFT, INK, AMBER, label, button
from firmware import require

class Caps(c.Structure):
    _fields_=[("mid",w.WORD),("pid",w.WORD),("version",w.DWORD),("name",w.WCHAR*32),
              ("tech",w.WORD),("voices",w.WORD),("notes",w.WORD),("mask",w.WORD),("flags",w.DWORD)]

def ports():
    out=[]
    m=c.windll.winmm
    for i in range(m.midiOutGetNumDevs()):
        caps=Caps()
        if not m.midiOutGetDevCapsW(i,c.byref(caps),c.sizeof(caps)):
            out.append((i,caps.name))
    return out

def packet(channel,number,value=None):
    require(1<=channel<=16 and 0<=number<128 and (value is None or 0<=value<128),"Invalid MIDI data.")
    return (0xc0 if value is None else 0xb0)+channel-1+(number<<8)+((value or 0)<<16)

def send(port,words):
    require(port in ports(),"Port changed. Reopen MIDI and choose a port.")
    m=c.windll.winmm
    handle=c.c_void_p()
    require(not m.midiOutOpen(c.byref(handle),port[0],0,0,0),"Windows could not open this output. Check the selected port.")
    try:
        for data in words:
            require(not m.midiOutShortMsg(handle,data),"Windows rejected a MIDI message. Check the device.")
    finally:
        m.midiOutClose(handle)

def midi(live):
    win=tk.Toplevel(live.frame,bg=BG,padx=20,pady=15)
    win.title("Free HD   /   MIDI out")
    win.transient(live.root)
    win.grab_set()
    label(win,"MIDI out",INK,17,True).pack(anchor="w")
    label(win,"Choose a physical output. Only Send transmits. No device readback.",SOFT).pack(pady=(2,12))
    def chooser(title,values,default=None):
        r=tk.Frame(win,bg=BG)
        r.pack(fill="x",pady=4)
        label(r,title,INK,10,True,width=17).pack(side="left")
        box=ttk.Combobox(r,values=values,state="readonly",width=35)
        box.pack(side="right")
        if default is not None:
            box.current(default)
        return box
    available=ports()
    device=chooser("Output",[f"{i+1}   {n}" for i,n in available])
    channel=chooser("MIDI channel",tuple(range(1,17)),0)
    kind=chooser("Message",("Program change","Control change","DT topology, class & tubes"),0)
    number=chooser("Program / CC",tuple(range(128)),live.rig.index%64)
    value=chooser("CC value",tuple(range(128)),0)
    side=chooser("Preset source",("Amp A","Amp B"),int(live.active in (1,3)))
    target=chooser("DT destination",("Channel A","Channel B"),0)
    warn=label(win,"Check output and volume before sending. Messages can change the sound immediately.",AMBER,10,wraplength=420,justify="left")
    warn.pack(fill="x",pady=10)
    def update(*args):
        k=kind.current()
        for control,enabled in [(number,k<2),(value,k==1),(side,k==2),(target,k==2)]:
            control.config(state="readonly" if enabled else "disabled")
    kind.bind("<<ComboboxSelected>>",update)
    update()
    def transmit():
        try:
            require(device.current()>=0,"Select the physical MIDI output first.")
            ch=channel.current()+1
            k=kind.current()
            if k<2:
                words=[packet(ch,number.current(),value.current() if k else None)]
            else:
                p=3116+8*side.current()
                settings=live.rig.data[p:p+3]
                require(settings[0]<4 and all(x in (0,127) for x in settings[1:]),"Unknown DT options.")
                cc=((77,73,75),(114,115,116))[target.current()]
                words=[packet(ch,n,v) for n,v in zip(cc,settings)]
            send(available[device.current()],words)
            warn.config(text="Sent to "+device.get()+". Device response is unverified.")
        except (ValueError,OSError) as exc:
            messagebox.showerror("MIDI out",str(exc),parent=win)
    button(win,"Send",transmit,True).pack(side="right")
    button(win,"Close",win.destroy).pack(side="right",padx=8)
    return win

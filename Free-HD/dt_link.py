"""Explicit, two-way DIN MIDI only. No background polling or audio."""
from time import monotonic,sleep
from contextlib import ExitStack
from dt_power import VOICES, CC, DT, check, messages
from dt_reader import PRODUCTS

IDENTITY=[240,126,127,6,1,247]
QUERIES=(0,17,18,19,29,30,31,32,33,34,35)

def detect(packets):
    ids=[p for p in packets if len(p)>=5 and p[:2]==[240,126] and p[3:5]==[6,2]]
    check(len(ids)==1,"Expected one DT identity. Check both MIDI cables and SysEx support.")
    p=ids[0]
    check(len(p)==17 and p[5:10]==[0,1,12,21,0] and p[-1]==247,"Expected a Line 6 DT.")
    product=p[10]+128*p[11]
    check(product in range(len(PRODUCTS)) and
          (bytes(p[12:16]).strip(b' \x00')==b'200' or p[12:16]==[2,0,0,0]),"Expected a DT running firmware 2.00.")
    return product

def state(packets):
    values={}
    def put(n,v):
        check(values.get(n,v)==v,"The amp changed during readback. Read again.")
        values[n]=v
    for msg in packets:
        if len(msg)!=3 or msg[0]!=176:continue
        n,v=msg[1:]
        if n==122:
            check(v in range(8),"Invalid DT voice.")
            put(19,v//4)
            put(120+v//4,v%4)
        elif n==19:put(19,int(v>=64))
        elif n in (120,121,85) or n in CC[0]+CC[1]:put(n,v)
    side=values.get(19)
    check(side is not None and values.get(120+side) in range(4),"Active DT channel or voice unconfirmed. Check MIDI IN.")
    return side*4+values[120+side],None if 85 not in values else values[85]>=64,values

def collect(rx,duration):
    packets=[]
    end=monotonic()+duration
    while monotonic()<end:
        event=rx.get_message()
        if event:
            packets.append(list(event[0]))
            check(len(packets)<=4096,"Excess MIDI activity. Check for a loop.")
        else:sleep(.002)
    return packets

def read(rx,tx):
    packets=[]
    for n in QUERIES:
        tx.send_message([176,83,n])
        packets+=collect(rx,.24 if n==35 else .075)
    return state(packets)

def interact(rx,tx,action,data,side,options,expected=None):
    check(action in ('read','recall','apply'),"Choose a DT operation.")
    tx.send_message(IDENTITY)
    product=detect(collect(rx,.75))
    check(expected in (None,product),"The connected DT changed. Read it again.")
    active,low,actual=read(rx,tx)
    if action!='read':
        check(expected is not None and options[0] in range(1,9),"Read the DT and choose a target voice first.")
        if action=='recall':
            tx.send_message([176,122,options[0]-1])
            collect(rx,.45)
        else:
            settings=messages(data,side,options,product,active,low)
            for n,v in settings:
                tx.send_message([176,n,v])
                events=collect(rx,.055)
                for msg in events:
                    if len(msg)!=3 or msg[0]!=176:continue
                    k,x=msg[1:]
                    if ((k==19 and int(x>=64)!=active//4) or (k==122 and x!=active)
                        or (k==120+active//4 and x!=active%4) or (k==85 and x>=64 and options[1]==2)):
                        raise ValueError("DT voice or mode changed. Stopped. Read again before continuing.")
            collect(rx,.18)
        active,low,actual=read(rx,tx)
        check(active==options[0]-1,"Voice not confirmed after sending. Read the amp again.")
        if action=='apply':
            for n,v in settings:
                check(n in actual and (actual[n]==v if n in (77,114) else (actual[n]>=64)==(v>=64)),
                      "Partial or different DT readback. Check the amp before continuing.")
    return product,active,low,actual

def connect(stack):
    try:import rtmidi
    except ImportError as exc:raise ValueError("Install python-rtmidi for two-way DT MIDI.") from exc
    rx=rtmidi.MidiIn(queue_size_limit=4096)
    stack.callback(rx.close_port)
    tx=rtmidi.MidiOut()
    stack.callback(tx.close_port)
    return rx,tx

def ports():
    with ExitStack() as stack:
        rx,tx=connect(stack)
        return rx.get_ports(),tx.get_ports()

def transfer(source,destination,*args):
    with ExitStack() as stack:
        rx,tx=connect(stack)
        for name,port in ((source,rx),(destination,tx)):
            names=port.get_ports()
            check(name and names.count(name)==1 and 'Microsoft GS Wavetable' not in name,
                  "Choose unique MIDI adapter input and output ports.")
            if port is rx:rx.ignore_types(sysex=False,timing=True,active_sense=True)
            port.open_port(names.index(name))
        return interact(rx,tx,*args)

def summary(result):
    product,active,low,values=result
    fields=[PRODUCTS[product][0],VOICES[active],{None:"Volume mode unknown",False:"Normal",True:"Low volume"}[low]]
    for j,n in enumerate(CC[active//4]):
        if n not in values or (j>=3 and product>=3):continue
        v=values[n]
        if j==0:fields.append(DT[0][1][v] if v<4 else "Unknown NFB")
        else:fields.append((("Class A","Class AB"),("Triode","Pentode"),("No boost","Boost"),
                            ("Low B+","High B+"),("Cap X","Cap Y"))[j-1][int(v>=64)])
    return "  ·  ".join(fields)

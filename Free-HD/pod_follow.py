"""Read-only POD view and change notifications. No time-based preset polling."""
import copy
import struct
import time

import prox_usb
from dt_power import CLEAR
from pod_link import address
from rig_data import headers


def preview(rig,cap):
    """Keep the user's local document and undo history out of the receive path."""
    if rig.device!="HD Pro X":
        raise ValueError("Open the matching Pro X firmware before receiving a preset.")
    body=prox_usb.validated_body(cap)
    s=cap.selection
    if s.bank is None or s.preset is None:
        raise ValueError("Missing POD address.")
    r=copy.copy(rig)
    r.pod_address=address(s.preset)
    r.labels=[s.names.get(s.bank) or f"Setlist {s.bank+1}"]
    r.tones=[body]
    r.original=[body]
    r.headers=[headers(r.device)[0]]
    r.groups=[]
    r.history=[]
    r.tray=[]
    r.index=0
    r.path=None
    r.dt_rows=[CLEAR]
    r.dt_original=[CLEAR]
    r.dt_warning=""
    r.cabs_off=False
    return r


def changed(op,data,selection):
    if op in (0x27,0x2c):
        if len(data)!=4:raise ValueError("Invalid POD selection message.")
        index=struct.unpack("<I",data)[0]
        limit=64 if op==0x27 else 8
        if index>=limit:raise ValueError("Invalid POD selection.")
        return index!=(selection.preset if op==0x27 else selection.bank)
    if op==0x22 and len(data)==12:
        key,val=struct.unpack_from("<ii",data,4)
        if key in (8,9):
            return 0<=val<(64 if key==8 else 8) and val!=(selection.preset if key==8 else selection.bank)
    # Do not react to meter, clock, unknown, or repeated identity replies.
    return op in prox_usb.EDIT_EVENTS


def listen(pipe,stop,publish,refresh):
    """One connection per Follow session. An idle input never triggers a query."""
    def read():
        cap=prox_usb.Reader(pipe,stop.is_set).capture()
        prox_usb.validated_body(cap)
        return cap
    cap=read()
    publish(cap)
    events=prox_usb.Reader(pipe,stop.is_set)
    pending=False
    while not stop.is_set():
        # Wait for an unsolicited notification. A clean pipe timeout marks the
        # end of a burst of knob movements, never a reason to query by itself.
        if not events.buf:
            try:
                packet=pipe.read()
            except OSError as exc:
                if getattr(exc,"winerror",None)!=121 and not isinstance(exc,TimeoutError):raise
                if stop.is_set():return
                if not (pending or refresh.is_set()):continue
                refresh.clear()
                updated=read()
                publish(updated)
                if pending and same_preset(cap,updated):
                    # A periodic notification must not turn into another poll loop.
                    raise ValueError("Repeated notification with no preset change. Follow paused. Use Receive POD.")
                cap=updated
                pending=False
                continue
            if not packet or len(packet)>4096:raise ValueError("Unexpected POD event size.")
            events.buf.extend(packet)
        events.limit=time.monotonic()+3
        op,data=events.message()
        events.trace.clear()
        pending=changed(op,data,cap.selection) or pending


def same_preset(a,b):
    return a.raw==b.raw and (a.selection.bank,a.selection.preset,a.selection.names)==(
        b.selection.bank,b.selection.preset,b.selection.names)

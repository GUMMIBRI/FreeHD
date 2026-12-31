"""Observe the selected Live target without overwriting any local patch."""
import queue
import threading
import time
import tkinter as tk
from studio_ui import FONT
import prox_usb, win_prox, pod_follow


def snapshot(cancel):
    # identify() rejects a vendor driver or ambiguous devices before opening a pipe.
    win_prox.identify()
    if cancel():return None
    with win_prox.WinUSB() as pipe:
        cap=prox_usb.Reader(pipe,cancel).capture()
    prox_usb.validated_body(cap)
    return cap


class Watch:
    def __init__(self,suite,parent,offline):
        self.s=suite
        self.disabled=offline
        self.button=tk.Button(parent,command=self.details,bg=parent["bg"],activebackground=parent["bg"],
                    cursor="hand2",font=(FONT,10,"bold"),relief="flat",bd=0,padx=9)
        self.button.pack(side="right")
        self.result=queue.Queue()
        self.busy=False
        self.target=None
        self.cancel=threading.Event()
        self.due=0
        self.cap=None
        self.instance=None
        self.refresh=threading.Event()
        self.status(False)
        if not offline:self.s.root.after(500,self.tick)

    def status(self,on,reason="",ready=False):
        self.reason=reason
        color="#62e7aa" if on else "#ffc876" if ready else "#ff897d"
        self.button.config(text="●  "+("Connected" if on else "USB ready" if ready else "Offline"),fg=color,activeforeground=color)

    def details(self):
        if self.target=="DT":
            a=self.s.hub.apps["live"]
            a.note("Offline mode. Rescan and connect manually." if self.disabled else self.reason or "MIDI identity and both channels verified.")
        else:
            import usb_panel
            panel=usb_panel.show(self.s.live)
            if not panel.busy:
                if self.cap:
                    panel.render(self.cap,"LAST VERIFIED READ")
                    panel.status.config(text="Last snapshot. Choose Show in Live to view it without replacing local edits.")
                else:panel.status.config(text=self.reason or "Offline. Choose Check USB for a manual read.")

    def context(self):
        if self.s.active:
            h=self.s.hub
            return "DT" if h.family=="DT" and h.dt_role=="live" else None
        r=self.s.live.rig
        return "POD" if not r or r.device=="HD Pro X" else None

    def reset(self):
        self.stop()
        self.instance=None
        self.cap=None
        self.due=0
        self.target=self.context()
        self.status(False)
        if self.target or not self.s.active:self.button.pack(side="right")
        else:self.button.pack_forget()

    def stop(self):
        self.cancel.set()
        if self.s.live.follow.get():
            self.s.live.status.config(text="Follow stopped. No changes sent to the POD.")
        self.s.live.follow.set(False)
        self.s.live.receive_btn.config(text="Receive POD")

    def detect(self):
        # PnP presence only. Never open an endpoint or fetch a preset on a timer.
        try:node=win_prox.identify()
        except (ValueError,OSError) as exc:
            self.cap=self.instance=None
            self.status(False,str(exc))
            return
        if node.instance!=self.instance:
            if self.instance is not None:self.cap=None
            self.instance=node.instance
        if not self.cap:self.status(False,"WinUSB detected. Choose Receive POD.",ready=True)

    def follow_toggle(self):
        if self.s.live.follow.get():self.receive()
        else:
            self.stop()
            self.s.live.status.config(text="Follow stopped. The displayed copy stays available for editing.")

    def receive(self):
        live=self.s.live
        def note(text):live.status.config(text=text,fg="#ffc876")
        if self.busy:
            if live.follow.get() and not self.cancel.is_set() and self.listening:
                self.refresh.set()
                note("Refreshing the active preset…")
            else:
                live.follow.set(False)
                note("Waiting for the previous USB request to finish.")
            return
        if not live.rig or live.rig.device!="HD Pro X" or not live.commit():
            live.follow.set(False)
            return note("Open the matching Pro X firmware and finish editing the preset name first.")
        if live.local is not None and live.rig.dirty():
            live.follow.set(False)
            return note("Save the edited POD copy or go Back to local setlist before receiving another.")
        if getattr(live,"usb_panel",None):
            live.follow.set(False)
            return note("Close USB diagnostics before receiving a preset.")
        if getattr(live,"podlink",None):
            live.follow.set(False)
            return note("Close POD MIDI before receiving a preset over USB.")
        self.target="POD"
        self.busy=True
        self.listening=follow=live.follow.get()
        self.refresh=refresh=threading.Event()
        self.cancel=cancel=threading.Event()
        live.receive_btn.config(text="Reading…")
        note("Reading the current POD preset. Your local setlist stays open.")
        def publish(cap):self.result.put((cancel,cap,None))
        def work():
            error=""
            try:
                if not follow:
                    cap=snapshot(cancel.is_set)
                    if cap:publish(cap)
                elif not cancel.is_set():
                    win_prox.identify()
                    with win_prox.WinUSB() as pipe:
                        pod_follow.listen(pipe,cancel,publish,refresh)
            except Exception as e:error=str(e) or type(e).__name__
            finally:self.result.put((cancel,None,error))
        threading.Thread(target=work,daemon=True).start()
        self.s.root.after(45,self.poll)

    def poll(self):
        live=self.s.live
        try:
            while True:
                cancel,cap,error=self.result.get_nowait()
                if cap is None:
                    self.busy=False
                    live.receive_btn.config(text="Receive POD")
                    live.follow.set(False)
                    if error and not cancel.is_set():
                        self.cap=None
                        self.status(False,error)
                        live.status.config(text="USB stopped. "+error,fg="#ffc876")
                    return
                if cancel.is_set() or self.context()!="POD":continue
                self.cap=cap
                self.status(True)
                if not live.show_received(cap):
                    self.stop()
                    live.status.config(text="Follow paused. Your edits are preserved. Save or return to local before receiving again.",fg="#ffc876")
                elif self.listening:
                    live.receive_btn.config(text="Refresh POD")
                    live.status.config(text="Following POD changes   /   "+live.rig.labels[0]+"   /   "+live.rig.pod_address+"    •    Local edits pause Follow.")
        except queue.Empty:pass
        except Exception:
            self.stop()
            raise
        finally:
            if self.busy:self.s.root.after(45,self.poll)

    def dt(self):
        from auto_connect import has_selection,pair,startup_ports
        h=self.s.hub
        a=h.apps["live"]
        session=a.session
        if session and session.tx:
            self.status(has_selection(session),session.diag)
            return
        self.status(False,"Choose Find my amp, or select the MIDI ports and connect.")
        if h.dt_paused or a.finder or a.scanning or time.monotonic()<self.due:return
        self.due=time.monotonic()+8
        if a.page not in ("setup","live") or a.work_in_progress():return
        names=startup_ports()
        if not a.start_var.get():return
        ports=pair(names)
        if ports is None:return
        if a.page=="setup":
            a.find_amp(startup=True)
        elif a.known() and a.bank.controller_ok:
            from live import ports as inventory
            lists=inventory()
            if pair(names,lists)!=ports:return
            a.scan()
            if any(tuple(widget["values"])!=tuple(items) for widget,items in zip((a.inp,a.out),lists)):return
            a.inp.current(ports[0])
            a.out.current(ports[1])
            a.toggle()

    def tick(self):
        try:
            if self.target!=self.context():self.reset()
            if self.busy:return
            if self.target=="DT":self.dt()
            elif self.target=="POD" and time.monotonic()>=self.due and not getattr(self.s.live,"usb_panel",None):
                self.due=time.monotonic()+3
                self.detect()
        except Exception as exc:
            self.status(False,str(exc))
            self.due=time.monotonic()+10
        finally:self.s.root.after(450,self.tick)

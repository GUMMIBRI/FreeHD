"""No hardware. Reproduce local 01A versus USER 3 01B and verify event-only traffic."""
from unittest import TestCase
from unittest.mock import patch
from types import SimpleNamespace
import time,struct,threading
import tkinter as tk
from pathlib import Path
from tempfile import TemporaryDirectory
import pod_follow
from test_free_usb import active,control,Transport
from test_pod_link import inbound

def packets(slot,body):
    return (control(0,0)+control(9,7)+control(8,slot)+inbound(0x29,struct.pack("<i16s",7,b"User 3"))+
        inbound(1,body)*2+control(9,7)+control(8,slot))

class FollowTests(TestCase):
    def test_idle_and_burst(self):
        stop=threading.Event()
        body=active()
        new=b"New Tone"+body[8:]
        class Sim(Transport):
            def read(self):
                if self.data:return super().read()
                count=len(self.requests)
                if count==8 and self.n<55:
                    self.n+=1
                    raise TimeoutError()
                if count==8 and self.n==55:
                    self.n+=1
                    return inbound(0x27,struct.pack("<i",1))*3+inbound(0x13,b"\0"*8)
                if count==8:
                    self.data=packets(1,new)
                    raise TimeoutError()
                stop.set()
                raise TimeoutError()
        pipe=Sim(packets(0,body))
        pipe.n=0
        caps=[]
        pod_follow.listen(pipe,stop,caps.append,threading.Event())
        self.assertEqual([c.selection.preset for c in caps],[0,1])
        self.assertEqual(caps[-1].selection.tone,"New Tone")
        self.assertEqual(len(pipe.requests),16)
        self.assertEqual(pipe.n,56)

    def test_disconnect(self):
        io=Transport(packets(1,active()))
        received=[]
        with self.assertRaises(ValueError):
            pod_follow.listen(io,threading.Event(),received.append,threading.Event())
        self.assertEqual(len(io.requests),8)
        self.assertEqual(len(received),1)

    def test_repeated_edit_event_stops(self):
        body=active()
        class Echo(Transport):
            def read(self):
                if self.data:return super().read()
                if len(self.requests)>8:raise AssertionError("spurious third read")
                if not self.sent:
                    self.sent=True
                    return inbound(0x13,b"\0"*8)
                self.data=packets(1,body)
                raise TimeoutError()
        io=Echo(packets(1,body))
        io.sent=False
        with self.assertRaisesRegex(ValueError,"Repeated notification"):
            pod_follow.listen(io,threading.Event(),lambda cap:None,threading.Event())
        self.assertEqual(len(io.requests),16)

    def test_editor(self):
        from slot_editor import Editor
        from studio import Studio
        from bank import discover
        path=discover().get("HD Pro X")
        if not path:self.skipTest("Requires local Pro X firmware")
        with TemporaryDirectory() as d,patch("win_prox.identify",return_value=SimpleNamespace(instance="POD")),patch("win_prox.WinUSB") as device,patch("nam_link.Bindings.publish"):
            root=tk.Tk()
            root.withdraw()
            self.addCleanup(root.destroy)
            s=Studio(root,Editor(root,library_dir=Path(d),choose_target=True),path)
            errors=[]
            root.report_callback_exception=lambda *args:errors.append(args)
            live=s.live
            local=live.rig
            local.rename("Local draft")
            live.choose(0,True)
            old=local.data
            for i in range(30):s.watch.detect()
            device.assert_not_called()
            raw=local.profile.factory[500][2]
            raw=b"New Tone".ljust(32,b"\0")+b"".join(raw[j:j+4][::-1] for j in range(32,len(raw),4))
            io=device.return_value=Transport(packets(1,raw))
            live.receive_btn.invoke()
            end=time.monotonic()+3
            while s.watch.busy and time.monotonic()<end:
                root.update()
                time.sleep(.01)
            root.update()
            self.assertFalse(errors,errors)
            self.assertTrue(io.closed)
            self.assertEqual(live.group.get(),"User 3")
            self.assertEqual(live.address["text"],"01B")
            self.assertEqual(live.name.get(),"New Tone")
            self.assertEqual(live.list.get(0).split()[0],"01B")
            self.assertEqual(live.rig.data[32:],local.factory[500][32:])
            self.assertEqual(live.save_group["state"],"disabled")
            self.assertEqual(live.pod_midi["state"],"disabled")
            self.assertEqual(live.local.data,old)
            live.rig.rename("POD copy")
            live.choose(0,True)
            live.receive_btn.invoke()
            device.assert_called_once()
            dest=Path(d)/"received.pxe"
            live.rig.save(dest)
            self.assertEqual(dest.read_bytes()[40:],live.rig.data)
            live.back_btn.invoke()
            root.update()
            self.assertIs(live.rig,local)
            self.assertEqual(live.pod_midi["state"],"normal")
            self.assertEqual(local.data,old)
            self.assertEqual(live.address["text"],"01A")
            self.assertTrue(local.dirty())
            self.assertFalse(errors,errors)

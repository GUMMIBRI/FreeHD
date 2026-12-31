"""All captures and hardware boundaries here are simulated."""
import dataclasses
import struct
import tkinter as tk
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch,Mock

import capture_review as review
import prox_usb as usb
from bank import discover
from dt_power import companion
from rig_data import Rig,headers
from test_free_usb import active,stream
import usb_panel

def recording(factory):
    raw=b''.join(factory[p:p+4][::-1] for p in range(0,4096,4))
    return usb.restore(stream(raw))

class Recovery(TestCase):
    def test_independent_export(self):
        cap=usb.restore(stream(active()))
        with TemporaryDirectory() as folder:
            path=Path(folder)/'Tone.pxe'
            self.assertTrue(review.save_preset(cap,path))
            expected=headers('HD Pro X')[0]+usb.validated_body(cap)
            self.assertEqual(path.read_bytes(),expected)
            path.write_bytes(b"Keep me")
            self.assertFalse(review.save_preset(cap,path,lambda _:False))
            self.assertEqual(path.read_bytes(),b"Keep me")
            for broken in [dataclasses.replace(cap,raw=b''),dataclasses.replace(cap,inbound=cap.inbound[:-1])]:
                with self.assertRaises(ValueError):review.save_preset(broken,path,lambda _:True)
            self.assertEqual(path.read_bytes(),b"Keep me")
            with self.assertRaises(ValueError):review.save_preset(cap,path.with_suffix('.phf'))
            companion(path).write_text("preserve")
            with self.assertRaises(ValueError):review.save_preset(cap,path,lambda _:True)
            self.assertEqual(companion(path).read_text(),"preserve")
            self.assertEqual(path.read_bytes(),b"Keep me")

    def test_exact_differences(self):
        r=Rig(discover()["HD Pro X"])
        body=r.data
        self.assertFalse(any(x.changed for x in review.compare(r,body)))
        r.rename('Local')
        _,pos,value=r.parameters(0)[0]
        r.write(pos,struct.pack('>f',1-value if value!=.5 else 0))
        r.write(3124,bytes([(body[3124]+1)%4]))
        r.write(4088,bytes([(body[4088]+1)%8]))
        r.write(4010,bytes([body[4010]^1]))
        rows=[x for x in review.compare(r,body) if x.changed]
        self.assertEqual({x.section for x in rows},{'Preset','Amp A','DT B','Cab A'})
        self.assertEqual(len(rows),5)
        self.assertTrue(any(x.setting=="Other data" for x in rows))
        self.assertTrue(any(x.setting=="Topology" for x in rows))
        self.assertTrue(any(x.setting=="Microphone" for x in rows))

    def test_without_driver_or_firmware(self):
        root=tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        errors=[]
        root.report_callback_exception=lambda *args:errors.append(args)
        live=SimpleNamespace(root=root,rig=None,suite=SimpleNamespace(editor=SimpleNamespace(confirm_save=lambda _:False)))
        with TemporaryDirectory() as folder,patch.object(usb_panel.win_prox,"identify") as scan,patch.object(usb_panel.win_prox,"WinUSB") as hardware:
            panel=usb_panel.show(live)
            panel.win.attributes("-alpha",0)
            root.update()
            cap=Path(folder)/"data.gbci"
            cap.write_bytes(stream(active()))
            dest=cap.with_suffix(".pxe")
            def load():
                with patch.object(usb_panel.filedialog,"askopenfilename",return_value=str(cap)):
                    panel.load.invoke()
                    root.update()
            load()
            self.assertEqual(panel.diff["state"],"disabled")
            self.assertEqual(panel.copy["state"],"disabled")
            self.assertEqual(panel.export["state"],"normal")
            with patch.object(usb_panel.filedialog,"asksaveasfilename",return_value=str(dest)):
                panel.export.invoke()
            self.assertEqual(dest.read_bytes()[40:],usb.editor_body(active()))
            cap.write_bytes(cap.read_bytes()[:-1])
            load()
            self.assertEqual(panel.export["state"],"disabled")
            self.assertIsNone(panel.body)
            self.assertIsNone(panel.cap)
            scan.assert_not_called()
            hardware.assert_not_called()
            panel.close()
            self.assertFalse(errors,errors)

    def test_draft_unchanged(self):
        root=tk.Tk()
        root.attributes("-alpha",0)
        self.addCleanup(root.destroy)
        errors=[]
        root.report_callback_exception=lambda *args:errors.append(args)
        rig=Rig(discover()['HD Pro X'])
        live=SimpleNamespace(root=root,rig=rig,local=None,suite=SimpleNamespace(editor=SimpleNamespace(confirm_save=Mock())))
        rig.cabs_off=True
        rig.set_dt(1,0,7)
        rig.rename('Unsaved')
        before=rig.data,rig.history.copy(),rig.dt_rows.copy(),rig.original.copy()
        with TemporaryDirectory() as folder,patch.object(usb_panel.win_prox,'identify') as scan:
            panel=usb_panel.show(live)
            panel.win.attributes("-alpha",0)
            panel.render(recording(rig.profile.factory[0][2]),"SIMULATED")
            root.update()
            for b in (panel.export,panel.copy,panel.diff,panel.edit,panel.exit):
                self.assertTrue(b.winfo_ismapped())
                self.assertGreaterEqual(b.winfo_width(),b.winfo_reqwidth())
            w=panel.compare()
            w.attributes('-alpha',0)
            root.update()
            self.assertEqual(len(w.table.get_children()),1)
            w.destroy()
            root.update()
            self.assertEqual(panel.win.grab_current(),panel.win)
            path=Path(folder)/'tone.pxe'
            with patch.object(usb_panel.filedialog,'asksaveasfilename',return_value=str(path)):
                panel.export.invoke()
            self.assertEqual(path.read_bytes()[40:],rig.factory[0])
            self.assertFalse(companion(path).exists())
            self.assertEqual(before,(rig.data,rig.history,rig.dt_rows,rig.original))
            self.assertTrue(rig.cabs_off)
            self.assertFalse(errors,errors)
            scan.assert_not_called()
            panel.close()

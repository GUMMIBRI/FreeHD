"""Offline tests for both firmware profiles. No MIDI or USB connection."""
import unittest
import tempfile
import tkinter as tk
from pathlib import Path
from unittest.mock import patch

from bank import discover
from firmware import PRODUCT,word
from rig_data import Rig,EMPTY,offset,without_cabs
from slot_editor import Editor
from studio import Studio

class CabAndAmpTests(unittest.TestCase):
    def test_cab_export_single_and_64(self):
        for device in PRODUCT:
            r=Rig(discover()[device])
            self.assertEqual(len(r.amp_choices(False)),50)
            self.assertEqual(len(r.amp_choices(True)),41)
            source=r.tones.copy()
            for tone in source:
                out=without_cabs(tone)
                allowed=set()
                for side in (2,3):
                    p=offset(side)
                    self.assertEqual(word(out,p),0x107ffff)
                    self.assertEqual((out[p+8],out[p+11]),(0,0))
                    allowed.update([p,p+1,p+2,p+3,p+8,p+11])
                self.assertTrue(all(i in allowed for i,(a,b) in enumerate(zip(tone,out)) if a!=b))
            with tempfile.TemporaryDirectory() as name:
                folder=Path(name)
                ext=".px" if device=="HD Pro X" else ".5x"
                r.cabs_off=True
                for group in (False,True):
                    out=folder/("no-cabs"+ext+("s" if group else "e"))
                    r.save(out,group)
                    reader=Rig(r.bank.source)
                    reader.open(out)
                    n=64 if group else 1
                    self.assertEqual(reader.tones[:n],[without_cabs(t) for t in source[:n]])
                self.assertEqual(r.tones,source)
                r.cabs_off=False
                out=folder/("original"+ext+"s")
                r.save(out,True)
                reader.open(out)
                self.assertEqual(reader.tones[:64],source[:64])

    def test_independent_amp_controls(self):
        r=Rig(discover()["HD Pro X"])
        for i in (0,1):
            r.replace(i,r.bank.entries["Bomber Uber"].code)
            before=r.data
            params={k:v for k,_,v in r.parameters(i)}
            r.replace(i,r.counterpart(i,True))
            self.assertEqual(r.name(i),"Bomber Uber Pre")
            self.assertEqual(r.data[offset(1-i):offset(1-i)+256],before[offset(1-i):offset(1-i)+256])
            self.assertEqual(r.data[552:],before[552:])
            shared={k:v for k,_,v in r.parameters(i)}
            self.assertEqual(len(shared),6)
            self.assertEqual(shared,{k:params[k] for k in shared})
            r.undo()
            self.assertEqual(r.data,before)
        r.replace(0,r.bank.entries["Insane"].code)
        self.assertIsNone(r.counterpart(0,True))

    def test_ui(self):
        root=tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        errors=[]
        root.report_callback_exception=lambda *args:errors.append(args)
        editor=Editor(root,choose_target=True)
        live=Studio(root,editor,discover()["HD Pro X"]).live
        root.update()
        r=live.rig
        live.choose_type(True)
        self.assertTrue(r.preamp(r.code(0)))
        self.assertEqual(len(live.model_picker["values"]),42)
        live.choose_type(False)
        self.assertFalse(r.preamp(r.code(0)))
        self.assertEqual(len(live.model_picker["values"]),51)
        live.cab_switch.invoke()
        live.choose(4)
        live.select(2)
        root.update()
        self.assertTrue(r.cabs_off)
        self.assertIn("Clear All cabs off",live.note["text"])
        live.cab_switch.invoke()
        self.assertFalse(r.cabs_off)
        custom=Path("C:/FreeHD/P26-Probably break the HD.phf")
        if custom.exists():
            with patch("tkinter.messagebox.askyesno",return_value=True):
                live.load(custom)
            live.select(0)
            live.rig.replace(0,live.rig.bank.entries["BF 'Lux Vib"].code)
            original=live.rig.data
            live.choose_type(True)
            self.assertEqual(live.rig.data,original)
            self.assertEqual(live.model_picker.current(),-1)
        self.assertFalse(errors)

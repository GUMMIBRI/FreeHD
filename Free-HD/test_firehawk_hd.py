"""Offline Pro X conversion acceptance tests. No MIDI, USB or device writes."""
import hashlib
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest
from unittest.mock import patch

from bank import Bank, discover, PRE, unpack
from catalogs import farm_tone, auto_farm, paired
from firehawk_hd import Library, NAMES
from firmware import word
from slot_editor import Editor
from model_map import models
import prox

SLOT = "Class A-30TB"
MC = "MississippiCriminal"
SIG = "1b175fa8927e349b32561c9f92e6725a97d9b8611c5c42973bd3f56c2164e303"


class ConversionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.paths = discover()
        if not {"Firehawk FX 1.30","Firehawk 1500 1.30"}<=cls.paths.keys():
            raise unittest.SkipTest("Supply both original Firehawk v1.30 files.")
        cls.fx = Library(cls.paths["Firehawk FX 1.30"])
        cls.rack = Library(cls.paths["Firehawk 1500 1.30"])

    def setUp(self):
        self.target = Bank(None,self.paths["HD Pro X"])
        self.target.add_source(self.fx)
        self.target.add_source(self.rack)
        self.ref = self.target.reference(self.rack,MC)
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.output = Path(folder.name)/"test.phf.offline"

    def test_known_hardware_trial_data(self):
        trial = self.rack.entries[MC]
        self.assertEqual((trial.settings,trial.curves,trial.points,trial.size),(68,33,567,5544))
        self.assertEqual(hashlib.sha256(trial.data[8:]+trial.route).hexdigest(),SIG)
        self.assertEqual([i[0] for i in struct.iter_unpack(">III",trial.route)],
                         [258]*4+[259,258,256]+[258]*8+[128,128,270])
        for key in NAMES:
            self.assertEqual(self.fx.entries[key],self.rack.entries[key])
        self.assertEqual(sum(not self.target.issue(k,self.ref) for k in self.target.entries),13)

    def test_all_thirteen_and_both_copies(self):
        bank = self.target
        plan = {}
        original=("AngelPBall","BomberXTC","BritGainJ900Dist","BritJMPre","BritGainJ2000","BritGainJ2000_2",
                  "MississippiCriminal","DeityLead","DeityCrunch","Line6Lunatic","CaliDiamondPlate","Line6ChnkChnk","Line6SpinalPuppet")
        for key in sorted(original, key=lambda k:-self.fx.entries[k].size):
            src = bank.reference(self.fx,key)
            slot = next(k for k in bank.entries if k not in plan and not bank.issue(k,src))
            plan[slot]=src
        report = bank.export(plan,self.output)
        self.assertEqual(len(report["changes"]),13)
        result = Bank(None,self.output)
        for slot,ref in plan.items():
            trial = bank.resolve(ref)[0].entries[ref.split("/")[1]]
            dst = result.entries[slot]
            self.assertEqual(dst.name,trial.name)
            selector = word(result.stream,dst.record+12)
            _,offsets,trial = prox.prepare(bank,slot,bank.entries[slot],trial)
            self.assertEqual(prox.recognized(result,dst),ref.split("/")[1])
            self.assertEqual(word(result.stream,dst.start+8),10)
            for pos in offsets:
                self.assertEqual(result.stream[pos:pos+len(trial.route)],trial.route)
            self.assertEqual(result.stream[dst.record+16:dst.end],trial.data[8:])
        self.assertTrue(all(result.label(k)==bank.label(k) for k in bank.entries if k.endswith(PRE)))

    def test_project_round_trip(self):
        b = self.target
        plan = {SLOT:self.ref,"Tweed B-Man Nrm Pre":"Line 6 Doom Pre"}
        b.export(plan,self.output)
        reload = Bank(None,b.source)
        restored = reload.load(Path(str(self.output)+".json"),lambda name:self.rack.source)
        self.assertEqual(restored,plan)
        self.assertEqual(reload.assemble(restored)[0],self.output.read_bytes())
        result = Bank(None,self.output)
        self.assertEqual(result.label(SLOT),"Mississippi Criminal")
        self.assertEqual(result.label(SLOT+PRE),SLOT+PRE)
        self.assertEqual(prox.recognized(result,result.entries[SLOT]),MC)
        result.add_source(self.fx)
        another = result.reference(self.fx,"BomberXTC")
        again = self.output.with_name("second.phf.offline")
        result.export({SLOT:another},again)
        second = Bank(None,again)
        self.assertEqual(second.label(SLOT),"Bomber X-TC")
        self.assertEqual(prox.recognized(second,second.entries[SLOT]),"BomberXTC")
        b.add_source(result)
        self.assertIn("different processing",b.issue(SLOT,b.reference(result,SLOT)))
        result.add_source(b)
        self.assertFalse(result.issue(SLOT,result.reference(b,SLOT)))
        restored,report=result.assemble({SLOT:result.reference(b,SLOT)})
        self.assertTrue(report["changes"][0]["restored_stock_chain"])
        self.assertEqual(b.stream[b.entries[SLOT].start:b.entries[SLOT].end],
                         unpack(restored,b.device)[b.entries[SLOT].start:b.entries[SLOT].end])
        self.assertEqual(next(m.name for m in models(b,plan) if m.slot==SLOT),"Mississippi Criminal")

    def test_guardrails(self):
        b = self.target
        # Trial support follows the measured chain, independent of catalog labels.
        self.assertIn("processing chain",b.issue("SVT Nrm",self.ref))
        self.assertTrue(b.issue("Flip Top",self.ref))
        self.assertTrue(b.issue(SLOT+PRE,self.ref))
        with self.assertRaisesRegex(ValueError,"chain being replaced"):
            b.assemble(
                {"Super O":b.reference(self.fx,"Line6SpinalPuppet"),"Tweed B-Man Nrm":"Super O"})
        wrong = Bank(None,self.paths["HD500X"])
        wrong.add_source(self.rack)
        self.assertTrue(wrong.issue(SLOT,self.ref))
        pos=prox.copies(b.stream,prox.tag(b.stream,b.entries[SLOT]))[0][1]
        changed=bytearray(b.stream)
        changed[pos+3]^=1
        self.output.write_bytes(b.container.replace(changed))
        bad=Bank(None,self.output)
        bad.add_source(self.rack)
        self.assertTrue(bad.issue(SLOT,self.ref))

    def test_farm_data(self):
        if not auto_farm() or not farm_tone():
            self.skipTest("Missing factory tone.")
        catalog = paired(auto_farm(),self.rack)
        self.assertEqual(catalog.choices[0][1], self.rack.farm_key)
        b=self.target
        ref=b.reference(self.rack,self.rack.farm_key)
        report=b.export({SLOT:ref},self.output)
        e=Bank(None,self.output)
        self.assertEqual(prox.recognized(e,e.entries[SLOT]),MC)
        values=[v for _,v in struct.iter_unpack(">If",e.stream[e.entries[SLOT].end-48:e.entries[SLOT].end])]
        self.assertEqual([round(100*v) for v in values],[63,59,56,53,44,50])
        self.assertEqual(report["changes"][0]["farm_tone"],"Criminal.l6t")

    def test_editor(self):
        root=tk.Tk()
        self.addCleanup(root.destroy)
        root.attributes("-alpha",0)
        errors=[]
        root.report_callback_exception=lambda *exc:errors.append(exc)
        e=Editor(root)
        root.geometry("1900x850")
        root.update()
        with patch("tkinter.filedialog.askopenfilenames",return_value=[str(self.rack.source)]):
            e.source_btn.invoke()
        root.update()
        self.assertEqual(len(e.donors.get_children()),112)
        self.assertTrue(e.fit_btn.winfo_manager())
        self.assertIn("Mississippi",e.preview["text"])
        e.assign_btn.invoke()
        root.update()
        self.assertEqual(e.bank.label(e.plan[e.slot]),"Mississippi Criminal")
        self.assertEqual(len(e.review.get_children()),1)
        self.assertTrue(e.review.winfo_ismapped())
        self.assertLessEqual(e.donors.winfo_width(),620)
        e.undo_btn.invoke()
        e.modes[PRE].invoke()
        root.update()
        self.assertEqual(e.assign_btn["state"],"disabled")
        self.assertFalse(e.find_btn.winfo_manager())
        e.modes[""].invoke()
        e.source_picker.current(0)
        e.pick_source()
        root.geometry("980x710")
        root.update()
        self.assertFalse(e.review.winfo_ismapped())
        self.assertTrue(e.fit_btn.winfo_manager())
        with patch("slot_editor.auto_farm",return_value=None),patch("tkinter.filedialog.askdirectory",return_value="") as picker:
            e.farm_btn.invoke()
            self.assertEqual(picker.call_args.kwargs["initialdir"],"C:/")
        self.assertFalse(errors)

"""Offline preamp exports, paired editing and relocation checks."""
from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest
from bank import Bank, PRE, discover
from firehawk_hd import Library
from slot_editor import Editor
from rig_data import Rig
import prox

MC="MississippiCriminal"
FULL="Class A-30TB"

class Pairs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        src=discover()
        cls.path=src["HD Pro X"]
        cls.lib=Library(src["Firehawk 1500 1.30"],False)

    def setUp(self):
        self.b=Bank(None,self.path)
        self.b.add_source(self.lib)
        self.ref=self.b.reference(self.lib,MC)
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.pathout=Path(folder.name)/"pair.phf.offline"

    def verify(self,b,plan):
        report=b.export(plan,self.pathout)
        r=Bank(None,self.pathout)
        self.assertEqual(len(r.targets),91)
        self.assertEqual(len(report["changes"]),len(plan))
        for k,e in b.targets.items():
            y=r.targets[k]
            self.assertEqual(e.code,y.code)
            if k not in plan:
                self.assertEqual(b.stream[e.start:e.end],r.stream[y.start:y.end])
                continue
            self.assertEqual(r.matched_name(k),y.name)
            donor,key=b.resolve(plan[k])
            expected=donor.entries[key]
            self.assertEqual(y.name,expected.name)
            selector=prox.tag(r.stream,y)
            expected_sel,positions,expected=prox.prepare(b,k,e,expected)
            self.assertEqual(selector,expected_sel)
            self.assertEqual(r.stream[y.record+8:y.end],expected.record(selector))
            for pos in positions:
                self.assertEqual(r.stream[pos:pos+len(expected.route)],expected.route)
        return report,r

    def test_repack_and_pair_persistence(self):
        plan={FULL:self.ref,FULL+PRE:self.ref+PRE}
        report,r=self.verify(self.b,plan)
        self.assertEqual(len(report["relocated_bytes_left"]),50)
        self.assertEqual(r.label(FULL+PRE),"Mississippi Criminal Pre")
        rig=Rig(self.pathout)
        rig.replace(0,r.targets[FULL].code)
        self.assertEqual(rig.counterpart(0,True),r.targets[FULL+PRE].code)
        rig.replace(0,rig.counterpart(0,True))
        self.assertEqual(rig.name(0),"Mississippi Criminal Pre")
        self.assertEqual(rig.counterpart(0,False),r.targets[FULL].code)
        base=Bank(None,self.path)
        reloaded=base.load(Path(str(self.pathout)+".json"),lambda _:self.lib.source)
        self.assertEqual(reloaded,plan)
        self.assertEqual(base.assemble(reloaded)[0],self.pathout.read_bytes())
        r.add_source(self.lib)
        r.assemble({FULL+PRE:r.reference(self.lib,"Line6SpinalPuppet Pre")})

    def test_literal_pre_in_full_model_name(self):
        full="Solo 100 Ovrdrive"
        ref=self.b.reference(self.lib,"BritJMPre")
        self.verify(self.b,{full:ref,full+PRE:ref+PRE})
        rig=Rig(self.pathout)
        amp=rig.bank.targets[full].code
        pre=rig.bank.targets[full+PRE].code
        rig.replace(0,amp)
        self.assertEqual(rig.name(0),"Brit JM Pre")
        self.assertEqual(rig.counterpart(0,True),pre)
        rig.replace(0,pre)
        self.assertEqual(rig.counterpart(0,False),amp)

    def test_pre_only_and_rejections(self):
        b=self.b
        self.assertIn("640",b.issue(FULL+PRE,self.ref+PRE))
        self.assertTrue(b.issue(FULL,self.ref+PRE))
        self.assertTrue(b.issue(FULL+PRE,self.ref))
        with self.assertRaises(ValueError):
            b.assemble({FULL+PRE:self.ref+PRE})
        ref=b.reference(self.lib,"Line6SpinalPuppet Pre")
        report,r=self.verify(b,{FULL+PRE:ref})
        self.assertNotIn("relocated_bytes_left",report)
        self.assertEqual(r.label(FULL),FULL)

    def test_preamp_library_batches(self):
        b=self.b
        pending=sorted(self.lib.entries,key=lambda k:-self.lib.entries[k].size)
        batch=0
        while pending:
            plan={}
            if batch:
                # A small amp creates enough space for larger preamp records.
                plan["Tweed B-Man Nrm"]=b.reference(self.lib,"Line6SpinalPuppet")
            before=len(pending)
            for key in pending[:]:
                ref=b.reference(self.lib,key+PRE)
                valid=[k for k in b.targets if k.endswith(PRE) and k not in plan and not b.issue(k,ref,plan)]
                if valid:
                    size=self.lib.entries[key].size
                    slot=min(valid,key=lambda k:(b.targets[k].capacity<size,abs(b.targets[k].capacity-size)))
                    plan[slot]=ref
                    pending.remove(key)
            self.assertLess(len(pending),before,pending)
            batch+=1
            self.pathout=self.pathout.with_name(str(batch)+".phf.offline")
            self.verify(b,plan)

    def test_pairs_ui(self):
        root=tk.Tk()
        self.addCleanup(root.destroy)
        root.withdraw()
        errors=[]
        root.report_callback_exception=lambda *args:errors.append(args)
        e=Editor(root)
        e.select("HD Pro X")
        e.slot=FULL
        e.mode("Both")
        e.put(FULL,"Super O")
        self.assertEqual(e.plan,{FULL:"Super O",FULL+PRE:"Super O Pre"})
        e.restore()
        self.assertFalse(e.plan)
        e.add_firmware([self.lib.source])
        e.mode("Both")
        e.query.set("mississippi")
        root.update()
        self.assertEqual(e.assign_btn["text"],"Replace both")
        self.assertIn("repack",e.capacity["text"])
        e.assign_btn.invoke()
        root.update()
        self.assertEqual(e.plan,{FULL:self.ref,FULL+PRE:self.ref+PRE})
        self.assertEqual(len(e.review.get_children()),2)
        e.undo()
        self.assertFalse(e.plan)
        e.mode(PRE)
        e.query.set("mississippi")
        root.update()
        self.assertEqual(e.assign_btn["state"],"disabled")
        e.query.set("spinal")
        root.update()
        e.assign_btn.invoke()
        self.assertEqual(set(e.plan),{FULL+PRE})
        e.undo()
        self.assertFalse(errors,errors)

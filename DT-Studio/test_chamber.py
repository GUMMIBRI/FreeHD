"""Offline integration checks. Private firmware fixtures stay outside the source tree."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import builder_view as view
import dt_chamber as fx
import dt_app as ui
import mixed_workspace as ws
import workbench


class Chamber(TestCase):
    def heavy(self):
        with patch.object(ws.fd,"askopenfilename",return_value=""):
            try:return ws.find_base()
            except ValueError:self.skipTest("Local Heavy 30 fixture missing")

    def test_limits(self):
        for invalid in ("boost",None,"chamber-before","resonance-mid",""):
            with self.assertRaises(ValueError):fx.validate(invalid,2,True)
        for pid in (0,1,3,4):
            with self.assertRaises(ValueError):fx.validate("boost-after",pid,False)
        with self.assertRaises(ValueError):fx.validate("boost-before",2,False)

    def test_stock_project(self):
        path=ui.b.find_file("A25_HD_2.00.vaf")
        if not path:self.skipTest("Local stock Head fixture missing")
        with TemporaryDirectory() as tmp,patch.object(ui.profiles,"ROOT",Path(tmp)):
            bank=workbench.Head50(path.read_bytes(),2)
            p=workbench.Project(bank,[1]*8,path)
            p.set_chamber("boost-after")
            out=Path(tmp)/"boost.vaf.offline"
            self.assertTrue(p.export(out).startswith("ceb7f4800a"))
            saved=workbench.read_doc(Path(str(out)+".dtbank.json"))
            p.undo()
            self.assertFalse(p.needs_firmware)
            p.restore(saved)
            self.assertEqual(p.chamber,"boost-after")
            q=workbench.Project(workbench.Head50(out.read_bytes(),2),[1]*8,out)
            self.assertTrue(q.base,q.problem)
            self.assertEqual(q.chamber,"boost-after")
            self.assertEqual(q.result({})[0],out.read_bytes())
            q.set_chamber("chamber")
            self.assertEqual(q.result({})[0],path.read_bytes())
            raw,report=p.result({0:"slot:1"})
            changed=ui.b.Bank(raw,2)
            self.assertEqual(changed.slots[0].key,bank.slots[1].key)
            self.assertEqual(report["output_sha256"],changed.hash)
            fx.verify_choice(changed,"boost-after")

    def test_heavy_ui(self):
        path,base=self.heavy()
        with TemporaryDirectory() as tmp,patch.object(ui.profiles,"ROOT",Path(tmp)),patch.object(ui.m,"ports",side_effect=AssertionError):
            root=ui.Tk()
            root.withdraw()
            errors=[]
            root.report_callback_exception=lambda *e:errors.append(e)
            try:
                a=ui.Studio(root,"builder")
                a.pid=2
                a.load(path)
                root.update()
                self.assertEqual(a.export_mixed["state"],"disabled")
                dlg=view.chamber_dialog(a)
                dlg.options[0,"resonance"].invoke()
                dlg.options[1,"before"].invoke()
                dlg.apply_button.invoke()
                self.assertEqual(a.project.chamber,"resonance-before")
                self.assertEqual(a.export_mixed["state"],"normal")
                self.assertFalse(a.project.digest)
                a.stage_page(1)
                box=a.cfields["verb"]
                self.assertIn("Resonance",box["values"][6])
                box.current(6)
                box.event_generate("<<ComboboxSelected>>")
                root.update()
                self.assertEqual(a.project.setup_for(0)["verb"],5)
                self.assertEqual(a.mix_label["text"],"Resonance amount")
                self.assertFalse(a.cfields["tone"].winfo_manager())
                dlg=view.chamber_dialog(a)
                dlg.options[0,"chamber"].invoke()
                dlg.apply_button.invoke()
                self.assertEqual(box.current(),6)
                self.assertEqual(a.cfields["tone"].winfo_manager(),"grid")
                self.assertEqual(a.project.digest,base.hash)
                a.undo_step()
                self.assertEqual(a.project.chamber,"resonance-before")
                out=Path(tmp)/"trial.dtbank.json"
                digest=ws.write_build(a.project,out,False)
                self.assertTrue(digest.startswith("be7ce1eafa"))
                self.assertEqual(ws.mix.verify_offline(base,out)["settings"]["chamber"],"resonance-before")
                self.assertEqual(json.loads((Path(tmp)/"trial.voices.json").read_bytes())["sha256"],digest)
                self.assertFalse(errors,errors)
            finally:
                for cb in root.tk.call("after","info"):root.after_cancel(cb)
                root.destroy()

    def test_mixed(self):
        _,heavy=self.heavy()
        path=Path.home()/"Desktop/DT50 Head - Mixed Test.dtbank.json"
        if not path.exists():self.skipTest("Local mixed project missing")
        p=ws.Mixed(heavy,ws.read_doc(path))
        self.assertEqual(p.chamber,"chamber")
        p.set_chamber("boost-before")
        with TemporaryDirectory() as tmp:
            dest=Path(tmp)/"heads.vaf"
            digest=ws.write_build(p,dest,True)
            self.assertTrue(digest.startswith("3c84d3790a"))
            result=ws.Bank(dest.read_bytes(),2)
            doc=ws.read_doc(dest.with_suffix(ws.SUFFIX))
            project=ws.Mixed(heavy,doc,result)
            self.assertEqual(project.digest,digest)
            self.assertEqual(project.chamber,"boost-before")
            doc["settings"]["chamber"]="boost-after"
            with self.assertRaises(ValueError):ws.Mixed(heavy,doc,result)
            project.set_chamber("boost-after")
            self.assertIsNone(project.digest)
            project.undo()
            self.assertEqual(project.digest,digest)

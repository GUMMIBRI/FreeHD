"""Mixed bank allocation, in-memory firmware verification and offline editor tests."""
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
import mixed_bank as mix
import studio as ui


class Mixed(unittest.TestCase):
    def test_allocations(self):
        rows={k:{} for k in "abcd"}
        self.assertEqual(mix.allocate(["a","a","b",17,23,2,3,4],rows),
                         ({"a":21,"b":28},[21,21,28,17,23,2,3,4]))
        self.assertEqual(mix.allocate(["a","b","c",17,1,2,3,4],rows)[1][:3],[23,21,28])
        for bad in (["a","b","c",17,23,2,3,4],["a","b","c","d",1,2,3,4],
                    [True]*8, [0]*8, [31]*8, ["missing"]*8, ["a"]*7):
            with self.assertRaises(ValueError):mix.allocate(bad,rows)

    def test_window(self):
        base=Path.home()/"Desktop"/"DT50 - Previous Heavy 30 v1"/mix.BASE_NAME
        rows=mix.library.entries()
        sel=mix.initial(rows)
        if not base.exists() or sum(type(k)==str for k in sel)!=2:
            self.skipTest("Local Heavy 30 and 5153 fixtures absent")
        with tempfile.TemporaryDirectory() as temp,patch.object(ui.profiles,"ROOT",Path(temp)),patch.object(ui.m,"ports",return_value=([],[])),patch.object(ui.Studio,"start_enabled",return_value=False),patch.object(ui.msg,"showerror",side_effect=AssertionError):
            root=ui.Tk()
            root.withdraw()
            errors=[]
            root.report_callback_exception=lambda *exc:errors.append(exc)
            try:
                app=ui.Studio(root,"builder")
                mix.show(app)  # Legacy preview and project compatibility
                top=app.mixed_window
                top.withdraw()
                def all_widgets(w):
                    yield w
                    for child in w.winfo_children():
                        yield from all_widgets(child)
                picks=[w for w in all_widgets(top) if isinstance(w,ui.ttk.Combobox)]
                buttons={w["text"]:w for w in all_widgets(top) if isinstance(w,ui.tk.Button)}
                self.assertEqual(len(picks),8)
                self.assertIn("Red - Amp Only",picks[2].get())
                self.assertIn("Red Boost - Amp Only",picks[4].get())
                target=Path(temp)/"preview.dtbank.json"
                with patch.object(ui.fd,"asksaveasfilename",return_value=str(target)):
                    buttons["Build preview and save"].invoke()
                deadline=time.monotonic()+12
                while not target.exists() and time.monotonic()<deadline and not errors:
                    root.update()
                    time.sleep(.025)
                self.assertFalse(errors,errors)
                self.assertEqual(mix.reopen(target,rows),sel)
                doc=json.loads(target.read_bytes())
                self.assertEqual(doc["slots"],[13,24,23,17,21,12,26,5])
                self.assertFalse(doc["hardware_verified"])
                self.assertEqual(doc["models"]["normal"][22]["name"],rows[sel[2]]["name"])
                self.assertEqual(doc["models"]["normal"][20]["name"],rows[sel[4]]["name"])
                self.assertEqual(len(doc["models"]["low"]),30)
                picks[2].current(0)
                with patch.object(ui.fd,"askopenfilename",return_value=str(target)):
                    buttons["Open project"].invoke()
                self.assertIn("Red - Amp Only",picks[2].get())
                self.assertFalse(list(Path(temp).rglob("*.vaf")))
                image=next(Path(temp).glob("*.vaf.offline"))
                self.assertEqual(mix.library.digest(image.read_bytes()),doc["verified_image_sha256"])
                self.assertTrue(mix.Bank(image.read_bytes(),2).controller_ok)
                self.assertEqual(mix.verify_offline(mix.base_from(base),target),doc)
                card=mix.output_files(target)[1].read_text(encoding="utf-8-sig")
                for name in mix.VOICES+["5150 III Red - Amp Only","5150 III Red Boost - Amp Only","Drive 5","Amp only"]:
                    self.assertIn(name,card)
                with patch.object(ui.fd,"askopenfilename",return_value=str(target)),patch.object(ui.msg,"showinfo") as info:
                    buttons["Check saved build"].invoke()
                    deadline=time.monotonic()+15
                    while not info.called and time.monotonic()<deadline and not errors:
                        root.update()
                        time.sleep(.025)
                    self.assertTrue(info.called,errors)
                trial=Path(temp)/"test.vaf"
                with patch.object(ui.msg,"askyesno",return_value=False):
                    buttons["Export test VAF..."].invoke()
                self.assertFalse(trial.exists())
                with patch.object(ui.msg,"askyesno",return_value=True),patch.object(ui.fd,"asksaveasfilename",return_value=str(trial)):
                    buttons["Export test VAF..."].invoke()
                    deadline=time.monotonic()+15
                    while not trial.exists() and time.monotonic()<deadline and not errors:
                        root.update()
                        time.sleep(.025)
                self.assertFalse(errors,errors)
                self.assertEqual(trial.read_bytes(),image.read_bytes())
                self.assertEqual(json.loads(trial.with_suffix(".models.json").read_bytes()),doc["models"])
                draft=json.loads(trial.with_suffix(".voices.json").read_bytes())
                self.assertEqual([d["model"] for d in draft["edits"]],doc["slots"])
                self.assertEqual(draft["sha256"],doc["verified_image_sha256"])
                self.assertEqual(mix.verify_offline(mix.base_from(base),trial.with_suffix(".dtbank.json")),doc)
                with self.assertRaisesRegex(ValueError,"unused file"):
                    mix.export_test(trial,doc,trial.read_bytes())
                image.write_bytes(image.read_bytes()[:-1])
                with self.assertRaisesRegex(ValueError,"image differs"):
                    mix.verify_offline(mix.base_from(base),target)
                doc["slots"][2]=1
                target.write_text(json.dumps(doc))
                with self.assertRaisesRegex(ValueError,"plan differs"):
                    mix.verify_offline(mix.base_from(base),target)
                self.assertFalse(app.plan)
                self.assertIsNone(root.grab_current())
                buttons["Close"].invoke()
                self.assertIsNone(app.mixed_window)
                self.assertFalse(errors,errors)
            finally:
                for cb in root.tk.call("after","info"):
                    root.after_cancel(cb)
                root.destroy()

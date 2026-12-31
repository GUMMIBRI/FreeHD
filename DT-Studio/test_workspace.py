"""Exercise one project across the model list, both voice views and DT Live drafts."""
from pathlib import Path
import json
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import studio as ui
import mixed_workspace as ws


class Integrated(TestCase):
    def test_offline_live_session(self):
        import sys
        vaf=Path.home()/"Desktop/DT50 Head - Mixed Test.vaf"
        if not vaf.exists():self.skipTest("Local voice fixture absent")
        with TemporaryDirectory() as temp,patch.object(ui.profiles,"ROOT",Path(temp)),patch.object(ui.m,"ports",side_effect=AssertionError),patch.object(sys,"argv",["DT-Live","--voices"]):
            root=ui.Tk()
            root.withdraw()
            try:
                app=ui.Studio(root,"live")
                app.pid=2
                app.load(vaf,False)
                app.page="live"
                app.restore(vaf.with_suffix(".voices.json"))
                root.update()
                self.assertTrue(app.offline_draft)
                self.assertFalse(app.session.tx)
                self.assertEqual(app.voice_number(False,7),28)
                self.assertEqual(app.voice_number(False,0),13)
                self.assertFalse(app.known())
            finally:
                for cb in root.tk.call("after","info"):root.after_cancel(cb)
                root.destroy()

    def test_desktop_mixed(self):
        vaf=Path.home()/"Desktop/DT50 Head - Mixed Test.vaf"
        if not vaf.is_file() or not vaf.with_suffix(ws.SUFFIX).is_file():
            self.skipTest("Local three-capture firmware unavailable")
        raw=vaf.read_bytes()
        with TemporaryDirectory() as temp,patch.object(ui.profiles,"ROOT",Path(temp)),patch.object(ui.m,"ports",side_effect=AssertionError),patch.object(ui.msg,"showerror",side_effect=AssertionError),patch.object(ui.msg,"askokcancel",return_value=True):
            root=ui.Tk()
            root.withdraw()
            errors=[]
            root.report_callback_exception=lambda *e:errors.append(e)
            try:
                app=ui.Studio(root,"builder")
                app.pick(2)
                self.assertTrue(app.load(vaf))
                root.update()
                p=app.project
                self.assertTrue(p.mixed)
                self.assertEqual(app.step,1)
                self.assertEqual(p.ids,[13,24,23,17,21,12,26,28])
                self.assertEqual(p.digest,ws.lib.digest(raw))
                self.assertEqual(app.voice_choices[:30],list(range(1,31)))
                self.assertIn("5150 III Red",app.voice_list.get(22))
                self.assertIn("B52",app.cards[7]["text"])
                self.assertEqual(app.save_mixed["text"],"Save voices…")
                app.assign_voice(0,23)
                app.voice_field("bass",46)
                app.builder_lock()
                app.voice_field("vol",40)
                for k,v in (("top",3),("cls",2),("tube",1),("boost",2),("phase",1),("cap",2)):
                    w=app.cfields[k]
                    w.current(v)
                    w.event_generate("<<ComboboxSelected>>")
                    root.update()
                self.assertEqual(p.setup_for(0)["phase"],0)
                self.assertEqual(p.setup_for(0)["boost"],127)
                self.assertEqual(p.setup_for(0)["cls"],127)
                self.assertEqual(p.setup_for(0)["top"],2)
                app.stage_page(2)
                self.assertFalse(any("NAM" in name for name in app.voice_list.get(0,"end")))
                app.assign_voice(0,4)
                app.voice_field("vol",19)
                app.show("allslots")
                self.assertIn("Red",app.cells[23][1]["text"])
                self.assertIn("A I",app.cells[23][3]["text"])
                app.open_voice_page()
                saved=Path(temp)/"test.dtbank.json"
                with patch.object(ws.fd,"asksaveasfilename",return_value=str(saved)),patch.object(ws,"build",side_effect=AssertionError):
                    app.quick_save()
                    self.assertFalse(list(Path(temp).glob("*.vaf")))
                    back=ws.open_mixed(app,saved)
                    self.assertEqual(p.digest,back.digest)
                normal=json.loads((Path(temp)/"test.voices.json").read_bytes())
                low=json.loads((Path(temp)/"test.low.voices.json").read_bytes())
                self.assertEqual(normal["sha256"],ws.lib.digest(raw))
                self.assertEqual(normal["edits"][0]["bass"],46)
                self.assertEqual(normal["edits"][0]["vol"],40)
                self.assertEqual(low["edits"][0]["vol"],19)
                self.assertEqual(low["edits"][0]["model"],4)
                self.assertNotIn("boost",low["edits"][0])
                app.stage_page(0)
                # Same source, destination and Place action for a bank amp and a capture.
                self.assertEqual(len(app.nav),2)
                self.assertEqual(len(app.dest.get_children()),30)
                app.library_tree.selection_set("slot:12")
                app.pick_source()
                app.dest.selection_set("4")
                app.pick_dest()
                self.assertEqual(app.place_button["text"],"Place in 05  →")
                app.place_button.invoke()
                self.assertEqual(back.model(4).key,back.image.slots[12].key)
                linked=ws.build(back.image,back.document())
                self.assertEqual(linked.slots[4].key,back.image.slots[12].key)
                self.assertEqual(linked.slots[22].origin,ws.lib.FAMILY)
                self.assertEqual(linked.slots[27].origin,ws.lib.FAMILY)
                app.undo_step()
                self.assertEqual(back.digest,p.digest)
                app.drop(27,None)
                key=next(k for k,d in back.rows.items() if d["name"]=="FULL_B52AT100-OD")
                app.library_tree.selection_set("nam:"+key)
                app.pick_source()
                self.assertEqual(app.dest.item("27","values")[3],"Fits")
                self.assertEqual(app.dest.item("4","values")[3],"Unavailable")
                prior=back.plan.copy()
                app.find_slot.invoke()
                self.assertIn(app.idx,(20,22))
                self.assertEqual(back.plan,prior)
                app.dest.selection_set("27")
                app.pick_dest()
                app.place_button.invoke()
                self.assertEqual(back.digest,p.digest)
                app.undo_step()
                self.assertFalse(back.digest)
                self.assertEqual(app.save_mixed["text"],"Save project…")
                app.stage_page(1)
                key=next(k for k,d in back.rows.items() if d["name"]=="FULL_B52AT100-OD")
                app.assign_voice(7,key)
                self.assertEqual(back.digest,p.digest)
                app.undo_step()
                self.assertFalse(back.digest)
                app.undo_step()
                self.assertEqual(back.digest,p.digest)
                export=Path(temp)/"roundtrip.vaf"
                ws.write_build(back,export,True)
                self.assertEqual(export.read_bytes(),raw)
                self.assertEqual(ws.mix.verify_offline(back.image,export.with_suffix(ws.SUFFIX))["settings"]["voices"][0],23)
                root.update()
                self.assertFalse(errors,errors)
            finally:
                for cb in root.tk.call("after","info"):root.after_cancel(cb)
                root.destroy()

"""Exercise one-window routing, local edits and hardware-free connection states."""
import tkinter as tk
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import device_watch, family_hub
import live
from slot_editor import Editor
from studio import Studio
from test_free_usb import Transport,active,stream


class Unified(TestCase):
    def test_detect(self):
        with patch("win_prox.identify",side_effect=ValueError("wrong driver")),patch("win_prox.WinUSB") as driver:
            with self.assertRaises(ValueError):device_watch.snapshot(lambda:False)
            driver.assert_not_called()
        with patch("win_prox.identify"), patch("win_prox.WinUSB",return_value=Transport(stream(active()))) as driver:
            cap=device_watch.snapshot(lambda:False)
            self.assertEqual(cap.selection.preset,52)
            self.assertTrue(driver.return_value.closed)

    def test_shell(self):
        path=family_hub.dt_bank.find_file("A25_HD_2.00.vaf")
        if not path:self.skipTest("DT50 Head fixture unavailable")
        with TemporaryDirectory() as temp,patch.object(live,"ports",side_effect=AssertionError), \
             patch("win_prox.identify",side_effect=AssertionError),patch("subprocess.Popen",side_effect=AssertionError), \
             patch("tkinter.messagebox.showerror",side_effect=AssertionError),patch("nam_link.Bindings.publish"):
            root=tk.Tk()
            root.withdraw()
            self.addCleanup(root.destroy)
            e=Editor(root,library_dir=Path(temp),choose_target=True)
            s=Studio(root,e,offline=True)
            if not s.live.rig:self.skipTest("HD fixture unavailable")
            h=s.hub
            errors=[]
            root.report_callback_exception=lambda *args:errors.append(args)
            before=s.live.rig
            h.open_any(path)
            a=h.apps["builder"]
            self.assertEqual(a.bank.pid,2)
            self.assertEqual(len(a.bank.slots),60)
            self.assertEqual(len(a.products),5)
            self.assertTrue((Path(temp)/"Test library"/"Sources"/(a.bank.hash+".vaf")).is_file())
            for i in a.kinds:a.tab(i)
            a.tab(5)
            self.assertEqual(len(a.library_tree.get_children()),len(a.nam_entries))
            if a.nam_entries:
                shelf=s.show_library()
                shelf.source.set("NAM A2 Lite")
                shelf.choose("Amp")
                self.assertTrue(shelf.rows)
                self.assertTrue(shelf.item.status=="NAM")
                shelf.win.destroy()
            h.switch_role()
            dt=h.apps["live"]
            dt.pick(2)
            dt.local_stock()
            self.assertTrue(dt.offline_draft)
            dt.change("gain",48)
            h.choose("Fi")
            root.update()
            h.choose("HD")
            root.update()
            s.tab(0)
            self.assertIs(s.live.rig,before)
            self.assertIn("Offline",s.watch.button["text"])
            h.choose("DT")
            self.assertEqual(h.apps["live"].edits[0]["gain"],48)
            self.assertFalse(errors,errors)
            for cb in root.tk.call("after","info"):root.tk.call("after","cancel",cb)

"""Only local test fixtures. Creates no firmware and touches no device."""
import tempfile
from pathlib import Path
import tkinter as tk
import unittest
from unittest.mock import patch
from bank import discover
from slot_editor import Editor
import nam_lab

class Lab(unittest.TestCase):
    def test_lab(self):
        lab=Path(__file__).resolve().parents[2]/"free-hd-nam-preview/prox5150"
        if not lab.is_dir() or not discover().get("HD Pro X"):
            self.skipTest("Local model fixtures or HD Pro X image absent")
        r=tk.Tk()
        r.withdraw()
        self.addCleanup(r.destroy)
        editor=Editor(r,choose_target=True)
        editor.open_firmware(discover()["HD Pro X"])
        r.update()
        editor.query.set("NAM")
        editor.library()
        self.assertFalse(editor.donors.get_children())
        self.assertIn("NAM Lab",editor.preview.cget("text"))
        editor.query.set("Panama")
        editor.library()
        self.assertTrue(editor.donors.get_children())
        editor.nam_lab_btn.invoke()
        top=next(c for c in r.winfo_children() if isinstance(c,tk.Toplevel) and 'NAM Lab' in c.title())
        top.withdraw()
        def walk(w):
            yield w
            for c in w.winfo_children():
                yield from walk(c)
        btn={c["text"]:c for c in walk(top) if isinstance(c,tk.Button)}
        with tempfile.TemporaryDirectory() as d:
            override=patch.object(nam_lab.nam_catalog.library,"ROOT",Path(d)/"NAM")
            override.start()
            self.addCleanup(override.stop)
            for label,tag in (("Gain 7","gain 7"),("All noon","noon")):
                btn[label].invoke()
                path=Path(d)/"sample.fhmodel"
                with patch("tkinter.filedialog.asksaveasfilename",return_value=str(path)):
                    btn["Save model..."].invoke()
                self.assertEqual(path.read_bytes(),(lab/f"5150 G 7 - {tag}.fhmodel").read_bytes())
            self.assertEqual(len(nam_lab.nam_catalog.library.entries()),2)
        self.assertFalse(editor.plan)

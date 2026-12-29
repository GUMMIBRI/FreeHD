"""Library persistence tests using temporary source copies and no hardware."""
from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest
from unittest.mock import patch
from bank import discover
from slot_editor import Editor
from studio import Studio


class Persistent(unittest.TestCase):
    def test_firehawk_imports_in_either_order(self):
        paths=discover()
        files=[paths.get(v) for v in ("Firehawk 1500 1.30","Firehawk FX 1.30")]
        if not all(files) or "HD Pro X" not in paths:
            self.skipTest("Supply both Firehawk images.")
        for a,b in [files,files[::-1]]:
            with TemporaryDirectory() as d:
                root=tk.Tk()
                root.withdraw()
                try:
                    e=Editor(root,library_dir=Path(d))
                    e.add_firmware([a])
                    e.genre_filter.set("Metal")
                    e.sort_order.set("Largest first")
                    e.query.set("criminal")
                    root.update()
                    def state():
                        return (e.genre_filter.get(), e.sort_order.get(), e.query.get(),
                                e.donors.get_children(),e.donors.selection(),e.source_picker.get())
                    before=state()
                    self.assertTrue(before[4])
                    e.add_firmware([b])
                    root.update()
                    self.assertEqual(before,state())
                    self.assertIn("0 new models",e.status["text"])
                    self.assertEqual(list(e.source_picker["values"]).count("Firehawk / AMPLIFi"),1)
                finally:
                    root.destroy()

    def test_saved_sources_without_originals(self):
        paths = discover()
        if not {"HD Pro X","HD500X","AMPLIFi TT 2.61"} <= paths.keys():
            self.skipTest("Supply both target images and the TT firmware.")
        with TemporaryDirectory() as d:
            base = Path(d)
            lib = base/"Library"
            originals = []
            for version in ("HD Pro X","HD500X","AMPLIFi TT 2.61"):
                dest = base/paths[version].name
                dest.write_bytes(paths[version].read_bytes())
                originals.append(dest)
            pod, other, donor = originals
            root = tk.Tk()
            root.withdraw()
            try:
                e = Editor(root,folders=[],library_dir=lib,choose_target=True)
                with patch("studio.discover",return_value={}):
                    suite = Studio(root,e,str(pod))
                self.assertEqual(e.saved_targets()[0].image,pod.read_bytes())
                e.add_firmware([donor])
                self.assertIn("Added",e.library_status["text"])
                e.add_firmware([donor])
                self.assertIn("0 new models",e.library_status["text"])
                e.open_firmware(other)
                self.assertEqual(len(e.saved_targets()),2)
                e.open_firmware(pod)
                self.assertEqual(len(e.saved_targets()),2)
                self.assertIn("Already",e.status["text"])
                root.update()
            finally:
                root.destroy()
            for file in originals:
                file.rename(file.with_suffix(".moved"))
            root = tk.Tk()
            root.withdraw()
            try:
                copy = Editor(root,folders=[],library_dir=lib,choose_target=True)
                self.assertEqual(len(copy.saved_targets()),2)
                cached = next(s for s in copy.saved_targets() if s.device=="HD Pro X")
                copy.open_firmware(cached.source)
                self.assertIn(pod.name,copy.info["text"])
                copy.query.set("Mississippi")
                root.update()
                self.assertEqual(len(copy.donors.get_children()),1)
                copy.assign()
                self.assertTrue(copy.plan)
                copy.bank.export(copy.plan,base/"roundtrip.phf.offline")
            finally:
                root.destroy()

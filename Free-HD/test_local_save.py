"""Offline checks. All writes go to a temporary directory."""
import os
from pathlib import Path
import tempfile
import tkinter as tk
import unittest
from unittest.mock import Mock, patch

from bank import discover
from local_save import write_files
from rig_data import Rig
from slot_editor import Editor


class LocalSaveTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def test_report_rolled_back_if_image_locked(self):
        target = self.folder / "example.phf"
        side = self.folder / "example.phf.json"
        old = {side:b"old report", target:b"old image"}
        write_files(old)
        replace = os.replace

        def locked(src, dst):
            if dst == target:
                raise PermissionError("Image locked")
            replace(src, dst)

        approve = Mock(return_value=True)
        with patch("local_save.os.replace", side_effect=locked):
            with self.assertRaisesRegex(PermissionError, "Image locked"):
                write_files({side:b"report", target:b"image"}, approve)
        approve.assert_called_once_with([side, target])
        self.assertEqual({p:p.read_bytes() for p in self.folder.iterdir()}, old)

    def test_preset_and_setlist(self):
        rig = Rig(discover()["HD Pro X"])
        for group, ext in [(False, ".pxe"), (True, ".pxs")]:
            path = self.folder / ("out"+ext)
            path.write_bytes(b"prior")
            self.assertFalse(rig.save(path, group, approve=lambda files:False))
            self.assertEqual(path.read_bytes(), b"prior")
            rig.save(path, group, approve=lambda files:True)
            reader = Rig(rig.bank.source)
            reader.open(path)
            count = 64 if group else 1
            self.assertEqual(reader.tones[:count],rig.tones[:count])

    def test_overwrite_project_and_reexport_open_target(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        editor = Editor(root, folders=[], library_dir=self.folder/"Library", choose_target=True)
        path = self.folder / "copy.phf"
        original = discover()["HD Pro X"].read_bytes()
        path.write_bytes(original)
        editor.open_firmware(path)
        editor.put("Tweed B-Man Nrm","Bomber Uber",editor.bank)
        self.assertTrue(editor.plan)
        project = self.folder / "plan.json"
        project.write_bytes(b"prior")
        report = Path(str(path)+".json")
        with patch("tkinter.filedialog.asksaveasfilename",return_value=str(project)) as dialog, \
             patch("tkinter.messagebox.askyesno",return_value=False) as ask, \
             patch("tkinter.messagebox.showerror",side_effect=AssertionError):
            editor.save()
            self.assertEqual(project.read_bytes(),b"prior")
            ask.return_value = True
            editor.save()
            self.assertIn(b"Bomber Uber",project.read_bytes())
            dialog.return_value = str(path)
            ask.return_value = False
            self.assertIsNone(editor.export())
            self.assertFalse(report.exists())
            self.assertEqual(path.read_bytes(),original)
            ask.return_value = True
            self.assertEqual(editor.export(),path)
            self.assertEqual(editor.bank.label("Tweed B-Man Nrm"),"Bomber Uber")
            self.assertTrue(report.exists())
            self.assertEqual(editor.bank.image,path.read_bytes())
            editor.put("BF 'Lux Vib","PV Panama",editor.bank)
            ask.reset_mock()
            self.assertEqual(editor.export(),path)
            ask.assert_called_once()
            self.assertIn(str(report),ask.call_args.args[1])
            self.assertEqual(editor.bank.label("Tweed B-Man Nrm"),"Bomber Uber")
            self.assertEqual(editor.bank.label("BF 'Lux Vib"),"PV Panama")
            self.assertEqual(editor.bank.image,path.read_bytes())

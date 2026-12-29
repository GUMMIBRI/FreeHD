"""Requires a local Pro X P26 2.62 image. No hardware access."""
from pathlib import Path
import tempfile
import tkinter as tk
import unittest
from unittest.mock import patch

from bank import Bank, discover
from pro_lcd import audit, columns, font_and_directory
from sections import encode_name
from slot_editor import Editor


class ProLCD(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank=Bank(None,discover()["HD Pro X"])

    def test_stock(self):
        b=self.bank
        f,_=font_and_directory(b.stream)
        self.assertEqual(columns(f,"Flip Top"),columns(f,"FLIP TOP"))
        self.assertEqual(len(columns(f,"Flip Top")),30)
        self.assertEqual(len(columns(f,"Mississippi Criminal")),82)
        report=audit(b,{},b.image)
        self.assertEqual(len(report["widths_px"]),91)
        self.assertFalse(report["unverified_ids"])

    def test_mismatch(self):
        b=self.bank
        image,_=b.assemble({"BF 'Lux Vib":"PV Panama"})
        with self.assertRaisesRegex(ValueError,"LCD check failed"):
            audit(b,{"BF 'Lux Vib":"Bomber Uber"},image)
        report=audit(b,{"BF 'Lux Vib":"PV Panama"},image)
        self.assertFalse(report["unverified_ids"])

    def test_repair_on_export(self):
        b=self.bank
        e=b.entries["Flip Top"]
        stream=bytearray(b.stream)
        stream[e.start+48:e.start+80]=encode_name("Old label")
        root=tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"in.phf"
            out=Path(tmp)/"out.phf"
            path.write_bytes(b.container.replace(stream))
            editor=Editor(root,folders=[],choose_target=True)
            editor.open_firmware(path)
            with patch("tkinter.filedialog.asksaveasfilename",return_value=str(out)), \
                 patch("tkinter.messagebox.askyesnocancel",return_value=None) as choice, \
                 patch("tkinter.messagebox.showerror",side_effect=AssertionError):
                self.assertIsNone(editor.export())
                self.assertFalse(out.exists())
                self.assertFalse(editor.plan)
                choice.return_value=True
                self.assertEqual(editor.export(),out)
                self.assertEqual(Bank(None,out).stream,b.stream)
                self.assertEqual(Bank(None,path).stream,stream)
                editor.undo()
                self.assertFalse(editor.plan)

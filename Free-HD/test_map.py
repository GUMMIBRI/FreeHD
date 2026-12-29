"""Tests for the offline model map, including a deliberately stale model label."""
import struct
from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest
from unittest.mock import patch

from bank import Bank, discover
from firmware import PRODUCT
from model_map import models, read_tones, preset_rows, TONE
from slot_editor import Editor
from test_custom import customized


SLOT = "Tweed B-Man Nrm"


def preset(bank):
    data = bytearray(TONE)
    struct.pack_into(">4sI8xI",data,0,b"H5EP",1,PRODUCT[bank.device])
    data[40:46] = b"My amp"
    struct.pack_into(">IH",data,80,bank.entries[SLOT].code,0x507)
    struct.pack_into(">IH",data,336,bank.entries[SLOT+" Pre"].code,0x508)
    return data


class MapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bank = Bank("HD Pro X", discover()["HD Pro X"])

    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.tone = self.folder/"my.pxe"
        self.tone.write_bytes(preset(self.bank))

    def test_stale_label(self):
        self.assertEqual(sum(m.state == "Matched" for m in models(self.bank, {})),91)
        data = bytearray(self.bank.stream)
        target = self.bank.entries[SLOT]
        source = self.bank.entries["Bomber Uber"]
        data[target.record:target.end] = self.bank.stream[source.record:source.end].ljust(target.end-target.record,b"\0")
        custom = self.folder/"modified.any"
        custom.write_bytes(self.bank.container.replace(data))
        reopened = Bank(None,custom)
        rows = list(models(reopened,{}))
        row = next(m for m in rows if m.slot == SLOT)
        self.assertEqual((row.name,row.match,row.state),(SLOT,"Bomber Uber","Label differs"))
        tones = read_tones(self.tone, reopened.device)
        self.assertEqual(list(preset_rows(tones,rows))[0][0][2], SLOT+" [Bomber Uber]")

    def test_extra_row_and_custom_data(self):
        image = self.folder/"modified.phf"
        image.write_bytes(customized(self.bank))
        rows = list(models(Bank(None,image),{}))
        self.assertEqual(len(rows),92)
        self.assertEqual(next(m for m in rows if m.slot=="BF Double Nrm").state, "Custom data")
        self.assertFalse(rows[-1].slot)

    def test_preset_checks(self):
        raw = self.tone.read_bytes()
        with self.assertRaises(ValueError):
            read_tones(self.tone,"HD500X")
        for error in (raw[:-1],raw+b"x",raw[:340]+bytes(2)+raw[342:]):
            self.tone.write_bytes(error)
            with self.assertRaises(ValueError):
                read_tones(self.tone,self.bank.device)
        header = struct.pack(">4sII",b"H5ES",1,PRODUCT[self.bank.device]).ljust(56,b"\0")
        block = header + raw*64
        self.tone.write_bytes(block)
        tones = read_tones(self.tone,self.bank.device)
        self.assertEqual(len(tones),64)
        self.assertTrue(tones[-1].location.endswith("16D"))
        self.tone.write_bytes(struct.pack(">4sII",b"H5EB",1,PRODUCT[self.bank.device]).ljust(40,b"\0")+block*8)
        self.assertEqual(len(read_tones(self.tone,self.bank.device)),512)

    def test_preview_tracks_edits_undo_and_reopen(self):
        custom = self.folder/"my custom firmware.phf.offline"
        self.bank.export({SLOT:"Super O"}, custom)
        root = tk.Tk()
        self.addCleanup(root.destroy)
        root.withdraw()
        errors = []
        root.report_callback_exception = lambda *exc: errors.append(exc)
        editor = Editor(root,folders=[self.folder])
        editor.open_firmware(custom)
        editor.map_btn.invoke()
        root.update()
        win = editor.map_window
        self.assertEqual(len(win.table.get_children()),91)
        with patch("tkinter.filedialog.askopenfilename",return_value=str(self.tone)):
            win.open_btn.invoke()
        self.assertEqual(win.table.item("0","values")[2],"Super O")
        editor.put(SLOT,"Bomber Uber")
        self.assertEqual(win.table.item("0","values")[2],"Bomber Uber")
        win.preview_btn.invoke()
        self.assertEqual(win.table.item("0","values")[2],"Super O")
        win.preview_btn.invoke()
        editor.undo()
        self.assertEqual(win.table.item("0","values")[2],"Super O")
        editor.open_firmware(self.bank.source)
        self.assertEqual(win.table.item("0","values")[2],SLOT)
        editor.select("HD500X")
        self.assertFalse(win.tones)
        self.assertFalse(win.table.get_children())
        win.close()
        root.update()
        self.assertEqual(errors,[])
        self.assertEqual(self.tone.read_bytes(), preset(self.bank))

    def test_optional_local_bundle(self):
        root = Path.home() / "Documents/Line 6/Tones/POD HD Pro X Edit/Bundles"
        bundle = next(root.glob("Editor only - incomplete read*.pxb"), None)
        if not bundle:
            self.skipTest("No local example")
        original = bundle.read_bytes()
        self.assertEqual(len(read_tones(bundle,self.bank.device)),512)
        self.assertEqual(original,bundle.read_bytes())

    def test_simple_swap_and_space_suggestion(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        root.withdraw()
        editor = Editor(root)
        editor.open_firmware(self.bank.source)
        editor.slot = SLOT
        editor.refresh()
        editor.query.set("Bomber Uber")
        editor.assign_btn.invoke()
        self.assertEqual(editor.plan[SLOT], "Bomber Uber")
        self.assertIn("Replaced",editor.capacity["text"])
        editor.undo_btn.invoke()
        self.assertFalse(editor.plan)
        editor.slot = "Flip Top"
        editor.refresh()
        editor.query.set("Class A-30TB")
        self.assertEqual(editor.find_btn.winfo_manager(),"pack")
        editor.find_btn.invoke()
        self.assertFalse(editor.plan)
        self.assertNotEqual(editor.slot,"Flip Top")
        self.assertEqual(str(editor.assign_btn["state"]),"normal")
        editor.assign_btn.invoke()
        self.assertEqual(editor.plan[editor.slot],"Class A-30TB")
        editor.technical.set(True)
        editor.columns()
        self.assertIn("spare",editor.capacity["text"])
        root.update()

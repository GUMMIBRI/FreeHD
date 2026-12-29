"""Offline conversion, content grouping, and project tests. Supply local sources."""
from pathlib import Path
import tempfile
import tkinter as tk
import unittest

from bank import Bank, discover
from amp_browser import ALL, SORTS
from amp_store import Store
from vetta import Vetta, VARIANTS, decode
from firehawk_hd import Library
from tmf_names import VERSIONS
import prox


class VettaTests(unittest.TestCase):
    def test_invalid(self):
        with self.assertRaisesRegex(ValueError,"web page"):
            decode(b"<!DOCTYPE html>")
        with self.assertRaisesRegex(ValueError,"original Vetta"):
            decode(b"invalid")


class Sources(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        paths = discover()
        files = sorted((Path.home()/"Downloads"/"Vetta 2.50").glob("Vetta_*_2_50_firmware.syx"))
        if len(files)!=2 or not set(VERSIONS).issubset(paths) or "HD Pro X" not in paths:
            raise unittest.SkipTest("Supply both Vetta 2.50 SYX files and the three TMF and Pro X sources.")
        cls.paths = paths
        cls.files = files
        cls.companions = [Library(paths[v],False) for v in VERSIONS]
        cls.v = Vetta(files[0],cls.companions[0])

    def test_conversions(self):
        self.assertEqual(len(self.v.entries),79)
        for source in self.files:
            for companion in self.companions:
                v = Vetta(source,companion)
                self.assertEqual(self.v.entries,v.entries)
                for k,orig in (("VettaJ800","BritPlexiJumpLead"),("VettaDiamond","CaliDiamondPlate")):
                    self.assertNotEqual(v.entries[k].data,companion.entries[orig].data)
                    self.assertEqual(v.entries[k].route,companion.entries[orig].route)
        with self.assertRaises(ValueError):
            decode(self.files[0].read_bytes()[:-1])

    def test_disk_roundtrip(self):
        bank = Bank(None,self.paths["HD Pro X"])
        v = self.v
        bank.add_source(v)
        plan = {"Tweed B-Man Nrm":bank.reference(v,"VettaJ800"),
                "Class A-30TB":bank.reference(v,"VettaDiamond")}
        with tempfile.TemporaryDirectory() as d:
            target = Path(d)/"check.phf.offline"
            bank.export(plan,target)
            after = Bank(None,target)
            for slot,key in zip(plan,VARIANTS):
                self.assertEqual(prox.recognized(after,after.entries[slot]),key)
                self.assertEqual(after.matched_name(slot),VARIANTS[key])
            reopened = Bank(None,bank.source)
            restored = reopened.load(Path(str(target)+".json"),
                          lambda n:self.companions[1].source if n.endswith(".tmf") else v.source)
            self.assertEqual(restored,plan)
            self.assertEqual(reopened.assemble(restored)[0],target.read_bytes())

    def test_combined(self):
        from slot_editor import Editor
        with tempfile.TemporaryDirectory() as d:
            root = tk.Tk()
            self.addCleanup(root.destroy)
            root.withdraw()
            editor = Editor(root,library_dir=Path(d))
            editor.select("HD Pro X")
            editor.add_firmware([*self.files,*(lib.source for lib in self.companions)])
            root.update()
            self.assertEqual(editor.source,ALL)
            choices = list(editor.donor_rows.values())
            for key in (*VARIANTS,"MississippiCriminal"):
                self.assertEqual(sum(r.key==key for r in choices),1)
            for order in SORTS:
                editor.sort_order.set(order)
                editor.library()
                rows = list(editor.donor_rows.values())
                self.assertEqual(rows,sorted(rows,key=lambda r:r.sort_key(order)))
            editor.genre_filter.set("Metal")
            editor.query.set("Vetta Cali")
            self.assertEqual(len(editor.donor_rows),1)
            editor.slot = "Class A-30TB"
            editor.refresh()
            editor.assign()
            self.assertTrue(editor.plan[editor.slot].endswith("/VettaDiamond"))
            editor.undo()
            self.assertFalse(editor.plan)
            store = Store(d)
            items = list(store.reopen())
            self.assertFalse(store.warnings)
            self.assertEqual(sum(isinstance(getattr(i,"library",None),Vetta) for i in items),2)

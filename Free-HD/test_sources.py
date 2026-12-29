"""Offline source selection, project binding, and cross-image readback."""
from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest
from unittest.mock import patch

from bank import Bank, PRE, SOURCES, discover
from catalogs import FARM, farm_catalog, tmf_catalog
from slot_editor import Editor

SLOT = "Tweed B-Man Nrm"


class Sources(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.paths = discover()
        cls.directory = TemporaryDirectory()
        cls.addClassCleanup(cls.directory.cleanup)
        cls.folder = Path(cls.directory.name)
        cls.stock = Bank("HD500X", cls.paths["HD500X"])
        cls.custom = cls.folder / "custom.phf.offline"
        cls.stock.export({SLOT: "Bomber Uber"}, cls.custom)

    def test_multiple_donors(self):
        prior = self.folder / "earlier.phf.offline"
        Bank(None, self.paths["HD Pro X"]).export({"Bomber Uber":"Super O"}, prior)
        target = Bank("HD Pro X", prior)
        custom = Bank(None, self.custom)
        target.add_source(custom)
        target.add_source(self.stock)
        plan = {SLOT: target.reference(custom, SLOT),
                SLOT+PRE: target.reference(self.stock, "Line 6 Doom Pre")}
        self.assertTrue(target.issue(SLOT+PRE, plan[SLOT]))
        self.assertTrue(target.issue(SLOT+PRE, target.reference(self.stock, "Bomber Uber Pre")))
        output = self.folder / "combined.phf.offline"
        report = target.export(plan, output)
        self.assertEqual(len(report["extraction_files"]), 2)
        reopened = Bank("HD Pro X", output)
        self.assertEqual(reopened.label("Bomber Uber"), "Super O")
        self.assertEqual(reopened.label(SLOT), "Bomber Uber")
        self.assertEqual(reopened.label(SLOT+PRE), "Line 6 Doom Pre")
        a, b = reopened.entries[SLOT], custom.entries[SLOT]
        self.assertEqual(reopened.stream[a.start+4:a.end], custom.stream[b.start+4:b.end])
        fresh = Bank(None, prior)
        side = Path(str(output)+".json")
        self.assertIsNone(fresh.load(side, lambda filename:None))
        with self.assertRaisesRegex(ValueError, "differs"):
            fresh.load(side, lambda filename:prior)
        self.assertEqual(fresh.sources, {})
        sources = {s.source.name:s.source for s in (custom, self.stock)}
        self.assertEqual(fresh.load(side, sources.get), plan)
        self.assertEqual(fresh.assemble(plan)[0], output.read_bytes())

    def test_changed_donor(self):
        path = self.folder / "other.phf.offline"
        path.write_bytes(self.custom.read_bytes())
        donor = Bank(None, path)
        target = Bank(None, self.paths["HD Pro X"])
        target.add_source(donor)
        path.write_bytes(self.stock.image)
        with self.assertRaisesRegex(ValueError, "changed"):
            target.assemble({SLOT:target.reference(donor,SLOT)})

    def test_picker_and_restore(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        editor = Editor(root)
        editor.select("HD Pro X")
        with patch("tkinter.filedialog.askopenfilenames",
                   return_value=[str(self.stock.source),str(self.custom)]):
            editor.source_btn.invoke()
        root.update()
        self.assertEqual(len(editor.source_choices), 3)
        self.assertEqual(editor.source.source, self.custom)
        editor.donors.selection_set(SLOT)
        root.update()
        editor.assign_btn.invoke()
        self.assertEqual(editor.bank.label(editor.plan[SLOT]), "Bomber Uber")
        saved = editor.plan.copy()
        editor.restore()
        self.assertEqual(editor.plan, {})
        editor.undo()
        self.assertEqual(editor.plan, saved)
        if FARM.is_dir():
            with patch("tkinter.filedialog.askdirectory", return_value=str(FARM)) as picker:
                editor.farm_btn.invoke()
                picker.assert_not_called()
            editor.query.set("Mississippi")
            root.update()
            self.assertTrue(editor.donors.selection())
            if editor.source.library:
                self.assertEqual(str(editor.assign_btn["state"]), "normal")
                editor.assign()
                self.assertEqual(editor.bank.label(editor.plan[SLOT]),"Mississippi Criminal")
                editor.undo()
            else:
                self.assertEqual(str(editor.assign_btn["state"]), "disabled")
            self.assertEqual(editor.plan,saved)
            editor.restore()
            self.assertEqual(editor.plan, {})

    def test_catalogs(self):
        if not FARM.is_dir() or not SOURCES.keys() <= self.paths.keys():
            self.skipTest("Optional catalog files unavailable")
        self.assertTrue(any("Mississippi" in n for n in farm_catalog(FARM).names))
        for device in SOURCES:
            names = tmf_catalog(self.paths[device]).names
            self.assertEqual(len(names), 83 if device.startswith("AMPLIFi") else 112)
            self.assertTrue(any("Mississippi" in n for n in names))

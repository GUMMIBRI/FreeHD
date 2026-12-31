"""Offline regression checks. Requires stock P25 and P26 in a discovery folder."""
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest
from unittest.mock import patch

from bank import Bank, DSP, EXTRA, NAMES, PACK_FAMILY, PRE, discover
from slot_editor import Editor
from stock import MODELS, stock_file


class AmpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.paths = discover()
        cls.banks = {device: Bank(device, cls.paths[device]) for device in MODELS}

    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def test_discovery(self):
        first = self.folder / "app"
        second = self.folder / "downloads"
        first.mkdir()
        second.mkdir()
        self.assertEqual(discover((first, second)), {})
        for device in MODELS:
            target = first / stock_file(device)
            target.write_bytes(b"truncated")
            renamed = second / ("copy " + stock_file(device))
            shutil.copyfile(self.paths[device], renamed)
            self.assertEqual(discover((first, second))[device], renamed)
            shutil.copyfile(self.paths[device], target)
            self.assertEqual(discover((first, second))[device], target)
        with self.assertRaises(ValueError):
            Bank("HD500X", self.paths["HD Pro X"])

    def test_slots(self):
        for device, bank in self.banks.items():
            with self.subTest(device=device):
                self.assertEqual(len(bank.entries), 91)
                self.assertEqual(set(bank.entries), set(DSP) | set(PACK_FAMILY))
                self.assertEqual({bank.entries[k].code for k in PACK_FAMILY},set(EXTRA))
                for dst, destination in bank.entries.items():
                    for src, source in bank.entries.items():
                        fits = (dst.endswith(PRE) == src.endswith(PRE)
                                and destination.capacity >= source.size
                                and destination.record-destination.start >= source.record-source.start
                                and not destination.shared and not source.shared)
                        self.assertEqual(not bank.issue(dst, src), fits, (dst,src))
                for bad in [{}, {"Flip Top": "Class A-30TB"}, {"Flip Top": "Flip Top Pre"},
                            {"Flip Top": "Unknown"}, {"Unknown": "Flip Top"}, {"Flip Top": []}]:
                    with self.assertRaises(ValueError):
                        bank.assemble(bad)

    def test_pack_records_round_trip(self):
        plan = {"BF 'Lux Vib":"PV Panama","Mahadeva Pre":"PV Panama Pre",
                "A30 Fawn Brt":"A30 Fawn Nrm","SVT Nrm":"Mandarin 80","Big Bottom":"Insane"}
        for model, bank in self.banks.items():
            with self.subTest(model=model):
                for key,shortfall in [("A30 Fawn Brt","1,496"),("A30 Fawn Nrm","1,656"),
                                      ("A30 Fawn Brt Pre","1,096"),("A30 Fawn Nrm Pre","1,256")]:
                    src = "PV Panama Pre" if key.endswith(PRE) else "PV Panama"
                    self.assertIn(shortfall,bank.issue(key,src))
                self.assertEqual(bank.numbers["BF 'Lux Vib"],9)
                self.assertEqual(bank.entries["BF 'Lux Vib"].capacity-bank.entries["PV Panama"].size,304)
                path = self.folder / (model + " pack.phf.offline")
                result = bank.export(plan,path)
                self.assertEqual(bank.load(Path(str(path)+".json")),plan)
                self.assertEqual(len(result["changes"]),len(plan))
                reopened = Bank(model,path)
                for slot,entry in reopened.entries.items():
                    before = bank.entries[slot]
                    self.assertEqual(entry.code,before.code)
                    self.assertEqual(reopened.fingerprints[entry.code],bank.fingerprints[bank.entries[plan.get(slot,slot)].code])
                    if slot not in plan:
                        self.assertEqual(reopened.stream[entry.start:entry.end],bank.stream[before.start:before.end])

    def test_pack_source_picker(self):
        root = tk.Tk()
        self.addCleanup(root.destroy)
        root.withdraw()
        errors = []
        root.report_callback_exception = lambda *exc:errors.append(exc)
        editor = Editor(root,folders=[self.folder],library_dir=self.folder/"Library",choose_target=True)
        for model in MODELS:
            editor.open_firmware(self.paths[model])
            root.update()
            self.assertEqual(len(editor.donors.get_children()),50)
            self.assertIn("PV Panama",editor.donors.get_children())
            editor.slots.selection_set("A30 Fawn Brt")
            root.update()
            editor.query.set("Panama")
            root.update()
            self.assertEqual(editor.donors.selection(),("PV Panama",))
            self.assertIn("1,496",editor.capacity["text"])
            self.assertEqual(editor.assign_btn["state"],"disabled")
            suggested = editor.suggestion
            self.assertIsNotNone(suggested)
            editor.find_btn.invoke()
            root.update()
            self.assertEqual(editor.slots.selection(),(suggested,))
            self.assertEqual(editor.assign_btn["state"],"normal")
            editor.slots.selection_set("BF 'Lux Vib")
            root.update()
            self.assertEqual(editor.donors.selection(),("PV Panama",))
            self.assertEqual(editor.donors.item("PV Panama","values")[-1],"Fits")
            self.assertIsNone(editor.suggestion)
            self.assertEqual(editor.assign_btn["state"],"normal")
            editor.assign_btn.invoke()
            root.update()
            self.assertEqual(editor.plan,{"BF 'Lux Vib":"PV Panama"})
            custom = self.folder / (model + "-edited.phf.offline")
            editor.bank.export(editor.plan,custom)
            editor.undo()
            editor.modes[PRE].invoke()
            root.update()
            self.assertEqual(len(editor.donors.get_children()),41)
            editor.technical.set(True)
            editor.columns()
            self.assertIn("83",editor.donors.item("PV Panama","values")[0])
            editor.modes[""].invoke()
            editor.open_firmware(custom)
            root.update()
            editor.query.set("panama")
            root.update()
            self.assertEqual(editor.donors.get_children(),("PV Panama",))
            self.assertTrue(editor.source.is_stock)
            self.assertIn("33",editor.donors.item("PV Panama","values")[0])
            self.assertEqual(editor.bank.label("BF 'Lux Vib"),"PV Panama")
            editor.technical.set(False)
            editor.columns()
        self.assertFalse(errors)

    def test_export(self):
        for model, bank in self.banks.items():
            plan = {"Tweed B-Man Nrm": "Bomber Uber", "Tweed B-Man Nrm Pre": "Line 6 Doom Pre",
                    "Bomber Uber": "Super O"}
            target = self.folder / (model + ".phf.offline")
            report = bank.export(plan, target)
            side = Path(str(target)+".json")
            self.assertEqual(report, json.loads(side.read_text()))
            self.assertEqual(bank.load(side), plan)
            self.assertEqual(len(report["changes"]), 3)
            self.assertEqual(target.read_bytes(), bank.assemble(plan)[0])
            self.assertEqual(bank.source.read_bytes(), bank.image)
            other = next(b for m,b in self.banks.items() if m != model)
            with self.assertRaises(ValueError):
                other.load(side)
            with self.assertRaises(FileExistsError):
                bank.export(plan, target)
            side.unlink()
            with self.assertRaises(FileExistsError):
                bank.export(plan, target)
            self.assertFalse(side.exists())

    def test_choose_target_and_reedit_export(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        for model in MODELS:
            shutil.copyfile(self.paths[model], self.folder / stock_file(model))
        editor = Editor(root, folders=[self.folder], library_dir=self.folder/"Library", choose_target=True)
        root.update()
        self.assertIsNone(editor.bank)
        self.assertFalse((self.folder/"Library"/"Sources").exists())
        self.assertEqual(set(editor.quick_targets), set(MODELS))
        dt = self.folder / "DT Studio" / "DT CFW Builder 0.4.2.exe"
        with patch("studio_ui.APP", self.folder), patch("subprocess.Popen") as launch:
            with patch("tkinter.messagebox.showerror") as error:
                editor.dt_builder.invoke()
                error.assert_called_once()
                launch.assert_not_called()
            dt.parent.mkdir()
            dt.touch()
            editor.dt_builder.invoke()
            launch.assert_called_once_with([str(dt)], cwd=str(dt.parent))
            newest=dt.with_name("DT CFW Builder 0.4.4.exe")
            newest.touch()
            editor.dt_builder.invoke()
            launch.assert_called_with([str(newest)], cwd=str(newest.parent))
        self.assertIsNone(editor.bank)
        self.assertIs(editor.hd_builder,editor.browse_target)
        with patch("tkinter.filedialog.askopenfilename",return_value=""):
            editor.browse_target.invoke()
        self.assertIsNone(editor.bank)
        editor.quick_targets["HD Pro X"].invoke()
        root.update()
        self.assertIsNone(editor.start_page)
        self.assertIn("P26",root.title())
        original = editor.bank.source
        editor.add_firmware([self.folder / stock_file("HD500X")])
        self.assertEqual(editor.bank.source,original)
        self.assertEqual(editor.source_picker.get(),"HD models")
        self.assertEqual(editor.source_picker["values"].count("HD models"),1)
        self.assertIn("0 new models",editor.status["text"])
        self.assertIn("HD Pro X",editor.info["text"])
        for model, (product, _) in MODELS.items():
            editor.devices[model].invoke()
            root.update()
            self.assertIn(product,root.title())
            self.assertIn(stock_file(model),editor.info["text"])
            self.assertIn(str(self.folder),editor.location["text"])
            self.assertIn("Full amp",editor.selection_label["text"])
            editor.modes[PRE].invoke()
            root.update()
            self.assertIn("Preamp",editor.selection_label["text"])
            num = editor.bank.numbers[editor.slot + PRE]
            self.assertIn(f"Slot {num:02}",editor.selection_label["text"])
            editor.modes[""].invoke()
            editor.put("Tweed B-Man Nrm","Bomber Uber")
            path = self.folder / (product + " first.phf.offline")
            with patch("tkinter.filedialog.asksaveasfilename",return_value=str(path)):
                editor.build_btn.invoke()
            with patch("tkinter.filedialog.askopenfilename",return_value=str(path)):
                editor.open_btn.invoke()
            root.update()
            self.assertIn(path.name,root.title())
            self.assertIn("Custom",editor.info["text"])
            self.assertFalse(editor.plan)
            self.assertEqual(editor.bank.label("Tweed B-Man Nrm"),"Bomber Uber")
            editor.put("Tweed B-Man Nrm","Super O")
            second = self.folder / (product + " second.phf.offline")
            editor.bank.export(editor.plan,second)
            self.assertEqual(Bank(model,second).label("Tweed B-Man Nrm"),"Super O")
            self.assertEqual(Bank(model,path).label("Tweed B-Man Nrm"),"Bomber Uber")
            self.assertTrue(Bank(model,self.folder / stock_file(model)).is_stock)

    def test_editor(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        editor = Editor(root)
        root.update()
        for model in MODELS:
            editor.devices[model].invoke()
            root.update()
            self.assertFalse(editor.plan)
            editor.query.set("bomBER")
            root.update()
            self.assertEqual(editor.donors.selection(), ("Bomber Uber",))
            editor.assign_btn.invoke()
            self.assertEqual(editor.plan["Tweed B-Man Nrm"], "Bomber Uber")
            editor.modes[PRE].invoke()
            root.update()
            self.assertIn("Bomber Uber", editor.donors.get_children())
            editor.fit_btn.invoke()
            self.assertNotIn("Bomber Uber", editor.donors.get_children())
            editor.fit_btn.invoke()
            editor.query.set("doom")
            editor.assign_btn.invoke()
            self.assertEqual(editor.plan["Tweed B-Man Nrm Pre"], "Line 6 Doom Pre")
            path = self.folder / (model + ".json")
            with patch("tkinter.filedialog.asksaveasfilename", return_value=str(path)):
                editor.save()
            editor.restore()
            editor.undo()
            self.assertEqual(len(editor.plan), 2)
            editor.undo()
            editor.undo()
            self.assertFalse(editor.plan)
            with patch("tkinter.filedialog.askopenfilename", return_value=str(path)):
                editor.load()
            self.assertEqual(len(editor.plan), 2)
            image = self.folder / (model + ".phf.offline")
            with patch("tkinter.filedialog.asksaveasfilename", return_value=str(image)):
                editor.build_btn.invoke()
            self.assertTrue(image.exists())
            root.update()

    def test_drag(self):
        root = tk.Tk()
        root.attributes("-alpha", 0)
        self.addCleanup(root.destroy)
        editor = Editor(root)
        root.update()
        donors, slots = editor.donors, editor.slots
        sx, sy, _, _ = donors.bbox("Super O")
        dx, dy, _, _ = slots.bbox("Tweed B-Man Nrm")
        x = slots.winfo_rootx() + dx + 20 - donors.winfo_rootx()
        y = slots.winfo_rooty() + dy + 12 - donors.winfo_rooty()
        donors.event_generate("<ButtonPress-1>", x=sx+10, y=sy+10)
        root.update()
        donors.event_generate("<B1-Motion>", x=x, y=y)
        donors.event_generate("<ButtonRelease-1>", x=x, y=y)
        root.update()
        self.assertEqual(editor.plan, {"Tweed B-Man Nrm": "Super O"})

    def test_missing_files(self):
        root = tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        editor = Editor(root, folders=[self.folder])
        root.update()
        self.assertIsNone(editor.bank)
        self.assertEqual(editor.build_btn["state"], "disabled")
        self.assertFalse(editor.donors.get_children())


if __name__ == "__main__":
    unittest.main(verbosity=2)

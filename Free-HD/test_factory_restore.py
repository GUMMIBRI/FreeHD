"""Native Pro X restores, including a duplicated converted amp."""
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
import tkinter as tk
from bank import Bank, discover
from firehawk_hd import Library
import prox
from slot_editor import Editor


class FactoryTests(unittest.TestCase):
    def test_shared_chain_and_picker(self):
        paths = discover()
        if not {"HD Pro X","HD500X","AMPLIFi TT 2.61"} <= paths.keys():
            self.skipTest("Supply local 2.62 POD images and AMPLIFi TT 2.61.")
        stock = Bank(None,paths["HD Pro X"])
        one,slot = "BF Double Nrm","Line 6 Elektrik"
        tt = Library(paths["AMPLIFi TT 2.61"],False)
        stock.add_source(tt)
        with TemporaryDirectory() as d:
            d = Path(d)
            single,shared,dest = (d/n for n in ("first.phf","second.phf","fixed.phf"))
            # A full-length conversion needs a matching spare for the alias.
            self.assertIn("168 more bytes",stock.issue(slot,stock.reference(tt,"CaliCrunch")))
            stock.export({slot:stock.reference(tt,"Line6SpinalPuppet"),"ANGEL F-Ball":"Small Tweed"},single)
            Bank(None,single).export({one:slot},shared)
            root=tk.Tk()
            root.withdraw()
            try:
                e = Editor(root,library_dir=d/"Library",choose_target=True)
                e.add_firmware([paths["HD Pro X"],paths["HD500X"],single])
                e.open_firmware(shared)
                root.update()
                labels = list(e.source_picker["values"])
                self.assertEqual(labels,["All models","HD models","Firehawk / AMPLIFi","Vetta / HD147","POD Farm"])
                self.assertFalse(any(".phf" in t for t in labels))
                e.source_picker.current(0)
                e.pick_source()
                e.slots.selection_set(slot)
                root.update()
                e.query.set("Elektrik")
                self.assertEqual([r.name for r in e.donor_rows.values()],[slot])
                self.assertEqual(e.revert_btn.cget("text"),"Restore stock")
                e.revert_btn.invoke()
                self.assertEqual(e.plan,{slot:e.bank.reference(stock,slot)})
                e.revert_btn.invoke()
                self.assertFalse(e.plan)
                e.undo()
                report=e.bank.export(e.plan,dest)
                self.assertEqual(report["changes"][0]["preserved_slots"],[1])
                result=Bank(None,dest)
                self.assertEqual(prox.recognized(result,result.entries[one]),"Line6SpinalPuppet")
                self.assertEqual(result.matched_name(slot),slot)
                for k,before in e.bank.entries.items():
                    after=result.entries[k]
                    if k==one:
                        self.assertNotEqual(prox.tag(result.stream,after),prox.tag(e.bank.stream,before))
                        self.assertEqual(result.stream[after.record+16:after.end],
                                         e.bank.stream[before.record+16:before.end])
                        continue
                    source=stock if k==slot else e.bank
                    original=source.entries[k]
                    self.assertEqual(result.stream[after.start:after.end],
                                     source.stream[original.start:original.end])
                with self.assertRaisesRegex(ValueError,"linked slots"):
                    e.bank.validate({**e.plan,one:"Small Tweed"})
                # The owner may have already changed the home slot to a different native amp.
                redirected = d/"redirected.phf"
                e.bank.export({slot:"Small Tweed"},redirected)
                changed = Bank(None,redirected)
                changed.add_source(stock)
                changed.export(e.plan,d/"second-restore.phf")
                restored = Bank(None,d/"second-restore.phf")
                self.assertEqual(restored.matched_name(slot),slot)
                self.assertEqual(prox.recognized(restored,restored.entries[one]),"Line6SpinalPuppet")
                project=e.bank.load(Path(str(dest)+".json"))
                self.assertEqual(e.bank.assemble(project)[0],dest.read_bytes())
            finally:
                root.destroy()

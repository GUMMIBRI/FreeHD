import json
import unittest
import tkinter as tk
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from bank import Bank,discover
from sections import read_blocks,verify_name
from slot_editor import Editor
from firehawk_hd import Library

class SectionTests(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base=Path(temp.name)
        self.bank=Bank(None,discover()["HD Pro X"])
        self.keys={b.name:b.key for b in self.bank.blocks.values()}
        self.target=self.base/"mixed.phf.offline"

    def test_combined(self):
        b=self.bank
        other=Bank(None,discover()["HD500X"])
        self.assertEqual((len(b.blocks),len(other.blocks)),(137,137))
        b.add_source(other)
        lib=Library(discover()["Firehawk 1500 1.30"])
        b.add_source(lib)
        d=self.keys
        plan={d["412 Blackback 30"]:b.reference(other,d["412 Uber"]),d["Room"]:d["Plate"],
              "BF 'Lux Vib":b.reference(lib,"MississippiCriminal")}
        report=b.export(plan,self.target)
        self.assertEqual(len(report["panel_names"]),228)
        result=Bank(None,self.target)
        self.assertEqual(result.entries["BF 'Lux Vib Pre"].name,"BF 'Lux Vib Pre")
        verify_name(result.stream,result.entries["BF 'Lux Vib"],"Mississippi Criminal")
        self.assertEqual(result.blocks[d["Room"]].name,"Plate")
        self.assertEqual(result.blocks[d["412 Blackback 30"]].name,"412 Uber")
        self.assertEqual(b.load(Path(str(self.target)+".json")),plan)
        self.assertEqual(result.assemble({d["Plate"]:d["Hall"]})[1]["panel_names"][f'{result.blocks[d["Room"]].code:08X}'],"Plate")

    def test_bounds(self):
        d=self.keys
        for a,b in [("Plate","Tube Drive"),("Noise Gate","Hard Gate"),("412 Uber","410 Tweed"),
                    ("FX Loop","Tube Drive"),("Early Reflections","EQ"),("Room","Bomber Uber")]:
            with self.assertRaises(ValueError):
                self.bank.assemble({d[a]:d.get(b,b)})
        raw=bytearray(self.bank.stream)
        p=self.bank.blocks[d["Room"]].record
        raw[p+4:p+8]=b"\xff"*4
        with self.assertRaises(ValueError):
            read_blocks(raw)

    def test_panel_only(self):
        b=self.bank
        name="Tweed B-Man Nrm"
        d=b.targets[name]
        raw=bytearray(b.stream)
        src=b.targets["Bomber Uber"]
        raw[d.record:d.end]=raw[src.record:src.end].ljust(d.end-d.record,b"\0")
        stale=self.base/"stale.phf"
        stale.write_bytes(b.container.replace(raw))
        root=tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        e=Editor(root)
        e.open_firmware(stale)
        p=e.show_panel()
        self.assertIn(name,p.repairs)
        p.fix.invoke()
        p.win.destroy()
        e.bank.export(e.plan,self.target)
        reread=Bank(None,self.target)
        self.assertEqual(reread.targets[name].name,"Bomber Uber")
        raw[d.start+48:d.start+80]=reread.stream[d.start+48:d.start+80]
        from pro_integrity import directory, inspect, sums
        import struct
        header,start,stop=directory(raw)[13]
        self.assertTrue(start <= d.start+48 < d.start+80 <= stop)
        struct.pack_into(">II",raw,header+20,*sums(raw,start,stop))
        self.assertEqual(inspect(reread.stream)["status"],"passed")
        self.assertTrue(reread.stream==raw,"Panel repair changed unrelated bytes")
        e.undo()
        self.assertFalse(e.plan)

    def test_editor(self):
        root=tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        errors=[]
        root.report_callback_exception=lambda *args:errors.append(args)
        e=Editor(root,folders=[self.base],library_dir=self.base/"Library",choose_target=True)
        e.open_firmware(self.bank.source)
        root.update()
        d=self.keys
        for a,b in [("Plate","Room"),("412 Tread V-30","412 XXL V-30")]:
            view=e.show_blocks(d[a])
            root.update()
            view.options.selection_set(d[b])
            root.update()
            view.replace.invoke()
            root.update()
            self.assertEqual(e.plan[d[a]],d[b])
            view.win.destroy()
        with patch("tkinter.filedialog.asksaveasfilename",return_value=str(self.target)):
            e.build_btn.invoke()
        self.assertTrue(self.target.exists())
        e.load(Path(str(self.target)+".json"))
        self.assertEqual(len(e.plan),2)
        self.assertFalse(errors)

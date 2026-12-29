"""Local import and editor tests. No USB, firmware upload or online service."""
from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest

from bank import Bank,discover
from model_archive import Archive,sha
from model_shelf import Shelf,group_rows,inventory,table_bytes
from slot_editor import Editor
from amp_store import Store


class LibraryTests(unittest.TestCase):
    def setUp(self):
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)
        self.files=discover()
        if not {"HD Pro X","Firehawk FX 1.30"}<=self.files.keys():
            self.skipTest("Supply Pro X and Firehawk files in Downloads.")

    def test_grouping_and_records(self):
        a=Archive(self.path)
        rows=[("Cab","Studio","57",b"a"),("Cab","Studio","421",b"b")]
        for _ in range(2):
            a.add("Source","sample",sha(b"sample"),rows)
        self.assertEqual(len(list(a.read())),1)
        self.assertEqual(len(list(a.root.rglob("*.bin"))),2)
        entries=list(inventory([],a))
        self.assertEqual(len(group_rows(entries)),1)
        self.assertFalse(any(x.donor for x in entries))
        self.assertIn(b"421",table_bytes(entries,{}))

    def test_import_save_and_reopen(self):
        root=tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        errors=[]
        root.report_callback_exception=lambda *args:errors.append(args)
        e=Editor(root,library_dir=self.path,choose_target=True)
        e.open_firmware(self.files["HD Pro X"])
        e.add_firmware([self.files["Firehawk FX 1.30"]])
        shelf=Shelf(e)
        root.update()
        original_count=len(shelf.rows)
        shelf.hide_toggle.invoke()
        self.assertTrue(shelf.hide_unsupported.get())
        self.assertTrue(shelf.rows)
        self.assertTrue(all(x.donor is not None for x in shelf.filtered))
        self.assertTrue(any(x.status=="Conversion" for x in shelf.filtered))
        shelf.hide_toggle.invoke()
        self.assertEqual(len(shelf.rows),original_count)
        shelf.status.set("Fits target")
        shelf.refresh()
        self.assertTrue(shelf.rows)
        self.assertTrue(all(shelf.fits_target(v[0]) for v in shelf.rows))
        shelf.status.set("All formats")
        shelf.refresh()
        for kind,name in (("Amp","Mississippi Criminal"),("Effect","Screamer"),("Cab","Greenback")):
            shelf.choose(kind)
            shelf.query.set(name)
            root.update()
            self.assertTrue(shelf.options)
            if kind=="Amp":
                j=next(i for i,(_,_,desc) in enumerate(shelf.options) if desc.startswith("19 "))
                shelf.result.set("Liked")
                shelf.listen()
            else:
                j=0
            shelf.slots.current(j)
            shelf.assign()
            root.update()
        self.assertEqual(len(e.plan),3)
        self.assertEqual(e.bank.assemble(e.plan)[1]["internal_checks"]["status"],"passed")
        shelf.win.destroy()
        again=Shelf(e)
        again.choose("Amp")
        again.query.set("Mississippi Criminal")
        root.update()
        self.assertEqual(again.result.get(),"Liked")
        again.choose("Cab")
        again.query.set("Gibtone")
        root.update()
        self.assertFalse(again.options)
        self.assertEqual(again.item.status,"Archived")
        reopened=Store(self.path)
        self.assertGreaterEqual(len(list(reopened.reopen())),2)
        self.assertFalse(reopened.warnings)
        self.assertFalse(errors)


class WorkshopTests(unittest.TestCase):
    def test_cross_platform_copies(self):
        from model_shelf import Item,copies,devices,size_label,size_range
        def effect(src,data):
            return Item("Effect","Drive",src,"",len(data),"Archived",sha(data))
        items=[effect("M9",b"abc"),effect("M13",b"abc"),effect("M9",b"abd"),
               Item("Effect","Drive","PODxt","",0,"Reference","")]
        groups=copies(items)
        self.assertEqual(len(groups),2)
        self.assertEqual(sorted(devices(g) for g in groups),["M13, M9","M9"])
        self.assertEqual(size_label(size_range(items)),"3 B")
        self.assertEqual(size_label(size_range(items+[effect("M9",b"x"*1100)])),"3–1,100 B")
        self.assertEqual(copies(items[-1:]),[])
        cab=Item("Cab","Drive","M9","",3,"Archived",sha(b"abc"))
        self.assertEqual(len(copies(items+[cab])),3)

    def test_sort_select_and_filter(self):
        with TemporaryDirectory() as folder:
            path=Path(folder)
            a=Archive(path)
            a.add("GearBox","test",sha(b"sample"),[
                ("Amp","Large","Pack • 0003000C",b"x"*1200),
                ("Amp","Small","Pack • 0003000C",b"ab"),
                ("Amp","Small","Pack • 0003000D",b"abc")])
            root=tk.Tk()
            root.withdraw()
            self.addCleanup(root.destroy)
            shelf=Shelf(Editor(root,folders=[path],library_dir=path,choose_target=True))
            root.update()
            t=shelf.table
            for expected in (["Small","Large"],["Large","Small"],["Small","Large"]):
                root.tk.call(t.heading("Size","command"))
                self.assertEqual([t.set(j,"Name") for j in t.get_children()],expected)
            t.selection_set(t.get_children()[0])
            root.update()
            self.assertEqual(shelf.item.name,"Small")
            dialog=shelf.compare()
            root.update()
            grid=shelf.detail_table
            root.tk.call(grid.heading("Size","command"))
            self.assertEqual([grid.set(j,"Size") for j in grid.get_children()],["2 B","3 B"])
            self.assertNotIn("0003000",str(grid.item("0","values")))
            grid.selection_set(grid.get_children()[-1])
            next(b for frame in dialog.winfo_children() for b in frame.winfo_children()
                 if isinstance(b,tk.Button) and b.cget("text")=="Select copy").invoke()
            shelf.query.set("Small")
            root.update()
            self.assertEqual(shelf.item.token,sha(b"abc"))
            shelf.result.set("Liked")
            shelf.listen()
            self.assertEqual(shelf.marks,{shelf.item.mark:"Liked"})

    def test_catalog_rows_survive_sort_and_source_filters(self):
        from model_shelf import Item,availability
        with TemporaryDirectory() as folder:
            path=Path(folder)
            a=Archive(path)
            a.add("Catalog","names",sha(b"names"),[("Amp","Solo","",b""),("Amp","Shared","",b"")])
            a.add("Archive","data",sha(b"data"),[("Amp","Shared","",b"xyz")])
            root=tk.Tk()
            root.withdraw()
            self.addCleanup(root.destroy)
            shelf=Shelf(Editor(root,folders=[path],library_dir=path,choose_target=True))
            root.update()
            t=shelf.table
            for col in ("Name","Name","Size","Availability"):
                root.tk.call(t.heading(col,"command"))
                for j in t.get_children():
                    gray="unavailable" in t.item(j,"tags")
                    self.assertEqual(gray,t.set(j,"Name")=="Solo")
            shelf.status.set("Catalog only")
            shelf.refresh()
            self.assertEqual(len(shelf.rows),2)
            self.assertTrue(all("unavailable" in t.item(j,"tags") for j in t.get_children()))
            for control in (shelf.result,shelf.slots,shelf.use):
                self.assertEqual(str(control["state"]),"disabled")
            self.assertEqual(str(shelf.details["state"]),"normal")
            shelf.listen()
            self.assertFalse(shelf.marks)
            shelf.hide_toggle.invoke()
            self.assertFalse(shelf.rows)
            self.assertEqual(shelf.status.get(),"All formats")
            shelf.status.set("Catalog only")
            shelf.format_changed()
            self.assertFalse(shelf.hide_unsupported.get())
            self.assertEqual(len(shelf.rows),2)
            self.assertEqual(availability(Item("Effect","EQ","HD","",40,"Reference","abc")),"Read only")
            self.assertEqual(availability(Item("Amp","Converted","FX","",40,"Conversion","def")),"Experimental")

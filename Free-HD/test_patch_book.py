"""Run with local stock P25/P26 files. Optional Chaos and exported bundle fixtures."""
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
import tkinter as tk
import struct

from hd_patches import Editor
from patch_book import Book, Profile, word
from firmware import PRODUCT
from test_map import preset
from bank import Bank
from model_map import read_tones
from stock import stock_file


class Tests(unittest.TestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.dir = Path(td.name)

    def check_copy(self,p,path):
        book = Book(p,path)
        original = path.read_bytes()
        dest = self.dir/("output"+book.extension)
        i = next(i for i in reversed(range(len(book.items))) if 'Drive' in book.controls(i,0))
        previous = book.tone(i)
        code = next(r.code for r in p.rows if r.code!=previous.a and r.number<=30)
        pos = book.offsets[i]
        field = book.controls(i,0)['Drive'][0]
        book.apply(i,"Testing",(code,previous.b),({"Drive":.625},{}))
        book.save(dest)
        expected = bytearray(original)
        expected[pos:pos+32] = b'Testing'.ljust(16)+bytes(16)
        struct.pack_into(">I",expected,pos+40,code)
        struct.pack_into(">f",expected,pos+field,.625)
        self.assertEqual(dest.read_bytes(),expected)
        self.assertEqual(path.read_bytes(),original)
        self.assertEqual(read_tones(dest,p.device)[i].a,code)
        with self.assertRaises(FileExistsError):
            book.save(path)
        self.assertEqual(book.undo(),i)
        self.assertFalse(book.changes)
        with self.assertRaises(ValueError):
            book.apply(i,'Test',(code,previous.b),({"Drive":1.2},{}))
        self.assertFalse(book.changes)

    def test_both_devices(self):
        for device in PRODUCT:
            path = Path.home()/'Downloads'/stock_file(device)
            p = Profile(path)
            self.assertEqual((len(p.rows),len(p.others),len(p.factory)),(91,137,704))
            self.assertEqual(Book(p).tone(0).name,"Son Of Plexi")
            self.assertTrue(all(p.block(word(data,j*256+40))[:3]!='ID ' for _,_,data in p.factory for j in range(2,12)))
            single = preset(Bank(device,path))
            single[95] = 1
            struct.pack_into(">If",single,96,0x3f100003,.5)
            header = struct.pack(">4sII",b"H5ES",1,PRODUCT[device]).ljust(56,b"\0")
            bank = header+single*64
            bundle = struct.pack(">4sII",b"H5EB",1,PRODUCT[device]).ljust(40,b"\0")+bank*8
            for raw,kind in zip([single,bank,bundle],"esb"):
                f = self.dir/("source"+(".px" if device=="HD Pro X" else ".5x")+kind)
                f.write_bytes(raw)
                self.check_copy(p,f)
            f.write_bytes(bundle[:-1])
            with self.assertRaises(ValueError):
                Book(p,f)

    def test_local(self):
        pro = Path("C:/FREEHD/P26-Probably break the HD.phf")
        files = list((Path.home()/"Documents/Line 6/Tones/POD HD Pro X Edit/Bundles").glob("Editor only - incomplete read*.pxb"))
        other = list((Path.home()/"Desktop").glob("POD HD500X Bundle*.5xb"))
        if not pro.exists() or not files or not other:
            self.skipTest("Optional local fixtures absent")
        p = Profile(pro)
        self.assertEqual(sum(r.name!=r.slot for r in p.rows),21)
        self.assertEqual(p.amp(0x70004),"09   Mississippi Criminal")
        self.assertEqual([r.number for r in p.rows if r.name=="PV Panama"],[7,33])
        self.check_copy(p,files[0])
        self.check_copy(Profile(Path.home()/'Downloads'/stock_file('HD500X')),other[0])
        with self.assertRaises(ValueError):
            Book(p,other[0])
        root = tk.Tk()
        self.addCleanup(root.destroy)
        root.attributes("-alpha",0)
        errors = []
        root.report_callback_exception = lambda *e: errors.append(e)
        editor = Editor(root)
        editor.open_profile(pro)
        root.update()
        self.assertEqual(len(editor.table.get_children()),91)
        self.assertEqual(editor.table.item("8","values")[1],"Mississippi Criminal")
        editor.open_patch(files[0])
        root.update()
        self.assertEqual(len(editor.table.get_children()),512)
        editor.combos[0].current(8)
        editor.pick(0)
        editor.vars[0]["Drive"][0].set("62.5")
        editor.table.selection_set('1')
        root.update()
        self.assertEqual(editor.index,1)
        self.assertEqual(editor.book.tone(0).a,0x70004)
        editor.undo()
        root.update()
        self.assertFalse(editor.book.changes)
        editor.name.set("Test")
        editor.combos[0].current(8)
        editor.pick(0)
        dest = self.dir/"GUI.pxb"
        with patch("tkinter.filedialog.asksaveasfilename",return_value=str(dest)):
            editor.save()
        root.update()
        self.assertEqual(editor.book.path,dest)
        self.assertEqual(editor.table.item("0","values")[2],"09   Mississippi Criminal")
        self.assertEqual(errors,[])


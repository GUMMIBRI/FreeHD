from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import tkinter as tk

import nam_catalog as catalog
import nam_library as lib
from nam_record import build
from slot_editor import Editor
from family_hub import Hub


class SharedLibrary(TestCase):
    def setUp(self):
        self.f=next(catalog.FAVORITES.rglob("*5150-G-7.nam"),None)
        if not self.f:self.skipTest("No local compact capture")
        folder=TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder=Path(folder.name)
        for obj,name,path in [(lib,"ROOT",self.folder/"saved"),(catalog,"FAVORITES",self.folder/"empty")]:
            manager=patch.object(obj,name,path)
            manager.start()
            self.addCleanup(manager.stop)

    def test_keep_existing(self):
        original=lib.save(self.f,"My name",(5,5,5,3.5,5,4),-2,1)
        before=lib.entries()
        saved,errors=catalog.add([self.f,self.f])
        self.assertFalse(errors)
        self.assertEqual(saved,{original:False})
        self.assertEqual(lib.entries(),before)
        self.assertEqual(lib.read(original)[0],before[original])

    def test_verify_export(self):
        p=self.folder/"seven.fhmodel"
        p.write_bytes(build(self.f,(5,5,5,7,5,5)))
        self.assertTrue(catalog.add([p])[1])
        results,errors=catalog.add([p,self.f])
        self.assertFalse(errors)
        self.assertEqual(sum(results.values()),2)
        self.assertEqual({d["reference"]["Gain"] for d in lib.entries().values()},{5,7})
        self.assertFalse(any(catalog.add([p])[0].values()))
        raw=bytearray(p.read_bytes())
        raw[600]^=1
        p.write_bytes(raw)
        self.assertTrue(catalog.add([p])[1])
        self.assertEqual(len(lib.entries()),2)

    def test_picker_reopen(self):
        root=tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        errors=[]
        root.report_callback_exception=lambda *x:errors.append(x)
        editor=Editor(root,choose_target=True)
        class Host:
            extra_records=Hub.extra_records
            apps={}
            e=editor
        editor.hub=Host()
        shelf=editor.show_library()
        shelf.query.set("missing")
        with patch("tkinter.filedialog.askopenfilenames",return_value=[str(self.f)]):
            shelf.add()
        root.update()
        self.assertEqual(shelf.kind,"NAM")
        self.assertEqual(shelf.item.status,"NAM")
        self.assertEqual(shelf.options,[])
        key=shelf.item.key
        shelf.win.destroy()
        shelf=editor.show_library()
        shelf.hide_unsupported.set(True)
        shelf.tabs["NAM"].invoke()
        root.update()
        self.assertEqual(shelf.item.key,key)
        self.assertEqual(shelf.use["text"],"Edit NAM")
        self.assertFalse(errors,errors)
        shelf.win.destroy()

from pathlib import Path
import tempfile,unittest,zipfile
from unittest.mock import patch
import tkinter as tk
import gear_art
from setup_sources import members,model_packages
from catalogs import ROOT,FARM,farm_catalog

class Sources(unittest.TestCase):
    def test_zip_filter(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"data.zip"
            with zipfile.ZipFile(path,'w') as z:
                z.writestr("res/one.astwx",b"dummy")
                z.writestr("res/app.imb",b"dummy")
                z.writestr("../wrong.ast",b"dummy")
                z.writestr("bin/installer.exe",b"ignored")
                z.writestr("files/one.dll",b"ignored")
            self.assertEqual(list(members(path)),[("one.astwx",b"dummy")])
            self.assertEqual(list(members(path,True)),[("app.imb",b"dummy")])
            with self.assertRaises(ValueError):model_packages(path,Path(tmp))
            self.assertEqual(list(Path(tmp).iterdir()),[path])

    def test_real_editor_sources(self):
        dirs=[f for f in gear_art.installed() if f.exists()]
        installers=list((Path.home()/'Downloads').glob('POD HD*Edit v2.27 Installer.exe'))
        if not dirs or not installers:self.skipTest('Optional private installers and HD Edit required')
        source=gear_art.Bundle(dirs[0])
        app=dirs[0].parent.parent
        for p in [dirs[0].parent,app,app/(app.name+'.exe'),*installers]:
            self.assertEqual(gear_art.Bundle(p).raw,source.raw)

    def test_legacy_library(self):
        from studio import Studio
        from slot_editor import Editor
        from amp_store import Store
        sources=(ROOT/"L6TWXG/data/resdl/HiGainPack.ast",FARM/"HiGainPack.astwx")
        if not all(p.is_file() for p in sources):self.skipTest('Optional legacy resources required')
        root=tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp)
            lib=base/'Library'
            editor=Editor(root,library_dir=lib,choose_target=True)
            studio=Studio(root,editor)
            root.update()
            for f,label in zip(sources,('GearBox','POD Farm')):
                path=base/(label+'.zip')
                with zipfile.ZipFile(path,'w') as z:z.write(f,'data/res/'+f.name)
                with patch.object(editor,"inspect") as error:
                    editor.add_firmware([path])
                    error.assert_not_called()
                if label=="GearBox":
                    faces=gear_art.gearbox_pics(path)
                    self.assertIn('apcriminal.png',faces)
                path.unlink()
            self.assertTrue(any("2002 Mississippi Criminal" in getattr(c,"names",()) for c in Store(lib).reopen()))
            for suffix in ('*.imb','*.astwx','*.ast','*.png','*.exe','*.zip'):
                self.assertFalse(list(lib.rglob(suffix)))
            self.assertTrue(any('GearBox' in f.read_text('utf-8') for f in lib.rglob('*.json')))
            self.assertTrue(any('POD Farm' in f.read_text('utf-8') for f in lib.rglob('*.json')))

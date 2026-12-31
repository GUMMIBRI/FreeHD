"""Offline artwork tests. Local HD Edit resources are never checked in."""
from pathlib import Path
import tempfile
import tkinter as tk
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import gear_art as art
from gear import speaker_count

class ArtworkTests(unittest.TestCase):
    def test_lookup(self):
        self.assertEqual(art.AUTO[art.key('amp','PV Panama Pre')],139)
        self.assertEqual(art.AUTO[art.key('amp','Line 6 Insane')],133)
        self.assertNotIn(art.key('amp','Mississippi Criminal'),art.AUTO)
        for k,v in art.AUTO.items():
            self.assertIn(v,art.PAGES[k.split(':')[0]])
        self.assertEqual([speaker_count(t) for t in ('6x9 Super O','112 BF','2x12 Jazz','212 BB','412','4x10','810 SV Beast')],[1,1,2,2,4,4,8])

    def test_missing_and_unsupported(self):
        root=tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        live=SimpleNamespace(root=root,status=tk.Label(root),grid=SimpleNamespace(draw=lambda:None))
        with tempfile.TemporaryDirectory() as d,patch.object(art,"installed",return_value=[]):
            panel=art.Artwork(live,root,Path(d))
            with patch.object(panel,'source') as popup:
                self.assertFalse(panel.choose(True))
                popup.assert_called_once()
            bad=Path(d)/"App.imb"
            bad.write_bytes(b'no pictures')
            with patch.object(art.filedialog,'askopenfilename',return_value=str(bad)):
                self.assertFalse(panel.browse())
            self.assertFalse(panel.enabled)
            self.assertFalse(panel.prefs.exists())
            panel.prefs.write_text('[]')
            self.assertFalse(art.Artwork(live,root,Path(d)).enabled)

    def test_real_art_and_editor(self):
        from slot_editor import Editor
        from studio import Studio
        file=next((f for f in art.installed() if f.is_file()),None)
        fw=Path(__file__).resolve().parents[2]/'free-hd-preview10/Pair Lab v6/P26-Pair-Lab-v6.phf'
        if not file or not fw.exists():self.skipTest("local HD Edit and a private image required")
        root=tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        errors=[]
        root.report_callback_exception=lambda *args:errors.append(args)
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            live=Studio(root,Editor(root,library_dir=folder),fw).live
            live.choose(500,True)
            r=live.rig
            orig=r.data
            panel=live.art
            self.assertFalse(panel.enabled)
            panel.buttons[1].invoke()
            self.assertTrue(panel.enabled)
            self.assertEqual(panel.number('amp',r.name(0)),110)
            faces=art.gearbox_pics(None)
            if 'apcriminal.png' in faces:
                live.grid.art_photos=[]
                self.assertTrue(panel.draw(live.grid,'amp','2002 Mississippi Criminal Pre',70,30,122,60))
                self.assertTrue(live.grid.art_photos)
            for ids in art.PAGES.values():
                for num in ids:
                    photo=panel.bundle.photo(root,num,98,70)
                    self.assertTrue(0<photo.width()<=98 and 0<photo.height()<=70)
            for width in (744,920,1450):
                with patch.object(live.grid,"winfo_width",return_value=width):
                    live.grid.draw()
                    boxes=live.grid.boxes.copy()
                    self.assertTrue(live.grid.art_photos)
                    panel.buttons[0].invoke()
                    self.assertFalse(live.grid.art_photos)
                    self.assertEqual(live.grid.boxes,boxes)
                    panel.choose(True)
            panel.gallery()
            root.update()
            self.assertTrue(panel.window.winfo_exists())
            grid=panel.window.winfo_children()[2]
            grid.winfo_children()[0].winfo_children()[0].invoke()
            self.assertTrue(panel.picks)
            new=art.Artwork(live,tk.Frame(root),folder)
            self.assertEqual(panel.picks,new.picks)
            self.assertTrue(new.enabled)
            self.assertLess(panel.prefs.stat().st_size,1024)
            self.assertEqual(orig,r.data)
            self.assertFalse(r.history)
            self.assertFalse(errors,errors)
            self.assertFalse(list(folder.rglob("*.png")))
            self.assertFalse(list(folder.rglob("*.imb")))

if __name__=='__main__':unittest.main()

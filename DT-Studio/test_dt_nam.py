"""Local library tests. MIDI enumeration and startup detection stay disabled."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import studio as ui
import dt_nam as lab
import nam_level


class ToneLibrary(unittest.TestCase):
    def test_level_limits(self):
        self.assertEqual(nam_level.recommend(.001,.005)[0],12)
        self.assertLess(nam_level.recommend(.001,.03)[0],0)
        for rms,peak in ((0,0),(float("nan"),.1),(.01,1)):
            with self.assertRaises(ValueError):
                nam_level.recommend(rms,peak)

    def test_output_versions(self):
        source=next(lab.FAVORITES.rglob(lab.DEFAULT),None)
        if not source:self.skipTest("Local NAM fixture unavailable")
        lib=lab.library
        k=lib.save(source,lab.RED,lab.POINTS,0)
        row,path=lib.read(k)
        self.assertNotIn("output_trim_db",row)
        self.assertEqual(lib.save(path,lab.RED,lab.POINTS,0,0),k)
        db,why,rms,peak=nam_level.measure(path,lab.POINTS,0)
        self.assertLessEqual(peak+db,-33)
        if why=="Matched":self.assertLessEqual(abs(rms+db-nam_level.TARGET),.251)
        v=lib.save(path,lab.RED,lab.POINTS,0,-6)
        self.assertNotEqual(k,v)
        new,_=lib.read(v)
        self.assertEqual(new["model"],row["model"])
        self.assertEqual(new["reference"],row["reference"])
        self.assertEqual(new["output_trim_db"],-6)
        self.assertEqual(lib.read(k)[0],row)
        self.assertIn("-6 dB",lib.display(new,lib.entries()))
        for bad in [-25,13,float("nan")]:
            with self.assertRaises(ValueError):lib.save(path,lab.RED,lab.POINTS,0,bad)
        new["output_trim_db"]=6
        (lib.ROOT/(v+".json")).write_text(json.dumps(new))
        with self.assertRaises(ValueError):lib.read(v)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = patch.object(lab.library, "ROOT", Path(folder.name) / "NAM")
        root.start()
        self.addCleanup(root.stop)

    def test_local_model(self):
        source = next(lab.FAVORITES.rglob(lab.DEFAULT), None)
        if not source:
            self.skipTest("Local NAM fixture unavailable")
        store = lab.library
        moved = store.ROOT.parent / "moved.nam"
        moved.write_bytes(source.read_bytes())
        key = store.save(moved, lab.RED, lab.POINTS, 0)
        moved.unlink()
        row, path = store.read(key)
        self.assertEqual(path.read_bytes(), source.read_bytes())
        self.assertEqual(row["cab"], "Includes cab")
        self.assertEqual(row["family"], "NAM A2 Lite")
        self.assertEqual(store.save(path, lab.RED, lab.POINTS, 0.0), key)
        alt = store.save(path, "Drive 7", (5,5,5,7,5,5), -6.5)
        self.assertNotEqual(alt, key)
        self.assertEqual(store.read(alt)[0]["input_trim_db"], -6.5)
        self.assertEqual(store.read(alt)[0]["reference"]["Gain"], 7)
        self.assertEqual(len(store.entries()), 2)
        self.assertEqual(len(list(store.ROOT.rglob("*.nam"))), 1)
        (store.ROOT / "broken.json").write_bytes(b"{")
        self.assertEqual(len(store.entries()), 2)
        path.write_bytes(b"{}")
        with self.assertRaises(ValueError):
            store.read(key)

    def test_unsupported(self):
        source = lab.library.ROOT.parent / "unsupported.nam"
        source.write_text('{"sample_rate":48000,"architecture":"LSTM","weights":[1]}')
        with self.assertRaises(ValueError):
            lab.library.save(source, "invalid", lab.POINTS, 0)
        self.assertFalse(lab.library.entries())

    def test_window_close(self):
        with (tempfile.TemporaryDirectory() as d, patch.object(ui.profiles,"ROOT",Path(d)),
              patch.object(ui.m,"ports",return_value=([],[])), patch.object(lab,"FAVORITES",Path(d))):
            root=ui.Tk()
            root.withdraw()
            app=ui.Studio(root,"builder")
            top=lab.show_lab(app)
            self.assertIsNone(root.grab_current())
            self.assertIs(lab.show_lab(app),top)
            escape=top.bind("<Escape>").split("[")[1].split(" ")[0]
            top.tk.call(escape)
            self.assertFalse(top.winfo_exists())
            top=lab.show_lab(app)
            top.tk.call(top.protocol("WM_DELETE_WINDOW"))
            self.assertFalse(top.winfo_exists())
            top=lab.show_lab(app)
            self.assertIsNone(root.grab_current())
            for cb in root.tk.call("after","info"):
                root.after_cancel(cb)
            app.exit()
            self.assertNotIn(top._name,root.children)

    def test_builder(self):
        source = next(lab.FAVORITES.rglob(lab.DEFAULT), None)
        if not source:
            self.skipTest("Local NAM fixture unavailable")
        with (tempfile.TemporaryDirectory() as d,
              patch.object(ui.profiles, "ROOT", Path(d)),
              patch.object(ui.m, "ports", return_value=([], [])),
              patch.object(ui.Studio, "start_enabled", return_value=False),
              patch.object(ui.fd, "askdirectory", return_value=d),
              patch.object(ui.msg, "showerror", side_effect=AssertionError)):
            root = ui.Tk()
            root.withdraw()
            try:
                app = ui.Studio(root, "builder")
                errors = []
                root.report_callback_exception = lambda *e: errors.append(e)
                app.nam_button.invoke()
                self.assertFalse(errors, errors)
                top = next(w for w in root.winfo_children() if isinstance(w, ui.tk.Toplevel))
                top.withdraw()
                def walk(w):
                    yield w
                    for c in w.winfo_children():
                        yield from walk(c)
                controls = {w["text"]:w for w in walk(top) if isinstance(w,ui.tk.Button)}
                self.assertFalse(any("VAF" in text for text in controls))
                controls["Normalize"].invoke()
                self.assertFalse(errors,errors)
                self.assertTrue(any(w["text"].endswith("At noon") for w in walk(top) if isinstance(w,ui.tk.Label)))
                resets = [w for w in walk(top) if isinstance(w,ui.tk.Button) and w["text"]=="Reset"]
                resets[-1].invoke()
                controls["Save to library"].invoke()
                self.assertFalse(errors, errors)
                key, = lab.library.entries()
                row, path = lab.library.read(key)
                self.assertEqual(row["name"], lab.RED)
                self.assertFalse(app.plan)
                self.assertIsNone(root.grab_current())
                controls["Close"].invoke()
                self.assertFalse(top.winfo_exists())
                if ui.b.find_file(ui.b.PRODUCTS[4][1]):
                    app.pick(4)
                    app.local_stock()
                    root.update()
                    iid = "nam:"+key
                    self.assertTrue(app.library_tree.exists(iid))
                    app.tab(5)
                    self.assertEqual(app.library_tree.get_children(), (iid,))
                    app.library_tree.selection_set(iid)
                    app.pick_source()
                    self.assertEqual(app.place_button["text"], "Edit NAM model")
                    app.drop(0, iid)
                    app.drop(58, iid)
                    self.assertFalse(app.project.plan)
                    app.place_button.invoke()
                    top = app.nam_window
                    top.withdraw()
                    controls = {w["text"]:w for w in walk(top) if isinstance(w,ui.tk.Button)}
                    controls["Gain 7"].invoke()
                    controls["Save to library"].invoke()
                    self.assertEqual(len(app.library_tree.get_children()), 2)
                    self.assertFalse(app.project.plan)
                    controls["Close"].invoke()
                    app.tab(0)
                    app.filter.current(1)
                    app.library()
                    self.assertFalse(app.library_tree.exists(iid))
                self.assertFalse(list(Path(d).rglob("*.vaf*")))
                self.assertFalse(errors, errors)
            finally:
                for cb in root.tk.call("after","info"):
                    root.after_cancel(cb)
                root.destroy()

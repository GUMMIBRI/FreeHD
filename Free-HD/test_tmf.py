"""Offline-only TMF coverage. Bring your original sources and P26 2.62."""
from collections import defaultdict
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from bank import Bank, discover, PRE
from catalogs import tmf_catalog
from firehawk_hd import Library, expand_grid
from tmf_names import NAMES, NATIVE, VERSIONS
import prox


class Grids(unittest.TestCase):
    def test_middle_axis_is_invariant(self):
        for a in range(5):
            for b in range(5):
                if a==b:
                    with self.assertRaises(ValueError):
                        expand_grid((a,b),range(9))
                    continue
                knobs,v=expand_grid((a,b),range(9))
                self.assertEqual((knobs[0],knobs[-1]),(a,b))
                self.assertEqual(len(set(knobs)),3)
                for i in range(3):
                    for j in range(3):
                        for k in range(3):
                            self.assertEqual(v[i*9+j*3+k],i*3+k)


class TMF(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.paths=discover()
        if not (set(VERSIONS)|{"HD Pro X"})<=cls.paths.keys():
            raise unittest.SkipTest("Supply P26 2.62, both Firehawks 1.30 and TT 2.61.")
        cls.libraries=[Library(cls.paths[name],False) for name in VERSIONS]

    def test_native_matches(self):
        target=Bank(None,self.paths["HD Pro X"])
        self.assertEqual(len(set(NATIVE.values())),29)
        for k in NATIVE.values():
            self.assertEqual(target.matched_name(k),k)
            self.assertIn(k+PRE,target.entries)
        # Rotate equal-capacity candidates through separate batches.
        for suffix in ("",PRE):
            pending=[k+suffix for k in NATIVE.values()]
            while pending:
                plan={}
                for key in pending.copy():
                    options=[s for s in target.entries if s!=key and s not in plan and not target.issue(s,key)]
                    if options:
                        slot=min(options,key=lambda s:target.entries[s].capacity)
                        plan[slot]=key
                        pending.remove(key)
                self.assertTrue(plan,pending)
                _,report=target.assemble(plan)
                self.assertEqual(len(report["changes"]),len(plan))

    def test_picker_and_cache(self):
        import tkinter as tk
        from slot_editor import Editor
        from unittest.mock import patch
        from amp_store import Store
        root=tk.Tk()
        self.addCleanup(root.destroy)
        root.withdraw()
        errors=[]
        root.report_callback_exception=lambda *e:errors.append(e)
        with TemporaryDirectory() as d:
            e=Editor(root,library_dir=Path(d))
            e.select("HD Pro X")
            self.assertEqual(set(e.tmf_sources()),set(VERSIONS))
            e.slot="Class A-30TB"
            e.mode("")
            for lib in self.libraries:
                with patch("tkinter.filedialog.askopenfilenames",return_value=[str(lib.source)]):
                    e.source_btn.invoke()
                root.update()
                if lib is not self.libraries[0]:
                    self.assertIn("0 new models",e.status["text"])
                # An equivalent file leaves the current browser alone. Explicitly
                # select this source to test binding to this particular snapshot.
                catalog = next(c for c in e.inputs.values() if getattr(c,"library",None)
                               and c.library.digest==lib.digest)
                e.list_sources(catalog)
                e.pick_source()
                self.assertEqual(e.source_picker.get(),"Firehawk / AMPLIFi")
                self.assertEqual(len(e.donors.get_children()),112)
                for query in ("chemical x","herbert","x88r"):
                    e.query.set(query)
                    root.update()
                    self.assertEqual(len(e.donors.get_children()),1)
                    self.assertEqual(str(e.assign_btn["state"]),"normal")
                    e.assign_btn.invoke()
                    self.assertIn(e.slot,e.plan)
                    self.assertEqual(e.bank.resolve(e.plan[e.slot])[0].digest,lib.digest)
                    e.undo()
                if lib.native:
                    e.query.set("elektrik")
                    root.update()
                    self.assertIn("Native POD",e.preview["text"])
                    e.assign_btn.invoke()
                    self.assertEqual(e.plan.get(e.slot),"Line 6 Elektrik")
                    e.undo()
                e.query.set("")
                root.update()
            self.assertEqual(len(list((Path(d)/"Amps"/"AMPLIFi TT").glob("*.amp"))),83)
            cache=Path(d)/"Sources"/self.libraries[0].digest
            (cache/"names-tmf-v2.json").unlink()
            (cache/"names.json").write_bytes(b'["earlier import"]')
            store=Store(Path(d))
            reopened=list(store.reopen())
            self.assertFalse(store.warnings)
            self.assertEqual((cache/"names.json").read_bytes(),b'["earlier import"]')
            self.assertTrue((cache/"names-tmf-v2.json").exists())
            self.assertEqual(sorted(len(s.names) for s in reopened if hasattr(s,"library")),[83,112,112])
        self.assertFalse(errors,errors)

    def test_shared_graphs(self):
        fx,rack,tt=self.libraries
        self.assertEqual(len(fx.entries),83)
        self.assertEqual(fx.entries,rack.entries)
        self.assertEqual(fx.entries,tt.entries)
        self.assertEqual(len(fx.native),29)
        self.assertEqual(fx.native,rack.native)
        self.assertFalse(tt.native)
        self.assertEqual(sum(bool(v.grids) for v in fx.entries.values()),9)
        self.assertEqual(fx.entries["DeitySon"].grids,13)
        self.assertEqual(tt.entries["Line6ModernHiGain"].grids,1)
        by_data=defaultdict(list)
        for key,v in fx.entries.items():
            by_data[v.data,v.route].append(key)
        self.assertEqual([sorted(x) for x in by_data.values() if len(x)>1],
                         [["BritGainJ900Clean","Line6MoodHD147"]])
        for lib in self.libraries:
            cat=tmf_catalog(lib.source,lib)
            self.assertEqual(len(set(cat.names)),83+len(lib.native))
            self.assertEqual({key for name,key in cat.choices},set(lib.entries)|set(lib.native))

    def test_all_models_and_project_reload(self):
        for lib in self.libraries:
            target=Bank(None,self.paths["HD Pro X"])
            target.add_source(lib)
            keys=sorted(NAMES,key=lambda k:-lib.entries[k].size)
            for i in range(0,len(keys),16):
                with self.subTest(source=lib.title,batch=i),TemporaryDirectory() as folder:
                    plan={}
                    for key in keys[i:i+16]:
                        ref=target.reference(lib,key)
                        self.assertFalse(target.issue("Class A-30TB",ref))
                        self.assertTrue(target.issue("Class A-30TB"+PRE,ref))
                        slot=next(k for k in target.targets if k not in plan and not target.issue(k,ref))
                        plan[slot]=ref
                    path=Path(folder)/"test.phf.offline"
                    result=target.export(plan,path)
                    self.assertEqual(len(result["changes"]),len(plan))
                    check=Bank(None,path)
                    for slot,ref in plan.items():
                        k=ref.split("/")[1]
                        self.assertEqual(check.targets[slot].name,NAMES[k])
                        self.assertEqual(prox.recognized(check,check.targets[slot],identify=True),k)
                        self.assertEqual(check.matched_name(slot),NAMES[k])
                    reload=Bank(None,target.source)
                    restored=reload.load(Path(str(path)+".json"),lambda _:lib.source)
                    self.assertEqual(restored,plan)
                    self.assertEqual(reload.assemble(restored)[0],path.read_bytes())

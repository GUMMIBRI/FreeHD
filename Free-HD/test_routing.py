"""Offline preset and grid regression tests, no device I/O."""
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from types import SimpleNamespace

from bank import discover
from rig_data import Rig, offset, EMPTY, LOOP
from slot_editor import Editor
from studio import Studio
import dt_view

class Routing(unittest.TestCase):
    def test_setlist_labels(self):
        from rig_data import headers
        from patch_book import setlist_names
        for device,first,ext in (("HD Pro X","Best of HD",".pxs"),("HD500X","Best Of HD",".5xs")):
            with self.subTest(device=device),tempfile.TemporaryDirectory() as d:
                r=Rig(discover()[device])
                expected=[first,"FX Heavy","Songs / Style","Bass/Aco/Voc","L6LINK <-> DT","Variax","User 1","User 2"]
                self.assertEqual(r.labels,expected)
                self.assertEqual(len(r.tones),512)
                self.assertEqual([t[:16].rstrip(b"\0 ") for t in r.tones[256::64]],
                                 [b"One Coil Brit",b"Black Dog",b"New Tone",b"New Tone"])
                bundle=b"H5EB"+headers(device)[1][4:]
                for i,label in enumerate(expected):
                    r.index=64*i
                    out=Path(d)/(str(i)+ext)
                    r.save(out,True)
                    data=out.read_bytes()
                    self.assertEqual(data[40:56].rstrip(b"\0 "),label.encode())
                    self.assertEqual(data[96:96+4096],r.data)
                    bundle+=data[:40]+(b"My own set" if i==4 else label.encode()).ljust(16,b" ")+data[56:]
                path=Path(d)/("mine"+ext[:-1]+"b")
                path.write_bytes(bundle)
                r.open(path)
                self.assertEqual(r.labels[4],"My own set")
                r.index=256
                out=Path(d)/("again"+ext)
                r.save(out,True)
                r.open(out)
                self.assertEqual(r.labels,["My own set"])
                self.assertEqual(r.data[:16].rstrip(b"\0 "),b"One Coil Brit")
                r.open()
                self.assertEqual(r.labels,expected)
        def table(label):
            raw=b"RENAME SET LIST\0"+b"".join(n.ljust(16)+b"\0" for n in [label]+[b"User"]*7)
            return b"".join(raw[i:i+4][::-1] for i in range(0,len(raw),4))
        self.assertEqual(setlist_names({0:table(b"My gigs")})[0],"My gigs")
        self.assertEqual(setlist_names({0:table(b"A"),1:table(b"B")})[0],"Setlist 1")
        self.assertEqual(setlist_names({0:table(b"A")[:-4]})[0],"Setlist 1")

    def test_effects_and_loop(self):
        for device in ("HD Pro X","HD500X"):
            with self.subTest(device=device),tempfile.TemporaryDirectory() as d:
                r=Rig(discover()[device])
                first=r.data
                r.keep(4,True)
                item=r.tray[0]
                self.assertEqual(r.code(4),EMPTY[4])
                r.replace(4,LOOP)
                for lane in range(6):
                    r.move_lane(4,lane)
                    self.assertEqual(r.data[offset(4)+5],lane)
                    self.assertEqual(r.find_loop(),4)
                with self.assertRaises(ValueError):
                    r.replace(5,LOOP)
                r.move(4,9)
                self.assertEqual(r.data[offset(4)+5],r.data[offset(9)+5])
                self.assertEqual(sorted(r.data[offset(i)+7] for i in range(4,12)),list(range(8)))
                edited=r.data
                r.index=1
                original=r.data
                p=offset(6)
                r.paste(6,item)
                self.assertEqual(r.data[p+4:p+8],original[p+4:p+8])
                self.assertEqual(r.data[p+8:p+256],item[1][8:])
                self.assertEqual(r.tones[0],edited)
                r.undo()
                self.assertEqual(r.data,original)
                r.index=0
                file=Path(d)/("test.pxe" if device=="HD Pro X" else "test.5xe")
                r.save(file,False)
                loop=next(v for k,v in r.preset_blocks(file,4) if v[0]==r.name(4))
                with self.assertRaises(ValueError):
                    r.paste(5,loop)
                self.assertEqual(r.data,edited)
                r.open(file)
                self.assertEqual(r.data,edited)
                self.assertNotEqual(first,edited)

    def test_cabinet_move(self):
        for device in ("HD Pro X","HD500X"):
            with self.subTest(device=device),tempfile.TemporaryDirectory() as d:
                r=Rig(discover()[device])
                r.write(4088,b"\x04\x07")
                r.write(3404,b"\x3f\x00\x00\x00")
                initial=r.data
                r.swap_cabs()
                self.assertEqual(r.data[4088:4090],b"\x07\x04")
                self.assertEqual(r.data[3412:3416],initial[3404:3408])
                self.assertEqual(r.data[808:812],initial[552:556])
                r.swap_cabs()
                self.assertEqual(r.data,initial)
                file=Path(d)/("cab.pxe" if device=="HD Pro X" else "cab.5xe")
                r.save(file,False)
                cab=r.preset_blocks(file,3)[0][1]
                r.keep(2,True)
                self.assertEqual(r.code(2),EMPTY[2])
                r.paste(3,cab)
                self.assertEqual(r.data[4089],4)
                self.assertEqual(r.data[3412:3416],initial[3404:3408])
                with self.assertRaises(ValueError):
                    r.paste(4,cab)
                r.cabs_off=True
                with self.assertRaises(ValueError):
                    r.swap_cabs()
                with self.assertRaises(ValueError):
                    r.paste(2,cab)
                r.cabs_off=False
                r.undo()
                r.undo()
                self.assertEqual(r.data,initial)

    def test_builder_drag(self):
        root=tk.Tk()
        root.attributes("-alpha",0)
        self.addCleanup(root.destroy)
        editor=Editor(root,choose_target=True)
        editor.open_firmware(discover()["HD Pro X"])
        root.update()
        popup=editor.show_blocks()
        popup.win.attributes("-alpha",0)
        b=editor.bank
        keys={v.name:k for k,v in b.blocks.items()}
        def event(tree,key):
            tree.see(key)
            root.update()
            x,y,w,h=tree.bbox(key)
            return SimpleNamespace(widget=tree,y=y+h//2,x_root=tree.winfo_rootx()+12,y_root=tree.winfo_rooty()+y+h//2)
        def move(tree,a,c):
            popup.grab_block(event(tree,keys[a]))
            popup.drop_block(event(popup.dest,keys[c]))
            root.update()
        for mode,a,c in ((0,"Plate","Room"),(1,"6x9 Super O","112 Field Coil")):
            popup.mode(mode,keys[a])
            root.update()
            move(popup.dest,a,c)
            self.assertEqual(editor.plan,{keys[c]:keys[a],keys[a]:keys[c]})
            move(popup.dest,a,c)
            self.assertFalse(editor.plan)
            move(popup.options,c,a)
            self.assertEqual(editor.plan,{keys[a]:keys[c]})
            popup.assign(True)
            self.assertFalse(editor.plan)
        popup.win.destroy()

    def test_grid(self):
        root=tk.Tk()
        self.addCleanup(root.destroy)
        root.attributes("-alpha",0)
        errors=[]
        root.report_callback_exception=lambda *e:errors.append(e)
        live=Studio(root,Editor(root,choose_target=True),discover()["HD Pro X"]).live
        root.geometry("1010x720")
        root.update()
        r=live.rig
        self.assertEqual(list(live.group["values"]),r.labels)
        for n in (4,6,7,0):
            live.group.current(n)
            live.group.event_generate("<<ComboboxSelected>>")
            root.update()
            self.assertEqual(r.index,64*n)
            self.assertEqual(live.group.get(),r.labels[n])
        grid=live.grid
        self.assertEqual(len(grid.boxes),12)
        self.assertEqual(len(grid.targets),7)
        self.assertEqual(len(live.params.winfo_children()),len(r.parameters(0)))
        self.assertTrue(all(w.winfo_width()>=54 for w in live.params.winfo_children()))
        self.assertLess(live.note.winfo_rooty()+live.note.winfo_height(),live.status.winfo_rooty())
        def center(box):
            a,b,x,y=box
            return SimpleNamespace(x=int((a+x)/2),y=int((b+y)/2))
        def drag(i,target):
            grid.press(center(grid.boxes[i]))
            grid.motion(center(target))
            grid.release(center(target))
            root.update()
        live.put_loop(4)
        drag(4,grid.targets[3])
        self.assertEqual(r.data[offset(4)+5],3)
        drag(4,grid.targets[6])
        self.assertIsNone(r.find_loop())
        live.paste(7,r.tray[0])
        self.assertEqual(r.find_loop(),7)
        live.loop()
        self.assertEqual(live.active,7)
        old=r.code(2)
        drag(2,grid.boxes[3])
        self.assertEqual(r.code(3),old)
        win=dt_view.show(live)
        root.update()
        if dt_view.known():
            self.assertEqual([len(t.get_children()) for t in win.tables],[15,15])
        win.destroy()
        root.update()
        self.assertFalse(errors,errors)

if __name__=="__main__":
    unittest.main()

"""DT tests use simulated MIDI and local fixture presets. No driver or amp needed."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch,Mock
import unittest
import tkinter as tk
import dt_power as power
import dt_link as link
from rig_data import Rig
from bank import discover

def identity(product=2):
    return [240,126,0,6,2,0,1,12,21,0,product,0,2,0,0,0,247]

def current(v,low=0):
    return [[176,19,127*(v//4)],[176,120+v//4,v%4],[176,85,low]]

class Protocol(unittest.TestCase):
    def setUp(self):
        data=bytearray(4096)
        data[3116:3119]=bytes((2,0,127))
        data[3124:3127]=bytes((3,127,0))
        self.data=bytes(data)

    def test_all_eight_and_both_sources(self):
        for v in range(8):
            for side in (0,1):
                expected=[(77,2),(73,0),(75,127),(74,127),(78,0),(79,127)] if v<4 else [
                          (114,2),(115,0),(116,127),(117,127),(86,0),(87,127)]
                if side:expected[:3]=[(n,x) for (n,_),x in zip(expected,(3,127,0))]
                self.assertEqual(power.messages(self.data,side,(v+1,2,1,2),2,v,False),expected)
                with self.assertRaises(ValueError):power.messages(self.data,side,(v+1,2,1,2),2,(v+4)%8,False)
                self.assertEqual(link.state(current(v))[0],v)
                self.assertEqual(link.state([[176,122,v]])[0],v)
        for p in range(5):self.assertEqual(link.detect([identity(p)]),p)
        for replies in ([],[identity(),identity(4)],[identity(5)],[identity()[:-2]+[1,247]]):
            with self.assertRaises(ValueError):link.detect(replies)
        for replies in ([],[[176,120,0]],current(1)+current(0),current(3)+current(7)):
            with self.assertRaises(ValueError):link.state(replies)

    def test_keep_and_exclusions(self):
        self.assertEqual(power.messages(self.data,0,(1,0,0,0),4,0,True),[(77,2),(73,0),(75,127)])
        for options,pid,low in [((0,0,0,0),2,False),((1,2,0,0),2,True),((1,2,1,1),2,None),
                                ((1,0,1,0),4,False),((1,1,0,0),3,False),((1,0,0,2),4,False)]:
            with self.assertRaises(ValueError):power.messages(self.data,0,options,pid,0,low)

    def transaction(self,action,readbacks,changes=None,target=5):
        self.tx=Mock()
        with patch.object(link,'collect',side_effect=[[identity()]]+(changes or [[]]*7)),patch.object(link,'read',side_effect=readbacks):
            return link.interact(None,self.tx,action,self.data,0,(target,2,1,2),2)

    def sent(self):
        return [item.args[0] for item in self.tx.send_message.call_args_list]

    def test_recall_only_and_refuse_wrong_channel(self):
        a=link.state(current(0))
        b=link.state(current(4))
        self.transaction("recall",[a,b])
        self.assertEqual(self.sent(),[link.IDENTITY,[176,122,4]])
        with self.assertRaises(ValueError):self.transaction("apply",[a])
        self.assertEqual(self.sent(),[link.IDENTITY])
        with self.assertRaises(ValueError):self.transaction("apply",[b],[[[176,19,0]]])
        self.assertEqual(self.sent(),[link.IDENTITY,[176,114,2]])

    def test_verified_and_partial(self):
        b=link.state(current(4))
        changes=[[176,n,v] for n,v in [(114,2),(115,0),(116,127),(117,127),(86,0),(87,127)]]
        result=self.transaction("apply",[b,link.state(current(4)+changes)])
        self.assertEqual(self.sent(),[link.IDENTITY]+changes)
        self.assertIn("Zero NFB",link.summary(result))
        with self.assertRaises(ValueError):self.transaction("apply",[b,b])

class Settings(unittest.TestCase):
    def test_presets_setlists_undo(self):
        for name,ext in (("HD Pro X","px"),("HD500X","5x")):
            with TemporaryDirectory() as d:
                r=Rig(discover()[name])
                r.index=69
                base=r.data
                r.set_dt(1,0,7)
                r.undo()
                self.assertFalse(r.dirty())
                r.set_dt(1,0,7)
                r.set_dt(0,1,2)
                r.set_dt(1,2,1)
                r.set_dt(0,3,2)
                self.assertTrue(r.dirty(69))
                self.assertFalse(r.dirty(68))
                self.assertEqual(base,r.data)
                r.write(3124,b'\x03')
                single=Path(d)/("single."+ext+"e")
                group=Path(d)/("group."+ext+"s")
                r.save(single)
                self.assertFalse(r.dirty())
                self.assertEqual(single.read_bytes()[40:],base[:3124]+b'\x03'+base[3125:])
                r.save(group,True)
                for path,index in ((single,0),(group,5)):
                    r.open(path)
                    self.assertEqual(r.dt_rows[index],((0,2,0,2),(7,0,1,0)))
                    self.assertEqual(r.dt_rows[index+1],power.CLEAR)
                    self.assertEqual(r.tones[index][3124],3)
                    self.assertFalse(r.dirty())
                modified=bytearray(single.read_bytes())
                modified[40]=ord("X")
                single.write_bytes(modified)
                r.open(single)
                self.assertTrue(r.dt_warning)
                self.assertEqual(r.dt_rows[0],power.CLEAR)
                r.save(single,approve=lambda _:True)
                r.open(single)
                self.assertFalse(r.dt_warning)
                self.assertEqual(r.dt_rows[0],power.CLEAR)

    def test_controls_at_min_size(self):
        from slot_editor import Editor
        from studio import Studio
        import dt_panel
        root=tk.Tk()
        self.addCleanup(root.destroy)
        root.attributes('-alpha',0)
        live=Studio(root,Editor(root,choose_target=True),discover()['HD Pro X']).live
        root.geometry("1010x720")
        root.update()
        for box in live.dt_fields.values():
            self.assertTrue(box.winfo_ismapped())
            self.assertEqual(box.winfo_width(),box.winfo_reqwidth())
        for key,i in (("Voice",4),("Topology",2),("B+",2),("12AX7",1),("Cap",1)):
            box=live.dt_fields[key]
            box.current(i)
            box.event_generate("<<ComboboxSelected>>")
            root.update()
        self.assertEqual(live.rig.dt_rows[0],((4,1,2,1),power.EMPTY_PATH))
        self.assertEqual(live.rig.data[3116],2)
        live.select(1)
        self.assertEqual(live.dt_fields['Voice'].get(),"Off")
        live.select(0)
        self.assertEqual(live.dt_fields['Voice'].get(),"A IV")
        with patch.object(link,"ports") as scan,patch.object(link,"transfer") as send:
            w=dt_panel.review(live,0)
            w.attributes('-alpha',0)
            root.update()
            w.destroy()
            scan.assert_not_called()
            send.assert_not_called()

if __name__=="__main__":unittest.main()

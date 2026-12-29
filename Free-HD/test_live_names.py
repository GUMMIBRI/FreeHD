"""Hardware-free checks. Use the local Edit 2.27 language file and stock PHFs."""
from dataclasses import replace
from pathlib import Path
import tempfile
import tkinter as tk
import unittest
from unittest.mock import patch, Mock
import xml.etree.ElementTree as ET
from hd_patches import Editor
import live_names as live
from patch_book import Profile
from stock import stock_file

CHAOS = Path("C:/FREEHD/P26-Probably break the HD.phf")


def english(row):
    return (row.name.replace("BF Double","Blackface Dbl").replace("BF 'Lux","Blackface 'Lux")
            .replace("Class A-30TB","Class A-30 TB").replace("Solo 100","Solo-100")
            .replace("Ovrdrive","Overdrive").replace("ANGEL F-Ball","Angel F-Ball"))


def parse(xml):
    root = ET.fromstring(xml)
    return {r.attrib["ID"]:r.attrib["eng"] for r in root.find(".//L6StringGroup[@ID='MDLS']")
            if r.get("ID","").startswith("a")}


class LiveNames(unittest.TestCase):
    def test_mapping_all_keys_both_products(self):
        for device in live.EDIT:
            p = Profile(Path.home()/"Downloads"/stock_file(device))
            template = (live.installation(device)/"res"/live.LANG).read_bytes()
            expected = parse(template)
            self.assertEqual(len(expected),91)
            for r in p.rows:
                self.assertEqual(english(r),expected[live.KEYS[r.code]])
            data = live.render(p,template)
            self.assertEqual(parse(data),live.labels(p))
            self.assertIn(p.digest[:8].encode(),data)
            p.rows.reverse()
            self.assertEqual(live.render(p,template),data)
            with self.assertRaises(ValueError):
                live.render(p,template.replace(b'aBDN',b'zBDN'))

    def test_isolation(self):
        if not CHAOS.exists():
            self.skipTest("Requires local custom P26")
        p = Profile(CHAOS)
        src = live.installation(p.device)
        template = (src/"res"/live.LANG).read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            s = live.stage(p,tmp)
            self.assertEqual(s,live.stage(p,tmp))
            self.assertEqual((src/s.executable.name).read_bytes(),s.executable.read_bytes())
            self.assertEqual((src/"res/App.imb").read_bytes(),(s.language.parent/"App.imb").read_bytes())
            mapping = parse(s.language.read_bytes())
            self.assertEqual(mapping["aLVN"],"Mississippi Criminal")
            self.assertEqual(mapping["aLVP"],"BF 'Lux Vib Pre")
            self.assertEqual(mapping["aBBN"],"PV Panama [07]")
            self.assertEqual(mapping["aPVP"],"PV Panama [33]")
            self.assertEqual(mapping["aD9N"],"Line 6 Chunk Chunk [10]")
            self.assertEqual(mapping["aAFT"],"Line 6 Chunk Chunk [30]")
            self.assertEqual(mapping["aPNN"],"Brit Gain J-2000")
            self.assertEqual(mapping["aPJN"],"Mahadeva [15]")
            before,after = ET.fromstring(template),ET.fromstring(s.language.read_bytes())
            for group in ("MDLS","BASE"):
                for node in after.find(f".//L6StringGroup[@ID='{group}']"):
                    key=node.get("ID")
                    if (group=="MDLS" and key in mapping) or (group=="BASE" and key=="TPSE"):
                        node.set("eng",before.find(f".//L6StringGroup[@ID='{group}']/L6StringEntry[@ID='{key}']").get("eng"))
            self.assertEqual(ET.tostring(before),ET.tostring(after))
            self.assertEqual(template,(src/"res"/live.LANG).read_bytes())
            s.language.write_bytes(b"truncated")
            with self.assertRaises(ValueError):
                live.stage(p,tmp)
        p.amps[0x70004]=replace(p.amps[0x70004],name='A & "B" <gain>')
        self.assertEqual(parse(live.render(p,template))["aLVN"],'A & "B" <gain>')
        del p.amps[0x70004]
        with self.assertRaises(ValueError):
            live.render(p,template)

    def test_busy_editor_and_updater(self):
        p=Mock(device="HD Pro X")
        for busy in [[True],[False,True]]:
            with patch.object(live,"running",side_effect=busy),patch.object(live,"stage") as stage:
                with self.assertRaises(ValueError):
                    live.launch(p)
                stage.assert_not_called()

    def test_button(self):
        root=tk.Tk()
        self.addCleanup(root.destroy)
        root.withdraw()
        app=Editor(root)
        self.assertEqual(str(app.live_btn["state"]),"disabled")
        app.open_profile(Path.home()/"Downloads"/stock_file("HD Pro X"))
        root.update()
        with patch.object(live,"launch") as launch,patch.object(root,"after") as later:
            app.live_btn.invoke()
            later.assert_called_once_with(1000,app.poll_live)
            launch.assert_called_once_with(app.profile)
            self.assertEqual(str(app.live_btn["state"]),"disabled")
            launch.return_value.poll.return_value=0
            app.poll_live()
            self.assertEqual(str(app.live_btn["state"]),"normal")


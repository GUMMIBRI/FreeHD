"""Round-trip firmware checks. Writes use disposable copies only."""
from pathlib import Path
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest
from unittest.mock import patch

from bank import Bank, discover
from firmware_review import review
from slot_editor import Editor
from studio import Studio


class FirmwareReview(unittest.TestCase):
    def test_pair_and_duplicate(self):
        for device in ("HD Pro X","HD500X"):
            b = Bank(device,discover()[device])
            plan = {"BF 'Lux Vib":"PV Panama"}
            result = review(b,plan)
            self.assertEqual((len(result.rows),result.presets,result.unresolved,result.cab_count),(91,512,0,21))
            self.assertEqual(result.rows[8].partners,(83,))
            self.assertEqual(result.rows[82].partners,(9,33))
            self.assertEqual(result.rows[8].duplicates,(33,))
            self.assertEqual(result.rows[32].duplicates,(9,))
            self.assertEqual(result.rows[58].partners,())
            self.assertTrue(all(r.status=="Match" for r in result.rows))
            self.assertEqual(b.source.read_bytes(),b.image)

    def test_reuse_only_unchanged_export(self):
        root=tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        with TemporaryDirectory() as folder:
            target=Path(folder)/"out.phf"
            e=Editor(root,folders=[],library_dir=Path(folder)/"Library",choose_target=True)
            s=Studio(root,e,discover()["HD Pro X"])
            s.transfer()
            e.put("BF 'Lux Vib","PV Panama",e.bank)
            with patch("tkinter.messagebox.showerror",side_effect=AssertionError), \
                 patch("tkinter.filedialog.asksaveasfilename",return_value=str(target)) as dialog, \
                 patch("tkinter.messagebox.askyesno",side_effect=AssertionError):
                e.check_firmware().destroy()
                e.export()
                s.transfer()
                dialog.assert_called_once()
                self.assertEqual(s.active,0)
                self.assertEqual(s.live.rig.bank.label("BF 'Lux Vib"),"PV Panama")
                self.assertEqual(s.live.rig.bank.digest,e.current_export()[1])
                e.undo()
                self.assertIsNone(e.current_export())
                e.put("BF 'Lux Vib","PV Panama",e.bank)
                self.assertTrue(e.current_export())
                target.write_bytes(b"changed")
                self.assertIsNone(e.current_export())
                with self.assertRaisesRegex(ValueError,"changed"):
                    s.live.load(e.bank.source,s.live.rig.bank.digest)

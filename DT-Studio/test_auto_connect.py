"""Exercise discovery, profile switching and readback without a physical MIDI port."""

import json
import tempfile
import time
import unittest
from collections import deque
from pathlib import Path
from unittest.mock import patch

import auto_connect as ac
import live as midi
import studio as ui


def identity(pid, revision=b" 200"):
    return [240, 126, 0, 6, 2, 0, 1, 12, 21, 0, pid, 0, *revision, 247]


class Cable:
    def __init__(self):
        self.product = 2
        self.sent = []
        self.pending = deque()
        self.silent = False
        self.tone = True
        self.low = None

    def ignore_types(self, **kwargs):
        pass

    def open_port(self, i):
        pass

    def close_port(self):
        self.pending.clear()

    def get_message(self):
        if self.pending:
            return self.pending.popleft(), 0

    def send_message(self, data):
        self.sent.append(data)
        if data == midi.IDENTITY:
            self.pending.append(identity(self.product))
        elif data == [176, 83, 35] and not self.silent:
            for cc, value in [(19, 127), (120, 0), (121, 1), (11, 13), (91, 12)]:
                self.pending.append([176, cc, value])
            if self.low is not None:
                self.pending.append([176, 85, 127 if self.low else 0])
            if self.tone:
                for cc in (13, 14, 15, 16, 17, 21, 92, 93, 94, 95, 102, 103):
                    self.pending.append([176, cc, cc - 10])
        elif data[:2] != [176, 83]:
            raise AssertionError(f"Unexpected MIDI output {data}")


class Detection(unittest.TestCase):
    def test_identity(self):
        for pid in range(5):
            s = midi.Session(None)
            s.receive(identity(pid))
            self.assertEqual(s.detected, pid)
            self.assertFalse(s.match)
            s.receive(identity((pid + 1) % 5))
            self.assertIsNone(s.detected)
            self.assertTrue(s.block)
        for bad in (
            identity(2, b" 100"),
            identity(32),
            [*identity(2)[:8], 20, *identity(2)[9:]],
        ):
            s = midi.Session(2)
            s.receive(bad)
            self.assertIsNone(s.detected)
            self.assertFalse(s.match)
            self.assertTrue(s.block)

    def test_pairs(self):
        with patch.object(
            midi, "ports", return_value=(["A", "B"], ["Microsoft GS Wavetable", "C"])
        ):
            self.assertIsNone(ac.pair())
            self.assertIsNone(ac.pair(["A", "Microsoft GS Wavetable"]))
            self.assertEqual(ac.pair(["B", "C"]), (1, 1))
            self.assertIsNone(ac.pair(["A", "D"]))

    def test_state_before_live(self):
        path = ui.b.find_file(ui.b.PRODUCTS[2][1])
        if not path:
            self.skipTest("Optional original DT50 head image unavailable")
        cable = Cable()
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(ui.profiles, "ROOT", Path(tmp)),
            patch.object(midi, "ports", return_value=(["IN"], ["OUT"])),
            patch.object(midi.rtmidi, "MidiIn", return_value=cable),
            patch.object(midi.rtmidi, "MidiOut", return_value=cable),
            patch.object(ui.msg, "showerror", side_effect=AssertionError),
            patch.object(ui.msg, "askokcancel", side_effect=AssertionError),
        ):
            b = ui.b.Bank(path.read_bytes(), 2)
            ui.profiles.remember(b, path.name, [1] * 8)
            (Path(tmp) / "startup-midi.json").write_text(json.dumps(["IN", "OUT"]))
            (Path(tmp) / "live-on-connect.json").write_text("true")
            # A different local EQ must not replace the amp's own values.
            locks = [None] * 16
            locks[5] = dict.fromkeys(("bass", "mid", "treble", "presence"), 41)
            (Path(tmp) / f"eq-{b.hash}.json").write_text(
                json.dumps({"hash": b.hash, "voices": locks})
            )
            win = ui.Tk()
            win.withdraw()
            try:
                a = ui.Studio(win, "live")
                for cb in win.tk.call("after", "info"):
                    win.after_cancel(cb)

                def drive():
                    for _ in range(100):
                        if not a.finder:
                            return
                        self.assertEqual(a.page, "setup")
                        self.assertFalse(a.finder.armed)
                        a.finder.next_query = 0
                        a.poll_finder()
                    self.fail("Detection did not finish")

                a.start_detection()
                drive()
                self.assertEqual(a.page, "live")
                self.assertTrue(a.session.armed)
                self.assertEqual(a.voice, 5)
                self.assertEqual(a.voice_number(False, 5), 12)
                self.assertEqual(a.widgets["bass"][0].get(), 83)
                self.assertEqual(a.lock_row(False, 5)["bass"], 41)
                self.assertIn("LIVE", a.draft["text"])
                self.assertEqual(
                    cable.sent,
                    [midi.IDENTITY] * 2 + [[176, 83, n] for n in midi.REQUESTS],
                )
                a.show("setup")
                cable.tone = False
                a.find_amp()
                drive()
                self.assertFalse(a.session.armed)
                self.assertIn("Missing tone", a.status["text"])
                a.show("setup")
                cable.silent = True
                a.find_amp()
                drive()
                self.assertEqual(a.page, "setup")
                self.assertFalse(a.session.armed)
                self.assertFalse(a.session.tx)
                self.assertTrue(
                    all(d == midi.IDENTITY or d[:2] == [176, 83] for d in cable.sent)
                )
            finally:
                win.update_idletasks()
                win.destroy()

    def test_saved_banks(self):
        paths = {pid: ui.b.find_file(ui.b.PRODUCTS[pid][1]) for pid in [2, 4]}
        if not all(paths.values()):
            self.skipTest("Optional original head images unavailable")
        cable = Cable()
        errors = []
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(ui.profiles, "ROOT", Path(tmp)),
            patch.object(midi, "ports", return_value=(["IN"], ["OUT"])),
            patch.object(midi.rtmidi, "MidiIn", return_value=cable),
            patch.object(midi.rtmidi, "MidiOut", return_value=cable),
            patch.object(ui.msg, "showerror", side_effect=AssertionError),
            patch.object(ui.msg, "askokcancel", side_effect=AssertionError),
        ):
            for pid, f in paths.items():
                ui.profiles.remember(ui.b.Bank(f.read_bytes(), pid), f.name)
            (Path(tmp) / "startup-midi.json").write_text(json.dumps(["IN", "OUT"]))
            win = ui.Tk()
            win.withdraw()
            try:
                a = ui.Studio(win, "live")
                win.report_callback_exception = lambda *args: errors.append(args)

                def settle():
                    end = time.monotonic() + 8
                    while time.monotonic() < end:
                        win.update()
                        if not a.finder and not a.auto and not a.follow_read:
                            break
                        time.sleep(0.02)
                    self.assertFalse(errors, errors)
                    self.assertFalse(a.follow_read)

                a.start_detection()
                settle()
                self.assertEqual(a.bank.pid, 2)
                self.assertTrue(a.known())
                self.assertEqual(a.voice, 5)
                self.assertFalse(a.session.armed)
                self.assertIn("boost", a.widgets)
                # Enabling the preference takes effect at the next connection.
                a.show("setup")
                a.live_var.set(True)
                a.toggle_live_preference()
                self.assertTrue(ac.live_preference())
                self.assertFalse(a.session.armed)
                a.show("live")
                cable.product = 4
                cable.low = True
                a.read_now()
                settle()
                self.assertEqual(a.bank.pid, 4)
                self.assertNotIn("boost", a.widgets)
                self.assertTrue(a.session.match)
                self.assertEqual(a.session.current[1]["model"], 12)
                self.assertTrue(a.live_low)
                self.assertTrue(a.session.armed)
                self.assertEqual(a.widgets["bass"][0].get(), 83)
                a.arm()  # Manual lock must survive an ordinary refresh.
                a.read_now()
                settle()
                self.assertFalse(a.session.armed)
                cable.product = 2
                cable.low = None
                a.change("bass", 33)
                a.read_now()
                settle()
                self.assertEqual(a.bank.pid, 4)
                self.assertEqual(a.pending_eq, {"bass": 33})
                self.assertFalse(a.session.tx)
                a.pending_eq.clear()
                a.toggle()
                settle()
                self.assertEqual(a.bank.pid, 2)
                self.assertTrue(a.session.match)
                self.assertTrue(a.session.armed)
                cable.product = 0
                a.read_now()
                settle()
                self.assertEqual(a.page, "setup")
                self.assertEqual(a.pid, 0)
                self.assertFalse(a.session.tx)
                self.assertTrue(
                    all(d == midi.IDENTITY or d[:2] == [176, 83] for d in cable.sent)
                )
            finally:
                for cb in win.tk.call("after", "info"):
                    win.after_cancel(cb)
                win.destroy()


if __name__ == "__main__":
    unittest.main()

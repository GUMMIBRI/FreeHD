"""Discover the chassis first. Only a matching saved bank can auto-connect."""

import json
from pathlib import Path
from tkinter import BooleanVar, Checkbutton

import amp_profiles as profiles
import dt_bank as bank
import live as midi
from studio_widgets import DEEP, FG, GOLD, TEAL, btn, font, frame, label, pack
from workbench import atomic


def pair(names=None, inventory=None):
    ins, outs = inventory if inventory is not None else midi.ports()
    if names is None:
        targets = [p for p in outs if "Microsoft GS Wavetable" not in p]
        if len(ins) != 1 or len(targets) != 1:
            return None
        names = (ins[0], targets[0])
    if (
        len(names) != 2
        or ins.count(names[0]) != 1
        or outs.count(names[1]) != 1
        or "Microsoft GS Wavetable" in names[1]
    ):
        return None
    return ins.index(names[0]), outs.index(names[1])


def startup_ports():
    try:
        names = json.loads(
            (profiles.ROOT / "startup-midi.json").read_text(encoding="utf8")
        )
        if (
            isinstance(names, list)
            and len(names) == 2
            and all(isinstance(x, str) and x for x in names)
        ):
            return names
    except (OSError, ValueError):
        pass
    return None


def live_preference():
    try:
        return (
            json.loads(
                (profiles.ROOT / "live-on-connect.json").read_text(encoding="utf8")
            )
            is True
        )
    except (OSError, ValueError):
        return False


def has_selection(s):
    return (
        s.match
        and not s.block
        and not s.query
        and not s.wait_until
        and s.active in (0, 1)
        and None not in s.voices
        and all("model" in row for row in s.current)
    )


def has_tone(s):
    return (
        has_selection(s)
        and {"gain", "vol", "bass", "mid", "treble", "presence"}
        <= s.current[s.active].keys()
    )


class AutoConnect:
    auto_live_pending = False

    def toggle_live_preference(self):
        enabled = self.live_var.get()
        atomic(profiles.ROOT / "live-on-connect.json", enabled)
        self.note(
            "Next connection will read the amp first, then enable live controls for its active voice."
            if enabled
            else "New connections will start in draft mode.",
            TEAL,
        )

    def start_enabled(self):
        return startup_ports() is not None

    def detection_controls(self, parent):
        row = pack(frame(parent), fill="x", pady=(0, 8))
        self.detect_button = pack(
            btn(row, "Find my amp", self.find_amp, TEAL), side="left"
        )
        self.start_var = BooleanVar(self.win, value=(not self.host.dt_paused if getattr(self,"host",None) else self.start_enabled()))
        pack(
            Checkbutton(
                row,
                text="Auto-connect" if getattr(self,"host",None) else "Connect on startup",
                variable=self.start_var,
                command=self.toggle_start,
                bg=row["bg"],
                fg=FG,
                selectcolor=DEEP,
                activebackground=row["bg"],
                activeforeground=FG,
                font=font(14, True),
            ),
            side="left",
            padx=12,
        )
        if getattr(self,"host",None):
            pack(label(row,"Read A + B first. Live writes start off.",13,TEAL),side="left")
            return
        self.live_var = BooleanVar(self.win, value=live_preference())
        pack(
            Checkbutton(
                row,
                text="Live edits on connect",
                variable=self.live_var,
                command=self.toggle_live_preference,
                bg=row["bg"],
                fg=FG,
                selectcolor=DEEP,
                activebackground=row["bg"],
                activeforeground=FG,
                font=font(14, True),
            ),
            side="left",
        )
        pack(
            label(
                parent,
                "Reads A + B first. When LIVE appears, moving controls changes the amp.",
                13,
                TEAL,
            ),
            fill="x",
            pady=(0, 6),
        )

    def toggle_start(self):
        if getattr(self,"host",None):
            self.host.dt_paused=not self.start_var.get()
            self.note("Auto-connect is on for this session." if self.start_var.get() else "Automatic reads paused.")
            return
        names = None
        if self.start_var.get():
            if self.session and self.session.tx and self.session.match:
                names = self.session.portnames
            else:
                inventory = midi.ports()
                ports = pair(inventory=inventory)
                if ports is None:
                    self.start_var.set(False)
                    self.note(
                        "Connect your preferred MIDI ports first, then enable startup.",
                        GOLD,
                    )
                    return
                names = [items[i] for i, items in zip(ports, inventory)]
        atomic(profiles.ROOT / "startup-midi.json", names)
        self.note(
            "Startup adapter saved." if names else "Automatic startup connection off."
        )

    def start_detection(self):
        if (
            self.page == "setup"
            and not self.bank
            and not self.finder
            and self.start_enabled()
        ):
            self.find_amp(startup=True)

    def stop_finder(self):
        if self.finder:
            self.finder.close()
            self.finder = None
            self.detect_button.configure(text="Find my amp", state="normal")

    def find_amp(self, startup=False):
        if self.finder or self.scanning:
            return
        names = startup_ports() if startup else None
        if self.session and self.session.tx:
            names = self.session.portnames
        ports = pair(names)
        preferred = startup_ports()
        if ports is None and not startup and preferred:
            ports = pair(preferred)
        if ports is None:
            self.note(
                "Adapter missing or ambiguous. Connect your adapter or choose ports in Live editor.",
                GOLD,
            )
            return
        if self.session and self.session.tx:
            self.session.close()
        self.auto = self.follow_read = False
        self.finder = midi.Session(None)
        try:
            self.finder.open(*ports)
        except (midi.rtmidi.RtMidiError, RuntimeError, OSError, ValueError):
            self.stop_finder()
            self.note(
                "Adapter busy. Close other MIDI apps, then click Find my amp.", GOLD
            )
            return
        self.detect_button.configure(text="Finding…", state="disabled")
        self.note("Identifying the amp over MIDI…", TEAL)

    def poll_finder(self):
        probe = self.finder
        probe.poll()
        if probe.wait_until:
            return
        if probe.pid is None:
            self.finish_detection(probe)
            return
        if not probe.match or probe.block:
            self.stop_finder()
            self.note("Identity check failed. Check the amp and try again.", GOLD)
            return
        if not self.finder_reading:
            self.finder_reading = True
            self.read_retries = 1
            probe.sync()
            return
        if probe.query or self.retry_read(probe):
            return
        if not has_selection(probe):
            self.stop_finder()
            self.note(
                "Missing A or B data. Check both MIDI cables and click Find my amp.",
                GOLD,
            )
            return
        self.accept_reading(probe)

    def work_in_progress(self):
        return (
            self.changed()
            or self.scanning
            or self.eq_drag is not None
            or any(r is not None for r in getattr(self, "low_drafts", []))
        )

    def finish_detection(self, probe):
        pid, diag = probe.detected, probe.diag
        self.auto = self.follow_read = False
        if probe is not self.finder:
            # A different chassis answered Connect or Read A + B. Keep the
            # old bank separate until the newly detected device has replied.
            names = probe.portnames
            probe.close()
            if self.page == "live":
                self.scan()
                self.redraw()
            if pid is None:
                self.note(diag, GOLD)
                return
            if self.work_in_progress():
                self.note(
                    f"Found {bank.PRODUCTS[pid][0]}. Save your drafts before switching amps. Output is off.",
                    GOLD,
                )
                return
            self.show("setup")
            self.pick(pid)
            self.finder = midi.Session(pid)
            ports = pair(names)
            if ports is None:
                self.stop_finder()
                self.note("MIDI adapter changed. Try Find my amp again.", GOLD)
                return
            self.finder.open(*ports)
        elif pid is None or self.work_in_progress():
            self.stop_finder()
            self.note(
                diag
                if pid is None
                else "Save your drafts before switching amps. Output is off.",
                GOLD,
            )
            return
        else:
            # Confirm the specific chassis on the same open ports. The first
            # inquiry was discovery only and cannot authorize any control.
            probe.pid = pid
            probe.identify()
        self.finder_reading = False
        self.detect_button.configure(text="Reading A + B…", state="disabled")
        self.note(
            f"Found {bank.PRODUCTS[pid][0]}. Reading the amp before opening the editor…",
            TEAL,
        )

    def retry_read(self, s):
        if not has_tone(s) and self.read_retries and s.match and not s.block:
            self.read_retries -= 1
            s.sync()
            return True
        return False

    def accept_reading(self, probe):
        pid = probe.pid
        doc = profiles.read(pid)
        if not doc or doc.get("error"):
            self.stop_finder()
            self.pick(pid)
            self.note(
                f"Read {bank.PRODUCTS[pid][0]}. Open the installed firmware file to supply model names.",
                GOLD,
            )
            return
        # Transfer the already-read session. Opening a file normally closes
        # MIDI, so detach this probe until the cached bank has been validated.
        self.finder = None
        self.detect_button.configure(text="Find my amp", state="normal")
        self.pid = pid
        try:
            if not self.load(profiles.cached(doc), False):
                return
            if not self.known() or not self.bank.controller_ok or self.bank.pid != pid:
                self.note(
                    "Cannot verify the saved bank. Reopen the installed file.", GOLD
                )
                return
            if pair(probe.portnames) is None:
                self.note("MIDI adapter changed. Try Find my amp again.", GOLD)
                return
            # Account for any panel change that arrived during file validation.
            probe.poll()
            if not has_selection(probe):
                self.note("The selection changed. Click Find my amp again.", GOLD)
                return
            self.source = Path(doc["name"])
            self.session = probe
            self.last = None
            self.show("live")
            self.auto_live_pending = True
            self.follow_current(probe)
        finally:
            if self.session is not probe:
                probe.close()

    def follow_current(self, s):
        if self.retry_read(s):
            return
        self.follow_read = False
        enable = self.auto_live_pending and live_preference() and not getattr(self,"host",None)
        self.auto_live_pending = False
        if not has_selection(s):
            self.note("Partial MIDI reply. Check both cables and try Read A + B.", GOLD)
            return
        if self.page != "live" or self.session is not s:
            return
        if self.work_in_progress():
            self.note("Read A + B. Local edits kept. Output is off.", GOLD)
            return
        index = 4 * s.active + s.voices[s.active]
        low = s.globals["lvm"] >= 64 if "lvm" in s.globals else self.live_low
        self.switch_mode(low, index)
        if (
            enable
            and self.known()
            and self.bank.controller_ok
            and s.pid == self.bank.pid
            and s.detected == s.pid
            and has_tone(s)
            and s.tx
            and s.rx
        ):
            s.arm(index)
        self.redraw()
        if s.armed:
            mode = "" if "lvm" in s.globals else " Check the volume mode on the amp."
            self.note(
                f"Read A + B. Live controls on {midi.voice(index)}. No preset applied.{mode}",
                TEAL,
            )
        elif enable and not has_tone(s):
            self.note(
                "Missing tone controls. Output stays off. Check the amp and reconnect.",
                GOLD,
            )
        else:
            self.note(
                f"{self.bank.title} connected  •  A + B read  •  Names from {self.source.name}",
                TEAL,
            )

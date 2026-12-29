"""Offline display of firmware names and stored preset references. No device I/O."""
from collections import Counter
from dataclasses import dataclass

from bank import REFERENCE
from firehawk_hd import Trial
from prox import recognized, NAMES
from bank import PRE
from firmware import PRODUCT, require, word

KNOWN = {row["reference_sha256"]: row["model"] for row in REFERENCE}


@dataclass(frozen=True)
class Model:
    number: int
    code: int
    slot: str
    name: str
    match: str
    state: str

    @property
    def display(self):
        if self.match and self.match != self.name:
            return f"{self.name} [{self.match}]"
        if self.state in ("Duplicate ID", "Unverified", "Custom data"):
            return self.name + " *"
        return self.name


def models(bank, plan):
    counts = Counter(row[1] for row in bank.inventory)
    for number, code, name, slot in bank.inventory:
        origin, record = bank, code
        if slot in plan:
            origin, key = bank.resolve(plan[slot])
            entry = origin.entries[key]
            if isinstance(entry, Trial):
                yield Model(number,code,slot,entry.name,"","Import draft")
                continue
            record, name = entry.code, bank.label(plan[slot])
        digest = origin.fingerprints.get(record)
        match = KNOWN.get(digest, "")
        source_slot = key if slot in plan else slot
        if source_slot in getattr(origin,"entries",{}) and not match and counts[code]==1:
            trial = recognized(origin,origin.entries[source_slot],identify=True)
            if trial:
                match = NAMES[trial]+(PRE if source_slot.endswith(PRE) else "")
                yield Model(number,code,slot,name,match,"Trial data" if name==match else "Label differs")
                continue
        if counts[code] != 1:
            state = "Duplicate ID"
        elif not digest:
            state = "Unverified"
        elif not match:
            state = "Custom data"
        elif name != match:
            state = "Label differs"
        elif slot and slot != match:
            state = "Replaced"
        else:
            state = "Matched"
        yield Model(number, code, slot or "", name, match, state)


@dataclass(frozen=True)
class Tone:
    location: str
    name: str
    a: int
    b: int


def text(raw):
    s = raw.split(b"\0", 1)[0].decode("utf-8", errors="replace").strip()
    return "".join(c if c.isprintable() else "?" for c in s) or "(untitled)"


TONE = 4136
SET = 56 + 64 * TONE
BUNDLE = 40 + 8 * SET


def read_tones(path, device):
    """Interpret only the known, fixed-size file layout, never scan arbitrary bytes."""
    with path.open("rb") as f:
        raw = f.read(BUNDLE + 1)
    return parse_tones(raw, device)


def parse_tones(raw, device):
    product = PRODUCT[device]

    def check(pos, tag, offset):
        require(raw[pos:pos+4] == tag and word(raw, pos+4) == 1, "Unsupported preset format.")
        require(word(raw, pos+offset) == product, f"Choose a preset file for {device}.")

    def tone(pos, label):
        check(pos, b"H5EP", 16)
        for start, marker in ((pos+80, b"\x05\x07"), (pos+336, b"\x05\x08")):
            require(raw[start+4:start+6] == marker and raw[start:start+2] == b"\x00\x07",
                    "Unknown amp layout. No names were guessed.")
        return Tone(label, text(raw[pos+40:pos+72]), word(raw, pos+80), word(raw, pos+336))

    if len(raw) == TONE:
        return [tone(0, "Single")]
    if len(raw) == BUNDLE:
        check(0, b"H5EB", 8)
        offsets = [40+i*SET for i in range(8)]
    elif len(raw) == SET:
        offsets = [0]
    else:
        raise ValueError("Choose a complete HD preset, setlist or bundle.")
    tones = []
    for i, pos in enumerate(offsets):
        check(pos, b"H5ES", 8)
        name = text(raw[pos+40:pos+56])
        for j in range(64):
            address = f"{i+1} • {name}   {1+j//4:02}{'ABCD'[j%4]}"
            tones.append(tone(pos+56+j*TONE, address))
    return tones


def preset_rows(tones, rows):
    lookup = {m.code: m for m in rows}

    def label(code):
        if code == 0x7ffff:
            return "—", False
        row = lookup.get(code)
        if not row or row.state == "Duplicate ID":
            return "Unresolved", True
        return row.display, row.state != "Matched"

    for tone in tones:
        a, ca = label(tone.a)
        b, cb = label(tone.b)
        yield (tone.location, tone.name, a, b), ca or cb

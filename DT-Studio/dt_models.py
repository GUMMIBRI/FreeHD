"""Portable, read-only model labels for both sides of a DT 2.00 bank."""
import json
import re
from pathlib import Path

FORMAT = "dt-studio/models/1"
MODES = ("normal", "low")
SUFFIX = ".models.json"


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def model_list(bank):
    check(len(bank.slots) == 60, "Expected both banks of 30.")
    doc = {"format": FORMAT, "product": bank.pid, "device": bank.title, "sha256": bank.hash}
    for side, mode in enumerate(MODES):
        doc[mode] = [
            {"slot": i + 1, "name": entry.name, "source": entry.origin, "key": entry.key}
            for i, entry in enumerate(bank.slots[side * 30 : side * 30 + 30])
        ]
    return validate(doc)


def validate(doc):
    check(isinstance(doc, dict) and doc.get("format") == FORMAT, "Choose a DT Studio model list.")
    check(type(doc.get("product")) is int and doc["product"] in range(5), "Unrecognized DT product.")
    def digest(value):
        return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value)
    def title(value):
        return isinstance(value, str) and 0 < len(value) <= 96 and value.isprintable() and value.strip()
    check(digest(doc.get("sha256")) and title(doc.get("device")), "Missing bank information.")
    for mode in MODES:
        rows = doc.get(mode)
        check(isinstance(rows, list) and len(rows) == 30, "Each mode needs exactly 30 positions.")
        for i, row in enumerate(rows, 1):
            check(isinstance(row, dict) and type(row.get("slot")) is int and row["slot"] == i,
                  "Check the order of the DT positions.")
            check(title(row.get("name")) and title(row.get("source")) and digest(row.get("key")),
                  f"Invalid label or model fingerprint in {mode} position {i}.")
    return doc


def read_list(path):
    with Path(path).open("rb") as f:
        raw = f.read(131073)
    check(len(raw) <= 131072, "DT model list is too large.")
    return validate(json.loads(raw.decode("utf-8-sig")))


def encode_list(bank):
    return (json.dumps(model_list(bank), ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def load_labels(bank, doc):
    """Import unrecognized labels only. Never change bank selection, routing or MIDI state."""
    validate(doc)
    check((doc["product"], doc["sha256"]) == (bank.pid, bank.hash),
          "This list belongs to a different VAF. Open that firmware first.")
    rows = doc["normal"] + doc["low"]
    check(len(bank.slots) == len(rows) and all(s.key == row["key"] for s, row in zip(bank.slots, rows)),
          "The model data does not match this list.")
    count = 0
    for entry, row in zip(bank.slots, rows):
        if entry.origin == "Unknown" and not row["name"].startswith("Unknown"):
            entry.name = row["name"]
            entry.origin = "Imported label"
            count += 1
    return count

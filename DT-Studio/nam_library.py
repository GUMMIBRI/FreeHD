"""Local, channel-independent NAM models for DT Studio."""
import hashlib
import json
import os
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile

if not getattr(sys, "frozen", False):
    sys.path.append(str(Path(__file__).resolve().parents[1] / "Free-HD"))
from nam_record import ORDER, build, capture
from nam_level import MIN_DB, MAX_DB

ROOT = Path.home() / "Documents/DT Studio/Tone Library/NAM"
FAMILY = "NAM A2 Lite"
PAUSED = "Use Models to place a capture. The DT50 Head supports three NAM positions in Heavy 30."


def digest(data):
    return hashlib.sha256(data).hexdigest()


def cab_info(raw):
    meta = json.loads(raw).get("metadata") or {}
    gear = str(meta.get("gear_type", "")).strip().lower().replace("-", "_")
    return {"amp_cab": "Includes cab", "full_rig": "Full rig / includes cab",
            "amp": "Amp only", "preamp": "Preamp only"}.get(gear, "Cab unknown")


def _write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except Exception:
            f.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _key(raw_hash, model_hash, trim, output=0):
    suffix = f"/out/{float(output)}" if output else ""
    return digest(f"{raw_hash}/{model_hash}/{float(trim) or 0.0}{suffix}".encode())


def save(path, name, points, trim, output=0):
    name = name.strip()
    if not name or len(name) > 48:
        raise ValueError("Give the model a name up to 48 characters long.")
    if not -18 <= trim <= 12:
        raise ValueError("Input trim must be between -18 and +12 dB.")
    if not MIN_DB <= output <= MAX_DB:
        raise ValueError("Output trim must be between -24 and +12 dB.")
    raw, source, _, _ = capture(path)
    raw_hash = digest(raw)
    # Preserve the original locally so editing survives removal of the source drive.
    copy = ROOT / "Captures" / (raw_hash + ".nam")
    model = build(path, points)
    if capture(path)[0] != raw:
        raise ValueError("The capture changed. Choose it again.")
    model_hash = digest(model)
    key = _key(raw_hash, model_hash, trim, output)
    doc = dict(format="DT-NAM/1", name=name, family=FAMILY, source=source,
               capture=raw_hash, model=model_hash, cab=cab_info(raw),
               input_trim_db=trim, reference=dict(zip(ORDER, points)),
               precision_bits=24, sample_rate=48000)
    if output:
        doc["output_trim_db"]=float(output)
    if not copy.exists() or copy.read_bytes() != raw:
        _write(copy, raw)
    _write(ROOT / "Models" / (model_hash + ".fhmodel"), model)
    _write(ROOT / (key + ".json"), json.dumps(doc, indent=2).encode())
    return key


def read(key, verify=True):
    if not re.fullmatch("[a-f0-9]{64}", key):
        raise ValueError("Invalid library key.")
    d = json.loads((ROOT / (key + ".json")).read_bytes())
    output=d.get("output_trim_db",0)
    if (d["format"] != "DT-NAM/1" or d["family"] != FAMILY
            or not all(isinstance(d[k], str) and d[k] for k in ("name", "source", "cab"))
            or not all(re.fullmatch("[a-f0-9]{64}", d[k]) for k in ("capture", "model"))
            or not -18 <= d["input_trim_db"] <= 12
            or type(output) not in (int,float) or not MIN_DB <= output <= MAX_DB
            or key != _key(d["capture"], d["model"], d["input_trim_db"],output)):
        raise ValueError("Invalid library entry.")
    points = [d["reference"][k] for k in ORDER]
    if not all(0 <= v <= 10 for v in points) or points[-1] < 1:
        raise ValueError("Invalid knob references.")
    path = ROOT / "Captures" / (d["capture"] + ".nam")
    model = ROOT / "Models" / (d["model"] + ".fhmodel")
    if not path.is_file() or model.stat().st_size != 6336:
        raise ValueError("Missing model or capture.")
    if verify and (digest(capture(path)[0]) != d["capture"]
                   or digest(model.read_bytes()) != d["model"]
                   or digest(build(path, points)) != d["model"]):
        raise ValueError("This saved conversion is damaged. Import the original NAM again.")
    return d, path


def entries():
    rows = {}
    for file in ROOT.glob("*.json"):
        try:
            rows[file.stem] = read(file.stem, verify=False)[0]
        except (ValueError, TypeError, KeyError, OSError, OverflowError):
            continue
    return dict(sorted(rows.items(), key=lambda row: row[1]["name"].casefold()))

def model_name(entry):
    output=entry.get("output_trim_db",0)
    suffix=f" [{output:+g} dB]" if output else ""
    return entry["name"][:48-len(suffix)]+suffix


def model_args(entry, record):
    return (model_name(entry),record,entry["input_trim_db"],entry.get("output_trim_db",0))


def display(entry, rows):
    name = entry["name"]
    if sum(row["name"] == name for row in rows.values()) == 1:
        return model_name(entry)
    values = entry["reference"]
    labels = ("Drive", "B", "M", "T", "P", "Vol")
    changes = [f"{label} {values[k]:g}" for label,k in zip(labels,("Gain","Bass","Mid","Treble","Presence","Ch Vol")) if values[k] != 5]
    if entry["input_trim_db"]:
        changes.append(f"In {entry['input_trim_db']:+g} dB")
    if entry.get("output_trim_db"):
        changes.append(f"Out {entry['output_trim_db']:+g} dB")
    return name + "  /  " + (", ".join(changes) or "Noon")

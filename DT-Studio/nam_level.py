"""Offline DT50 A2 Lite level matching. No sound device or MIDI access."""
import ctypes as ct
import json
import math
from pathlib import Path
import random
import struct
import sys
from nam_record import build, capture

MIN_DB, MAX_DB = -24, 12
TARGET = -48.0
CEILING = 0.03125


class State(ct.Structure):
    _fields_ = [("frames", ct.c_float * (6370*3)), ("indices", ct.c_int * 24)]


def _probe():
    # Use only the bundled Free HD reference implementation.
    dll = (Path(sys._MEIPASS)/"probe.dll" if getattr(sys,"frozen",False) else
           Path(__file__).resolve().parents[1]/"Free-HD"/"nam_slot"/"build"/"probe.dll")
    if not dll.is_file():
        raise ValueError("Build the level meter with Free-HD/nam_slot/probe.cmd first.")
    process = ct.CDLL(str(dll)).process_one
    process.argtypes = [ct.POINTER(State),ct.POINTER(ct.c_float),ct.c_float]
    process.restype = ct.c_float
    return process


def _excitation():
    # Reproducible, band-limited noise at three input levels, including warm-up.
    rng = random.Random(5150)
    high = low = 0.
    for level in (.05,.025,.06,.12):
        for i in range(12000):
            high += .42*(rng.uniform(-1,1)-high)
            low += .011*(high-low)
            yield (high-low)*level


def _weights(path, points):
    raw = capture(path)[0]
    record = build(path, points)
    if capture(path)[0] != raw:
        raise ValueError("The capture changed. Select it again.")
    model = json.loads(raw)
    if model["architecture"] == "SlimmableContainer":
        model = model["config"]["submodels"][0]["model"]
    # Use the same 24-bit rounding as nam_record.build.
    bits = struct.unpack("<1871I",struct.pack("<1871f",*model["weights"]))
    packed = struct.pack("<1871I",*((n+127+((n>>8)&1)) & 0xffffff00 for n in bits))
    return (ct.c_float*1871).from_buffer_copy(packed), struct.unpack(">6I",record[-24:])


def recommend(rms, peak):
    if not math.isfinite(rms) or not math.isfinite(peak) or rms < 1.e-6 or peak < rms:
        raise ValueError("No reliable level. Leave Output at 0 dB or adjust it manually.")
    # Aim 3 dB below the existing NAM clamp, even on the loudest test peak.
    want = TARGET-20*math.log10(rms)
    limit = 20*math.log10(CEILING/peak)-3
    if limit < MIN_DB:
        raise ValueError("Too hot to match. Lower Input trim and normalize again.")
    db = max(MIN_DB,min(MAX_DB,round(want*2)/2,math.floor(limit*2)/2))
    reason = "Peak limited" if limit < min(want, MAX_DB) else (
        "Trim limited" if not MIN_DB <= want <= MAX_DB else "Matched")
    return db,reason


def measure(path, points, trim):
    """Predict the unclipped model output with all physical knobs at noon."""
    weights, q = _weights(path, points)
    step = _probe()
    state = State()
    eq = [(1+.35*(.5-v/32768))**4-1 for v in q[:5]]
    drive = (1+.35*(.5-q[3]/32768))**8 * 10**(trim/20)
    level = .0625*.5/max(.1,q[5]/32768)
    a,b,c = (1-math.exp(-math.tau*hz/48000) for hz in (180,1450,4300))
    lo = mid = hi = total = peak = 0.
    count = 0
    for i,x in enumerate(_excitation()):
        y = step(state,weights,x*drive)
        lo += a*(y-lo)
        mid += b*(y-mid)
        hi += c*(y-hi)
        z = (y+lo*eq[0]+(mid-lo)*eq[1]+(hi-mid)*eq[2]+(y-hi)*eq[4])*level
        if not math.isfinite(z):
            raise ValueError("Unstable output. Check the capture and input level.")
        peak = max(peak,abs(z))
        if i >= 12000:
            total += z*z
            count += 1
    rms = math.sqrt(total/count)
    db,reason = recommend(rms,peak)
    return db,reason,20*math.log10(rms),20*math.log10(peak)

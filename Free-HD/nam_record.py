"""Shared offline NAM capture reader and 24-bit simulator encoder."""
import json
import math
import struct
from pathlib import Path

FAVORITES = Path.home() / "Documents/Nouratone/NAM Rig/Library/Favorites"
LIMIT = 16 * 1024 * 1024


def capture(path):
    with Path(path).open("rb") as f:
        raw = f.read(LIMIT + 1)
    if len(raw) > LIMIT:
        raise ValueError("Choose a capture under 16 MB.")
    doc = json.loads(raw)
    if not isinstance(doc, dict) or doc.get("sample_rate") != 48000:
        raise ValueError("Choose a 48 kHz NAM file.")
    arch = doc.get("architecture")
    if arch not in ("WaveNet", "LSTM", "Linear", "ConvNet", "SlimmableContainer"):
        raise ValueError("This capture architecture is unavailable in this build.")
    small = doc
    if arch == "SlimmableContainer":
        small = doc["config"]["submodels"][0]["model"]
    if not small.get("weights") or not isinstance(small["weights"], list):
        raise ValueError("Missing capture weights.")
    meta = doc.get("metadata") or {}
    name = str(meta.get("name") or Path(path).stem).strip()[:70]
    eligible = small.get("architecture") == "WaveNet" and len(small["weights"]) == 1871
    return raw, name, meta.get("gear_type") == "amp_cab", eligible


KERNEL=[6]*14+[15,15]+[6]*7
DILATION=[1,3,7,17,41,101,239]*2+[1,13]+[1,3,7,17,41,101,239]
ORDER=("Bass","Mid","Treble","Gain","Presence","Ch Vol")
LAB_BASE=0x300200

def build(path,points=(5,)*6):
    raw,name,cab,eligible=capture(path)
    if not eligible:
        raise ValueError("This experiment requires the compact 3-channel A2 profile.")
    if len(points)!=6 or not all(0<=v<=10 for v in points) or points[5]<1:
        raise ValueError("Use values from 0 to 10 and channel volume of at least 1.")
    doc=json.loads(raw)
    if doc["architecture"]=="SlimmableContainer":
        doc=doc["config"]["submodels"][0]["model"]
    c=doc["config"]
    l=c["layers"][0]
    if (len(c["layers"])!=1 or c.get("head") is not None or c.get("condition_dsp")
        or doc.get("sample_rate")!=48000 or l["kernel_sizes"]!=KERNEL or l["dilations"]!=DILATION
        or l["channels"]!=3 or l["bottleneck"]!=3 or l["condition_size"]!=1 or l["input_size"]!=1
        or l["groups_input"]!=1 or l["groups_input_mixin"]!=1
        or l["head"]!={"out_channels":1,"kernel_size":16,"bias":True}
        or l["head1x1"]["active"] or l["layer1x1"]!={"active":True,"groups":1}
        or l["gating_mode"]!=["none"]*23 or l["activation"]!=[{"type":"LeakyReLU","negative_slope":.01}]*23
        or any(v.get("active") for k,v in l.items() if k.endswith("_film"))):
        raise ValueError("This network has a different layer arrangement.")
    w=doc["weights"]
    if not all(math.isfinite(v) and abs(v)<1e10 for v in w):
        raise ValueError("Invalid network coefficients.")
    # One head ring followed by a separate delay line for each convolution.
    base=LAB_BASE
    table=[3,23,base+9,base+170,base+173,0,base+2040,48,base+2040]
    ring=base+2088
    data=[]
    p=3
    for k,d in zip(KERNEL,DILATION):
        length=3*((k-1)*d+1)
        table.extend((ring,length,ring,3*(d-1),k,k*3,base+222+len(data)))
        ring+=length
        bias=p+9*k
        for out in range(3):
            data.extend((w[bias+out],w[bias+3+out]))
            data.extend(w[p+(3*out+i)*k+j] for j in range(k) for i in range(3))
        for out in range(3):
            a=bias+6+out*3
            data.extend([w[bias+15+out],*w[a:a+3]])
        p=bias+18
    coefficients=[*w[:3],w[p+48],*(w[p+16*i+j] for j in range(16) for i in range(3)),*data,w[-1],0.]
    payload=bytearray()
    for v in coefficients:
        n=struct.unpack("<I",struct.pack("<f",v))[0]
        payload.extend(((n+127+((n>>8)&1))>>8).to_bytes(3,"little"))
    values=[0x41325034,2,1871,48000,*table,*struct.unpack("<1404I",payload),
            *(min(32767,round(x/10*32768)) for x in points)]
    return struct.pack(">1584I",*values)

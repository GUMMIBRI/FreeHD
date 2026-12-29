"""P26 full-amp layout for legacy serial models. All DSP data comes from user files."""
from dataclasses import replace
from functools import lru_cache
import hashlib
import struct
from firmware import require, word
from firehawk_hd import END

GAIN = struct.pack(">III",128,0,0)
# Recorded double copies of two native HD routes used by the three linked trials.
LINKS = {
    0x2003: (346548, "b9025be44b4dade2d23373d7be098574b79c152714e9d49710bbb20d4880e843"),
    0x2002: (346332, "5f793b24044d4d4141202a378ef2316677f36b77fa24aa6787a5baafec98f5d1"),
}
LINK_NAMES = {"Line6Insane_HD_147":0x2003, "Line6ChnkChnk":0x2002, "Line6Recto":0x2002}
HOME = (0x1041,0x1042,0x1045,0x105f,0x1044,0x103d,0x103c,0x103f,0x1040,0x1039,
        0x103a,0x1060,0x1063,0x104d,0x104c,0x1051,0x1050,0x1058,0x1057,0x104b,
        0x1038,0x1054,0x103b,0x1048,0x105c,0x105d,0x105e,0x1046,0x1047,0x1034)


def link_info(selector):
    pos, digest = LINKS[selector]
    return (pos,pos+0x62118),216,digest


@lru_cache(maxsize=128)
def link(trial):
    if not trial.preamp:
        from prox import reference
        sig = hashlib.sha256(trial.data[8:]+trial.route).hexdigest()
        for key,selector in LINK_NAMES.items():
            if sig==reference()[1][key][0]:
                return selector


def template(bank):
    # Normalize variable fields before comparing. No factory model blob is bundled.
    if hasattr(bank,"_six_controls"):
        return bank._six_controls
    for slot,entry in bank.targets.items():
        if slot.endswith(" Pre") or entry.record-entry.start<560:
            continue
        d = bytearray(bank.stream[entry.start:entry.start+560])
        if word(d,8)!=10:
            continue
        for offset in (112,124,160,172,208,220,400,412,448,460,496,508,544):
            struct.pack_into(">I",d,offset,0)
        if hashlib.sha256(d[4:48]+d[80:]).hexdigest()==TEMPLATE_ID:
            bank._six_controls = bytes(d)
            return bank._six_controls
    raise ValueError("No matching six-control layout in this firmware.")


TEMPLATE_ID = "e726845efec76adce21a7223b4621a3c53870811231c595bb642a1f78a896fc1"


def descriptor(bank,dst,trial):
    d = bytearray(template(bank))
    d[:4] = bank.stream[dst.start:dst.start+4]
    # Same starting settings and default cab as the reference listening build.
    values = (0x3f30a3d7,0x3f000000,0x3f30a3d7,0x3f028f5c,0,0x3f07ae14)
    if trial.tone:
        values = tuple(v for k,v in struct.iter_unpack(">II",trial.data[-48:]))
    for offset in range(80,560,48):
        if word(d,offset+8)==0x10002:
            value = values[word(d,offset+16)&65535]
            for field in (32,44):
                struct.pack_into(">I",d,offset+field,value)
    struct.pack_into(">I",d,544,0x1070003)
    return bytes(d).ljust(dst.record-dst.start,b"\0")


@lru_cache(maxsize=512)
def extend(trial,capacity):
    """Insert unity stages immediately before drive trim and channel volume."""
    n = len(trial.route)//12-1
    total = capacity//12-1
    require(1<n<=total<64 and trial.route.endswith(GAIN*2+END),
            "The processing chain does not fit.")
    extra = total-n
    if not extra:
        return trial
    pairs = []
    inserted = False
    for k,v in struct.iter_unpack(">II",trial.data):
        if k==0x20000001|((n-1)<<10):
            inserted = True
            for i in range(n-1,total-1):
                pairs.extend(((0x20000001|(i<<10),0),(0x20000002|(i<<10),0)))
        if k>>28 in (2,4,5) and (k>>10)&4095 in (n-1,n):
            k += extra<<10
        pairs.append((k,v))
    require(inserted and len(dict(pairs))==len(pairs),"Cannot relocate output controls.")
    return replace(trial,data=b"".join(struct.pack(">II",*p) for p in pairs),
                   route=trial.route[:-12]+GAIN*extra+END,settings=trial.settings+extra*2)


@lru_cache(maxsize=512)
def original(data,route,size):
    """Reverse only exact unity padding. The caller checks the original model hash."""
    count = (len(route)-size)//12
    last = len(route)//12-1
    start = last-1-count
    if len(data)%8 or count<=0 or start<1 or not route.endswith(GAIN*(count+2)+END):
        return None
    pad = b"".join(struct.pack(">II",0x20000000|(i<<10)|p,0)
                   for i in range(start,last-1) for p in (1,2))
    at = data.find(pad+struct.pack(">I",0x20000001|((last-1)<<10)))
    if at<0 or at%8:
        return None
    out = bytearray(data[:at])
    for k,v in struct.iter_unpack(">II",data[at+len(pad):]):
        if k>>28 in (2,4,5) and (k>>10)&4095 in (last-1,last):
            k -= count<<10
        out.extend(struct.pack(">II",k,v))
    return bytes(out)+route[:size-12]+END

"""Route plans for the measured POD HD Pro X 2.62 amp and preamp sections."""
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import struct

from firmware import require, word
from firehawk_hd import Trial, END, NAMES as TMF_NAMES
from vetta import VARIANTS

NAMES = {**TMF_NAMES, **VARIANTS}
VETTA_HASHES = {
    "VettaJ800": ("c1f50c0966af62c025467941c903f1a0a065d2d5384501095b710aea93a9a952",216),
    "VettaDiamond": ("bbf0124016abd82ac0b14f069a67cf867f0a13e780708e048a3bb9bbdd142f81",216),
}


@lru_cache(maxsize=1)
def reference():
    path = Path(__file__).with_name("prox_routes.json")
    doc = json.loads(path.read_bytes())
    return {int(k):v for k,v in doc["routes"].items()},doc["trials"]


def ranges():
    return reference()[0]


def recognized(bank,entry, *, identify=False):
    if bank.device!="HD Pro X" or entry.size<64 or entry.size>65536 or (not identify and entry.name not in NAMES.values() and entry.name.removesuffix(" Pre") not in NAMES.values()):
        return None
    try:
        selector = tag(bank.stream,entry)
        positions,capacity,_ = copies(bank.stream,selector)
    except ValueError:
        return None
    matches=[]
    label=entry.name.removesuffix(" Pre") if selector<0x1034 else entry.name
    for key,name in NAMES.items():
        if (identify or name==label) and trial_match(bank,entry,positions,capacity,key):
            if name==label:
                return key
            matches.append(key)
    # Two labels can have the same graph and settings. Do not relabel an ambiguous match.
    return matches[0] if len(matches)==1 else None


def trial_match(bank,entry,positions,capacity,key):
    expected,size = VETTA_HASHES[key] if key in VETTA_HASHES else reference()[1][key]
    if size>capacity:
        return None
    a,b = [bank.stream[p:p+size] for p in positions]
    if a!=b:
        return None
    data = bytearray(bank.stream[entry.record+16:entry.end])
    # Only the six initial control values may differ for a paired Farm tone.
    if key=="MississippiCriminal":
        for j in range(6):
            value = struct.unpack_from(">f",data,len(data)-44+j*8)[0]
            if not 0<=value<=1:
                return None
            struct.pack_into(">f",data,len(data)-44+j*8,.5)
    if hashlib.sha256(data+a).hexdigest()==expected:
        return key
    return None


def tag(stream, entry):
    require(entry.size>=16 and word(stream,entry.record+8)==0x10000000,
            "Unknown amp routing. Choose another slot.")
    return word(stream,entry.record+12)


def copies(stream, selector):
    require(selector in ranges(), "No verified Pro X processing chain for this slot.")
    pos,size,sha = ranges()[selector]
    locations = (pos,pos+0x62118)
    require(all(len(stream)>=i+size for i in locations), "Incomplete Pro X DSP section.")
    return locations,size,sha


def check(bank,slot,dst,trial):
    pre=slot.endswith(" Pre")
    require(bank.device=="HD Pro X","TMF conversions need HD Pro X 2.62.")
    require(pre==trial.preamp,"Choose the matching amp type.")
    require(dst.record-dst.start==(560 if pre else 800) and dst.size>=16,"Unrecognized Pro X control layout.")
    require(pre or trial.size<=dst.capacity, f"Needs {trial.size-dst.capacity:,} more bytes.")
    selector = tag(bank.stream,dst)
    require((0x1000<=selector<0x1034)==pre,"Unexpected processing chain type.")
    positions,size,sha = copies(bank.stream,selector)
    require(len(trial.route)<=size, "The processing chain does not fit.")
    if selector not in bank.route_checks:
        original = all(hashlib.sha256(bank.stream[p:p+size]).hexdigest()==sha for p in positions)
        uses = bank.stream.count(struct.pack(">II",0x10000000,selector))
        bank.route_checks[selector] = (original,uses)
    original,uses = bank.route_checks[selector]
    require(uses==1,"This processing chain is shared. Select another slot.")
    require(original or recognized(bank,dst),"Unknown custom chain. Select an original slot.")
    return selector,positions


def validate_plan(bank,plan):
    converted = {}
    for slot,ref in plan.items():
        donor,key = bank.resolve(ref)
        src = donor.entries[key]
        if isinstance(src, Trial):
            selector,positions = check(bank,slot,bank.entries[slot],src)
            require(selector not in converted,"Two conversions use the same chain.")
            converted[selector] = (slot,positions)
    if not converted:
        return
    for slot,ref in plan.items():
        donor,key = bank.resolve(ref)
        src = donor.entries[key]
        if not isinstance(src, Trial):
            require(tag(donor.stream,src) not in converted,
                    f"{slot} uses a chain being replaced. Undo one of those assignments.")


def compatible_route(bank, donor, entry):
    if bank is donor or (bank.is_stock and donor.is_stock):
        return True
    # Do not silently copy a re-routed Pro X amp into an image with different routing.
    if "HD Pro X" not in (bank.device,donor.device):
        return True
    sel = tag(donor.stream,entry)
    if sel not in ranges():
        return True
    for image in (bank,donor):
        if image.device=="HD Pro X":
            positions,size,sha = copies(image.stream,sel)
            if not all(hashlib.sha256(image.stream[p:p+size]).hexdigest()==sha for p in positions):
                return False
    return True


def write_trial(bank,modified,slot,dst,src):
    selector,positions = check(bank,slot,dst,src)
    require(src.size<=dst.capacity,'Insufficient preamp space.')
    name = src.name.encode("ascii")
    require(len(name)<32, "Model name is too long.")
    name = name.ljust(32,b"\0")
    modified[dst.start+48:dst.start+80] = b"".join(name[i:i+4][::-1] for i in range(0,32,4))
    # Keep the target's menu ID, descriptor layout and selector. The new chain
    # ends early. Leave all bytes beyond the new terminator as originally stored.
    record = src.record(selector)
    end = dst.record+8+max(src.size,dst.size)
    modified[dst.record+4:end] = struct.pack(">I",len(record))+record.ljust(end-dst.record-8,b"\0")
    for p in positions:
        modified[p:p+len(src.route)] = src.route


def verify_trial(bank,after,reversed_stream,slot,dst,entry,src):
    selector,positions = check(bank,slot,dst,src)
    require((entry.code,entry.record,entry.start,entry.name,entry.size)==
            (dst.code,dst.record,dst.start,src.name,src.size), "Converted descriptor differs.")
    require(after[entry.record+8:entry.end]==src.record(selector) and not any(after[entry.end:dst.end]),
            "Converted settings differ.")
    for p in positions:
        stop = p+len(src.route)
        require(after[p:stop]==src.route and after[stop-12:stop]==END,"Processing chain differs.")
        reversed_stream[p:stop] = bank.stream[p:stop]
    end = max(dst.end,entry.end)
    for a,b in ((dst.start+48,dst.start+80),(dst.record+4,end)):
        reversed_stream[a:b] = bank.stream[a:b]
    return dict(processing_stages=len(src.route)//12-1, routing_copies=len(positions),
                source_settings=src.settings,source_curves=src.curves,curve_points=src.points,
                source_curve_points=src.points-18*src.grids, expanded_grids=src.grids,
                graph_and_settings_sha256=hashlib.sha256(src.data[8:]+src.route).hexdigest(),
                farm_tone=src.tone.name if src.tone else None, farm_tone_sha256=src.tone_hash or None,
                runtime="Unverified preamp trial." if slot.endswith(" Pre") else "Unverified full-slot trial.")

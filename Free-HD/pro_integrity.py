"""Non-cryptographic section checks for the stock P26 2.62 layout.

Only the two controller images and the audio-model section can be changed by
an editor operation. Preserve all unrelated bytes, including opaque extensions.
"""
import hashlib
from itertools import accumulate
import struct

from firmware import require, word

MASK = 0xffffffff
EDITABLE = (0, 1, 13)


def directory(data):
    """Return bounded section locations for the supported P26 release."""
    if data[:4] != b"L6IA" or word(data, 20) != 15:
        return None
    pos = 24
    found = {}
    for _ in range(15):
        if pos + 36 > len(data):
            return None
        key, version, kind, unit, count = struct.unpack_from(">5I", data, pos)
        start = pos + 36
        stop = start + count * 4
        if key in found or unit != 4 or stop > len(data):
            return None
        if key in EDITABLE:
            expected = {0:(2,401652), 1:(3,401652), 13:(6,1035904)}
            if version != 0x02620000 or (kind,stop-start) != expected[key]:
                return None
            if key in (0,1) and (word(data,start+4)!=0x30323632 or word(data,start+8)!=count-4):
                return None
            if key == 13 and data[start:start+4]!=b"L6TD":
                return None
        found[key] = (pos,start,stop)
        pos = stop
    return found if set(found)==set(range(15)) else None


def sums(data,start,stop):
    words = (w for w, in struct.iter_unpack(">I",memoryview(data)[start:stop]))
    total = running = 0
    for running in accumulate(words):
        total += running
    return running & MASK, total & MASK


def controller_sum(data,start,stop):
    return sum(w for w, in struct.iter_unpack(">I",memoryview(data)[start+16:stop])) & MASK


def inspect(data):
    layout = directory(data)
    if not layout:
        return dict(status="unverified",message="Unrecognized section layout. Internal checks unavailable.")
    bad, controllers = [], []
    for key,(pos,start,stop) in layout.items():
        if struct.unpack_from(">II",data,pos+20)!=sums(data,start,stop):
            bad.append(key)
        if key in (0,1) and word(data,start+12)!=controller_sum(data,start,stop):
            controllers.append(key)
    ok = not bad and not controllers
    return dict(status="passed" if ok else "mismatch",failed_sections=bad,
                failed_controllers=controllers,
                message=f"Section checks   {15-len(bad)}/15     Controller checks   {2-len(controllers)}/2"
                        + ("" if ok else "     Checksum mismatch. Do not flash."))


def repair_copy(bank,path):
    """Recalculate editor section sums only. Never write over the source or a prior file."""
    from firmware import read_image,Container
    from local_save import write_files
    require(bank.device=="HD Pro X" and path.suffix.lower()==".phf","Choose a new Pro X .phf filename.")
    require(read_image(bank.source)==bank.image,"Source changed. Reopen the firmware.")
    before = bank.stream
    checks = inspect(before)
    require(checks["status"]=="mismatch","No repairable checksum mismatch.")
    failed = set(checks["failed_sections"]+checks["failed_controllers"])
    require(failed.issubset(EDITABLE),"Unrelated sections failed. Use another source.")
    data = bytearray(before)
    for key,(pos,start,stop) in directory(before).items():
        if key not in failed:
            continue
        if key in (0,1):
            struct.pack_into(">I",data,start+12,controller_sum(data,start,stop))
        struct.pack_into(">II",data,pos+20,*sums(data,start,stop))
    image = bank.container.replace(data)
    final = Container.parse(image).unpack()
    require(final==data and inspect(final)["status"]=="passed","Repair verification failed.")
    write_files({path:image})
    return sorted(failed)


def finish(bank,image,report):
    """Finalize only after the normal model, DSP and relocation checks have passed."""
    from firmware import Container
    edited = Container.parse(image).unpack()
    before = bank.stream
    layout = directory(before)
    if layout is None:
        report["internal_checks"] = inspect(before)
        return image,report
    require(layout==directory(edited) and len(edited)==len(before),"Section layout changed.")
    out = bytearray(edited)
    changed = []
    for key,(pos,start,stop) in layout.items():
        if before[start:stop] == edited[start:stop]:
            continue
        require(key in EDITABLE,"An unrelated firmware section changed.")
        changed.append(key)
        if key in (0,1):
            struct.pack_into(">I",out,start+12,controller_sum(out,start,stop))
        struct.pack_into(">II",out,pos+20,*sums(out,start,stop))
    result = bank.container.replace(out)
    final = Container.parse(result).unpack()
    require(final==out,"Final firmware readback differs.")
    checks = inspect(final)
    require(checks["status"]!="unverified" and not set(changed).intersection(
        checks["failed_sections"]+checks["failed_controllers"]), "A changed section failed verification.")
    checks["updated_sections"] = changed
    report.update(internal_checks=checks,output_sha256=hashlib.sha256(result).hexdigest(),
                  file_scope="Main PHF only. Includes checksums for edited sections and the outer container.")
    return result, report

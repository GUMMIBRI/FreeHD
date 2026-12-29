"""Fit larger experimental preamps using only confirmed free bytes in the amp directory."""
from copy import copy
from dataclasses import replace
import struct

from firmware import require, word
from firehawk_hd import Trial


def layout(bank,plan):
    """Compute minimal leftward moves, in 16-byte units. Never grow the section."""
    import sections
    import prox
    sizes={}
    compactable = set()
    need={}
    for k,ref in plan.items():
        if k not in bank.targets or ref.startswith(sections.REPAIR):
            continue
        donor,key=bank.resolve(ref)
        src=donor.entries[key]
        sizes[k]=src.size
        if isinstance(src,Trial) and not src.preamp:
            dst = bank.targets[k]
            sizes[k] = prox.prepare(bank,k,dst,src)[2].size
            if dst.record-dst.start==800:
                compactable.add(k)
        if src.size>bank.targets[k].capacity:
            require(isinstance(src,Trial) and k.endswith(" Pre"),"This replacement cannot be moved.")
            need[k]=src.size
    if not need:
        return {},{}
    if not hasattr(bank,"_verified_rows"):
        data=bank.stream
        base=data.index(b"L6TD")
        directory=base+word(data,base+28)
        rows=list(bank.targets.items())
        require(len(rows)==len(bank.inventory)==91 and all(not e.shared for _,e in rows),
                "Repacking needs 91 independent amp records.")
        require(bank.device=="HD Pro X" and base==0x3845f8 and directory-base==2384 and
                word(data,base+36)==480880 and rows[0][1].start-base==0xf00,
                "Repacking needs the Pro X 2.62 directory.")
        for i,(k,e) in enumerate(rows):
            boundary=rows[i+1][1].start if i+1<len(rows) else base+480880
            require(e.start<e.record and not (e.start-base)%16 and
                    e.end<=boundary and boundary-e.end<=16384 and not any(data[e.end:boundary]),
                    "Unknown bytes or nonstandard order between amps. Cannot repack.")
        bank._verified_rows=rows
    rows=bank._verified_rows
    shift={}
    debt=0
    for k,e in reversed(rows):
        if not debt and k not in need:
            continue
        size=sizes.get(k,e.size)
        # Use the known allocation only. Do not count alignment padding as free.
        debt=max(0,debt+size-e.capacity)
        # A newly generated six-control descriptor has 240 trailing zero bytes.
        if debt and k in compactable:
            debt=max(0,debt-240)
        debt=(debt+15)//16*16
        if debt:
            shift[k]=debt
    require(not debt,f"Free {debt:,} more bytes with smaller Full replacements first.")
    return need,shift


def assemble(bank,plan,need,shift):
    """Verify ordinary edits first. Re-index complete records, then verify the preamp writes."""
    from bank import read_directory, unpack
    regular={k:v for k,v in plan.items() if k not in need}
    if regular:
        image,report=bank.assemble(regular)
        stream=unpack(image,bank.device)
    else:
        stream=bank.stream
        report={"changes":[]}
    before,_=read_directory(stream)
    data=bytearray(stream)
    base=stream.index(b"L6TD")
    directory=base+word(stream,base+28)
    # Compact only new six-control records when the following shift would overlap.
    for k,ref in regular.items():
        if k not in before or k.endswith(" Pre"):
            continue
        donor,key=bank.resolve(ref)
        if not isinstance(donor.entries[key],Trial):
            continue
        e=before[k]
        following=list(before.values())[bank.numbers[k]]
        if e.end-shift.get(k,0)<=following.start-shift.get(list(before)[bank.numbers[k]],0):
            continue
        require(e.record-e.start==800 and word(stream,e.start+8)==10 and
                not any(stream[e.start+560:e.record]),"No spare control padding.")
        pos=directory+16*(bank.numbers[k]-1)+12
        data[e.record-240:e.end] = stream[e.record:e.end]+bytes(240)
        struct.pack_into(">I",data,pos,e.record-240-base)
    stream=bytes(data)
    before,_=read_directory(stream)
    # Sources always come from the immutable intermediate image.
    for k in shift:
        e=before[k]
        data[e.start:e.end]=bytes(e.end-e.start)
    for k,delta in shift.items():
        e=before[k]
        pos=directory+16*(bank.numbers[k]-1)+8
        start=e.start-delta
        require(start>=base+0xf00 and not any(data[start:e.end-delta]),"Repack would overwrite another model.")
        data[start:e.end-delta]=stream[e.start:e.end]
        struct.pack_into(">II",data,pos,start-base,e.record-delta-base)
    mid=copy(bank)
    mid.stream=bytes(data)
    mid.__dict__.pop('_verified_rows',None)
    mid.route_checks={}
    mid.fingerprints={}
    mid.targets,mid.inventory=read_directory(mid.stream,fingerprints=mid.fingerprints)
    mid.entries=mid.targets
    require(mid.inventory==bank_inventory(before,bank) and mid.targets.keys()==before.keys(),"Repack changed slot identity.")
    for k,e in before.items():
        moved=mid.targets[k]
        require(not moved.shared and moved.start==e.start-shift.get(k,0)
                and data[moved.start:moved.end]==stream[e.start:e.end],"Repack changed an amp record.")
    for k,size in need.items():
        e=mid.targets[k]
        next_slot=list(mid.targets.values())[bank.numbers[k]]
        stop=e.record+8+size
        require(stop<=next_slot.start and not any(data[e.end:stop]),"Preamp would overlap the next record.")
        mid.targets[k]=replace(e,capacity=size)
    # Apply the overflow edits through the same verified writer, with bounds proven above.
    image,final=mid._write({k:v for k,v in plan.items() if k in need})
    final.update(bank.project(plan))
    final["changes"]=report["changes"]+final["changes"]
    final["relocated_bytes_left"]=shift
    final["status"]="Experimental preamp repack. Hardware, audio and DSP limits untested. Do not flash."
    return image,final


def bank_inventory(entries,bank):
    return [(n,code,entries[k].name,k) for n,code,_,k in bank.inventory]

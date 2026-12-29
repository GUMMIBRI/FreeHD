"""Restore a native Pro X model in its original slot, preserving other voices."""
from dataclasses import dataclass
import hashlib
import struct

from firmware import require
import prox


@dataclass(frozen=True)
class Restore:
    selector: int
    writes: tuple
    aliases: tuple
    spare: int = None

    def write(self, stream):
        for pos, payload in self.writes:
            stream[pos:pos+len(payload)] = payload

    def verify(self, bank, after, reverse):
        for pos, payload in self.writes:
            stop = pos + len(payload)
            require(after[pos:stop] == payload, "Factory processing chain readback failed.")
            reverse[pos:stop] = bank.stream[pos:stop]
        return dict(restored_stock_chain=True, routing_copies=2,
                    preserved_slots=[bank.numbers[k] for k in self.aliases],
                    original_selector=self.selector, preserved_selector=self.spare)


def users(bank, selector):
    slots = [k for k,e in bank.targets.items() if prox.tag(bank.stream,e)==selector]
    count = bank.stream.count(struct.pack(">II",0x10000000,selector))
    require(len(slots)==count, "Unknown processing chain reference. Restore cancelled.")
    return slots


def available(bank, stock, selector, length):
    # Only a vacant factory chain of the same kind with two intact copies.
    options = []
    for key, entry in stock.targets.items():
        candidate = prox.tag(stock.stream,entry)
        if candidate not in prox.ranges() or (candidate<0x1034)!=(selector<0x1034):
            continue
        places, capacity, expected = prox.copies(bank.stream,candidate)
        if capacity<length or bank.stream.count(struct.pack(">II",0x10000000,candidate)):
            continue
        if not all(hashlib.sha256(bank.stream[p:p+capacity]).hexdigest()==expected for p in places):
            continue
        if not all(stock.stream[p:p+capacity]==bank.stream[p:p+capacity] for p in places):
            continue
        options.append((capacity,candidate,places))
    require(options,"No unused factory chain fits the other slots. Restore cancelled.")
    return min(options)


def prepare(bank, stock, key):
    require(bank.device==stock.device=="HD Pro X" and stock.is_stock,
            "Import the original HD Pro X 2.62 firmware to restore this slot.")
    dst, src = bank.targets[key],stock.targets[key]
    require(len(bank.targets)==len(bank.inventory)==91 and
            (dst.code,dst.record-dst.start)==(src.code,src.record-src.start)
            and not dst.shared and src.size<=dst.capacity,
            "The stock amp does not fit this slot layout.")
    sel = prox.tag(stock.stream,src)
    positions,size,expected = prox.copies(bank.stream,sel)
    require(all(hashlib.sha256(stock.stream[p:p+size]).hexdigest()==expected for p in positions),
            "The stock chain does not match the Pro X reference.")
    require(users(stock,sel)==[key],"The factory processing chain is shared.")
    current = users(bank,sel)
    require(current,"The original processing chain is unreferenced and cannot be identified.")
    matches = [prox.recognized(bank,bank.targets[k]) for k in current]
    require(all(matches) and len(set(matches))==1 and all(not bank.targets[k].shared for k in current),
            "Unrecognized processing chain or shared amp data. Restore cancelled.")
    model = matches[0]
    _, used = (prox.VETTA_HASHES[model] if model in prox.VETTA_HASHES else prox.reference()[1][model])
    require(all(bank.stream[p+used:p+size]==stock.stream[p+used:p+size] for p in positions),
            "Unknown data follows this model. Restore cancelled.")
    writes = [(p,stock.stream[p:p+size]) for p in positions]
    aliases = tuple(k for k in current if k!=key)
    spare = None
    if aliases:
        _,spare,locations = available(bank,stock,sel,used)
        # Move only the active chain, preserving every alias's descriptor and settings.
        active = bank.stream[positions[0]:positions[0]+used]
        require(active.endswith(prox.END),"Missing chain terminator.")
        writes.extend((p,active) for p in locations)
        writes.extend((bank.targets[k].record+12,struct.pack(">I",spare)) for k in aliases)
    return Restore(sel,tuple(writes),aliases,spare)


def for_plan(bank, plan):
    restores = {}
    for k,ref in plan.items():
        if k not in bank.targets or "/" not in ref:
            continue
        donor,key = bank.resolve(ref)
        if key==k and getattr(donor,"is_stock",False) and not prox.compatible_route(bank,donor,donor.entries[key]):
            restores[k]=prepare(bank,donor,key)
    reserved = set()
    for key,change in restores.items():
        require(not set(change.aliases).intersection(plan),
                "Save the stock restore before editing its linked slots.")
        for selector in (change.selector,change.spare):
            if selector is not None:
                require(selector not in reserved,"Save these linked restores separately.")
                reserved.add(selector)
    if reserved:
        for k,ref in plan.items():
            if k not in bank.targets or k in restores:
                continue
            donor,key = bank.resolve(ref)
            entry = donor.entries[key]
            if hasattr(donor,"stream"):
                require(prox.tag(donor.stream,entry) not in reserved,
                        "This assignment uses a chain being restored. Save the restore first.")
    return restores

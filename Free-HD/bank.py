"""Offline assignments relative to an immutable snapshot of the opened HD image."""
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import hashlib
import json
import struct
import sys
from firmware import Container, PRODUCT, read_image, require, word
from phf_report import load_catalog
from stock import MODELS, stock_file
from firehawk_hd import Library, Trial
import prox
import factory_restore
from vetta import Vetta, IMAGES
import pre_space
import sections

APP = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
REFERENCE = load_catalog()
NAMES = tuple(row["model"] for row in REFERENCE[:30])
PRE = " Pre"
# Community HD500X 2.62 budget units, u/atheeleon • https://www.reddit.com/r/line6/s/naKC3X6fbV
FULL_COST = (19.7,20.3,18.3,12.3,21,21.1,21.1,21.2,20.1,21.1,18.6,17.8,20.5,20.1,20.4,
             20.8,20.8,20.4,20.4,19.1,20.2,19.6,21,18.9,19,19,20.9,21.6,20.8,20.6)
PRE_COST = (11.8,12.6,14.3,14.9,14.5,11.8,11.8,12,14,14.4,9.2,14.2,17.9,12,12.3,
            14.6,14.3,12.9,12.9,15,16.4,15.2,16.8,14.6,14.3,14.3,14.5,12.3,17.5,11.2)
DSP = dict(zip(NAMES + tuple(n + PRE for n in NAMES), FULL_COST + PRE_COST, strict=True))
SOURCES = {
    "Firehawk FX 1.30": ("Firehawk_FX_v1_30_00.tmf", "83853713851cf4cc96449d07dee11b6722b706ede4831020c765a26660c7cab0"),
    "Firehawk 1500 1.30": ("Firehawk_1500_v1_30_00.tmf", "571c94e8c41c856720bbb9ca54ea6ccb64badba1337002d2bd61215a23ef3f45"),
    "AMPLIFi TT 2.61": ("ToneMatchDesktop_v2_61_00.tmf", "0e646ccc838610857d94f9e795f6c68890310d14c6c89e2e91c35f43b26279f4"),
}


def pair_name(label,preamp):
    """A full model name can itself end in Pre, as in Brit JM Pre."""
    return label.removesuffix(PRE) if preamp else label


def discover(folders=None):
    """Prefer stock for startup, then use the first readable custom HD image."""
    if folders is None:
        folders = (APP, APP / "firmware", Path.home() / "Downloads")
    targets = {name: (stock_file(name), digest) for name, (_, digest) in MODELS.items()}
    targets.update(SOURCES)
    by_digest = {digest: name for name, (_, digest) in targets.items()}
    by_filename = {filename.casefold(): name for name, (filename, _) in targets.items()}
    found = {}
    custom = {}
    for folder in folders:
        try:
            candidates = sorted(
                (p for p in folder.iterdir() if p.name.lower().endswith(
                    (".phf", ".tmf", ".phf.offline", ".phf.free"))),
                key=lambda p: (p.name.casefold() not in by_filename, p.name.casefold()),
            )
        except OSError:
            continue
        for path in candidates:
            try:
                if path.is_symlink() or not path.is_file():
                    continue
                image = read_image(path)
                digest = hashlib.sha256(image).hexdigest()
                name = by_digest.get(digest)
                if name:
                    if by_filename.get(path.name.casefold(), name) == name:
                        found.setdefault(name,path)
                elif path.suffix.lower() != ".tmf":
                    device = Container.parse(image).device
                    if device in MODELS and device not in found and device not in custom:
                        Bank(device,path)
                        custom[device] = path
            except (OSError,ValueError):
                continue
    return {**custom, **found}


def unpack(image, device):
    container = Container.parse(image)
    require(container.device == device and device in PRODUCT, "Product mismatch")
    return container.unpack()


@dataclass(frozen=True)
class Entry:
    code: int
    start: int
    record: int
    end: int
    name: str
    capacity: int
    shared: bool

    @property
    def size(self):
        return self.end - self.record - 8


# IDs identify destinations even when their names, contents or directory order change.
FULL_IDS = (5,6,8,14,20,1,2,3,4,18,0,16,17,9,10,85,88,12,13,21,23,11,25,82,94,97,100,103,106,91)
SLOT_KEYS = {0x70000 + code + (27 if code < 32 else 1) * bool(suffix): name+suffix
             for code,name in zip(FULL_IDS,NAMES,strict=True) for suffix in ("",PRE)}
STOCK_SIZES = dict(zip(NAMES + tuple(n+PRE for n in NAMES), (
    5040,5424,5448,4032,5040,6128,6144,5448,5912,5840,4896,4264,6464,5984,6048,
    6456,6320,6016,6016,5312,5912,6464,5728,5200,5592,5672,6392,5776,6384,5320,
    3072,3504,3928,3568,3256,3952,3968,3488,3856,3984,3056,2928,4904,4072,4136,
    4224,3832,4296,4296,3880,4504,4728,4152,3680,3736,3744,4800,3776,4760,3248
), strict=True))


# Extra destinations occur in both measured 2.62 product directories.
# The firmware retains their original menu IDs and any device access rules.
EXTRA = {
    458861: (31, 3456),
    458863: (32, 4072),
    458865: (33, 5608),
    458867: (34, 7224),
    458869: (35, 7296),
    458871: (36, 6008),
    458873: (37, 3888),
    458875: (38, 6544),
    458877: (39, 5248),
    458879: (40, 4112),
    458881: (41, 3952),
    458883: (42, 2416),
    458884: (43, 1728),
    458885: (44, 1864),
    458886: (45, 4088),
    458887: (46, 4568),
    458888: (47, 1400),
    458889: (48, 5224),
    458890: (49, 3688),
    458891: (50, 1616),
    458862: (81, 2896),
    458864: (82, 3464),
    458866: (83, 3584),
    458868: (84, 5216),
    458870: (85, 5296),
    458872: (86, 4448),
    458874: (87, 3528),
    458876: (88, 5120),
    458878: (89, 3712),
    458880: (90, 2488),
    458882: (91, 2328),
}
for code,(num,size) in EXTRA.items():
    key = REFERENCE[num-1]["model"]
    SLOT_KEYS[code] = key
    STOCK_SIZES[key] = size

# Display and search labels for the original slots. These describe the
# catalog, not the compatibility of the records in an edited image.
# https://line6.com/support/topic/15490-bass-hd-model-pack-cant-see-the-amps/
PACK_FAMILY = {
    REFERENCE[n-1]["model"]: family
    for family, positions in (
        ("Metal", (33,36,38,43,44,45,46,47,48,49,83,86,88)),
        ("Vintage", (31,32,39,40,41,42,50,81,82,89,90,91)),
        ("Bass", (34,35,37,84,85,87)),
    ) for n in positions
}


def embedded_name(stream, start):
    raw = b"".join(stream[p:p+4][::-1] for p in range(start+48, start+80, 4))
    text = raw.split(b"\0", 1)[0].decode("utf-8", errors="replace")
    return "".join(c if c.isprintable() else "?" for c in text).strip() or "(unnamed)"


def read_directory(stream, *, fingerprints=None):
    # A rebuilt image can have extra data either side of the model section.
    candidates = []
    require(stream.count(b"L6TD") <= 256, "Too many candidate amp directories.")
    pos = stream.find(b"L6TD")
    while pos != -1 and pos+40 <= len(stream):
        count, offset, _, limit = struct.unpack_from(">4I", stream, pos+24)
        if 1 <= count <= 4096 and 40 <= offset and offset+16*count <= limit <= len(stream)-pos:
            candidates.append((pos, count, pos+offset, pos+limit))
            require(len(candidates) == 1, "Ambiguous amp directories.")
        pos = stream.find(b"L6TD", pos+4)
    require(candidates, "No compatible HD amp directory found.")
    base, count, directory, limit = candidates[0]
    floor = directory + count*16
    records = []
    for i in range(count):
        code, _, descriptor, data = struct.unpack_from(">4I", stream, directory+i*16)
        start, record = base+descriptor, base+data
        require(floor <= start <= limit-80 and floor <= record <= limit-8,
                f"Invalid offsets in directory entry {i+1}.")
        end = record + 8 + word(stream, record+4)
        require(record+8 <= end <= limit, f"Invalid record length in entry {i+1}.")
        records.append((code,start,record,end))

    # Other rows may share a descriptor or data. Never edit through an alias.
    occurrences = Counter(row[0] for row in records)
    entries = {}
    inventory = []
    hash_budget = len(stream)*2
    for index,(code,start,record,end) in enumerate(records):
        key = SLOT_KEYS.get(code)
        name = embedded_name(stream,start)
        if (fingerprints is not None and end-record <= hash_budget and occurrences[code] == 1 and start+80 <= record
                and word(stream,start) == code and stream[record:record+4] == b"6SMD" and end > record+8):
            fingerprints[code] = hashlib.sha256(memoryview(stream)[record:end]).hexdigest()
            hash_budget -= end-record
        if (occurrences[code] != 1 or start+80 > record or word(stream,start) != code
                or stream[record:record+4] != b"6SMD" or end == record+8):
            # A custom directory can include nonstandard rows alongside ordinary
            # HD amps. Keep them visible and account for their space, but do not
            # interpret their contents as interchangeable descriptors.
            key = None
        inventory.append((index+1, code, name, key))
        if key is None:
            continue
        boundary = limit
        shared = False
        for j,(_,h,r,e) in enumerate(records):
            if j == index:
                continue
            # Bound an opaque descriptor by its record, or at least its name area.
            for lo,hi in ((h,max(h+80,r)),(r,e)):
                if lo < end and hi > start:
                    shared = True
                if lo >= end:
                    boundary = min(boundary,lo)
        size = end-record-8
        capacity = size
        # Prior editor exports zero-fill smaller replacements. Reuse only the
        # original allocation, never alignment bytes or nonzero extensions.
        original_end = record+8+STOCK_SIZES[key]
        if end < original_end <= boundary and not any(stream[end:original_end]):
            capacity = STOCK_SIZES[key]
        entries[key] = Entry(code,start,record,end,name,capacity,shared)
    require(entries, "This image uses a different HD slot layout.")
    return entries, inventory


def read_bank(stream):
    return read_directory(stream)[0]


def write_new(path, payload):
    with path.open("xb") as f:
        try:
            f.write(payload)
            f.flush()
        except OSError:
            f.close()
            path.unlink(missing_ok=True)
            raise


class Bank:
    def __init__(self, device, path):
        self.source = Path(path)
        self.image = read_image(path)
        self.container = Container.parse(self.image)
        self.device = self.container.device
        require(self.device in PRODUCT, "Experimental format. No compatible HD editor for this product.")
        require(device is None or self.device == device, "Product mismatch")
        self.digest = hashlib.sha256(self.image).hexdigest()
        self.is_stock = self.digest == MODELS[self.device][1]
        self.stream = self.container.unpack()
        self.fingerprints = {}
        self.targets, self.inventory = read_directory(self.stream, fingerprints=self.fingerprints)
        # The source library and the destination view must see the same records.
        # DSP estimates and Firehawk trial support cover only a subset.
        self.entries = self.targets
        self.numbers = {k:n for n,_,_,k in self.inventory if k}
        self.section_error = ""
        try:
            self.blocks = sections.read_blocks(self.stream)
        except (ValueError,struct.error) as exc:
            self.blocks = {}
            self.section_error = str(exc)
        self.sources = {}
        self.route_checks = {}
        self.costs = {}
        references = {row["model"]:row["reference_sha256"] for row in REFERENCE}
        for key, entry in self.entries.items():
            if (entry.name in DSP and self.fingerprints.get(entry.code)
                    == references[entry.name]):
                self.costs[key] = DSP[entry.name]

    def add_source(self, bank):
        """Bind references to the file contents, even when two files have the same name."""
        if bank.digest != self.digest:
            old = self.sources.get(bank.digest)
            if isinstance(bank,Library) and isinstance(old,Library):
                for k,v in old.entries.items():
                    if v.tone:
                        bank.entries.setdefault(k,v)
                        bank.__dict__.pop('_pre',None)
            self.sources[bank.digest] = bank

    def reference(self, bank, key):
        return key if bank.digest == self.digest else f"{bank.digest}/{key}"

    def resolve(self, ref):
        require(isinstance(ref, str), "Choose an amp from a compatible HD image.")
        if ref.startswith(sections.REPAIR):
            key=ref[len(sections.REPAIR):]
            require(key in self.targets, "Invalid display slot.")
            return self,key
        digest, sep, key = ref.partition("/")
        if len(digest) == 64 and sep:
            bank = self.sources.get(digest)
            require(bank is not None, "Load the extraction firmware used by this project.")
        else:
            bank, key = self, ref
        if isinstance(bank,Library) and key.endswith(PRE):
            bank=bank.preamp_view()
        require(key in bank.entries or key in getattr(bank,"blocks",{}), "Choose a recognized model record.")
        return bank, key

    def matched_name(self, key):
        entry=self.targets[key]
        digest=self.fingerprints.get(entry.code)
        matches=[r["model"] for r in REFERENCE if digest and r["reference_sha256"]==digest]
        if len(matches)==1:
            return matches[0]
        trial=prox.recognized(self,entry,identify=True)
        return prox.NAMES[trial]+(PRE if key.endswith(PRE) else "") if trial else ""

    def label(self, ref):
        if ref.startswith(sections.REPAIR):
            return self.matched_name(ref[len(sections.REPAIR):])
        if ref in self.targets:
            return self.targets[ref].name
        bank, key = self.resolve(ref)
        if key in getattr(bank,"blocks",{}):
            return bank.blocks[key].name
        return bank.entries[key].name

    def issue(self, target, source, plan=None):
        if target in self.blocks:
            try:
                src,key=self.resolve(source)
            except ValueError as exc:
                return str(exc)
            if key not in getattr(src,"blocks",{}):
                return "Choose a cabinet or effect."
            return sections.issue(self.blocks[target],src.blocks[key])
        if target not in self.targets:
            return "Choose a slot in the target image."
        try:
            donor, key = self.resolve(source)
        except ValueError as exc:
            return str(exc)
        if source.startswith(sections.REPAIR):
            if target!=key or self.targets[key].shared or not self.matched_name(key):
                return "No unique matching model name."
            return ""
        if key not in donor.entries:
            return "Choose an amp."
        a, b = self.targets[target], donor.entries[key]
        if a.shared:
            return "Shared record. This slot is read-only."
        try:
            if isinstance(b,Trial):
                prox.check(self,target,a,b)
                if b.size>a.capacity:
                    pre_space.layout(self,{**(plan or {}),target:source})
                return ""
            if not prox.compatible_route(self,donor,b):
                if donor.is_stock and self.device==donor.device=="HD Pro X":
                    if target!=key:
                        return f"Restore {b.name} in its original slot {donor.numbers[key]:02} first."
                    factory_restore.prepare(self,donor,key)
                else:
                    return "These images use different processing chains. Choose the original model source."
        except ValueError as exc:
            return str(exc)
        if b.shared:
            return "Shared records cannot be used as extraction sources."
        if target.endswith(PRE) != key.endswith(PRE):
            return "Choose the same amp type."
        if b.size > a.capacity:
            return f"{b.size:,} B into {a.capacity:,} B · {b.size-a.capacity:,} bytes short."
        if b.record-b.start > a.record-a.start:
            return "This model's control layout is too large for the slot."
        return ""

    def validate(self, plan):
        require(type(plan) is dict, "Invalid assignments")
        for target, source in plan.items():
            problem = self.issue(target, source,plan)
            require(not problem, problem)
            require(target != source, "Remove redundant assignments.")
        factory_restore.for_plan(self,plan)
        prox.validate_plan(self,{k:v for k,v in plan.items() if k in self.targets and not v.startswith(sections.REPAIR)})

    def load(self, path, locate=None):
        require(path.stat().st_size < 524288, "Oversized project")
        doc = json.loads(path.read_text(encoding="utf-8"))
        require(type(doc) is dict and doc.get("device") == self.device and
                ((doc.get("format") == "pod-bank/1" and self.is_stock and doc.get("stock") == self.digest)
                 or (doc.get("format") in ("pod-bank/2","pod-bank/3") and doc.get("source_sha256") == self.digest)),
                "Open the exact source image used for this project first.")
        plan = doc.get("assignments")
        require(type(plan) is dict and plan.keys() <= (self.targets.keys() | self.blocks.keys()), "Invalid assignments")
        files = doc.get("extraction_files", {})
        require(type(files) is dict, "Invalid extraction file list.")
        pending = {}
        for ref in plan.values():
            require(isinstance(ref, str), "Invalid amp reference.")
            digest, sep, key = ref.partition("/")
            if len(digest) != 64 or not sep or digest in self.sources or digest in pending:
                continue
            name = files.get(digest)
            require(isinstance(name, str) and locate is not None, "Add the matching extraction firmware first.")
            # Projects never open arbitrary paths. Let the user locate missing inputs.
            choice = locate(Path(name).name)
            if not choice:
                return None
            if digest in {sha for title,(_,sha) in SOURCES.items() if title.startswith(("Firehawk","AMPLIFi"))}:
                bank = Library(Path(choice))
            elif digest in IMAGES:
                template = next((s for s in [*self.sources.values(), *pending.values()]
                                 if isinstance(s, Library) and not isinstance(s, Vetta)),None)
                if not template:
                    companion = locate("Firehawk 1.30 or AMPLIFi TT 2.61.tmf")
                    if not companion:
                        return None
                    template = Library(Path(companion),False)
                bank = Vetta(Path(choice),template)
            else:
                bank = Bank(None, Path(choice))
            require(bank.digest == digest, "This extraction file differs from the one used for the project.")
            pending[digest] = bank
        self.sources.update(pending)
        try:
            self.validate(plan)
        except ValueError:
            for digest in pending:
                del self.sources[digest]
            raise
        return plan

    def project(self, plan):
        self.validate(plan)
        files = {b.digest:b.source.name for b, _ in map(self.resolve, plan.values()) if b is not self}
        return dict(format="pod-bank/3" if files else "pod-bank/2", device=self.device,
                    extraction_files=files, source_sha256=self.digest,
                    source_filename=self.source.name,
                    assignments=dict(plan))

    def assemble(self, plan):
        self.validate(plan)
        require(plan, "Assign an amp before building.")
        require(read_image(self.source) == self.image, "Source file changed. Reopen it before building.")
        for digest in self.project(plan)["extraction_files"]:
            donor = self.sources[digest]
            require(read_image(donor.source) == donor.image,
                    f"{donor.source.name} changed. Add the original extraction file again.")
        need,shift=pre_space.layout(self,plan)
        if need:
            image,report = pre_space.assemble(self,plan,need,shift)
        else:
            image,report = self._write(plan)
        if self.device=="HD Pro X":
            from pro_integrity import finish
            return finish(self,image,report)
        return image,report

    def _write(self,plan):
        modified = bytearray(self.stream)
        restores = factory_restore.for_plan(self,plan)
        for restore in restores.values():
            restore.write(modified)
        for target, source in plan.items():
            donor, key = self.resolve(source)
            if target in self.blocks:
                sections.write_block(modified,self.blocks[target],donor,donor.blocks[key])
                continue
            dst, src = self.targets[target], donor.entries[key]
            if source.startswith(sections.REPAIR):
                modified[dst.start+48:dst.start+80]=sections.encode_name(self.label(source))
                continue
            if isinstance(src,Trial):
                if src.tone:
                    require(hashlib.sha256(read_image(src.tone)).hexdigest()==src.tone_hash,
                            "POD Farm tone changed. Reopen the library.")
                prox.write_trial(self, modified,target,dst,src)
                continue
            # Keep the target menu ID. Read each donor from its immutable snapshot.
            descriptor = donor.stream[src.start+4:src.record]
            blob = descriptor.ljust(dst.record-dst.start-4,b"\0")+donor.stream[src.record:src.end]
            end = dst.record+8+max(dst.size,src.size)
            modified[dst.start+4:end] = blob.ljust(end-dst.start-4, b"\0")
        result = self.container.replace(modified)
        after = unpack(result, self.device)
        require(after == modified, "Container round trip failed")
        actual = read_bank(after)
        require(actual.keys() == self.targets.keys(), "Slot layout changed during export.")
        reversed_stream = bytearray(after)
        changes = []
        blocks=sections.verify_blocks(self,plan,after,reversed_stream,changes)
        for name, dst in self.targets.items():
            if name not in plan:
                require(actual[name].code==dst.code and actual[name].name==dst.name,"Unrelated slot changed.")
                continue
            donor, key = self.resolve(plan.get(name, name))
            src = donor.entries[key]
            entry = actual[name]
            expected=self.label(plan[name])
            sections.verify_name(after,entry,expected)
            if plan[name].startswith(sections.REPAIR):
                reversed_stream[dst.start+48:dst.start+80]=self.stream[dst.start+48:dst.start+80]
                changes.append(dict(slot=name,previous_amp=dst.name,amp=expected,label_only=True))
                continue
            if isinstance(src, Trial):
                info = prox.verify_trial(self,after,reversed_stream,name,dst,entry,src)
                changes.append(dict(slot=name,previous_amp=dst.name,amp=src.name,
                                    donor_file=donor.source.name, donor_sha256=donor.digest,
                                    donor_slot=key,**info))
                continue
            require((entry.start, entry.record, entry.code) == (dst.start, dst.record, dst.code)
                    and entry.name == src.name and entry.size == src.size
                    and after[entry.start+4:entry.record] ==
                        donor.stream[src.start+4:src.record].ljust(dst.record-dst.start-4,b"\0")
                    and after[entry.record:entry.end] == donor.stream[src.record:src.end]
                    and not any(after[entry.end:dst.end]), f"Readback failed for {name}")
            if name in plan:
                end = max(entry.end,dst.end)
                reversed_stream[dst.start+4:end] = self.stream[dst.start+4:end]
                changes.append(dict(slot=name, previous_amp=dst.name, amp=src.name,
                                    donor_file=donor.source.name, donor_sha256=donor.digest,
                                    donor_slot=key,
                                    parameter_bytes=src.size, padding_bytes=dst.capacity-src.size))
                if name in restores:
                    changes[-1].update(restores[name].verify(self,after,reversed_stream))
        require(reversed_stream == self.stream, "Unexpected change outside the selected slots")
        report = self.project(plan)
        report["panel_names"] = {f"{e.code:08X}":e.name for e in (*actual.values(),*blocks.values())}
        report.update(changes=changes, output_sha256=hashlib.sha256(result).hexdigest(),
                      file_scope="Main PHF only. Only the container lengths, payload checksum and compressed payload may change. No USB firmware file is written.",
                      checks=f"{len(actual)+len(blocks)} records reread. Verified names and IDs for each edit.",
                      status="Offline experiment only. Device acceptance, DSP limits and audio untested.")
        return result, report

    def export(self, plan, target, *, approve=None):
        from local_save import write_files
        require(target.name.lower().endswith((".phf.offline",".phf")), "Choose a .phf or .phf.offline file.")
        if plan:
            image, report = self.assemble(plan)
        else:
            require(read_image(self.source)==self.image,"Target changed. Reopen it first.")
            image,report=self.image,self.project(plan)
            report.update(changes=[],output_sha256=self.digest,checks="Exact copy without changes.")
        if self.device=="HD Pro X":
            from pro_lcd import audit
            if not plan:
                from pro_integrity import inspect
                report["internal_checks"] = inspect(self.stream)
            report["amp_edit_lcd"] = audit(self,plan,image)
        side = Path(str(target) + ".json")
        if not write_files({side:json.dumps(report, indent=2).encode(),target:image},approve):
            return None
        return report

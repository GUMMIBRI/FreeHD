"""Source-aware browsing and content identity for the amp picker."""
from collections import Counter
from dataclasses import dataclass
import hashlib
import re

from bank import pair_name, Bank, PRE, PACK_FAMILY
from firehawk_hd import END
from tmf_names import NATIVE
from vetta import Vetta
import prox

ALL = "All models"
SORTS = ("Source order", "Name", "Genre", "Smallest first", "Largest first")
STYLES = {
    "Acoustic": "acoust|acust|piezo|tube pre|instrument pre",
    "Bass": "svt|bass head|flip top|g cougar|silverface bass|bassman 300",
    "Metal": "deity|criminal|panama|diamond|p-ball|f-ball|angel|uber|insane|recto|tread|electrik|elektrik|epic|doom|big bottom|lunatic|spinal|chunk|agro|aggro|metal|smash|5150",
    "Hard rock": "brit gain|j-?800|j-?900|j-?2000|2204|x-tc|solo 100 (?!clean)|hi g|maha|purge|throttle|chemical|octone|fuzz|variac|xtc|jcm|crunch|shiva|connor|p-75",
    "Jazz / clean": "jazz|clean|double|sparkle|zen master|hiway|mood|lux|vibro|rivet|blackface|motorway",
    "Blues / country": "tweed|gibtone|twang|b-man|bayou|super o|mini|two-tone|wishbook|silver 12",
    "Rock": "brit|class a|plexi|match|divide|citrus|a30|ac30|ac-30|fawn|boutique|jts",
}


def genre(name):
    return next((g for g,pattern in STYLES.items() if re.search(pattern,name,re.I)), "Other")


def digest(data):
    return hashlib.sha256(data).digest()


def identity(origin,key):
    """Ignore slot numbers and file paths. Keep controls and the active DSP route."""
    if not isinstance(origin,Bank):
        item = origin.library.entries[key]
        return digest(item.data[8:] + item.route)
    cache = origin.__dict__.setdefault("_amp_identities",{})
    if key not in cache:
        entry = origin.entries[key]
        data = origin.stream[entry.record+8:entry.end]
        token = digest(data)
        if origin.device == "HD Pro X":
            try:
                positions,size,expected = prox.copies(origin.stream,prox.tag(origin.stream,entry))
                a,b = (origin.stream[p:p+size] for p in positions)
                stop = next((n+12 for n in range(0,len(a),12) if a[n:n+12]==END),0)
                if a==b and hashlib.sha256(a).hexdigest()==expected:
                    token = digest(data)
                elif stop and a[:stop] == b[:stop]:
                    token = digest(data[8:]+a[:stop])
                else:
                    token = digest(data+a+b)
            except ValueError:
                pass
        cache[key] = token
    return cache[key]


def model_set(sources):
    """Identify playable amp data independent of labels, search, source or active slot."""
    found = set()
    for src in sources:
        if isinstance(src,Bank):
            for key in src.entries:
                found.add((key.endswith(PRE),identity(src,key)))
        elif src.library:
            for _,key in src.choices:
                if key and key not in NATIVE:
                    found.add((False,identity(src,key)))
    return found


@dataclass
class Choice:
    origin: object
    key: str
    name: str
    label: str
    search: str
    size: int
    ref: str
    status: str
    issue: str
    cost: str = "—"
    source: str = ""
    token: object = None

    def sort_key(self,order):
        name = self.name.casefold()
        if order == "Source order":
            return ()
        if order == "Genre":
            return genre(self.name), name
        if order in SORTS[3:]:
            return self.size is None, (self.size or 0)*(1 if order==SORTS[3] else -1), name
        return name,


def collect(editor,origin):
    suffix = editor.suffix
    target = editor.slot+suffix
    bank = editor.bank
    if isinstance(origin,Bank):
        for key,entry in origin.entries.items():
            if key.endswith(PRE) != bool(suffix):
                continue
            number = origin.numbers[key]
            name = pair_name(entry.name,key.endswith(PRE))
            label = entry.name
            if key in PACK_FAMILY:
                label += "   ·   HD "+PACK_FAMILY[key]
            if editor.technical.get():
                label += f"   ·   {number:02}"
            ref = bank.reference(origin,key)
            issue = editor.problem(target,ref)
            excess = entry.size-bank.targets[target].capacity if target in bank.targets else 0
            status = ("Current" if editor.plan.get(target,target)==ref else
                      f"+{excess:,} B" if excess>0 else "Other slot" if issue else "Fits")
            cost = f"{origin.costs[key]:.1f}" if bank.device=="HD500X" and key in origin.costs else "—"
            token = identity(origin,key)
            if editor.view_mode=="Both" and key+PRE in origin.entries:
                token = token,identity(origin,key+PRE)
            yield Choice(origin,key.removesuffix(PRE),name,label,f"{label} {number:02}",
                         entry.size,ref,status,issue,cost,origin.device,token)
        return
    lib = origin.library
    aliases = {"DeitySon":"herbert", "Line6ModernHiGain":"x88r soldano",
               "MississippiCriminal":"5150 ii", "BomberXTC":"ecstasy", "AngelPBall":"powerball",
               "DeityLead":"vh4", "DeityCrunch":"vh4", "VettaJ800":"j800 jcm800"}
    for name,key in origin.choices or [(n,None) for n in origin.names]:
        text = f"{name} {key or ''} {aliases.get(key,'')} {origin.title}"
        if not key:
            yield Choice(origin,None,name,name,text,None,None,"Name only","No conversion",source=origin.title)
            continue
        if key in NATIVE:
            hd = editor.hd_source()
            nk = NATIVE[key]+suffix
            if not hd or nk not in hd.targets:
                yield Choice(origin,key,name,name,text,None,None,"Need HD file","Import a stock POD image.",source=origin.title)
                continue
            ref = bank.reference(hd,nk)
            issue = editor.problem(target,ref)
            token = identity(hd,nk)
            if editor.view_mode=="Both" and nk+PRE in hd.entries:
                token = token,identity(hd,nk+PRE)
            yield Choice(origin,key,name,name,text,hd.entries[nk].size,ref,
                         "HD / size" if issue else "HD match",issue,source=origin.title,token=token)
            continue
        trial = lib.entries[key]
        ref = bank.reference(lib,key+suffix)
        issue = editor.problem(target,ref)
        dest = editor.slot+PRE
        repack = ((suffix or editor.view_mode=="Both") and dest in bank.targets
                  and trial.size>bank.targets[dest].capacity)
        status = ("Pro X only" if bank.device!="HD Pro X" else "Other slot" if issue else
                  "Repack" if repack else "Grid trial" if trial.grids else "Trial")
        if isinstance(lib,Vetta):
            text += " "+lib.labels[key]
            if status=="Trial":
                status = "Vetta trial" if key.startswith("Vetta") else "TMF match"
        label = name+" · Farm controls" if trial.tone else name
        token = identity(origin,key)
        if editor.view_mode=="Both":
            token = token,token
        size = trial.size
        if not suffix and not issue and target in bank.targets:
            from prox import prepare
            size = prepare(bank,target,bank.targets[target],trial)[2].size
        yield Choice(origin,key,name,label,text,size,ref,status,issue,source=origin.title,token=token)


def unique(rows, device=None, query=""):
    groups = {}
    for row in rows:
        token = row.token or ("name",re.sub(r"^\d{4} ","",row.name.casefold()))
        groups.setdefault(token,[]).append(row)
    chosen = []
    for copies in groups.values():
        # Prefer an assignable donor, then the current selection, then a native source.
        best = min(copies,key=lambda r:(bool(r.issue),query not in r.name.casefold(),r.status!="Current",
                                        not isinstance(r.origin,Bank),r.source=="POD Farm",
                                        isinstance(r.origin,Bank) and r.origin.device!=device,
                                        isinstance(r.origin,Bank) and not r.origin.is_stock,
                                        isinstance(getattr(r.origin,"library",None),Vetta)))
        best.search = " ".join(dict.fromkeys(r.search+" "+r.source for r in copies))
        best.source = " / ".join(dict.fromkeys(r.source for r in copies))
        chosen.append(best)
    counts = Counter(r.label.casefold() for r in chosen)
    for r in chosen:
        if counts[r.label.casefold()] > 1:
            if isinstance(r.origin,Bank):
                tag = "HD" if r.origin.is_stock else "HD "+r.origin.digest[:5]
            else:
                tag = "Vetta" if isinstance(r.origin.library,Vetta) else "TMF"
            r.label += "  ·  "+tag
        yield r

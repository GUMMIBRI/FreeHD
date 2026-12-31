"""One local collection for Free HD's NAM Lab, Tone Library and DT builder."""
from pathlib import Path
import struct
import sys

if not getattr(sys,"frozen",False):
    sys.path.append(str(Path(__file__).resolve().parents[1]/"DT-Studio"))
import nam_library as library
from nam_record import FAVORITES, capture, build

SUFFIXES=(".nam",".fhmodel")
NOON=(5,)*6


def store(path,points=None,*,expected=None):
    """Keep named versions intact. A raw import never resets the owner's calibration."""
    raw,name,_,_=capture(path)
    digest=library.digest(raw)
    same=[(key,row) for key,row in library.entries().items() if row["capture"]==digest]
    if same and points is None:
        library.read(same[0][0])
        return same[0][0],False
    if points is None:points=NOON
    model=build(path,points)
    if expected is not None and expected!=model:
        raise ValueError("The selected capture has changed.")
    token=library.digest(model)
    for key,row in same:
        if row["model"]==token and not row["input_trim_db"] and not row.get("output_trim_db"):
            library.read(key)
            return key,False
    title=same[0][1]["name"] if same else (name or Path(path).stem)[:48]
    key=library.save(path,title,points,0)
    library.read(key)
    return key,True


def restore(path,paths):
    """Only pair an exported simulation with an original that regenerates it exactly."""
    if path.stat().st_size!=6336:
        raise ValueError("Expected a 6,336 byte Free HD model.")
    data=path.read_bytes()
    if len(data)!=6336 or struct.unpack_from(">4I",data)!=(0x41325034,2,1871,48000):
        raise ValueError("Unrecognized Free HD model.")
    points=[round(v*10/32768,1) for v in struct.unpack(">6I",data[-24:])]
    for source in paths:
        try:
            model=build(source,points)
        except (OSError,ValueError,KeyError,TypeError,AttributeError,IndexError,OverflowError,RecursionError):
            continue
        if data==model:
            return store(source,points,expected=data)
    raise ValueError("Include its original .nam capture so Free HD can verify and edit the model.")


def add(paths):
    """Accept a mixed selection in either order. No full-drive scanning."""
    paths=[Path(p) for p in paths]
    originals=[p for p in paths if p.suffix.lower()==".nam"]
    exports=[p for p in paths if p.suffix.lower()==".fhmodel"]
    found={}
    failures=[]
    candidates=[]
    if exports:
        candidates=list(dict.fromkeys([*originals,*sorted((library.ROOT/"Captures").glob("*.nam")),
                                        *sorted(FAVORITES.rglob("*.nam"))]))
    for path in originals+exports:
        try:
            key,new=store(path) if path.suffix.lower()==".nam" else restore(path,candidates)
            found[key]=found.get(key,False) or new
        except (OSError,ValueError,KeyError,TypeError,AttributeError,IndexError,OverflowError,RecursionError) as exc:
            failures.append(f"{path.name} — {exc}")
    return found,failures

"""Offline Vetta 2.50 control curves on a verified TMF processing template."""
import hashlib
import math
from pathlib import Path
import re
import struct

from firmware import require, read_image
from firehawk_hd import Library, Trial, encode, words
from tmf_names import VERSIONS

IMAGES = {
    "7d91747e326e18d47b9d2a74217382abab8ceb34901062552d6b8c45466b9b03": "Combo",
    "c87a9396e3c92f13407a56b0eb67cbc9d33ad785e23f106be2ae8271d60437a2": "HD",
}
VARIANTS = {"VettaJ800": "Vetta Brit J-800", "VettaDiamond": "Vetta Cali Diamond Plate"}
# Physical record order including the no-amp record.
KEYS = """Line6Clean Line6Sparkle Line6Twang Line6Bayou Line6JTS_45 Line6ClassADrive
Line6Mood Line6SpinalPuppet Line6Throttle Line6ChemicalX Line6Purge Line6Insane
Line6Octone Line6AcousticAmp1 Line6AcousticAmp2 ZenMaster SmallTweed TweedBMan
TinyTweed BlackfaceLux DoubleVerb MiniDouble GibtoneExpo TwoTone Hiway100
BritPlexi45 BritPlexiLead100 BritPlexiBass100 BritPlexiJumpLead BritPlexiVariac
BritPlexiLead200 VettaJ800 BritJMPre MatchChief MatchD30 TreadplateDual
VettaDiamond CaliCrunch JazzClean WishbookSilver12 Solo100Head SuperO SuperOThunder
ClassA15 ClassA30TopBoost L6TubePreamp BomberUber BomberXTC AngelPBall -
Line6VariaxAcoustic Line6SuperClean Line6SuperSparkle Line6SparkleClean Line6Crunch
Line6Smash Line6Fuzz Line6ChnkChnk Line6BigBottom Line6Recto Line6Lunatic Line6Argo
Connor50 DeityCrunch DeityLead DeitySon BlackfaceVibro DoubleShow SilverfaceBass
BritGainSilverJ BritGainJ900Clean BritGainJ900Dist BritGainJ2000 MississippiCriminal
CitrusD30 Line6ModernHiGain Line6Boutique1 ClassA30Fawn BritGain18 BritGainJ2000_2""".split()


# Catalog matches from Line 6 Edit using TMF processing.
HD147 = """Line6Clean Line6SuperClean_HD_147 Line6SuperSparkle Line6MoodHD147
Line6Purge Line6Crunch Line6Smash Line6SpinalPuppet Line6BigBottom Line6Recto
Line6Argo Line6Insane_HD_147 Line6Octone BomberXTC BomberUber Connor50 DeityLead
DeitySon TweedBMan TinyTweed BlackfaceLux DoubleVerb BritPlexi45 BritPlexiLead100
BritGainJ800 BritGainSilverJ BritGainJ2000 TreadplateDual CaliDiamondPlate
MississippiCriminal JazzClean ClassA30TopBoost""".split()


def hd147_catalog(template,variants_only):
    from catalogs import Catalog
    keys = [k for k in HD147 if not variants_only or "147" in k]
    pairs = tuple((template.entries[k].name,k) for k in keys)
    return Catalog("HD147",template.source,tuple(n for n,_ in pairs),template,pairs)


def decode(raw):
    require(not raw.lstrip().lower().startswith((b'<!doctype', b'<html')),
            "This SYX is a saved web page. Choose the downloaded Vetta firmware file.")
    require(hashlib.sha256(raw).hexdigest() in IMAGES, "Choose original Vetta HD or Combo 2.50 firmware in SYX format.")
    packets = re.findall(rb'\xf0\x00\x01\x0c\x03[\x00-\x7f]+\xf7', raw)
    require(len(packets) == 675 and b''.join(packets) == raw, "Incomplete Vetta transfer.")
    out = bytearray()
    for msg in packets[1:-1]:
        count = int(msg[6:11].hex()[1::2], 16)
        address = int(msg[11:17].hex()[1::2], 16)
        require(msg[5] == 127 and address == 0x8000 + len(out) and
                count * 16 == (len(msg)-18)*7, "Unexpected Vetta packet.")
        for i in range(17, len(msg)-1, 8):
            value = 0
            for x in msg[i:i+8]:
                value = (value << 7) | x
            out.extend(value.to_bytes(7, "big"))
    require(out[-14:] == (sum(out[:-14]).to_bytes(4, "big")+bytes(3))*2, "Vetta checksum differs.")
    return out


def curves(data, offset):
    count, slots = struct.unpack_from(">II", data, offset+32)
    require(slots == 16, "Unexpected Vetta amp.")
    p = offset+40
    result = {}
    for _ in range(count):
        fmt, node, port = struct.unpack_from(">3H", data, p)
        length, size, skip = {0:(9,32,12), 1:(19,60,12), 4:(27,72,18)}[fmt]
        points = struct.unpack_from(f">{length}H", data, p+skip)
        if fmt == 4:
            points = tuple(v+0x900 if v else 0 for v in points)
        elif fmt == 1 and node != 15:
            points = (0,)+points[:18]
        result[node+1,port] = points
        p += size
    return result


def variant(data, key, template):
    """Transfer measured controls only. Keep the TMF fixed settings and stage graph."""
    j800 = key == "VettaJ800"
    base = "BritPlexiJumpLead" if j800 else "CaliDiamondPlate"
    ops, settings, tables = template.graphs[base]
    tables = dict(tables)
    values = curves(data, 0x855e0 if j800 else 0x87a18)
    require(values.keys() == tables.keys(), "Different Vetta control layout.")
    changes = []
    for dest, points in values.items():
        desc, original = tables[dest]
        if dest == (16,1):
            # Vetta stores linear level and drive surfaces. Preserve the POD's
            # independent channel volume. Only the J-800 has a distinct gain law.
            if j800:
                linear = [struct.unpack(">f", struct.pack(">I", v << 16))[0] for v in points]
                db = [round(20 * math.log10(linear[8] * x), 2) for x in linear[9:18]]
                require(all(-60 <= x <= 0 for x in db), "Unexpected Vetta level.")
                tables[dest] = desc, words(struct.pack(">9f", *db))
            continue
        require(len(points)==len(original), "Vetta control dimensions differ.")
        updated = list(original)
        for i, (v, old) in enumerate(zip(points,original)):
            if v != old >> 16:
                changes.append((dest,i))
                updated[i] = v << 16
        tables[dest] = desc, tuple(updated)
    require(changes == ([((3,2),23)] if j800 else [((10,2),i) for i in (20,23,26)]),
            "Unexpected Vetta control values.")
    payload, route = encode(ops,settings,tables)
    return Trial(VARIANTS[key],payload,route,len(settings),len(tables),
                 sum(len(pts) for _,pts in tables.values()))


class Vetta(Library):
    def __init__(self,path,template):
        self.source = Path(path)
        self.image = raw = read_image(path)
        data = decode(raw)
        require(template and template.title in VERSIONS,
                "Import Firehawk 1.30 or AMPLIFi TT 2.61 first for the processing templates.")
        self.digest = hashlib.sha256(raw).hexdigest()
        self.title = "Vetta " + IMAGES[self.digest] + " 2.50"
        self.template = template
        self.native = {}
        self.farm_key = None
        self.entries = {}
        self.labels = {}
        starts = [p for p in range(0x7a000,0x98be0,4)
                  if data[p+36:p+40] == b"\x00\x00\x00\x10"
                  and 0 < int.from_bytes(data[p+32:p+36],"big") < 100
                  and re.fullmatch(rb'[ -~][ -~\x00]{31}',data[p:p+32])]
        require(len(starts) == len(KEYS), "Incomplete Vetta amp directory.")
        for p,key in zip(starts,KEYS):
            if key == "-":
                continue
            self.labels[key] = " ".join(data[p:p+32].replace(b"\0",b" ").decode().split())
            self.entries[key] = variant(data,key,template) if key in VARIANTS else template.entries[key]

    def catalog(self):
        from catalogs import Catalog
        pairs = tuple(sorted(((e.name,k) for k,e in self.entries.items()),
                             key=lambda x:(x[1] not in VARIANTS,x[0].casefold())))
        return Catalog(self.title,self.source,tuple(n for n,k in pairs),self,pairs)

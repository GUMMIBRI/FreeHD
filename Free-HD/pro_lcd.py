"""P26 2.62 amp-edit text. Read display data from the user's PHF, never execute it."""
from collections import Counter
from firmware import require, word


def little(data):
    result = bytearray(len(data))
    require(len(data)%4==0,"Expected word-aligned display data.")
    for i in range(4):
        result[i::4] = data[3-i::4]
    return bytes(result)


def font_and_directory(stream):
    # Resolve the UI pointers separately in both copies. Unsupported layouts
    # retain ordinary editing and inspection without an assumed LCD font.
    from patch_book import sections
    parts = sections(stream)
    require(all(i in parts for i in (0,1,13)), "Missing Pro X UI or directory.")
    data = parts[13]
    require(data[:4]==b"L6TD", "Unknown Pro X directory.")
    fonts = []
    for image in (parts[0],parts[1]):
        base = word(image,0x30)-0x48
        # The Amp Edit call uses descriptor + 48, compact font 2.
        require(little(image[0x2d8:0x2e0])==bytes.fromhex("3a68303231210820")
                and little(image[0x5f954:0x5f958])==bytes.fromhex("8a688018")
                and word(image,0x5f904)==0x80600000,
                "Unrecognized Amp Edit screen.")
        count = word(image,word(image,0x5f90c)-base)
        table = word(image,word(image,0x5f908)-base)
        require((count,table)==(24,28), "Unknown amp lookup layout.")
        font = word(image,0x5d660)-base
        require(font==word(image,0xf32c)-base and 0<=font<=len(image)-7*94,
                "Unknown compact font.")
        fonts.append(little(image[font:font+660])[:94*7])
    require(fonts[0]==fonts[1], "The two UI fonts differ.")
    return fonts[0],data


def columns(font,name):
    """Displayed pixels by column, bit 7 at the top, before the y offset."""
    result = bytearray()
    for ch in name:
        n = ord(ch)
        if 97<=n<=122:
            n -= 32
        require(32<=n<=125, "Outside the Pro X character set.")
        offset = (n-32)*7
        width = font[offset]
        require(0<width<=6, "Unknown glyph width.")
        result.extend(font[offset+1:offset+1+width])
    return bytes(result)


def corrections(bank,plan):
    from sections import REPAIR
    return {key:REPAIR+key for key,e in bank.targets.items()
            if key not in plan and not e.shared and (name:=bank.matched_name(key)) and name!=e.name}


def audit(bank,plan,image):
    """Follow amp IDs in the actual output. Do not assume directory order or use a sidecar."""
    from firmware import Container
    from sections import panel_field
    stream = Container.parse(image).unpack() if plan else bank.stream
    try:
        font,data = font_and_directory(stream)
    except ValueError as exc:
        return {"available":False,"reason":str(exc)}
    count,table = word(data,24),word(data,28)
    require(count<=4096 and table+16*count<=len(data),"Invalid LCD directory.")
    offsets = {}
    counts = Counter()
    for i in range(count):
        row = table+16*i
        code = word(data,row)
        counts[code]+=1
        offsets[code] = word(data,row+8)
    widths = {}
    unverified = []
    for key,e in bank.entries.items():
        desc = offsets.get(e.code)
        label = bank.label(plan.get(key,key))
        try:
            require(counts[e.code]==1 and desc is not None and desc+80<=len(data)
                    and word(data,desc)==e.code, "Missing or ambiguous model ID.")
            raw = panel_field(data,desc)
            require(b"\0" in raw and raw.partition(b"\0")[0]==label.encode("utf8"),
                    "Display label does not match the exported name.")
            pixels = columns(font,label)
            require(0<len(pixels)<=128, "Label exceeds the display width.")
        except ValueError as exc:
            if key in plan:
                raise ValueError(f"LCD check failed for {key}. {exc}") from exc
            unverified.append(f"{e.code:08X}")
            continue
        widths[f"{e.code:08X}"] = len(pixels)
    return {"available":True,"screen":"Amp Edit","widths_px":widths,
            "unverified_ids":unverified,"hardware_tested":False}

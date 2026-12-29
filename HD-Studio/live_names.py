"""Run the installed Line 6 editor with an isolated, PHF-specific English label file."""
from collections import Counter
from dataclasses import dataclass
import csv
import ctypes
import hashlib
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

from firmware import require

EDIT = {"HD Pro X": ("POD HD Pro X Edit","TPSE"), "HD500X": ("POD HD500X Edit","T5SE")}
LANG = "PODX4Edit.lang"
# Keys in the 2.27 MDLS language group. The order of its entries is different
# from the PHF directory, including J-45, P-75 and the full vs. Pre variants.
KEYS = {0x70000+int(k,16):v for k,v in (pair.split("=") for pair in """
00=aPMN 01=aTBN 02=aBBN 03=aBLN 04=aLVN 05=aBDN 06=aDVN 08=aH1N 09=aPNN 0a=aPJN
0b=aCTN 0c=aBNN 0d=aBPN 0e=aSON 10=aA1N 11=aA3N 12=aD9N 14=aG1N 15=aBJN 17=aBUN
19=aAFN 1b=aPMP 1c=aTBP 1d=aBBP 1e=aBLP 1f=aLVP 20=aBDP 21=aDVP 23=aH1P 24=aPNP
25=aPJP 26=aCTP 27=aBNP 28=aBPP 29=aSOO 2b=aA1P 2c=aA3P 2d=aD9P 2f=aG1P 30=aBJP
32=aBUP 34=aAFP 52=aLRN 53=aLRP 55=aMPL 56=aMPP 58=aMPB 59=aMBP 5b=aAFT 5c=aATP
5e=aSCL 5f=aSCP 61=aSCR 62=aSRP 64=aSOD 65=aSOP 67=aL6D 68=aLDP 6a=aL6E 6b=aLEP
6d=aSTW 6e=aSTP 6f=aJRV 70=aJRP 71=aPVP 72=aPPP 73=aSVB 74=aSBP 75=aSVN 76=aSNP
77=aMAH 78=aMAP 79=aC80 7a=aC8P 7b=aB22 7c=aB2P 7d=aO80 7e=aO8P 7f=aFWB 80=aFBP
81=aFWN 82=aFNP 83=aBPT 84=aOCT 85=aINS 86=aBGB 87=aVCP 88=aPRG 89=aAGR 8a=aSMS
8b=aACO
""".split())}


def installation(device):
    name,_ = EDIT[device]
    for key in ("ProgramFiles(x86)","ProgramFiles"):
        if os.environ.get(key):
            folder = Path(os.environ[key])/"Line6"/name
            if (folder/(name+".exe")).is_file():
                return folder
    raise ValueError(f"Install {name} 2.27 to use Live USB.")


def labels(profile):
    counts = Counter(row.name.casefold() for row in profile.rows)
    names = {}
    for code,key in KEYS.items():
        row = profile.amps.get(code)
        require(row is not None,f"Cannot identify a unique amp for {code:08X}. Check the selected PHF.")
        label = row.name
        if counts[label.casefold()]>1:
            label += f" [{row.number:02}]"
        names[key] = label
    require(len(set(names.values()))==len(names),"Ambiguous displayed names.")
    return names


def render(profile,template):
    """Only replace the English amp strings and app title, preserving the rest byte for byte."""
    template = template.decode("utf-8")
    names = labels(profile)
    names.update(getattr(profile,"fx_labels",{}))
    name,title = EDIT[profile.device]
    def group(raw,group_id,changes):
        section = re.compile(r'<L6StringGroup\s+ID="'+group_id+r'"[^>]*>.*?</L6StringGroup>',re.S)
        parts = list(section.finditer(raw))
        require(len(parts)==1,"Missing or ambiguous group in "+LANG)
        part = parts[0]
        found = Counter()
        def replace(m):
            key = m[2]
            if key not in changes:
                return m[0]
            found[key] += 1
            return m[1]+escape(changes[key],{'"':"&quot;"})+'"'
        result = re.sub(r'(<L6StringEntry\s+ID="([^"]+)"\s+eng=")[^"]*"',replace,part[0])
        require(found==Counter(changes.keys()),"Unrecognized model keys in the installed editor.")
        return raw[:part.start()]+result+raw[part.end():]
    raw = group(template,"MDLS",names)
    raw = group(raw,"BASE",{title:f"{name}  |  Free HD  {profile.digest[:8]}"})
    result = raw.encode('utf-8')
    xml = ET.fromstring(result)
    check = {r.get('ID'):r.get('eng') for r in xml.find(".//L6StringGroup[@ID='MDLS']")}
    require(all(check.get(k)==v for k,v in names.items()),"Language file verification failed.")
    return result


@dataclass(frozen=True)
class Session:
    executable: Path
    language: Path
    fingerprint: str


def stage(profile,cache=None):
    name,_ = EDIT[profile.device]
    src = installation(profile.device)
    exe = name+".exe"
    lang = render(profile,(src/"res"/LANG).read_bytes())
    files = {exe:(src/exe).read_bytes(),"res/App.imb":(src/"res"/"App.imb").read_bytes(),
             "res/"+LANG:lang}
    digest = hashlib.sha256(b"".join(hashlib.sha256(x).digest() for x in files.values())).hexdigest()
    parent = Path(cache) if cache else Path(os.environ["LOCALAPPDATA"])/"Free HD"/"Live"
    parent.mkdir(exist_ok=True,parents=True)
    parent = parent.resolve(strict=True)  # expand Windows short paths before checking children
    target = parent/(name+" - "+digest[:16])
    if not target.exists():
        with tempfile.TemporaryDirectory(dir=parent) as temp:
            work = Path(temp)/"session"
            (work/"res").mkdir(parents=True)
            for path,raw in files.items():
                (work/path).write_bytes(raw)
            work.rename(target)
    for folder,expected in ((target,{exe,"res"}),(target/"res",{"App.imb",LANG})):
        require(folder.resolve()==folder.absolute() and {p.name for p in folder.iterdir()}==expected,
                "Unexpected contents in the live editor directory. "+str(folder))
    for path,raw in files.items():
        file = target/path
        require(file.resolve()==file.absolute() and file.read_bytes()==raw,"Local editor verification failed. "+path)
    return Session(target/exe,target/"res"/LANG,digest)


def running(executable):
    tasklist = Path(os.environ["SystemRoot"])/"System32"/"tasklist.exe"
    result = subprocess.run([str(tasklist),"/FI","IMAGENAME eq "+executable,"/FO","CSV","/NH"],
            creationflags=subprocess.CREATE_NO_WINDOW,capture_output=True,timeout=5,check=True)
    return any(row and row[0].casefold()==executable.casefold()
               for row in csv.reader(io.StringIO(result.stdout.decode("mbcs","replace"))))


def launch(profile):
    executable = EDIT[profile.device][0]+".exe"
    require(not running(executable),"Close the current "+EDIT[profile.device][0]+" window first. Save any edits you want to keep.")
    require(not running(EDIT[profile.device][0]+"_patched.exe"),"The custom editor is running. Save your work in that window and close it before opening another live session.")
    if running("Line 6 Monkey.exe"):
        raise ValueError("Line 6 Monkey is open. Finish any update, close Monkey, then click Live USB again.")
    session = stage(profile)
    frozen = getattr(sys,"frozen",False)
    if frozen:
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    try:
        return subprocess.Popen([str(session.executable)],cwd=str(session.executable.parent))
    finally:
        if frozen:
            ctypes.windll.kernel32.SetDllDirectoryW(sys._MEIPASS)


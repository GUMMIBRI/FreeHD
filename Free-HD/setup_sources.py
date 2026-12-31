"""Read selected local Line 6 setup resources without running an installer."""
from pathlib import Path, PureWindowsPath
import os
import re
import subprocess
import threading
import zipfile
import zlib

ARCHIVES=(".exe",".zip",".7z",".msi")
MAX=32*1024*1024
TOTAL=160*1024*1024
MISSING="No compatible HD Edit artwork or POD Farm / GearBox model packages found. Try the installed folder."

def seven(path,action,options,member,limit):
    tools=[Path(os.environ[k])/"7-Zip"/"7z.exe" for k in ("ProgramFiles","ProgramFiles(x86)") if os.environ.get(k)]
    exe=next((p for p in tools if p.is_file()),None)
    if not exe:raise ValueError("Installer import needs 7-Zip. Choose an installed folder or ZIP instead.")
    cmd=[str(exe),action,"-bd","-y","-sccUTF-8",*options,"--",str(path.resolve()),member]
    with subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                          creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0)) as proc:
        timer=threading.Timer(20,proc.kill)
        timer.daemon=True
        timer.start()
        try:
            data=proc.stdout.read(limit+1)
            if len(data)>limit:
                proc.kill()
                raise ValueError("Archive member exceeds the import limit.")
            if proc.wait()!=0:raise ValueError("7-Zip could not read this installer. Try its installed folder.")
            return data
        finally:
            timer.cancel()
            if proc.poll() is None:proc.kill()

def wanted(name,art):
    path=PureWindowsPath(name)
    if path.root or path.drive or '..' in path.parts:return False
    if not re.fullmatch(r"[\w .(){}$\\/-]{1,350}",name):return False
    if art:return path.name.casefold()=="app.imb"
    return (path.suffix.lower() in (".ast",".astwx") and
            re.fullmatch(r"[\w .()-]{1,80}",path.name) and
            path.name.casefold() not in {"gp_app.ast","gp_dll.ast","tw_app.ast"})

def members(path,art=False):
    """Return basenames and contents only. No archive directory is extracted."""
    path=Path(path)
    if not path.is_file() or path.stat().st_size>1024**3:
        raise ValueError("Choose a local installer up to 1 GB.")
    total=0
    def selected(names):
        found=[n for n in names if wanted(n,art)]
        if len(found)>64 or len(set(found))!=len(found):raise ValueError("Ambiguous archive contents.")
        return found
    if path.suffix.lower()==".zip":
        try:
            with zipfile.ZipFile(path) as archive:
                for n in selected(archive.namelist()):
                    if archive.getinfo(n).file_size>min(MAX,TOTAL-total):raise ValueError("Package too large.")
                    with archive.open(n) as stream:data=stream.read(MAX+1)
                    total+=len(data)
                    if len(data)>MAX or total>TOTAL:raise ValueError("Too much package data.")
                    yield PureWindowsPath(n).name,data
        except (RuntimeError,zipfile.BadZipFile,EOFError,zlib.error) as e:
            raise ValueError("Cannot read that ZIP. Choose a complete, unencrypted archive.") from e
    else:
        listing=seven(path,"l",["-ba","-slt","-r"],"App.imb" if art else "*.ast*",2**20)
        names=[s[7:] for s in listing.decode('utf-8','replace').splitlines() if s.startswith("Path = ")]
        for n in selected(names):
            data=seven(path,"x",["-so","-spd"],n,min(MAX,TOTAL-total))
            total+=len(data)
            yield PureWindowsPath(n).name,data

def model_packages(path,folder):
    """Only valid, locally readable resources enter the existing catalog parser."""
    from model_archive import package_rows
    from firmware import word
    count=0
    kinds=set()
    for name,data in members(path):
        if len(data)<12 or data[:4]!=b'FORM' or data[8:12]!=b'L6RB':continue
        if word(data,4)!=len(data)-8:continue
        if not any(package_rows(data)):continue
        suffix=Path(name).suffix.lower()
        target=folder/(Path(name).stem.strip(" .")+suffix)
        if not target.stem or PureWindowsPath(target.name).is_reserved():continue
        if target.exists():
            if target.read_bytes()!=data:raise ValueError("Conflicting model packages. Import them separately.")
            continue
        with target.open("xb") as output:output.write(data)
        kinds.add("GearBox" if suffix==".ast" else "POD Farm")
        count+=1
    if not count:raise ValueError(MISSING)
    return " / ".join(sorted(kinds))

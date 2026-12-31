"""Optional, local-only gear illustrations for the Live Editor."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import struct
import tkinter as tk
from tkinter import filedialog

from local_save import write_files
from setup_sources import ARCHIVES, members
from studio_ui import label, button, PANEL, BG, EDGE, MINT, SOFT, INK, AMBER, FONT

# Identical local resource tables in the two tested 2.27 installations.
# The indices below are illustrations, never model IDs or firmware positions.
DIGEST="f79369b4359a48c9843ab1833d126c3f80bba089e765d3190a92a74428301e1a"
SIZE=25650798
CAB_IDS=(93,100,101,103,105,106,107,109,117,118,119,125,144,145,146,147,148)
PAGES={"amp":tuple(n for n in range(92,144) if n not in CAB_IDS),
       "cab":CAB_IDS,"fx":tuple(n for n in range(149,269) if n not in (178,179))}
# Visual suggestions. Unknown names deliberately get the drawn Free HD gear.
DEFAULTS={
    "amp":{
        95:"Angel F-Ball",96:"BF Double Nrm|BF Double Vib",99:"Tweed B-Man Brt|Tweed B-Man Nrm",
        104:"Divide 9/15",110:"Treadplate",113:"BF 'Lux Nrm|BF 'Lux Vib",
        115:"Brit J-45 Nrm|Brit J-45 Brt",121:"Plexi Lead 100 Nrm|Plexi Lead 100 Brt",
        122:"Brit P-75 Brt|Brit P-75 Nrm",123:"Line 6 Doom",124:"Line 6 Epic",
        126:"A30 Fawn Nrm|A30 Fawn Brt",128:"Aggro",129:"Big Bottom",
        130:"Black Panel Pete",131:"Brit 2204",132:"G Cougar 800",
        133:"Insane",134:"Jazz Rivet",135:"Mahadeva",136:"Octone",137:"Mandarin 80",
        138:"Purge",139:"PV Panama",140:"Small Tweed",141:"Smash",142:"SVT Brt|SVT Nrm",
        143:"Variac'ed Plexi"},
    "cab":{93:"412 XXL V-30",100:"112 Celest 12-H",101:"410 Tweed",106:"6x9 Super O",
           117:"412 Greenback 25",144:"1x8 Tweed",145:"2x12 Jazz Rivet",146:"810 SV Beast",147:"410 Rhino"},
    "fx":{158:"Auto-Volume Echo",163:"Bass Octaver",165:"Blue Comp",166:"Blue Comp Treb",
          168:"Boost Comp",169:"Analog Chorus",170:"Fuzz Pi",171:"Buzz Saw",
          185:"Dual Phaser",186:"Facial Fuzz",188:"Tape Echo",189:"Tape Echo Dry",
          190:"Tube Echo",191:"Tube Echo Dry",192:"Analog Echo",195:"Volume Pedal",
          200:"Graphic EQ",210:"Room|Hall|Chamber|Plate|Spring|Cave|Ducking|Echo|Octo|Tile|'63 Spring|Particle Verb",
          211:"Rotary Drm/Hrn",223:"Script Phase",227:"Pitch Glide",228:"Pitch Vibrato",
          233:"FX Loop",234:"Seeker",249:"Sweep Echo",250:"Sweep Echo Dry",255:"Tube Comp",
          257:"Screamer",261:"Red Comp",262:"Overdrive",265:"Voice Box",266:"Chrome Custom"}
}

def key(kind,name):
    name=name.strip().casefold()
    if kind=="amp":
        name=re.sub(r"^(?:19|20)\d\ds? +","",name)
        name=re.sub(r"^line 6 +","",name)
        name=re.sub(r" +pre(?:amp)?$","",name)
    return kind+":"+name

AUTO={key(kind,n):num for kind,mapping in DEFAULTS.items() for num,names in mapping.items() for n in names.split("|")}

FACES={key("amp",name):"ap"+file+".png" for name,file in {
    "Mississippi Criminal":"criminal","Angel P-Ball":"angelpball","Bomber X-TC":"bomberxtc",
    "Deity Lead":"deitylead","Deity Crunch":"deitycrunch","Deity's Son":"deitysson",
    "Bomber Uber":"bomberuber","Chunk Chunk":"l6chunkchunk","Lunatic":"lunatic",
    "Brit Gain J-900 Dist":"britj900dst","Brit Gain J-900 Clean":"britj900cln",
    "Brit Gain J-2000":"britj2000","Brit J-2000 #2":"britj2000_2",
    "Brit JM Pre":"jmp1","Brit JM":"jmp1","Cali Diamond Plate":"diamondplate",
    "Throttle":"l6throttle","Modern Hi Gain":"l6modernhign","Modern High Gain":"l6modernhign",
    "Match D-30":"dc30","Tiny Tweed":"tinytweed","Mood":"mood","Hiway 100":"hiway100",
    "Class A-15":"ac15","Class A-30 Fawn":"fawn","Gibtone 185":"gibtoneexpo",
}.items()}

def faceplates(data):
    from catalogs import chunks
    if data[:4]!=b"FORM" or data[8:12]!=b"L6RB" or int.from_bytes(data[4:8],"big")!=len(data)-8:return
    for kind,start,end in chunks(data,12,len(data)):
        if kind!=b"LIST" or data[start:start+4]!=b"RESD":continue
        for tag,a,b in chunks(data,start+4,end):
            if tag!=b"RESI" or not 108<=b-a<=1048576:continue
            name=data[a+4:a+68].rstrip(b" \0").decode("ascii","replace").lower()
            if name not in FACES.values():continue
            blob=data[a+84:b]
            if blob.startswith(b"\x89PNG\r\n\x1a\n") and struct.unpack_from(">II",blob,16)==(655,157):
                yield name,blob

def gearbox_pics(path):
    from catalogs import ROOT
    from firmware import read_image
    pictures={}
    if path and path.is_file():
        try:
            for name,data in members(path):
                if name.endswith(".ast"):pictures.update(faceplates(data))
        except (ValueError,OSError):pass
    for folder in (ROOT/"L6TWXG/data/resdl",ROOT/"L6TWXG/data/res"):
        for f in folder.glob("*.ast"):
            if f.name.casefold().endswith("_app.ast"):continue
            try:
                for name,raw in faceplates(read_image(f)):pictures.setdefault(name,raw)
            except (OSError,ValueError):continue
    return pictures

def installed():
    for env in ("ProgramFiles(x86)","ProgramFiles"):
        folder=os.environ.get(env)
        if folder:
            for app in ("POD HD Pro X Edit","POD HD500X Edit"):
                yield Path(folder)/"Line6"/app/"res"/"App.imb"

class Bundle:
    def __init__(self,path):
        path=Path(path)
        if path.name.casefold() in ("pod hd pro x edit.exe","pod hd500x edit.exe"):
            path=path.parent
        if path.is_dir():
            candidates=[path/"App.imb",path/"res/App.imb",path/"POD HD Pro X Edit/res/App.imb",path/"POD HD500X Edit/res/App.imb"]
            path=next((f for f in candidates if f.is_file()),path)
        if path.suffix.casefold() in ARCHIVES:
            raw=next((b for _,b in members(path,art=True) if len(b)==SIZE and hashlib.sha256(b).hexdigest()==DIGEST),None)
            if raw is None:raise ValueError("No supported artwork found. For POD Farm or GearBox, use Add to library.")
        else:
            if path.name.casefold()!="app.imb" or not path.is_file() or path.stat().st_size!=SIZE:
                raise ValueError("Choose an HD Edit 2.27 installation, its res folder or its installer.")
            with path.open('rb') as f:
                raw=f.read(SIZE+1)
        if hashlib.sha256(raw).hexdigest()!=DIGEST:
            raise ValueError("Unknown artwork layout. Free HD kept your existing graphics.")
        self.path=path
        self.raw=raw
        table,count=struct.unpack_from(">II",raw,4)
        self.images={}
        for n in range(count):
            code,start,length=struct.unpack_from(">III",raw,table+n*20)
            self.images[code-65536]=(start,length)
        self.cache={}

    def photo(self,master,num,w,h,data=None):
        size=(num,int(w),int(h))
        if size not in self.cache:
            if data is None:
                start,length=self.images[num]
                data=self.raw[start:start+length]
            try:
                from PIL import Image, ImageTk
            except ImportError:
                import math
                image=tk.PhotoImage(master=master,data=data,format="png")
                pic=image.subsample(max(1,math.ceil(max(image.width()/w,image.height()/h))))
            else:
                with Image.open(io.BytesIO(data),formats=["PNG"]) as image:
                    image.thumbnail(size[1:],Image.Resampling.LANCZOS)
                    pic=ImageTk.PhotoImage(image,master=master)
            if len(self.cache)>=180:
                self.cache.pop(next(iter(self.cache)))
            self.cache[size]=pic
        return self.cache[size]

class Artwork:
    def __init__(self,live,parent,folder):
        self.live=live
        self.prefs=Path(folder)/"gear-art.json" if folder else None
        self.bundle=None
        self.path=None
        self.gearbox=None
        self.faces=None
        self.picks={}
        self.enabled=False
        self.window=None
        bar=tk.Frame(parent,bg=BG,padx=2,pady=2)
        bar.pack(side="right",padx=3)
        self.buttons=[]
        for title,fn in (("Stock",lambda:self.choose(False)),("Imported",lambda:self.choose(True)),("…",self.gallery)):
            b=tk.Button(bar,text=title,command=fn,font=(FONT,9,"bold"),bg=BG,fg=SOFT,
                        bd=0,padx=9,pady=3,relief="flat",cursor="hand2",
                        activebackground=MINT,activeforeground=BG)
            b.pack(side="left")
            self.buttons.append(b)
        if self.prefs and self.prefs.is_file():
            try:
                settings=json.loads(self.prefs.read_text("utf8"))
                self.path=Path(settings["source"]) if settings.get("source") else None
                self.gearbox=Path(settings["gearbox"]) if settings.get("gearbox") else None
                for k,v in settings.get("picks",{}).items():
                    if type(v) is int and (v==0 or v in PAGES.get(k.partition(':')[0],())):
                        self.picks[k]=v
                if settings.get("imported"):
                    self.find()
                    self.enabled=self.bundle is not None
            except (OSError,TypeError,ValueError,AttributeError):
                pass
        self.style()

    def find(self):
        if self.bundle:return True
        for path in ([self.path] if self.path else [])+list(installed()):
            try:self.bundle=Bundle(path)
            except (OSError,ValueError):continue
            return True
        return False

    def browse(self,folder=False):
        if folder:
            path=filedialog.askdirectory(parent=self.live.root,title="Choose the HD Edit application or res folder",mustexist=True)
        else:
            path=filedialog.askopenfilename(parent=self.live.root,title="Choose HD Edit 2.27 installer or App.imb",
                            filetypes=[("HD Edit artwork or installer","*.imb *.exe *.zip *.7z *.msi")])
        if not path:return False
        try:self.bundle=Bundle(path)
        except (OSError,ValueError) as exc:
            self.live.status.config(text=str(exc),fg=AMBER)
            return False
        self.path=self.bundle.path
        return True

    def source(self):
        menu=tk.Menu(self.live.root,tearoff=False)
        def pick(folder):
            if self.browse(folder):self.choose(True)
        menu.add_command(label="HD Edit folder…",command=lambda:pick(True))
        menu.add_command(label="HD Edit installer or App.imb…",command=lambda:pick(False))
        b=self.buttons[-1]
        try:menu.tk_popup(b.winfo_rootx(),b.winfo_rooty()+b.winfo_height())
        finally:menu.grab_release()

    def style(self):
        for n,b in enumerate(self.buttons):
            selected=n==int(self.enabled)
            b.configure(bg=MINT if selected else BG,fg=BG if selected else SOFT)

    def save(self):
        if not self.prefs:return
        try:
            self.prefs.parent.mkdir(parents=True,exist_ok=True)
            data=json.dumps(dict(imported=self.enabled,source=str(self.path or ""),gearbox=str(self.gearbox or ""),picks=self.picks),sort_keys=True)
            write_files({self.prefs:data.encode()},approve=lambda _:True)
        except (OSError,ValueError):
            self.live.status.config(text="Artwork changed for this session. Could not save the preference.",fg=AMBER)

    def choose(self,enabled):
        if enabled and not self.find():
            self.source()
            return False
        self.enabled=enabled
        self.style()
        self.live.grid.draw()
        msg=("Using local HD Edit pictures. Choose a block and click … to change its picture." if enabled
             else "Using Free HD artwork. Drag pedals to move them between paths.")
        self.live.status.config(text=msg,fg=SOFT)
        self.save()
        return True

    def number(self,kind,name):
        k=key(kind,name)
        return self.picks.get(k,AUTO.get(k,0)) if self.enabled else 0

    def draw(self,c,kind,name,x,y,w,h):
        num=self.number(kind,name)
        if not self.enabled or not self.bundle or w<15 or h<15:return False
        data=None
        k=key(kind,name)
        if not num and k not in self.picks and k in FACES:
            if self.faces is None:self.faces=gearbox_pics(self.gearbox)
            num=FACES[k]
            data=self.faces.get(num)
            if not data:return False
        if not num:return False
        try:pic=self.bundle.photo(c,num,w,h,data)
        except (KeyError,OSError,ValueError,tk.TclError):return False
        c.art_photos.append(pic)
        c.create_image(x,y,image=pic)
        return True

    def gallery(self):
        if self.window and self.window.winfo_exists():
            self.window.lift()
            return
        r,i=self.live.rig,self.live.active
        if not r or r.code(i) not in r.entries:
            self.live.status.config(text="Select a loaded amp, cab or effect to choose its picture.",fg=AMBER)
            return
        if not self.find():return self.source()
        name=r.name(i)
        kind="amp" if i<2 else "cab" if i<4 else "fx"
        k=key(kind,name)
        ids=PAGES[kind]
        current=self.picks.get(k,AUTO.get(k,0))
        size=18
        win=self.window=tk.Toplevel(self.live.root,bg=BG,padx=15,pady=12)
        win.title("Choose artwork")
        win.transient(self.live.root)
        win.resizable(False,False)
        label(win,name,INK,15,True).pack(fill="x")
        label(win,"Choose a picture for this model. Automatic follows its name in your firmware.",SOFT,10).pack(fill="x",pady=(2,10))
        grid=tk.Frame(win,bg=PANEL)
        grid.pack(fill="both",expand=True)
        foot=tk.Frame(win,bg=BG)
        foot.pack(fill="x",pady=(12,0))
        def select(num):
            if num is None:self.picks.pop(k,None)
            else:self.picks[k]=num
            win.destroy()
            self.choose(True)
        button(foot,"Automatic",lambda:select(None)).pack(side="left")
        button(foot,"Use stock",lambda:select(0)).pack(side="left",padx=6)
        button(foot,"Source…",lambda:(win.destroy(),self.source())).pack(side="left")
        nxt=button(foot,"Next",lambda:page(index+1))
        nxt.pack(side="right")
        count=label(foot,"",SOFT)
        count.pack(side="right",padx=10)
        prev=button(foot,"Previous",lambda:page(index-1))
        prev.pack(side="right")
        index=0
        def page(n):
            nonlocal index
            index=n
            for child in grid.winfo_children():child.destroy()
            for j in range(size):
                pos=n*size+j
                cell=tk.Frame(grid,width=110,height=86,bg=PANEL,highlightthickness=2,highlightbackground=PANEL)
                cell.grid(row=j//6,column=j%6)
                cell.pack_propagate(False)
                if pos>=len(ids):continue
                num=ids[pos]
                if num==current:cell.config(highlightbackground=MINT)
                pic=self.bundle.photo(win,num,98,70)
                pick=tk.Button(cell,image=pic,bd=0,bg=BG,activebackground=EDGE,cursor="hand2",
                               command=lambda v=num:select(v))
                pick.image=pic
                pick.pack(fill="both",expand=True)
            count.config(text=f"{n+1} / {(len(ids)+size-1)//size}")
            prev.config(state="normal" if n else "disabled")
            nxt.config(state="normal" if (n+1)*size<len(ids) else "disabled")
        page(ids.index(current)//size if current in ids else 0)
        win.update_idletasks()
        win.geometry(f"+{max(0,self.live.root.winfo_rootx()+(self.live.root.winfo_width()-win.winfo_reqwidth())//2)}+{max(0,self.live.root.winfo_rooty()+60)}")
        win.bind("<Escape>",lambda e:win.destroy())
        win.focus_set()
        win.grab_set()

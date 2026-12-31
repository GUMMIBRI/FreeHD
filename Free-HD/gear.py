"""Original Tk rack controls and patch-grid artwork."""
import math
import re
import tkinter as tk
from rig_data import offset,LANES,EMPTY,LOOP
from studio_ui import BG,INK,SOFT,PANEL,MINT,AMBER,FONT

PALETTE={5:("#b83d51","DYN"),7:("#1966ac","DELAY"),8:("#0a898d","MOD"),
         9:("#824bb3","VERB"),10:("#d4551b","DIST"),11:("#555f72","WAH"),
         12:("#73767b","VOL"),13:("#596067","LOOP"),14:("#b73476","PITCH"),
         15:("#988021","FILTER"),17:("#49658c","EQ")}

def shade(color,d):
    return "#"+"".join(f"{min(255,max(0,int(color[i:i+2],16)+d)):02x}" for i in (1,3,5))

def rect(c,x,y,w,h,fill,outline="",width=1):
    c.create_rectangle(x,y,x+w,y+h,fill=fill,outline=outline,width=width)

def disc(c,x,y,r,fill,line=""):
    c.create_oval(x-r,y-r,x+r,y+r,fill=fill,outline=line)

def lettering(c,x,y,text,size,color,weight="bold",face=FONT):
    c.create_text(x,y,text=text,font=(face,-size,weight),fill=color)

def screw(c,x,y):
    disc(c,x,y,2,"#949699","#46474b")
    c.create_line(x-1,y+1,x+1,y-1,fill="#25272a")

def dial(c,x,y,r,v):
    disc(c,x,y+1,r+1,"#101114")
    disc(c,x,y,r,"#48494c","#89898c")
    disc(c,x,y,r-1,"#202226")
    a=math.radians(225-v*270)
    c.create_line(x+math.cos(a)*r*.25,y-math.sin(a)*r*.25,
                  x+math.cos(a)*r,y-math.sin(a)*r,fill="#fff0cc",width=2 if r>7 else 1)

def pedal(c,x,y,group,name,on):
    tint,title=PALETTE.get(group,("#46515c","FX"))
    if group==10 and ("drive" in name.lower() or name=="Screamer"):
        tint,title="#218747","OD"
    elif group==10 and "fuzz" in name.lower():
        tint,title="#ab3942","FUZZ"
    if name=="Empty":
        rect(c,x-21,y+3,42,59,"#1c2228","#43494f")
        lettering(c,x,y+32,"+",20,"#88939c","normal")
        return
    if group in (11,12):
        # Expression pedals have a treadle instead of a stomp switch.
        rect(c,x-17,y+4,36,60,"#0b0d10")
        rect(c,x-17,y,34,60,"#8c939c" if group==11 else "#3e4851","#c2c2b9")
        rect(c,x-14,y+3,28,51,"#14181d","#252931")
        for a in range(6,53,4):
            c.create_line(x-12,y+a,x+12,y+a,fill="#475058")
        rect(c,x-14,y+20,28,15,"#202733")
        lettering(c,x,y+27,title,9,INK)
        disc(c,x,y+57,2,"#ffda63" if on else "#292524")
        return
    rect(c,x-21,y+5,46,60,"#0c0e11")
    rect(c,x-26,y+32,52,7,"#b0aba2","#171717")
    rect(c,x-22,y,44,61,shade(tint,-25),"#111419")
    rect(c,x-21,y+1,42,56,tint,shade(tint,47))
    if group==17:
        for j,n in enumerate((12,9,6,11,7)):
            dx=x-14+j*7
            rect(c,dx-1,y+4,2,12,"#152635")
            rect(c,dx-2,y+n,5,2,"#e1edf7")
    else:
        for a in (-12,0,12):
            dial(c,x+a,y+10,4,.52+a/58)
    lettering(c,x,y+24,title,10,"white")
    rect(c,x-17,y+32,34,21,shade(tint,-31),shade(tint,42))
    for v in range(35,52,4):
        c.create_line(x-14,y+v,x+14,y+v,fill=shade(tint,-45))
    disc(c,x,y+43,6,"#202226")
    disc(c,x,y+42,5,"#aeb0ab","#f3ebd7")
    disc(c,x,y+41,3,"#e4e5df")
    disc(c,x+14,y+32,3,"#ffda63" if on else "#422c23","#492616")

def head(c,x,y,w,channel,name,on):
    if name=="No amp":
        rect(c,x,y,w,61,"#1c2125","#51565b")
        lettering(c,x+w/2,y+30,"+ AMP",11,"#c1c9ce")
        return
    model=name.casefold()
    panel,rim="#bba077","#e6c98e"
    if any(v in model for v in ("deity","panama","insane","criminal","angel","uber","tread","p-ball","octone")):
        panel,rim="#848c93","#c7cbd0"
    elif any(v in model for v in ("tweed","fawn","class a","gibtone")):
        panel,rim="#b57a46","#ffc689"
    rect(c,x+2,y+4,w,62,"#0e0f11")
    rect(c,x,y,w,62,"#191919","#64605b")
    rect(c,x+5,y+6,w-10,27,"#272629","#8e8063")
    for yy in range(8,33,3):
        c.create_line(x+6,y+yy,x+w-5,y+yy,fill="#1a1b1c")
    lettering(c,x+w/2,y+19,name,12 if len(name)<=w/6.6 else 10,"#fff0ca")
    rect(c,x+6,y+36,w-12,20,panel,rim)
    lettering(c,x+18,y+46,channel,12,"#211e18")
    for n in range(6):
        dial(c,x+36+(w-68)*n/5,y+46,5,.38+.06*n)
    disc(c,x+w-17,y+46,4,"#ff6140" if on else "#451b14","#382523")
    for a in (3,w-3):
        screw(c,x+a,y+3)
        screw(c,x+a,y+59)

def cabinet(c,x,y,w,name,full_name):
    rect(c,x+2,y+4,w,62,"#090a0b")
    rect(c,x,y,w,62,"#19181a","#837c6e")
    rect(c,x+5,y+5,w-10,52,"#332f2c","#a39b87")
    count=speaker_count(full_name)
    cols,rows=min(2,count),max(1,count//2)
    radius=min((w-12)/(cols*2)-2,24/rows-1,19)
    for a in range(cols):
        for b in range(rows):
            dx=x+w/2+(a-(cols-1)/2)*(w-10)*.49
            dy=y+31+(b-(rows-1)/2)*49/rows
            disc(c,dx,dy,radius,"#161719","#595650")
            disc(c,dx,dy,radius*.45,"#26272b")
    for yy in range(8,57,4):
        c.create_line(x+6,y+yy,x+w-5,y+yy,fill="#403c36")
    for xx in range(7,int(w)-5,5):
        c.create_line(x+xx,y+6,x+xx,y+57,fill="#342f2b")
    rect(c,x+w/2-13,y+7,26,10,"#b49d75")
    lettering(c,x+w/2,y+12,str(count)+"×",9,"#1f1f1f")
    lettering(c,x+w/2,y+77,name,10,"#efe6d5")

def speaker_count(name):
    code=re.match(r"([1248])(?:x|×)?(?:8|10|12|15|18)\b",name,re.I)
    return int(code[1]) if code else 1

class Grid(tk.Canvas):
    """Draw paths from the routing in the tone, rather than a fixed pedal order."""
    def __init__(self,master,live):
        super().__init__(master,bg="#16191e",height=258,highlightthickness=0,cursor="hand2")
        self.live=live
        self.boxes={}
        self.targets={}
        self.start=None
        self.bind("<Configure>",lambda e:self.draw())
        self.bind("<ButtonPress-1>",self.press)
        self.bind("<B1-Motion>",self.motion)
        self.bind("<ButtonRelease-1>",self.release)

    def hit(self,event):
        return next((i for i,(a,b,x,y) in self.boxes.items() if a<=event.x<x and b<=event.y<y),None)

    def target(self,event):
        return next((i for i,(a,b,x,y) in self.targets.items() if a<=event.x<x and b<=event.y<y),None)

    def press(self,event):
        self.start=self.hit(event)
        self.anchor=(event.x,event.y)

    def motion(self,event):
        if self.start is None or self.start<2:
            return
        self.delete("pointer")
        key=self.target(event)
        box=self.targets.get(key) or self.boxes.get(self.hit(event))
        if box:
            self.create_rectangle(*box,outline="#75ebce",width=2,tags="pointer")
        x=max(93,min(self.winfo_width()-93,event.x))
        y=max(16,event.y-20)
        self.create_rectangle(x-88,y-12,x+88,y+12,fill="#121519",outline="#edb467",tags="pointer")
        self.create_text(x,y,text=self.live.rig.name(self.start),font=(FONT,-12,"bold"),fill="#ffe197",tags="pointer")

    def release(self,event):
        self.delete("pointer")
        r=self.live.rig
        if not r:
            return
        source,dest=self.start,self.hit(event)
        zone=self.target(event)
        self.start=None
        if source is None:
            if zone is not None:
                self.live.route_to(zone)
            return
        if source==dest:
            self.live.select(source)
            return
        if zone is not None and source>=2:
            self.live.route_to(zone,source)
            return
        if source>=4 and dest is not None:
            if dest>=4:
                self.live.run(lambda:r.move(source,dest))
            else:
                self.live.run(lambda:r.move_lane(source,dest+1))
        if source in (2,3) and dest in (2,3):
            if self.live.run(r.swap_cabs) is not False:
                source=dest
        self.live.select(source)

    def draw(self):
        self.delete("all")
        self.art_photos=[]
        self.boxes.clear()
        self.targets.clear()
        r=self.live.rig
        if not r or self.winfo_width()<150:
            return
        w=self.winfo_width()
        lanes=[[] for i in range(6)]
        for i in r.order():
            lane=r.data[offset(i)+5]
            if lane>=6:
                lettering(self,w/2,100,"This file uses unknown routing. Choose a different preset.",13,"#ffd6a1")
                return
            lanes[lane].append(i)
        # Allow all eight FX to live on any single lane without overlapping the heads.
        before=max(len(lanes[1]),len(lanes[2]))
        after=max(len(lanes[3]),len(lanes[4]))
        count=len(lanes[0])+before+after+len(lanes[5])
        pitch=min(108,(w-305)/max(1,count))
        center=w-pitch*count-90
        aw=min(200,center*.60)
        cw=min(135,center*.40)
        left=30+len(lanes[0])*pitch
        right=w-36-len(lanes[5])*pitch
        hx=left+before*pitch+12+(center-aw-cw)/2
        cx=hx+aw+6
        for y in range(0,219,3):
            rect(self,0,y,w,3,shade("#20242a",int(4*math.cos(y/25))))
        for x in (5,w-6):
            screw(self,x,5)
            screw(self,x,212)
        for y in (51,156):
            self.create_line(left,103,left,y,right,y,right,103,fill="#877862",width=2)
        self.create_line(12,103,left,103,fill="#b99767",width=2)
        self.create_line(right,103,w-10,103,fill="#b99767",width=2,arrow=tk.LAST)
        for x,caption in ((left,"SPLIT"),(right,"MIX")):
            rect(self,x-18,92,36,22,"#101316","#8d7d63")
            lettering(self,x,103,caption,10,"#ffcd83")
        lettering(self,16,79,"IN",10,"#c7bda8")
        lettering(self,w-17,79,"OUT",10,"#c7bda8")
        for i,y in enumerate((51,156)):
            self.boxes[i]=(hx,y-44,hx+aw,y+52)
            self.boxes[i+2]=(cx,y-44,cx+cw,y+52)
            on=r.data[offset(i)+8]==1 and r.code(i)!=EMPTY[i]
            title=r.name(i)
            if len(title)*5.5>aw-10:
                title=title[:max(5,int((aw-16)/5.5))]+"…"
            if self.live.art.draw(self,"amp",r.name(i),hx+aw/2,y-10,aw-9,60):
                lettering(self,hx+aw/2,y+25,title,11,INK if on else SOFT)
                disc(self,hx+9,y-34,3,"#ffbd56" if on else "#555960")
            else:
                head(self,hx+3,y-36,aw-6,"AB"[i],title,on)
            kind="PRE " if r.preamp(r.code(i)) else "AMP "
            lettering(self,hx+aw/2,y+40,kind+"AB"[i]+("  •  OFF" if not on else ""),11,"#f6c988")
            if r.cabs_off or r.code(i+2)==EMPTY[i+2]:
                rect(self,cx+3,y-36,cw-6,61,"#1c2125","#51565b")
                lettering(self,cx+cw/2,y-6,"BYPASS" if r.cabs_off else "+ CAB",11,"#c1c9ce")
                lettering(self,cx+cw/2,y+40,"CAB "+"AB"[i],10,"#bcc6ce")
            else:
                cabname=r.name(i+2)
                limit=int((cw-4)/5.6)
                short=cabname if len(cabname)<=limit else cabname[:limit-1]+"…"
                if self.live.art.draw(self,"cab",cabname,cx+cw/2,y-5,cw-8,69):
                    lettering(self,cx+cw/2,y+40,short,10,"#efe6d5")
                else:
                    cabinet(self,cx+3,y-36,cw-6,short,cabname)
        for lane,items in enumerate(lanes):
            y=(103,51,156,51,156,103)[lane]
            start=(21,left+5,left+5,right-5-pitch*len(items),right-5-pitch*len(items),right+9)[lane]
            for n,i in enumerate(items):
                x=start+pitch*(n+.5)
                name=r.name(i)
                on=r.data[offset(i)+8]==1
                loop=r.code(i)==LOOP
                self.boxes[i]=(x-pitch/2+1,y-46,x+pitch/2-1,y+55)
                if self.live.art.draw(self,"fx",name,x,y-5,min(pitch-7,72),60):
                    disc(self,x+min(22,pitch/2-6),y+19,3,"#ffcf6a" if on else "#484953","#15191a")
                elif loop:
                    rect(self,x-21,y-34,42,60,"#216457","#90dac2")
                    for k in (-9,10):
                        disc(self,x+k,y-22,6,"#151919","#dee4e1")
                    lettering(self,x,y-4,"SEND",10,"#fff5dd")
                    lettering(self,x,y+9,"RTN",10,"#fff5dd")
                    disc(self,x,y+20,3,"#ffc567" if on else "#14181d")
                else:
                    pedal(self,x,y-36,getattr(r.entries.get(r.code(i)),"group",0),name,on)
                lettering(self,x,y-43,f"FX {i-3}"+("  OFF" if not on and name!="Empty" else ""),9,"#b2c0c8")
                width=max(7,int((pitch-3)/5.6))
                lines=[name]
                if len(name)>width:
                    cut=name.rfind(" ",1,width+1)
                    if cut<3:
                        cut=width
                    last=name[cut:].strip()
                    lines=[name[:cut],last if len(last)<=width else last[:width-1]+"…"]
                for seq,line in enumerate(lines):
                    lettering(self,x,y+35+seq*11,line,10,"#fff0d0" if on else "#a2adb7")
        if self.live.active in self.boxes:
            self.create_rectangle(*self.boxes[self.live.active],outline="#edb467",width=2)
        for j,txt in enumerate(("Before split","Before A","Before B","After A","After B","After mixer","Remove")):
            a=5+j*(w-10)/7
            b=a+(w-10)/7-3
            self.targets[j]=(a,222,b,253)
            selected=self.live.active>=4 and j==r.data[offset(self.live.active)+5]
            rect(self,a,222,b-a,31,"#533e28" if selected else "#272f36", "#daa95d" if selected else "#40474d")
            lettering(self,(a+b)/2,237,txt,11,"#ffb497" if j==6 else "#f1eeea")

class Knob(tk.Canvas):
    def __init__(self,parent,title,val,fn):
        super().__init__(parent,width=54,height=93,highlightthickness=0,bg=PANEL,cursor="sb_v_double_arrow")
        self.value,self.fn=val,fn
        self.title=title
        self.bind("<Button-1>",self.start)
        self.bind("<B1-Motion>",self.change)
        self.bind("<ButtonRelease-1>",lambda e:self.fn(self.value))
        self.bind("<MouseWheel>",self.wheel)
        self.bind("<Configure>",lambda e:self.draw())
        self.draw()

    def start(self,e):
        self.anchor=e.y_root,self.value

    def change(self,e):
        self.value=max(0,min(1,self.anchor[1]+(self.anchor[0]-e.y_root)/120))
        self.draw()

    def wheel(self,e):
        self.value=max(0,min(1,self.value+(.01 if e.delta>0 else -.01)))
        self.draw()
        self.fn(self.value)

    def draw(self):
        self.delete("all")
        x=self.winfo_width()/2
        lettering(self,x,10,self.title,11,SOFT)
        self.create_arc(x-25,21,x+25,71,start=-45,extent=270,style="arc",outline="#d4d8dc",width=3)
        self.create_arc(x-25,21,x+25,71,start=225,extent=-270*self.value,style="arc",outline=MINT,width=3)
        dial(self,x,46,19,self.value)
        lettering(self,x,81,f"{self.value:.0%}",12,INK)

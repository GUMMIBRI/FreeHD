"""DT-only offline SHARC code generation. Adapted from the local Pro X lab."""
from pathlib import Path
import sys,os
SHARC=Path(os.environ["FREEHD_NAM_ROOT"]).resolve() if os.environ.get("FREEHD_NAM_ROOT") else None
if SHARC and not getattr(sys,"frozen",False):sys.path.append(str(SHARC/"tools/sharc"))

import math
PM=0xc1080
DM=0xbcc00
MODEL=0xe1200
RINGS=0xc0500
RANGES=[(RINGS,3792),(0x5d95db,3588),(0x5dd29c,3588),(0xbce00,3588),
        (0x5de0dc,1518),(0x5d2f88,1518),(0xe1a00,1518)]
def clears():
    return "\n".join(f"I1={base}; LCNTR={n}, DO CLEAR_{i} UNTIL LCE; DM(I1,M1)=R0;\nCLEAR_{i}: NOP;" for i,(base,n) in enumerate(RANGES))
RESET_TABLE=0x5e0fa6+(0x6b340+4-0x66628-12)//4
# Each time this graph is built, restore the writable pointers and clear the
# convolution history. This executes in the model constructor, outside the IRQ.
RESET=f"""
GATE:
 DM(GTMP)=R0; DM(GTMP+1)=R1;
 R0=I0; R1=0xb8b9d;
 COMP(R0,R1); IF NE JUMP ORIGINAL;
 R0=DM(0x5d007b); R1=0x9005;
 COMP(R0,R1); IF NE JUMP ORIGINAL;
 R0=DM(GTMP); R1=DM(GTMP+1);
 JUMP VOICE;
ORIGINAL:
 R0=DM(GTMP); R1=DM(0,I0); JUMP 0x90912;
INIT:
 DM(ITMP)=R0; DM(ITMP+1)=R1; DM(ITMP+2)=I0; DM(ITMP+3)=I1;
 DM(ITMP+4)=M1; DM(ITMP+5)=L0; DM(ITMP+6)=L1;
 L0=0; L1=0; M1=1;
 I0={RESET_TABLE}; I1={MODEL};
 LCNTR=170, DO RESTORE_PTRS UNTIL LCE;
 R0=DM(I0,M1);
 RESTORE_PTRS: DM(I1,M1)=R0;
 R0=0;
 {clears()}
 DM(FILTER)=R0; DM(FILTER+1)=R0; DM(FILTER+2)=R0;
 M1=DM(ITMP+4); L0=DM(ITMP+5); L1=DM(ITMP+6);
 I0=DM(ITMP+2); I1=DM(ITMP+3); R0=DM(ITMP); R1=DM(ITMP+1);
 JUMP 0x9098c;
.section dm 0xbcd80
GTMP: .space 2
ITMP: .space 7
"""
def emit(ref,trim=0.,constructors=None):
    if not getattr(sys,"frozen",False) and SHARC is None:
        raise ValueError("DT50 NAM export requires FREEHD_NAM_ROOT. See the Free HD build guide.")
    try:
        import sasm
    except ImportError as exc:
        raise ValueError("This build has no SHARC assembler. See the Free HD guide for optional DT50 NAM export.") from exc
    # Preserve the frame runner's pointers and modifiers. Restore B before I.
    regs=[f"{reg}{i}" for reg in "BLIM" for i in range(10)]+["M10"]+[f"R{i}" for i in range(16)]
    start=[f"DM(SAVED+{j}) = {reg};" for j,reg in enumerate(regs)]
    end=[f"{reg} = DM(SAVED+{j});" for j,reg in enumerate(regs)]
    start+=["L1=0; L2=0; L3=0; L4=0;","M1=1;","I3=DI;","R3=-15;"]
    # Read the actual Q15 control words associated with this DT50 graph in module 8.
    for i,anchor in enumerate(ref):
        start += [f"I4=DM({0x27a00c+i});","R0=DM(13,I4);","F0=FLOAT R0 BY R3;"]
        if i==5:
            start += [f"F4={1/max(anchor,.1):.9f};","F0=F0*F4;"]
        else:
            start += [f"F8={anchor:.9f};","F0=F0-F8;","F4=0.35;","F0=F0*F4;","F8=1.0;","F0=F0+F8;"]
            for _ in range(3 if i==3 else 2):
                start+=["F4=F0;","F0=F0*F4;"]
            if i!=3:start+=["F0=F0-F8;"]
        start += [f"DM(LEVELS+{i})=F0;"]
    start+=["F4=DM(LEVELS+3); F0=TRIM; F4=F0*F4;","LCNTR=16, DO LASTIN UNTIL LCE;","F0=DM(I1,M1);","F0=F0*F4;","LASTIN: DM(I3,M1)=F0;",
            "R0=DI; DM(NAM_IN)=R0; R0=WET; DM(NAM_OUT)=R0; R0=16; DM(NAM_N)=R0;","CALL NAM_PROCESS;"]
    # Split at 180, 1450 and 4300 Hz. Sum just the differences so all anchors null.
    start+=["I0=WET; I1=0xb83c0; I2=0xb83d0; M1=1;","LCNTR=16, DO OUTEND UNTIL LCE;",
            "F8=DM(I0,M1); F9=F8; F10=0.0;"]
    for j,hz in enumerate([180,1450,4300]):
        start+=[f"F11=DM(FILTER+{j});","F0=F8-F11;",f"F4={1-math.exp(-math.tau*hz/48000):.10f};","F0=F0*F4;","F11=F11+F0;",
            f"DM(FILTER+{j})=F11;","F0=F11-F10;","F10=F11;",f"F4=DM(LEVELS+{j});","F0=F0*F4;","F9=F9+F0;"]
    start+=["F0=F8-F10; F4=DM(LEVELS+4); F0=F0*F4; F9=F9+F0;",
            "F4=DM(LEVELS+5); F0=F9*F4; DM(I1,M1)=F0;\nOUTEND: DM(I2,M1)=F0;"]
    src=(Path(sys._MEIPASS)/"nam_a2.asm") if getattr(sys,"frozen",False) else SHARC/"src/sharc/nam_a2.asm"
    asm=src.read_text().replace("0xc0100",hex(MODEL)).replace("0xc0000",hex(DM)).replace("0x8c200",hex(PM))

    asm=adapt(asm)
    wrapper="""SAVED: .space 64
LEVELS: .space 6
FILTER: .space 3
DI: .space 16
WET: .space 16
.section pm 0xc1080
VOICE:
"""+'\n'.join(start+end+['RTS;'])
    asm=asm.replace(".section pm 0xc1080",wrapper)
    asm=asm.replace('TRIM',f'{10**(trim/20):.10f}')
    if constructors is not None:
        # Per-model calibration is loaded by the constructor, outside the audio loop.
        for i, anchor in enumerate(ref):
            old = f"F4={1/max(anchor,.1):.9f};" if i==5 else f"F8={anchor:.9f};"
            assert old in asm
            asm=asm.replace(old, ("F4" if i==5 else "F8")+f"=DM({DM+256+i});",1)
        asm=asm.replace(f"F0={10**(trim/20):.10f};",f"F0=DM({DM+262});",1)
        # Experimental output guard is local to this processor stage.
        old="F0=F9*F4; DM(I1,M1)=F0;"
        assert old in asm
        asm=asm.replace(old,"F0=F9*F4; F4=0.0625; F0=F0*F4; F4=0.03125; F0=MIN(F0,F4); F4=-0.03125; F0=MAX(F0,F4); DM(I1,M1)=F0;")
        return sasm.assemble(asm + constructors, 'DT50 isolated bank')
    return sasm.assemble(asm + RESET, 'DT50 test')



from pathlib import Path
def adapt(src):
    start=src.index('            I9 = G;')
    end=src.index('            I5 = X;',start)
    inner="""
            L0 = DM(M1,I4);
"""
    # Three simultaneous output accumulators. The last product for output 2
    # is consumed at the start of the next input, then flushed after the loop.
    inner=""
    for i in range(3):
        inner+=f" F{8+i}=PM(I8,M9); F4=PM(I8,M9); F12=F4*F15; F{8+i}=F{8+i}+F12;\n"
    inner+="""
    R12=R12-R12, F0=DM(I0,M1), F4=PM(I8,M9);
    LCNTR=R6, DO TAPS UNTIL LCE;
"""
    for j in range(3):
        inner+=f"""
    F12=F0*F4, F10=F10+F12, F4=PM(I8,M9);
    F12=F0*F4, F8=F8+F12, F4=PM(I8,M9);
    {'TAPS:' if j==2 else ''} F12=F0*F4, F9=F9+F12, F0=DM(I0,{'M2' if j==1 else 'M1'}), F4=PM(I8,M9);
"""
    inner+="""
    F10=F10+F12;
    MODIFY(I8,M10); L0=0; I2=A; I3=HS;
"""
    for i in (8,9,10):
        inner+=f"""
    F12=F{i}*F5, F11=DM(I3,M0);
    F{i}=MAX(F{i}, F12);
    F11=F11+F{i}, DM(I2,M1)=F{i};
    DM(I3,M1)=F11;
"""
    return src[:start]+inner+src[end:]

def transpose(table,w):
    for n in range(23):
        row=9+n*7
        table[row+3]+=1
        count=table[row+5]
        a=table[row+6]-0xe1200-170
        b=a+3*(count+2)
        rows=[w[a+i*(count+2):a+(i+1)*(count+2)] for i in range(3)]
        w[a:b]=[v for r in rows for v in r[:2]]+[r[j] for j in range(2,count+2) for r in rows]

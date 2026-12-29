"""Read back the same image that Live Editor would use, without contacting a POD."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from bank import pair_name, PRE
from amp_browser import identity
from firmware import require, word
from patch_book import EMPTY
from rig_data import Rig
from sections import verify_name


@dataclass(frozen=True)
class Row:
    number: int
    slot: str
    name: str
    match: str
    status: str
    partners: tuple
    duplicates: tuple
    presets: int
    edited: bool


@dataclass(frozen=True)
class Review:
    rows: list
    presets: int
    unresolved: int
    moved: int
    cab_count: int
    block_count: int
    section_error: str
    digest: str
    integrity: dict


def review(bank, plan):
    moved = 0
    if plan:
        image, report = bank.assemble(plan)
        moved = len(report.get("relocated_bytes_left", {}))
        with TemporaryDirectory(prefix="FreeHD-review-") as folder:
            path = Path(folder)/"preview.phf"
            path.write_bytes(image)
            rig = Rig(path)
            require(rig.bank.image == image, "Preview readback differs from the draft.")
    else:
        rig = Rig(bank.source)
        require(rig.bank.digest == bank.digest, "This file changed. Reopen it before checking.")
    result = rig.bank
    uses = Counter()
    unresolved = 0
    for tone in rig.tones:
        # Count each preset once even if it uses the same amp on both paths.
        codes = {word(tone, offset) for offset in (40,296)} - {EMPTY}
        unresolved += int(any(c not in rig.profile.amps for c in codes))
        uses.update(codes)
    pairs = defaultdict(list)
    copies = defaultdict(list)
    for number, code, name, slot in result.inventory:
        if slot:
            pairs[pair_name(name,slot.endswith(PRE)).casefold(),slot.endswith(PRE)].append(number)
            copies[identity(result,slot),slot.endswith(PRE)].append(number)
    rows = []
    for number, code, name, slot in result.inventory:
        match = ""
        partners = ()
        if code not in rig.profile.amps:
            status = "Ambiguous ID"
        elif not slot:
            status = "Unknown ID"
        else:
            partners = tuple(pairs[pair_name(name,slot.endswith(PRE)).casefold(),not slot.endswith(PRE)])
            match = result.matched_name(slot)
            status = "Unknown data" if not match else "Match" if match == name else "Name differs"
            try:
                verify_name(result.stream,result.targets[slot],name)
            except ValueError:
                status = "Check panel name"
        group = copies[identity(result,slot),slot.endswith(PRE)] if slot else ()
        others = tuple(n for n in group if n != number)
        rows.append(Row(number,slot or "",name,match,status,partners,others,uses[code],slot in plan))
    cabs = sum(b.group == 3 for b in result.blocks.values())
    checks = {}
    if result.device=="HD Pro X":
        from pro_integrity import inspect
        checks = inspect(result.stream)
    return Review(rows,len(rig.tones),unresolved,moved,cabs,len(result.blocks),
                  result.section_error,result.digest,checks)


def show(editor):
    import struct
    import tkinter as tk
    from tkinter import messagebox
    from model_tools import dialog
    from studio_ui import label, button, tree, BG, INK, MINT, SOFT, AMBER

    root = editor.root
    old_cursor = root["cursor"]
    try:
        root.config(cursor="watch")
        root.update_idletasks()
        result = review(editor.bank,editor.plan)
    except (ValueError, OSError, struct.error) as exc:
        return messagebox.showerror("Check firmware",str(exc),parent=root)
    finally:
        root.config(cursor=old_cursor)
    win = dialog(editor,"Check firmware",1040)
    win.minsize(860,470)
    rows = result.rows
    issues = sum(r.status!="Match" for r in rows)
    source = getattr(editor.bank,"display_name",editor.bank.source.name)
    label(win,("Draft from " if editor.plan else "Opened file   ")+source,INK,11,True).pack(fill="x")
    summary = (f"{len(rows)-issues}/{len(rows)} amp labels matched   ·   {result.presets} presets   ·   "
               f"{result.unresolved} with unresolved amp IDs   ·   {result.cab_count} cabs")
    label(win,summary,AMBER if issues or result.unresolved else MINT,10,True).pack(fill="x",pady=(6,0))
    if result.integrity:
        label(win,result.integrity["message"],MINT if result.integrity["status"]=="passed" else AMBER,
              10,True,wraplength=770).pack(fill="x")
    if result.integrity.get("status")=="mismatch":
        from pro_integrity import EDITABLE, repair_copy
        from tkinter import filedialog
        def repair():
            name = filedialog.asksaveasfilename(parent=win,title="Save a repaired copy",
                    defaultextension=".phf",initialfile=Path(source).stem+"-repaired.phf",
                    filetypes=[("Pro X firmware","*.phf")],confirmoverwrite=False)
            if not name:
                return
            try:
                fixed = repair_copy(editor.bank,Path(name))
            except (ValueError,OSError) as exc:
                return messagebox.showerror("Repair checksums",str(exc),parent=win)
            messagebox.showinfo("Repaired copy saved",
                f"Verified 15 sections and both controllers. Updated sections {', '.join(map(str,fixed))}."
                f"\n\n{name}\n\nThe original is still open. Open the new copy to edit it.",parent=win)
        if editor.plan:
            label(win,"Reopen the saved file without pending edits to repair its checksums.",AMBER).pack(fill="x")
        elif set(result.integrity["failed_sections"]).issubset(EDITABLE):
            strip=tk.Frame(win,bg=BG)
            strip.pack(fill="x",pady=4)
            button(strip,"Save repaired copy",repair).pack(side="left")
            label(strip,"Only checksums change. This cannot recover damaged model data.",SOFT).pack(side="left",padx=8)
        else:
            label(win,"An unrelated section failed. Repair unavailable for this file.",AMBER).pack(fill="x")
    if result.section_error:
        label(win,result.section_error,AMBER,wraplength=695).pack(fill="x")
    if editor.plan:
        label(win,f"{len(editor.plan)} pending edits across all sections   ·   {result.moved} records moved in this draft",SOFT).pack(fill="x")
    bar = tk.Frame(win,bg=BG)
    bar.pack(fill="x",pady=(12,8))
    detail = label(win,"",INK,10,wraplength=690,justify="left")
    label(win,"Offline only. This checks file contents. Audio, the POD display and hardware acceptance remain untested.",
          SOFT,9,wraplength=720,justify="left").pack(side="bottom",fill="x",pady=(4,0))
    detail.pack(side="bottom",fill="x",pady=(8,0))
    table = tree(win,("Slot","Type","Name in file","Pair","Copies","Presets","Data check"),(50,72,196,58,73,70,135))
    table.tag_configure("warning",foreground=AMBER)
    by_id = {str(r.number):r for r in rows}
    def describe(event=None):
        selection = table.selection()
        if not selection:
            detail.config(text="No amps match this filter.")
            return
        r = by_id[selection[0]]
        kind = "full amp" if r.slot.endswith(PRE) else "preamp"
        if not r.slot:
            pair = "No known factory slot."
        elif r.partners:
            pair = f"Same {kind} name in " + ", ".join(f"slot {n:02}" for n in r.partners)+"."
        else:
            pair = f"No {kind} with the same name in this file."
        match = "   Data matches "+r.match+"." if r.match and r.status!="Match" else ""
        same = ("   Same data in "+", ".join(f"slot {n:02}" for n in r.duplicates)+".") if r.duplicates else ""
        detail.config(text=pair+match+same+("   Double-click to edit this slot." if r.slot else ""))
    def jump(event):
        r = by_id.get(table.identify_row(event.y))
        if r and r.slot:
            win.destroy()
            editor.changed.set(False)
            editor.slot = r.slot.removesuffix(PRE)
            editor.mode(PRE if r.slot.endswith(PRE) else "")
    table.bind("<<TreeviewSelect>>",describe)
    table.bind("<Double-1>",jump)
    filters = [("All amps",lambda r:True),("Renamed",lambda r:r.slot and r.name!=r.slot),
               ("Unpaired",lambda r:r.slot and not r.partners),("Duplicates",lambda r:r.duplicates),
               ("Check labels",lambda r:r.status!="Match")]
    buttons = []
    def display(index):
        table.delete(*table.get_children())
        for i,b in enumerate(buttons):
            b.config(bg=MINT if i==index else BG)
        for r in rows:
            if filters[index][1](r):
                kind = ("Preamp" if r.slot.endswith(PRE) else "Full") if r.slot else "?"
                pair = ", ".join(f"{n:02}" for n in r.partners) or "—"
                tag = "warning" if r.status!="Match" else "edited" if r.edited else "alt" if r.number%2 else ""
                copies = ", ".join(f"{n:02}" for n in r.duplicates) or "—"
                table.insert("","end",iid=str(r.number),values=(f"{r.number:02}",kind,r.name,pair,copies,r.presets,r.status),tags=(tag,))
        ids = table.get_children()
        if ids:
            selected = next((i for i in ids if by_id[i].slot==editor.slot+editor.suffix),ids[0])
            table.selection_set(selected)
            table.see(selected)
        describe()
    for i,(title,test) in enumerate(filters):
        b = button(bar,title+"  "+str(sum(bool(test(r)) for r in rows)),lambda i=i:display(i))
        b.pack(side="left",padx=(0,6))
        buttons.append(b)
    display(0)
    return win

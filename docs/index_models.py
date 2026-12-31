"""Generate the Free HD name index from an owner-supplied, stock Pro X 2.62 PHF."""
import csv
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "Free-HD"))
from bank import Bank, REFERENCE
from tmf_names import NAMES, NATIVE


def generate(path):
    bank = Bank("HD Pro X", path)
    if not bank.is_stock:
        raise ValueError("Choose an unmodified POD HD Pro X 2.62 P26 image.")
    families = {row["model"]: row["family"] for row in REFERENCE}
    if bank.numbers.keys() != families.keys():
        raise ValueError("Reference catalog differs from this build")
    rows = [(f"{n:02}", families[key], key)
            for key, n in sorted(bank.numbers.items(), key=lambda pair: pair[1])]
    blocks = [(block.number, block.family, block.name) for block in bank.blocks.values()]
    all_rows = rows + blocks
    expected = {"HD full":42, "HD preamp":41, "legacy":8, "Cab":21, "Internal":2}
    counts = Counter(group for _, group, _ in all_rows)
    if (len(all_rows)!=228 or len({slot for slot, _, _ in all_rows})!=228
            or any(counts[k]!=v for k,v in expected.items()) or len(NAMES)!=83 or len(NATIVE)!=29):
        raise ValueError("Inventory changed. Review the index and release checklist.")
    lines = [
        "# POD HD Pro X 2.62 model list, effects and cabinets",
        "",
        "[Community field guide](field-guide.md) · [Coverage worksheet](p26-coverage.csv) · [Source guide](../Free-HD/FIREHAWK.md)",
        "",
        "Use Find to look up a name, such as PV Panama, Mississippi Criminal or Angel P-Ball. "
        "The numbers below are Free HD catalog positions in a stock P26 image. Custom banks can use different names. "
        "The preset number, MIDI program and model position are separate identifiers.",
        "",
        "The stock file contains 42 HD full amps, eight legacy entries and 41 preamps. "
        "Black Panel Pete has no separate matching Pre name. There are also 21 cabs, 114 effects including FX Loop, "
        "and two internal records. An entry here does not establish device authorization, editability or emulator support.",
        "",
        "Run `python docs/index_models.py path/to/P26-2.62.00.phf` from the project root to regenerate the list. "
        "Copy the blank coverage worksheet elsewhere before recording results. Regeneration replaces the template.",
    ]
    def table(title, headings, records):
        lines.extend(["", "## "+title, "", "| "+" | ".join(headings)+" |", "| "+" | ".join(["---"]*len(headings))+" |"])
        for record in records:
            lines.append("| "+" | ".join(str(s).replace("|","&#124;") for s in record)+" |")
    table("Stock amp models and preamps", ["Position","Family","Model"], rows)
    table("Cabinet models", ["ID","Cabinet"], [(k,n) for k,g,n in blocks if g=="Cab"])
    table("Effects and FX Loop", ["ID","Family","Effect"], [(k,g,n) for k,g,n in blocks if g not in ("Internal","Cab")])
    table("Internal processing records", ["ID","Name"], [(k,n) for k,g,n in blocks if g=="Internal"])
    lines.extend(["", "The following donor tables use [the TMF name map](../Free-HD/tmf_names.py). "
                  "These are separate from the 91 stock positions. Search either spelling when comparing editors."])
    for title, names in [("Firehawk FX, Firehawk 1500 and AMPLIFi TT shared models",NAMES),
                         ("Firehawk native POD HD matches",NATIVE)]:
        table(title, ["Display name","Source identifier"],
              sorted(((n,"\u0060"+k+"\u0060") for k,n in names.items()),key=lambda pair:pair[0].casefold()))
    (HERE/"models.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    with (HERE/"p26-coverage.csv").open("w",encoding="utf-8",newline="") as out:
        writer=csv.writer(out,lineterminator="\n")
        writer.writerow(["position","family","model","player_version","load","render","recall","evidence"])
        for row in all_rows:
            writer.writerow([*row,"","untested","untested","untested",""])


if __name__=="__main__":
    if len(sys.argv)!=2:raise SystemExit("Supply the stock P26 2.62 image path.")
    generate(Path(sys.argv[1]))

"""Typed DT 2.00 read-only bank parser."""

from pathlib import Path
import json, struct, sys
from dataclasses import dataclass
import dt_codec as c

ROOT = Path(__file__).resolve().parent
PRODUCTS = [
    (
        "DT50 1×12",
        "A25_112_2.00.vaf",
        "51b9cc5e6dffb50bdaf5a31d055009b591ab6c84e39d155484abbfcfa2edbe5e",
    ),
    (
        "DT50 2×12",
        "A25_212_2.00.vaf",
        "8ba2094cee61bef83b19a52333cf8452100351de4d1b35a02f87ee9c13990da6",
    ),
    (
        "DT50 Head",
        "A25_HD_2.00.vaf",
        "7402f75945c8b0c740a0e0654d920fd918bb442ac9e7e78b8722f180fecf76b4",
    ),
    (
        "DT25 1×12",
        "A31_112_2.00.vaf",
        "ec4cbe82f78e0666a3872f6320e8ed94307ce66c267b3f53318bca1bf3aa215a",
    ),
    (
        "DT25 Head",
        "A31_HD_2.00.vaf",
        "05590f72d42da8dbd438cd6157a4a337e0f97f1ccb35f977d4089e0ad4e06f73",
    ),
]
CHECK = c.check

def checked_read(path):
    path = Path(path)
    CHECK(
        128 <= path.stat().st_size <= 2000000,
        "Unexpected file size. Choose a DT 2.00 VAF or P25 2.62 PHF.",
    )
    return path.read_bytes()


def digest(data, chain):
    return c.sha(data[8:] + chain)


@dataclass
class Slot:
    ptr: int
    pos: int
    selector: int
    data: bytes
    graph: int
    start: int
    countpos: int
    chain: bytes
    name: str = ""
    changed: bool = False

    @property
    def key(self):
        return digest(self.data, self.chain)

    @property
    def size(self):
        return len(self.data)

    @property
    def nodes(self):
        return len(self.chain) // 12


class Bank:
    def __init__(self, raw, pid, seed=False):
        CHECK(type(pid) == int and 0 <= pid < 5, "Choose the exact amplifier first.")
        self.pid = pid
        self.title, _, stock = PRODUCTS[pid]
        CHECK(len(raw) >= 128 and raw[:4] == b"FORM", "Expected a Line 6 VAF image.")
        actual = c.word(raw, 28) - 0x150000
        CHECK(
            actual == pid,
            "Wrong product. This file is for "
            + (PRODUCTS[actual][0] if 0 <= actual < 5 else "an unsupported device")
            + ".",
        )
        CHECK(
            c.word(raw, 24) == 0x02000000 and raw[120:124] == b"data",
            "Only DT firmware 2.00 is supported.",
        )
        self.raw = raw
        self.hash = c.sha(raw)
        self.stock = self.hash == stock
        self.small = pid >= 3
        self.delta = 80 if self.small else 0
        self.addr_delta = 4 if self.small else 0
        self.base = 0x26638 - self.delta
        self.split = 0x66628 - self.delta
        self.stream, parts = c.container(raw)
        CHECK(
            parts
            == [
                (0, 0x2000000, 0, 156788),
                (1, 0x2000000, 156788, 790267 if self.small else 810491),
            ],
            "Unexpected firmware layout.",
        )
        self.dsp = b"".join(v for a, b, v in c.pages(self.stream)).translate(c.REV)
        d = self.dsp
        CHECK(
            d[72:75].translate(c.REV) == (b"A31" if self.small else b"A25")
            and d[4096:4100].translate(c.REV) == b"DSPC",
            "DSP family mismatch.",
        )
        CHECK(
            struct.unpack_from(">III", d, self.split)
            == (4, 0x66D5, 0x5E0FA6 + self.addr_delta),
            "Unexpected DSP load map.",
        )
        self.links = self._links()
        self.graphs = [self._graph(j) for j in range(72)]
        self.slots = [self._slot(i) for i in range(60)]
        if seed:
            CHECK(self.stock, "Reference must be exact stock.")
            return
        ref = json.loads((ROOT / "dt_references.json").read_text(encoding="utf8"))[
            str(int(self.small))
        ]
        self.controller_ok = ref["controller"] == c.sha(self.stream[:156788])
        for j, s in enumerate(self.slots):
            s.origin = (
                "DT"
                if s.key in ref["keys"]
                else "HD Pack"
                if s.key in ref["names"]
                else "Unknown"
            )
            s.name = ref["names"].get(s.key, "Unknown · " + s.key[:8])
            if s.origin == "HD Pack" and s.name.removesuffix(" Pre") in (
                "Gibtone 185",
                "Treadplate",
                "Brit P-75 Brt",
                "ANGEL F-Ball",
            ):
                s.origin = "HD"
            s.changed = s.key != ref["keys"][j] or s.selector != ref["selectors"][j]

    def relocate(self, addr):
        pos = self.base + 4 * (addr - 0x5D0FAA - self.addr_delta)
        return pos if pos < self.split else pos + 12

    def _links(self):
        pos = 0x25E44 - self.delta
        table = {}
        ref = 0x93C67 if self.small else 0x93E64
        while pos < 0x26620 - self.delta:
            ty, n, dest = struct.unpack_from(">III", self.dsp, pos)
            pos += 12
            if ty == 1:
                continue
            CHECK(ty == 4 and 0 < n < 256, "Invalid DSP dispatch load.")
            for k in range(n):
                x = c.word(self.dsp, pos + 4 * k) - ref
                if 0 <= x < 216:
                    offset = dest + k - 1 - 0x5D0DC2 - self.addr_delta
                    CHECK(offset % 6 == x % 3 == 0, "Dispatch alignment.")
                    table[0x1000 + offset // 6] = x // 3
            pos += 4 * n
        CHECK(
            len(table) == 72 and set(table.values()) == set(range(72)),
            "Unrecognized dispatch table.",
        )
        return table

    def _graph(self, idx):
        i = (0x17AA8 if self.small else 0x17AFC) + idx * 18
        d = self.dsp
        if idx % 2:
            addr = ((c.word(d, i + 2) & 65535) << 16) | (c.word(d, i - 4) & 65535)
            count = i + 8
        else:
            addr = c.word(d, i)
            count = i + 4
        n = struct.unpack_from(">H", d, count)[0]
        start = self.relocate(addr)
        CHECK(
            0 < n <= 64
            and 0x7942C - self.delta <= start
            and start + n * 12 <= 0x80188 - self.delta,
            "Chain outside bank.",
        )
        return start, count, d[start : start + n * 12]

    def _slot(self, j):
        ptr = (0x78FEC if j < 30 else 0x790CC) - self.delta + 4 * (j % 30)
        d = self.dsp
        pos = self.relocate(c.word(d, ptr))
        CHECK(
            self.base <= pos < 0x6CC34 - self.delta, "Model pointer outside DT records."
        )
        n = 4 * c.word(d, pos)
        CHECK(0 < n < 8192 and n % 8 == 0, "Bad parameter length.")
        a = pos + 4
        data = (
            d[a : a + n]
            if not a < self.split < a + n
            else d[a : self.split] + d[self.split + 12 : a + n + 12]
        )
        CHECK(
            data[:4] == c.pack(0x10000000)
            and data[8:16] == c.pack(0x10000001) + c.pack(0x211),
            "Unknown parameter format.",
        )
        code = c.word(data, 4)
        idx = self.links.get(code)
        graph = self.graphs[idx] if idx is not None else (None, None, b"")
        return Slot(ptr, pos, code, data, idx, *graph)


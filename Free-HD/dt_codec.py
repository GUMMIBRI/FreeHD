"""DT Studio • offline container and P25 catalog reader, adapted from the local Panama project."""

import hashlib
import json
import operator
import struct
import zlib
from collections import defaultdict
from dataclasses import dataclass
from functools import reduce
from pathlib import Path

REV = bytes(int(f"{i:08b}"[::-1], 2) for i in range(256))


def check(test, msg):
    if not test:
        raise ValueError(msg)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def md(data):
    return hashlib.md5(data, usedforsecurity=False).digest()


def word(b, i):
    return struct.unpack_from(">I", b, i)[0]


def pack(n):
    return struct.pack(">I", n)


def read(path, digest):
    b = path.read_bytes()
    check(
        sha(b) == digest,
        f"Unrecognized input {path}. Only the pinned stock files are supported.",
    )
    return b


def container(b):
    check(b[:4] == b"FORM" and b[8:12] == b"L6FF" and word(b, 4) == len(b) - 8, "FORM")
    i = 12
    parts = []
    while i < len(b):
        tag, n = struct.unpack_from(">4sI", b, i)
        p = b[i + 8 : i + 8 + n]
        check(len(p) == n, "short chunk")
        if tag == b"dinf":
            parts.append(struct.unpack(">4I", p))
        elif tag == b"data":
            z = zlib.decompressobj()
            data = z.decompress(p, 5000000)
            check(
                z.eof and not z.unused_data and i + 8 + n + (n & 1) == len(b),
                "compressed data",
            )
            check(
                md(data) == b[40:56] and len(data) == word(b, 36), "L6FF digest or size"
            )
            check(sum(x[3] for x in parts) == len(data), "dinf size")
            return data, parts
        else:
            check(i == 12 and tag == b"HEAD" and n == 52, "HEAD")
        i += 8 + n + (n & 1)
    raise ValueError("missing data")


def encode(page):
    body = bytearray()
    for i in range(0, len(page), 7):
        chunk = page[i : i + 7]
        body.append(sum((v >> 7) << (6 - j) for j, v in enumerate(chunk)))
        body.extend(v & 127 for v in chunk)
    return bytes(body)


def decode(body):
    return bytes(
        v | (((body[i] >> (6 - j)) & 1) << 7)
        for i in range(0, len(body), 8)
        for j, v in enumerate(body[i + 1 : i + 8])
    )


FRAME = bytes.fromhex("f0 00 01 0c 15 00 5b")
START = 156788 + 26


def pages(stream):
    count = {967279: 5130, 947055: 5002}[len(stream)]
    frame = FRAME if count == 5130 else bytes.fromhex("f0 00 01 0c 15 04 5b")
    pos = START
    for k in range(count):
        n = 128 if k < count - 1 else 36
        end = pos + 11 + n + (n + 6) // 7
        f = stream[pos:end]
        check(
            f[:7] == frame and f[7] == (k + 1) % 128 and f[8] == n - 1 and f[-1] == 247,
            "frame header",
        )
        check(
            max(f[7:-1]) < 128 and reduce(operator.xor, f[8:-1]) == 0, "DSP packet XOR"
        )
        page = decode(f[9:-2])
        check(len(page) == n and encode(page) == f[9:-2], "page roundtrip")
        yield pos, end, page
        pos = end
    check(pos + 30 == len(stream), "DSP trailer")



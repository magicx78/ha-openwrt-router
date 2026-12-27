#!/usr/bin/env python3
"""Build ``custom_components/openwrt_router/oui_data.bin`` from the IEEE lists.

Usage::

    python3 scripts/build_oui_table.py DIR

``DIR`` holds the public IEEE listings ``oui.csv`` (24 bit), ``mam.csv``
(28 bit), ``oui36.csv`` and ``iab.csv`` (36 bit), from
https://standards-oui.ieee.org or from the Debian package ``ieee-data``
(``/usr/share/ieee-data``). IEEE claims no copyright in these lists and does
not restrict their distribution.

Names are shortened for display: legal forms go, the best-known companies get
the name people know. The file format is described in ``oui.py``.
"""

from __future__ import annotations

from array import array
import csv
import gzip
from pathlib import Path
import re
import struct
import sys

OUT = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "openwrt_router"
    / "oui_data.bin"
)
MAGIC = b"OWOUI1\0\0"
FILES = (("oui.csv", 6), ("mam.csv", 7), ("oui36.csv", 9), ("iab.csv", 9))

# Not a manufacturer: the block is split further, or the owner is not public.
SKIP = {"ieee registration authority", "private"}

# Start of the registered name (lower case) -> name people know.
ALIASES: tuple[tuple[str, str], ...] = (
    ("avm gmbh", "AVM FRITZ!"),
    ("avm audiovisuelles", "AVM FRITZ!"),
    ("tp-link", "TP-Link"),
    ("samsung", "Samsung"),
    ("huawei", "Huawei"),
    ("honor device", "Honor"),
    ("xiaomi", "Xiaomi"),
    ("beijing xiaomi", "Xiaomi"),
    ("guangdong oppo", "OPPO"),
    ("vivo mobile", "vivo"),
    ("oneplus", "OnePlus"),
    ("motorola mobility", "Motorola"),
    ("motorola (wuhan)", "Motorola"),
    ("motorola(wuhan)", "Motorola"),
    ("lg electronics", "LG"),
    ("lg innotek", "LG Innotek"),
    ("sony", "Sony"),
    ("nintendo", "Nintendo"),
    ("asustek", "ASUS"),
    ("netgear", "Netgear"),
    ("shenzhen cudy", "Cudy"),
    ("raspberry pi", "Raspberry Pi"),
    ("espressif", "Espressif"),
    ("tuya smart", "Tuya"),
    ("amazon technologies", "Amazon"),
    ("amazon.com", "Amazon"),
    ("sonos", "Sonos"),
    ("signify", "Philips/Signify"),
    ("philips lighting", "Philips/Signify"),
    ("ikea of sweden", "IKEA"),
    ("robert bosch", "Bosch"),
    ("bsh ", "BSH Bosch/Siemens"),
    ("hewlett packard enterprise", "HPE"),
    ("hewlett packard", "HP"),
    ("hangzhou hikvision", "Hikvision"),
    ("zhejiang dahua", "Dahua"),
    ("gd midea", "Midea"),
    ("beijing roborock", "Roborock"),
    ("seiko epson", "Epson"),
    ("intel corporat", "Intel"),
    ("cisco", "Cisco"),
    ("d-link", "D-Link"),
    ("zte ", "ZTE"),
    ("hon hai precision", "Foxconn"),
    ("nest labs", "Google Nest"),
    ("gl technologies", "GL.iNet"),
    ("hmd global", "Nokia HMD"),
    ("tct mobile", "TCL/Alcatel"),
    ("sagemcom", "Sagemcom"),
)

# Legal forms at the end of a name, taken off one after the other.
_LEGAL = re.compile(
    r"[\s,.;，]+(?:\(?(?:inc|incorporated|corp|corporation|corporate|co|company|"
    r"ltd|limited|llc|l\.l\.c|lp|plc|gmbh|mbh|kg|kgaa|ag|se|ab|as|a/s|asa|aps|oy|oyj|"
    r"bv|b\.v|nv|n\.v|sa|s\.a|sas|s\.a\.s|sarl|spa|s\.p\.a|srl|s\.r\.l|sro|s\.r\.o|"
    r"doo|d\.o\.o|kft|zrt|pte|pty|pvt|pvt\.? ?ltd|private limited|sdn|bhd|"
    r"sdn\.? ?bhd|k\.k|kk|e\.k|ohg)\)?)[\s.,;，]*$",
    re.IGNORECASE,
)
_AND = re.compile(r"\s*(?:&|and|und)\s*$", re.IGNORECASE)
MAX_NAME = 40


def display_name(registered: str) -> str | None:
    """Short name for display, None for an entry that names no manufacturer."""
    name = " ".join(registered.replace("，", ", ").split())
    low = name.lower()
    if not name or low in SKIP:
        return None
    for start, alias in ALIASES:
        if low.startswith(start):
            return alias
    # "Co.,Ltd" and "CO,.LTD": a space lets the legal forms go one by one
    short = re.sub(
        r"(?<=\w)[.,]+\s*,\s*[.,]*(?=\w)|(?<=\w)[.,]*,[.,]*(?=\w)", ", ", name
    )
    while True:
        cut = _AND.sub("", _LEGAL.sub("", short)).strip(" ,.;-")
        if cut == short or not cut:
            break
        short = cut
    # Long names in capitals only are hard to read; short ones are brands.
    short = re.sub(r"\b[A-Z]{5,}\b", lambda m: m[0].capitalize(), short)
    if len(short) > MAX_NAME:
        short = short[: MAX_NAME - 1].rstrip(" ,.(-") + "…"
    return short or None


def read(folder: Path) -> dict[int, dict[int, str]]:
    """Prefix length in hex digits -> prefix -> name."""
    tables: dict[int, dict[int, str]] = {6: {}, 7: {}, 9: {}}
    for filename, digits in FILES:
        with (folder / filename).open(encoding="utf-8", newline="") as handle:
            for row in csv.DictReader(handle):
                prefix = row["Assignment"].strip()
                if len(prefix) != digits:
                    raise SystemExit(f"{filename}: unexpected prefix {prefix!r}")
                # Locally administered or multicast: never a device address
                # with a manufacturer.
                if int(prefix[:2], 16) & 0x03:
                    continue
                name = display_name(row["Organization Name"])
                if name is not None:
                    tables[digits].setdefault(int(prefix, 16), name)
    return tables


def pack(tables: dict[int, dict[int, str]]) -> bytes:
    """The uncompressed file, see ``oui.py``."""
    names = sorted({n for table in tables.values() for n in table.values()})
    if len(names) > 0xFFFF:
        raise SystemExit("too many names for a 16 bit index")
    index = {name: i for i, name in enumerate(names)}
    offsets, blob = array("I", [0]), bytearray()
    for name in names:
        blob += name.encode()
        offsets.append(len(blob))
    parts = [
        array("I" if digits < 9 else "Q", sorted(table))
        for digits, table in sorted(tables.items())
    ]
    parts += [
        array("H", (index[table[key]] for key in sorted(table)))
        for _, table in sorted(tables.items())
    ]
    parts.append(offsets)
    if sys.byteorder == "big":
        for part in parts:
            part.byteswap()
    header = struct.pack(
        "<8s4I", MAGIC, *(len(t) for _, t in sorted(tables.items())), len(names)
    )
    return header + b"".join(p.tobytes() for p in parts) + bytes(blob)


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    tables = read(Path(sys.argv[1]))
    raw = pack(tables)
    OUT.write_bytes(gzip.compress(raw, 9, mtime=0))
    count = sum(len(t) for t in tables.values())
    print(f"{OUT.name}: {count} prefixes, {len(raw)} -> {OUT.stat().st_size} bytes")


if __name__ == "__main__":
    main()

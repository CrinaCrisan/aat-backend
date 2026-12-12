"""Citește orarul din Excel (formatul "Date Demo Hackathon AAT.xlsx").

Structura foii:
- fiecare terapeut are un bloc de rânduri; blocul începe cu un rând verde
  de sumar (în coloana A: =SUM(B..:K..)), în care coloanele zilelor pot
  conține intervalul de lucru al terapeutului (ex. "10.00-16.00" sau "pana la 17.00");
- numele terapeutului e în coloana A, într-unul din rândurile blocului (ex. "A.A. (8)");
- zilele sunt perechi de coloane: (B,C) luni, (D,E) marți, (F,G) miercuri,
  (H,I) joi, (J,K) vineri; ora și copilul sunt în a doua coloană a perechii,
  ex. "9.00-10.00 D.B.".
"""
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import time
from io import BytesIO
from typing import Optional

from openpyxl import load_workbook

# weekday (0 = luni) -> coloana cu text (C, E, G, I, K)
DAY_COLS = {0: 3, 1: 5, 2: 7, 3: 9, 4: 11}

SUM_ROW = re.compile(r"^=SUM\(B\d+:K\d+\)$", re.I)
RANGE = re.compile(r"(\d{1,2})[.:](\d{2})\s*-\s*(\d{1,2})[.:](\d{2})")
UNTIL = re.compile(r"pana\s+la\s+(\d{1,2})(?:[.:](\d{2}))?")
INITIALS = re.compile(
    r"(?<![A-Za-zĂÂÎȘȚŞŢăâîșțşţ])(?:[A-ZĂÂÎȘȚŞŢ]\.){2,}"
)


@dataclass
class ParsedSlot:
    therapist: str
    weekday: int
    start: time
    end: time
    children: list
    source: str  # ex. "C8"


@dataclass
class ParsedSheet:
    therapists: list = field(default_factory=list)
    availability: dict = field(default_factory=dict)  # nume -> {weekday: (start, end)}
    slots: list = field(default_factory=list)
    warnings: list = field(default_factory=list)


def _plain(s: str) -> str:
    s = unicodedata.normalize("NFKD", s)
    return "".join(ch for ch in s if not unicodedata.combining(ch)).lower()


def _time(h, m) -> Optional[time]:
    h, m = int(h), int(m)
    if 0 <= h <= 23 and 0 <= m <= 59:
        return time(h, m)
    return None


def _clean_name(raw: str) -> str:
    name = re.split(r"\s+[–-]\s+", raw.strip())[0]
    name = re.sub(r"\s*\(\d+(?:[.,]\d+)?\)\s*$", "", name)
    return name.strip()


def _parse_interval(text: str):
    low = _plain(text)
    m = RANGE.search(low)
    if m:
        a, b = _time(m.group(1), m.group(2)), _time(m.group(3), m.group(4))
        if a and b and a < b:
            return a, b
        return None
    m = UNTIL.search(low)
    if m:
        b = _time(m.group(1), m.group(2) or 0)
        if b and b > time(8, 0):
            return time(8, 0), b
    return None


def parse_schedule(content: bytes, sheet: str = "Demo 10 copii") -> ParsedSheet:
    wb = load_workbook(BytesIO(content), data_only=False)
    if sheet not in wb.sheetnames:
        raise ValueError(
            f"Foaia '{sheet}' nu există. Foi disponibile: {', '.join(wb.sheetnames)}"
        )
    ws = wb[sheet]
    out = ParsedSheet()

    summary_rows = []
    for r in range(1, ws.max_row + 1):
        v = ws.cell(r, 1).value
        if isinstance(v, str) and SUM_ROW.match(v.strip()):
            summary_rows.append(r)

    if not summary_rows:
        raise ValueError("Nu am găsit niciun bloc de terapeut în foaia aleasă.")

    for i, srow in enumerate(summary_rows):
        last = summary_rows[i + 1] - 1 if i + 1 < len(summary_rows) else ws.max_row

        raw_name = None
        for r in range(srow + 1, last + 1):
            v = ws.cell(r, 1).value
            if isinstance(v, str):
                s = v.strip()
                if s and not s.startswith("=") and not s.lower().startswith("sala"):
                    raw_name = s
                    break
        if raw_name is None:
            out.warnings.append(f"Blocul de la rândul {srow} nu are nume de terapeut (ignorat).")
            continue
        if "secretariat" in _plain(raw_name):
            out.warnings.append(f"Blocul '{raw_name}' (secretariat) a fost ignorat.")
            continue

        name = _clean_name(raw_name)
        if name not in out.therapists:
            out.therapists.append(name)
        avail = out.availability.setdefault(name, {})

        # intervalul de lucru, din rândul de sumar
        for wd, col in DAY_COLS.items():
            v = ws.cell(srow, col).value
            if isinstance(v, str) and v.strip():
                iv = _parse_interval(v)
                if iv:
                    avail[wd] = iv
                else:
                    out.warnings.append(
                        f"{ws.cell(srow, col).coordinate}: interval de lucru neclar '{v.strip()}' (ignorat)."
                    )

        # ședințele
        for r in range(srow + 1, last + 1):
            for wd, col in DAY_COLS.items():
                cell = ws.cell(r, col)
                if cell.value is None:
                    continue
                text = str(cell.value).strip()
                if not text:
                    continue
                low = _plain(text)
                if "pauz" in low:
                    continue
                m = RANGE.search(text)
                if not m:
                    out.warnings.append(f"{cell.coordinate}: celulă neclară '{text}' (ignorată).")
                    continue
                a, b = _time(m.group(1), m.group(2)), _time(m.group(3), m.group(4))
                if not a or not b or a >= b:
                    out.warnings.append(f"{cell.coordinate}: oră invalidă în '{text}' (ignorată).")
                    continue
                if "?" in text:
                    out.warnings.append(f"{cell.coordinate}: notație cu '?' în '{text}' (ignorată, cere clarificare).")
                    continue
                kids = []
                for k in INITIALS.findall(text[m.end():]):
                    if k not in kids:
                        kids.append(k)
                if not kids:
                    out.warnings.append(f"{cell.coordinate}: nu am găsit copil în '{text}' (ignorată).")
                    continue
                out.slots.append(
                    ParsedSlot(name, wd, a, b, kids, cell.coordinate)
                )
    return out

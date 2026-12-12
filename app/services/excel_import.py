"""Citește orarul din Excel (formatul „Date Demo Hackathon AAT.xlsx”).

Structura foii:
- fiecare terapeut are un bloc de rânduri; blocul începe cu un rând verde de sumar
  (în coloana A: =SUM(B..:K..)), în care coloanele zilelor pot conține limitele de program
  ale terapeutului (ex. "10.00-16.00" sau "pana la 17.00");
- numele terapeutului e în coloana A, într-unul din rândurile blocului (ex. "A.A. (8)");
- zilele sunt perechi de coloane: (B,C) luni, (D,E) marți, (F,G) miercuri, (H,I) joi,
  (J,K) vineri; ora și copilul sunt în a doua coloană a perechii, ex. "9.00-10.00 D.B.".

Reguli din foaia „Reguli demo” aplicate aici:
- roșul din coloanele zilelor = interval blocat; o celulă roșie cu text NU autorizează ședința;
- blocajele fără oră explicită și notațiile cu „?” cer clarificare (se semnalează);
- durata numerică (coloanele B, D, ...) nu se folosește: contează intervalul scris.
"""
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import time
from io import BytesIO
from typing import Optional

from openpyxl import load_workbook

from app.timeutil import DAY_END, DAY_START, WEEKDAYS

# weekday (0 = luni) -> coloana cu text (C, E, G, I, K)
DAY_COLS = {0: 3, 1: 5, 2: 7, 3: 9, 4: 11}

SUM_ROW = re.compile(r"^=SUM\(B\d+:K\d+\)$", re.I)
RANGE = re.compile(r"(\d{1,2})[.:](\d{2})\s*-\s*(\d{1,2})[.:](\d{2})")
OPEN_RANGE = re.compile(r"^\s*(\d{1,2})[.:](\d{2})\s*-\s*$")
UNTIL = re.compile(r"pana\s+la\s+(\d{1,2})(?:[.:](\d{2}))?")
INITIALS = re.compile(r"(?<![A-Za-zĂÂÎȘȚŞŢăâîșțşţ])(?:[A-ZĂÂÎȘȚŞŢ]\.){2,}")


@dataclass
class ParsedSlot:
    therapist: str
    weekday: int
    start: time
    end: time
    children: list
    source: str  # ex. "C8"


@dataclass
class ParsedBlock:
    therapist: str
    weekday: int
    start: time
    end: time
    note: str
    needs_clarification: bool
    source: str


@dataclass
class ParsedSheet:
    therapists: list = field(default_factory=list)
    availability: dict = field(default_factory=dict)  # nume -> {weekday: (start, end)}
    blocks: list = field(default_factory=list)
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
        if b and b > DAY_START:
            return DAY_START, b
    return None


def _is_red(cell) -> bool:
    fill = cell.fill
    if not fill or fill.fill_type != "solid":
        return False
    color = fill.fgColor
    if color is None or color.type != "rgb" or not isinstance(color.rgb, str):
        return False
    rgb = color.rgb[-6:]
    try:
        r, g, b = int(rgb[0:2], 16), int(rgb[2:4], 16), int(rgb[4:6], 16)
    except ValueError:
        return False
    return r >= 0xC0 and g <= 0x50 and b <= 0x50


def _hm(t: time) -> str:
    return f"{t.hour:02d}:{t.minute:02d}"


def parse_schedule(content: bytes, sheet: str = "Demo 10 copii") -> ParsedSheet:
    wb = load_workbook(BytesIO(content), data_only=False)
    if sheet not in wb.sheetnames:
        raise ValueError(f"Foaia '{sheet}' nu există. Foi disponibile: {', '.join(wb.sheetnames)}")
    ws = wb[sheet]
    out = ParsedSheet()

    summary_rows = [r for r in range(1, ws.max_row + 1)
                    if isinstance(ws.cell(r, 1).value, str) and SUM_ROW.match(ws.cell(r, 1).value.strip())]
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
            # „O. este păstrată pentru secretariat și înlocuiri”
            out.warnings.append(f"Blocul '{raw_name}' (secretariat / înlocuiri) nu se importă ca orar de terapie.")
            continue

        name = _clean_name(raw_name)
        if name not in out.therapists:
            out.therapists.append(name)
        avail = out.availability.setdefault(name, {})

        # limitele de program, din rândul de sumar
        for wd, col in DAY_COLS.items():
            v = ws.cell(srow, col).value
            if isinstance(v, str) and v.strip():
                iv = _parse_interval(v)
                if iv:
                    avail[wd] = iv
                else:
                    out.warnings.append(
                        f"{ws.cell(srow, col).coordinate}: limită de program neclară '{v.strip()}' (ignorată).")

        for wd, col in DAY_COLS.items():
            cells = []  # (row, text, red, interval)
            for r in range(srow + 1, last + 1):
                cell = ws.cell(r, col)
                text = str(cell.value).strip() if cell.value is not None else ""
                m = RANGE.search(text)
                iv = None
                if m:
                    a, b = _time(m.group(1), m.group(2)), _time(m.group(3), m.group(4))
                    if a and b and a < b:
                        iv = (a, b)
                cells.append((r, cell.coordinate, text, _is_red(cell), iv))

            def bound_above(idx):
                for j in range(idx - 1, -1, -1):
                    if cells[j][4] and not cells[j][3]:
                        return cells[j][4][1]
                return DAY_START

            def bound_below(idx):
                for j in range(idx + 1, len(cells)):
                    if cells[j][4] and not cells[j][3]:
                        return cells[j][4][0]
                return DAY_END

            idx = 0
            while idx < len(cells):
                r, coord, text, red, iv = cells[idx]
                if red:
                    # o serie de celule roșii consecutive = un blocaj
                    j = idx
                    while j + 1 < len(cells) and cells[j + 1][3]:
                        j += 1
                    run = cells[idx:j + 1]
                    coords = run[0][1] if len(run) == 1 else f"{run[0][1]}–{run[-1][1]}"
                    explicit = [c for c in run if c[4]]
                    for c in explicit:
                        a, b = c[4]
                        out.blocks.append(ParsedBlock(name, wd, a, b, f"Celulă roșie {c[1]}: {c[2]}", False, c[1]))
                        out.warnings.append(
                            f"{c[1]}: celulă roșie cu text „{c[2]}” – intervalul rămâne blocat, "
                            "ședința NU se importă.")
                    if not explicit:
                        open_start = next((OPEN_RANGE.match(c[2]) for c in run if OPEN_RANGE.match(c[2])), None)
                        a = _time(open_start.group(1), open_start.group(2)) if open_start else bound_above(idx)
                        b = bound_below(j)
                        if a and a < b:
                            out.blocks.append(ParsedBlock(
                                name, wd, a, b, f"Blocaj fără oră explicită ({coords})", True, coords))
                            out.warnings.append(
                                f"{coords} ({name}, {WEEKDAYS[wd]}): blocaj fără oră explicită – "
                                f"am blocat provizoriu {_hm(a)}–{_hm(b)}; cere clarificare.")
                        else:
                            out.warnings.append(
                                f"{coords} ({name}, {WEEKDAYS[wd]}): blocaj fără oră explicită, "
                                "nu am putut deduce intervalul; cere clarificare.")
                    idx = j + 1
                    continue
                idx += 1
                if not text:
                    continue
                low = _plain(text)
                if "pauz" in low:
                    continue
                if OPEN_RANGE.match(text):
                    out.warnings.append(f"{coord}: interval fără oră de final '{text}' (ignorat, cere clarificare).")
                    continue
                if not iv:
                    if RANGE.search(text):
                        out.warnings.append(f"{coord}: oră invalidă în '{text}' (ignorată).")
                    else:
                        out.warnings.append(f"{coord}: celulă neclară '{text}' (ignorată).")
                    continue
                if "?" in text:
                    out.warnings.append(f"{coord}: notație cu „?” în '{text}' (ignorată, cere clarificare).")
                    continue
                m = RANGE.search(text)
                kids = []
                for k in INITIALS.findall(text[m.end():]):
                    if k not in kids:
                        kids.append(k)
                if not kids:
                    out.warnings.append(f"{coord}: nu am găsit copil în '{text}' (ignorată).")
                    continue
                out.slots.append(ParsedSlot(name, wd, iv[0], iv[1], kids, coord))
    return out

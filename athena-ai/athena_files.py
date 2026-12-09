"""Athena's file maker: turns what she writes (Markdown) into real Word, Excel and PowerPoint
files on the PC. Used by athena_hands.py (action make_file); runs in your own Windows session.

    python athena_files.py --selftest      makes one file of each kind in a temp folder

Rules, enforced here (not by the model):
  - Files go only into Documents\\Athena (made if missing). The name is cleaned; an existing
    file is never overwritten: "Plan (2).docx" is used instead.
  - Only .docx, .xlsx and .pptx. Nothing is run; no macros, links or embedded objects.
  - Excel formulas are kept only if they use plain functions from SAFE_FUNCTIONS and refer to
    cells in the same workbook. Anything else (DDE, WEBSERVICE, external files, links) is
    written as text, so a web page Athena read can't plant a formula that runs things.

What Athena writes (Markdown):
  word        # Title / ## Heading / ### Subheading, paragraphs, - bullets, 1. numbered,
              | tables |, **bold**, *italic*, a line with just --- = page break
  excel       each Markdown table becomes a sheet, named after the heading above it.
              Numbers, percentages and dates become real values; =SUM(B2:B9) stays a formula.
  powerpoint  # Title (+ the line after it as subtitle) = title slide; each ## Heading starts a
              slide (### is a bold line on the same slide); - bullets (indent 2 spaces for sub-points), | tables |, "Notes: ..." =
              speaker notes
"""
from __future__ import annotations

import datetime
import re
import sys
from pathlib import Path

KINDS = {"word": ".docx", "excel": ".xlsx", "powerpoint": ".pptx"}
ALIASES = {"docx": "word", "doc": "word", "document": "word", "xlsx": "excel", "xls": "excel",
           "spreadsheet": "excel", "sheet": "excel", "pptx": "powerpoint", "ppt": "powerpoint",
           "slides": "powerpoint", "presentation": "powerpoint", "deck": "powerpoint"}
MAX_CONTENT = 150_000  # characters

SAFE_FUNCTIONS = {
    "SUM", "SUMIF", "SUMIFS", "AVERAGE", "AVERAGEIF", "AVERAGEIFS", "COUNT", "COUNTA", "COUNTIF",
    "COUNTIFS", "COUNTBLANK", "MIN", "MAX", "MINIFS", "MAXIFS", "ROUND", "ROUNDUP", "ROUNDDOWN",
    "ABS", "IF", "IFS", "IFERROR", "AND", "OR", "NOT", "TODAY", "NOW", "DATE", "YEAR", "MONTH",
    "DAY", "WEEKDAY", "WEEKNUM", "EDATE", "EOMONTH", "DATEDIF", "NETWORKDAYS", "WORKDAY", "DAYS",
    "VLOOKUP", "HLOOKUP", "XLOOKUP", "INDEX", "MATCH", "CONCAT", "CONCATENATE", "TEXTJOIN", "TEXT",
    "LEFT", "RIGHT", "MID", "LEN", "UPPER", "LOWER", "PROPER", "TRIM", "VALUE", "PRODUCT",
    "SUMPRODUCT", "MEDIAN", "MODE", "STDEV", "PERCENTAGE", "RANK", "LARGE", "SMALL", "MOD", "INT",
    "CEILING", "FLOOR", "SQRT", "POWER", "ISBLANK", "ISNUMBER", "ISTEXT", "UNIQUE", "SORT", "FILTER",
}


# ------------------------------------------------------------------ shared
def clean_name(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", str(name or "")).strip(" .")
    name = re.sub(r"\s+", " ", name)[:80].strip(" .")
    if name.upper().split(".")[0] in {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(10)), *(f"LPT{i}" for i in range(10))}:
        name = "_" + name
    return name or "Athena document"


def free_path(folder: Path, name: str, ext: str) -> Path:
    stem = clean_name(re.sub(r"\.(docx?|xlsx?|pptx?|md|txt|csv)$", "", name, flags=re.IGNORECASE))
    p = folder / f"{stem}{ext}"
    n = 2
    while p.exists():
        p = folder / f"{stem} ({n}){ext}"
        n += 1
    return p


def _cells(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in re.split(r"(?<!\\)\|", s)]


def _is_sep(line: str) -> bool:
    return bool(re.fullmatch(r"\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*", line))


def blocks(md: str) -> list[tuple]:
    """Markdown -> [(kind, data)]: heading (level, text), para (text), bullet (level, text),
    number (level, text), table (rows), pagebreak, notes (text)."""
    out: list[tuple] = []
    lines = md.replace("\r\n", "\n").replace("\t", "    ").split("\n")
    i, para = 0, []

    def flush():
        if para:
            out.append(("para", " ".join(x.strip() for x in para)))
            para.clear()

    while i < len(lines):
        line = lines[i]
        s = line.strip()
        if not s:
            flush(); i += 1; continue
        if s.startswith("```"):
            flush(); i += 1; continue  # code fences: keep the content as plain paragraphs
        m = re.match(r"^(#{1,6})\s+(.*)$", s)
        if m:
            flush(); out.append(("heading", len(m.group(1)), m.group(2).strip().strip("#").strip())); i += 1; continue
        if re.fullmatch(r"(-{3,}|\*{3,}|_{3,})", s):
            flush(); out.append(("pagebreak",)); i += 1; continue
        if s.lower().startswith(("notes:", "speaker notes:")):
            flush(); out.append(("notes", s.split(":", 1)[1].strip())); i += 1; continue
        if "|" in s and i + 1 < len(lines) and _is_sep(lines[i + 1]):
            flush()
            rows = [_cells(s)]
            i += 2
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                rows.append(_cells(lines[i]))
                i += 1
            width = max(len(r) for r in rows)
            out.append(("table", [r + [""] * (width - len(r)) for r in rows]))
            continue
        m = re.match(r"^(\s*)([-*+•])\s+(.*)$", line)
        if m:
            flush(); out.append(("bullet", min(len(m.group(1)) // 2, 4), m.group(3).strip())); i += 1; continue
        m = re.match(r"^(\s*)\d+[.)]\s+(.*)$", line)
        if m:
            flush(); out.append(("number", min(len(m.group(1)) // 2, 4), m.group(2).strip())); i += 1; continue
        para.append(line)
        i += 1
    flush()
    return out


INLINE = re.compile(r"(\*\*[^*]+\*\*|__[^_]+__|\*[^*\s][^*]*\*|_[^_\s][^_]*_|`[^`]+`)")


def runs(text: str) -> list[tuple[str, bool, bool]]:
    """'**a** b *c*' -> [(text, bold, italic)]. Links [x](url) become 'x'."""
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text).replace("\\|", "|")
    out = []
    for part in INLINE.split(text):
        if not part:
            continue
        if part[:2] in ("**", "__") and part[-2:] == part[:2] and len(part) > 4:
            out.append((part[2:-2], True, False))
        elif part[0] in "*_" and part[-1] == part[0] and len(part) > 2:
            out.append((part[1:-1], False, True))
        elif part[0] == "`" and part[-1] == "`":
            out.append((part[1:-1], False, False))
        else:
            out.append((part, False, False))
    return out


def plain(text: str) -> str:
    return "".join(t for t, _, _ in runs(text))


# ------------------------------------------------------------------ Word
def make_word(md: str, path: Path) -> str:
    from docx import Document
    from docx.enum.text import WD_BREAK
    from docx.shared import Pt

    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(11)
    counts = {"headings": 0, "paragraphs": 0, "list items": 0, "tables": 0}

    def add_runs(p, text):
        for t, b, it in runs(text):
            r = p.add_run(t)
            r.bold, r.italic = b or None, it or None

    first = True
    for b in blocks(md):
        kind = b[0]
        if kind == "heading":
            level = 0 if (b[1] == 1 and first) else min(b[1], 4)
            doc.add_heading(plain(b[2]), level=level)
            counts["headings"] += 1
        elif kind == "para":
            add_runs(doc.add_paragraph(), b[1]); counts["paragraphs"] += 1
        elif kind == "notes":
            add_runs(doc.add_paragraph(), "*Notes:* " + b[1]); counts["paragraphs"] += 1
        elif kind in ("bullet", "number"):
            style = ("List Bullet" if kind == "bullet" else "List Number") + (f" {b[1] + 1}" if b[1] else "")
            try:
                p = doc.add_paragraph(style=style)
            except KeyError:
                p = doc.add_paragraph(style="List Bullet" if kind == "bullet" else "List Number")
            add_runs(p, b[2]); counts["list items"] += 1
        elif kind == "table":
            rows = b[1]
            t = doc.add_table(rows=len(rows), cols=len(rows[0]))
            t.style = "Table Grid"
            for r, row in enumerate(rows):
                for c, val in enumerate(row):
                    cell = t.cell(r, c)
                    cell.text = ""
                    p = cell.paragraphs[0]
                    for txt, bold, it in runs(val):
                        run = p.add_run(txt)
                        run.bold = True if r == 0 else (bold or None)
                        run.italic = it or None
            doc.add_paragraph()
            counts["tables"] += 1
        elif kind == "pagebreak":
            doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        first = False if kind != "pagebreak" else first
    doc.save(path)
    return ", ".join(f"{v} {k}" for k, v in counts.items() if v) or "empty"


# ------------------------------------------------------------------ Excel
_FUNC = re.compile(r"([A-Za-z][A-Za-z0-9_.]*)\s*\(")


def safe_formula(value: str) -> bool:
    f = value[1:]
    if not f or len(f) > 500:
        return False
    # | is how DDE starts programs, [ ] point at other files, :// at the web. Sheet!A1 is fine.
    if re.search(r"[|\[\]{}\\]|://|\bDDE\b", f, re.IGNORECASE):
        return False
    g = re.sub(r'"[^"]*"', '""', f)                 # text in quotes can't do anything
    g = re.sub(r"('[^']+'|[A-Za-z_][\w.]*)!", "", g)  # sheet names in Sheet!A1
    names = {n.upper() for n in _FUNC.findall(g)}
    if not names <= SAFE_FUNCTIONS:
        return False
    # Every other word must be a cell or range reference (A1, $B$2, C:C) or TRUE/FALSE, not a
    # defined name that could point somewhere else.
    h = _FUNC.sub("(", g)
    for m in re.finditer(r"\$?[A-Za-z_][\w.$]*", h):
        word, before, after = m.group(), h[:m.start()].rstrip()[-1:], h[m.end():].lstrip()[:1]
        if word.upper() in ("TRUE", "FALSE") or re.fullmatch(r"\$?[A-Za-z]{1,3}\$?\d+", word):
            continue
        if re.fullmatch(r"\$?[A-Za-z]{1,3}", word) and ":" in (before, after):
            continue  # a whole column, as in A:A
        return False
    return True


NUM = re.compile(r"^[-+]?(\d{1,3}(,\d{3})+|\d+)(\.\d+)?$")


def cell_value(raw: str):
    """Text from a table cell -> (value, number_format or None)."""
    s = plain(raw).strip()
    if not s:
        return None, None
    if s.startswith("="):
        return (s, None) if safe_formula(s) else ("'" + s, None)
    if NUM.match(s):
        n = float(s.replace(",", ""))
        return (int(n) if n.is_integer() and "." not in s else n), None
    m = re.fullmatch(r"([-+]?\d+(?:\.\d+)?)\s*%", s)
    if m:
        return float(m.group(1)) / 100, "0%" if "." not in m.group(1) else "0.0%"
    m = re.fullmatch(r"R\s?([-+]?(?:\d{1,3}(?:[ ,]\d{3})+|\d+)(?:\.\d{1,2})?)", s)
    if m:
        return float(m.group(1).replace(",", "").replace(" ", "")), '"R" #,##0.00'
    for fmt, xl in (("%Y-%m-%d", "yyyy-mm-dd"), ("%d/%m/%Y", "dd/mm/yyyy"), ("%Y/%m/%d", "yyyy/mm/dd")):
        try:
            return datetime.datetime.strptime(s, fmt).date(), xl
        except ValueError:
            pass
    return s, None


def make_excel(md: str, path: Path) -> str:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    tables, heading, notes = [], "", []
    for b in blocks(md):
        if b[0] == "heading":
            heading = plain(b[2])
        elif b[0] == "table":
            tables.append((heading, b[1]))
            heading = ""
        elif b[0] in ("para", "bullet", "number", "notes"):
            notes.append(plain(b[-1]))
    if not tables:
        raise ValueError("No table found. For Excel, write the rows as a Markdown table "
                         "(| Column | Column | then a | --- | --- | line, then one row per line).")
    wb = Workbook()
    wb.remove(wb.active)
    used, kept_text = set(), 0
    for n, (title, rows) in enumerate(tables, 1):
        name = re.sub(r"[\[\]:*?/\\]", " ", title or f"Sheet{n}").strip()[:31] or f"Sheet{n}"
        base, k = name, 2
        while name.lower() in used:
            name = f"{base[:28]} {k}"; k += 1
        used.add(name.lower())
        ws = wb.create_sheet(name)
        for r, row in enumerate(rows, 1):
            for c, raw in enumerate(row, 1):
                if r == 1:
                    ws.cell(r, c, plain(raw))
                    continue
                v, fmt = cell_value(raw)
                if isinstance(v, str) and v.startswith("'="):
                    kept_text += 1
                    cell = ws.cell(r, c)
                    cell.value, cell.data_type = v[1:], "s"  # stored as text, never as a formula
                    continue
                cell = ws.cell(r, c, v)
                if fmt:
                    cell.number_format = fmt
        header_fill = PatternFill("solid", fgColor="3A2A55")
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = header_fill
            cell.alignment = Alignment(vertical="center", wrap_text=True)
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for c in range(1, len(rows[0]) + 1):
            width = max(len(plain(r[c - 1])) for r in rows if c - 1 < len(r))
            ws.column_dimensions[get_column_letter(c)].width = max(10, min(width + 3, 60))
    if notes:
        ws = wb.create_sheet("Notes")
        for r, t in enumerate(notes, 1):
            ws.cell(r, 1, t)
        ws.column_dimensions["A"].width = 100
    wb.save(path)
    desc = "; ".join(f"sheet '{wb.worksheets[i].title}': {len(t[1]) - 1} rows x {len(t[1][0])} columns"
                     for i, t in enumerate(tables))
    if kept_text:
        desc += f"; {kept_text} formula(s) kept as text because they weren't on the safe list"
    return desc


# ------------------------------------------------------------------ PowerPoint
def make_powerpoint(md: str, path: Path) -> str:
    from pptx import Presentation
    from pptx.util import Inches, Pt

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)  # 16:9
    slides: list[dict] = []
    cur = None
    bl = blocks(md)
    for i, b in enumerate(bl):
        if b[0] == "heading":
            # Only # and ## start a slide. A ### (or a heading straight after another, with
            # nothing in between) is a bold line on the current slide, not an empty slide.
            if cur is not None and (b[1] >= 3 or not (cur["items"] or cur["table"] or cur["notes"])):
                cur["items"].append((-1, f"**{plain(b[2])}**"))
                continue
            cur = {"title": plain(b[2]), "items": [], "notes": [], "table": None,
                   "cover": b[1] == 1 and not slides}
            slides.append(cur)
            continue
        if cur is None:
            cur = {"title": "", "items": [], "notes": [], "table": None, "cover": False}
            slides.append(cur)
        if b[0] in ("bullet", "number"):
            cur["items"].append((b[1], b[2]))
        elif b[0] == "para":
            cur["items"].append((-1, b[1]))
        elif b[0] == "notes":
            cur["notes"].append(plain(b[1]))
        elif b[0] == "table" and cur["table"] is None:
            cur["table"] = b[1]
    if not slides:
        raise ValueError("Nothing to put on slides. Start each slide with a ## heading.")

    def fill(tf, items):
        tf.clear()
        first = True
        for level, text in items:
            p = tf.paragraphs[0] if first else tf.add_paragraph()
            first = False
            p.level = max(level, 0)
            for t, bold, it in runs(text):
                r = p.add_run()
                r.text, r.font.bold, r.font.italic = t, bold or None, it or None
            if level < 0:
                p.level = 0

    for s in slides:
        if s["cover"]:
            slide = prs.slides.add_slide(prs.slide_layouts[0])
            slide.shapes.title.text = s["title"]
            sub = [plain(t) for _, t in s["items"]]
            if len(slide.placeholders) > 1:
                slide.placeholders[1].text = "\n".join(sub[:3])
        else:
            slide = prs.slides.add_slide(prs.slide_layouts[1 if s["items"] or not s["table"] else 5])
            slide.shapes.title.text = s["title"]
            body = next((ph for ph in slide.placeholders if ph.placeholder_format.idx == 1), None)
            if s["table"]:
                if body is not None:
                    body._element.getparent().remove(body._element)
                rows = s["table"]
                top = Inches(1.6)
                if s["items"]:
                    box = slide.shapes.add_textbox(Inches(0.6), Inches(1.4), Inches(12), Inches(1))
                    fill(box.text_frame, s["items"][:3])
                    top = Inches(2.5)
                shape = slide.shapes.add_table(len(rows), len(rows[0]), Inches(0.6), top, Inches(12.1),
                                               Inches(0.4) * len(rows))
                for r, row in enumerate(rows):
                    for c, val in enumerate(row):
                        cell = shape.table.cell(r, c)
                        cell.text = plain(val)
                        for p in cell.text_frame.paragraphs:
                            for run in p.runs:
                                run.font.size = Pt(14 if len(rows) < 8 else 11)
            elif body is not None:
                fill(body.text_frame, s["items"])
        if s["notes"]:
            slide.notes_slide.notes_text_frame.text = "\n".join(s["notes"])
    prs.save(path)
    return f"{len(slides)} slides"


MAKERS = {"word": make_word, "excel": make_excel, "powerpoint": make_powerpoint}


def reopen_check(path: Path, kind: str) -> str:
    """Open the saved file again with the same library, as a check it isn't broken."""
    if kind == "word":
        from docx import Document
        return f"{len(Document(path).paragraphs)} paragraphs read back"
    if kind == "excel":
        from openpyxl import load_workbook
        wb = load_workbook(path)
        return f"{len(wb.worksheets)} sheet(s) read back"
    from pptx import Presentation
    return f"{len(Presentation(path).slides)} slides read back"


def make(kind: str, name: str, content: str, folder: Path) -> tuple[Path, str]:
    """Make the file; returns (path, what's in it). Raises ValueError with a message for Athena."""
    kind = ALIASES.get(str(kind).lower().strip(), str(kind).lower().strip())
    if kind not in KINDS:
        raise ValueError("kind must be word, excel or powerpoint.")
    content = str(content or "")
    if not content.strip():
        raise ValueError("No content given. Put the whole document, written in Markdown, in content.")
    if len(content) > MAX_CONTENT:
        raise ValueError(f"That's too long ({len(content)} characters; the limit is {MAX_CONTENT}).")
    folder.mkdir(parents=True, exist_ok=True)
    path = free_path(folder, name, KINDS[kind])
    try:
        summary = MAKERS[kind](content, path)
    except Exception:
        path.unlink(missing_ok=True)
        raise
    return path, summary


SAMPLE_WORD = """# Ticket handling guide
A short guide for the **support team**.

## Steps
1. Log the ticket
2. Set the priority
   - Use *High* only for outages

## Owners
| Area | Owner | Hours |
| --- | --- | --- |
| Billing | Thandi | 08:00–17:00 |
| Cards | Sipho | 09:00–18:00 |
"""
SAMPLE_EXCEL = """## Tickets
| Ticket | Opened | Status | Hours | Cost | Done |
| --- | --- | --- | --- | --- | --- |
| T-1001 | 2026-12-01 | Open | 3.5 | R 1,200.00 | 50% |
| T-1002 | 2026-12-03 | Closed | 2 | R 800 | 100% |
| Total | | | =SUM(D2:D3) | =SUM(E2:E3) | |
| Bad | | | =WEBSERVICE("http://x") | =cmd|' /c calc'!A0 | |
"""
SAMPLE_PPT = """# Quarterly review
December 2026

## Highlights
- Tickets down 12%
  - Mostly billing
- New loyalty partner
Notes: Mention the partner by name.

## Numbers
| Month | Tickets |
| --- | --- |
| Oct | 410 |
| Nov | 362 |
"""

if __name__ == "__main__" and "--selftest" in sys.argv:
    import tempfile
    d = Path(tempfile.mkdtemp(prefix="athena-files-"))
    for kind, md in (("word", SAMPLE_WORD), ("excel", SAMPLE_EXCEL), ("powerpoint", SAMPLE_PPT)):
        p, s = make(kind, "Self test: <demo>", md, d)
        print(kind, p.name, "|", s, "|", reopen_check(p, kind))
    p, _ = make("word", "Self test: <demo>", SAMPLE_WORD, d)
    print("no overwrite:", p.name)
    print("folder:", d)

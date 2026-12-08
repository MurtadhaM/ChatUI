"""File parsers: extract text/knowledge from any common file type.

Returns a list of parts: [{"section": str | None, "text": str}, ...]
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import shutil
import zipfile
from pathlib import Path

MAX_TEXT_CHARS = 100_000
PDF_PAGE_CHARS = 12_000
EXCEL_MAX_ROWS = 500
EXCEL_MAX_COLS = 40

TEXT_EXTS = {
    ".txt", ".md", ".markdown", ".rst", ".log", ".json", ".xml", ".yml", ".yaml",
    ".ini", ".cfg", ".conf", ".toml", ".py", ".js", ".ts", ".tsx", ".jsx",
    ".html", ".css", ".scss", ".sql", ".sh", ".bash", ".ps1", ".bat", ".java",
    ".cs", ".go", ".rs", ".rb", ".php", ".c", ".cpp", ".h",
}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".tiff", ".tif", ".webp", ".ico", ".svg"}


class ParseError(RuntimeError):
    pass


def parse_file(path: Path) -> list[dict]:
    ext = path.suffix.lower()
    if ext in {".xlsx", ".xlsm"}:
        return _parse_excel(path)
    if ext == ".xls":
        return _parse_xls(path)
    if ext == ".docx":
        return _parse_docx(path)
    if ext == ".pptx":
        return _parse_pptx(path)
    if ext == ".pdf":
        return _parse_pdf(path)
    if ext in {".csv", ".tsv"}:
        return _parse_csv(path)
    if ext in IMAGE_EXTS:
        return _parse_image(path)
    if ext == ".eml":
        return _parse_eml(path)
    if ext == ".zip":
        return _parse_zip(path)
    if ext == ".json":
        return _parse_json(path)
    if ext in TEXT_EXTS:
        return _parse_text(path)
    return _parse_binary(path)


# ------------------------------------------------------------------ Excel --
def _parse_excel(path: Path) -> list[dict]:
    from openpyxl import load_workbook

    wb = load_workbook(str(path), read_only=True, data_only=True)
    parts: list[dict] = []
    for ws in wb.worksheets:
        lines: list[str] = []
        row_count = 0
        for row in ws.iter_rows(values_only=True):
            row_count += 1
            if len(lines) >= EXCEL_MAX_ROWS:
                continue
            cells = ["" if v is None else str(v) for v in row[:EXCEL_MAX_COLS]]
            if any(c.strip() for c in cells):
                lines.append(" | ".join(cells))
        dims = f"~{ws.max_row or row_count} rows x {ws.max_column or 0} cols"
        header = f"[Excel] {path.name} - sheet '{ws.title}' ({dims})"
        body = "\n".join(lines) if lines else "(empty sheet)"
        if row_count > EXCEL_MAX_ROWS:
            body += f"\n... ({row_count - EXCEL_MAX_ROWS} more rows truncated)"
        parts.append({"section": f"Sheet: {ws.title}", "text": f"{header}\n{body}"})
    wb.close()
    return parts


def _parse_xls(path: Path) -> list[dict]:
    try:
        import xlrd
    except ImportError as exc:  # pragma: no cover
        raise ParseError(
            "Legacy .xls needs the 'xlrd' package (pip install xlrd) — or save as .xlsx."
        ) from exc
    book = xlrd.open_workbook(str(path))
    parts: list[dict] = []
    for si in range(book.nsheets):
        sheet = book.sheet_by_index(si)
        lines = []
        for r in range(min(sheet.nrows, EXCEL_MAX_ROWS)):
            cells = ["" if v is None else str(v) for v in sheet.row_values(r)[:EXCEL_MAX_COLS]]
            if any(c.strip() for c in cells):
                lines.append(" | ".join(cells))
        header = f"[Excel] {path.name} - sheet '{sheet.name}' ({sheet.nrows} rows x {sheet.ncols} cols)"
        parts.append({
            "section": f"Sheet: {sheet.name}",
            "text": f"{header}\n" + ("\n".join(lines) or "(empty sheet)"),
        })
    return parts


# ------------------------------------------------------------- Office docs --
def _parse_docx(path: Path) -> list[dict]:
    from docx import Document

    doc = Document(str(path))
    lines = [p.text for p in doc.paragraphs if p.text.strip()]
    for t_idx, table in enumerate(doc.tables, 1):
        lines.append(f"[Table {t_idx}]")
        for row in table.rows:
            lines.append(" | ".join(c.text.strip().replace("\n", " ") for c in row.cells))
    text = "\n".join(lines).strip()
    if not text:
        raise ParseError("No extractable text in this Word document.")
    return [{"section": None, "text": text[:MAX_TEXT_CHARS]}]


def _parse_pptx(path: Path) -> list[dict]:
    from pptx import Presentation
    from pptx.enum.shapes import MSO_SHAPE_TYPE

    prs = Presentation(str(path))
    parts: list[dict] = []
    total = len(prs.slides)
    for i, slide in enumerate(prs.slides, 1):
        lines = [f"[PowerPoint] {path.name} - slide {i}/{total}"]
        try:
            for shape in slide.shapes:
                if shape.has_text_frame:
                    txt = shape.text_frame.text.strip()
                    if txt:
                        lines.append(txt)
                if getattr(shape, "has_table", False):
                    for row in shape.table.rows:
                        lines.append(" | ".join(c.text.strip() for c in row.cells))
                if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
                    lines.append("[Image on slide]")
        except Exception:  # noqa: BLE001
            lines.append("(some shapes could not be read)")
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                lines.append(f"[Speaker notes] {notes}")
        if len(lines) > 1:
            parts.append({"section": f"Slide {i}", "text": "\n".join(lines)[:MAX_TEXT_CHARS]})
    if not parts:
        raise ParseError("No extractable text in this PowerPoint deck.")
    return parts


def _parse_pdf(path: Path) -> list[dict]:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    parts: list[dict] = []
    failed = 0
    for i, page in enumerate(reader.pages, 1):
        try:
            text = (page.extract_text() or "").strip()
        except Exception:  # noqa: BLE001
            text, failed = "", failed + 1
        if text:
            parts.append({
                "section": f"Page {i}",
                "text": f"[PDF] {path.name} - page {i}\n{text[:PDF_PAGE_CHARS]}",
            })
    if not parts:
        raise ParseError(
            "No extractable text (likely a scanned/image PDF). OCR for PDFs is not available."
        )
    if failed:
        parts.append({"section": None, "text": f"[{failed} page(s) could not be extracted]"})
    return parts


# ------------------------------------------------------------------- CSV ----
def _parse_csv(path: Path) -> list[dict]:
    delimiter = "\t" if path.suffix.lower() == ".tsv" else ","
    rows: list[str] = []
    total = 0
    with open(path, "r", encoding="utf-8", errors="replace", newline="") as fh:
        for row in csv.reader(fh, delimiter=delimiter):
            total += 1
            if len(rows) < 400:
                rows.append(" | ".join(str(c) for c in row[:EXCEL_MAX_COLS]))
    header = f"[CSV] {path.name} - {total} rows"
    if total > len(rows):
        header += f" (showing first {len(rows)})"
    return [{"section": None, "text": header + "\n" + ("\n".join(rows) or "(empty)")}]


# ---------------------------------------------------------------- Images ----
def _parse_image(path: Path) -> list[dict]:
    lines = [f"[Image] {path.name}"]
    try:
        from PIL import Image

        with Image.open(path) as im:
            lines.append(f"Format: {im.format} | Size: {im.size[0]}x{im.size[1]} px | Mode: {im.mode}")
            exif = im.getexif()
            if exif:
                for tag, label in ((271, "Make"), (272, "Model"), (306, "DateTime"), (305, "Software")):
                    if tag in exif:
                        lines.append(f"{label}: {exif[tag]}")
    except ImportError:
        lines.append("(Pillow not installed — image metadata unavailable)")
    ocr = _ocr_text(path)
    if ocr:
        lines.append(f"[OCR text]\n{ocr}")
    else:
        lines.append("(No OCR text — install Tesseract + 'pytesseract' to read text inside images.)")
    return [{"section": None, "text": "\n".join(lines)}]


def _ocr_text(path: Path) -> str:
    try:
        import pytesseract
        from PIL import Image
    except ImportError:
        return ""
    if not shutil.which("tesseract"):
        return ""
    try:
        with Image.open(path) as im:
            return pytesseract.image_to_string(im).strip()[:8000]
    except Exception:  # noqa: BLE001
        return ""


# ------------------------------------------------------------------ Email ---
def _parse_eml(path: Path) -> list[dict]:
    from email import policy
    from email.parser import BytesParser

    with open(path, "rb") as fh:
        msg = BytesParser(policy=policy.default).parse(fh)
    lines = [
        f"[Email] {msg.get('Subject') or '(no subject)'}",
        f"From: {msg.get('From')}",
        f"To: {msg.get('To')}",
        f"Date: {msg.get('Date')}",
    ]
    body = ""
    try:
        if msg.is_multipart():
            for part in msg.walk():
                ct = part.get_content_type()
                if part.get_content_disposition() == "attachment":
                    continue
                if ct == "text/plain" and not body:
                    body = str(part.get_content())
                elif ct == "text/html" and not body:
                    body = re.sub(r"<[^>]+>", " ", str(part.get_content()))
        else:
            body = str(msg.get_content())
    except Exception:  # noqa: BLE001
        body = "(body could not be extracted)"
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    lines.append(body[:30_000])
    return [{"section": None, "text": "\n".join(lines)}]


# ---------------------------------------------------------------- Archive ---
def _parse_zip(path: Path) -> list[dict]:
    entries = []
    with zipfile.ZipFile(path) as zf:
        for info in zf.infolist()[:300]:
            entries.append(f"{info.filename} ({info.file_size:,} B)")
    return [{
        "section": None,
        "text": f"[Archive] {path.name} - {len(entries)}+ entries\n" + "\n".join(entries),
    }]


# ------------------------------------------------------------------- Text ---
def _parse_json(path: Path) -> list[dict]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    try:
        raw = json.dumps(json.loads(raw), indent=2, ensure_ascii=False)
    except json.JSONDecodeError:
        pass
    if len(raw) > MAX_TEXT_CHARS:
        raw = raw[:MAX_TEXT_CHARS] + "\n... (truncated)"
    return [{"section": None, "text": raw}]


def _parse_text(path: Path) -> list[dict]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    if len(raw) > MAX_TEXT_CHARS:
        raw = raw[:MAX_TEXT_CHARS] + "\n... (truncated)"
    return [{"section": None, "text": raw}]


# ---------------------------------------------------------------- Binary ----
_MAGIC = [
    (b"\x7fELF", "ELF executable"),
    (b"MZ", "Windows executable (PE)"),
    (b"%PDF", "PDF document"),
    (b"\x89PNG", "PNG image"),
    (b"GIF8", "GIF image"),
    (b"\xff\xd8\xff", "JPEG image"),
    (b"PK\x03\x04", "Zip-based container"),
    (b"\xd0\xcf\x11\xe0", "OLE2 compound (legacy Office)"),
    (b"Rar!", "RAR archive"),
    (b"7z\xbc\xaf", "7z archive"),
    (b"BM", "Bitmap image"),
    (b"OggS", "Ogg media"),
    (b"ID3", "MP3 audio"),
    (b"\x00\x00\x00 ftyp", "MP4 media"),
]


def _parse_binary(path: Path) -> list[dict]:
    size = path.stat().st_size
    with open(path, "rb") as fh:
        head = fh.read(16)
        blob = fh.read(2_000_000)
    sig = next((label for magic, label in _MAGIC if head.startswith(magic)), "Unknown binary")
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    strings = re.findall(rb"[\x20-\x7e]{8,}", blob)
    sample = "\n".join(s.decode("ascii", "replace") for s in strings[:120])
    text = (
        f"[Binary] {path.name}\nType: {sig}\nSize: {size:,} bytes\nSHA-256: {sha}\n"
        + (f"Embedded strings (sample):\n{sample}" if sample else "No readable strings.")
    )
    return [{"section": None, "text": text}]

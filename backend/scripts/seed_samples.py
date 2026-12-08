"""Create sample files in the knowledge folder to demo the parsers/indexer."""
from __future__ import annotations

from pathlib import Path

KNOWLEDGE = Path(__file__).resolve().parent.parent / "knowledge"


def seed() -> None:
    KNOWLEDGE.mkdir(parents=True, exist_ok=True)

    # 1. Markdown note
    (KNOWLEDGE / "project_overview.md").write_text(
        "# ChatUI Sample Knowledge\n\n"
        "This folder is watched by the ChatUI backend. Any file you drop here is\n"
        "parsed, chunked and indexed automatically - and re-indexed when it changes.\n\n"
        "## What the assistant knows\n\n"
        "- Quarterly revenue targets for 2026: Q1 1.2M, Q2 1.5M, Q3 1.8M, Q4 2.4M.\n"
        "- The Northwind migration project goes live on 15 March 2026.\n"
        "- Support escalation SLA: first response within 2 business hours.\n",
        encoding="utf-8",
    )

    # 2. Excel workbook
    try:
        from openpyxl import Workbook

        wb = Workbook()
        ws = wb.active
        ws.title = "Sales 2026"
        ws.append(["Region", "Q1", "Q2", "Q3", "Q4"])
        for region, vals in {
            "EMEA": [310000, 395000, 470000, 610000],
            "Americas": [520000, 610000, 725000, 980000],
            "APAC": [370000, 495000, 605000, 810000],
        }.items():
            ws.append([region, *vals])
        ws2 = wb.create_sheet("Targets")
        ws2.append(["Metric", "Plan", "Stretch"])
        ws2.append(["Revenue", 6900000, 8200000])
        ws2.append(["New logos", 48, 60])
        wb.save(KNOWLEDGE / "sales_targets_2026.xlsx")
    except ImportError:
        print("openpyxl missing - skipped xlsx sample")

    # 3. PowerPoint deck
    try:
        from pptx import Presentation
        from pptx.util import Inches, Pt

        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[0])
        slide.shapes.title.text = "Northwind Migration Plan"
        slide.placeholders[1].text = "Internal briefing - March 2026"

        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = "Migration phases"
        body = slide.placeholders[1].text_frame
        body.text = "Phase 1: Inventory and assessment (Jan)"
        body.add_paragraph().text = "Phase 2: Pilot migration of 2 departments (Feb)"
        body.add_paragraph().text = "Phase 3: Full cutover weekend of 14 March"
        body.add_paragraph().text = "Phase 4: Hypercare for 30 days post go-live"

        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = "Risks"
        body = slide.placeholders[1].text_frame
        body.text = "Data quality in legacy CRM (mitigation: cleansing sprints)"
        body.add_paragraph().text = "Partner API rate limits during cutover"

        prs.save(KNOWLEDGE / "northwind_migration.pptx")
    except ImportError:
        print("python-pptx missing - skipped pptx sample")

    # 4. Generated PNG (tests the image parser path)
    try:
        from PIL import Image, ImageDraw

        img = Image.new("RGB", (480, 240), "#1B1B21")
        d = ImageDraw.Draw(img)
        for i in range(480):
            d.line([(i, 0), (i, 240)], fill=(91 + i // 8, 95 + i // 6, 199 - i // 10))
        d.rectangle([40, 80, 440, 160], fill="#151519")
        d.text((60, 100), "ChatUI sample image - generated", fill="#FFFFFF")
        img.save(KNOWLEDGE / "sample_banner.png")
    except ImportError:
        print("Pillow missing - skipped png sample")

    # 5. Word document
    try:
        from docx import Document

        doc = Document()
        doc.add_heading("Expense Policy 2026", 0)
        doc.add_paragraph(
            "Maximum reimbursable per meal is 45 EUR. Flights must be booked "
            "economy class. Hotel cap is 140 EUR per night in EU cities."
        )
        doc.add_heading("Approval chain", level=1)
        doc.add_paragraph("Under 500 EUR: line manager. 500-2000 EUR: department head. "
                          "Over 2000 EUR: finance director.")
        doc.save(KNOWLEDGE / "expense_policy_2026.docx")
    except ImportError:
        print("python-docx missing - skipped docx sample")

    # 6. CSV
    (KNOWLEDGE / "support_tickets.csv").write_text(
        "ticket_id,priority,status,created,resolution_days\n"
        "T-1001,P1,resolved,2026-10-03,1\n"
        "T-1002,P3,resolved,2026-10-11,4\n"
        "T-1003,P2,resolved,2026-11-02,3\n"
        "T-1004,P1,resolved,2026-11-19,2\n"
        "T-1005,P2,open,2026-12-01,7\n",
        encoding="utf-8",
    )

    # 7. Minimal hand-built PDF (one page, extractable text)
    _seed_pdf()

    print(f"Sample knowledge files created in {KNOWLEDGE}")


def _seed_pdf() -> None:
    lines = [
        "ChatUI PDF test document",
        "Project Atlas - delivery milestones",
        "Milestone 1: platform kickoff (done, week 2)",
        "Milestone 2: data migration dry-run (week 6)",
        "Milestone 3: user acceptance testing (week 9)",
        "Milestone 4: production go-live (week 12)",
    ]
    content = "BT /F1 12 Tf 72 720 Td 18 TL\n"
    for i, line in enumerate(lines):
        escaped = line.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
        if i == 0:
            content += f"({escaped}) Tj T*\n"
        else:
            content += f"({escaped}) Tj T*\n"
    content += "ET"

    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        ("<< /Length %d >>\nstream\n%s\nendstream" % (len(content), content)).encode("latin-1"),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = b"%PDF-1.4\n"
    offsets = []
    for i, body in enumerate(objs, 1):
        offsets.append(len(out))
        out += f"{i} 0 obj\n".encode() + body + b"\nendobj\n"
    xref_pos = len(out)
    out += f"xref\n0 {len(objs)+1}\n".encode()
    out += b"0000000000 65535 f \n"
    for off in offsets:
        out += ("%010d 00000 n \n" % off).encode()
    out += (
        f"trailer\n<< /Size {len(objs)+1} /Root 1 0 R >>\n"
        f"startxref\n{xref_pos}\n%%EOF"
    ).encode()
    (KNOWLEDGE / "project_atlas.pdf").write_bytes(out)


if __name__ == "__main__":
    seed()

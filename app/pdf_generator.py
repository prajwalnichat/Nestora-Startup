from io import BytesIO
from pathlib import Path
from typing import Any, Dict

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.config import BASE_DIR, BRAND_NAME, SUPPORT_EMAIL, SUPPORT_PHONE


NAVY = colors.HexColor("#0F2544")
TEAL = colors.HexColor("#0D9488")
SLATE = colors.HexColor("#475569")
LIGHT_BG = colors.HexColor("#F8FAFC")
BORDER = colors.HexColor("#CBD5E1")
RISK_COLORS = {
    "Low": colors.HexColor("#059669"),
    "Medium": colors.HexColor("#D97706"),
    "High": colors.HexColor("#DC2626"),
}


def _resolve_local_image(img_url: str) -> Path | None:
    if not img_url:
        return None
    clean = img_url.lstrip("/")
    candidate = BASE_DIR / clean
    if candidate.exists() and candidate.is_file():
        return candidate
    return None


def generate_inspection_pdf(report: Dict[str, Any]) -> bytes:
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=16 * mm,
        leftMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"Property Health Report - {report['report_code']}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "NestoraTitle", parent=styles["Heading1"], fontSize=18, textColor=colors.white, leading=22, spaceAfter=2
    )
    sub_style = ParagraphStyle(
        "NestoraSub", parent=styles["Normal"], fontSize=9.5, textColor=colors.HexColor("#CCFBF1"), leading=13
    )
    section_style = ParagraphStyle(
        "SectionH2", parent=styles["Heading2"], fontSize=12, textColor=NAVY, spaceBefore=10, spaceAfter=5
    )
    body_style = ParagraphStyle(
        "Body", parent=styles["Normal"], fontSize=9.5, textColor=colors.HexColor("#1E293B"), leading=14
    )
    muted_style = ParagraphStyle(
        "Muted", parent=styles["Normal"], fontSize=8.5, textColor=SLATE, leading=12
    )

    story = []

    # Header Banner
    header_tbl = Table(
        [[
            Paragraph(f"<b>{BRAND_NAME} Property Health &amp; Thermal Inspection Report</b>", title_style),
            Paragraph(f"<b>Report ID:</b> {report['report_code']}<br/><b>Date:</b> {report['inspection_date']}", sub_style),
        ]],
        colWidths=[125 * mm, 53 * mm],
    )
    header_tbl.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), NAVY),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
            ("TOPPADDING", (0, 0), (-1, -1), 10),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
        ])
    )
    story.append(header_tbl)
    story.append(Spacer(1, 8))

    # Property & Score Summary Table
    risk = report.get("overall_risk", "Medium")
    risk_color = RISK_COLORS.get(risk, TEAL)
    meta_data = [
        [
            Paragraph(f"<b>Property:</b> {report['property_title']}<br/><b>Address:</b> {report['property_address']}<br/><b>Inspector:</b> {report['inspector_name']}", body_style),
            Paragraph(f"<b>Condition Score</b><br/><font size='18' color='#0D9488'><b>{report['condition_score']}/100</b></font>", body_style),
            Paragraph(f"<b>Overall Risk</b><br/><font size='13'><b>{risk} Risk</b></font><br/><b>Est. Repair:</b> INR {report['total_estimated_cost']:,}", body_style),
        ]
    ]
    meta_tbl = Table(meta_data, colWidths=[96 * mm, 38 * mm, 44 * mm])
    meta_tbl.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), LIGHT_BG),
            ("BOX", (0, 0), (-1, -1), 0.75, BORDER),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER),
            ("TEXTCOLOR", (2, 0), (2, 0), risk_color),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("PADDING", (0, 0), (-1, -1), 8),
        ])
    )
    story.append(meta_tbl)
    story.append(Spacer(1, 8))

    story.append(Paragraph("Executive Summary", section_style))
    story.append(Paragraph(report["summary"], body_style))

    story.append(Paragraph("Methodology Breakdown (Visual vs Thermal vs Structural)", section_style))
    method_tbl = Table(
        [
            [Paragraph("<b>Visual Inspection</b>", body_style), Paragraph(report["visual_findings"], body_style)],
            [Paragraph("<b>Thermal Imaging Scan</b>", body_style), Paragraph(report["thermal_findings"], body_style)],
            [Paragraph("<b>Structural Scope &amp; Disclaimer</b>", body_style), Paragraph(report["structural_note"], body_style)],
        ],
        colWidths=[48 * mm, 130 * mm],
    )
    method_tbl.setStyle(
        TableStyle([
            ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
            ("INNERGRID", (0, 0), (-1, -1), 0.5, BORDER),
            ("BACKGROUND", (0, 0), (0, -1), LIGHT_BG),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("PADDING", (0, 0), (-1, -1), 6),
        ])
    )
    story.append(method_tbl)

    # Visual + Thermal Evidence Images if available
    opt_path = _resolve_local_image(report.get("optical_image", ""))
    therm_path = _resolve_local_image(report.get("thermal_image", ""))
    if opt_path or therm_path:
        story.append(Paragraph("Optical &amp; Thermal Scan Evidence", section_style))
        img_row = []
        cap_row = []
        if opt_path:
            img_row.append(Image(str(opt_path), width=84 * mm, height=48 * mm))
            cap_row.append(Paragraph("<b>Optical Inspection Capture</b>", muted_style))
        if therm_path:
            img_row.append(Image(str(therm_path), width=84 * mm, height=48 * mm))
            cap_row.append(Paragraph("<b>Infrared Thermal Scan Capture</b>", muted_style))
        if len(img_row) == 1:
            img_row.append("")
            cap_row.append("")
        img_tbl = Table([img_row, cap_row], colWidths=[89 * mm, 89 * mm])
        img_tbl.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"), ("PADDING", (0, 0), (-1, -1), 4)]))
        story.append(img_tbl)

    # Defects Table
    story.append(Paragraph("Detected Defects &amp; Recommended Solutions", section_style))
    defect_rows = [
        [
            Paragraph("<b>Area &amp; Method</b>", body_style),
            Paragraph("<b>Risk</b>", body_style),
            Paragraph("<b>Observation</b>", body_style),
            Paragraph("<b>Recommended Solution</b>", body_style),
            Paragraph("<b>Est. Cost</b>", body_style),
        ]
    ]
    for d in report.get("defects_json", []):
        defect_rows.append([
            Paragraph(f"<b>{d.get('area', '')}</b><br/><font size='7.5' color='#475569'>{d.get('method', '')}</font>", muted_style),
            Paragraph(f"<b>{d.get('risk', 'Low')}</b>", body_style),
            Paragraph(d.get("description", ""), muted_style),
            Paragraph(d.get("solution", ""), muted_style),
            Paragraph(f"INR {int(d.get('estimated_cost', 0)):,}", body_style),
        ])

    defects_tbl = Table(defect_rows, colWidths=[38 * mm, 16 * mm, 48 * mm, 52 * mm, 24 * mm], repeatRows=1)
    defects_tbl.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
            ("INNERGRID", (0, 0), (-1, -1), 0.4, BORDER),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("PADDING", (0, 0), (-1, -1), 5),
        ])
    )
    story.append(defects_tbl)
    story.append(Spacer(1, 10))

    story.append(
        Paragraph(
            f"Generated by {BRAND_NAME} Diagnostics &bull; Contact: {SUPPORT_PHONE} | {SUPPORT_EMAIL} &bull; Non-destructive inspection report.",
            muted_style,
        )
    )

    doc.build(story)
    return buffer.getvalue()

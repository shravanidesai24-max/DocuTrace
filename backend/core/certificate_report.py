"""
PDF report generator for the AI Certificate Verification module.

Produces a printable verification report containing the verdict, trust score,
trusted-registry details, QR/hash status, field-by-field comparison, tamper
signals and recommended actions.
"""

from __future__ import annotations

import io
from typing import Any, Dict, List

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


VERDICT_COLORS = {
    "VERIFIED": colors.HexColor("#047857"),
    "SUSPICIOUS": colors.HexColor("#b45309"),
    "INVALID": colors.HexColor("#be123c"),
}

STATUS_COLORS = {
    "PASS": colors.HexColor("#047857"),
    "MATCH": colors.HexColor("#047857"),
    "FAIL": colors.HexColor("#be123c"),
    "MISMATCH": colors.HexColor("#be123c"),
    "WARN": colors.HexColor("#b45309"),
    "PARTIAL": colors.HexColor("#b45309"),
    "NOT_AVAILABLE": colors.HexColor("#64748b"),
    "NOT_DETECTED": colors.HexColor("#64748b"),
}


def _escape(value: Any) -> str:
    text = "" if value is None else str(value)
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _p(text: Any, style: ParagraphStyle) -> Paragraph:
    return Paragraph(_escape(text).replace("\n", "<br/>"), style)


def generate_certificate_verification_pdf(report: Dict[str, Any]) -> bytes:
    """Builds the verification report PDF and returns the raw bytes."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
        title=f"DocuTrace Certificate Verification Report — {report.get('id', '')}",
        author="DocuTrace",
    )

    styles = getSampleStyleSheet()
    body = ParagraphStyle("Body", parent=styles["BodyText"], fontSize=8.5, leading=11, alignment=TA_LEFT)
    small = ParagraphStyle("Small", parent=body, fontSize=7.4, leading=9.2, textColor=colors.HexColor("#475569"))
    cell = ParagraphStyle("Cell", parent=body, fontSize=7.4, leading=9.2)
    cell_bold = ParagraphStyle("CellBold", parent=cell, fontName="Helvetica-Bold")
    h1 = ParagraphStyle("H1", parent=styles["Heading1"], fontSize=19, leading=22, textColor=colors.HexColor("#0f172a"))
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=11.5, leading=14, textColor=colors.HexColor("#0f172a"),
                        spaceBefore=8, spaceAfter=4)
    verdict_style = ParagraphStyle(
        "Verdict", parent=h1, fontSize=15, leading=18,
        textColor=VERDICT_COLORS.get(str(report.get("verdict", "")).upper(), colors.black),
    )

    story: List[Any] = []

    # Header
    story.append(Paragraph("DocuTrace", h1))
    story.append(Paragraph("AI Certificate Verification &amp; Tampering Detection Report", small))
    story.append(Spacer(1, 3 * mm))

    verdict = str(report.get("verdict", "INVALID")).upper()
    trust = int(report.get("trust_score", 0) or 0)
    verdict_color = VERDICT_COLORS.get(verdict, colors.black)

    header_data = [
        [_p("VERDICT", cell_bold), _p("TRUST SCORE", cell_bold), _p("RISK SCORE", cell_bold)],
        [
            Paragraph(f"<b>{_escape(verdict)}</b>", verdict_style),
            Paragraph(f"<b>{trust}/100</b>", verdict_style),
            Paragraph(f"<b>{int(report.get('risk_score', 0) or 0)}/100</b>", verdict_style),
        ],
    ]
    header_table = Table(header_data, colWidths=[62 * mm, 55 * mm, 55 * mm])
    header_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2ff")),
        ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor("#c7d2fe")),
        ("INNERGRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#dbe3ff")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(header_table)
    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph(_escape(report.get("summary", "")), body))
    story.append(Spacer(1, 3 * mm))

    # Run details
    story.append(Paragraph("Verification Run", h2))
    file_info = report.get("file", {}) or {}
    registry = report.get("registry", {}) or {}
    qr = report.get("qr", {}) or {}
    hash_check = report.get("hash_check", {}) or {}
    details = [
        ["Report ID", report.get("id", "—")],
        ["Generated", report.get("created_at", "—")],
        ["Uploaded file", file_info.get("filename", report.get("filename", "—"))],
        ["File type / size", f"{file_info.get('mime_type', '—')} / {round((file_info.get('size_bytes') or 0) / 1024, 1)} KB"],
        ["SHA-256", file_info.get("sha256", "—")],
        ["Trusted record", registry.get("cert_id") or "Not found"],
        ["Registry lookup", registry.get("lookup_source") or "—"],
        ["QR status", f"{qr.get('format', 'NONE')} / signature {'valid' if qr.get('signature_valid') else 'not valid'}"],
        ["Hash comparison", hash_check.get("status", "NOT_AVAILABLE")],
        ["OCR engine", f"{(report.get('ocr') or {}).get('engine', '—')} ({(report.get('ocr') or {}).get('confidence', 0)}% confidence)"],
    ]
    detail_table = Table([[Paragraph(f"<b>{_escape(k)}</b>", cell), _p(v, cell)] for k, v in details],
                         colWidths=[42 * mm, 130 * mm])
    detail_table.setStyle(TableStyle([
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f3")),
        ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#eef2f7")),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f8faff")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(detail_table)

    # Field comparison
    story.append(Paragraph("Field-by-Field Comparison", h2))
    rows = [[
        Paragraph("<b>Field</b>", cell_bold),
        Paragraph("<b>Trusted registry</b>", cell_bold),
        Paragraph("<b>QR payload</b>", cell_bold),
        Paragraph("<b>Printed / OCR</b>", cell_bold),
        Paragraph("<b>Status</b>", cell_bold),
    ]]
    for field in report.get("fields", []) or []:
        status = str(field.get("status", "")).upper()
        rows.append([
            _p(field.get("label", field.get("field", "")), cell),
            _p(field.get("registry_value") or "—", cell),
            _p(field.get("qr_value") or "—", cell),
            _p(field.get("ocr_value") or "—", cell),
            Paragraph(
                f"<b>{_escape(status)}</b>",
                ParagraphStyle("Status", parent=cell, textColor=STATUS_COLORS.get(status, colors.black)),
            ),
        ])
    field_table = Table(rows, colWidths=[30 * mm, 42 * mm, 38 * mm, 42 * mm, 20 * mm], repeatRows=1)
    field_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2ff")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#c7d2fe")),
        ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#e2e8f3")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(field_table)

    # Mismatch details
    mismatches = report.get("mismatches", []) or []
    if mismatches:
        story.append(Paragraph("Mismatch Details", h2))
        for mismatch in mismatches:
            story.append(Paragraph(
                f"<b>{_escape(mismatch.get('label'))}</b> — "
                f"{_escape(mismatch.get('severity'))} / {_escape(mismatch.get('status'))} "
                f"({_escape(mismatch.get('source'))})",
                cell_bold,
            ))
            story.append(Paragraph(_escape(mismatch.get("message", "")), small))
            story.append(Spacer(1, 1.2 * mm))

    # Checks
    story.append(Paragraph("Verification Checklist", h2))
    check_rows = [[Paragraph("<b>Check</b>", cell_bold), Paragraph("<b>Status</b>", cell_bold),
                   Paragraph("<b>Detail</b>", cell_bold)]]
    for check in report.get("checks", []) or []:
        status = str(check.get("status", "")).upper()
        check_rows.append([
            _p(check.get("check", ""), cell),
            Paragraph(f"<b>{_escape(status)}</b>",
                      ParagraphStyle("CS", parent=cell, textColor=STATUS_COLORS.get(status, colors.black))),
            _p(check.get("detail", ""), cell),
        ])
    check_table = Table(check_rows, colWidths=[38 * mm, 22 * mm, 112 * mm], repeatRows=1)
    check_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2ff")),
        ("BOX", (0, 0), (-1, -1), 0.5, colors.HexColor("#c7d2fe")),
        ("INNERGRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#e2e8f3")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    story.append(check_table)

    # Findings + recommendations
    findings = report.get("findings", []) or []
    if findings:
        story.append(Paragraph("Findings", h2))
        for finding in findings:
            story.append(Paragraph(
                f"<b>{_escape(finding.get('severity', 'INFO'))}</b> — {_escape(finding.get('title', ''))}",
                cell_bold,
            ))
            story.append(Paragraph(_escape(finding.get("detail", "")), small))
            story.append(Spacer(1, 1.2 * mm))

    recommendations = report.get("recommendations", []) or []
    if recommendations:
        story.append(Paragraph("Recommended Actions", h2))
        for recommendation in recommendations:
            story.append(Paragraph("- " + _escape(recommendation), body))
            story.append(Spacer(1, 0.8 * mm))

    story.append(Spacer(1, 4 * mm))
    story.append(Paragraph(
        "This report was generated by DocuTrace. A VERIFIED result requires a matching trusted issuer "
        "registry record; the system never infers authenticity from the document alone. "
        f"Local signing-key fingerprint: {_escape(report.get('public_key_fingerprint', ''))}",
        small,
    ))

    doc.build(story)
    return buffer.getvalue()

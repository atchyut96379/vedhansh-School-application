from html import escape
from io import BytesIO
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Image, LongTable, Paragraph, SimpleDocTemplate, Spacer, TableStyle

from app.schemas.report_cards import ReportCardRecord

NAVY = colors.HexColor("#193372")
TEAL = colors.HexColor("#247F78")
LIGHT = colors.HexColor("#EAF1FA")
INK = colors.HexColor("#17294D")


def render_report_card(card: ReportCardRecord) -> bytes:
    snapshot = card.snapshot
    buffer = BytesIO()
    document = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=42, rightMargin=42,
                                 topMargin=48, bottomMargin=44, title=snapshot.name + " - Report card")
    styles = {
        "title": ParagraphStyle("title", fontName="Helvetica-Bold", fontSize=23, leading=28, textColor=NAVY),
        "heading": ParagraphStyle("heading", fontName="Helvetica-Bold", fontSize=13, leading=18, textColor=NAVY),
        "body": ParagraphStyle("body", fontName="Helvetica", fontSize=10, leading=15, textColor=INK),
        "headcell": ParagraphStyle("headcell", fontName="Helvetica-Bold", fontSize=9, leading=13,
                                   textColor=colors.white, alignment=TA_LEFT),
    }

    def paragraph(value, kind="body"):
        return Paragraph(escape(str(value)).replace("\n", "<br/>"), styles[kind])

    def table(headers, rows, widths):
        data = [[paragraph(label, "headcell") for label in headers]]
        data.extend([[paragraph(value) for value in row] for row in rows])
        return LongTable(data, colWidths=widths, repeatRows=1, hAlign="LEFT", style=TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [LIGHT, colors.white]),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 9),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ]))

    approvals = []
    for approval in card.approvals:
        if approval.stage == "draft":
            approvals.clear()
        else:
            approvals.append(approval)
    principal = next((approval for approval in approvals if approval.stage == "principal_approved"), None)
    attendance = " | ".join(f"{label.replace('_', ' ').title()}: {count}" for label, count in sorted(snapshot.attendance.items()))
    rows = [(subject.name, f"{subject.marks:g}", f"{subject.maximum:g}", subject.grade or "-")
            for subject in snapshot.subjects]
    story = [
        Image(str(Path(__file__).with_name("report-mark.png")), width=34, height=34, hAlign="LEFT"),
        Spacer(1, 8),
        paragraph(snapshot.institution, "heading"), paragraph("Term report card", "title"),
        paragraph(f"{card.term} | {snapshot.academic_year} | {card.starts_on} to {card.ends_on}"),
        Spacer(1, 20), paragraph(snapshot.name, "heading"),
        paragraph(f"Admission no. {snapshot.admission_number} | {snapshot.classroom} - {snapshot.section}"
                  + (f" | Roll no. {snapshot.roll_number}" if snapshot.roll_number else "")),
        Spacer(1, 12), paragraph("Examinations: " + ", ".join(snapshot.exams)), Spacer(1, 10),
        table(("Subject", "Marks", "Maximum", "Grade"), rows, [250, 85, 90, 86]),
        Spacer(1, 12), paragraph(f"Total: {snapshot.marks:g} / {snapshot.maximum:g} ({snapshot.percentage:g}%)", "heading"),
        Spacer(1, 12), paragraph("Attendance", "heading"), paragraph(attendance or "No attendance recorded for this term."),
    ]
    if snapshot.teacher_remarks:
        story.extend([Spacer(1, 10), paragraph("Teacher remarks", "heading"), paragraph(snapshot.teacher_remarks)])
    if principal and principal.remarks:
        story.extend([Spacer(1, 10), paragraph("Principal remarks", "heading"), paragraph(principal.remarks)])
    if snapshot.promotion_status:
        story.extend([Spacer(1, 10), paragraph("Promotion status", "heading"), paragraph(snapshot.promotion_status)])
    if approvals:
        labels = {"verified": "Marks verified", "coordinator_approved": "Coordinator approval",
                  "principal_approved": "Principal approval", "published": "Published"}
        story.extend([Spacer(1, 12), paragraph("Recorded approvals", "heading"), table(
            ("Stage", "Authorized by", "Date"), [(labels[approval.stage], approval.by, approval.at.date())
                                                  for approval in approvals], [195, 225, 91],
        )])

    def decorate(canvas, doc):
        canvas.setFillColor(TEAL)
        canvas.rect(42, A4[1] - 35, 511, 4, fill=1, stroke=0)
        canvas.setFillColor(INK)
        canvas.setFont("Helvetica", 9)
        canvas.drawString(42, 25, "Vedhansh Schools  |  " + card.status.replace("_", " ").title())
        canvas.drawRightString(553, 25, f"Page {doc.page}")

    document.build(story, onFirstPage=decorate, onLaterPages=decorate)
    return buffer.getvalue()

"""PDF fee receipt generator using ReportLab."""

import io
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def build_fee_receipt_pdf(payment: dict, fee: dict, student: dict) -> bytes:
    """Generate an official PDF fee payment receipt."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, topMargin=40, bottomMargin=40)
    styles = getSampleStyleSheet()
    elements = []

    elements.append(Paragraph("<b>CampusNexus Institute of Technology</b>", styles["Title"]))
    elements.append(Paragraph("Official Fee Payment Receipt", styles["Heading2"]))
    elements.append(Spacer(1, 14))

    rows = [
        ["Receipt Number:", payment.get("receipt_number", "-"), "Payment Date:", str(payment.get("paid_at", ""))[:10]],
        ["Invoice Number:", fee.get("invoice_number", "-"), "Payment Mode:", payment.get("payment_method", "Online")],
        ["Student Name:", student.get("full_name", "-"), "Student ID:", student.get("student_id", "-")],
        ["Fee Description:", fee.get("title", "Tuition Fee"), "Semester:", f"Semester {fee.get('semester', 1)}"],
        ["Amount Paid:", f"Rs. {payment.get('amount', 0):,.2f}", "Invoice Total:", f"Rs. {fee.get('amount', 0):,.2f}"],
        ["Remaining Balance:", f"Rs. {max(0, fee.get('amount', 0) - fee.get('paid_amount', 0)):,.2f}", "Status:", fee.get("status", "paid").upper()],
    ]

    tbl = Table(rows, colWidths=[115, 165, 105, 135])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F8FAFC")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("FONTNAME", (2, 0), (2, -1), "Helvetica-Bold"),
                ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#0F172A")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("PADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    elements.append(tbl)
    elements.append(Spacer(1, 20))
    elements.append(Paragraph(f"Reference / Transaction Note: {payment.get('reference_no', 'Recorded by Accounts')}", styles["Normal"]))
    elements.append(Spacer(1, 12))
    elements.append(Paragraph("This is a computer-generated receipt and does not require a physical signature.", styles["Italic"]))

    doc.build(elements)
    buffer.seek(0)
    return buffer.read()

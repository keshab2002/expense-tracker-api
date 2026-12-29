import io
import datetime
from collections import defaultdict
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))

def _to_ist(dt: datetime.datetime) -> datetime.datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=datetime.timezone.utc)
    return dt.astimezone(IST)

def build_expense_report_pdf(
    username: str,
    email: str,
    start_date_str: str,
    end_date_str: str,
    transactions: list,
) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title="Expense Tracker Statement",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TitleCustom",
        parent=styles["Heading1"],
        fontSize=18,
        textColor=colors.HexColor("#111827"),
        spaceAfter=4,
    )
    sub_style = ParagraphStyle(
        "SubCustom",
        parent=styles["Normal"],
        fontSize=9.5,
        textColor=colors.HexColor("#4B5563"),
        spaceAfter=12,
    )
    section_style = ParagraphStyle(
        "SectionCustom",
        parent=styles["Heading2"],
        fontSize=12,
        textColor=colors.HexColor("#1F2937"),
        spaceBefore=12,
        spaceAfter=6,
    )
    cell_style = ParagraphStyle(
        "CellCustom",
        parent=styles["Normal"],
        fontSize=8.5,
        leading=11,
        textColor=colors.HexColor("#111827"),
    )

    burning = [t for t in transactions if t.transaction_type.value == "BURNING"]
    earning = [t for t in transactions if t.transaction_type.value == "EARNING"]
    total_burn = sum(t.amount for t in burning)
    total_earn = sum(t.amount for t in earning)
    net_cashflow = total_earn - total_burn

    elements = []

    # Header
    generated_at = datetime.datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST")
    elements.append(Paragraph("Expense Tracker — Statement", title_style))
    elements.append(
        Paragraph(
            f"<b>Account:</b> {escape(username)} ({escape(email)})<br/>"
            f"<b>Period:</b> {escape(start_date_str)} to {escape(end_date_str)} &nbsp;|&nbsp; "
            f"<b>Generated:</b> {generated_at}",
            sub_style,
        )
    )

    # Summary Table
    net_label = f"+Rs. {net_cashflow:,.0f}" if net_cashflow >= 0 else f"-Rs. {abs(net_cashflow):,.0f}"
    summary_data = [
        ["Total Burning", "Total Earning", "Net Cashflow", "Transactions"],
        [
            f"Rs. {total_burn:,.0f}",
            f"Rs. {total_earn:,.0f}",
            net_label,
            str(len(transactions)),
        ],
    ]
    summary_table = Table(summary_data, colWidths=[44 * mm, 44 * mm, 44 * mm, 44 * mm])
    summary_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#EFF6FF")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 9),
                ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 1), (-1, 1), 11),
                ("TEXTCOLOR", (0, 1), (0, 1), colors.HexColor("#DC2626")),
                ("TEXTCOLOR", (1, 1), (1, 1), colors.HexColor("#059669")),
                (
                    "TEXTCOLOR",
                    (2, 1),
                    (2, 1),
                    colors.HexColor("#059669") if net_cashflow >= 0 else colors.HexColor("#DC2626"),
                ),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#D1D5DB")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E5E7EB")),
            ]
        )
    )
    elements.append(summary_table)

    # Category Breakdown (Burning)
    if burning:
        cat_totals = defaultdict(float)
        for t in burning:
            cat_totals[t.category or "Others"] += t.amount
        sorted_cats = sorted(cat_totals.items(), key=lambda x: x[1], reverse=True)

        elements.append(Paragraph("Category Breakdown (Burning)", section_style))
        cat_rows = [["Category", "Amount", "Share"]]
        for cat_name, amt in sorted_cats:
            pct = (amt / total_burn * 100) if total_burn > 0 else 0
            cat_rows.append([cat_name, f"Rs. {amt:,.0f}", f"{pct:.1f}%"])

        cat_table = Table(cat_rows, colWidths=[86 * mm, 50 * mm, 40 * mm])
        cat_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F2937")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F9FAFB")]),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E5E7EB")),
                ]
            )
        )
        elements.append(cat_table)

    # Itemized Transactions Table
    elements.append(Paragraph("Transactions", section_style))
    if not transactions:
        elements.append(Paragraph("No transactions recorded in this date range.", sub_style))
    else:
        rows = [["Date & Time", "Reason / Source", "Category", "Mode", "Amount"]]
        for t in transactions:
            ist_dt = _to_ist(t.date_and_time).strftime("%d %b %y\n%I:%M %p")
            is_burn = t.transaction_type.value == "BURNING"
            amt_str = f"-Rs. {t.amount:,.0f}" if is_burn else f"+Rs. {t.amount:,.0f}"
            rows.append(
                [
                    ist_dt,
                    Paragraph(escape(t.source_or_reason or ""), cell_style),
                    t.category or "Others",
                    t.mode_of_transaction or "-",
                    amt_str,
                ]
            )

        txn_table = Table(
            rows,
            colWidths=[28 * mm, 64 * mm, 32 * mm, 22 * mm, 30 * mm],
            repeatRows=1,
        )
        table_style = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#2563EB")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
            ("FONTSIZE", (0, 0), (-1, -1), 8.5),
            ("ALIGN", (4, 0), (4, -1), "RIGHT"),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F9FAFB")]),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#E5E7EB")),
        ]
        # Colour each amount cell red/green
        for idx, t in enumerate(transactions, start=1):
            col = colors.HexColor("#DC2626") if t.transaction_type.value == "BURNING" else colors.HexColor("#059669")
            table_style.append(("TEXTCOLOR", (4, idx), (4, idx), col))
            table_style.append(("FONTNAME", (4, idx), (4, idx), "Helvetica-Bold"))

        txn_table.setStyle(TableStyle(table_style))
        elements.append(txn_table)

    elements.append(Spacer(1, 10))
    elements.append(Paragraph("Generated automatically by Expense Tracker.", sub_style))

    doc.build(elements)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes
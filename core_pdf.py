"""PDF generation for e-prescriptions and invoices (fpdf2, pure Python)."""
from __future__ import annotations

from fpdf import FPDF
from fpdf.enums import XPos, YPos
from fpdf.fonts import FontFace

import core_config as config
from core_timeutil import age_from_dob, nice_date, now, parse

BRAND = (13, 148, 136)      # teal
INK = (15, 23, 42)
MUTED = (100, 116, 139)
LINE = (226, 232, 240)
HEAD = FontFace(emphasis="BOLD", color=(255, 255, 255), fill_color=BRAND)


def _when(value) -> str:
    dt = parse(value)
    return dt.strftime("%d %b %Y, %I:%M %p") if dt else "-"


def _s(text) -> str:
    """Core PDF fonts are latin-1 only; replace anything else safely."""
    txt = str(text if text is not None else "")
    txt = txt.replace(config.CURRENCY, config.CURRENCY_PDF).replace("₂", "2").replace("—", "-").replace("–", "-")
    txt = txt.replace("•", "-").replace("·", "-").replace("’", "'").replace("“", '"').replace("”", '"')
    return txt.encode("latin-1", "replace").decode("latin-1")


class _Doc(FPDF):
    def __init__(self, title: str):
        super().__init__(format="A4")
        self.doc_title = title
        self.set_auto_page_break(True, margin=22)
        self.set_margins(16, 16, 16)
        self.add_page()

    def header(self):
        self.set_fill_color(*BRAND)
        self.rect(0, 0, 210, 26, "F")
        self.set_xy(16, 7)
        self.set_text_color(255, 255, 255)
        self.set_font("Helvetica", "B", 17)
        self.cell(100, 8, _s(config.APP_NAME))
        self.set_font("Helvetica", "", 9)
        self.set_xy(16, 15)
        self.cell(100, 5, _s("Digital Health & Telemedicine"))
        self.set_font("Helvetica", "B", 12)
        self.set_xy(110, 9)
        self.cell(84, 8, _s(self.doc_title), align="R")
        self.set_text_color(*INK)
        self.set_y(34)

    def footer(self):
        self.set_y(-16)
        self.set_draw_color(*LINE)
        self.line(16, self.get_y(), 194, self.get_y())
        self.set_font("Helvetica", "", 8)
        self.set_text_color(*MUTED)
        self.cell(0, 8, _s(f"Generated {now():%d %b %Y, %H:%M} - {config.APP_NAME} - Page {self.page_no()}"), align="C")

    # helpers
    def label_value(self, label: str, value: str, w: float = 89):
        x, y = self.get_x(), self.get_y()
        self.set_font("Helvetica", "", 8)
        self.set_text_color(*MUTED)
        self.cell(w, 4, _s(label.upper()), new_x=XPos.LEFT, new_y=YPos.NEXT)
        self.set_font("Helvetica", "B", 10)
        self.set_text_color(*INK)
        self.cell(w, 6, _s(value or "-"))
        self.set_xy(x + w, y)

    def section(self, title: str):
        self.ln(4)
        self.set_font("Helvetica", "B", 11)
        self.set_text_color(*BRAND)
        self.cell(0, 7, _s(title), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.set_draw_color(*LINE)
        self.line(16, self.get_y(), 194, self.get_y())
        self.ln(2)
        self.set_text_color(*INK)

    def para(self, text: str, size: int = 10):
        self.set_font("Helvetica", "", size)
        self.multi_cell(0, 5.5, _s(text or "-"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)


def prescription_pdf(rx: dict, patient: dict) -> bytes:
    pdf = _Doc("E-PRESCRIPTION")
    # Doctor block
    pdf.set_font("Helvetica", "B", 13)
    pdf.cell(0, 7, _s(rx.get("doctor_name")), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(*MUTED)
    line = " | ".join(x for x in [rx.get("qualification"), rx.get("specialty"), rx.get("hospital")] if x)
    pdf.cell(0, 5, _s(line), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.cell(0, 5, _s(f"Reg. No: {rx.get('license_no') or '-'}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_text_color(*INK)
    pdf.ln(3)

    # Patient block
    pdf.set_fill_color(248, 250, 252)
    pdf.rect(16, pdf.get_y(), 178, 16, "F")
    pdf.set_xy(19, pdf.get_y() + 2)
    age = age_from_dob(patient.get("dob"))
    pdf.label_value("Patient", patient.get("full_name", ""), 60)
    pdf.label_value("Age / Sex", f"{age if age is not None else '-'} / {patient.get('gender') or '-'}", 35)
    pdf.label_value("Rx ID", f"RX-{rx['id']:06d}", 35)
    pdf.label_value("Date", nice_date(rx.get("created_at")), 45)
    pdf.set_xy(16, pdf.get_y() + 16)

    if patient.get("allergies"):
        pdf.set_font("Helvetica", "B", 9)
        pdf.set_text_color(185, 28, 28)
        pdf.cell(0, 6, _s(f"Allergies: {patient['allergies']}"), new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.set_text_color(*INK)

    pdf.section("Diagnosis")
    pdf.para(rx.get("diagnosis"))

    pdf.section("Rx")
    items = rx.get("items") or []
    if items:
        pdf.set_font("Helvetica", "", 9)
        with pdf.table(
            col_widths=(10, 50, 28, 32, 24, 34),
            text_align=("CENTER", "LEFT", "LEFT", "LEFT", "LEFT", "LEFT"),
            headings_style=HEAD,
            line_height=6,
            borders_layout="HORIZONTAL_LINES",
        ) as table:
            head = table.row()
            for h in ("#", "Medicine", "Dosage", "Frequency", "Duration", "Instructions"):
                head.cell(h)
            for i, m in enumerate(items, 1):
                r = table.row()
                for v in (str(i), m.get("medicine"), m.get("dosage"), m.get("frequency"), m.get("duration"), m.get("instructions")):
                    r.cell(_s(v or "-"))
    else:
        pdf.para("No medicines prescribed.")

    pdf.section("Advice")
    pdf.para(rx.get("advice"))

    pdf.ln(14)
    pdf.set_x(130)
    pdf.set_draw_color(*MUTED)
    pdf.line(130, pdf.get_y(), 194, pdf.get_y())
    pdf.set_font("Helvetica", "B", 10)
    pdf.cell(64, 6, _s(rx.get("doctor_name")), align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_x(130)
    pdf.set_font("Helvetica", "", 8)
    pdf.set_text_color(*MUTED)
    pdf.cell(64, 4, _s("Electronically issued"), align="C", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    pdf.ln(8)
    pdf.set_font("Helvetica", "I", 7.5)
    pdf.multi_cell(
        0, 4,
        _s("This prescription was issued after a teleconsultation in line with the Telemedicine Practice Guidelines. "
           "Take medicines only as directed. In an emergency call " + config.EMERGENCY_NUMBER + "."),
    )
    return bytes(pdf.output())


def invoice_pdf(inv: dict) -> bytes:
    pdf = _Doc("TAX INVOICE")
    pdf.label_value("Invoice no.", inv["invoice_no"], 60)
    pdf.label_value("Date", nice_date(inv["created_at"]), 60)
    pdf.label_value("Status", str(inv["status"]).upper(), 58)
    pdf.set_xy(16, pdf.get_y() + 14)
    pdf.label_value("Billed to", inv.get("patient_name", ""), 60)
    pdf.label_value("Email", inv.get("patient_email", ""), 60)
    pdf.label_value("Payment", f"{inv.get('method') or '-'} ({inv.get('txn_ref') or '-'})", 58)
    pdf.set_xy(16, pdf.get_y() + 14)

    pdf.section("Details")
    mode = config.CONSULT_MODES.get(inv.get("mode") or "", inv.get("mode") or "")
    rows = [
        (f"Teleconsultation - {inv.get('doctor_name') or '-'} ({inv.get('specialty') or '-'})\n"
         f"{mode} on {_when(inv.get('scheduled_at'))}", inv["consult_fee"]),
        ("Platform & convenience fee", inv["platform_fee"]),
        (f"GST @ {int(config.GST_RATE * 100)}% on platform fee", inv["tax"]),
    ]
    pdf.set_font("Helvetica", "", 10)
    with pdf.table(col_widths=(140, 38), text_align=("LEFT", "RIGHT"), line_height=6, headings_style=HEAD,
                   borders_layout="HORIZONTAL_LINES") as table:
        h = table.row()
        h.cell("Description")
        h.cell(f"Amount ({config.CURRENCY_PDF})")
        for desc, amt in rows:
            r = table.row()
            r.cell(_s(desc))
            r.cell(f"{amt:,.2f}")
    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(140, 8, "Total", align="R")
    pdf.set_text_color(*BRAND)
    pdf.cell(38, 8, _s(f"{config.CURRENCY_PDF} {inv['total']:,.2f}"), align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_text_color(*INK)
    if inv["status"] == "refunded":
        pdf.ln(4)
        pdf.set_font("Helvetica", "B", 10)
        pdf.set_text_color(185, 28, 28)
        pdf.cell(0, 6, "This booking was cancelled and the amount has been refunded.", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(10)
    pdf.set_font("Helvetica", "I", 8)
    pdf.set_text_color(*MUTED)
    pdf.multi_cell(0, 4, _s("This is a computer-generated invoice and does not need a signature."))
    return bytes(pdf.output())

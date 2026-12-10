"""Personal health record vault: upload, preview, download, delete."""
from __future__ import annotations

import streamlit as st

import core_clinical as clinical
import core_config as config
import core_nav as nav
import core_ui as ui
from core_security import clean_text, safe_filename, sniff_upload
from core_timeutil import nice_date

ICONS = {"Lab report": "lab_research", "Imaging": "radiology", "Prescription": "prescriptions",
         "Discharge summary": "assignment", "Vaccination": "vaccines", "Insurance": "shield", "Other": "description"}


def _size(n: int | None) -> str:
    n = n or 0
    return f"{n / 1024 / 1024:.1f} MB" if n > 1024 * 1024 else f"{max(n / 1024, 0.1):.1f} KB"


def preview(rec: dict) -> None:
    mime = rec.get("mime") or ""
    data = rec.get("data") or b""
    if mime in ("image/png", "image/jpeg"):
        st.image(data, width="stretch")
    elif mime == "application/pdf":
        if hasattr(st, "pdf"):
            try:
                st.pdf(data, height=600)
                return
            except Exception:
                pass
        st.info("PDF preview isn't available here — use Download to open it.")
    elif mime == "text/plain":
        st.code(data.decode("utf-8", "replace"), language=None)
    else:
        st.info("Preview not available for this file type.")


@st.dialog("Record preview", width="large")
def preview_dialog(record_id: int, patient_id: int) -> None:
    rec = clinical.record_blob(record_id, patient_id)
    if not rec:
        st.error("Record not found.")
        return
    st.markdown(f"**{rec['title']}** · {rec['category']} · {nice_date(rec['uploaded_at'])}")
    if rec.get("notes"):
        st.caption(rec["notes"])
    preview(rec)
    st.download_button("Download", rec["data"], rec["filename"], rec["mime"], icon=":material/download:")


def render() -> None:
    user = nav.require_user("patient")
    ui.page_header("Health records", "Your reports, scans and documents in one private place.", "folder_shared")
    recs = clinical.records(user["id"])

    left, right = st.columns([1.7, 1], gap="large")
    with right, ui.card("upload"):
        st.markdown("#### Upload a document")
        with st.form("upload_form", clear_on_submit=True, border=False):
            f = st.file_uploader("File", type=["pdf", "png", "jpg", "jpeg", "txt"],
                                 help=f"Up to {config.MAX_UPLOAD_MB} MB")
            title = st.text_input("Title", placeholder="e.g. Thyroid profile – Nov 2026")
            cat = st.selectbox("Category", config.RECORD_CATEGORIES)
            notes = st.text_area("Notes (optional)", height=80)
            if st.form_submit_button("Upload securely", type="primary", icon=":material/cloud_upload:", width="stretch"):
                if not f:
                    st.error("Choose a file first.")
                else:
                    data = f.getvalue()
                    kind = sniff_upload(data)
                    if len(data) > config.MAX_UPLOAD_MB * 1024 * 1024:
                        st.error(f"File is larger than {config.MAX_UPLOAD_MB} MB.")
                    elif kind is None:
                        st.error("This file isn't a real PDF, PNG, JPG or text file, so it wasn't uploaded.")
                    else:
                        mime, ext = kind
                        name = safe_filename(f.name, ext)
                        clinical.add_record(user["id"], clean_text(title, 120) or name,
                                            cat if cat in config.RECORD_CATEGORIES else "Other",
                                            name, mime, data, clean_text(notes, 1000))
                        st.toast("Uploaded", icon="📁")
                        st.rerun()
        st.caption("🔐 Only you and doctors you consult can view your records.")

    with left:
        cats = sorted({r["category"] for r in recs})
        pick = st.pills("Filter", ["All"] + cats, default="All", key="rec_filter", label_visibility="collapsed")
        shown = [r for r in recs if pick in (None, "All") or r["category"] == pick]
        st.caption(f"{len(shown)} document(s)")
        if not shown:
            with ui.card("rempty"):
                ui.empty("No documents yet", "Upload lab reports, scans or past prescriptions.", "folder_open")
        for r in shown:
            with ui.card(f"rec-{r['id']}"):
                c1, c2 = st.columns([3, 1.4], vertical_alignment="center")
                with c1:
                    ui.html_block(
                        f'<div class="cs-row"><div class="cs-ph" style="margin:0"><div class="ic">'
                        f'{ui.icon(ICONS.get(r["category"], "description"), 24)}</div></div>'
                        f'<div><div class="cs-name">{ui.esc(r["title"])}</div>'
                        f'<div class="cs-meta">{ui.esc(r["filename"])} · {_size(r["size_bytes"])} · {nice_date(r["uploaded_at"])}</div>'
                        f'<div class="cs-pill-row">{ui.badge(r["category"] or "Other", "indigo")}</div></div></div>'
                    )
                with c2:
                    b1, b2 = st.columns(2)
                    if b1.button("View", key=f"v{r['id']}", icon=":material/visibility:", width="stretch"):
                        preview_dialog(r["id"], user["id"])
                    with b2.popover("More", icon=":material/more_vert:", width="stretch"):
                        blob = clinical.record_blob(r["id"], user["id"])
                        st.download_button("Download", blob["data"], blob["filename"], blob["mime"],
                                           key=f"d{r['id']}", icon=":material/download:", width="stretch")
                        if st.button("Delete", key=f"x{r['id']}", icon=":material/delete:", width="stretch"):
                            clinical.delete_record(r["id"], user["id"])
                            st.rerun()

"""Admin tools: users, doctor verification, appointments and audit log."""
from __future__ import annotations

import streamlit as st

import core_analytics as analytics
import core_appointments as appts
import core_nav as nav
import core_ui as ui
import core_users as users
from core_timeutil import nice_dt


def users_page() -> None:
    admin = nav.require_user("admin")
    ui.page_header("Users", "Search, filter and manage every account on the platform.", "manage_accounts")
    df = users.all_users_frame()
    c1, c2, c3 = st.columns([2, 1, 1])
    q = c1.text_input("Search", placeholder="Name, email or city", label_visibility="collapsed")
    role = c2.selectbox("Role", ["All roles", "patient", "doctor", "admin"], label_visibility="collapsed")
    state = c3.selectbox("Status", ["Any status", "Active", "Inactive"], label_visibility="collapsed")
    if q:
        ql = q.lower()
        df = df[df.apply(lambda r: ql in f"{r['full_name']} {r['email']} {r['city']}".lower(), axis=1)]
    if role != "All roles":
        df = df[df["role"] == role]
    if state != "Any status":
        df = df[df["is_active"] == (1 if state == "Active" else 0)]

    ui.stat_row([
        {"label": "Shown", "value": len(df), "icon": "filter_list", "tone": "teal"},
        {"label": "Patients", "value": int((df["role"] == "patient").sum()), "icon": "person", "tone": "indigo"},
        {"label": "Doctors", "value": int((df["role"] == "doctor").sum()), "icon": "stethoscope", "tone": "green"},
        {"label": "Inactive", "value": int((df["is_active"] == 0).sum()), "icon": "block", "tone": "red"},
    ])
    st.write("")
    with ui.card("utable"):
        event = st.dataframe(
            df, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row", key="u_table",
            column_config={
                "id": None, "full_name": "Name", "email": "Email", "role": "Role", "phone": "Phone", "city": "City",
                "is_active": st.column_config.CheckboxColumn("Active"), "created_at": "Joined",
                "last_login": "Last login", "specialty": "Specialty",
                "is_verified": st.column_config.CheckboxColumn("Verified"),
            },
        )
        st.download_button("Export CSV", df.to_csv(index=False).encode(), "users.csv", "text/csv", icon=":material/download:")
    rows = event.selection.rows if event and hasattr(event, "selection") else []
    if rows:
        u = df.iloc[rows[0]]
        with ui.card("uact"):
            st.markdown(f"**{u['full_name']}** · {u['email']} · {u['role']}")
            if int(u["id"]) != admin["id"]:
                with st.popover("Set temporary password", icon=":material/key:"):
                    st.caption("For users who forgot their password. Share it privately; they can change it "
                               "under Profile & settings.")
                    temp = st.text_input("Temporary password", type="password", key=f"tmp_pw_{int(u['id'])}")
                    if st.button("Set password", type="primary", key=f"set_pw_{int(u['id'])}"):
                        ok, msg = users.admin_set_password(admin["id"], int(u["id"]), temp)
                        (st.success if ok else st.error)(msg)
            if int(u["id"]) == admin["id"]:
                st.caption("You can't deactivate your own account.")
            elif u["is_active"]:
                if st.button("Deactivate account", icon=":material/block:"):
                    users.set_active(admin["id"], int(u["id"]), False)
                    st.toast("Account deactivated")
                    st.rerun()
            else:
                if st.button("Reactivate account", type="primary", icon=":material/check_circle:"):
                    users.set_active(admin["id"], int(u["id"]), True)
                    st.toast("Account reactivated")
                    st.rerun()


def verification_page() -> None:
    admin = nav.require_user("admin")
    ui.page_header("Doctor verification", "Review licences before doctors go live to patients.", "verified_user")
    pending = users.pending_doctors()
    if not pending:
        with ui.card("vempty"):
            ui.empty("Verification queue is clear", "New doctor sign-ups will appear here.", "task_alt")
        return
    for d in pending:
        with ui.card(f"vd-{d['id']}"):
            c1, c2 = st.columns([2.4, 1.2], vertical_alignment="center")
            with c1:
                pills = (ui.badge(d["specialty"], "indigo") + ui.badge(f"{d['experience_years']} yrs", "gray")
                         + ui.badge(f"Reg. {d['license_no']}", "amber", "badge"))
                ui.html_block(ui.person_row(d["full_name"], None, f"{d['qualification']} · {d['hospital'] or ''} · {d['city'] or ''}",
                                            f'<div class="cs-pill-row">{pills}</div>', 52))
                st.caption(f"{d['email']} · {d['phone'] or '—'} · applied {nice_dt(d['created_at'])}")
                if d.get("bio"):
                    st.caption(d["bio"])
            with c2:
                if st.button("Approve", key=f"ap{d['id']}", type="primary", icon=":material/verified:", width="stretch"):
                    users.verify_doctor(admin["id"], d["id"], True)
                    st.toast(f"{d['full_name']} verified")
                    st.rerun()
                with st.popover("Reject", icon=":material/cancel:", width="stretch"):
                    note = st.text_input("Reason", key=f"rn{d['id']}", placeholder="e.g. Licence number could not be verified")
                    if st.button("Confirm rejection", key=f"rj{d['id']}"):
                        users.verify_doctor(admin["id"], d["id"], False, note)
                        st.rerun()


def appointments_page() -> None:
    admin = nav.require_user("admin")
    ui.page_header("All appointments", "Monitor bookings across the platform.", "event_note")
    df = appts.all_appointments_frame().drop(columns=["reason"], errors="ignore")  # keep patients' symptoms private
    c1, c2, c3 = st.columns([1.4, 1.4, 2])
    if c3.toggle("Only unpaid bookings", key="adm_unpaid"):
        df = df[df["payment_status"] == "pending"]
    status = c1.multiselect("Status", sorted(df["status"].unique()), placeholder="All statuses")
    spec = c2.multiselect("Specialty", sorted(df["specialty"].unique()), placeholder="All specialties")
    q = c3.text_input("Search patient / doctor", placeholder="Search…")
    if status:
        df = df[df["status"].isin(status)]
    if spec:
        df = df[df["specialty"].isin(spec)]
    if q:
        ql = q.lower()
        df = df[df.apply(lambda r: ql in f"{r['patient']} {r['doctor']}".lower(), axis=1)]
    with ui.card("atable"):
        event = st.dataframe(df, hide_index=True, width="stretch", on_select="rerun", selection_mode="single-row",
                             key="adm_appts",
                             column_config={"id": st.column_config.NumberColumn("#", format="%d"),
                                            "fee": st.column_config.NumberColumn("Fee", format="₹%d")})
        st.download_button("Export CSV", df.to_csv(index=False).encode(), "appointments.csv", "text/csv",
                           icon=":material/download:")
    rows = event.selection.rows if event and hasattr(event, "selection") else []
    if not rows:
        st.caption("Select a row to mark a payment as received or to cancel a booking.")
    if rows:
        r = df.iloc[rows[0]]
        unpaid = r.get("payment_status") == "pending"
        if unpaid or r["status"] in ("confirmed", "pending"):
            with ui.card("aact"):
                st.markdown(f"**#{r['id']}** · {r['patient']} with {r['doctor']} · {nice_dt(r['scheduled_at'])}")
                if unpaid:
                    c1, c2 = st.columns([1, 1], vertical_alignment="bottom")
                    how = c1.selectbox("Fee received by", ["UPI", "Cash", "Card", "Net banking"], key="paid_how")
                    if c2.button("Mark as paid", type="primary", icon=":material/paid:", width="stretch"):
                        appts.mark_paid(admin["id"], int(r["id"]), how)
                        st.toast("Payment recorded. The patient's receipt is ready.")
                        st.rerun()
                if r["status"] in ("confirmed", "pending"):
                    label = "Cancel booking" if unpaid else "Cancel with full refund"
                    if st.button(label, icon=":material/event_busy:"):
                        ok, msg = appts.cancel(int(r["id"]), admin, "Cancelled by platform admin")
                        st.toast(msg)
                        st.rerun()


def audit_page() -> None:
    nav.require_user("admin")
    ui.page_header("Audit log", "Every sign-in, booking and clinical action — traceable.", "policy")
    from core_comms import verify_audit_chain

    intact, checked, broken = verify_audit_chain()
    if intact:
        st.success(f"Tamper-check passed — {checked} sealed entries, each locked to the one before it.",
                   icon=":material/verified_user:")
    else:
        st.error(f"⚠️ The audit log was altered at entry #{broken}. Someone changed the database directly. "
                 "Restore from a trusted backup and investigate.", icon=":material/gpp_bad:")
    df = analytics.audit_frame()
    c1, c2 = st.columns([1.5, 2])
    actions = c1.multiselect("Action", sorted(df["action"].unique()), placeholder="All actions")
    q = c2.text_input("Search user or details", placeholder="Search…")
    if actions:
        df = df[df["action"].isin(actions)]
    if q:
        ql = q.lower()
        df = df[df.apply(lambda r: ql in f"{r['user']} {r['details']}".lower(), axis=1)]
    with ui.card("audit"):
        st.dataframe(df, hide_index=True, width="stretch", column_config={"id": None, "created_at": "When"})
        st.download_button("Export CSV", df.to_csv(index=False).encode(), "audit_log.csv", "text/csv",
                           icon=":material/download:")


def data_safety_page() -> None:
    import core_config as config
    import core_crypto as crypto
    import core_db as db
    from core_comms import audit
    from core_timeutil import now

    admin = nav.require_user("admin")
    ui.page_header("Data safety", "Where patient data is stored, how it is protected, and backups.", "shield_lock")

    permanent = db.is_permanent()
    key_problem = crypto.key_problem()
    key_ok = crypto.enabled() and crypto.key_matches_database()
    ui.stat_row([
        {"label": "Storage", "value": "Permanent" if permanent else "Temporary", "icon": "database",
         "tone": "green" if permanent else "red",
         "sub": "PostgreSQL · encrypted disk" if permanent else "Erased when the app restarts"},
        {"label": "Connection", "value": ("Encrypted" if db.connection_encrypted() else "Not encrypted")
         if permanent else "Local file", "icon": "lock",
         "tone": ("green" if db.connection_encrypted() else "red") if permanent else "gray",
         "sub": ("TLS to the database" if db.connection_encrypted() else "Remove sslmode=disable from DATABASE_URL")
         if permanent else "No network"},
        {"label": "Health data", "value": "Encrypted" if key_ok else ("Key problem" if crypto.enabled() or key_problem
                                                                     else "Not encrypted"),
         "icon": "enhanced_encryption", "tone": "green" if key_ok else "red",
         "sub": "AES-256 · notes, messages, files" if key_ok else "Add DATA_KEY in Secrets"},
    ])
    st.write("")

    if not permanent:
        with ui.card("ds_db"):
            st.markdown("#### 1 · Connect a permanent database")
            st.error("Right now data is kept in a temporary file. On free Streamlit Cloud it is **erased whenever the "
                     "app restarts**. Don't let real patients sign up until this is fixed.", icon=":material/warning:")
            st.markdown(
                "1. Create a free account at **neon.com** → **New project** → region **AWS US West (Oregon)**.\n"
                "2. Click **Connect** and copy the connection string (it starts with `postgresql://`).\n"
                "3. In Streamlit: **Manage app → ⋮ → Settings → Secrets**, add the line below with your string, "
                "**Save**, then **Reboot app**.")
            st.code('DATABASE_URL = "postgresql://…paste your Neon connection string here…"', language="toml")

    if key_problem:
        st.error(key_problem, icon=":material/key_off:")
    elif crypto.enabled() and not crypto.key_matches_database():
        st.error("**DATA_KEY doesn't match the key this database was encrypted with.** Older notes, messages and "
                 "files can't be read until the original key is put back in Secrets.", icon=":material/key_off:")
    if not crypto.enabled():
        with ui.card("ds_key"):
            st.markdown(f"#### {'2' if not permanent else '1'} · Switch on health-data encryption")
            st.caption("This key was made just now, only for you. Copy the line into Secrets, Save, then Reboot app.")
            if "new_data_key" not in st.session_state:
                st.session_state["new_data_key"] = crypto.new_key()
            st.code(f'DATA_KEY = "{st.session_state["new_data_key"]}"', language="toml")
            st.warning("**Save a copy of this key somewhere safe** (for example a password manager) and never change "
                       "it. Without it, encrypted records can never be opened again — not even by us.",
                       icon=":material/key:")

    with ui.card("ds_backup"):
        st.markdown("#### Backups")
        st.caption("Download a backup at least once a week and keep it somewhere safe. Encrypted details stay "
                   "encrypted inside the file, so it can only be read together with your DATA_KEY.")
        if st.button("Prepare backup", icon=":material/cloud_download:"):
            st.session_state["backup_blob"] = db.export_backup()
            audit(admin["id"], "backup_downloaded")
        blob = st.session_state.get("backup_blob")
        if blob:
            st.download_button(f"Download backup ({len(blob) / 1024 / 1024:.1f} MB)", blob,
                               f"{config.APP_NAME.replace(' ', '-').lower()}-backup-{now():%Y-%m-%d}.zip",
                               "application/zip", type="primary", icon=":material/download:")
        if permanent:
            st.caption("Neon also keeps a short restore history of its own (Neon dashboard → Backup & restore).")

        with st.expander("Restore from a backup"):
            st.warning("Restoring **replaces everything** in the portal with the backup's contents.",
                       icon=":material/restore:")
            up = st.file_uploader("Backup file (.zip)", type=["zip"], key="restore_file")
            sure = st.checkbox("I understand that all current data will be replaced", key="restore_sure")
            if st.button("Restore now", disabled=not (up and sure), icon=":material/settings_backup_restore:"):
                try:
                    data = up.getvalue()
                    info = db.backup_manifest(data)
                    if info.get("key_fingerprint") and info["key_fingerprint"] != crypto.fingerprint():
                        st.error("This backup was encrypted with a different DATA_KEY. Put that key in Secrets first.")
                    else:
                        rows = db.restore_backup(data)
                        audit(None, "backup_restored", f"by admin #{admin['id']} · {sum(rows.values())} rows")
                        st.success(f"Restored {sum(rows.values()):,} rows. Please sign in again.")
                        for key in list(st.session_state.keys()):
                            del st.session_state[key]
                except Exception as exc:  # bad or damaged file
                    st.error(f"Couldn't restore this file: {type(exc).__name__}. Nothing was changed.")

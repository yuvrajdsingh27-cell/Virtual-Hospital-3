"""Realistic demo data so the portal is alive on first launch.

Demo logins (also shown on the sign-in page):
    patient@caresphere.demo / Patient@123
    doctor@caresphere.demo  / Doctor@123
    admin@caresphere.demo   / Admin@123
"""
from __future__ import annotations

import random
from datetime import datetime, timedelta

import core_db as db
from core_appointments import price_breakdown, refresh_rating
from core_security import hash_password, new_token
from core_timeutil import TS_FMT, now, to_db

DEMO_ACCOUNTS = [
    ("Patient", "patient@caresphere.demo", "Patient@123"),
    ("Doctor", "doctor@caresphere.demo", "Doctor@123"),
    ("Admin", "admin@caresphere.demo", "Admin@123"),
]

COLORS = ["#0D9488", "#4F46E5", "#DB2777", "#EA580C", "#0284C7", "#7C3AED", "#059669", "#DC2626"]

DOCTORS = [
    # name, gender, specialty, qualification, exp, fee, languages, hospital, city, bio
    ("Dr. Ananya Rao", "Female", "General Physician", "MBBS, MD (Internal Medicine)", 12, 499,
     "English, Hindi, Kannada", "Sunrise Multispeciality Hospital", "Bengaluru",
     "Internal medicine specialist focused on lifestyle disease, preventive care and long-term follow-up."),
    ("Dr. Vikram Mehta", "Male", "Cardiologist", "MBBS, MD, DM (Cardiology)", 18, 1200,
     "English, Hindi, Gujarati", "Heartline Cardiac Centre", "Mumbai",
     "Interventional cardiologist managing hypertension, heart failure and post-angioplasty care."),
    ("Dr. Priya Nair", "Female", "Dermatologist", "MBBS, MD (Dermatology)", 9, 799,
     "English, Malayalam, Hindi", "Skin & Hair Clinic", "Kochi",
     "Treats acne, eczema, pigmentation and hair-fall with evidence-based routines."),
    ("Dr. Arjun Iyer", "Male", "Pediatrician", "MBBS, MD (Pediatrics)", 14, 699,
     "English, Tamil", "Little Steps Children's Hospital", "Chennai",
     "Child health, growth monitoring, vaccinations and common childhood infections."),
    ("Dr. Meera Kapoor", "Female", "Psychiatrist", "MBBS, MD (Psychiatry)", 11, 1000,
     "English, Hindi, Punjabi", "MindWell Clinic", "Delhi",
     "Anxiety, depression, sleep and stress — a calm, confidential space to talk."),
    ("Dr. Sneha Kulkarni", "Female", "Gynecologist", "MBBS, MS (OBG)", 15, 899,
     "English, Marathi, Hindi", "Motherhood Women's Clinic", "Pune",
     "Menstrual health, PCOS, pregnancy care and family planning."),
    ("Dr. Rohan Desai", "Male", "Orthopedic", "MBBS, MS (Orthopaedics)", 13, 899,
     "English, Gujarati, Hindi", "Joint & Spine Institute", "Ahmedabad",
     "Back and joint pain, sports injuries and post-operative rehabilitation plans."),
    ("Dr. Kavita Singh", "Female", "ENT Specialist", "MBBS, MS (ENT)", 10, 699,
     "English, Hindi", "City ENT Care", "Lucknow",
     "Sinusitis, ear infections, allergies, tonsillitis and voice problems."),
    ("Dr. Sameer Khan", "Male", "Neurologist", "MBBS, MD, DM (Neurology)", 16, 1300,
     "English, Hindi, Urdu, Telugu", "NeuroCare Hospital", "Hyderabad",
     "Migraine, epilepsy, neuropathy and stroke follow-up."),
    ("Dr. Neha Agarwal", "Female", "Endocrinologist", "MBBS, MD, DM (Endocrinology)", 12, 1100,
     "English, Hindi", "Hormone & Diabetes Centre", "Jaipur",
     "Diabetes, thyroid, PCOS and metabolic health with data-driven follow-ups."),
    ("Dr. Aditya Banerjee", "Male", "Pulmonologist", "MBBS, MD (Pulmonary Medicine)", 11, 900,
     "English, Bengali, Hindi", "BreatheEasy Chest Clinic", "Kolkata",
     "Asthma, COPD, allergies and post-infection breathing problems."),
    ("Dr. Farah Siddiqui", "Female", "Gastroenterologist", "MBBS, MD, DM (Gastroenterology)", 14, 1150,
     "English, Hindi, Urdu", "GutHealth Digestive Centre", "Bhopal",
     "Acidity, IBS, liver health and digestive disorders."),
    ("Dr. Karan Malhotra", "Male", "General Physician", "MBBS", 6, 349,
     "English, Hindi, Punjabi", "Family Health Clinic", "Delhi",
     "Fever, infections, routine check-ups and quick everyday consultations."),
]

PENDING_DOCTOR = ("Dr. Isha Reddy", "Female", "Dermatologist", "MBBS, DDVL", 4, 599, "English, Telugu, Hindi",
                  "GlowDerm Clinic", "Hyderabad", "Cosmetic and clinical dermatology.")

PATIENTS = [
    ("Aarav Patel", "Male", "Ahmedabad"), ("Diya Menon", "Female", "Kochi"), ("Ishaan Gupta", "Male", "Delhi"),
    ("Kavya Reddy", "Female", "Hyderabad"), ("Vivaan Joshi", "Male", "Pune"), ("Saanvi Das", "Female", "Kolkata"),
    ("Aditya Kumar", "Male", "Patna"), ("Anika Bose", "Female", "Kolkata"), ("Reyansh Shah", "Male", "Mumbai"),
    ("Myra Pillai", "Female", "Chennai"), ("Arnav Mishra", "Male", "Lucknow"), ("Ira Chatterjee", "Female", "Kolkata"),
    ("Kabir Sethi", "Male", "Chandigarh"), ("Anaya Fernandes", "Female", "Goa"), ("Dhruv Rathore", "Male", "Jaipur"),
    ("Tara Krishnan", "Female", "Bengaluru"), ("Yash Thakur", "Male", "Indore"), ("Zara Hussain", "Female", "Bhopal"),
    ("Neel Banerjee", "Male", "Kolkata"), ("Riya Saxena", "Female", "Noida"),
]

REASONS = {
    "General Physician": ["Fever and body ache for 3 days", "Persistent cough", "Routine health check", "Fatigue and weakness"],
    "Cardiologist": ["High BP readings at home", "Palpitations on climbing stairs", "Cholesterol report review"],
    "Dermatologist": ["Acne flare-up", "Itchy rash on arms", "Hair fall for 2 months", "Pigmentation on face"],
    "Pediatrician": ["Child has cold and mild fever", "Vaccination schedule query", "Poor appetite in toddler"],
    "Psychiatrist": ["Difficulty sleeping", "Feeling anxious at work", "Low mood for several weeks"],
    "Gynecologist": ["Irregular periods", "PCOS follow-up", "Pregnancy planning consultation"],
    "Orthopedic": ["Lower back pain", "Knee pain while walking", "Ankle sprain follow-up"],
    "ENT Specialist": ["Blocked nose and sinus pain", "Ear pain", "Recurrent sore throat"],
    "Neurologist": ["Frequent headaches", "Tingling in hands", "Migraine review"],
    "Endocrinologist": ["Thyroid report review", "Sugar levels high", "Diabetes follow-up"],
    "Pulmonologist": ["Wheezing at night", "Breathlessness after viral fever", "Asthma review"],
    "Gastroenterologist": ["Acidity after meals", "Bloating and gas", "Irregular bowel habits"],
}

DIAGNOSES = {
    "General Physician": ["Acute viral fever", "Upper respiratory tract infection", "Vitamin D deficiency", "Acute gastroenteritis"],
    "Cardiologist": ["Essential hypertension — stage 1", "Dyslipidaemia", "Benign palpitations"],
    "Dermatologist": ["Acne vulgaris (grade 2)", "Contact dermatitis", "Telogen effluvium"],
    "Pediatrician": ["Common cold", "Acute pharyngitis", "Mild dehydration"],
    "Psychiatrist": ["Generalised anxiety — mild", "Insomnia", "Adjustment difficulties"],
    "Gynecologist": ["Polycystic ovarian syndrome", "Dysmenorrhoea", "Pre-conception counselling"],
    "Orthopedic": ["Mechanical low back pain", "Early knee osteoarthritis", "Grade 1 ankle sprain"],
    "ENT Specialist": ["Allergic rhinitis", "Acute sinusitis", "Otitis externa"],
    "Neurologist": ["Migraine without aura", "Tension-type headache", "Carpal tunnel syndrome"],
    "Endocrinologist": ["Type 2 diabetes mellitus", "Hypothyroidism", "Prediabetes"],
    "Pulmonologist": ["Mild persistent asthma", "Post-viral cough", "Allergic bronchitis"],
    "Gastroenterologist": ["GERD", "Irritable bowel syndrome", "Functional dyspepsia"],
}

MEDS = {
    "General Physician": [("Paracetamol 650 mg", "1 tablet", "SOS (max 3/day)", "3 days", "After food"),
                          ("Cetirizine 10 mg", "1 tablet", "Once at night", "5 days", "May cause drowsiness"),
                          ("ORS sachet", "1 sachet in 1 L water", "Sip through the day", "3 days", "")],
    "Cardiologist": [("Amlodipine 5 mg", "1 tablet", "Once daily", "30 days", "Same time every day"),
                     ("Atorvastatin 10 mg", "1 tablet", "Once at night", "30 days", "")],
    "Dermatologist": [("Clindamycin 1% gel", "Thin layer", "Once at night", "6 weeks", "On affected areas only"),
                      ("Gentle moisturiser", "Apply", "Twice daily", "Ongoing", "")],
    "Pediatrician": [("Saline nasal drops", "2 drops each nostril", "3 times a day", "5 days", ""),
                     ("ORS", "As advised", "After each loose stool", "3 days", "")],
    "Psychiatrist": [("Melatonin 3 mg", "1 tablet", "30 min before bed", "14 days", "Keep fixed sleep time")],
    "Gynecologist": [("Folic acid 5 mg", "1 tablet", "Once daily", "90 days", ""),
                     ("Iron + folic acid", "1 tablet", "Once daily", "60 days", "After lunch")],
    "Orthopedic": [("Diclofenac gel", "Apply locally", "3 times a day", "10 days", "Do not apply on broken skin"),
                   ("Calcium + Vitamin D3", "1 tablet", "Once daily", "60 days", "After food")],
    "ENT Specialist": [("Saline nasal spray", "2 sprays each nostril", "3 times a day", "10 days", ""),
                       ("Fluticasone nasal spray", "1 spray each nostril", "Once daily", "14 days", "")],
    "Neurologist": [("Paracetamol 650 mg", "1 tablet", "SOS for headache", "10 days", "Max 3 per day"),
                    ("Magnesium 250 mg", "1 tablet", "Once at night", "30 days", "")],
    "Endocrinologist": [("Metformin 500 mg", "1 tablet", "Twice daily", "30 days", "After meals"),
                        ("Vitamin D3 60,000 IU", "1 sachet", "Once weekly", "8 weeks", "With milk")],
    "Pulmonologist": [("Salbutamol inhaler", "2 puffs", "SOS for wheeze", "30 days", "Use with spacer"),
                      ("Montelukast 10 mg", "1 tablet", "Once at night", "30 days", "")],
    "Gastroenterologist": [("Pantoprazole 40 mg", "1 tablet", "Once daily", "14 days", "Before breakfast"),
                           ("Simethicone", "1 tablet", "After meals", "7 days", "")],
}

ADVICE = [
    "Stay hydrated, rest well and avoid self-medication. Review if symptoms persist beyond 3 days.",
    "Regular 30-minute walks, reduce salt and processed food. Track readings at home.",
    "Follow the routine consistently for 6 weeks before judging results.",
    "Maintain a symptom diary and share it at the follow-up visit.",
]

REVIEW_TEXT = [
    "Very patient and explained everything clearly.",
    "Quick, helpful consultation. Prescription came instantly.",
    "Felt heard. Great follow-up advice.",
    "Good doctor, call started a few minutes late.",
    "Excellent — saved me a trip to the hospital.",
    "Clear plan and practical tips.",
]


def seed_demo() -> None:  # noqa: C901 - one-off data builder
    rng = random.Random(20261209)
    t0 = now()
    pw_demo = hash_password("Demo@123", 60_000)
    hashes = {email: hash_password(pw, 60_000) for _, email, pw in DEMO_ACCOUNTS}

    def ts(dt: datetime) -> str:
        return dt.strftime(TS_FMT)

    with db.get_conn() as conn:
        def add_user(role, name, email, pw_hash, gender, dob, city, phone, created):
            cur = conn.execute(
                """INSERT INTO users (role, full_name, email, phone, password_hash, gender, dob, city, avatar_color,
                                      created_at, last_login) VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
                (role, name, email, phone, pw_hash, gender, dob, city, rng.choice(COLORS), ts(created),
                 ts(t0 - timedelta(hours=rng.randint(1, 72)))),
            )
            return int(cur.lastrowid)

        # ── admin
        admin_id = add_user("admin", "Aisha Verma", "admin@caresphere.demo", hashes["admin@caresphere.demo"],
                            "Female", "1988-02-11", "Bengaluru", "+91 98450 10001", t0 - timedelta(days=200))

        # ── doctors
        doctor_ids: dict[str, list[int]] = {}
        doc_fee: dict[int, float] = {}
        doc_spec: dict[int, str] = {}
        all_docs: list[int] = []
        for i, (name, gender, spec, qual, exp, fee, langs, hosp, city, bio) in enumerate(DOCTORS):
            email = "doctor@caresphere.demo" if i == 0 else f"{name.split()[1].lower()}.{name.split()[-1].lower()}@caresphere.demo"
            pw = hashes["doctor@caresphere.demo"] if i == 0 else pw_demo
            dob = f"{t0.year - 32 - exp}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"
            uid = add_user("doctor", name, email, pw, gender, dob, city, f"+91 9{rng.randint(100000000, 999999999)}",
                           t0 - timedelta(days=rng.randint(150, 190)))
            conn.execute(
                """INSERT INTO doctor_profiles (user_id, specialty, qualification, experience_years, fee, languages, bio,
                                                license_no, hospital, is_verified) VALUES (?,?,?,?,?,?,?,?,?,1)""",
                (uid, spec, qual, exp, fee, langs, bio, f"MCI-{rng.randint(10000, 99999)}", hosp),
            )
            slot = 30 if fee >= 600 else 20
            for wd in range(6):
                conn.execute("INSERT INTO availability (doctor_id, weekday, start_time, end_time, slot_minutes) VALUES (?,?,?,?,?)",
                             (uid, wd, "09:30" if i % 2 else "10:00", "13:00", slot))
                conn.execute("INSERT INTO availability (doctor_id, weekday, start_time, end_time, slot_minutes) VALUES (?,?,?,?,?)",
                             (uid, wd, "16:00" if i % 3 else "17:00", "21:00", slot))
            if i % 4 == 0:  # some doctors also work Sunday mornings
                conn.execute("INSERT INTO availability (doctor_id, weekday, start_time, end_time, slot_minutes) VALUES (?,?,?,?,?)",
                             (uid, 6, "10:00", "12:00", slot))
            doctor_ids.setdefault(spec, []).append(uid)
            doc_fee[uid] = fee
            doc_spec[uid] = spec
            all_docs.append(uid)
        demo_doc = all_docs[0]

        name, gender, spec, qual, exp, fee, langs, hosp, city, bio = PENDING_DOCTOR
        pend = add_user("doctor", name, "isha.reddy@caresphere.demo", pw_demo, gender, "1993-07-21", city,
                        "+91 99887 66554", t0 - timedelta(days=2))
        conn.execute(
            """INSERT INTO doctor_profiles (user_id, specialty, qualification, experience_years, fee, languages, bio,
                                            license_no, hospital, is_verified) VALUES (?,?,?,?,?,?,?,?,?,0)""",
            (pend, spec, qual, exp, fee, langs, bio, "TSMC-48213", hosp),
        )

        # ── patients
        demo_pat = add_user("patient", "Rahul Sharma", "patient@caresphere.demo", hashes["patient@caresphere.demo"],
                            "Male", "1991-05-14", "Bengaluru", "+91 98860 12345", t0 - timedelta(days=170))
        conn.execute(
            """INSERT INTO patient_profiles (user_id, blood_group, height_cm, weight_kg, allergies, chronic_conditions,
                                             current_medications, emergency_contact) VALUES (?,?,?,?,?,?,?,?)""",
            (demo_pat, "B+", 176, 77.4, "Penicillin", "Mild hypertension", "Amlodipine 5 mg once daily",
             "Neha Sharma (spouse) · +91 98860 54321"),
        )
        patient_ids = [demo_pat]
        groups = ["A+", "B+", "O+", "AB+", "O-", "A-", "B-"]
        conditions = ["", "", "", "Asthma", "Type 2 diabetes", "Hypothyroidism", "Hypertension", "Migraine"]
        for n, (pname, g, city) in enumerate(PATIENTS):
            first, last = pname.lower().split()
            age = rng.randint(4, 72) if n % 6 else rng.randint(3, 12)
            dob = f"{t0.year - age}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}"
            uid = add_user("patient", pname, f"{first}.{last}@example.com", pw_demo, g, dob, city,
                           f"+91 9{rng.randint(100000000, 999999999)}", t0 - timedelta(days=rng.randint(1, 180)))
            conn.execute(
                "INSERT INTO patient_profiles (user_id, blood_group, height_cm, weight_kg, allergies, chronic_conditions) VALUES (?,?,?,?,?,?)",
                (uid, rng.choice(groups), rng.randint(150, 185), rng.randint(48, 92),
                 rng.choice(["", "", "Sulfa drugs", "Peanuts", "Dust"]), rng.choice(conditions)),
            )
            patient_ids.append(uid)

        # ── appointments
        used: set[tuple[int, str]] = set()

        def free_time(doc: int, day: datetime, hours=(10, 11, 12, 17, 18, 19, 20)) -> datetime | None:
            for _ in range(20):
                h = rng.choice(hours)
                m = rng.choice([0, 20, 30, 40]) if doc_fee[doc] < 600 else rng.choice([0, 30])
                dt = day.replace(hour=h, minute=m, second=0, microsecond=0)
                if (doc, to_db(dt)) not in used:
                    used.add((doc, to_db(dt)))
                    return dt
            return None

        def add_appt(pat, doc, when, status, mode=None, reason=None, created=None) -> int:
            spec_ = doc_spec[doc]
            mode = mode or rng.choices(["video", "audio", "chat"], [7, 2, 1])[0]
            reason = reason or rng.choice(REASONS[spec_])
            created = created or (when - timedelta(days=rng.randint(1, 6), hours=rng.randint(0, 8)))
            if created > t0:
                created = t0 - timedelta(minutes=rng.randint(5, 120))
            pay = "refunded" if status == "cancelled" else "paid"
            cur = conn.execute(
                """INSERT INTO appointments (patient_id, doctor_id, scheduled_at, duration, mode, reason, status, room_id,
                                             fee, payment_status, cancel_reason, cancelled_by, created_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (pat, doc, to_db(when), 30, mode, reason, status, f"CareSphere-{new_token(9).replace('-', '').replace('_', '')}",
                 doc_fee[doc], pay, "Schedule conflict" if status == "cancelled" else None,
                 rng.choice(["patient", "doctor"]) if status == "cancelled" else None, ts(created)),
            )
            aid = int(cur.lastrowid)
            price = price_breakdown(doc_fee[doc])
            conn.execute(
                """INSERT INTO invoices (invoice_no, appointment_id, patient_id, doctor_id, consult_fee, platform_fee, tax,
                                         total, method, status, txn_ref, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
                (f"INV-{created:%Y%m}-{aid:05d}", aid, pat, doc, price["consult_fee"], price["platform_fee"], price["tax"],
                 price["total"], rng.choice(["UPI", "UPI", "Card", "Net banking", "Wallet"]),
                 "refunded" if status == "cancelled" else "paid", f"TXN{new_token(6).upper()}", ts(created)),
            )
            if status == "completed":
                complete(aid, pat, doc, when)
            return aid

        def complete(aid, pat, doc, when, diagnosis=None, meds=None, advice=None, review=True):
            spec_ = doc_spec[doc]
            diagnosis = diagnosis or rng.choice(DIAGNOSES[spec_])
            conn.execute(
                """INSERT INTO consultations (appointment_id, subjective, objective, assessment, plan, diagnosis,
                                              follow_up_date, created_at) VALUES (?,?,?,?,?,?,?,?)""",
                (aid, "Patient reports symptoms as per booking reason.", "Vitals reviewed on call; no distress noted.",
                 diagnosis, "Medication and lifestyle advice as prescribed.", diagnosis,
                 (when + timedelta(days=14)).strftime("%Y-%m-%d"), ts(when + timedelta(minutes=25))),
            )
            meds = meds if meds is not None else rng.sample(MEDS[spec_], k=min(len(MEDS[spec_]), rng.randint(1, 2)))
            cur = conn.execute(
                "INSERT INTO prescriptions (appointment_id, patient_id, doctor_id, diagnosis, advice, created_at) VALUES (?,?,?,?,?,?)",
                (aid, pat, doc, diagnosis, advice or rng.choice(ADVICE), ts(when + timedelta(minutes=26))),
            )
            rx = int(cur.lastrowid)
            conn.executemany(
                "INSERT INTO prescription_items (prescription_id, medicine, dosage, frequency, duration, instructions) VALUES (?,?,?,?,?,?)",
                [(rx, *m) for m in meds],
            )
            if review and rng.random() < 0.65:
                rating = rng.choices([5, 4, 3, 2], [55, 32, 10, 3])[0]
                conn.execute(
                    "INSERT INTO reviews (appointment_id, patient_id, doctor_id, rating, comment, created_at) VALUES (?,?,?,?,?,?)",
                    (aid, pat, doc, rating, rng.choice(REVIEW_TEXT), ts(when + timedelta(hours=rng.randint(1, 30)))),
                )

        # history: last 120 days
        weights = [6 if d == demo_doc else 2 for d in all_docs]
        for back in range(120, 0, -1):
            day = t0 - timedelta(days=back)
            for _ in range(rng.choices([0, 1, 2, 3, 4], [1, 3, 4, 3, 1])[0] + (1 if back < 45 else 0)):
                doc = rng.choices(all_docs, weights)[0]
                pat = rng.choice(patient_ids[1:])
                when = free_time(doc, day)
                if not when:
                    continue
                status = rng.choices(["completed", "cancelled", "no_show"], [84, 12, 4])[0]
                add_appt(pat, doc, when, status)

        # demo patient's own history
        cardio = doctor_ids["Cardiologist"][0]
        derm = doctor_ids["Dermatologist"][0]
        a1 = add_appt(demo_pat, derm, (t0 - timedelta(days=41)).replace(hour=18, minute=0, second=0), "confirmed",
                      "video", "Itchy rash on forearms")
        conn.execute("UPDATE appointments SET status='completed' WHERE id=?", (a1,))
        complete(a1, demo_pat, derm, t0 - timedelta(days=41), "Contact dermatitis",
                 [("Mometasone 0.1% cream", "Thin layer", "Once daily", "7 days", "Only on rash"),
                  ("Cetirizine 10 mg", "1 tablet", "Once at night", "7 days", "")],
                 "Switch to a mild, fragrance-free detergent. Avoid scratching.", review=False)
        a2 = add_appt(demo_pat, demo_doc, (t0 - timedelta(days=9)).replace(hour=11, minute=0, second=0), "confirmed",
                      "video", "Home BP readings around 135/88")
        conn.execute("UPDATE appointments SET status='completed' WHERE id=?", (a2,))
        complete(a2, demo_pat, demo_doc, t0 - timedelta(days=9), "Essential hypertension — stage 1",
                 [("Amlodipine 5 mg", "1 tablet", "Once daily", "30 days", "Same time every morning"),
                  ("Vitamin D3 60,000 IU", "1 sachet", "Once weekly", "8 weeks", "With milk")],
                 "Reduce salt to under 5 g/day, walk 30 minutes daily, log BP every morning and evening.", review=False)
        conn.execute(
            "INSERT INTO reviews (appointment_id, patient_id, doctor_id, rating, comment, created_at) VALUES (?,?,?,?,?,?)",
            (a2, demo_pat, demo_doc, 5, "Dr. Rao explained my BP readings brilliantly.", ts(t0 - timedelta(days=8))),
        )

        # upcoming: next 10 days for everyone
        for ahead in range(0, 11):
            day = t0 + timedelta(days=ahead)
            for _ in range(rng.randint(1, 4)):
                doc = rng.choices(all_docs, weights)[0]
                when = free_time(doc, day)
                if when and when > t0 + timedelta(minutes=45):
                    add_appt(rng.choice(patient_ids[1:]), doc, when, "confirmed")

        # demo patient: one joinable right now, one later this week
        soon = (t0 + timedelta(minutes=10)).replace(second=0)
        soon = soon.replace(minute=(soon.minute // 5) * 5)
        used.add((demo_doc, to_db(soon)))
        add_appt(demo_pat, demo_doc, soon, "confirmed", "video", "Follow-up: BP readings after starting Amlodipine",
                 created=t0 - timedelta(days=2))
        later = (t0 + timedelta(days=3)).replace(hour=11, minute=0, second=0)
        if (cardio, to_db(later)) in used:
            later = later.replace(minute=30)
        used.add((cardio, to_db(later)))
        add_appt(demo_pat, cardio, later, "confirmed", "video", "Cardiology opinion on blood pressure",
                 created=t0 - timedelta(days=1))

        # demo doctor: a full-looking day
        for offs in (60, 120, 210):
            when = (t0 + timedelta(minutes=offs)).replace(second=0)
            when = when.replace(minute=(when.minute // 10) * 10)
            if (demo_doc, to_db(when)) not in used:
                used.add((demo_doc, to_db(when)))
                add_appt(rng.choice(patient_ids[1:]), demo_doc, when, "confirmed", created=t0 - timedelta(days=1))

        # ── vitals for demo patient (60 days, improving BP)
        for k in range(30):
            when = t0 - timedelta(days=60 - 2 * k, hours=rng.randint(0, 3))
            prog = k / 29
            conn.execute(
                """INSERT INTO vitals (patient_id, recorded_at, systolic, diastolic, heart_rate, glucose, spo2, temperature, weight)
                   VALUES (?,?,?,?,?,?,?,?,?)""",
                (demo_pat, to_db(when.replace(hour=8, minute=rng.choice([0, 10, 20, 30])))[:16],
                 int(138 - 14 * prog + rng.randint(-4, 4)), int(89 - 8 * prog + rng.randint(-3, 3)),
                 rng.randint(68, 84), round(rng.uniform(88, 104), 0), rng.randint(96, 99),
                 round(rng.uniform(36.4, 37.0), 1), round(78.6 - 1.4 * prog + rng.uniform(-0.3, 0.3), 1)),
            )
        # a few vitals for other patients
        for pid in patient_ids[1:8]:
            for k in range(6):
                conn.execute(
                    """INSERT INTO vitals (patient_id, recorded_at, systolic, diastolic, heart_rate, glucose, spo2, temperature, weight)
                       VALUES (?,?,?,?,?,?,?,?,?)""",
                    (pid, to_db(t0 - timedelta(days=30 - 5 * k)), rng.randint(110, 145), rng.randint(70, 94),
                     rng.randint(62, 96), rng.randint(84, 140), rng.randint(95, 99), round(rng.uniform(36.3, 37.4), 1),
                     rng.randint(50, 90)),
                )

        # ── records
        cbc = (
            "COMPLETE BLOOD COUNT\nPatient: Rahul Sharma   Age/Sex: 35/M\nLab: Demo Diagnostics\n\n"
            "Haemoglobin        14.2 g/dL     (13.0 - 17.0)\nWBC count          7,400 /uL     (4,000 - 11,000)\n"
            "Platelets          2.6 lakh/uL   (1.5 - 4.1)\nRBC count          4.9 mill/uL   (4.5 - 5.5)\n"
            "ESR                12 mm/hr      (0 - 15)\n\nImpression: Within normal limits.\n"
        ).encode()
        lipid = (
            "LIPID PROFILE (fasting)\nPatient: Rahul Sharma\n\nTotal cholesterol   208 mg/dL  (<200)  HIGH\n"
            "LDL                 132 mg/dL  (<100)  HIGH\nHDL                 44 mg/dL   (>40)\n"
            "Triglycerides       160 mg/dL  (<150)  BORDERLINE\n\nAdvice: Diet modification, repeat in 3 months.\n"
        ).encode()
        for title, fname, data, days in (("Complete Blood Count", "cbc_report.txt", cbc, 20),
                                         ("Lipid Profile", "lipid_profile.txt", lipid, 12)):
            conn.execute(
                "INSERT INTO records (patient_id, title, category, filename, mime, size_bytes, data, notes, uploaded_at) VALUES (?,?,?,?,?,?,?,?,?)",
                (demo_pat, title, "Lab report", fname, "text/plain", len(data), data, "Uploaded before consultation",
                 ts(t0 - timedelta(days=days))),
            )

        # ── messages
        convo = [
            (demo_pat, demo_doc, "Hello doctor, my BP this morning was 128/82. Is that okay?", 3 * 24 * 60),
            (demo_doc, demo_pat, "That's a good improvement, Rahul. Keep logging twice a day.", 3 * 24 * 60 - 40),
            (demo_pat, demo_doc, "Should I continue the Vitamin D sachets after 8 weeks?", 26 * 60),
            (demo_doc, demo_pat, "We'll re-check levels then. Let's review everything in today's follow-up.", 90),
        ]
        for s, r, body, mins in convo:
            conn.execute(
                "INSERT INTO messages (sender_id, receiver_id, body, is_read, created_at) VALUES (?,?,?,?,?)",
                (s, r, body, 0 if mins < 120 else 1, ts(t0 - timedelta(minutes=mins))),
            )

        # ── notifications
        notes = [
            (demo_pat, "Appointment confirmed", "Dr. Ananya Rao · today", "success", 2 * 24 * 60),
            (demo_pat, "New message from Dr. Ananya Rao", "We'll review everything in today's follow-up.", "info", 90),
            (demo_pat, "Lab report uploaded", "Lipid Profile is now in your records.", "info", 12 * 24 * 60),
            (demo_doc, "New appointment booked", "Rahul Sharma · today", "info", 2 * 24 * 60),
            (demo_doc, "New 5★ review", "Dr. Rao explained my BP readings brilliantly.", "success", 8 * 24 * 60),
            (admin_id, "New doctor awaiting verification", "Dr. Isha Reddy · Dermatologist", "warning", 2 * 24 * 60),
        ]
        for uid, title, body, kind, mins in notes:
            conn.execute(
                "INSERT INTO notifications (user_id, title, body, kind, is_read, created_at) VALUES (?,?,?,?,0,?)",
                (uid, title, body, kind, ts(t0 - timedelta(minutes=mins))),
            )
        conn.execute(
            "INSERT INTO audit_log (user_id, action, details, created_at) VALUES (?,?,?,?)",
            (admin_id, "seed", "Demo data loaded", ts(t0)),
        )

    for d in all_docs:
        refresh_rating(d)


# ── Live-mode helpers ───────────────────────────────────────────────────────
def demo_emails() -> list[str]:
    emails = [email for _, email, _ in DEMO_ACCOUNTS] + ["isha.reddy@caresphere.demo"]
    for i, d in enumerate(DOCTORS):
        if i:
            emails.append(f"{d[0].split()[1].lower()}.{d[0].split()[-1].lower()}@caresphere.demo")
    for pname, _, _ in PATIENTS:
        first, last = pname.lower().split()
        emails.append(f"{first}.{last}@example.com")
    return emails


def disable_demo_accounts() -> int:
    """Live mode: block sign-in for every seeded demo account (their passwords are public)."""
    emails = demo_emails()
    marks = ",".join("?" * len(emails))
    with db.get_conn() as conn:
        cur = conn.execute(
            f"UPDATE users SET is_active=0 WHERE is_active=1 AND (email LIKE '%@caresphere.demo' OR email IN ({marks}))",
            emails,
        )
        return cur.rowcount or 0


def ensure_admin() -> str:
    """Create the administrator from Secrets (ADMIN_EMAIL / ADMIN_PASSWORD) if it doesn't exist yet.

    Returns one of: created, exists, missing, weak, invalid.
    """
    from core_config import admin_credentials
    from core_security import password_issues, valid_email
    from core_timeutil import stamp

    email, password, name = admin_credentials()
    if not email or not password:
        return "missing"
    if not valid_email(email):
        return "invalid"
    if password_issues(password):
        return "weak"
    existing = db.query_one("SELECT id, is_active FROM users WHERE email=?", (email,))
    if existing:
        if not existing["is_active"]:  # a reboot always restores admin access to the clinic
            db.execute("UPDATE users SET is_active=1, failed_logins=0, locked_until=NULL WHERE id=?", (existing["id"],))
            return "reactivated"
        return "exists"
    db.execute(
        """INSERT INTO users (role, full_name, email, password_hash, avatar_color, created_at)
           VALUES ('admin', ?, ?, ?, '#4F46E5', ?)""",
        (name or "Administrator", email, hash_password(password), stamp()),
    )
    return "created"


def active_admins() -> int:
    return int(db.scalar("SELECT COUNT(*) FROM users WHERE role='admin' AND is_active=1"))

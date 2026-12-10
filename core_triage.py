"""Rule-based symptom triage.

This is a navigation aid, not a diagnostic tool: it estimates urgency and the
most relevant specialty so the patient can book the right doctor. Red-flag
symptoms always short-circuit to emergency guidance.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from core_config import EMERGENCY_NUMBER, MENTAL_HEALTH_HELPLINE

# symptom → (body system, {specialty: weight})
SYMPTOMS: dict[str, tuple[str, dict[str, int]]] = {
    "Fever": ("General", {"General Physician": 3, "Pediatrician": 1}),
    "Cough": ("Respiratory", {"Pulmonologist": 2, "General Physician": 2}),
    "Sore throat": ("ENT", {"ENT Specialist": 3, "General Physician": 1}),
    "Runny or blocked nose": ("ENT", {"ENT Specialist": 2, "General Physician": 2}),
    "Ear pain or discharge": ("ENT", {"ENT Specialist": 4}),
    "Wheezing": ("Respiratory", {"Pulmonologist": 4}),
    "Mild shortness of breath on exertion": ("Respiratory", {"Pulmonologist": 3, "Cardiologist": 2}),
    "Headache": ("Neurological", {"General Physician": 2, "Neurologist": 2}),
    "Dizziness": ("Neurological", {"Neurologist": 2, "Cardiologist": 1, "ENT Specialist": 1}),
    "Numbness or tingling": ("Neurological", {"Neurologist": 4}),
    "Palpitations": ("Cardiac", {"Cardiologist": 4}),
    "Swelling in legs": ("Cardiac", {"Cardiologist": 3, "General Physician": 1}),
    "Fatigue": ("General", {"General Physician": 2, "Endocrinologist": 1}),
    "Body aches": ("General", {"General Physician": 3}),
    "Nausea or vomiting": ("Digestive", {"Gastroenterologist": 3, "General Physician": 2}),
    "Diarrhoea": ("Digestive", {"Gastroenterologist": 3, "General Physician": 2}),
    "Acidity or heartburn": ("Digestive", {"Gastroenterologist": 4}),
    "Mild abdominal pain": ("Digestive", {"Gastroenterologist": 3, "General Physician": 1}),
    "Constipation": ("Digestive", {"Gastroenterologist": 3}),
    "Skin rash": ("Skin", {"Dermatologist": 4}),
    "Itching": ("Skin", {"Dermatologist": 3}),
    "Acne": ("Skin", {"Dermatologist": 4}),
    "Hair loss": ("Skin", {"Dermatologist": 3, "Endocrinologist": 1}),
    "Joint pain": ("Musculoskeletal", {"Orthopedic": 4}),
    "Back or neck pain": ("Musculoskeletal", {"Orthopedic": 4}),
    "Sports injury or sprain": ("Musculoskeletal", {"Orthopedic": 5}),
    "Anxiety or constant worry": ("Mental health", {"Psychiatrist": 4}),
    "Low mood or loss of interest": ("Mental health", {"Psychiatrist": 4}),
    "Trouble sleeping": ("Mental health", {"Psychiatrist": 2, "General Physician": 1}),
    "Excessive thirst or frequent urination": ("Endocrine", {"Endocrinologist": 5}),
    "Unexplained weight change": ("Endocrine", {"Endocrinologist": 3, "General Physician": 1}),
    "Irregular or painful periods": ("Women's health", {"Gynecologist": 5}),
    "Pregnancy-related concern": ("Women's health", {"Gynecologist": 5}),
    "Burning urination": ("Urinary", {"General Physician": 3, "Gynecologist": 1}),
}

# red flags → message. Any selection means "seek emergency care now".
RED_FLAGS: dict[str, str] = {
    "Chest pain, pressure or tightness": "Possible heart emergency",
    "Severe difficulty breathing": "Breathing emergency",
    "Face drooping, arm weakness or slurred speech": "Possible stroke — note the time symptoms started",
    "Fainting or loss of consciousness": "Loss of consciousness",
    "Seizure / fit": "Seizure",
    "Severe bleeding that won't stop": "Uncontrolled bleeding",
    "Coughing or vomiting blood": "Internal bleeding",
    "Swelling of lips, tongue or throat": "Possible severe allergic reaction (anaphylaxis)",
    "High fever with stiff neck or confusion": "Possible serious infection",
    "Sudden, worst-ever headache": "Possible bleeding in the brain",
    "Severe abdominal pain": "Possible abdominal emergency",
    "Thoughts of harming myself": "Mental health crisis",
}

SELF_CARE: dict[str, str] = {
    "General": "Rest, stay well hydrated and track your temperature twice a day.",
    "Respiratory": "Steam inhalation and warm fluids can ease congestion; avoid smoke and dust.",
    "ENT": "Warm salt-water gargles and plenty of fluids usually help mild throat/nose symptoms.",
    "Digestive": "Take small, bland meals and oral rehydration solution (ORS) to replace lost fluids.",
    "Skin": "Avoid new cosmetics or detergents, keep the area clean and dry, and don't scratch.",
    "Musculoskeletal": "Rest the area, apply a cold pack for 15 minutes at a time, and avoid heavy lifting.",
    "Mental health": "Keep a regular sleep routine, limit caffeine and talk to someone you trust.",
    "Neurological": "Rest in a quiet, dark room, stay hydrated and avoid screens for a while.",
    "Cardiac": "Avoid strenuous activity and caffeine until you've been evaluated.",
    "Endocrine": "Note your fluid intake, urination and weight daily to share with your doctor.",
    "Women's health": "Keep a log of dates, flow and pain levels to share with your doctor.",
    "Urinary": "Drink plenty of water and don't hold urine for long periods.",
}


@dataclass
class TriageResult:
    level: str                 # emergency | urgent | soon | routine | self_care
    title: str
    message: str
    tone: str                  # red | orange | yellow | blue | green
    specialty: str
    alternatives: list[str] = field(default_factory=list)
    red_flags: list[str] = field(default_factory=list)
    self_care: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)


def assess(
    symptoms: list[str],
    red_flags: list[str],
    age: int,
    days: int,
    severity: int,
    pregnant: bool = False,
    chronic: bool = False,
) -> TriageResult:
    if red_flags:
        crisis = "Thoughts of harming myself" in red_flags
        msg = (
            f"Call **{EMERGENCY_NUMBER}** or go to the nearest emergency department now. "
            "Do not wait for an online consultation."
        )
        if crisis:
            msg += (
                f" If you are thinking about harming yourself, you can also call Tele-MANAS on **{MENTAL_HEALTH_HELPLINE}** "
                "(free, 24×7) and tell someone you trust right now."
            )
        return TriageResult(
            level="emergency",
            title="Seek emergency care immediately",
            message=msg,
            tone="red",
            specialty="Psychiatrist" if crisis and len(red_flags) == 1 else "General Physician",
            red_flags=[f"{f} — {RED_FLAGS.get(f, '')}" for f in red_flags],
        )

    scores: dict[str, int] = {}
    systems: list[str] = []
    for s in symptoms:
        system, weights = SYMPTOMS.get(s, ("General", {"General Physician": 1}))
        systems.append(system)
        for spec, w in weights.items():
            scores[spec] = scores.get(spec, 0) + w
    if age < 14:
        scores["Pediatrician"] = scores.get("Pediatrician", 0) + 10
    if pregnant:
        scores["Gynecologist"] = scores.get("Gynecologist", 0) + 4
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    specialty = ranked[0][0] if ranked else "General Physician"
    alternatives = [s for s, _ in ranked[1:3]]

    reasons: list[str] = []
    risk = 0
    if severity >= 8:
        risk += 3
        reasons.append("severe symptoms")
    elif severity >= 6:
        risk += 2
        reasons.append("moderately severe symptoms")
    if days >= 7:
        risk += 2
        reasons.append("symptoms lasting a week or more")
    elif days >= 3:
        risk += 1
        reasons.append("symptoms lasting several days")
    if age >= 65 or age < 2:
        risk += 2
        reasons.append("age-related risk")
    if pregnant:
        risk += 2
        reasons.append("pregnancy")
    if chronic:
        risk += 1
        reasons.append("existing long-term condition")
    if "Fever" in symptoms and days >= 3:
        risk += 1
        reasons.append("fever beyond 3 days")
    if len(symptoms) >= 4:
        risk += 1
        reasons.append("multiple symptoms together")

    tips = list(dict.fromkeys(SELF_CARE[s] for s in systems if s in SELF_CARE))[:4]

    if risk >= 6:
        return TriageResult("urgent", "See a doctor today",
                            "Your answers suggest you should be assessed within the next few hours. "
                            "Book the earliest video consultation, or visit a clinic if none is available.",
                            "orange", specialty, alternatives, self_care=tips, reasons=reasons)
    if risk >= 3:
        return TriageResult("soon", "Consult a doctor within 24–48 hours",
                            "A teleconsultation is a good next step. Watch for any worsening in the meantime.",
                            "yellow", specialty, alternatives, self_care=tips, reasons=reasons)
    if severity <= 3 and days <= 2:
        return TriageResult("self_care", "Self-care is likely enough for now",
                            "Your symptoms sound mild. Try the self-care steps below and book a consultation "
                            "if things don't improve in 2–3 days or get worse.",
                            "green", specialty, alternatives, self_care=tips, reasons=reasons or ["mild, recent symptoms"])
    return TriageResult("routine", "Book a routine teleconsultation",
                        "A routine online consultation at a convenient time is appropriate.",
                        "blue", specialty, alternatives, self_care=tips, reasons=reasons or ["persistent but mild symptoms"])

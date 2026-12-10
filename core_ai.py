"""Optional AI health assistant powered by Anthropic's Messages API.

Enabled only when ANTHROPIC_API_KEY is present in .streamlit/secrets.toml or the
environment. Uses plain HTTPS (requests) so no extra SDK is needed.
"""
from __future__ import annotations

import requests

from core_config import APP_NAME, DEFAULT_AI_MODEL, EMERGENCY_NUMBER, MENTAL_HEALTH_HELPLINE, get_secret

API_URL = "https://api.anthropic.com/v1/messages"

SYSTEM_PROMPT = f"""You are the health information assistant inside {APP_NAME}, a telemedicine portal in India.
Help patients understand symptoms, medical terms, lab values and how to prepare for a consultation.
Rules:
- You are not a doctor and must not give a diagnosis or prescribe medicines or doses. Explain possibilities in
  general terms and recommend which kind of specialist to consult on {APP_NAME}.
- If the user describes red-flag symptoms (chest pain, severe breathlessness, stroke signs, fainting, heavy bleeding,
  seizures, severe allergic reaction, thoughts of self-harm), tell them clearly to call {EMERGENCY_NUMBER} or go to the
  nearest emergency department now. For thoughts of self-harm also share Tele-MANAS {MENTAL_HEALTH_HELPLINE} (24x7, free).
- Be warm, concise and practical. Use short paragraphs or bullet points. Ask one clarifying question if needed.
"""


def api_key() -> str | None:
    return get_secret("ANTHROPIC_API_KEY")


def enabled() -> bool:
    return bool(api_key())


def ask(history: list[dict], patient_context: str = "") -> str:
    """history: [{'role': 'user'|'assistant', 'content': str}, ...]"""
    key = api_key()
    if not key:
        raise RuntimeError("AI assistant is not configured.")
    system = SYSTEM_PROMPT + (f"\nPatient context (shared by the patient): {patient_context}" if patient_context else "")
    resp = requests.post(
        API_URL,
        headers={
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": get_secret("ANTHROPIC_MODEL", DEFAULT_AI_MODEL),
            "max_tokens": 900,
            "system": system,
            "messages": history[-20:],
        },
        timeout=60,
    )
    if resp.status_code != 200:
        try:
            detail = resp.json().get("error", {}).get("message", resp.text)
        except ValueError:
            detail = resp.text
        raise RuntimeError(f"AI service error ({resp.status_code}): {detail[:300]}")
    data = resp.json()
    return "".join(block.get("text", "") for block in data.get("content", []) if block.get("type") == "text").strip()

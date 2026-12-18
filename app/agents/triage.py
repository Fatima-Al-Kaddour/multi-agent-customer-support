import os
from google import genai
from google.genai import types

from app.schemas import TriageResult

SYSTEM_INSTRUCTION = """
You are a customer support triage router. Classify the user's message into exactly one intent:
- "knowledge": Asking questions about policies, plans, pricing rules, features, or how things work.
- "action": Requesting a concrete action or change, such as upgrading/changing a plan, opening a support ticket, or cancelling a subscription.
- "escalation": Expressing strong frustration/anger, requesting a human agent, or raising an urgent/complex issue that requires human handling.

Return a concise reason and a confidence score between 0.0 and 1.0.
"""


def _fallback_triage(message: str) -> TriageResult:
    """Deterministic fallback when GEMINI_API_KEY is not configured or API fails."""
    text = message.lower()
    escalation_keywords = [
        "human", "agent", "manager", "supervisor", "angry", "ridiculous",
        "scam", "lawsuit", "موظف", "بشري", "إدارة", "شكوى", "غاضب"
    ]
    if any(k in text for k in escalation_keywords):
        return TriageResult(
            intent="escalation",
            reason="Matched escalation keywords or user requested human support.",
            confidence=0.85,
        )

    action_keywords = [
        "upgrade", "downgrade", "change plan", "switch plan", "ticket",
        "open ticket", "cancel", "update", "رقّي", "ترقية", "تذكرة", "إلغاء", "تعديل"
    ]
    if any(k in text for k in action_keywords):
        return TriageResult(
            intent="action",
            reason="Matched actionable request (plan change, ticket creation, or account update).",
            confidence=0.85,
        )

    return TriageResult(
        intent="knowledge",
        reason="Defaulted to knowledge inquiry about policies or support rules.",
        confidence=0.75,
    )


def classify_intent(message: str) -> TriageResult:
    """Classify customer message intent using Gemini structured output with safe fallback."""
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return _fallback_triage(message)

    try:
        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=message,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                response_mime_type="application/json",
                response_schema=TriageResult,
                temperature=0.1,
            ),
        )
        if response.parsed and isinstance(response.parsed, TriageResult):
            return response.parsed
        return _fallback_triage(message)
    except Exception:
        return _fallback_triage(message)
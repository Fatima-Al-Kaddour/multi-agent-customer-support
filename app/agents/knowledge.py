import os
from google import genai
from google.genai import types

from app.db import search_policies

SYSTEM_INSTRUCTION = """
You are a helpful customer support knowledge agent.
Answer the user's question accurately using ONLY the provided company policies.
If the policies do not cover the question clearly, state that clearly and offer to open a support ticket or connect with a human agent.
Keep the response concise, clear, and polite.
"""


def _format_policies_context(policies: list[dict]) -> str:
    if not policies:
        return "No matching policies found."
    chunks = []
    for p in policies:
        chunks.append(f"- [{p['category']}] {p['title']}: {p['content']}")
    return "\n".join(chunks)


def answer_knowledge_query(message: str) -> str:
    """Answer policy and informational questions grounded in SQLite policies."""
    matched_policies = search_policies(message)
    context_text = _format_policies_context(matched_policies)

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        return (
            "Based on our current support policies:\n"
            f"{context_text}\n\n"
            "Let me know if you would like to take action or open a support ticket."
        )

    try:
        client = genai.Client(api_key=api_key)
        prompt = (
            f"Company Policies:\n{context_text}\n\n"
            f"Customer Question:\n{message}"
        )
        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                temperature=0.2,
            ),
        )
        if response.text and response.text.strip():
            return response.text.strip()
    except Exception:
        pass

    return (
        "Based on our current support policies:\n"
        f"{context_text}\n\n"
        "If you need further help, I can open a support ticket for you."
    )
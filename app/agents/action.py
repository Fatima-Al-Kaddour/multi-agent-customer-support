import re
from typing import Optional

from app.db import create_pending_approval, create_ticket
from app.schemas import PendingApprovalInfo


def _extract_target_plan(message: str) -> str:
    """Extract target plan name from user message if present."""
    match = re.search(r"\b(enterprise|pro|business|starter|basic)\b", message.lower())
    if match:
        return match.group(1).capitalize()
    return "Pro"


def handle_action_request(
    session_id: str, customer_email: str, message: str
) -> tuple[str, Optional[PendingApprovalInfo]]:
    """Handle actionable support requests; sensitive changes require human approval."""
    text = message.lower()

    # Sensitive state change: requires human-in-the-loop approval before execution
    if any(k in text for k in ["upgrade", "downgrade", "change plan", "switch plan", "رقّي", "ترقية"]):
        target_plan = _extract_target_plan(message)
        payload = {"customer_email": customer_email, "new_plan": target_plan}
        record = create_pending_approval(
            session_id=session_id,
            customer_email=customer_email,
            action_name="update_customer_plan",
            payload=payload,
        )
        approval_info = PendingApprovalInfo(
            approval_id=record["id"],
            action_name="update_customer_plan",
            payload=payload,
            status="pending",
        )
        reply = (
            f"I have created a pending approval request (#{record['id']}) to update your plan to '{target_plan}' "
            f"for {customer_email}. Please confirm or approve this change before it is applied."
        )
        return reply, approval_info

    # Standard action: create support ticket immediately
    subject = message.strip()[:120] if message.strip() else "Customer support request"
    ticket = create_ticket(
        customer_email=customer_email,
        subject=subject,
        priority="medium",
    )
    reply = (
        f"I have opened support ticket #{ticket['id']} for {customer_email} "
        f"with status '{ticket['status']}' and priority '{ticket['priority']}'."
    )
    return reply, None


def handle_escalation_request(customer_email: str, message: str) -> str:
    """Create a high-priority escalation ticket and hand off to human support."""
    subject = f"ESCALATION: {message.strip()[:100]}" if message.strip() else "ESCALATION: Urgent support request"
    ticket = create_ticket(
        customer_email=customer_email,
        subject=subject,
        priority="high",
    )
    return (
        f"I understand your frustration and have escalated your case to a human specialist. "
        f"High-priority ticket #{ticket['id']} has been created for {customer_email}."
    )
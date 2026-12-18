from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    session_id: str = Field(..., min_length=1, examples=["sess-101"])
    customer_email: str = Field(..., examples=["sara@example.com"])
    message: str = Field(..., min_length=1, examples=["I want to upgrade my plan to Pro"])


class TriageResult(BaseModel):
    intent: Literal["knowledge", "action", "escalation"]
    reason: str
    confidence: float = Field(ge=0.0, le=1.0, default=0.9)


class PendingApprovalInfo(BaseModel):
    approval_id: int
    action_name: str
    payload: dict[str, Any]
    status: Literal["pending", "approved", "rejected"]


class ChatResponse(BaseModel):
    session_id: str
    intent: Literal["knowledge", "action", "escalation"]
    agent_used: str
    reply: str
    requires_approval: bool = False
    pending_approval: Optional[PendingApprovalInfo] = None


class ApprovalDecisionRequest(BaseModel):
    approval_id: int
    approved: bool


class ApprovalDecisionResponse(BaseModel):
    approval_id: int
    status: Literal["approved", "rejected"]
    message: str
    updated_record: Optional[dict[str, Any]] = None
from dotenv import load_dotenv
load_dotenv()
import json
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException

from app.agents.action import handle_action_request, handle_escalation_request
from app.agents.knowledge import answer_knowledge_query
from app.agents.triage import classify_intent
from app.db import (
    get_connection,
    get_pending_approval,
    init_db,
    log_message,
    set_approval_status,
    update_customer_plan,
)
from app.schemas import (
    ApprovalDecisionRequest,
    ApprovalDecisionResponse,
    ChatRequest,
    ChatResponse,
    PendingApprovalInfo,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Multi-Agent Customer Support API",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/chat", response_model=ChatResponse)
def chat_endpoint(req: ChatRequest) -> ChatResponse:
    log_message(req.session_id, "user", req.message)

    triage = classify_intent(req.message)
    pending_info: PendingApprovalInfo | None = None

    if triage.intent == "knowledge":
        agent_used = "knowledge_agent"
        reply = answer_knowledge_query(req.message)
    elif triage.intent == "action":
        agent_used = "action_agent"
        reply, pending_info = handle_action_request(
            session_id=req.session_id,
            customer_email=req.customer_email,
            message=req.message,
        )
    else:
        agent_used = "escalation_agent"
        reply = handle_escalation_request(
            customer_email=req.customer_email,
            message=req.message,
        )

    log_message(req.session_id, "assistant", reply)

    return ChatResponse(
        session_id=req.session_id,
        intent=triage.intent,
        agent_used=agent_used,
        reply=reply,
        requires_approval=pending_info is not None,
        pending_approval=pending_info,
    )


@app.post("/approve", response_model=ApprovalDecisionResponse)
def approve_endpoint(req: ApprovalDecisionRequest) -> ApprovalDecisionResponse:
    record = get_pending_approval(req.approval_id)
    if not record:
        raise HTTPException(status_code=404, detail="Pending approval not found.")

    if record["status"] != "pending":
        raise HTTPException(
            status_code=400,
            detail=f"Approval #{req.approval_id} is already '{record['status']}'.",
        )

    if not req.approved:
        set_approval_status(req.approval_id, "rejected")
        return ApprovalDecisionResponse(
            approval_id=req.approval_id,
            status="rejected",
            message="Action was rejected and no changes were applied.",
        )

    payload = json.loads(record["payload_json"])
    updated_record = None

    if record["action_name"] == "update_customer_plan":
        updated_record = update_customer_plan(
            customer_email=payload["customer_email"],
            new_plan=payload["new_plan"],
        )
        if not updated_record:
            raise HTTPException(status_code=404, detail="Customer not found.")

    set_approval_status(req.approval_id, "approved")
    return ApprovalDecisionResponse(
        approval_id=req.approval_id,
        status="approved",
        message=f"Action '{record['action_name']}' approved and executed.",
        updated_record=updated_record,
    )


@app.get("/tickets")
def list_tickets() -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM tickets ORDER BY id DESC").fetchall()
        return [dict(r) for r in rows]


@app.get("/customers/{email}")
def get_customer(email: str) -> dict:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM customers WHERE email = ?", (email,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Customer not found.")
        return dict(row)
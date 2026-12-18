# Multi-Agent Customer Support API

A modular **FastAPI** backend demonstrating a multi-agent customer support workflow powered by **Google GenAI (Gemini)**, **SQLite** persistence, and a **Human-in-the-Loop (HITL)** approval system for sensitive account actions.

## Architecture Overview

Incoming messages hit `POST /chat` and are routed by the **Triage Agent** to the appropriate specialized handler:

- **Triage Agent (`app/agents/triage.py`)**: Classifies customer intent into `knowledge`, `action`, or `escalation`.
- **Knowledge Agent (`app/agents/knowledge.py`)**: Answers policy and FAQ questions grounded in the SQLite `policies` table.
- **Action Agent (`app/agents/action.py`)**: Handles account changes (such as plan upgrades) by creating a pending approval record instead of executing immediately, and escalates urgent complaints into high-priority support tickets.

### Human-in-the-Loop (HITL) Flow
Sensitive actions (e.g., upgrading a customer plan) are **not** applied directly. Instead:
1. The API stores a record in `pending_approvals` with status `pending` and returns an `approval_id`.
2. A human operator calls `POST /approve` with `{"approval_id": <id>, "approved": true | false}`.
3. Only upon approval is the customer record updated in SQLite. Duplicate or non-existent approval IDs are rejected with `400` / `404`.

## Project Structure

```text
multi-agent-project/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI app & API routes
│   ├── db.py                # SQLite schema, seeding & CRUD helpers
│   ├── schemas.py           # Pydantic request/response models
│   └── agents/
│       ├── __init__.py
│       ├── triage.py        # Intent classification
│       ├── knowledge.py     # Policy Q&A agent
│       └── action.py        # Plan changes (HITL) & ticket escalation
├── tests/
│   ├── __init__.py
│   └── test_api.py          # Pytest integration suite
├── .env                     # Local secrets (gitignored)
├── .gitignore
├── requirements.txt
└── README.md

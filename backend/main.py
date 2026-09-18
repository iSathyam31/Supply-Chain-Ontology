"""FastAPI entry point for the Supply Chain Ontology backend."""

import logging
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)

from backend.chat_store import ChatStoreUnavailable
from backend.config import Settings
from backend.schemas import ChatRequest, ChatResponse, DashboardKpiResponse, HealthResponse, SessionHistoryResponse
from backend.service import ChatService

settings = Settings.from_env()
service = ChatService(settings)

app = FastAPI(title="Supply Chain Ontology API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)


@app.get("/api/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(
        status="ok",
        cortex_configured=bool(settings.cortex_analyst_url and settings.cortex_token),
        snowflake_configured=bool(settings.snowflake_account and settings.snowflake_user),
    )


@app.post("/api/chat", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    return service.chat(request)


@app.get("/api/dashboard/kpi", response_model=DashboardKpiResponse)
def get_dashboard_kpis() -> DashboardKpiResponse:
    try:
        return service.get_dashboard_kpis()
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Failed to load KPIs") from exc


@app.get("/api/sessions/{session_id}/history", response_model=SessionHistoryResponse)
def get_history(session_id: str) -> SessionHistoryResponse:
    try:
        messages = service.chat_store.get_history(session_id)
    except ChatStoreUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Chat history is temporarily unavailable.") from exc
    return SessionHistoryResponse(session_id=session_id, messages=messages)


@app.delete("/api/sessions/{session_id}")
def delete_session(session_id: str) -> dict[str, str]:
    try:
        service.chat_store.delete_session(session_id)
    except ChatStoreUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Chat history is temporarily unavailable.") from exc
    return {"status": "deleted"}
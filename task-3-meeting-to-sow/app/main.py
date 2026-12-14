from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.agents import run_sow_pipeline
from app.config import settings
from app.sample_transcripts import SAMPLE_TRANSCRIPTS
from app.storage import ProjectStore

STATIC_DIR = Path(__file__).resolve().parent / "static"
store = ProjectStore()

app = FastAPI(
    title="Task 3 — Meeting to Scope of Work API",
    description="Multi-agent pipeline turning client transcripts into SOWs, hour estimates, change orders, and proposals.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class GenerateSOWRequest(BaseModel):
    client_name: str = Field(..., min_length=2)
    project_title: str = Field(..., min_length=2)
    transcript: str = Field(..., min_length=20)
    parent_project_id: str | None = None
    provider: str = "auto"


class ApprovalRequest(BaseModel):
    approved: bool = True
    reviewer_name: str = "Senior Consultant"


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
async def health() -> dict[str, Any]:
    projects = store.list_projects()
    return {
        "status": "ok",
        "service": "meeting-to-sow",
        "projects_count": len(projects),
        "pending_approval": sum(1 for p in projects if p.status == "pending_approval"),
        "llm_mode": "claude" if settings.anthropic_api_key else ("gemini" if settings.gemini_api_key else "mock-sow"),
    }


@app.get("/api/samples")
async def api_samples() -> dict[str, Any]:
    return {"samples": SAMPLE_TRANSCRIPTS}


@app.get("/api/projects")
async def api_projects() -> dict[str, Any]:
    return {"projects": [p.model_dump() for p in store.list_projects()]}


@app.post("/api/generate")
async def api_generate(req: GenerateSOWRequest) -> dict[str, Any]:
    parent = store.get_project(req.parent_project_id) if req.parent_project_id else None
    if req.parent_project_id and parent is None:
        raise HTTPException(status_code=404, detail="Parent project not found")
    project = await run_sow_pipeline(
        client_name=req.client_name,
        project_title=req.project_title,
        transcript=req.transcript,
        parent_project=parent,
        provider=req.provider,
    )
    store.save_project(project)
    return project.model_dump()


@app.post("/api/projects/{project_id}/approve")
async def api_approve(project_id: str, req: ApprovalRequest) -> dict[str, Any]:
    project = store.get_project(project_id)
    if not project:
        raise HTTPException(status_code=404, detail="Project not found")
    project.status = "approved" if req.approved else "rejected"
    project.approved_by = req.reviewer_name
    project.approved_at = datetime.now(timezone.utc).isoformat()
    store.save_project(project)
    return project.model_dump()

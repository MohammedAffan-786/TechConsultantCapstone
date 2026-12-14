from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from app.config import settings
from app.crawler import index_article, remove_article_by_url, run_daily_sync, run_polite_crawl
from app.db import db_session, get_soul_config, init_db, upsert_soul_config
from app.rag import answer_question, resolve_expert_task, search_knowledge

STATIC_DIR = Path(__file__).resolve().parent / "static"


async def _daily_sync_loop() -> None:
    while True:
        await asyncio.sleep(86400)
        try:
            await run_daily_sync(max_updates=50, analyze_images=True)
        except Exception:
            pass


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    task = asyncio.create_task(_daily_sync_loop())
    yield
    task.cancel()


app = FastAPI(
    title="Task 1 — Knowledge Brain API",
    description="Self-evolving help center memory, multimodal screenshot indexer, and grounded Q&A API.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class AskRequest(BaseModel):
    question: str = Field(..., min_length=2)
    top_k: int = Field(default=5, ge=1, le=15)
    provider: str = Field(default="auto")


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)


class CrawlRequest(BaseModel):
    max_articles: int = Field(default=20, ge=1, le=2000)
    resume: bool = True
    analyze_images: bool = True


class DocumentCreateRequest(BaseModel):
    title: str = Field(..., min_length=2)
    category: str = Field(default="Custom Docs")
    folder: str = Field(default="Internal")
    content_text: str = Field(..., min_length=5)
    url: str | None = None


class ExpertAnswerRequest(BaseModel):
    expert_answer: str = Field(..., min_length=3)
    expert_name: str = Field(default="Senior Consultant")


class SoulUpdateRequest(BaseModel):
    company_name: str | None = None
    persona: str | None = None
    escalation_threshold: str | None = None


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
async def health() -> dict[str, Any]:
    with db_session() as conn:
        active = conn.execute("SELECT COUNT(*) FROM articles WHERE status='active'").fetchone()[0]
        removed = conn.execute("SELECT COUNT(*) FROM articles WHERE status='removed'").fetchone()[0]
        images = conn.execute("SELECT COUNT(*) FROM article_images").fetchone()[0]
        open_tasks = conn.execute("SELECT COUNT(*) FROM expert_tasks WHERE status='open'").fetchone()[0]
    return {
        "status": "ok",
        "service": "knowledge-brain",
        "active_articles": active,
        "removed_articles": removed,
        "images_indexed": images,
        "open_expert_tasks": open_tasks,
        "llm_mode": "claude" if settings.anthropic_api_key else ("gemini" if settings.gemini_api_key else "mock-extractive"),
    }


@app.post("/api/ask")
async def api_ask(req: AskRequest) -> dict[str, Any]:
    return await answer_question(req.question, top_k=req.top_k, provider=req.provider)


@app.post("/api/search")
async def api_search(req: SearchRequest) -> dict[str, Any]:
    results = search_knowledge(req.query, top_k=req.top_k)
    return {"query": req.query, "count": len(results), "results": results}


@app.post("/api/crawl")
async def api_crawl(req: CrawlRequest) -> dict[str, Any]:
    return await run_polite_crawl(
        max_articles=req.max_articles,
        resume=req.resume,
        analyze_images=req.analyze_images,
    )


@app.post("/api/sync")
async def api_sync() -> dict[str, Any]:
    return await run_daily_sync(max_updates=30, analyze_images=True)


@app.get("/api/crawl/status")
async def api_crawl_status() -> dict[str, Any]:
    with db_session() as conn:
        counts = {
            r["status"]: r["cnt"]
            for r in conn.execute("SELECT status, COUNT(*) as cnt FROM crawl_state GROUP BY status").fetchall()
        }
        syncs = [
            dict(r)
            for r in conn.execute("SELECT * FROM sync_history ORDER BY id DESC LIMIT 10").fetchall()
        ]
    return {"crawl_state": counts, "recent_syncs": syncs}


@app.get("/api/articles")
async def api_articles(limit: int = 50, status: str = "active") -> dict[str, Any]:
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT id, url, title, category, folder, source_type, status, lastmod, updated_at
            FROM articles WHERE status = ?
            ORDER BY id DESC LIMIT ?
            """,
            (status, limit),
        ).fetchall()
    return {"articles": [dict(r) for r in rows]}


@app.post("/api/documents")
async def api_add_document(req: DocumentCreateRequest) -> dict[str, Any]:
    slug = req.title.lower().replace(" ", "-")[:40]
    url = req.url or f"internal://custom-doc/{slug}"
    article_id = index_article(
        url=url,
        title=req.title,
        category=req.category,
        folder=req.folder,
        content_text=req.content_text,
        source_type="custom_doc",
    )
    return {"article_id": article_id, "url": url, "status": "indexed"}


@app.delete("/api/articles")
async def api_remove_article(url: str) -> dict[str, Any]:
    ok = remove_article_by_url(url)
    if not ok:
        raise HTTPException(status_code=404, detail="Article not found")
    return {"url": url, "status": "removed"}


@app.get("/api/expert-tasks")
async def api_list_expert_tasks() -> dict[str, Any]:
    with db_session() as conn:
        rows = conn.execute("SELECT * FROM expert_tasks ORDER BY id DESC LIMIT 50").fetchall()
    return {"tasks": [dict(r) for r in rows]}


@app.post("/api/expert-tasks/{task_id}/answer")
async def api_answer_expert_task(task_id: int, req: ExpertAnswerRequest) -> dict[str, Any]:
    try:
        return resolve_expert_task(task_id, req.expert_answer, req.expert_name)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.get("/api/soul")
async def api_get_soul() -> dict[str, str]:
    with db_session() as conn:
        return get_soul_config(conn)


@app.put("/api/soul")
async def api_update_soul(req: SoulUpdateRequest) -> dict[str, str]:
    with db_session() as conn:
        if req.company_name is not None:
            upsert_soul_config(conn, "company_name", req.company_name)
        if req.persona is not None:
            upsert_soul_config(conn, "persona", req.persona)
        if req.escalation_threshold is not None:
            upsert_soul_config(conn, "escalation_threshold", req.escalation_threshold)
        return get_soul_config(conn)

from __future__ import annotations

import json
import math
import re
import time
from typing import Any

from app.crawler import index_article, tokenize
from app.db import db_session, get_soul_config, log_qa, utc_now
from app.llm import generate_completion, parse_json_object


def _cosine_sim(q_tokens: list[str], doc_freqs: dict[str, int]) -> float:
    if not q_tokens or not doc_freqs:
        return 0.0
    q_counts: dict[str, int] = {}
    for t in q_tokens:
        q_counts[t] = q_counts.get(t, 0) + 1
    dot = sum(q_counts[t] * doc_freqs.get(t, 0) for t in q_counts)
    if dot == 0:
        return 0.0
    q_norm = math.sqrt(sum(v * v for v in q_counts.values()))
    d_norm = math.sqrt(sum(v * v for v in doc_freqs.values()))
    return dot / (q_norm * d_norm) if q_norm and d_norm else 0.0


def search_knowledge(query: str, top_k: int = 5) -> list[dict[str, Any]]:
    """Hybrid search combining SQLite FTS5 BM25 and token cosine similarity on active articles."""
    q_tokens = tokenize(query)
    if not q_tokens:
        return []

    fts_query = " OR ".join(f'"{t}"' for t in q_tokens[:10])
    candidates: dict[int, dict[str, Any]] = {}

    with db_session() as conn:
        # 1. FTS5 BM25 pass
        try:
            fts_rows = conn.execute(
                """
                SELECT c.id, c.article_id, c.heading, c.text, c.token_freq_json,
                       a.url, a.title, a.category, a.folder, a.source_type,
                       bm25(chunks_fts) AS rank
                FROM chunks_fts
                JOIN chunks c ON c.id = chunks_fts.rowid
                JOIN articles a ON a.id = c.article_id
                WHERE chunks_fts MATCH ? AND a.status = 'active'
                ORDER BY rank
                LIMIT ?
                """,
                (fts_query, top_k * 4),
            ).fetchall()
            for r in fts_rows:
                bm25_score = max(0.0, 1.0 / (1.0 + abs(float(r["rank"]))))
                candidates[int(r["id"])] = {
                    "chunk_id": int(r["id"]),
                    "article_id": int(r["article_id"]),
                    "url": r["url"],
                    "title": r["title"],
                    "category": r["category"],
                    "folder": r["folder"],
                    "source_type": r["source_type"],
                    "heading": r["heading"],
                    "text": r["text"],
                    "token_freq": json.loads(r["token_freq_json"] or "{}"),
                    "bm25": bm25_score,
                }
        except Exception:
            pass

        # 2. Fallback / supplement scan if FTS returned few candidates
        if len(candidates) < top_k:
            rows = conn.execute(
                """
                SELECT c.id, c.article_id, c.heading, c.text, c.token_freq_json,
                       a.url, a.title, a.category, a.folder, a.source_type
                FROM chunks c
                JOIN articles a ON a.id = c.article_id
                WHERE a.status = 'active'
                LIMIT 400
                """
            ).fetchall()
            for r in rows:
                cid = int(r["id"])
                if cid not in candidates:
                    candidates[cid] = {
                        "chunk_id": cid,
                        "article_id": int(r["article_id"]),
                        "url": r["url"],
                        "title": r["title"],
                        "category": r["category"],
                        "folder": r["folder"],
                        "source_type": r["source_type"],
                        "heading": r["heading"],
                        "text": r["text"],
                        "token_freq": json.loads(r["token_freq_json"] or "{}"),
                        "bm25": 0.0,
                    }

    scored: list[dict[str, Any]] = []
    for item in candidates.values():
        cos = _cosine_sim(q_tokens, item["token_freq"])
        title_lower = item["title"].lower()
        title_hits = sum(1 for t in q_tokens if t in title_lower) / max(1, len(q_tokens))
        expert_boost = 0.08 if item["source_type"] == "expert_qa" else 0.0
        score = round(0.45 * cos + 0.35 * item["bm25"] + 0.20 * title_hits + expert_boost, 4)
        if score > 0.05:
            scored.append(
                {
                    "chunk_id": item["chunk_id"],
                    "article_id": item["article_id"],
                    "url": item["url"],
                    "title": item["title"],
                    "category": item["category"],
                    "folder": item["folder"],
                    "source_type": item["source_type"],
                    "heading": item["heading"],
                    "text": item["text"],
                    "score": score,
                }
            )

    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:top_k]


def create_expert_task(question: str, context: str = "") -> int:
    with db_session() as conn:
        cur = conn.execute(
            """
            INSERT INTO expert_tasks (question, context, status, created_at)
            VALUES (?, ?, 'open', ?)
            """,
            (question, context, utc_now()),
        )
        return int(cur.lastrowid)


def resolve_expert_task(task_id: int, expert_answer: str, expert_name: str = "Senior Consultant") -> dict[str, Any]:
    with db_session() as conn:
        row = conn.execute("SELECT * FROM expert_tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            raise ValueError(f"Expert task {task_id} not found")
        question = row["question"]
        now = utc_now()
        conn.execute(
            """
            UPDATE expert_tasks
            SET status = 'answered', expert_answer = ?, expert_name = ?, answered_at = ?
            WHERE id = ?
            """,
            (expert_answer, expert_name, now, task_id),
        )

    # Flow expert's answer back into the Knowledge Brain memory
    slug = re.sub(r"[^a-z0-9]+", "-", question.lower()).strip("-")[:50]
    article_id = index_article(
        url=f"internal://expert-qa/{task_id}-{slug}",
        title=f"Expert Q&A: {question[:90]}",
        category="Expert Knowledge",
        folder="Verified Answers",
        content_text=f"Question: {question}\n\nVerified Expert Answer ({expert_name}):\n{expert_answer}",
        lastmod=utc_now(),
        source_type="expert_qa",
    )
    return {"task_id": task_id, "article_id": article_id, "status": "answered"}


async def answer_question(
    question: str,
    top_k: int = 5,
    provider: str = "auto",
) -> dict[str, Any]:
    t0 = time.perf_counter()
    hits = search_knowledge(question, top_k=top_k)

    with db_session() as conn:
        soul = get_soul_config(conn)
    threshold = float(soul.get("escalation_threshold", "0.42"))

    top_score = hits[0]["score"] if hits else 0.0
    if not hits or top_score < 0.16:
        task_id = create_expert_task(question, context="No matching knowledge base articles found.")
        latency = int((time.perf_counter() - t0) * 1000)
        ans = (
            "I don't have a verified answer for this in the knowledge base yet. "
            f"I've created Expert Task #{task_id} for a human specialist. "
            "Once answered, it will automatically be added to my memory."
        )
        with db_session() as conn:
            log_qa(conn, question, ans, 0.0, False, [], "none", 0.0, latency)
        return {
            "answer": ans,
            "grounded": False,
            "confidence": 0.0,
            "citations": [],
            "needs_expert": True,
            "expert_task_id": task_id,
            "model_used": "none",
            "cost_usd": 0.0,
            "latency_ms": latency,
        }

    context_blocks = "\n\n---\n\n".join(
        f"[{i+1}] Title: {h['title']}\nCategory: {h['category']} > {h['folder']}\nURL: {h['url']}\nContent:\n{h['text']}"
        for i, h in enumerate(hits)
    )

    system_prompt = (
        f"{soul.get('persona', '')}\n\n"
        "Return ONLY valid JSON matching this schema:\n"
        '{"answer": string, "grounded": boolean, "confidence": number (0.0 to 1.0), '
        '"used_indices": [int], "needs_expert": boolean}\n'
        "Rules: Answer ONLY from the provided context. If the context does not clearly answer "
        "the question, set grounded=false, needs_expert=true, confidence<=0.35, and say honestly "
        "what is missing."
    )
    user_prompt = f"Question: {question}\n\nRetrieved Knowledge:\n{context_blocks}"

    llm_resp = await generate_completion(
        prompt=user_prompt,
        system=system_prompt,
        provider=provider,
        fast=False,
        max_tokens=900,
    )

    citations_all = [
        {
            "title": h["title"],
            "url": h["url"],
            "category": h["category"],
            "folder": h["folder"],
            "score": h["score"],
        }
        for h in hits
    ]

    if llm_resp is not None:
        parsed = parse_json_object(llm_resp.text)
        if parsed:
            ans = str(parsed.get("answer", llm_resp.text)).strip()
            grounded = bool(parsed.get("grounded", True))
            confidence = float(parsed.get("confidence", min(0.95, top_score + 0.35)))
            needs_expert = bool(parsed.get("needs_expert", not grounded or confidence < threshold))
            used = parsed.get("used_indices", [])
            if isinstance(used, list) and used:
                citations = [
                    citations_all[idx - 1]
                    for idx in used
                    if isinstance(idx, int) and 1 <= idx <= len(citations_all)
                ] or citations_all[:2]
            else:
                citations = citations_all[:2] if grounded else []
        else:
            ans = llm_resp.text.strip()
            grounded = True
            confidence = round(min(0.9, top_score + 0.35), 2)
            needs_expert = confidence < threshold
            citations = citations_all[:2]
        model_used = llm_resp.model
        cost_usd = llm_resp.cost_usd
    else:
        # Deterministic extractive fallback when no API key is configured
        best = hits[0]
        snippet = best["text"][:500].strip()
        confidence = round(min(0.92, max(0.25, top_score * 1.4)), 2)
        grounded = confidence >= threshold
        needs_expert = not grounded
        if grounded:
            ans = (
                f"Based on **{best['title']}** ({best['category']} > {best['folder']}):\n\n"
                f"{snippet}"
            )
            citations = citations_all[:3]
        else:
            ans = (
                "I found partially related articles, but nothing specific enough to give a "
                "verified answer. Escalating to a human expert."
            )
            citations = []
        model_used = "mock-extractive"
        cost_usd = 0.0

    expert_task_id: int | None = None
    if needs_expert:
        expert_task_id = create_expert_task(
            question,
            context=f"Top retrieval score={top_score}; model={model_used}",
        )
        if "Expert Task" not in ans:
            ans = f"{ans}\n\n(Created Expert Task #{expert_task_id} for human verification.)"

    latency = int((time.perf_counter() - t0) * 1000)
    with db_session() as conn:
        log_qa(conn, question, ans, confidence, grounded, citations, model_used, cost_usd, latency)

    return {
        "answer": ans,
        "grounded": grounded,
        "confidence": round(confidence, 3),
        "citations": citations,
        "needs_expert": needs_expert,
        "expert_task_id": expert_task_id,
        "model_used": model_used,
        "cost_usd": cost_usd,
        "latency_ms": latency,
    }

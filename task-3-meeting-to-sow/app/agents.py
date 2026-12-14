from __future__ import annotations

import json
import re
import time
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

import httpx

from app.config import settings
from app.knowledge_client import check_product_setting
from app.models import ChangeOrderDiff, RequirementItem, ScopeOfWork, SOWProject

MODEL_PRICING: dict[str, tuple[float, float]] = {
    "claude-sonnet-4-20250514": (3.0, 15.0),
    "claude-3-5-haiku-20241022": (0.8, 4.0),
    "gemini-2.5-flash": (0.15, 0.6),
    "mock-sow": (0.0, 0.0),
}


def _estimate_cost(model: str, in_tok: int, out_tok: int) -> float:
    in_p, out_p = MODEL_PRICING.get(model, (1.0, 5.0))
    return round((in_tok * in_p + out_tok * out_p) / 1_000_000, 6)


def _chunk_long_transcript(transcript: str, max_chars: int = 5500, overlap: int = 400) -> list[str]:
    """Handle arbitrarily long transcripts via overlapping chunks for map-reduce extraction."""
    text = transcript.strip()
    if len(text) <= max_chars:
        return [text]
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(len(text), start + max_chars)
        chunks.append(text[start:end])
        if end == len(text):
            break
        start = max(0, end - overlap)
    return chunks


async def _call_llm(
    prompt: str,
    system: str,
    provider: str = "auto",
    fast: bool = False,
) -> tuple[str, str, float] | None:
    if provider == "mock":
        return None
    if provider in ("auto", "claude") and settings.anthropic_api_key:
        model = settings.claude_fast_model if fast else settings.claude_primary_model
        try:
            async with httpx.AsyncClient(timeout=45.0) as client:
                resp = await client.post(
                    "https://api.anthropic.com/v1/messages",
                    headers={
                        "x-api-key": settings.anthropic_api_key,
                        "anthropic-version": "2023-06-01",
                        "content-type": "application/json",
                    },
                    json={
                        "model": model,
                        "max_tokens": 1400,
                        "temperature": 0.15,
                        "system": system,
                        "messages": [{"role": "user", "content": prompt}],
                    },
                )
                resp.raise_for_status()
                data = resp.json()
            text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
            usage = data.get("usage", {})
            cost = _estimate_cost(model, int(usage.get("input_tokens", 0)), int(usage.get("output_tokens", 0)))
            return text, model, cost
        except Exception:
            if provider == "claude":
                raise

    if provider in ("auto", "gemini") and settings.gemini_api_key:
        model = settings.gemini_compare_model
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent?key={settings.gemini_api_key}"
        )
        try:
            async with httpx.AsyncClient(timeout=45.0) as client:
                resp = await client.post(
                    url,
                    json={
                        "systemInstruction": {"parts": [{"text": system}]},
                        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
                        "generationConfig": {"temperature": 0.15, "maxOutputTokens": 1400},
                    },
                )
                resp.raise_for_status()
                data = resp.json()
            parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
            text = "".join(p.get("text", "") for p in parts)
            meta = data.get("usageMetadata", {})
            cost = _estimate_cost(model, int(meta.get("promptTokenCount", 0)), int(meta.get("candidatesTokenCount", 0)))
            return text, model, cost
        except Exception:
            if provider == "gemini":
                raise

    if provider in ("auto", "ollama"):
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                resp = await client.post(
                    f"{settings.ollama_base_url}/api/chat",
                    json={
                        "model": settings.ollama_model,
                        "stream": False,
                        "messages": [
                            {"role": "system", "content": system},
                            {"role": "user", "content": prompt},
                        ],
                        "options": {"temperature": 0.15, "num_predict": 1400},
                    },
                )
                resp.raise_for_status()
                data = resp.json()
            text = str(data.get("message", {}).get("content", "")).strip()
            return text, f"ollama/{settings.ollama_model}", 0.0
        except Exception:
            if provider == "ollama":
                raise

    return None


def _parse_json(raw: str) -> dict[str, Any] | None:
    cleaned = raw.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        obj = json.loads(cleaned)
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", cleaned, re.S)
        if m:
            try:
                obj = json.loads(m.group(0))
                return obj if isinstance(obj, dict) else None
            except json.JSONDecodeError:
                return None
    return None


def _heuristic_extract(transcript: str) -> dict[str, Any]:
    """Deterministic fallback extractor when running without live API keys."""
    lines = [ln.strip() for ln in transcript.splitlines() if ln.strip()]
    reqs: list[dict[str, str]] = []
    questions: list[str] = []

    patterns = [
        ("Stripe Recurring Billing", r"stripe|payment|billing|subscription|checkout", "Configure recurring member payments and gateway keys."),
        ("Bulk CSV Listing Import", r"csv|import|spreadsheet|upload.*list", "Import existing member listings and categories from CSV."),
        ("Footer Social Media Links", r"social media|instagram|linkedin|facebook|footer", "Configure social media profile URLs in General Settings."),
        ("Mass Email Campaign Setup", r"mass email|newsletter|campaign|email all", "Set up member newsletter/mass email delivery."),
        ("HubSpot CRM Two-Way Sync", r"hubspot|crm|salesforce|webhook sync", "Build automated API/webhook sync with external CRM."),
        ("Bilingual EN/ES Toggle", r"bilingual|spanish|multi-?language|translation", "Configure multi-language switching and translated labels."),
        ("Custom Mobile App (iOS/Android)", r"mobile app|ios app|android app|app store", "Native mobile application outside standard web directory scope."),
        ("Custom Map & Search Filters", r"map|zip code|search.*faster|filter|rfq|verified badge", "Enhance search filtering, geolocation, or custom directory workflow."),
    ]
    lower = transcript.lower()
    for title, rx, desc in patterns:
        if re.search(rx, lower):
            reqs.append({"title": title, "description": desc})

    if not reqs:
        reqs.append(
            {
                "title": "Directory Configuration & UX Improvements",
                "description": " ".join(lines[:3])[:220],
            }
        )

    if "search" in lower:
        questions.append("Which specific search filters (category, city, radius, or custom fields) matter most to your users?")
    if "import" in lower or "csv" in lower or "crm" in lower:
        questions.append("How many records are we migrating, and do you have a clean CSV/API export with image URLs?")
    if "stripe" in lower or "payment" in lower:
        questions.append("What membership tiers, trial periods, and refund policies should be configured in Stripe?")
    questions.append("What is your target launch date and who has final sign-off on staging?")

    summary = " ".join(lines[:3])[:320]
    return {"summary": summary, "requirements": reqs, "clarifying_questions": questions}


# --- AGENT 1: Transcript Analyzer & Senior Questioner ---
async def agent_analyze_transcript(
    transcript: str,
    provider: str = "auto",
) -> tuple[dict[str, Any], str, float]:
    chunks = _chunk_long_transcript(transcript)
    total_cost = 0.0
    model_used = "mock-sow"

    if provider == "mock" or (not settings.anthropic_api_key and not settings.gemini_api_key):
        return _heuristic_extract(transcript), model_used, total_cost

    partial_notes: list[str] = []
    for idx, chunk in enumerate(chunks):
        res = await _call_llm(
            prompt=(
                f"Transcript segment {idx+1}/{len(chunks)}:\n{chunk}\n\n"
                "Extract every client requirement, constraint, and ambiguity as JSON: "
                '{"summary": str, "requirements": [{"title": str, "description": str}], '
                '"clarifying_questions": [str]}'
            ),
            system=(
                "You are a Senior AI Tech Consultant. Turn loose client talk into concrete "
                "technical requirements and ask the sharp clarifying questions a senior consultant asks."
            ),
            provider=provider,
            fast=(len(chunks) > 1),
        )
        if res:
            text, model_used, c = res
            total_cost += c
            partial_notes.append(text)

    if len(partial_notes) == 1:
        parsed = _parse_json(partial_notes[0])
        if parsed and "requirements" in parsed:
            return parsed, model_used, total_cost

    # Reduce step for multi-chunk transcripts
    merge_res = await _call_llm(
        prompt=(
            "Merge and deduplicate these segment extractions into one JSON object "
            '{"summary": str, "requirements": [{"title": str, "description": str}], '
            '"clarifying_questions": [str]}:\n\n' + "\n---\n".join(partial_notes)
        ),
        system="You are a Senior Solutions Architect. Return ONLY valid JSON.",
        provider=provider,
        fast=False,
    )
    if merge_res:
        text, model_used, c = merge_res
        total_cost += c
        parsed = _parse_json(text)
        if parsed and "requirements" in parsed:
            return parsed, model_used, total_cost

    return _heuristic_extract(transcript), model_used, total_cost


# --- AGENT 2 & 3: Product Setting Checker (Task 1 API) + Estimator ---
async def agent_check_and_estimate(
    raw_reqs: list[dict[str, str]],
    is_followup: bool = False,
) -> tuple[list[RequirementItem], float, float, float]:
    items: list[RequirementItem] = []
    total_hours = 0.0
    savings_usd = 0.0

    for idx, req in enumerate(raw_reqs, start=1):
        title = req.get("title", f"Requirement {idx}")
        desc = req.get("description", "")
        kb = await check_product_setting(f"{title}: {desc}")

        is_out_of_scope = bool(
            re.search(r"mobile app|ios app|android app|native app", f"{title} {desc}".lower())
        )

        if is_out_of_scope:
            delivery = "out_of_scope"
            hours = 40.0
            role = "Mobile Architect (Extra Quote)"
        elif kb["is_built_in"]:
            delivery = "built_in_setting"
            hours = 1.0
            role = "Product Specialist"
            # Built-in setting avoids ~6 hrs of custom dev
            savings_usd += 6.0 * settings.hourly_rate_usd
        else:
            delivery = "custom_code"
            hours = 6.0 if not re.search(r"crm|hubspot|salesforce|migration|rfq", f"{title} {desc}".lower()) else 12.0
            role = "Full-Stack Developer"

        if delivery != "out_of_scope":
            total_hours += hours

        items.append(
            RequirementItem(
                id=f"REQ-{idx:02d}",
                title=title,
                description=desc,
                is_built_in_setting=kb["is_built_in"],
                knowledge_brain_note=kb["note"][:280],
                knowledge_brain_url=kb["url"],
                delivery_type=delivery,
                estimated_hours=hours,
                role=role,
            )
        )

    total_cost = round(total_hours * settings.hourly_rate_usd, 2)
    return items, round(total_hours, 1), total_cost, round(savings_usd, 2)


# --- AGENT 3B: Follow-Up Diff & Change-Order Agent ---
def compute_change_order_diff(
    parent: SOWProject,
    new_items: list[RequirementItem],
) -> ChangeOrderDiff:
    prev_titles = {r.title.lower(): r for r in parent.requirements}
    changed: list[str] = []
    new_in_scope: list[str] = []
    out_of_scope_extra: list[dict[str, str | float]] = []
    extra_hours = 0.0

    for item in new_items:
        key = item.title.lower()
        if item.delivery_type == "out_of_scope":
            cost = round(item.estimated_hours * settings.hourly_rate_usd, 2)
            out_of_scope_extra.append(
                {
                    "title": item.title,
                    "reason": "Falls outside original web directory scope; requires separate change order.",
                    "extra_hours": item.estimated_hours,
                    "extra_cost_usd": cost,
                }
            )
            extra_hours += item.estimated_hours
        elif key not in prev_titles:
            new_in_scope.append(f"{item.title} ({item.estimated_hours}h - {item.delivery_type})")
            extra_hours += item.estimated_hours
        else:
            prev = prev_titles[key]
            if prev.description != item.description or prev.estimated_hours != item.estimated_hours:
                changed.append(f"{item.title}: {prev.estimated_hours}h -> {item.estimated_hours}h")

    # Also detect items replaced/removed from parent
    new_titles = {r.title.lower() for r in new_items}
    for prev_key, prev_req in prev_titles.items():
        if prev_key not in new_titles:
            changed.append(f"Removed/Replaced from v1: {prev_req.title}")

    return ChangeOrderDiff(
        changed_items=changed,
        new_in_scope_items=new_in_scope,
        out_of_scope_extra_quote=out_of_scope_extra,
        extra_hours=round(extra_hours, 1),
        extra_cost_usd=round(extra_hours * settings.hourly_rate_usd, 2),
    )


# --- AGENT 4: Client-Ready Proposal Writer ---
def build_proposal_markdown(
    client_name: str,
    project_title: str,
    scope: ScopeOfWork,
    items: list[RequirementItem],
    questions: list[str],
    total_hours: float,
    total_cost_usd: float,
    savings_usd: float,
    diff: ChangeOrderDiff | None = None,
) -> str:
    task_rows = "\n".join(
        f"| {r.id} | {r.title} | {r.delivery_type} | {r.role} | {r.estimated_hours}h |"
        for r in items
    )
    q_list = "\n".join(f"- {q}" for q in questions)
    in_list = "\n".join(f"- {x}" for x in scope.in_scope)
    out_list = "\n".join(f"- {x}" for x in scope.out_of_scope) or "- None"

    diff_section = ""
    if diff:
        ch = "\n".join(f"- {c}" for c in diff.changed_items) or "- None"
        nw = "\n".join(f"- {n}" for n in diff.new_in_scope_items) or "- None"
        ex = "\n".join(
            f"- **{e['title']}** (+{e['extra_hours']}h / ${e['extra_cost_usd']}): {e['reason']}"
            for e in diff.out_of_scope_extra_quote
        ) or "- None"
        diff_section = (
            f"\n## Change Order Diff (vs. Previous Scope)\n"
            f"**What Changed:**\n{ch}\n\n"
            f"**New In-Scope Items:**\n{nw}\n\n"
            f"**Out-of-Scope (Extra Quote Required):**\n{ex}\n"
        )

    return (
        f"# Proposal: {project_title}\n"
        f"**Prepared for:** {client_name}\n\n"
        f"## Executive Summary\n{scope.summary}\n\n"
        f"> **Knowledge Brain Savings:** We identified built-in product settings that save an estimated **${savings_usd:,.0f}** compared to custom development.\n\n"
        f"## Scope of Work\n### In Scope\n{in_list}\n\n### Out of Scope\n{out_list}\n"
        f"{diff_section}\n"
        f"## Task List & Hour Estimates\n"
        f"| ID | Task | Approach | Role | Hours |\n"
        f"|---|---|---|---|---|\n"
        f"{task_rows}\n\n"
        f"**Total In-Scope Estimate:** {total_hours} hours (${total_cost_usd:,.2f} @ ${settings.hourly_rate_usd:,.0f}/hr)\n\n"
        f"## Clarifying Questions Before Kickoff\n{q_list}\n"
    )


async def run_sow_pipeline(
    client_name: str,
    project_title: str,
    transcript: str,
    parent_project: SOWProject | None = None,
    provider: str = "auto",
) -> SOWProject:
    t0 = time.perf_counter()
    analysis, model_used, llm_cost = await agent_analyze_transcript(transcript, provider=provider)
    raw_reqs = analysis.get("requirements", [])
    questions = analysis.get("clarifying_questions", [])
    summary = str(analysis.get("summary", ""))

    items, total_hours, total_cost, savings_usd = await agent_check_and_estimate(
        raw_reqs, is_followup=parent_project is not None
    )

    in_scope = [f"{r.title} ({r.estimated_hours}h - {r.delivery_type})" for r in items if r.delivery_type != "out_of_scope"]
    out_scope = [f"{r.title} (Extra Quote: {r.estimated_hours}h)" for r in items if r.delivery_type == "out_of_scope"]
    scope = ScopeOfWork(
        summary=summary,
        in_scope=in_scope,
        out_of_scope=out_scope,
        assumptions=[
            "Client provides admin credentials and sample data within 48 hours of kickoff.",
            "All built-in settings verified against Brilliant Directories Knowledge Brain.",
        ],
    )

    diff = compute_change_order_diff(parent_project, items) if parent_project else None
    proposal = build_proposal_markdown(
        client_name=client_name,
        project_title=project_title,
        scope=scope,
        items=items,
        questions=questions,
        total_hours=total_hours,
        total_cost_usd=total_cost,
        savings_usd=savings_usd,
        diff=diff,
    )

    return SOWProject(
        id=f"sow-{uuid4().hex[:8]}",
        client_name=client_name,
        project_title=project_title,
        transcript_summary=summary,
        clarifying_questions=questions,
        requirements=items,
        scope_of_work=scope,
        total_hours=total_hours,
        total_cost_usd=total_cost,
        estimated_savings_usd=savings_usd,
        proposal_markdown=proposal,
        status="pending_approval",
        parent_project_id=parent_project.id if parent_project else None,
        change_order_diff=diff,
        model_used=model_used,
        cost_usd=llm_cost,
        latency_ms=int((time.perf_counter() - t0) * 1000),
        created_at=datetime.now(timezone.utc).isoformat(),
    )

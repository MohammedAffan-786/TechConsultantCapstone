from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


class RequirementItem(BaseModel):
    id: str
    title: str
    description: str
    is_built_in_setting: bool = False
    knowledge_brain_note: str = ""
    knowledge_brain_url: str = ""
    delivery_type: Literal["built_in_setting", "custom_code", "out_of_scope"] = "custom_code"
    estimated_hours: float = 4.0
    role: str = "Developer"


class ScopeOfWork(BaseModel):
    summary: str
    in_scope: list[str]
    out_of_scope: list[str]
    assumptions: list[str]


class ChangeOrderDiff(BaseModel):
    changed_items: list[str] = Field(default_factory=list)
    new_in_scope_items: list[str] = Field(default_factory=list)
    out_of_scope_extra_quote: list[dict[str, str | float]] = Field(default_factory=list)
    extra_hours: float = 0.0
    extra_cost_usd: float = 0.0


class SOWProject(BaseModel):
    id: str
    client_name: str
    project_title: str
    transcript_summary: str
    clarifying_questions: list[str]
    requirements: list[RequirementItem]
    scope_of_work: ScopeOfWork
    total_hours: float
    total_cost_usd: float
    estimated_savings_usd: float
    proposal_markdown: str
    status: Literal["pending_approval", "approved", "rejected"] = "pending_approval"
    approved_by: str | None = None
    approved_at: str | None = None
    parent_project_id: str | None = None
    change_order_diff: ChangeOrderDiff | None = None
    model_used: str = "mock-sow"
    cost_usd: float = 0.0
    latency_ms: int = 0
    created_at: str

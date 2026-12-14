from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

TASK3_DIR = Path(__file__).resolve().parents[1]
if str(TASK3_DIR) not in sys.path:
    sys.path.insert(0, str(TASK3_DIR))

from app.config import settings  # noqa: E402
from app.main import app, store  # noqa: E402
from app.sample_transcripts import SAMPLE_TRANSCRIPTS  # noqa: E402


@pytest.fixture(autouse=True)
def temp_store(tmp_path: Path):
    data_file = tmp_path / "projects.json"
    object.__setattr__(settings, "data_path", data_file)
    store.path = data_file
    yield


def test_sample_transcripts_present():
    assert len(SAMPLE_TRANSCRIPTS) >= 3
    ids = {s["id"] for s in SAMPLE_TRANSCRIPTS}
    assert "meeting_2_followup_changes" in ids


def test_generate_sow_followup_diff_and_human_approval():
    client = TestClient(app)
    m1 = SAMPLE_TRANSCRIPTS[0]
    m2 = SAMPLE_TRANSCRIPTS[1]

    # 1. Generate initial SOW
    r1 = client.post(
        "/api/generate",
        json={
            "client_name": m1["client_name"],
            "project_title": m1["project_title"],
            "transcript": m1["transcript"],
            "provider": "mock",
        },
    )
    assert r1.status_code == 200
    p1 = r1.json()
    assert p1["status"] == "pending_approval"
    assert p1["total_hours"] > 0
    assert len(p1["clarifying_questions"]) >= 2

    # 2. Follow-up meeting computes Change Order Diff + Out-of-Scope Extra Quote
    r2 = client.post(
        "/api/generate",
        json={
            "client_name": m2["client_name"],
            "project_title": m2["project_title"],
            "transcript": m2["transcript"],
            "parent_project_id": p1["id"],
            "provider": "mock",
        },
    )
    assert r2.status_code == 200
    p2 = r2.json()
    assert p2["change_order_diff"] is not None
    assert len(p2["change_order_diff"]["out_of_scope_extra_quote"]) >= 1
    assert "Change Order Diff" in p2["proposal_markdown"]

    # 3. Human approval gate
    r3 = client.post(f"/api/projects/{p2['id']}/approve", json={"approved": True, "reviewer_name": "Lead"})
    assert r3.status_code == 200
    assert r3.json()["status"] == "approved"

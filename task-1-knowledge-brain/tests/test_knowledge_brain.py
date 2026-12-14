from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

TASK1_DIR = Path(__file__).resolve().parents[1]
if str(TASK1_DIR) not in sys.path:
    sys.path.insert(0, str(TASK1_DIR))

from app.config import settings  # noqa: E402
from app.crawler import (  # noqa: E402
    index_article,
    parse_article_html,
    parse_sitemap_xml,
    remove_article_by_url,
)
from app.db import init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.rag import search_knowledge  # noqa: E402


@pytest.fixture(autouse=True)
def temp_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "test_brain.db"
    object.__setattr__(settings, "db_path", db_file)
    init_db(db_file)
    yield


def test_parse_sitemap_xml():
    xml = """<?xml version="1.0" encoding="UTF-8"?>
    <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
      <url><loc>https://support.brilliantdirectories.com/support/home</loc><lastmod>2026-12-01</lastmod></url>
      <url><loc>https://support.brilliantdirectories.com/support/solutions/articles/1001-stripe-setup</loc><lastmod>2026-12-10</lastmod></url>
    </urlset>"""
    entries = parse_sitemap_xml(xml)
    assert len(entries) == 1
    assert entries[0].url.endswith("1001-stripe-setup")
    assert entries[0].lastmod == "2026-12-10"


def test_parse_article_html_and_images():
    html = """
    <html><body>
      <div class="breadcrumb"><a href="/support/home">Home</a><a href="/c">Finance</a><a href="/f">Payment Gateways</a></div>
      <h2 class="heading">Connect Stripe Gateway</h2>
      <div class="article-body">
        <p>Go to Finance &gt; Payment Settings and select Stripe.</p>
        <img src="https://cdn.example.com/stripe-toggle.png" alt="Stripe Live Mode Toggle" />
      </div>
    </body></html>
    """
    parsed = parse_article_html(html, "https://support.brilliantdirectories.com/support/solutions/articles/1-stripe")
    assert parsed["title"] == "Connect Stripe Gateway"
    assert parsed["category"] == "Finance"
    assert parsed["folder"] == "Payment Gateways"
    assert "Payment Settings" in parsed["text"]
    assert len(parsed["images"]) == 1
    assert parsed["images"][0]["alt"] == "Stripe Live Mode Toggle"


def test_index_search_and_remove_purges_from_answers():
    url = "https://support.brilliantdirectories.com/support/solutions/articles/999-test-webhook"
    index_article(
        url=url,
        title="Configure Member Webhooks",
        category="Developers",
        folder="Webhooks",
        content_text="Navigate to Developer Tools > Webhooks and enable Member Created events.",
        images=[{"url": "https://cdn.example.com/wh.png", "alt": "Webhook toggle", "vision_description": "Toggle switch labeled Enable Webhook"}],
    )
    hits = search_knowledge("How do I enable Member Created webhooks?")
    assert len(hits) >= 1
    assert hits[0]["url"] == url

    assert remove_article_by_url(url) is True
    hits_after = search_knowledge("How do I enable Member Created webhooks?")
    assert all(h["url"] != url for h in hits_after)


def test_unknown_question_creates_expert_task_and_learns():
    client = TestClient(app)
    res = client.post("/api/ask", json={"question": "What is the xylophone quantum license fee?", "provider": "mock"})
    assert res.status_code == 200
    data = res.json()
    assert data["needs_expert"] is True
    assert data["expert_task_id"] is not None

    # Human expert answers the task
    ans_res = client.post(
        f"/api/expert-tasks/{data['expert_task_id']}/answer",
        json={"expert_answer": "The xylophone quantum license fee is $49/month.", "expert_name": "Alex"},
    )
    assert ans_res.status_code == 200

    # Now the Brain knows the answer!
    res2 = client.post("/api/ask", json={"question": "What is the xylophone quantum license fee?", "provider": "mock"})
    assert res2.status_code == 200
    data2 = res2.json()
    assert "$49/month" in data2["answer"]
    assert data2["grounded"] is True

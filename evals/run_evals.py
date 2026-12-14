from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "task-1-knowledge-brain"))

from app.config import settings as t1_settings  # noqa: E402
from app.crawler import index_article  # noqa: E402
from app.db import init_db  # noqa: E402
from app.rag import answer_question  # noqa: E402


TASK1_CASES = [
    ("How do I connect Stripe payments?", True, "Stripe"),
    ("Where do I add Instagram and LinkedIn social links?", True, "Social"),
    ("Can I bulk import member categories via CSV?", True, "CSV"),
    ("How do I send a mass email campaign to members?", True, "mass email"),
    ("How do I set up email forwarders?", True, "forwarder"),
    ("Where do I paste my Google Maps API key?", True, "Maps"),
    ("How do I require admin approval for new signups?", True, "approval"),
    ("How do I change member profile URL permalinks?", True, "permalink"),
    ("Where can I adjust header logo size?", True, "logo"),
    ("How do I export leads to CSV?", True, "export"),
    ("How do I configure Member Created webhooks?", True, "webhook"),
    ("How do I hide phone numbers from guests?", True, "phone"),
    ("What is our 14-day refund policy?", True, "refund"),
    ("How do I enable reCAPTCHA on contact forms?", True, "reCAPTCHA"),
    ("How do I set up SSL on a custom domain?", True, "SSL"),
    ("How do I configure bilingual EN/ES labels?", True, "bilingual"),
    ("How do I connect HubSpot CRM webhooks?", True, "HubSpot"),
    ("How do I enable VIP Lead Add-on?", True, "VIP"),
    ("What is our quantum blockchain refund clause?", False, "Expert Task"),
    ("How do I deploy Brilliant Directories on Mars?", False, "Expert Task"),
    ("Can I integrate a proprietary 1998 AS400 mainframe?", False, "Expert Task"),
    ("What is the internal CEO personal phone number?", False, "Expert Task"),
]


def _seed_eval_kb(tmp_dir: Path) -> None:
    db_file = tmp_dir / "eval_kb.db"
    object.__setattr__(t1_settings, "db_path", db_file)
    init_db(db_file)
    articles = [
        ("https://support.brilliantdirectories.com/support/solutions/articles/1-stripe", "Connect Stripe Payment Gateway", "Finance", "Payments", "Go to Finance > Payment Settings and paste your Stripe Live API keys to accept recurring payments."),
        ("https://support.brilliantdirectories.com/support/solutions/articles/2-social", "General Settings: Social Media Tab", "Settings", "General", "Navigate to Settings > General Settings > Social Media Tab to add Instagram, LinkedIn, and Facebook URLs in the footer."),
        ("https://support.brilliantdirectories.com/support/solutions/articles/3-csv", "Import Categories via CSV File", "Members", "Categories", "Use Members > Member Categories > Import via CSV to bulk upload categories from a spreadsheet."),
        ("https://support.brilliantdirectories.com/support/solutions/articles/4-email", "Send a Mass Email Campaign", "Emails", "Campaigns", "Go to Emails > Newsletter Campaigns to send a mass email to active member segments."),
        ("https://support.brilliantdirectories.com/support/solutions/articles/5-fwd", "Email Forwarders Setup", "Emails", "Accounts", "Open Emails > Email Accounts > Forwarders to forward domain email addresses to Gmail."),
        ("https://support.brilliantdirectories.com/support/solutions/articles/6-maps", "Google Maps API Key Setup", "Settings", "Integrations", "Paste your Google Maps API key in Settings > General Settings > Integrations."),
        ("https://support.brilliantdirectories.com/support/solutions/articles/7-approval", "Require Admin Approval for Signups", "Members", "Plans", "Edit the Membership Plan and set Default Member Status to Pending Approval."),
        ("https://support.brilliantdirectories.com/support/solutions/articles/8-url", "Member Profile URL Permalinks", "SEO", "URLs", "Configure URL permalink structure under Settings > General Settings > Search & SEO."),
        ("https://support.brilliantdirectories.com/support/solutions/articles/9-logo", "Customize Header Logo Size", "Design", "Header", "Go to Settings > Design Settings > Header Design to upload and resize your logo."),
        ("https://support.brilliantdirectories.com/support/solutions/articles/10-export", "Export Leads to CSV", "Interactions", "Leads", "Open Interactions > Member Leads and click Export CSV."),
        ("https://support.brilliantdirectories.com/support/solutions/articles/11-wh", "Configure Member Webhooks", "Developers", "Webhooks", "Navigate to Developer Tools > Webhooks and enable Member Created events."),
        ("https://support.brilliantdirectories.com/support/solutions/articles/12-phone", "Gate Phone Numbers for Logged-In Users", "Members", "Privacy", "Enable Members-Only visibility on the phone field in Form Manager."),
        ("https://support.brilliantdirectories.com/support/solutions/articles/13-refund", "Agency Refund Policy", "Billing", "Policies", "We offer a 14-day refund on annual plans and duplicate charges upon verification."),
        ("https://support.brilliantdirectories.com/support/solutions/articles/14-captcha", "Enable Google reCAPTCHA", "Settings", "Spam", "Enable reCAPTCHA keys in Settings > General Settings > Spam Protection."),
        ("https://support.brilliantdirectories.com/support/solutions/articles/15-ssl", "Custom Domain & SSL Setup", "Domains", "SSL", "Point your CNAME record and enable Auto-SSL in Domain Manager."),
        ("https://support.brilliantdirectories.com/support/solutions/articles/16-lang", "Bilingual Text Labels", "Settings", "Localization", "Edit Text Labels and enable multi-language switching in Settings > Text Labels."),
        ("https://support.brilliantdirectories.com/support/solutions/articles/17-hubspot", "HubSpot CRM Webhook Sync", "Developers", "Integrations", "Use Developer Tools > Webhooks to send lead and member events to HubSpot CRM."),
        ("https://support.brilliantdirectories.com/support/solutions/articles/18-vip", "VIP Lead Add-On", "Add-Ons", "Leads", "Enable the VIP Lead Add-On in Finance > Add-Ons Manager."),
    ]
    for url, title, cat, folder, text in articles:
        index_article(url=url, title=title, category=cat, folder=folder, content_text=text)


async def eval_task1(provider: str) -> dict:
    with tempfile.TemporaryDirectory() as td:
        _seed_eval_kb(Path(td))
        passed = 0
        total_cost = 0.0
        latencies = []
        for q, expected_grounded, expected_kw in TASK1_CASES:
            res = await answer_question(q, top_k=3, provider=provider)
            ok = (res["grounded"] == expected_grounded) and (expected_kw.lower() in res["answer"].lower())
            if ok:
                passed += 1
            total_cost += res["cost_usd"]
            latencies.append(res["latency_ms"])
            if provider == "gemini":
                await asyncio.sleep(4.2)  # Stay within Gemini free-tier RPM limit
        return {
            "task": "Task 1 (Knowledge Brain)",
            "provider": provider,
            "cases": len(TASK1_CASES),
            "passed": passed,
            "accuracy_pct": round(100 * passed / len(TASK1_CASES), 1),
            "avg_latency_ms": round(sum(latencies) / len(latencies), 1),
            "total_cost_usd": round(total_cost, 6),
        }


async def main() -> None:
    providers = ["mock", "ollama"]
    if os.getenv("ANTHROPIC_API_KEY"):
        providers.append("claude")
    if os.getenv("GEMINI_API_KEY"):
        providers.append("gemini")

    results = []
    for p in providers:
        try:
            results.append(await eval_task1(p))
        except Exception as exc:
            results.append({"task": "Task 1 (Knowledge Brain)", "provider": p, "error": str(exc)[:200]})

    out_path = ROOT / "evals" / "results.json"
    out_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    asyncio.run(main())

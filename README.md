# AI Tech Consultant

One connected system for software consultancies to answer product questions, draft and learn from customer emails, and turn client meeting transcripts into Scopes of Work.

## Architecture
- **Task 1 — Knowledge Brain (`task-1-knowledge-brain/`, Python/FastAPI, port `8001`)**: Polite resumable crawler for `support.brilliantdirectories.com/support/sitemap.xml`, multimodal screenshot descriptions, daily freshness diff (adds/updates/removes), hybrid FTS5 + cosine RAG, honest "I don't know" escalation to human experts, and custom doc/soul management.
- **Task 2 — Inbox Agent (`task-2-inbox-agent/`, strict TypeScript/Express, port `8002`)**: Classifies 6 email types, calls Task 1's API for facts, drafts replies, learns from every human edit/rewrite, unlocks auto-send at 20 unchanged drafts in a row per category, and revokes autonomy if quality drops. Includes 54 realistic seed emails.
- **Task 3 — Meeting to Scope of Work (`task-3-meeting-to-sow/`, Python/FastAPI, port `8003`)**: 4-agent pipeline (Analyzer/Questioner, Task 1 Setting Checker, Estimator/Change-Order Diff, Proposal Writer) with long-context chunking, follow-up diffing, and mandatory human approval before client delivery.
- **Unified Hub (`dashboard/`, port `8000`)**: Single entry point linking all three apps.

## Run Everything with One Command
1. Copy `.env.example` to `.env` and add `ANTHROPIC_API_KEY` (and optional `GEMINI_API_KEY` for model comparison). Without keys, all services run in deterministic mock fallback mode.
2. Start all four servers:
```bash
python run.py
```
3. Open `http://localhost:8000` in your browser.

## Run Tests & Evals
```bash
# Task 1 & Task 3 Python tests
.venv/Scripts/pytest.exe task-1-knowledge-brain/tests -v
.venv/Scripts/pytest.exe task-3-meeting-to-sow/tests -v

# Task 2 TypeScript build + tests
cd task-2-inbox-agent && npm run build && npm test

# Evaluation harness
.venv/Scripts/python.exe evals/run_evals.py
```

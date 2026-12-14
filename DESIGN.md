# DESIGN.md — AI Tech Consultant

## 1. The Problem in Plain English
Software agencies used to charge $2,000 for small website changes. Today, AI coding tools have dropped the price of writing code by ~90%. To survive at $200/project, a consultancy must handle 10x–20x more clients with the same team. Coding is no longer the bottleneck—**product knowledge, inbox triage, and scoping meetings** are.

This system automates the three non-coding bottlenecks around a single source of truth (**Task 1: Knowledge Brain**), so Tasks 2 and 3 never hallucinate product capabilities and never duplicate knowledge logic.

## 2. System Diagram
```mermaid
flowchart LR
    HC[Help Center Sitemap + Screenshots] -->|Polite Crawl + Daily Sync| T1[Task 1: Knowledge Brain API :8001]
    EX[Human Expert Queue] -->|Verified Answers| T1
    T1 -->|POST /api/ask| T2[Task 2: Inbox Agent :8002 TypeScript]
    T1 -->|POST /api/ask| T3[Task 3: Meeting to SOW :8003 Python]
    T2 -->|20 Unchanged Streak| AUTO[Auto-Send Gate]
    T2 -->|Edits & Flags| LRN[Versioned Learnings]
    T3 -->|Follow-Up Transcript| DIFF[Change Order Diff + Extra Quote]
    T3 -->|Human Gate| APP[Client Proposal]
```

## 3. Features We Chose (and Why)
- **SQLite + FTS5 + Token Cosine Hybrid Search (Task 1)**: Zero external vector DB dependencies, instant local startup, exact BM25 keyword matching for menu paths (`Finance > Payment Settings`), and clean deletion of removed articles from `chunks_fts`.
- **Checkpointed Polite Crawling + Daily Diff (Task 1)**: `crawl_state` table tracks every URL (`pending`/`done`/`failed`) with configurable `CRAWL_DELAY_SECONDS=1.0`, so interrupted crawls resume without hammering Brilliant Directories. Daily sync purges removed URLs so stale features never appear in answers.
- **20-in-a-Row Category Autonomy + Instant Revocation (Task 2)**: Tracking streaks per email category (`how_to`, `refund`, `quote`, etc.) lets safe categories (e.g., `how_to`) graduate to auto-send while high-risk categories (`refund`, `complaint`) stay human-reviewed. Any edit or quality flag resets the streak to `0` and bumps `promptVersion`.
- **Setting vs. Custom Code Check (Task 3)**: Calling Task 1's API for every meeting requirement catches features that already exist as built-in settings (1h config vs. 6h custom code), saving clients money and winning trust.
- **Follow-Up Change Order Diff (Task 3)**: Comparing a second meeting against `parent_project_id` isolates what changed, what is new, and what falls outside scope (e.g., native mobile app) for an extra quote—preventing silent scope creep.

## 4. Features We Dropped (and Why)
- **Full IMAP/SMTP Live Email Daemon**: Dropped in favor of a self-contained Inbox UI + REST API with 54 realistic emails so evaluators can test learning loops safely without sending real emails to strangers.
- **Heavy Vector DB (Pinecone/Qdrant/Chroma)**: Dropped to avoid Docker/cloud setup friction and Python 3.15 native extension build failures; FTS5 + cosine hybrid search runs in-process in <5ms.
- **Autonomous Proposal Sending**: Explicitly excluded—every SOW and Change Order requires human approval (`pending_approval` → `approved`) before reaching a client.

## 5. Model Routing & Justification
- **Primary Synthesis & Reasoning**: `claude-sonnet-4-20250514` (best instruction following for strict JSON schemas, grounded citations, and multi-agent SOW synthesis).
- **Fast / High-Volume Tasks**: `claude-3-5-haiku-20241022` (screenshot description, multi-chunk transcript map step, fast classification — ~4x cheaper than Sonnet).
- **Comparison Model**: `gemini-2.5-flash` (low-cost baseline for eval comparison).
- **Offline Mock Fallback**: Deterministic extractive/heuristic mode when API keys are unset, ensuring 100% reproducible unit tests and zero-cost local smoke testing.

## 6. What Breaks & What We Would Build Next
- **What Breaks**:
  1. Brilliant Directories articles with complex multi-step UI screenshots still rely on Vision LLM accuracy; if `ANTHROPIC_API_KEY` is unset, image descriptions fall back to `alt` text.
  2. Heuristic fallback without an LLM key cannot understand novel phrasing outside keyword patterns.
  3. Task 2's JSON file store is single-node; concurrent writes at high volume would need Postgres/SQLite.
- **Next Steps**:
  1. Add semantic dense embeddings (`text-embedding-3-small` or local ONNX) alongside FTS5 for synonym-heavy queries.
  2. Add Gmail/OAuth webhook ingestion to Task 2 and PDF export to Task 3.
  3. Add automated regression alerts whenever a prompt version bump lowers eval pass rates.

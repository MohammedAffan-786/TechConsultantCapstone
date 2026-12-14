# AI_LOG.md — How AI Tools Were Used

## Top 5 Most Useful Prompts
1. **Task 1 Crawler & FTS5 Schema**: *"Inspect `support.brilliantdirectories.com/support/sitemap.xml` first, then design a resumable SQLite FTS5 + hybrid search schema where removed articles are purged from `chunks_fts` and screenshot descriptions are indexed alongside article text."*
2. **Task 2 Learning & Autonomy State Machine**: *"Build a strict TypeScript `InboxStore` that tracks per-category unchanged streaks up to 20, unlocks `autoSendEnabled`, resets immediately on any edit or quality flag, and records structured lessons with `promptVersion` bumps."*
3. **Task 3 Multi-Agent SOW & Diff Pipeline**: *"Design a 4-agent Python pipeline where Agent 2 calls Task 1's `/api/ask` API to separate built-in settings from custom code, and Agent 3B diffs follow-up transcripts against `parent_project_id` to isolate out-of-scope extra quotes."*
4. **Cross-Language API Contract**: *"Keep Task 1 (Python), Task 2 (TypeScript), and Task 3 (Python) strictly separated by HTTP JSON APIs with shared `.env` configuration and a single `python run.py` launcher."*
5. **Automated Test & Eval Harness**: *"Write end-to-end tests for FTS5 deletion, 20-streak autonomy unlock/revocation, follow-up SOW diffing, and a 22-case eval runner measuring accuracy, latency, and cost."*

## One Time I Rejected the AI's Answer (and Why)
- **What happened**: During Task 1 design, the initial FTS5 table used `content=''` (contentless FTS5) to save disk space. When running `test_index_search_and_remove_purges_from_answers`, SQLite threw `OperationalError: cannot DELETE from contentless fts5 table: chunks_fts`.
- **Why I rejected it**: Daily freshness requires deleted help center articles to stop appearing in answers immediately. A contentless FTS5 table blocks `DELETE` by `rowid`. I switched `chunks_fts` to a standard FTS5 virtual table so `remove_article_by_url()` cleanly deletes stale chunks on every sync.

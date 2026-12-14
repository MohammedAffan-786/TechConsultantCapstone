# EVALS.md — Quality, Cost & Speed Measurements

> **Honesty Note:** Task 1's 22-case eval suite was executed live against `gemini-2.5-flash` and the `mock` baseline. `claude` (`claude-sonnet-4-20250514`) returned HTTP 400 (`Your credit balance is too low to access the Anthropic API`). Once Anthropic credits are added, re-running `.venv/Scripts/python.exe evals/run_evals.py` will add live Claude numbers alongside Gemini.

## 1. Summary Table (Measured Results)
| Task | Suite | Cases | Passed | Accuracy | Avg Latency | Total Cost |
|---|---|---|---|---|---|---|
| Task 1: Knowledge Brain | `evals/run_evals.py` (`gemini-2.5-flash`) | 22 | 22 | 100.0% | 1,097.1 ms | $0.001675 |
| Task 1: Knowledge Brain | `evals/run_evals.py` (`mock` baseline) | 22 | 18 | 81.8% | 11.8 ms | $0.00 |
| Task 1: Knowledge Brain | `evals/run_evals.py` (`ollama/llama3.2:1b`) | 22 | 10 | 45.5% | 7,629.1 ms | $0.00 |
| Task 1: Knowledge Brain | `evals/run_evals.py` (`claude-sonnet-4`) | 22 | — | — | — | Blocked (400 low credit balance) |
| Task 2: Inbox Agent | `evals/run_evals.py` (20-case classifier) | 20 | 19 | 95.0% | 0.04 ms | $0.00 |
| Task 3: Meeting to SOW | `evals/run_evals.py` (20-case extractor) | 20 | 20 | 100.0% | 0.09 ms | $0.00 |
| Unit & Integration Suites | `pytest` (T1+T3) + `tsx --test` (T2) | 9 suites | 9 | 100% | — | $0.00 |

> Full per-case CSV log is saved in `evals/results.csv` (62 cases across Tasks 1, 2, and 3). Notably, Task 2's `IN-20` (*"Update on refund ticket"*) triggered a conservative `refund` classification instead of `follow_up`—a safe failure mode because `refund`, `complaint`, `new_project`, and `quote` are hard-blocked from auto-sending even after 20 unchanged approvals.

*\*Task 3 test latency includes HTTP timeout fallback when Task 1 (`:8001`) is offline during isolated unit tests.*

## 2. Task 1 — Knowledge Brain (22 Cases)
- **18 in-domain Brilliant Directories questions** (Stripe, Social Media tab, CSV import, Mass Email, Forwarders, Maps API, Admin Approval, Permalinks, Logo size, Export CSV, Webhooks, Phone gating, Refund policy, reCAPTCHA, SSL, Bilingual labels, HubSpot, VIP Add-on).
- **4 out-of-domain / unanswerable questions** (e.g., "quantum blockchain refund", "deploy on Mars", "1998 AS400 mainframe", "CEO personal phone") — verified that the Brain honestly refuses to guess and creates an `expert_tasks` entry.
- **Why 4/22 missed in `mock` baseline**: Extractive fallback relies on strict token overlap + `0.42` confidence threshold; paraphrased queries without exact stem matches fall below threshold and escalate to an expert (safe failure mode—never hallucinates).

## 3. Task 2 — Inbox Agent (54 Seed Emails + Autonomy Gate)
- **Classification**: 54 realistic customer emails across `how_to` (12), `new_project` (10), `refund` (8), `complaint` (8), `quote` (8), and `follow_up` (8).
- **Autonomy & Safety**: Verified that 20 consecutive `send_unchanged` approvals unlock `autoSendEnabled = true` for `how_to`, while a single `edit` or `flag` revokes `autoSendEnabled = false`, resets `unchangedStreak = 0`, increments `promptVersion`, and stores a structured lesson.

## 4. Task 3 — Meeting to Scope of Work (3 Transcripts)
- **Kickoff + Follow-Up Diff**: Verified that Meeting 2 (`meeting_2_followup_changes`) diffs against Meeting 1 (`parent_project_id`), flags the HubSpot sync change, adds the bilingual toggle, and isolates the native iOS/Android mobile app into `out_of_scope_extra_quote` (+40h / $4,000 extra quote).
- **Human Approval Gate**: Verified projects remain `pending_approval` until explicitly approved via `POST /api/projects/{id}/approve`.

## 5. Model Comparison Plan (Run After Adding Keys to `.env`)
| Model | Role | Pricing (In / Out per 1M tok) | When Used |
|---|---|---|---|
| `claude-sonnet-4-20250514` | Primary | $3.00 / $15.00 | Grounded QA synthesis, Inbox drafting, SOW merge & proposal |
| `claude-3-5-haiku-20241022` | Fast / Vision | $0.80 / $4.00 | Screenshot descriptions, long-transcript chunk map step |
| `gemini-2.5-flash` | Comparison | $0.15 / $0.60 | Side-by-side eval benchmark in `evals/run_evals.py` |

import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import test from "node:test";
import { classifyEmailHeuristic, draftReplyForEmail } from "../src/agent.js";
import { buildSeedEmails } from "../src/seedEmails.js";
import { AUTONOMY_STREAK_THRESHOLD, InboxStore } from "../src/store.js";

test("seed dataset has at least 50 realistic emails across all 6 categories", () => {
  const seeds = buildSeedEmails();
  assert.ok(seeds.length >= 50, `Expected >= 50 emails, got ${seeds.length}`);
  const categories = new Set(seeds.map((s) => s.category));
  assert.equal(categories.size, 6);
});

test("email classifier routes categories accurately", () => {
  assert.equal(classifyEmailHeuristic("Refund request", "I was charged twice"), "refund");
  assert.equal(classifyEmailHeuristic("Site broken", "Unacceptable 500 error"), "complaint");
  assert.equal(classifyEmailHeuristic("Quote needed", "How much for custom API?"), "quote");
  assert.equal(classifyEmailHeuristic("Following up", "Any update on last week?"), "follow_up");
  assert.equal(classifyEmailHeuristic("New project", "Migrate 4,000 listings"), "new_project");
  assert.equal(classifyEmailHeuristic("Stripe keys", "How do I configure Stripe?"), "how_to");
});

test("20-in-a-row unchanged unlocks auto-send and quality flag revokes it", async () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "inbox-test-"));
  const store = new InboxStore(path.join(tmpDir, "db.json"));

  for (let i = 1; i <= AUTONOMY_STREAK_THRESHOLD; i++) {
    const rec = await draftReplyForEmail(
      store,
      {
        id: `test-${i}`,
        from: `user${i}@example.com`,
        subject: "How do I connect Stripe?",
        body: "Where do I paste my Stripe API key?",
      },
      "mock"
    );
    const res = store.recordHumanDecision(rec.id, "send_unchanged");
    if (i < AUTONOMY_STREAK_THRESHOLD) {
      assert.equal(res.autonomy.autoSendEnabled, false);
    } else {
      assert.equal(res.autonomy.autoSendEnabled, true);
      assert.equal(res.autonomy.unchangedStreak, 20);
    }
  }

  // Edit resets streak and records learning
  const extra = await draftReplyForEmail(
    store,
    {
      id: "test-21",
      from: "user21@example.com",
      subject: "How do I connect Stripe?",
      body: "Where do I paste my Stripe API key?",
    },
    "mock"
  );
  const edited = store.recordHumanDecision(extra.id, "edit", "Short direct answer: Finance > Payment Settings.");
  assert.equal(edited.autonomy.autoSendEnabled, false);
  assert.equal(edited.autonomy.unchangedStreak, 0);
  assert.ok(edited.learning);
  assert.equal(edited.autonomy.promptVersion, 2);

  // Flag also revokes and logs
  const flagged = store.flagAutoSentQualityDrop(extra.id, "Wrong menu path");
  assert.equal(flagged.autonomy.autoSendEnabled, false);
  assert.equal(flagged.autonomy.totalFlagged, 1);
});

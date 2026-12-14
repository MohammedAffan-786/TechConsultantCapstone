import fs from "node:fs";
import path from "node:path";
import {
  CategoryAutonomyState,
  EmailCategory,
  EmailRecord,
  InboxDatabase,
  LearningRule,
} from "./types.js";

export const ALL_CATEGORIES: EmailCategory[] = [
  "how_to",
  "new_project",
  "refund",
  "complaint",
  "quote",
  "follow_up",
];

export const AUTONOMY_STREAK_THRESHOLD = 20;

function defaultAutonomy(): Record<EmailCategory, CategoryAutonomyState> {
  const now = new Date().toISOString();
  const map = {} as Record<EmailCategory, CategoryAutonomyState>;
  for (const cat of ALL_CATEGORIES) {
    map[cat] = {
      category: cat,
      unchangedStreak: 0,
      autoSendEnabled: false,
      totalSent: 0,
      totalEdited: 0,
      totalFlagged: 0,
      promptVersion: 1,
      lastUpdated: now,
    };
  }
  return map;
}

export class InboxStore {
  private dbPath: string;
  private db: InboxDatabase;

  constructor(dbPath?: string) {
    this.dbPath =
      dbPath ??
      path.resolve(process.cwd(), "data", "inbox_agent.json");
    this.db = this.load();
  }

  private load(): InboxDatabase {
    if (fs.existsSync(this.dbPath)) {
      try {
        const raw = fs.readFileSync(this.dbPath, "utf-8");
        const parsed = JSON.parse(raw) as InboxDatabase;
        return {
          emails: parsed.emails ?? [],
          autonomy: { ...defaultAutonomy(), ...(parsed.autonomy ?? {}) },
          learnings: parsed.learnings ?? [],
        };
      } catch {
        // Fall through to fresh DB
      }
    }
    return {
      emails: [],
      autonomy: defaultAutonomy(),
      learnings: [],
    };
  }

  private save(): void {
    fs.mkdirSync(path.dirname(this.dbPath), { recursive: true });
    const tmp = `${this.dbPath}.tmp`;
    fs.writeFileSync(tmp, JSON.stringify(this.db, null, 2), "utf-8");
    fs.renameSync(tmp, this.dbPath);
  }

  getEmails(): EmailRecord[] {
    return this.db.emails;
  }

  getEmail(id: string): EmailRecord | undefined {
    return this.db.emails.find((e) => e.id === id);
  }

  upsertEmail(email: EmailRecord): void {
    const idx = this.db.emails.findIndex((e) => e.id === email.id);
    if (idx >= 0) {
      this.db.emails[idx] = email;
    } else {
      this.db.emails.unshift(email);
    }
    this.save();
  }

  seedIfEmpty(seedEmails: EmailRecord[]): number {
    if (this.db.emails.length > 0) return 0;
    this.db.emails = [...seedEmails];
    this.save();
    return seedEmails.length;
  }

  getAutonomy(): Record<EmailCategory, CategoryAutonomyState> {
    return this.db.autonomy;
  }

  getLearnings(category?: EmailCategory): LearningRule[] {
    if (!category) return this.db.learnings;
    return this.db.learnings.filter((l) => l.category === category);
  }

  recordHumanDecision(
    emailId: string,
    action: "send_unchanged" | "edit" | "custom",
    finalReply?: string
  ): { email: EmailRecord; autonomy: CategoryAutonomyState; learning?: LearningRule } {
    const email = this.getEmail(emailId);
    if (!email) {
      throw new Error(`Email ${emailId} not found`);
    }

    const state = this.db.autonomy[email.category];
    const now = new Date().toISOString();
    let learning: LearningRule | undefined;

    if (action === "send_unchanged") {
      email.finalReply = email.aiDraft;
      email.status = "sent";
      email.humanAction = "send_unchanged";
      email.sentAt = now;
      state.unchangedStreak += 1;
      state.totalSent += 1;
      if (state.unchangedStreak >= AUTONOMY_STREAK_THRESHOLD) {
        state.autoSendEnabled = true;
      }
    } else {
      const replyText = (finalReply ?? "").trim();
      if (!replyText) {
        throw new Error("finalReply is required for edit or custom actions");
      }
      email.finalReply = replyText;
      email.status = "sent";
      email.humanAction = action;
      email.sentAt = now;

      // Reset streak & revoke autonomy if quality dropped
      state.unchangedStreak = 0;
      state.autoSendEnabled = false;
      state.totalSent += 1;
      state.totalEdited += 1;
      state.promptVersion += 1;

      const lesson = extractLesson(email.aiDraft, replyText, action);
      learning = {
        id: `lrn-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`,
        category: email.category,
        promptVersion: state.promptVersion,
        sourceAction: action,
        lesson,
        exampleBefore: email.aiDraft.slice(0, 220),
        exampleAfter: replyText.slice(0, 220),
        createdAt: now,
      };
      this.db.learnings.unshift(learning);
    }

    state.lastUpdated = now;
    this.save();
    return { email, autonomy: state, learning };
  }

  flagAutoSentQualityDrop(emailId: string, reason: string): {
    email: EmailRecord;
    autonomy: CategoryAutonomyState;
  } {
    const email = this.getEmail(emailId);
    if (!email) throw new Error(`Email ${emailId} not found`);

    const state = this.db.autonomy[email.category];
    const now = new Date().toISOString();
    email.status = "flagged";
    email.humanAction = "flagged";

    state.unchangedStreak = 0;
    state.autoSendEnabled = false;
    state.totalFlagged += 1;
    state.promptVersion += 1;
    state.lastUpdated = now;

    this.db.learnings.unshift({
      id: `lrn-${Date.now()}-flag`,
      category: email.category,
      promptVersion: state.promptVersion,
      sourceAction: "flagged",
      lesson: `Quality drop flagged by human: ${reason}`,
      exampleBefore: email.aiDraft.slice(0, 220),
      exampleAfter: reason,
      createdAt: now,
    });

    this.save();
    return { email, autonomy: state };
  }
}

function extractLesson(
  aiDraft: string,
  humanReply: string,
  action: "edit" | "custom"
): string {
  const aiWords = aiDraft.split(/\s+/).length;
  const huWords = humanReply.split(/\s+/).length;
  const lengthNote =
    huWords < aiWords * 0.7
      ? "Keep replies shorter and more direct."
      : huWords > aiWords * 1.3
      ? "Provide more thorough step-by-step detail."
      : "Match the human's phrasing and structure.";

  const hasApology = /sorry|apologize|understand your frustration/i.test(humanReply) &&
    !/sorry|apologize/i.test(aiDraft);
  const apologyNote = hasApology ? " Lead with empathy before troubleshooting." : "";

  const prefix = action === "custom" ? "Human rewrote from scratch:" : "Human edited draft:";
  return `${prefix} ${lengthNote}${apologyNote}`.trim();
}

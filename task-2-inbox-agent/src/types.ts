export type EmailCategory =
  | "how_to"
  | "new_project"
  | "refund"
  | "complaint"
  | "quote"
  | "follow_up";

export type EmailStatus = "pending" | "drafted" | "sent" | "auto_sent" | "flagged";

export interface Citation {
  title: string;
  url: string;
  category: string;
  folder: string;
  score: number;
}

export interface EmailRecord {
  id: string;
  from: string;
  subject: string;
  body: string;
  receivedAt: string;
  category: EmailCategory;
  status: EmailStatus;
  aiDraft: string;
  finalReply: string;
  citations: Citation[];
  confidence: number;
  modelUsed: string;
  costUsd: number;
  latencyMs: number;
  promptVersion: number;
  humanAction?: "send_unchanged" | "edit" | "custom" | "flagged";
  sentAt?: string;
}

export interface CategoryAutonomyState {
  category: EmailCategory;
  unchangedStreak: number;
  autoSendEnabled: boolean;
  totalSent: number;
  totalEdited: number;
  totalFlagged: number;
  promptVersion: number;
  lastUpdated: string;
}

export interface LearningRule {
  id: string;
  category: EmailCategory;
  promptVersion: number;
  sourceAction: "edit" | "custom" | "flagged";
  lesson: string;
  exampleBefore: string;
  exampleAfter: string;
  createdAt: string;
}

export interface InboxDatabase {
  emails: EmailRecord[];
  autonomy: Record<EmailCategory, CategoryAutonomyState>;
  learnings: LearningRule[];
}

import path from "node:path";
import { fileURLToPath } from "node:url";
import cors from "cors";
import dotenv from "dotenv";
import express, { Request, Response } from "express";
import { draftReplyForEmail } from "./agent.js";
import { buildSeedEmails } from "./seedEmails.js";
import { InboxStore } from "./store.js";
import { EmailCategory } from "./types.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
dotenv.config({ path: path.resolve(__dirname, "../../.env") });

export function createApp(store = new InboxStore()) {
  store.seedIfEmpty(buildSeedEmails());

  const app = express();
  app.use(cors());
  app.use(express.json());
  app.use(express.static(path.resolve(__dirname, "../public")));

  app.get("/health", (_req: Request, res: Response) => {
    const emails = store.getEmails();
    const autonomy = store.getAutonomy();
    const autoEnabled = Object.values(autonomy).filter((a) => a.autoSendEnabled).map((a) => a.category);
    res.json({
      status: "ok",
      service: "inbox-agent",
      total_emails: emails.length,
      auto_send_categories: autoEnabled,
      learnings_count: store.getLearnings().length,
      llm_mode: process.env.ANTHROPIC_API_KEY ? "claude" : (process.env.GEMINI_API_KEY ? "gemini" : "mock-inbox"),
    });
  });

  app.get("/api/emails", (req: Request, res: Response) => {
    const category = req.query.category as EmailCategory | undefined;
    const status = req.query.status as string | undefined;
    let list = store.getEmails();
    if (category) list = list.filter((e) => e.category === category);
    if (status) list = list.filter((e) => e.status === status);
    res.json({ emails: list });
  });

  app.post("/api/emails", async (req: Request, res: Response) => {
    try {
      const { from, subject, body, provider } = req.body as {
        from?: string;
        subject?: string;
        body?: string;
        provider?: "auto" | "claude" | "gemini" | "ollama" | "mock";
      };
      if (!from || !subject || !body) {
        res.status(400).json({ error: "from, subject, and body are required" });
        return;
      }
      const record = await draftReplyForEmail(store, { from, subject, body }, provider ?? "auto");
      res.json(record);
    } catch (err) {
      res.status(500).json({ error: String(err) });
    }
  });

  app.post("/api/emails/:id/draft", async (req: Request, res: Response) => {
    try {
      const id = String(req.params.id);
      const email = store.getEmail(id);
      if (!email) {
        res.status(404).json({ error: "Email not found" });
        return;
      }
      const provider = (req.body?.provider as "auto" | "claude" | "gemini" | "ollama" | "mock" | undefined) ?? "auto";
      const updated = await draftReplyForEmail(
        store,
        { id: email.id, from: email.from, subject: email.subject, body: email.body },
        provider
      );
      res.json(updated);
    } catch (err) {
      res.status(500).json({ error: String(err) });
    }
  });

  app.post("/api/emails/:id/decide", (req: Request, res: Response) => {
    try {
      const id = String(req.params.id);
      const { action, finalReply } = req.body as {
        action?: "send_unchanged" | "edit" | "custom";
        finalReply?: string;
      };
      if (!action || !["send_unchanged", "edit", "custom"].includes(action)) {
        res.status(400).json({ error: "action must be send_unchanged, edit, or custom" });
        return;
      }
      const result = store.recordHumanDecision(id, action, finalReply);
      res.json(result);
    } catch (err) {
      res.status(400).json({ error: String(err) });
    }
  });

  app.post("/api/emails/:id/flag", (req: Request, res: Response) => {
    try {
      const id = String(req.params.id);
      const reason = String(req.body?.reason ?? "Quality drop detected by reviewer");
      const result = store.flagAutoSentQualityDrop(id, reason);
      res.json(result);
    } catch (err) {
      res.status(400).json({ error: String(err) });
    }
  });

  app.get("/api/autonomy", (_req: Request, res: Response) => {
    res.json({ autonomy: store.getAutonomy(), learnings: store.getLearnings().slice(0, 25) });
  });

  return app;
}

const isMain = process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) {
  const port = Number(process.env.TASK2_PORT ?? 8002);
  const app = createApp();
  app.listen(port, () => {
    console.log(`Task 2 Inbox Agent listening on http://localhost:${port}`);
  });
}

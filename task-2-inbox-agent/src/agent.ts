import { queryKnowledgeBrain } from "./knowledgeClient.js";
import { InboxStore } from "./store.js";
import { EmailCategory, EmailRecord, LearningRule } from "./types.js";

const MODEL_PRICING: Record<string, [number, number]> = {
  "claude-sonnet-4-20250514": [3.0, 15.0],
  "claude-3-5-haiku-20241022": [0.8, 4.0],
  "gemini-2.5-flash": [0.15, 0.6],
  "mock-inbox": [0, 0],
};

function estimateCost(model: string, inTok: number, outTok: number): number {
  const [inP, outP] = MODEL_PRICING[model] ?? [1.0, 5.0];
  return Number(((inTok * inP + outTok * outP) / 1_000_000).toFixed(6));
}

export function classifyEmailHeuristic(subject: string, body: string): EmailCategory {
  const text = `${subject} ${body}`.toLowerCase();
  if (/refund|chargeback|cancel.*bill|money back|charged twice/.test(text)) return "refund";
  if (/broken|angry|unacceptable|frustrated|bug|down|complaint|terrible/.test(text)) return "complaint";
  if (/quote|pricing|how much|estimate|cost|budget/.test(text)) return "quote";
  if (/follow up|following up|status|any update|last week|milestone/.test(text)) return "follow_up";
  if (/build|new site|redesign|migrate|custom integration|new project/.test(text)) return "new_project";
  return "how_to";
}

async function callClaudeDraft(
  systemPrompt: string,
  userPrompt: string,
  model: string,
  apiKey: string
): Promise<{ text: string; costUsd: number; model: string }> {
  const resp = await fetch("https://api.anthropic.com/v1/messages", {
    method: "POST",
    headers: {
      "x-api-key": apiKey,
      "anthropic-version": "2023-06-01",
      "content-type": "application/json",
    },
    body: JSON.stringify({
      model,
      max_tokens: 700,
      temperature: 0.2,
      system: systemPrompt,
      messages: [{ role: "user", content: userPrompt }],
    }),
    signal: AbortSignal.timeout(30000),
  });
  if (!resp.ok) {
    throw new Error(`Claude API ${resp.status}`);
  }
  const data = (await resp.json()) as {
    content?: Array<{ type: string; text?: string }>;
    usage?: { input_tokens?: number; output_tokens?: number };
  };
  const text = (data.content ?? [])
    .filter((b) => b.type === "text")
    .map((b) => b.text ?? "")
    .join("")
    .trim();
  const inTok = data.usage?.input_tokens ?? 0;
  const outTok = data.usage?.output_tokens ?? 0;
  return { text, costUsd: estimateCost(model, inTok, outTok), model };
}

async function callGeminiDraft(
  systemPrompt: string,
  userPrompt: string,
  model: string,
  apiKey: string
): Promise<{ text: string; costUsd: number; model: string }> {
  const url = `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent?key=${apiKey}`;
  const resp = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      systemInstruction: { parts: [{ text: systemPrompt }] },
      contents: [{ role: "user", parts: [{ text: userPrompt }] }],
      generationConfig: { temperature: 0.2, maxOutputTokens: 700 },
    }),
    signal: AbortSignal.timeout(30000),
  });
  if (!resp.ok) throw new Error(`Gemini API ${resp.status}`);
  const data = (await resp.json()) as {
    candidates?: Array<{ content?: { parts?: Array<{ text?: string }> } }>;
    usageMetadata?: { promptTokenCount?: number; candidatesTokenCount?: number };
  };
  const text = (data.candidates?.[0]?.content?.parts ?? [])
    .map((p) => p.text ?? "")
    .join("")
    .trim();
  const inTok = data.usageMetadata?.promptTokenCount ?? 0;
  const outTok = data.usageMetadata?.candidatesTokenCount ?? 0;
  return { text, costUsd: estimateCost(model, inTok, outTok), model };
}

async function callOllamaDraft(
  systemPrompt: string,
  userPrompt: string,
  model: string,
  baseUrl: string
): Promise<{ text: string; costUsd: number; model: string }> {
  const resp = await fetch(`${baseUrl}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      model,
      stream: false,
      messages: [
        { role: "system", content: systemPrompt },
        { role: "user", content: userPrompt },
      ],
      options: { temperature: 0.2, num_predict: 700 },
    }),
    signal: AbortSignal.timeout(45000),
  });
  if (!resp.ok) throw new Error(`Ollama API ${resp.status}`);
  const data = (await resp.json()) as { message?: { content?: string } };
  return {
    text: (data.message?.content ?? "").trim(),
    costUsd: 0,
    model: `ollama/${model}`,
  };
}

function buildMockDraft(
  email: { from: string; subject: string; body: string },
  category: EmailCategory,
  kbAnswer: string,
  grounded: boolean,
  learnings: LearningRule[]
): string {
  const firstName = email.from.split("@")[0].split(".")[0] || "there";
  const greeting = `Hi ${firstName.charAt(0).toUpperCase() + firstName.slice(1)},`;
  const empathy =
    category === "complaint" || category === "refund"
      ? "\n\nI completely understand how frustrating this is, and I appreciate you flagging it right away."
      : "";
  const lessonHint = learnings.length > 0 ? `\n\n[Applied ${learnings.length} learned style rule(s)]` : "";
  const body = grounded
    ? `\n\nThanks for reaching out about "${email.subject}". Here is what you need:\n\n${kbAnswer}`
    : `\n\nThanks for reaching out about "${email.subject}". I'm checking this with our senior specialist so we give you an exact, verified answer rather than guessing.`;

  return `${greeting}${empathy}${body}${lessonHint}\n\nBest regards,\nAI Tech Consultant Team`;
}

export async function draftReplyForEmail(
  store: InboxStore,
  input: { id?: string; from: string; subject: string; body: string },
  provider: "auto" | "claude" | "gemini" | "ollama" | "mock" = "auto",
  knowledgeBrainUrl?: string
): Promise<EmailRecord> {
  const t0 = Date.now();
  const category = classifyEmailHeuristic(input.subject, input.body);
  const autonomyState = store.getAutonomy()[category];
  const learnings = store.getLearnings(category).slice(0, 5);

  // Always call Task 1 Knowledge Brain API for grounded product facts
  const kb = await queryKnowledgeBrain(
    `${input.subject}\n${input.body}`,
    knowledgeBrainUrl
  );

  const learningBlock = learnings.length
    ? `\nLearned Team Preferences (v${autonomyState.promptVersion}):\n` +
      learnings.map((l, i) => `${i + 1}. ${l.lesson}`).join("\n")
    : "";

  const systemPrompt =
    `You are the Inbox Agent for a software consultancy. Draft a clear, warm, concise reply ` +
    `for category="${category}". Use ONLY verified facts from the Knowledge Brain below. ` +
    `If the Knowledge Brain is not grounded, be honest that a specialist is reviewing.${learningBlock}`;

  const userPrompt =
    `Customer Email:\nFrom: ${input.from}\nSubject: ${input.subject}\nBody: ${input.body}\n\n` +
    `Knowledge Brain Answer (grounded=${kb.grounded}, confidence=${kb.confidence}):\n${kb.answer}`;

  const anthropicKey = process.env.ANTHROPIC_API_KEY?.trim() ?? "";
  const geminiKey = process.env.GEMINI_API_KEY?.trim() ?? "";
  const claudeModel = process.env.CLAUDE_PRIMARY_MODEL ?? "claude-sonnet-4-20250514";
  const geminiModel = process.env.GEMINI_COMPARE_MODEL ?? "gemini-2.5-flash";
  const ollamaUrl = (process.env.OLLAMA_BASE_URL ?? "http://localhost:11434").replace(/\/$/, "");
  const ollamaModel = process.env.OLLAMA_MODEL ?? "llama3.2";

  let aiDraft = "";
  let modelUsed = "mock-inbox";
  let costUsd = 0;

  const tryOllamaOrMock = async (): Promise<void> => {
    try {
      const res = await callOllamaDraft(systemPrompt, userPrompt, ollamaModel, ollamaUrl);
      aiDraft = res.text;
      modelUsed = res.model;
      costUsd = res.costUsd;
    } catch (err) {
      if (provider === "ollama") throw err;
      aiDraft = buildMockDraft(input, category, kb.answer, kb.grounded, learnings);
    }
  };

  if (provider !== "mock" && (provider === "claude" || provider === "auto") && anthropicKey) {
    try {
      const res = await callClaudeDraft(systemPrompt, userPrompt, claudeModel, anthropicKey);
      aiDraft = res.text;
      modelUsed = res.model;
      costUsd = res.costUsd;
    } catch (err) {
      if (provider === "claude") throw err;
      if (geminiKey) {
        try {
          const res = await callGeminiDraft(systemPrompt, userPrompt, geminiModel, geminiKey);
          aiDraft = res.text;
          modelUsed = res.model;
          costUsd = res.costUsd;
        } catch {
          await tryOllamaOrMock();
        }
      } else {
        await tryOllamaOrMock();
      }
    }
  } else if (provider !== "mock" && (provider === "gemini" || provider === "auto") && geminiKey) {
    try {
      const res = await callGeminiDraft(systemPrompt, userPrompt, geminiModel, geminiKey);
      aiDraft = res.text;
      modelUsed = res.model;
      costUsd = res.costUsd;
    } catch (err) {
      if (provider === "gemini") throw err;
      await tryOllamaOrMock();
    }
  } else if (provider === "ollama" || provider === "auto") {
    await tryOllamaOrMock();
  } else {
    aiDraft = buildMockDraft(input, category, kb.answer, kb.grounded, learnings);
  }

  // Auto-send ONLY for low-risk categories after 20 unchanged in a row AND grounded with high confidence
  const HIGH_RISK_CATEGORIES: EmailCategory[] = ["refund", "complaint", "new_project", "quote"];
  const canAutoSend =
    !HIGH_RISK_CATEGORIES.includes(category) &&
    autonomyState.autoSendEnabled &&
    kb.grounded &&
    kb.confidence >= 0.55;

  const record: EmailRecord = {
    id: input.id ?? `email-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`,
    from: input.from,
    subject: input.subject,
    body: input.body,
    receivedAt: new Date().toISOString(),
    category,
    status: canAutoSend ? "auto_sent" : "drafted",
    aiDraft,
    finalReply: canAutoSend ? aiDraft : "",
    citations: kb.citations,
    confidence: kb.confidence,
    modelUsed,
    costUsd,
    latencyMs: Date.now() - t0,
    promptVersion: autonomyState.promptVersion,
    sentAt: canAutoSend ? new Date().toISOString() : undefined,
  };

  store.upsertEmail(record);
  return record;
}

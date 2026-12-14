import { Citation } from "./types.js";

export interface KnowledgeAnswer {
  answer: string;
  grounded: boolean;
  confidence: number;
  citations: Citation[];
  needs_expert: boolean;
  expert_task_id: number | null;
}

export async function queryKnowledgeBrain(
  question: string,
  baseUrl: string = process.env.KNOWLEDGE_BRAIN_URL ?? "http://localhost:8001"
): Promise<KnowledgeAnswer> {
  try {
    const resp = await fetch(`${baseUrl}/api/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, top_k: 4 }),
      signal: AbortSignal.timeout(8000),
    });
    if (!resp.ok) {
      throw new Error(`Knowledge Brain HTTP ${resp.status}`);
    }
    return (await resp.json()) as KnowledgeAnswer;
  } catch {
    return {
      answer: "Knowledge Brain service is currently unreachable; draft requires human verification.",
      grounded: false,
      confidence: 0.0,
      citations: [],
      needs_expert: true,
      expert_task_id: null,
    };
  }
}

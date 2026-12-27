/**
 * AI layer for Smart Tutor Cloud.
 * Provider chain: Gemini (GEMINI_API_KEY / GEMINI_API_KEY_FALLBACK) → Z.AI (ZAI_API_KEY).
 * All agents call `aiComplete` with a system prompt + user prompt and get plain text back,
 * or null when no provider is configured (callers must degrade gracefully).
 */

export function isAiEnabled() {
  return Boolean(
    process.env.GEMINI_API_KEY ||
      process.env.GEMINI_API_KEY_FALLBACK ||
      process.env.ZAI_API_KEY
  );
}

export function aiProvider() {
  if (process.env.GEMINI_API_KEY || process.env.GEMINI_API_KEY_FALLBACK) return "gemini";
  if (process.env.ZAI_API_KEY) return "zai";
  return "none";
}

async function generateWithGoogle(systemPrompt, userPrompt, { temperature = 0.6, maxTokens = 2048 } = {}) {
  const keys = [process.env.GEMINI_API_KEY, process.env.GEMINI_API_KEY_FALLBACK].filter(Boolean);
  if (!keys.length) return null;
  const model = process.env.GEMINI_MODEL || "gemini-2.0-flash";

  for (const apiKey of keys) {
    try {
      const response = await fetch(
        `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent?key=${encodeURIComponent(apiKey)}`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            systemInstruction: { parts: [{ text: systemPrompt }] },
            contents: [{ role: "user", parts: [{ text: userPrompt }] }],
            generationConfig: { temperature, maxOutputTokens: maxTokens }
          })
        }
      );
      if (!response.ok) continue;
      const data = await response.json();
      const text = data?.candidates?.[0]?.content?.parts?.[0]?.text;
      if (text && text.trim()) return text.trim();
    } catch {
      continue;
    }
  }
  return null;
}

async function generateWithZai(systemPrompt, userPrompt, { temperature = 0.6, maxTokens = 2048 } = {}) {
  const key = String(process.env.ZAI_API_KEY || "").trim();
  if (!key) return null;
  try {
    const response = await fetch(
      process.env.ZAI_BASE_URL || "https://api.z.ai/api/paas/v4/chat/completions",
      {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: `Bearer ${key}` },
        body: JSON.stringify({
          model: process.env.ZAI_MODEL || "glm-4.6",
          messages: [
            { role: "system", content: systemPrompt },
            { role: "user", content: userPrompt }
          ],
          temperature,
          max_tokens: maxTokens
        })
      }
    );
    if (!response.ok) return null;
    const data = await response.json();
    const text = data?.choices?.[0]?.message?.content;
    return text && text.trim() ? text.trim() : null;
  } catch {
    return null;
  }
}

export async function aiComplete(systemPrompt, userPrompt, options = {}) {
  return (
    (await generateWithGoogle(systemPrompt, userPrompt, options)) ||
    (await generateWithZai(systemPrompt, userPrompt, options))
  );
}

/** Ask the model for JSON; parse robustly (handles ```json fences). */
export async function aiJson(systemPrompt, userPrompt, { maxTokens = 4096, temperature = 0.4 } = {}) {
  const text = await aiComplete(
    `${systemPrompt}\nأعد الإجابة بصيغة JSON صالحة فقط، دون أي نص إضافي أو علامات Markdown.`,
    userPrompt,
    { maxTokens, temperature }
  );
  if (!text) return null;
  const cleaned = text
    .replace(/^```(?:json)?\s*/i, "")
    .replace(/\s*```$/i, "")
    .trim();
  try {
    return JSON.parse(cleaned);
  } catch {
    const first = cleaned.indexOf("{");
    const last = cleaned.lastIndexOf("}");
    if (first !== -1 && last > first) {
      try {
        return JSON.parse(cleaned.slice(first, last + 1));
      } catch {
        return null;
      }
    }
    return null;
  }
}

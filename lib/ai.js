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

function redactProviderMessage(message, secrets) {
  let value = String(message || "Unknown provider error");
  for (const secret of secrets.filter(Boolean)) value = value.split(secret).join("[REDACTED]");
  return value.replace(/Bearer\s+\S+/gi, "Bearer [REDACTED]").slice(0, 240);
}
async function providerError(response, secrets) {
  let message = "HTTP " + response.status + " " + (response.statusText || "");
  try {
    const body = await response.json();
    const detail = body && body.error && body.error.message || body && body.message;
    if (detail) message = redactProviderMessage(detail, secrets);
  } catch {}
  return message;
}
function parseDiagnosticJson(text) {
  if (!text) return null;
  const clean = String(text).replace(/^```(?:json)?\s*/i, "").replace(/\s*```$/i, "").trim();
  try { return JSON.parse(clean); } catch {
    const first = clean.indexOf("{");
    const last = clean.lastIndexOf("}");
    if (first >= 0 && last > first) {
      try { return JSON.parse(clean.slice(first, last + 1)); } catch {}
    }
    return null;
  }
}
export async function aiJsonWithDiagnostics(systemPrompt, userPrompt, options = {}) {
  const prompt = systemPrompt + "\nأعد الإجابة بصيغة JSON صالحة فقط دون نص إضافي.";
  const attempts = [];
  const google = [
    { name: "GEMINI_API_KEY", key: process.env.GEMINI_API_KEY },
    { name: "GEMINI_API_KEY_FALLBACK", key: process.env.GEMINI_API_KEY_FALLBACK }
  ].filter((item) => item.key);
  const model = process.env.GEMINI_MODEL || "gemini-2.0-flash";
  for (const item of google) {
    try {
      const response = await fetch("https://generativelanguage.googleapis.com/v1beta/models/" + encodeURIComponent(model) + ":generateContent?key=" + encodeURIComponent(item.key), {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          systemInstruction: { parts: [{ text: prompt }] },
          contents: [{ role: "user", parts: [{ text: userPrompt }] }],
          generationConfig: { temperature: options.temperature || 0.4, maxOutputTokens: options.maxTokens || 4096 }
        })
      });
      if (!response.ok) {
        attempts.push({ provider: item.name, model, status: response.status, error: await providerError(response, google.map((x) => x.key)) });
        continue;
      }
      const data = await response.json();
      const parts = data && data.candidates && data.candidates[0] && data.candidates[0].content && data.candidates[0].content.parts;
      const raw = parts && parts.map((part) => part.text || "").join("");
      const value = parseDiagnosticJson(raw);
      if (value !== null) {
        attempts.push({ provider: item.name, model, status: "success" });
        return { value, attempts };
      }
      attempts.push({ provider: item.name, model, status: "invalid_json", error: "Empty or invalid JSON response" });
    } catch (error) {
      attempts.push({ provider: item.name, model, status: "network_error", error: redactProviderMessage(error && error.message, google.map((x) => x.key)) });
    }
  }
  const key = String(process.env.ZAI_API_KEY || "").trim();
  if (key) {
    const zaiModel = process.env.ZAI_MODEL || "glm-4.6";
    try {
      const response = await fetch(process.env.ZAI_BASE_URL || "https://api.z.ai/api/paas/v4/chat/completions", {
        method: "POST",
        headers: { "Content-Type": "application/json", Authorization: "Bearer " + key },
        body: JSON.stringify({
          model: zaiModel,
          messages: [{ role: "system", content: prompt }, { role: "user", content: userPrompt }],
          temperature: options.temperature || 0.4,
          max_tokens: options.maxTokens || 4096
        })
      });
      if (!response.ok) {
        attempts.push({ provider: "ZAI_API_KEY", model: zaiModel, status: response.status, error: await providerError(response, [key]) });
      } else {
        const data = await response.json();
        const content = data && data.choices && data.choices[0] && data.choices[0].message && data.choices[0].message.content;
        const raw = Array.isArray(content) ? content.map((part) => part.text || "").join("") : String(content || "");
        const value = parseDiagnosticJson(raw);
        if (value !== null) {
          attempts.push({ provider: "ZAI_API_KEY", model: zaiModel, status: "success" });
          return { value, attempts };
        }
        attempts.push({ provider: "ZAI_API_KEY", model: zaiModel, status: "invalid_json", error: "Empty or invalid JSON response" });
      }
    } catch (error) {
      attempts.push({ provider: "ZAI_API_KEY", model: zaiModel, status: "network_error", error: redactProviderMessage(error && error.message, [key]) });
    }
  }
  return { value: null, attempts };
}

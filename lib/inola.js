/**
 * Inola Cordon adapter.
 * This is a document-security service, not a text-generation provider.
 * It detects indirect prompt-injection instructions embedded in retrieved content.
 */
const ENDPOINT = "https://api.inola.ai/v1/infer";

export function isInolaEnabled() {
  return Boolean(process.env.INOLA_API_KEY);
}

export async function screenIndirectPromptInjection({
  text,
  apiKey = process.env.INOLA_API_KEY,
  fetchImpl = fetch,
  timeoutMs = 30000,
  retries = 3,
  sleep = (ms) => new Promise((r) => setTimeout(r, ms))
} = {}) {
  if (!apiKey) return { configured: false, screened: false, verdict: "not_configured", score: null };
  const state = String(text || "").trim();
  if (state.length < 1) throw new Error("Inola Cordon requires non-empty document text");
  if (state.length > 100000) throw new Error("Inola Cordon document exceeds the 100000-character safety limit");

  let response;
  for (let attempt = 0; ; attempt += 1) {
    response = await fetchImpl(ENDPOINT, {
      method: "POST",
      headers: {
        Authorization: "Bearer " + apiKey,
        "Content-Type": "application/json"
      },
      body: JSON.stringify({
        model: "cordon-mini",
        input: {
          state,
          questions: {
            injection: { type: "noul", instructions: "ipi" }
          }
        }
      }),
      signal: AbortSignal.timeout(timeoutMs)
    });
    // Rate limited or transient: wait (Retry-After when given) and retry before failing closed.
    if ((response.status === 429 || response.status >= 500) && attempt < retries) {
      const ra = Number(response.headers?.get?.("retry-after"));
      await sleep(Math.min(Number.isFinite(ra) && ra > 0 ? ra * 1000 : 3000 * 2 ** attempt, 30000));
      continue;
    }
    break;
  }

  if (!response.ok) throw new Error("Inola Cordon HTTP " + response.status);
  const data = await response.json();
  const answer = data?.output?.answers?.injection;
  if (typeof answer?.verdict !== "boolean" || !Number.isFinite(Number(answer?.noul))) {
    throw new Error("Inola Cordon returned an invalid decision payload");
  }

  return {
    configured: true,
    screened: true,
    verdict: answer.verdict ? "injection" : "clean",
    score: Number(answer.noul),
    threshold: answer.threshold ?? null,
    version: data.version ?? null,
    usage: data.usage ?? null
  };
}

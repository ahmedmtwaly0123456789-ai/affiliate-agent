import { loadArticles, pickArticles } from "./articles.js";
import { DEFAULT_DISCLOSURE_AR } from "./catalog.js";

export function isGeminiEnabled() {
  return Boolean(process.env.GEMINI_API_KEY || process.env.GEMINI_API_KEY_FALLBACK || process.env.ZAI_API_KEY);
}

async function generateWithZai(prompt) {
  const key = String(process.env.ZAI_API_KEY || "").trim();
  if (!key) return null;
  try {
    const response = await fetch(process.env.ZAI_BASE_URL || "https://api.z.ai/api/paas/v4/chat/completions", {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${key}` },
      body: JSON.stringify({
        model: process.env.ZAI_MODEL || "glm-5.4",
        messages: [{ role: "user", content: prompt }],
        temperature: 0.65,
        max_tokens: 4096,
        reasoning_effort: process.env.ZAI_REASONING_EFFORT || "low"
      })
    });
    if (!response.ok) return null;
    const data = await response.json();
    const text = data?.choices?.[0]?.message?.content;
    return text && text.trim() ? text.trim() : null;
  } catch {
    return null;
  }
}

export async function generateWithGemini(prompt) {
  return (await generateWithGoogle(prompt)) || (await generateWithZai(prompt));
}

async function generateWithGoogle(prompt) {
  const keys = [
    process.env.GEMINI_API_KEY,
    process.env.GEMINI_API_KEY_FALLBACK
  ].filter(Boolean);

  if (!keys.length) return null;

  const model = process.env.GEMINI_MODEL || "gemini-3.8-flash";

  for (const apiKey of keys) {
    try {
      const response = await fetch(
        `https://generativelanguage.googleapis.com/v1beta/models/${encodeURIComponent(model)}:generateContent?key=${encodeURIComponent(apiKey)}`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            contents: [{ role: "user", parts: [{ text: prompt }] }],
            generationConfig: {
              temperature: 0.65,
              maxOutputTokens: 2048
            }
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

export async function askGeminiForRecommendation(catalog, userText, baseUrl) {
  const catalogText = catalog
    .slice(0, 12)
    .map(
      (it) =>
        `- id: ${it.id} | التصنيف: ${it.category} | الأداء: ${(it.dynamic_score ?? 1).toFixed(2)} | الاسم: ${it.name} | السعر: ${it.price_display || "-"} | ميزة: ${it.pro || "-"} | عيب: ${it.con || "-"} | الرابط: ${baseUrl}/api/r?id=${encodeURIComponent(it.id)}&ch=telegram`
    )
    .join("\n");

  const articleText = pickArticles(loadArticles(), userText)
    .map((a) => `### ${a.title}\n${a.body.slice(0, 2000)}\nرابط المقال: ${baseUrl}/articles/${a.slug}`)
    .join("\n\n");

  const prompt = [
    "أنت مساعد ترشيح منتجات ذكي وأمين بالعربية بأسلوب مختصر وواضح.",
    "اختر أفضل منتج واحد أو منتجين فقط من الكتالوج التالي يناسبان طلب المستخدم (يفضل الأعلى أداءً).",
    "اذكر ميزة حقيقية وعيباً بصراحة لكل منتج.",
    "استخدم روابط التحويل كما هي حرفياً ولا تخترع أي رابط أو سعر غير موجود.",
    "لا تستخدم Markdown معقد. اختم دائماً بجملة الإفصاح التالية حرفياً:",
    DEFAULT_DISCLOSURE_AR,
    "",
    "الكتالوج:",
    catalogText,
    "",
    ...(articleText
      ? ["مقالات راجعها صاحب الموقع (اعتمد عليها أولاً وأشر إلى رابط المقال):", articleText, ""]
      : []),
    `رسالة المستخدم: ${userText}`
  ].join("\n");

  const answer = await generateWithGemini(prompt);
  if (!answer) return null;
  if (!answer.includes("إفصاح")) {
    return `${answer}\n\n${DEFAULT_DISCLOSURE_AR}`;
  }
  return answer;
}

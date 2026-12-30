/**
 * Lesson-index skeleton from an elfahras.com index page (no AI). Heuristic parser, written WITHOUT
 * access to the real markup: it reads headings that mention a term ("الفصل الدراسي ...") and the
 * links under /lessons/<slug>, in document order. Verify the counts it prints before relying on it.
 */
const decode = (s) => String(s).replace(/<[^>]+>/g, " ").replace(/&nbsp;/g, " ").replace(/&amp;/g, "&")
  .replace(/&quot;/g, '"').replace(/&#0?39;/g, "'").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/\s+/g, " ").trim();

export function parseLessonIndex(html) {
  const body = String(html || "").replace(/<script[\s\S]*?<\/script>/gi, "").replace(/<style[\s\S]*?<\/style>/gi, "");
  const tokenRe = /<h[1-4][^>]*>([\s\S]*?)<\/h[1-4]>|<a\b[^>]*href="([^"]*\/lessons\/[^"#?]+[^"]*)"[^>]*>([\s\S]*?)<\/a>/gi;
  const out = [];
  const seen = new Set();
  let term = "";
  for (const m of body.matchAll(tokenRe)) {
    if (m[1] !== undefined) {
      const h = decode(m[1]);
      if (/الفصل الدراسي|الترم/.test(h)) term = h;
      continue;
    }
    const title = decode(m[3]).replace(/^\d+\s*[-–.:]?\s*/, "").replace(/\s*(عرض المحتوى.*|اقرأ المزيد.*)$/, "").trim();
    const href = m[2];
    if (!title || title.length < 4 || /^(عرض|المزيد|الرئيسية)/.test(title) || seen.has(href)) continue;
    seen.add(href);
    out.push({ term: term || "الفصل الدراسي", title, href });
  }
  return out;
}

/** rows for docs/curriculum-template.csv (skeleton: lessons only, questions to be filled by hand). */
export function skeletonRows(lessons, { subjectId, subject, grade, track = "general" }) {
  return lessons.map((l) => ({ subject_id: subjectId, subject, grade, track, unit: l.term, lesson: l.title, summary: "", content: "", skills: "", q_prompt: "", q_options: "", q_answer: "", q_difficulty: "", q_explanation: "" }));
}

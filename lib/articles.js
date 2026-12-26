import fs from "node:fs";
import path from "node:path";

const REVIEW_MARKER = "[[اكتب رأيك وتجربتك هنا ثم احذف هذا السطر]]";

export function loadArticles(dir = path.join(process.cwd(), "content/articles")) {
  try {
    return fs
      .readdirSync(dir)
      .filter((name) => name.endsWith(".md"))
      .map((name) => {
        const raw = fs.readFileSync(path.join(dir, name), "utf8").replace(/\r\n/g, "\n");
        const match = raw.match(/^---\n([\s\S]*?)\n---\n([\s\S]*)$/);
        if (!match || match[2].includes(REVIEW_MARKER)) return null;
        const title = match[1].match(/^title:\s*(.+)$/m)?.[1]?.trim() || "";
        return { slug: name.slice(0, -3), title, body: match[2].trim() };
      })
      .filter(Boolean);
  } catch {
    return [];
  }
}

export function pickArticles(articles, question, limit = 2) {
  const words = String(question || "").toLowerCase().split(/[\s؟?.,،!]+/).filter((w) => w.length >= 3);
  return articles
    .map((article) => {
      const text = `${article.title} ${article.body}`.toLowerCase();
      return { article, score: words.filter((w) => text.includes(w)).length };
    })
    .filter((x) => x.score > 0)
    .sort((a, b) => b.score - a.score)
    .slice(0, limit)
    .map((x) => x.article);
}

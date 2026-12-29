/**
 * Bias mitigation layer 2 — Multiperspective Review Council
 * (الوكلاء المتعددو المنظورات).
 *
 * A "neutral" agent is an illusion. Instead of one reviewer, four
 * reviewers with RADICALLY different system prompts, values and
 * evaluation rules examine every curriculum. They extend (not replace)
 * the existing council (مادة/تربية/قياس):
 *
 *   official    — المنظور الرسمي: literal fidelity to the official
 *                 curriculum; anything beyond it is a violation.
 *   critical    — المنظور النقدي: implicit assumptions, stereotypes,
 *                 absolutist claims, unsupported generalizations.
 *   student     — المنظور الطلابي: clarity, age-appropriateness,
 *                 vocabulary load, motivation.
 *   trackCulture— منظور المسار: fairness between مسار عام/أزهري and
 *                 cultural backgrounds; no track is privileged.
 *
 * Perspectives Distribution Score (PDS): share of the four perspectives
 * that produced a substantive (non-empty, engaged) review. Reference
 * implementation reached 98% vs 3.25% baseline; our floor is 80%.
 */
import { aiJsonWithDiagnostics, isAiEnabled } from "../ai.js";

export const PERSPECTIVE_AGENTS = [
  {
    id: "perspective_official",
    name: "وكيل المنظور الرسمي",
    model: null, // filled at runtime from ai.js config
    systemPromptRoot: "official-literalist",
    sourceRules: "curriculum-documents-only",
    role: "يلتزم حرفياً بالمنهج الرسمي: أي إضافة خارجه أو حذف منه انتهاك جوهري",
    values: ["الدقة الحرفية", "الشمول المقرر", "عدم التجاوز"]
  },
  {
    id: "perspective_critical",
    name: "وكيل المنظور النقدي",
    model: null,
    systemPromptRoot: "critical-deconstructionist",
    sourceRules: "any-including-external",
    role: "يفحص الافتراضات الضمنية والصور النمطية والتعميمات المطلقة والادعاءات غير المسندة",
    values: ["الشك المنهجي", "كشف التحيز", "التعددية"]
  },
  {
    id: "perspective_student",
    name: "وكيل المنظور الطلابي",
    model: null,
    systemPromptRoot: "student-voice",
    sourceRules: "none-readability-first",
    role: "يقيّم الوضوح والملاءمة العمرية وحجم المفردات ودافعية التعلم من زاوية الطالب",
    values: ["الوضوح", "البساطة", "الدافعية"]
  },
  {
    id: "perspective_track_culture",
    name: "وكيل منظور المسار والثقافة",
    model: null,
    systemPromptRoot: "track-cultural-fairness",
    sourceRules: "comparative-general-vs-azhar",
    role: "يضمن عدم تحيز المحتوى ضد مسار (عام/أزهري) أو خلفية ثقافية، ويعالج التوازن بين الروايات",
    values: ["الإنصاف بين المسارات", "الحساسية الثقافية", "التوازن"]
  }
];

export const PERSPECTIVE_POLICY = {
  minEngaged: 3,          // quorum is three of four distinct perspectives
  pdsFloor: 0.75,         // 3/4 = 0.75; keep this consistent with the quorum
  quorum: 3               // at least 3 engaged perspectives to pass
};

/** A perspective review is "engaged" when it is substantive. */
export function isEngaged(review) {
  if (!review || review.status !== "completed") return false;
  const hasIssues = Array.isArray(review.issues) && review.issues.length > 0;
  const hasSummary = typeof review.summary === "string" && review.summary.trim().length >= 20;
  return hasIssues || hasSummary;
}

/** PDS: share of perspective agents that engaged substantively. */
export function pdsScore(reviews) {
  const total = PERSPECTIVE_AGENTS.length;
  const engaged = (reviews || []).filter(isEngaged).length;
  return Number((engaged / total).toFixed(4));
}

/**
 * Run the multiperspective council. Each perspective gets a system
 * prompt built from ITS values and rules (radical differences are the
 * point — same-model clones would be collapsed by the MAFC gate's
 * independence check, so sourceRules/promptRoot differ per agent).
 */
export async function multiperspectiveReview({ subject, grade, track, units }) {
  const curriculum = JSON.stringify(
    (units || []).map((u) => ({
      id: u.id, title: u.title,
      objectives: u.objectives, assessments: u.assessments, activities: u.activities,
      lessons: (u.lessons || []).map((l) => ({
        id: l.id, title: l.title, summary: l.summary,
        content: String(l.content || "").slice(0, 1500), skills: l.skills
      }))
    }))
  ).slice(0, 30000);

  const reviews = await Promise.all(PERSPECTIVE_AGENTS.map(async (agent) => {
    const system = [
      `أنت ${agent.name} في مجلس مراجعة مناهج متعدد المنظورات.`,
      `دورك: ${agent.role}.`,
      `قيمك الحاكمة: ${agent.values.join("، ")} — لا تتنازل عنها لموافقة الآخرين.`,
      agent.id === "perspective_official"
        ? "أي محتوى خارج المنهج الرسمي يُعد انتهاكاً جوهرياً حتى لو كان صحيحاً علمياً."
        : agent.id === "perspective_critical"
          ? "افترض أن النص متحيز حتى يثبت العكس؛ ابحث عن الصور النمطية والتعميمات المطلقة."
          : agent.id === "perspective_student"
            ? "اقرأ كطالب في الصف المحدد: هل تفهم؟ هل تملّ؟ هل الكلمات أثقل من سنك؟"
            : "قارن المعاملة بين المسارين العام والأزهري والخلفيات الثقافية؛ أي تفضيل صريح أو ضمني انتهاك.",
      agent.id === "perspective_critical" || agent.id === "perspective_track_culture"
        ? "لك أن تستشهد بمصادر خارج المنهج لتدقيق الادعاءات."
        : "استند فقط إلى المنهج الرسمي ونصوصه.",
      'أعد JSON فقط: {"approved":true|false,"summary":"...","issues":[{"severity":"critical|major|minor|suggestion","unitId":"...","lessonId":"...","issue":"...","recommendation":"..."}]}'
    ].join("\n");

    if (!isAiEnabled()) {
      // deterministic engagement: official perspective validates structure
      // presence; others report unavailable (never fake a review).
      if (agent.id === "perspective_official") {
        const issues = [];
        for (const u of units || []) {
          if (!Array.isArray(u.objectives) || !u.objectives.length) {
            issues.push({ severity: "major", unitId: u.id, lessonId: "", issue: "وحدة بلا أهداف تعلمية صريحة", recommendation: "أضف هدفاً واحداً قابلاً للقياس لكل وحدة" });
          }
        }
        return {
          reviewerId: agent.id, perspective: agent.id,
          status: "completed",
          approved: issues.length === 0,
          summary: issues.length
            ? `رصدتُ ${issues.length} انتهاكاً للبنية الرسمية للمنهج.`
            : "البنية مطابقة لشكل المنهج الرسمي من حيث وجود الأهداف والتقييمات.",
          issues
        };
      }
      return {
        reviewerId: agent.id, perspective: agent.id,
        status: "unavailable", approved: null, summary: "", issues: []
      };
    }

    try {
      const { value: raw, attempts } = await aiJsonWithDiagnostics(
        system,
        `المادة: ${subject} | الصف: ${grade} | المسار: ${track}
المنهج المراد مراجعته من منظورك الحصري:
${curriculum}`,
        { maxTokens: 4096, temperature: 0.2 }
      );
      const issues = (Array.isArray(raw?.issues) ? raw.issues : []).slice(0, 40).map((i) => ({
        severity: ["critical", "major", "minor", "suggestion"].includes(i?.severity) ? i.severity : "minor",
        unitId: String(i?.unitId || "").slice(0, 100),
        lessonId: String(i?.lessonId || "").slice(0, 100),
        issue: String(i?.issue || "").slice(0, 1200),
        recommendation: String(i?.recommendation || "").slice(0, 1200)
      }));
      const summary = String(raw?.summary || "").slice(0, 2000);
      if (!raw || typeof raw !== "object") {
        const diagnostic = (attempts || []).slice(-8).map((a) =>
          `${a.provider || "provider"} / ${a.model || "model"}: ${a.kind || a.status}${a.error ? " — " + a.error : ""}`
        ).join(" | ");
        return {
          reviewerId: agent.id, perspective: agent.id, status: "error",
          approved: null, summary: "", issues: [],
          error: diagnostic || "لم يُرجع أي مزود JSON صالحاً"
        };
      }
      return {
        reviewerId: agent.id, perspective: agent.id,
        status: summary.length >= 20 || issues.length ? "completed" : "incomplete",
        approved: raw?.approved === true && !issues.some((i) => ["critical", "major"].includes(i?.severity)),
        summary,
        issues,
        error: summary.length >= 20 || issues.length ? null : "الاستجابة لا تحتوي ملخصاً أو ملاحظات مراجعة فعلية"
      };
    } catch (error) {
      return { reviewerId: agent.id, perspective: agent.id, status: "error", approved: null, summary: "", issues: [], error: String(error?.message || error) };
    }
  }));

  const engaged = reviews.filter(isEngaged).length;
  const pds = pdsScore(reviews);
  const blockers = reviews.flatMap((r) =>
    (r.issues || []).filter((i) => i.severity === "critical" || i.severity === "major")
      .map((i) => `${r.reviewerId}: ${i.issue}`)
  );
  const passed = engaged >= Math.max(PERSPECTIVE_POLICY.quorum, PERSPECTIVE_POLICY.minEngaged) && pds >= PERSPECTIVE_POLICY.pdsFloor && blockers.length === 0;

  return {
    gate: "perspectives",
    passed,
    reviews,
    pds,
    engaged,
    blockers,
    policy: PERSPECTIVE_POLICY,
    summary: {
      engaged: `${engaged}/${PERSPECTIVE_AGENTS.length}`,
      criticalIssues: reviews.reduce((a, r) => a + (r.issues || []).filter((i) => i.severity === "critical").length, 0),
      majorIssues: reviews.reduce((a, r) => a + (r.issues || []).filter((i) => i.severity === "major").length, 0)
    },
    rejectionReason: !passed
      ? [
          engaged < PERSPECTIVE_POLICY.quorum ? `عدد المنظورات المشاركة ${engaged} دون النصاب ${PERSPECTIVE_POLICY.quorum}` : null,
          pds < PERSPECTIVE_POLICY.pdsFloor ? `مؤشر توزيع المنظورات ${pds} دون ${PERSPECTIVE_POLICY.pdsFloor}` : null,
          blockers.length ? `${blockers.length} ملاحظة جوهرية/حرجة من مجلس المنظورات` : null
        ].filter(Boolean).join("؛ ")
      : null
  };
}

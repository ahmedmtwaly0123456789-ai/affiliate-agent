/**
 * Smart Tutor curriculum maintenance agent.
 * It proposes evidence-backed edits only; live curricula change only after
 * an authenticated human approval through approveMaintenanceProposal().
 */
import { createHash, randomUUID } from "node:crypto";
import { aiJson } from "./ai.js";
import { getSubject, setDbCurricula } from "./curriculum.js";
import { fetchPageText } from "./websearch.js";
import { loadStoredSources, storeCurriculum, loadCurriculaFromDb } from "./curriculum-store.js";
import { databaseQuery, getDatabaseUrl } from "./database.js";
import { recordAgentRun } from "./repository.js";

const hash = (value) => createHash("sha256").update(JSON.stringify(value)).digest("hex");
const host = (url) => {
  try { return new URL(url).hostname.replace(/^www\./, "").toLowerCase(); }
  catch { return ""; }
};

function flattenLessons(curriculum) {
  return (curriculum.units || []).flatMap(unit =>
    (unit.lessons || []).map(lesson => ({ ...lesson, unitId: unit.id, unitTitle: unit.title }))
  );
}

async function refreshSources(subjectId) {
  const stored = await loadStoredSources(subjectId, { maxAgeDays: 365 });
  const pages = [];
  for (const source of stored.slice(0, 10)) {
    try {
      const fresh = await fetchPageText(source.url);
      if (fresh?.text && fresh.text.length >= 500) {
        pages.push({
          url: source.url,
          title: fresh.title || source.title || source.url,
          trust: source.trust,
          text: fresh.text
        });
      }
    } catch {
      // Unreachable sources are not evidence for a maintenance change.
    }
  }
  return pages;
}

export function validateMaintenanceChanges(changes, lessons, pages) {
  const lessonById = new Map(lessons.map(lesson => [lesson.id, lesson]));
  const pageByUrl = new Map(pages.map(page => [page.url, page]));
  const accepted = [];
  const rejected = [];

  for (const change of (Array.isArray(changes) ? changes : []).slice(0, 20)) {
    const lesson = lessonById.get(String(change?.lessonId || ""));
    if (!lesson) {
      rejected.push({ lessonId: change?.lessonId || null, reason: "unknown_lesson" });
      continue;
    }
    const evidence = [];
    const seenHosts = new Set();
    for (const item of Array.isArray(change.evidence) ? change.evidence : []) {
      const page = pageByUrl.get(String(item?.url || ""));
      const quote = String(item?.quote || "").trim();
      const domain = host(item?.url);
      if (!page || !domain || seenHosts.has(domain) || quote.length < 30 || !page.text.includes(quote)) continue;
      seenHosts.add(domain);
      evidence.push({ url: page.url, title: page.title, domain, quote });
    }
    if (evidence.length < 2) {
      rejected.push({ lessonId: lesson.id, reason: "two_independent_verbatim_quotes_required" });
      continue;
    }
    const updated = change.updatedLesson || {};
    const title = String(updated.title || "").trim();
    const summary = String(updated.summary || "").trim();
    const content = String(updated.content || "").trim();
    if (!title || !summary || content.length < 80 || content.length > 12000) {
      rejected.push({ lessonId: lesson.id, reason: "invalid_proposed_lesson_shape" });
      continue;
    }
    const { unitId, unitTitle, ...baseLesson } = lesson;
    accepted.push({
      lessonId: lesson.id,
      rationale: String(change.rationale || "").slice(0, 1200),
      updatedLesson: {
        ...baseLesson,
        title,
        summary,
        content,
        skills: Array.isArray(updated.skills) ? updated.skills.map(String).slice(0, 30) : lesson.skills || [],
        prerequisites: Array.isArray(updated.prerequisites) ? updated.prerequisites.map(String).slice(0, 20) : lesson.prerequisites || []
      },
      evidence
    });
  }
  return { accepted, rejected };
}

export async function proposeCurriculumMaintenance({ subjectId } = {}) {
  const started = Date.now();
  if (!subjectId) throw new Error("subjectId مطلوب");
  if (!getDatabaseUrl()) throw new Error("تحديث المناهج يحتاج قاعدة Neon دائمة؛ لم يتم إنشاء اقتراح مؤقت غير محفوظ");
  const curriculum = getSubject(subjectId);
  if (!curriculum) throw new Error("المنهج المطلوب غير موجود");
  const pages = await refreshSources(curriculum.id);
  if (pages.length < 2 || new Set(pages.map(p => host(p.url))).size < 2) {
    throw new Error("لا توجد صفحتان حديثتان على الأقل من نطاقين مستقلين؛ تم إيقاف الصيانة");
  }

  const lessons = flattenLessons(curriculum);
  const compactCurriculum = lessons.map(lesson => ({
    id: lesson.id,
    unit: lesson.unitTitle,
    title: lesson.title,
    summary: lesson.summary || "",
    content: String(lesson.content || "").slice(0, 1200),
    skills: lesson.skills || []
  }));
  const sourceBundle = pages.map((page, index) => ({
    sourceId: index + 1,
    url: page.url,
    title: page.title,
    domain: host(page.url),
    text: page.text.slice(0, 4500)
  }));

  const draft = await aiJson(
    "أنت وكيل صيانة مناهج تعليمية. مهمتك اقتراح تحسينات موثقة فقط، لا اختراع حقائق ولا حذف دروس.",
    [
      "قارن المنهج الحالي بالمصادر الحديثة المرفقة.",
      "اقترح تحديثات للدروس الموجودة فقط. لا تضف دروساً جديدة ولا تحذف أي درس.",
      "لا تقترح تغييراً لمجرد إعادة الصياغة. ركز على معلومة أصبحت قديمة أو خطأ أو نقص تعليمي واضح.",
      "لكل تغيير أرفق اقتباسين حرفيين متصلين، كل منهما 30 حرفاً على الأقل، من مصدرين مختلفين بنطاقين مختلفين.",
      "يجب أن يطابق كل اقتباس نص المصدر حرفياً. لا تخترع اقتباسات أو روابط.",
      "إذا لم توجد أدلة كافية، أعد changes فارغة.",
      "أعد JSON فقط: {changes:[{lessonId,rationale,updatedLesson:{title,summary,content,skills,prerequisites},evidence:[{url,quote},{url,quote}]}]}",
      "المنهج الحالي:",
      JSON.stringify(compactCurriculum),
      "المصادر الحديثة:",
      JSON.stringify(sourceBundle)
    ].join("\n"),
    { maxTokens: 8192, temperature: 0.15, timeoutMs: 90000 }
  );
  if (!draft || !Array.isArray(draft.changes)) {
    throw new Error("تعذر إنشاء اقتراح صيانة بصيغة صحيحة؛ لم يتم تعديل المنهج");
  }

  const { accepted, rejected } = validateMaintenanceChanges(draft.changes, lessons, pages);
  if (accepted.length === 0) {
    const result = {
      proposalId: null,
      subjectId: curriculum.id,
      changes: [],
      rejected,
      sourceCount: pages.length,
      status: "no_changes"
    };
    await recordAgentRun("curriculum_maintenance", { subjectId: curriculum.id }, {
      acceptedChanges: 0,
      rejectedChanges: rejected.length,
      sources: pages.length
    }, "no_changes", Date.now() - started);
    return result;
  }
  const proposalId = randomUUID();
  const proposal = {
    proposalId,
    subjectId: curriculum.id,
    baseHash: hash(curriculum),
    changes: accepted,
    rejected,
    sourceCount: pages.length,
    sourceDomains: [...new Set(pages.map(p => host(p.url)))],
    status: "pending_review",
    createdAt: new Date().toISOString()
  };

  await databaseQuery(
    "INSERT INTO curriculum_maintenance_proposals (id, subject_id, base_hash, status, proposal) VALUES ($1,$2,$3,'pending_review',$4::jsonb)",
    [proposalId, curriculum.id, proposal.baseHash, JSON.stringify(proposal)]
  );
  await recordAgentRun("curriculum_maintenance", { subjectId: curriculum.id }, {
    proposalId, acceptedChanges: accepted.length, rejectedChanges: rejected.length, sources: pages.length
  }, "proposal_created", Date.now() - started);
  return proposal;
}

export async function approveMaintenanceProposal({ proposalId, reviewerNotes = "" } = {}) {
  if (!getDatabaseUrl()) throw new Error("لا يمكن اعتماد اقتراح دون قاعدة بيانات دائمة");
  const row = await databaseQuery(
    "SELECT id, subject_id, base_hash, status, proposal FROM curriculum_maintenance_proposals WHERE id=$1",
    [proposalId]
  );
  const saved = row.rows?.[0];
  if (!saved) throw new Error("اقتراح الصيانة غير موجود");
  if (saved.status !== "pending_review") throw new Error("الاقتراح ليس في حالة انتظار المراجعة");

  const currentRows = await loadCurriculaFromDb();
  setDbCurricula(currentRows);
  const curriculum = getSubject(saved.subject_id);
  if (!curriculum || hash(curriculum) !== saved.base_hash) {
    await databaseQuery(
      "UPDATE curriculum_maintenance_proposals SET status='stale', reviewed_at=NOW(), reviewer_notes=$2 WHERE id=$1 AND status='pending_review'",
      [proposalId, "تغير المنهج منذ إنشاء الاقتراح؛ يلزم إنشاء اقتراح جديد."]
    );
    throw new Error("المنهج تغير منذ إنشاء الاقتراح؛ رُفض التطبيق لمنع الكتابة فوق تحديث أحدث");
  }

  const savedProposal = typeof saved.proposal === "string" ? JSON.parse(saved.proposal) : saved.proposal;
  if (!Array.isArray(savedProposal?.changes) || savedProposal.changes.length === 0) {
    throw new Error("لا يحتوي الاقتراح على تغييرات موثقة قابلة للاعتماد");
  }
  const claim = await databaseQuery(
    "UPDATE curriculum_maintenance_proposals SET status='applying' WHERE id=$1 AND status='pending_review' RETURNING id",
    [proposalId]
  );
  if (!claim.rows?.length) throw new Error("تمت معالجة الاقتراح بالفعل");

  try {
    const proposal = savedProposal;
    const updated = structuredClone(curriculum);
    for (const change of proposal.changes || []) {
      for (const unit of updated.units || []) {
        const index = (unit.lessons || []).findIndex(lesson => lesson.id === change.lessonId);
        if (index >= 0) {
          unit.lessons[index] = {
            ...unit.lessons[index],
            ...change.updatedLesson,
            maintenanceEvidence: change.evidence,
            maintenanceUpdatedAt: new Date().toISOString()
          };
        }
      }
    }
    updated.provenance = {
      ...(updated.provenance || {}),
      maintenance: {
        proposalId,
        appliedAt: new Date().toISOString(),
        reviewerNotes: String(reviewerNotes).slice(0, 2000),
        changedLessons: (proposal.changes || []).map(change => change.lessonId)
      }
    };
    await storeCurriculum(updated);
    await databaseQuery(
      "UPDATE curriculum_maintenance_proposals SET status='approved', reviewed_at=NOW(), reviewer_notes=$2 WHERE id=$1",
      [proposalId, String(reviewerNotes).slice(0, 2000)]
    );
    // Cache refresh and audit logging are best-effort after the database commit.
    try { setDbCurricula(await loadCurriculaFromDb()); } catch { /* next request reloads the database */ }
    await recordAgentRun("curriculum_maintenance", { subjectId: saved.subject_id, proposalId }, {
      changedLessons: (proposal.changes || []).map(change => change.lessonId)
    }, "approved", 0).catch(() => {});
    return { proposalId, status: "approved", changedLessons: (proposal.changes || []).length };
  } catch (error) {
    await databaseQuery(
      "UPDATE curriculum_maintenance_proposals SET status='failed', reviewed_at=NOW(), reviewer_notes=$2 WHERE id=$1",
      [proposalId, String(error?.message || error).slice(0, 2000)]
    ).catch(() => {});
    throw error;
  }
}

export async function rejectMaintenanceProposal({ proposalId, reviewerNotes = "" } = {}) {
  if (!getDatabaseUrl()) throw new Error("لا يمكن تسجيل المراجعة دون قاعدة بيانات دائمة");
  const result = await databaseQuery(
    "UPDATE curriculum_maintenance_proposals SET status='rejected', reviewed_at=NOW(), reviewer_notes=$2 WHERE id=$1 AND status='pending_review' RETURNING id",
    [proposalId, String(reviewerNotes).slice(0, 2000)]
  );
  if (!result.rows?.length) throw new Error("الاقتراح غير موجود أو تمت مراجعته بالفعل");
  return { proposalId, status: "rejected" };
}

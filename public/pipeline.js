/* Smart Tutor Cloud — curriculum pipeline UI (the critical stage) */
"use strict";

const $ = (s) => document.querySelector(s);
let adminKey = localStorage.getItem("st_admin") || "";
let curriculumMap = null;

function toast(msg, ms = 3000) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(t._timer);
  t._timer = setTimeout(() => t.classList.remove("show"), ms);
}

async function api(path, opts = {}) {
  const headers = { "Content-Type": "application/json" };
  if (adminKey) headers.Authorization = `Bearer ${adminKey}`;
  const res = await fetch(`/api/${path}`, { headers, ...opts, body: opts.body ? JSON.stringify(opts.body) : undefined });
  const data = await res.json().catch(() => ({ ok: false, error: "استجابة غير صالحة" }));
  if (res.status === 401) throw new Error("غير مصرح — أدخل ADMIN_SECRET الصحيح");
  // pipeline/run returns ok:false with a structured report (reason/steps) —
  // not a transport error; hand it back to the caller to render.
  if (path === "pipeline/run") return data;
  if (!res.ok || data.ok === false) throw new Error(data.error || `خطأ ${res.status}`);
  return data;
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

/* ------------------------- agents + policy ------------------------- */

async function loadAgents() {
  const { agents, reviewerAgents = [], revisionAgent, policy } = await api("pipeline/agents");
  $("#agentsFlow").innerHTML = agents
    .map(
      (a, i) => `
      <div class="agent-row">
        <span class="n">${i + 1}</span>
        <div class="info"><b>${esc(a.name)}</b> <span class="hint">${esc(a.id)}</span><div class="hint">${esc(a.role)}</div></div>
      </div>`
    )
    .join("");
  $("#reviewerFlow").innerHTML = [...reviewerAgents, ...(revisionAgent ? [revisionAgent] : [])].map((a, i) => `
    <div class="agent-row">
      <span class="n">${i + 1}</span>
      <div class="info"><b>${esc(a.name)}</b> <span class="hint">${esc(a.id)}</span><div class="hint">${esc(a.role)}</div></div>
    </div>`).join("");
  $("#policyHint").textContent =
    `سياسة التحقق: مصدران على الأقل لكل وحدة · مصادر من نطاقات مستقلة ≥ ${policy.minIndependentDomains} · ثقة إجمالية ≥ ${policy.minOverallConfidence} · مصدر رسمي (وزارة/أزهر) يرفع الثقة.`;
}

/* ------------------------- map + coverage matrix ------------------------- */

async function loadMap() {
  const { map } = await api("curriculum/map");
  curriculumMap = map;
  renderGradeOptions();
  renderSubjectOptions();
  renderMatrix(map);
  await loadCurricula();
}

function renderGradeOptions() {
  const sel = $("#gradeSelect");
  const current = sel.value;
  sel.innerHTML = Object.entries(curriculumMap.grades)
    .map(([k, v]) => `<option value="${k}">${esc(v)}</option>`)
    .join("");
  if (current) sel.value = current;
}

function renderSubjectOptions() {
  const trackId = $("#trackSelect").value;
  const gradeKey = $("#gradeSelect").value || "g6";
  const track = curriculumMap.tracks.find((t) => t.id === trackId);
  const subjects = track?.grades[gradeKey] || [];
  const sel = $("#subjectSelect");
  sel.innerHTML = subjects
    .map(
      (s) =>
        `<option value="${esc(s.subjectId)}" data-name="${esc(s.name)}">${esc(s.name)}${s.ready ? " ✅" : " — سيُجمع من الإنترنت"}</option>`
    )
    .join("");
}

function renderMatrix(map) {
  const grades = Object.keys(map.grades);
  let html = `<table><thead><tr><th>المادة</th>`;
  for (const track of map.tracks) html += `<th colspan="${grades.length}">${esc(track.name)}</th>`;
  html += `</tr><tr><th></th>`;
  for (const track of map.tracks) for (const g of grades) html += `<th>${g.replace("g", "")}</th>`;
  html += `</tr></thead><tbody>`;

  // rows = union of subject keys across tracks
  const allKeys = [...new Set(map.tracks.flatMap((t) => Object.values(t.grades).flatMap((arr) => arr.map((s) => s.key))))];
  const order = ["quran", "arabic", "math", "nahw", "sarf", "fiqh", "tawhid", "tajwid", "science", "social", "english", "ict"];
  allKeys.sort((a, b) => order.indexOf(a) - order.indexOf(b));

  for (const key of allKeys) {
    html += `<tr><td style="text-align:right"><b>${esc(map.subjects[key] || key)}</b></td>`;
    for (const track of map.tracks) {
      for (const g of grades) {
        const entry = (track.grades[g] || []).find((s) => s.key === key);
        if (entry) {
          html += `<td class="${entry.ready ? "ready" : "missing"}" title="${esc(entry.name)} — ${esc(map.grades[g])} (${esc(track.name)})"><span class="dot ${entry.ready ? "on" : "off"}"></span></td>`;
        } else {
          html += `<td style="background:#f6f7fb">—</td>`;
        }
      }
    }
    html += `</tr>`;
  }
  html += `</tbody></table>`;
  $("#coverageMatrix").innerHTML = html;
}

/* ------------------------- published curricula ------------------------- */

async function loadCurricula() {
  const status = await api("pipeline/status");
  const list = status.curricula || [];
  const totals = list.reduce(
    (acc, c) => ({ units: acc.units + c.units, lessons: acc.lessons + c.lessons, questions: acc.questions + c.questions }),
    { units: 0, lessons: 0, questions: 0 }
  );
  $("#curriculaStats").innerHTML = `
    <div class="stat"><div class="num">${list.length}</div><div class="lbl">منهجاً منشوراً</div></div>
    <div class="stat"><div class="num">${totals.lessons}</div><div class="lbl">درساً</div></div>
    <div class="stat"><div class="num">${totals.questions}</div><div class="lbl">سؤالاً</div></div>
    <div class="stat"><div class="num">${status.aiEnabled ? "مفعّل" : "معطّل"}</div><div class="lbl">الذكاء الاصطناعي</div></div>
  `;
  $("#curriculaList").innerHTML = list
    .map(
      (c) => `
      <div class="src">
        <b>${esc(c.name)}</b>
        <span class="pill ${c.provenance === "pipeline" ? "ok" : ""}">${c.provenance === "pipeline" ? "جُمّع وتحقق" : "محسوب"}</span>
        <span class="hint">${c.units} وحدات · ${c.lessons} دروس · ${c.questions} سؤالاً</span>
        <button class="btn soft small" data-history="${esc(c.subjectId)}">سجل الإصدارات</button>
      </div>`
    )
    .join("");
  $("#curriculaList").insertAdjacentHTML("beforeend", status.databaseBacked ? '<p class="hint" style="margin-top:8px">المصدر: قاعدة البيانات الدائمة.</p>' : '<p class="hint" style="margin-top:8px">تنبيه: تعذر قراءة قاعدة البيانات؛ المعروض بيانات محلية فقط.</p>');
}

async function loadVersionHistory(subjectId) {
  const host = $("#versionHistory");
  host.innerHTML = '<p class="hint">جارٍ تحميل سجل الإصدارات…</p>';
  try {
    const data = await api(`pipeline/versions/${encodeURIComponent(subjectId)}`);
    host.innerHTML = `<h3>إصدارات ${esc(subjectId)}</h3>` + (data.versions || []).map((v) => `
      <div class="src"><b>الإصدار ${v.version}</b><span class="pill">${esc(v.status)}</span>
      <span class="hint">${new Date(v.created_at).toLocaleString("ar-EG")}</span>
      <span class="hint">${v.curriculum?.units?.length || 0} وحدات</span>
      ${v.run_id ? `<button class="btn soft small" data-review-run="${esc(v.run_id)}">مراجعات هذا الإصدار</button>` : ""}</div>`).join("") || '<p class="hint">لا توجد إصدارات محفوظة بعد.</p>';
  } catch (error) { host.textContent = error.message; }
}

async function loadReviewHistory(runId) {
  const host = $("#versionHistory");
  try {
    const data = await api(`pipeline/reviews/${encodeURIComponent(runId)}`);
    host.insertAdjacentHTML("beforeend", `<h3 style="margin-top:12px">تقارير المراجعين</h3>` + (data.reviews || []).map((r) => `
      <div class="src"><b>${esc(r.reviewer)}</b><span class="pill ${r.approved ? "ok" : "warn"}">${r.approved ? "اجتاز" : "يحتاج مراجعة"}</span>
      <span class="pill">جولة ${r.iteration || 1}</span><span class="hint">${esc(r.summary)}</span>${(r.issues || []).map((issue) => `<div class="hint">${esc(issue.severity)}: ${esc(issue.issue)} — ${esc(issue.recommendation)}</div>`).join("")}</div>`).join(""));
  } catch (error) { host.insertAdjacentHTML("beforeend", `<p class="hint">${esc(error.message)}</p>`); }
}

/* ------------------------- run pipeline ------------------------- */

async function runPipeline() {
  const subjectId = $("#subjectSelect").value;
  const subjectName = $("#subjectSelect").selectedOptions[0]?.dataset.name || "";
  const gradeName = curriculumMap.grades[$("#gradeSelect").value] || "";
  const trackId = $("#trackSelect").value;
  if (!subjectId) return toast("اختر المادة");

  const btn = $("#runBtn");
  btn.innerHTML = '<span class="spinner"></span> الوكلاء يعملون… (قد يستغرق دقيقة)';
  btn.disabled = true;
  $("#runLog").classList.remove("hidden");
  $("#runLog").innerHTML = `<div class="step pending"><span class="agent">الخط</span><span class="detail">بدء التشغيل — الصيّاد يبحث عن المصادر…</span></div>`;
  $("#runResult").innerHTML = "";

  try {
    const result = await api("pipeline/run", {
      method: "POST",
      body: { subject: subjectName, grade: gradeName, track: trackId, subjectId, maxPages: 6 }
    });

    const icon = { ok: "✅", empty: "⚠️", failed: "❌", approved: "🏁", blocked: "⛔", pending: "⏳" };
    $("#runLog").innerHTML = (result.steps || [])
      .map(
        (s) => `
        <div class="step ${s.status}">
          <span class="agent">${icon[s.status] || "•"} ${esc(s.agent)}</span>
          <span class="detail">${esc(s.detail)}</span>
        </div>`
      )
      .join("");

    const v = result.verification?.summary;
    let html = "";
    if (result.published) {
      html = `<div class="src" style="border-color:var(--ok)">
        <b style="color:var(--ok)">✅ نُشر المنهج</b>
        <span class="hint">${result.published.lessons} دروس · ${result.published.questions} سؤالاً — جاهز للطلاب الآن</span>
      </div>`;
    } else {
      html = `<div class="src" style="border-color:var(--bad)">
        <b style="color:var(--bad)">لم يُنشر</b>
        <span class="hint">${esc(result.reason || result.gate?.blockers?.join("؛ ") || "أوقفه المراجع")}</span>
      </div>`;
    }
    if (result.revision) html += `<div class="src"><b>وكيل التصحيح:</b><span class="pill ${result.revision.applied ? "ok" : "warn"}">${esc(result.revision.status)}</span><span class="hint">${result.revision.appliedCount || 0} درس عُدّل · ${esc(result.revision.reason || "")}</span></div>`;
    if (result.peerReviews) {
      html += `<div class="src"><b>مجلس المراجعة:</b><span class="pill ${result.peerReviews.completed === 3 ? "ok" : "warn"}">${result.peerReviews.completed}/3 مكتمل</span>
      <span class="hint">حرج: ${result.peerReviews.issueCounts?.critical || 0} · جوهري: ${result.peerReviews.issueCounts?.major || 0} · بسيط: ${result.peerReviews.issueCounts?.minor || 0}</span></div>`;
      for (const review of result.peerReviews.reviewers || []) {
        html += `<div class="src"><b>${esc(review.reviewerId)}</b><span class="pill ${review.approved ? "ok" : "warn"}">${esc(review.status)}</span><span class="hint">${esc(review.summary)}</span></div>`;
      }
    }
    if (result.databaseError) html += `<div class="src"><b>لم يُحفظ في قاعدة البيانات:</b> ${esc(result.databaseError)}</div>`;
    if (v) {
      html += `<div class="src">
        <b>التحقق:</b> <span class="pill ok">${v.verified} متحقق</span>
        <span class="pill warn">${v.needsReview} مراجعة</span>
        <span class="pill bad">${v.rejected} مرفوض</span>
        <span class="hint">الثقة الإجمالية ${Math.round((v.overallConfidence || 0) * 100)}٪</span>
      </div>`;
    }
    if (result.sources?.length) {
      html += `<div style="margin-top:8px"><b class="hint">المصادر التي جُمع منها:</b>` +
        result.sources.map((s) => `<div class="src"><a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.url)}</a> <span class="pill">ثقة ${Math.round((s.trust || 0) * 100)}٪</span></div>`).join("") +
        `</div>`;
    }
    $("#runResult").innerHTML = html;
    window.renderMath?.($("#runResult"));
    toast(result.published ? "نُشر المنهج بنجاح ✅" : "اكتمل التشغيل — راجع النتيجة");
    loadMap(); // refresh matrix + list
  } catch (e) {
    $("#runResult").innerHTML = `<div class="src" style="border-color:var(--bad)"><b style="color:var(--bad)">خطأ:</b> ${esc(e.message)}</div>`;
    toast(e.message);
  } finally {
    btn.innerHTML = "🕸️ اجمع المنهج الآن";
    btn.disabled = false;
  }
}

/* ------------------------- init ------------------------- */

function init() {
  if (adminKey) $("#adminKey").value = adminKey;
  $("#saveKeyBtn").addEventListener("click", () => {
    adminKey = $("#adminKey").value.trim();
    localStorage.setItem("st_admin", adminKey);
    toast("تم الحفظ ✅");
  });
  $("#trackSelect").addEventListener("change", renderSubjectOptions);
  $("#gradeSelect").addEventListener("change", renderSubjectOptions);
  $("#runBtn").addEventListener("click", runPipeline);
  $("#reloadMapBtn").addEventListener("click", loadMap);
  $("#curriculaList").addEventListener("click", (event) => {
    const history = event.target.closest("[data-history]");
    const reviews = event.target.closest("[data-review-run]");
    if (history) loadVersionHistory(history.dataset.history);
    if (reviews) loadReviewHistory(reviews.dataset.reviewRun);
  });

  loadAgents();
  loadMap();
}

document.addEventListener("DOMContentLoaded", init);

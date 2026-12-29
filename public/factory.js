/* Smart Tutor Cloud — educational content factory UI (standalone) */
"use strict";

const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];

let adminKey = localStorage.getItem("st_admin") || "";
let selectedKind = "worksheet";
let subjectsCache = [];
let lastDoc = null;

function toast(msg, ms = 2600) {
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
  if (!res.ok || data.ok === false) throw new Error(data.error || `خطأ ${res.status}`);
  return data;
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

async function loadSubjects() {
  const { subjects } = await api("subjects");
  subjectsCache = subjects;
  $("#subjectSelect").innerHTML = subjects.map((s) => `<option value="${s.id}">${esc(s.name)}</option>`).join("");
  await loadLessons();
  await loadStudents();
}

async function loadLessons() {
  const subjectId = $("#subjectSelect").value;
  if (!subjectId) return;
  const { subject } = await api(`subjects/${subjectId}`);
  $("#lessonPicker").innerHTML = (subject.units || [])
    .flatMap((u) => u.lessons || [])
    .map(
      (l) => `
      <label style="display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line);border-radius:999px;padding:5px 12px;margin:4px;background:#fff;font-size:.85rem">
        <input type="checkbox" class="lesson-cb" value="${l.id}"> ${esc(l.title)}
      </label>`
    )
    .join("");
}

async function loadStudents() {
  try {
    const { students } = await api("admin/students");
    $("#studentSelect").innerHTML =
      '<option value="">— اختر طالباً —</option>' +
      students.map((s) => `<option value="${s.id}">${esc(s.name)}</option>`).join("");
  } catch {
    $("#studentSelect").innerHTML = '<option value="">— غير متاح —</option>';
  }
}

async function produce() {
  const kind = selectedKind;
  const body = {
    kind,
    subjectId: $("#subjectSelect").value,
    lessonIds: $$(".lesson-cb:checked").map((c) => c.value),
    count: Number($("#countInput").value) || 8,
    style: $("#styleSelect").value,
    enrich: $("#enrichAi").checked
  };
  if (kind === "explanation" || kind === "drills") {
    if (!body.lessonIds.length) return toast("اختر درساً واحداً على الأقل");
    body.lessonIds = body.lessonIds.slice(0, 1); // these kinds take one lesson
  } else if (kind === "diagnostic") {
    body.studentId = $("#studentSelect").value;
    if (!body.studentId) return toast("اختر الطالب للتقرير التشخيصي");
  } else if (!body.lessonIds.length) {
    return toast("اختر درساً واحداً على الأقل");
  }

  const btn = $("#produceBtn");
  btn.innerHTML = '<span class="spinner"></span> جارٍ الإنتاج…';
  btn.disabled = true;
  try {
    const res = await api("factory/produce", { method: "POST", body });
    lastDoc = res.document;
    renderDoc(res.document, res.answerKey);
    $("#outputCard").classList.remove("hidden");
    $("#outputCard").scrollIntoView({ behavior: "smooth" });
    toast("تم إنتاج المحتوى ✅");
    loadOutputs();
  } catch (e) {
    toast(e.message);
  } finally {
    btn.innerHTML = "🏭 أنتج المحتوى";
    btn.disabled = false;
  }
}

function renderDoc(doc, answerKey) {
  const area = $("#outputArea");
  let html = `<div class="doc"><h2 style="text-align:center">${esc(doc.title)}</h2>`;

  if (doc.kind === "explanation") {
    html += `<div style="white-space:pre-wrap">${esc(doc.body)}</div>`;
  } else if (doc.kind === "diagnostic") {
    const o = doc.overview;
    html += `
      <div class="grid two" style="margin-top:8px">
        <div><b>الدروس المتقنة:</b> ${o.lessonsMastered} من ${o.lessonsTotal}</div>
        <div><b>متوسط النتائج:</b> ${o.averageScore}٪</div>
        <div><b>قيد التعلم:</b> ${o.lessonsInProgress}</div>
        <div><b>إجمالي المحاولات:</b> ${o.totalAttempts}</div>
      </div>
      <h3>💪 نقاط القوة</h3>
      ${doc.strengths?.length ? `<ul>${doc.strengths.map((s) => `<li>${esc(s)}</li>`).join("")}</ul>` : '<p class="hint">لا توجد بعد.</p>'}
      <h3>🎯 نقاط الضعف</h3>
      ${doc.weaknesses?.length ? `<ul>${doc.weaknesses.map((w) => `<li><b>${esc(w.lesson)}</b> — ${esc((w.weakSkills || []).join("، ") || "—")}</li>`).join("")}</ul>` : '<p class="hint">لا توجد.</p>'}
      <h3>🔁 التوصية</h3><p>${esc(doc.recommendation)}</p>`;
  } else {
    if (doc.instructions) html += `<p class="hint" style="text-align:center">${esc(doc.instructions)}</p>`;
    for (const sec of doc.sections || []) {
      html += `<h3>${esc(sec.title)}</h3><ol>`;
      for (const it of sec.items || []) {
        html += `<li>${esc(it.prompt)}`;
        if (it.options?.length) html += `<div class="q-opts">${it.options.map(esc).join(" · ")}</div>`;
        if (it.space) html += `<div class="hint">${esc(it.space)}</div>`;
        html += `</li>`;
      }
      html += `</ol>`;
    }
    if (doc.kind === "drills") {
      for (const sec of doc.sections || []) {
        // drills render via sections already
      }
    }
  }
  html += `</div>`;

  if (answerKey) {
    html += `<div class="doc"><h3>🔑 ${esc(answerKey.title)}</h3><ol>`;
    for (const it of answerKey.items || []) {
      html += `<li class="key-item"><b>الإجابة: ${esc(it.answer)}</b>`;
      if (it.explanation) html += `<br><span class="hint">${esc(it.explanation)}</span>`;
      html += `</li>`;
    }
    html += `</ol></div>`;
  }
  area.innerHTML = html;
  window.renderMath?.(area);
}

async function loadOutputs() {
  try {
    const { outputs } = await api("factory/outputs");
    $("#outputsList").innerHTML = outputs.length
      ? outputs
          .map(
            (o) => `
          <div class="key-item">
            <b>${esc(o.document?.title || "—")}</b>
            <span class="pill">${esc(o.kind)}</span>
            <span class="hint">${new Date(o.created_at || o.created_at).toLocaleString("ar")}</span>
          </div>`
          )
          .join("")
      : "لا مخرجات بعد.";
  } catch (e) {
    $("#outputsList").textContent = e.message;
  }
}

function init() {
  if (adminKey) $("#adminKey").value = adminKey;
  $("#saveKeyBtn").addEventListener("click", () => {
    adminKey = $("#adminKey").value.trim();
    localStorage.setItem("st_admin", adminKey);
    toast("تم الحفظ ✅");
  });
  $$("#kindGrid .kind").forEach((k) =>
    k.addEventListener("click", () => {
      $$("#kindGrid .kind").forEach((x) => x.classList.remove("active"));
      k.classList.add("active");
      selectedKind = k.dataset.kind;
      const needsStudent = selectedKind === "diagnostic";
      $("#studentSelect").disabled = !needsStudent;
      const oneLesson = selectedKind === "explanation" || selectedKind === "drills";
      if (oneLesson) toast("هذا النوع يأخذ درساً واحداً — سيُستخدم أول درس محدد");
    })
  );
  $("#subjectSelect").addEventListener("change", loadLessons);
  $("#produceBtn").addEventListener("click", produce);
  $("#reloadOutputsBtn").addEventListener("click", loadOutputs);
  $("#printBtn").addEventListener("click", () => window.print());
  $("#downloadBtn").addEventListener("click", () => {
    if (!lastDoc) return;
    const blob = new Blob([JSON.stringify(lastDoc, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `${lastDoc.kind}-${Date.now()}.json`;
    a.click();
    URL.revokeObjectURL(a.href);
  });

  loadSubjects();
  loadOutputs();
}

document.addEventListener("DOMContentLoaded", init);

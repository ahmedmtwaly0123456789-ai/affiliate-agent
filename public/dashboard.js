/* Smart Tutor Cloud — teacher/guardian dashboard */
"use strict";

const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];

let adminKey = localStorage.getItem("st_admin") || "";
let subjectsCache = [];
let studentsCache = [];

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
  if (res.status === 401) throw new Error("غير مصرح — تحقق من ADMIN_SECRET");
  if (!res.ok || data.ok === false) throw new Error(data.error || `خطأ ${res.status}`);
  return data;
}

function busy(btn, isBusy, label = "جارٍ…") {
  if (!btn) return;
  if (isBusy) {
    btn.dataset.label = btn.innerHTML;
    btn.innerHTML = `<span class="spinner" style="border-color:#fff;border-top-color:transparent"></span> ${label}`;
    btn.disabled = true;
  } else {
    btn.innerHTML = btn.dataset.label;
    btn.disabled = false;
  }
}

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

/* ------------------------- students ------------------------- */

async function loadStudents() {
  const btn = $("#reloadStudentsBtn");
  busy(btn, true, "تحميل…");
  try {
    const { students } = await api("admin/students");
    studentsCache = students;
    $("#studentsBody").innerHTML = students.length
      ? students
          .map(
            (s) => `<tr>
              <td><b>${esc(s.name)}</b></td>
              <td>${esc(s.grade)}</td>
              <td>${esc(s.curriculum)}</td>
              <td><span class="pill ok">${s.masteredLessons}</span></td>
              <td><span class="pill warn">${s.lessonsInProgress}</span></td>
              <td>${s.lastScore != null ? `<span class="pill ${s.lastScore >= 85 ? "ok" : s.lastScore >= 60 ? "warn" : "bad"}">${s.lastScore}٪</span>` : "—"}</td>
              <td>${s.avgScore != null ? `${s.avgScore}٪` : "—"}</td>
              <td class="hint">${s.lastActivity ? new Date(s.lastActivity).toLocaleString("ar") : "لا نشاط"}</td>
              <td><button class="btn small ghost" data-report="${s.id}">تقرير</button></td>
            </tr>`
          )
          .join("")
      : `<tr><td colspan="9" class="hint">لا يوجد طلاب بعد — أضف طالباً أو ابدأ من واجهة الطالب.</td></tr>`;
    $$("button[data-report]").forEach((b) =>
      b.addEventListener("click", () => {
        showView("reports");
        $("#reportStudent").value = b.dataset.report;
        $("#reportStudent").dispatchEvent(new Event("change"));
      })
    );
    refreshReportSelectors();
    loadReteachTopics();
  } catch (e) {
    toast(e.message);
    $("#studentsBody").innerHTML = `<tr><td colspan="9" class="hint">${esc(e.message)}</td></tr>`;
  } finally {
    busy(btn, false);
  }
}

async function addStudent() {
  const name = $("#newStudentName").value.trim();
  if (!name) return toast("اكتب اسم الطالب");
  const btn = $("#addStudentBtn");
  busy(btn, true, "إضافة…");
  try {
    await api("students", {
      method: "POST",
      body: {
        name,
        grade: $("#newStudentGrade").value,
        curriculum: $("#newStudentCurriculum").value
      }
    });
    $("#newStudentName").value = "";
    toast(`تمت إضافة ${name} ✅`);
    loadStudents();
  } catch (e) {
    toast(e.message);
  } finally {
    busy(btn, false);
  }
}

/* ------------------------- subjects ------------------------- */

async function loadSubjects() {
  const { subjects } = await api("subjects");
  subjectsCache = subjects;
  const opts = subjects.map((s) => `<option value="${s.id}">${esc(s.name)}</option>`).join("");
  $("#reportSubject").innerHTML = opts;
  $("#testSubject").innerHTML = opts;
  renderTestLessons();
}

async function renderTestLessons() {
  const subjectId = $("#testSubject").value;
  if (!subjectId) return;
  const { subject } = await api(`subjects/${subjectId}`);
  $("#testLessons").innerHTML = (subject.units || [])
    .flatMap((u) => u.lessons || [])
    .map(
      (l) => `
      <label style="display:inline-flex;align-items:center;gap:6px;border:1px solid var(--line);border-radius:999px;padding:5px 12px;margin:4px;background:#fff;font-size:.85rem">
        <input type="checkbox" class="test-lesson" value="${l.id}" checked> ${esc(l.title)}
      </label>`
    )
    .join("");
}

/* ------------------------- diagnostic report ------------------------- */

function refreshReportSelectors() {
  const sel = $("#reportStudent");
  const current = sel.value;
  sel.innerHTML = studentsCache.map((s) => `<option value="${s.id}">${esc(s.name)}</option>`).join("");
  if (current) sel.value = current;
}

async function genReport() {
  const studentId = $("#reportStudent").value;
  const subjectId = $("#reportSubject").value;
  if (!studentId) return toast("أضف طالباً أولاً");
  const btn = $("#genReportBtn");
  busy(btn, true, "يحلل الأداء…");
  try {
    const { report } = await api(`admin/students/${studentId}/report?subjectId=${subjectId}`);
    const o = report.overview;
    const weakList = (report.weaknesses || [])
      .map(
        (w) => `<li><b>${esc(w.lesson)}</b> — مهارات: ${esc((w.weakSkills || []).join("، ") || "—")} · أفضل نتيجة: ${
          w.bestScore != null ? w.bestScore + "٪" : "—"
        }</li>`
      )
      .join("");
    const errTypes = Object.entries(report.errorProfile?.byType || {})
      .map(([k, v]) => `<span class="pill bad">${esc(k)} × ${v}</span>`)
      .join(" ");
    $("#reportArea").innerHTML = `
      <div class="report-section">
        <h3>نظرة عامة</h3>
        <div class="grid three" style="margin-top:8px">
          <div class="stat"><div class="num">${o.lessonsMastered}/${o.lessonsTotal}</div><div class="lbl">دروس متقنة</div></div>
          <div class="stat"><div class="num">${o.averageScore}٪</div><div class="lbl">متوسط النتائج</div></div>
          <div class="stat"><div class="num">${o.totalAttempts}</div><div class="lbl">إجمالي المحاولات</div></div>
        </div>
      </div>
      <div class="report-section"><h3>💪 نقاط القوة</h3>
        ${report.strengths?.length ? `<ul class="clean">${report.strengths.map((s) => `<li>${esc(s)}</li>`).join("")}</ul>` : '<p class="hint">لا توجد بعد.</p>'}
      </div>
      <div class="report-section"><h3>🎯 نقاط الضعف</h3>
        ${weakList ? `<ul class="clean">${weakList}</ul>` : '<p class="hint">لا توجد نقاط ضعف ظاهرة.</p>'}
      </div>
      <div class="report-section"><h3>🔍 تصنيف الأخطاء</h3>
        <p>${errTypes || '<span class="hint">لا أخطاء مسجلة.</span>'}</p>
        <p class="hint">${esc(report.errorProfile?.summary || "")}</p>
      </div>
      <div class="report-section"><h3>🔁 توصية: موضوعات تحتاج إعادة تدريس</h3>
        <p>${esc(report.recommendation)}</p>
      </div>
      <div class="report-section"><h3>📋 تفصيل الدروس</h3>
        ${report.perLesson
          .map(
            (p) => `<div class="lesson">
              <span class="title">${esc(p.lessonTitle)}</span>
              <span class="meta">
                <span class="pill ${p.status === "متقن" ? "ok" : p.status === "يحتاج دعماً" ? "bad" : "warn"}">${esc(p.status)}</span>
                ${p.bestScore != null ? `<span class="pill">${p.bestScore}٪</span>` : ""}
                <span class="hint">${p.attempts} محاولة · مستوى ${p.level}</span>
              </span>
            </div>`
          )
          .join("")}
      </div>`;
  } catch (e) {
    toast(e.message);
  } finally {
    busy(btn, false);
  }
}

async function loadReteachTopics() {
  const area = $("#reteachArea");
  const rows = [];
  for (const s of studentsCache) {
    try {
      const { report } = await api(`admin/students/${s.id}/report?subjectId=${$("#reportSubject").value || subjectsCache[0]?.id}`);
      for (const w of report.weaknesses || []) {
        rows.push({ student: s.name, lesson: w.lesson, weak: (w.weakSkills || []).join("، ") });
      }
    } catch {
      /* skip */
    }
  }
  area.innerHTML = rows.length
    ? `<ul class="clean">${rows.map((r) => `<li><b>${esc(r.student)}</b> → ${esc(r.lesson)} ${r.weak ? `(${esc(r.weak)})` : ""}</li>`).join("")}</ul>`
    : "لا توجد موضوعات تحتاج إعادة تدريس حالياً ✅";
}

/* ------------------------- tests ------------------------- */

async function createTest() {
  const subjectId = $("#testSubject").value;
  const lessonIds = $$(".test-lesson:checked").map((c) => c.value);
  if (!lessonIds.length) return toast("اختر درساً واحداً على الأقل");
  const btn = $("#createTestBtn");
  busy(btn, true, "توليد الاختبار…");
  try {
    const { testId, document } = await api("admin/tests", {
      method: "POST",
      body: {
        subjectId,
        lessonIds,
        count: Number($("#testCount").value) || 10,
        difficulty: $("#testDifficulty").value ? Number($("#testDifficulty").value) : null,
        title: $("#testType").value === "assignment" ? "واجب منزلي" : "اختبار",
        isAssignment: $("#testType").value === "assignment"
      }
    });
    $("#testResult").innerHTML = `
      <div class="report-section">
        <h3>${esc(document.title)} — تم الإنشاء ✅</h3>
        <p class="hint">معرف الاختبار: <code>${testId}</code> · ${document.totalPoints} سؤالاً · المدة المقترحة ${document.duration} دقيقة</p>
        ${document.sections
          .map(
            (sec) => `<h3 style="margin-top:10px">${esc(sec.title)}</h3>
            <ol>${sec.items.map((it) => `<li>${esc(it.prompt)} ${it.options?.length ? `<br><span class="hint">${it.options.map(esc).join(" · ")}</span>` : ""}</li>`).join("")}</ol>`
          )
          .join("")}
        <div class="btn-row"><button class="btn soft small" id="printTestBtn">🖨️ طباعة</button></div>
      </div>`;
    window.renderMath?.($("#testResult"));
    $("#printTestBtn").addEventListener("click", () => window.print());
    loadTests();
  } catch (e) {
    toast(e.message);
  } finally {
    busy(btn, false);
  }
}

async function loadTests() {
  try {
    const { tests } = await api("admin/tests");
    $("#testsBody").innerHTML = tests.length
      ? tests
          .map(
            (t) => `<tr>
              <td>${esc(t.title)}</td><td>${t.question_count ?? t.questionCount ?? "—"}</td>
              <td>${t.difficulty ?? "—"}</td>
              <td>${t.is_assignment || t.isAssignment ? "واجب" : "اختبار"}</td>
              <td class="hint">${new Date(t.created_at || t.created_at).toLocaleString("ar")}</td>
              <td><button class="btn small ghost" data-view-test="${t.id}">عرض</button></td>
            </tr>`
          )
          .join("")
      : `<tr><td colspan="6" class="hint">لا اختبارات بعد.</td></tr>`;
    $$("button[data-view-test]").forEach((b) => b.addEventListener("click", () => viewTest(b.dataset.viewTest)));
  } catch (e) {
    $("#testsBody").innerHTML = `<tr><td colspan="6" class="hint">${esc(e.message)}</td></tr>`;
  }
}

async function viewTest(id) {
  try {
    const { test } = await api(`admin/tests/${id}/attempt`);
    $("#testResult").innerHTML = `
      <div class="report-section">
        <h3>${esc(test.title)}</h3>
        ${(test.questions || [])
          .map(
            (q, i) => `<div style="margin-top:8px"><b>${i + 1}.</b> ${esc(q.prompt)}
              ${q.options?.length ? `<br><span class="hint">${q.options.map(esc).join(" · ")}</span>` : ""}</div>`
          )
          .join("")}
      </div>`;
    window.renderMath?.($("#testResult"));
  } catch (e) {
    toast(e.message);
  }
}

/* ------------------------- settings ------------------------- */

async function loadSystemStatus() {
  try {
    const health = await api("health");
    $("#sysStatus").innerHTML = `
      <ul class="clean">
        <li>حالة الخدمة: <span class="pill ok">تعمل</span></li>
        <li>الذكاء الاصطناعي: ${
          health.ai.enabled ? `<span class="pill ok">${esc(health.ai.provider)}</span>` : '<span class="pill warn">غير مفعّل — وضع بنك الأسئلة</span>'
        }</li>
        <li>التخزين: <span class="pill">${esc(health.storage)}</span></li>
        <li>عدد الوكلاء: <span class="pill">${health.agents}</span></li>
      </ul>`;
    const { agents } = await api("agents");
    $("#agentsBody").innerHTML = agents
      .map((a) => `<tr><td><b>${esc(a.name)}</b><br><span class="hint">${esc(a.id)}</span></td><td>${esc(a.role)}</td></tr>`)
      .join("");
  } catch (e) {
    $("#sysStatus").textContent = e.message;
  }
}

/* ------------------------- views ------------------------- */

function showView(name) {
  for (const v of ["students", "reports", "tests", "settings"]) {
    $(`#view-${v}`).classList.toggle("hidden", v !== name);
  }
  $$("nav.main button").forEach((b) => b.classList.toggle("active", b.dataset.view === name));
}

function init() {
  if (adminKey) $("#adminKey").value = adminKey;
  $("#saveKeyBtn").addEventListener("click", () => {
    adminKey = $("#adminKey").value.trim();
    localStorage.setItem("st_admin", adminKey);
    toast(adminKey ? "تم حفظ المفتاح ✅" : "تم مسح المفتاح — وضع مفتوح");
  });
  $$("nav.main button").forEach((b) => b.addEventListener("click", () => showView(b.dataset.view)));
  $("#reloadStudentsBtn").addEventListener("click", loadStudents);
  $("#addStudentBtn").addEventListener("click", addStudent);
  $("#genReportBtn").addEventListener("click", genReport);
  $("#createTestBtn").addEventListener("click", createTest);
  $("#reloadTestsBtn").addEventListener("click", loadTests);
  $("#testSubject").addEventListener("change", renderTestLessons);

  loadSubjects().then(renderTestLessons);
  loadStudents();
  loadTests();
  loadSystemStatus();
}

document.addEventListener("DOMContentLoaded", init);

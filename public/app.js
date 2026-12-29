/* Smart Tutor Cloud — student app (RTL Arabic SPA) */
"use strict";

const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];

const state = {
  student: null,
  subject: null,
  subjectId: null,
  lesson: null,
  explanation: null,
  quiz: null,
  quizAnswers: {},
  testId: null,
  lastResult: null,
  speakOn: true,
  recognition: null,
  chatHistory: []
};

function toast(msg, ms = 2600) {
  const t = $("#toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(t._timer);
  t._timer = setTimeout(() => t.classList.remove("show"), ms);
}

async function api(path, opts = {}) {
  const res = await fetch(`/api/${path}`, {
    headers: { "Content-Type": "application/json" },
    ...opts,
    body: opts.body ? JSON.stringify(opts.body) : undefined
  });
  const data = await res.json().catch(() => ({ ok: false, error: "استجابة غير صالحة" }));
  if (!res.ok || data.ok === false) throw new Error(data.error || `خطأ ${res.status}`);
  return data;
}

function busy(btn, isBusy, labelBusy = "جارٍ…") {
  if (!btn) return;
  if (isBusy) {
    btn.dataset.label = btn.innerHTML;
    btn.classList.add("busy");
    btn.disabled = true;
    btn.innerHTML = `<span class="spinner"></span> ${labelBusy}`;
  } else {
    btn.innerHTML = btn.dataset.label || btn.innerHTML;
    btn.classList.remove("busy");
    btn.disabled = false;
  }
}

/* ------------------------- onboarding ------------------------- */

let curriculumMap = null;

async function loadHome() {
  try {
    // curriculum map: tracks (general/azhar) × grades (g1..g9) × subjects
    const { map } = await api("curriculum/map");
    curriculumMap = map;
    refreshSubjectOptions();

    const health = await api("health");
    const chip = $("#aiChip");
    chip.textContent = health.ai.enabled ? `ذكاء اصطناعي: ${health.ai.provider}` : "وضع بنك الأسئلة";
    $("#homeStatus").textContent = health.ai.enabled
      ? "الوكلاء الأذكياء يعملون — الشرح والمحادثة متاحان."
      : "لا يوجد مفتاح ذكاء اصطناعي: الشرح من محتوى المنهج والأسئلة من البنك المحسوب.";
  } catch (e) {
    $("#homeStatus").textContent = `تعذر تحميل المناهج: ${e.message}`;
  }
}

function refreshSubjectOptions() {
  if (!curriculumMap) return;
  const trackId = $("#trackSelect").value || "general";
  const gradeKey = $("#gradeSelect").value || "g6";
  const track = curriculumMap.tracks.find((t) => t.id === trackId) || curriculumMap.tracks[0];
  const subjects = track.grades[gradeKey] || [];
  const ready = subjects.filter((s) => s.ready);

  const sel = $("#subjectSelectHome");
  sel.innerHTML = subjects
    .map(
      (s) =>
        `<option value="${s.subjectId}" ${s.ready ? "" : "disabled"}>${s.name}${s.ready ? "" : " (قيد التجميع)"}</option>`
    )
    .join("");
  if (ready.length) sel.value = ready[0].subjectId;
  const hint = $("#subjectHint");
  if (hint) {
    hint.textContent = ready.length
      ? `${ready.length} من ${subjects.length} مادة جاهزة — الباقي يجمعه وكلاء خط التجميع.`
      : "لا توجد مادة جاهزة لهذا الصف بعد — يمكن تشغيل خط التجميع من صفحة المعلم.";
  }
}

async function startLearning() {
  const name = $("#studentName").value.trim();
  if (!name) return toast("اكتب اسمك أولاً 🙂");
  const subjectId = $("#subjectSelectHome").value;
  if (!subjectId) return toast("اختر مادة متاحة");
  const btn = $("#startBtn");
  busy(btn, true, "نجهّز حسابك…");
  try {
    const trackId = $("#trackSelect").value;
    const { student } = await api("students", {
      method: "POST",
      body: {
        name,
        grade: $("#gradeSelect").value,
        curriculum: trackId === "azhar" ? "azhar" : "national"
      }
    });
    state.student = student;
    localStorage.setItem("st_student", JSON.stringify(student));
    await selectSubject(subjectId);
    showView("lessons");
    toast(`أهلاً ${name}! لنبدأ 🎓`);
  } catch (e) {
    toast(e.message);
  } finally {
    busy(btn, false);
  }
}

async function selectSubject(subjectId) {
  const { subject } = await api(`subjects/${subjectId}`);
  state.subject = subject;
  state.subjectId = subject.id;
  $("#subjectPill").textContent = subject.name;
  renderUnits();
  renderChatLessonOptions();
}

function renderUnits() {
  const box = $("#unitsList");
  box.innerHTML = state.subject.units
    .map(
      (u) => `
    <div class="unit">
      <h3>${u.title}</h3>
      ${(u.lessons || [])
        .map(
          (l) => `
        <div class="lesson">
          <span class="title" data-lesson="${l.id}">${l.title}</span>
          <span class="meta">
            <span class="pill">${(l.questions || []).length} سؤالاً</span>
            <span class="progressbar"><div style="width:0%" id="bar-${l.id}"></div></span>
            <span class="hint" id="mstat-${l.id}"></span>
            <button class="btn small ghost" data-open="${l.id}">افتح</button>
          </span>
        </div>`
        )
        .join("")}
    </div>`
    )
    .join("");
  $$(".title[data-lesson]").forEach((el) => el.addEventListener("click", () => openLesson(el.dataset.lesson)));
  $$("button[data-open]").forEach((el) => el.addEventListener("click", () => openLesson(el.dataset.open)));
  if (state.student) refreshLessonBars();
}

async function refreshLessonBars() {
  try {
    const { mastery } = await api(`students/${state.student.id}/overview`);
    const byLesson = new Map(mastery.filter((m) => !m.subject_id || m.subject_id === state.subjectId).map((m) => [m.lesson_id, m]));
    for (const u of state.subject.units) {
      for (const l of u.lessons || []) {
        const m = byLesson.get(l.id);
        const bar = $(`#bar-${l.id}`);
        const stat = $(`#mstat-${l.id}`);
        if (!bar) continue;
        const pct = m ? Math.round(Number(m.score_pct)) : 0;
        bar.style.width = `${pct}%`;
        if (stat) {
          stat.innerHTML = m?.mastered_at
            ? `<span class="pill ok">متقن ✓</span>`
            : m
              ? `<span class="pill ${pct >= 60 ? "warn" : "bad"}">${pct}٪</span>`
              : "";
        }
      }
    }
  } catch {
    /* overview is best-effort */
  }
}

/* ------------------------- lesson + explanation ------------------------- */

async function openLesson(lessonId) {
  const { lesson } = await api(`subjects/${state.subjectId}/lessons/${lessonId}`);
  state.lesson = lesson;
  state.explanation = null;
  $("#lessonCard").classList.remove("hidden");
  $("#quizCard").classList.add("hidden");
  $("#resultCard").classList.add("hidden");
  $("#lessonTitle").textContent = lesson.title;
  $("#lessonSummary").textContent = lesson.summary || "";
  // Lesson summaries can contain bare TeX from OCR/imported source text.
  // Typeset them immediately instead of waiting for the AI explanation panel.
  await window.renderMath?.($("#lessonTitle"));
  await window.renderMath?.($("#lessonSummary"));
  $("#explanationBox").textContent = "اضغط «اشرح لي الدرس» لتبدأ.";
  $("#lessonStatus").innerHTML = lesson.skills?.length
    ? lesson.skills.map((s) => `<span class="pill">${s}</span>`).join(" ")
    : "";
  $("#lessonCard").scrollIntoView({ behavior: "smooth" });
}

async function explainLesson(style = "simple", reExplain = false) {
  if (!state.lesson) return;
  const btn = reExplain ? $("#reexplainBtn") : $("#quizBtn");
  busy(btn, true, "المدرس يجهّز الشرح…");
  try {
    const body = {
      subjectId: state.subjectId,
      lessonId: state.lesson.id,
      style,
      studentId: state.student?.id
    };
    const result = reExplain
      ? await api("reexplain", { method: "POST", body: { ...body, weakSkills: state.lastResult?.weakSkills || [] } })
      : await api("explain", { method: "POST", body });
    state.explanation = result;
    const box = $("#explanationBox");
    box.textContent = result.explanation;
    await window.renderMath?.(box);
    box.dataset.source = result.source;
    if (state.speakOn && reExplain) speak(result.explanation.slice(0, 300));
  } catch (e) {
    toast(e.message);
  } finally {
    busy(btn, false);
  }
}

/* ------------------------- quiz ------------------------- */

async function startQuiz(focusSkills = []) {
  if (!state.lesson) return toast("افتح درساً أولاً");
  const btn = $("#quizBtn");
  busy(btn, true, "نولّد الأسئلة…");
  try {
    const body = {
      subjectId: state.subjectId,
      lessonId: state.lesson.id,
      studentId: state.student?.id,
      count: 5,
      useLessonMastery: true
    };
    if (focusSkills.length) body.focusSkills = focusSkills;
    const quiz = await api("quiz", { method: "POST", body });
    state.quiz = quiz;
    state.testId = quiz.testId;
    state.quizAnswers = {};
    $("#quizCard").classList.remove("hidden");
    $("#resultCard").classList.add("hidden");
    $("#quizTitle").textContent = `تدريب — ${quiz.lessonTitle}`;
    $("#quizMeta").textContent =
      `المستوى: ${quiz.difficulty} من 3 · ${quiz.questions.length} أسئلة · المصدر: ${
        quiz.source === "bank" ? "بنك الأسئلة" : "بنك + ذكاء اصطناعي"
      }`;
    renderQuiz();
    $("#quizCard").scrollIntoView({ behavior: "smooth" });
  } catch (e) {
    toast(e.message);
  } finally {
    busy(btn, false);
  }
}

function renderQuiz() {
  const area = $("#quizArea");
  area.innerHTML = state.quiz.questions
    .map(
      (q, i) => `
    <div class="q-card" data-q="${q.id}">
      <div class="q-head">
        <span class="pill">سؤال ${i + 1}</span>
        <span class="pill warn">صعوبة ${q.difficulty}</span>
        ${q.skill ? `<span class="pill">${q.skill}</span>` : ""}
      </div>
      <div class="prompt">${q.prompt}</div>
      ${
        q.kind === "mcq" || q.kind === "truefalse"
          ? q.options
              .map(
                (o) => `
            <label class="opt">
              <input type="radio" name="q-${q.id}" value="${escapeAttr(o)}">
              <span>${escapeHtml(o)}</span>
            </label>`
              )
              .join("")
          : `<input type="text" class="short-answer" data-q="${q.id}" placeholder="اكتب إجابتك…">`
      }
    </div>`
    )
    .join("");
  window.renderMath?.(area);
  $("#quizArea input[type=radio]").forEach((r) =>
    r.addEventListener("change", () => {
      state.quizAnswers[r.name.replace("q-", "")] = r.value;
      const card = r.closest(".q-card");
      card.querySelectorAll(".opt").forEach((o) => o.classList.remove("selected"));
      r.closest(".opt").classList.add("selected");
    })
  );
  $$("#quizArea input.short-answer").forEach((inp) =>
    inp.addEventListener("input", () => {
      state.quizAnswers[inp.dataset.q] = inp.value;
    })
  );
  $("#nextRoundBtn").classList.add("hidden");
}

async function submitQuiz() {
  if (!state.quiz) return;
  const answered = Object.keys(state.quizAnswers).length;
  if (answered < state.quiz.questions.length) {
    if (!confirm(`أجبت عن ${answered} من ${state.quiz.questions.length}. هل تريد التصحيح الآن؟`)) return;
  }
  const btn = $("#submitQuizBtn");
  busy(btn, true, "المصحح يعمل…");
  const started = Date.now();
  try {
    const result = await api("quiz/grade", {
      method: "POST",
      body: {
        testId: state.testId,
        studentId: state.student.id,
        answers: state.quizAnswers,
        durationSeconds: Math.round((Date.now() - started) / 1000) + state.quiz.questions.length * 30
      }
    });
    state.lastResult = { ...result, weakSkills: result.errorAnalysis?.weakSkills || [] };
    renderResult(result);
    refreshLessonBars();
  } catch (e) {
    toast(e.message);
  } finally {
    busy(btn, false);
  }
}

function renderResult(result) {
  const box = $("#resultCard");
  box.classList.remove("hidden");
  const pct = result.scorePct;
  const cls = pct >= 85 ? "good" : pct >= 60 ? "mid" : "low";
  const next = result.nextStep;

  const errorsHtml = (result.errorAnalysis?.errors || [])
    .map(
      (e) => `
    <div class="err-item">
      <b>${e.errorLabel}</b> ${e.prompt ? `— «${escapeHtml(e.prompt.slice(0, 90))}»` : ""}<br>
      إجابتك: <b>${escapeHtml(String(e.given ?? "—"))}</b> · الصحيح: <b>${escapeHtml(String(e.expected ?? "—"))}</b>
      ${e.note ? `<br><span class="hint">${escapeHtml(e.note)}</span>` : ""}
    </div>`
    )
    .join("");

  const perQ = (result.perQuestion || [])
    .map((p, i) => {
      const q = state.quiz?.questions.find((x) => x.id === p.qid);
      if (!q) return "";
      const mark = p.correct ? "✅" : "❌";
      let detail = "";
      if (!p.correct) {
        detail = `<div class="hint">إجابتك: ${escapeHtml(String(p.given ?? "—"))} · الصحيحة: ${escapeHtml(
          String(p.expected ?? "—")
        )}</div>`;
      }
      if (p.explanation && !p.correct) detail += `<div class="hint">💡 ${escapeHtml(p.explanation)}</div>`;
      return `<div class="q-card"><div class="q-head"><span>${mark} سؤال ${i + 1}</span></div>
        <div class="prompt">${escapeHtml(q.prompt)}</div>${detail}</div>`;
    })
    .join("");

  box.querySelector("#resultArea").innerHTML = `
    <div class="result-box ${cls}">
      <div class="score-big">${pct}٪</div>
      <div>${result.correct} صحيحة من ${result.total} · ${next?.message || ""}</div>
      ${next?.mastered ? `<div style="margin-top:6px">🏅 أتقنت هذا الدرس!</div>` : ""}
    </div>
    ${errorsHtml ? `<h3>🔍 تحليل الأخطاء</h3>${errorsHtml}` : ""}
    <h3>📝 مراجعة الأسئلة</h3>${perQ}
  `;

  window.renderMath?.(box.querySelector("#resultArea"));
  $("#resultReexplainBtn").classList.toggle("hidden", !next?.needsReExplanation);
  box.scrollIntoView({ behavior: "smooth" });
  if (state.speakOn && next?.message) speak(next.message);
}

/* ------------------------- chat (text + voice) ------------------------- */

function renderChatLessonOptions() {
  const sel = $("#chatLessonSelect");
  const opts = ['<option value="">— بدون درس محدد —</option>'];
  for (const u of state.subject?.units || []) {
    for (const l of u.lessons || []) {
      opts.push(`<option value="${l.id}">${l.title}</option>`);
    }
  }
  sel.innerHTML = opts.join("");
}

function appendMsg(role, text) {
  const box = $("#chatBox");
  const div = document.createElement("div");
  div.className = `msg ${role}`;
  div.textContent = text;
  box.appendChild(div);
  window.renderMath?.(div);
  box.scrollTop = box.scrollHeight;
  return div;
}

async function sendChat(text) {
  if (!state.student) return toast("سجّل اسمك أولاً من الرئيسية");
  const message = String(text || "").trim();
  if (!message) return;
  appendMsg("user", message);
  state.chatHistory.push({ role: "user", content: message });
  const input = $("#chatInput");
  input.value = "";
  const thinking = appendMsg("tutor", "…");
  try {
    const { reply } = await api("chat", {
      method: "POST",
      body: {
        studentId: state.student.id,
        subjectId: state.subjectId,
        lessonId: $("#chatLessonSelect").value || null,
        message,
        history: state.chatHistory.slice(-8)
      }
    });
    thinking.textContent = reply;
    await window.renderMath?.(thinking);
    state.chatHistory.push({ role: "tutor", content: reply });
    if (state.chatHistory.length > 20) state.chatHistory = state.chatHistory.slice(-20);
    if (state.speakOn) speak(reply);
  } catch (e) {
    thinking.textContent = `تعذر: ${e.message}`;
  }
}

/* Speech synthesis (Arabic TTS when the browser supports it) */
function speak(text) {
  if (!state.speakOn || !("speechSynthesis" in window)) return;
  try {
    const u = new SpeechSynthesisUtterance(String(text).slice(0, 500));
    u.lang = "ar-SA";
    speechSynthesis.cancel();
    speechSynthesis.speak(u);
  } catch {
    /* TTS is optional */
  }
}

/* Speech recognition (voice input) */
function setupMic() {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const btn = $("#micBtn");
  const hint = $("#micHint");
  if (!SR) {
    btn.disabled = true;
    btn.title = "المتصفح لا يدعم الإدخال الصوتي";
    hint.textContent = "متصفحك لا يدعم الإدخال الصوتي — استخدم الكتابة (يعمل الإدخال الصوتي في Chrome و Edge).";
    return;
  }
  const rec = new SR();
  rec.lang = "ar-SA";
  rec.continuous = false;
  rec.interimResults = false;
  state.recognition = rec;

  btn.addEventListener("click", () => {
    if (btn.dataset.listening === "1") {
      rec.stop();
      return;
    }
    try {
      rec.start();
      btn.dataset.listening = "1";
      btn.textContent = "⏹️";
      hint.textContent = "🎙️ أستمع إليك… تكلم الآن";
    } catch {
      hint.textContent = "تعذر بدء التسجيل، حاول مجدداً";
    }
  });
  rec.onresult = (e) => {
    const text = e.results[0][0].transcript;
    hint.textContent = `سمعت: ${text}`;
    sendChat(text);
  };
  rec.onerror = (e) => {
    hint.textContent =
      e.error === "not-allowed"
        ? "لم تُمنح صلاحية الميكروفون — فعّلها من إعدادات المتصفح"
        : `خطأ صوتي: ${e.error}`;
  };
  rec.onend = () => {
    btn.dataset.listening = "0";
    btn.textContent = "🎤";
    if (hint.textContent.startsWith("🎙️")) hint.textContent = "";
  };
}

/* ------------------------- progress + plan ------------------------- */

async function loadProgress() {
  if (!state.student) return toast("سجّل اسمك أولاً");
  try {
    const { mastery, recentAttempts } = await api(`students/${state.student.id}/overview`);
    const mastered = mastery.filter((m) => m.mastered_at).length;
    const inProgress = mastery.filter((m) => !m.mastered_at && m.attempts > 0).length;
    const scores = recentAttempts.map((a) => a.score);
    const avg = scores.length ? Math.round(scores.reduce((a, b) => a + b, 0) / scores.length) : 0;
    const totalLessons = state.subject?.units?.reduce((acc, u) => acc + (u.lessons || []).length, 0) || 0;

    $("#progressStats").innerHTML = `
      <div class="stat"><div class="num">${mastered}/${totalLessons}</div><div class="lbl">دروس متقنة</div></div>
      <div class="stat"><div class="num">${avg}٪</div><div class="lbl">متوسط النتائج</div></div>
      <div class="stat"><div class="num">${recentAttempts.length}</div><div class="lbl">محاولات حديثة</div></div>
      <div class="stat"><div class="num">${inProgress}</div><div class="lbl">قيد التعلم</div></div>
    `;

    const byLesson = new Map(mastery.filter((m) => !m.subject_id || m.subject_id === state.subjectId).map((m) => [m.lesson_id, m]));
    $("#progressLessons").innerHTML = (state.subject?.units || [])
      .flatMap((u) => u.lessons || [])
      .map((l) => {
        const m = byLesson.get(l.id);
        const pct = m ? Math.round(Number(m.score_pct)) : 0;
        return `<div class="lesson">
          <span class="title">${l.title}</span>
          <span class="meta">
            <span class="progressbar"><div style="width:${pct}%"></div></span>
            ${m?.mastered_at ? `<span class="pill ok">متقن ✓</span>` : m ? `<span class="pill ${pct >= 60 ? "warn" : "bad"}">${pct}٪ · مستوى ${m.level}</span>` : `<span class="hint">لم يبدأ</span>`}
            <span class="hint">${m ? `${m.attempts} محاولة` : ""}</span>
          </span>
        </div>`;
      })
      .join("");

    $("#attemptsList").innerHTML = recentAttempts.length
      ? recentAttempts
          .map(
            (a) => `<div class="lesson">
              <span class="title">${lessonTitle(a.lessonId) || "تدريب"}</span>
              <span class="meta">
                <span class="pill ${a.score >= 85 ? "ok" : a.score >= 60 ? "warn" : "bad"}">${a.score}٪</span>
                <span class="hint">${new Date(a.finishedAt).toLocaleString("ar")}</span>
                ${a.weakSkills?.length ? a.weakSkills.map((s) => `<span class="pill bad">${s}</span>`).join("") : ""}
              </span>
            </div>`
          )
          .join("")
      : `<p class="hint">لا توجد محاولات بعد — ابدأ أول تدريب من صفحة الدروس.</p>`;
  } catch (e) {
    toast(e.message);
  }
}

function lessonTitle(id) {
  for (const u of state.subject?.units || []) {
    for (const l of u.lessons || []) if (l.id === id) return l.title;
  }
  return null;
}

async function buildPlan() {
  if (!state.student) return toast("سجّل اسمك أولاً");
  const btn = $("#buildPlanBtn");
  busy(btn, true, "المخطط يبني خطتك…");
  try {
    const { plan } = await api(`students/${state.student.id}/plan/${state.subjectId}`);
    const label = {
      study_new: ["درس جديد", "a4"],
      restudy: ["إعادة شرح", "a3"],
      practice_harder: ["تدريب أصعب", "a2"],
      quick_review: ["مراجعة سريعة", "a1"]
    };
    $("#planArea").innerHTML = plan
      .map(
        (p) => `
      <div class="plan-item">
        <span class="act ${label[p.action]?.[1] || "a4"}">${label[p.action]?.[0] || p.action}</span>
        <div style="flex:1;min-width:200px">
          <b>${p.lessonTitle}</b> <span class="hint">(${p.unitTitle})</span>
          <div class="hint">${p.reason}</div>
          ${p.weakSkills?.length ? p.weakSkills.map((s) => `<span class="pill bad">${s}</span>`).join(" ") : ""}
        </div>
        ${p.currentScore != null ? `<span class="pill ${p.currentScore >= 85 ? "ok" : "warn"}">${p.currentScore}٪</span>` : ""}
      </div>`
      )
      .join("");
  } catch (e) {
    toast(e.message);
  } finally {
    busy(btn, false);
  }
}

/* ------------------------- views ------------------------- */

function showView(name) {
  for (const v of ["home", "lessons", "tutor", "progress", "plan"]) {
    $(`#view-${v}`).classList.toggle("hidden", v !== name);
  }
  $$("nav.main button").forEach((b) => b.classList.toggle("active", b.dataset.view === name));
  if (name === "progress") loadProgress();
  if (name === "plan" && !$("#planArea").innerHTML) buildPlan();
}

function escapeHtml(s) {
  return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function escapeAttr(s) {
  return escapeHtml(s);
}

/* ------------------------- wire up ------------------------- */

function init() {
  loadHome();

  $$("nav.main button").forEach((b) => b.addEventListener("click", () => showView(b.dataset.view)));
  $("#startBtn").addEventListener("click", startLearning);
  $("#trackSelect").addEventListener("change", refreshSubjectOptions);
  $("#gradeSelect").addEventListener("change", refreshSubjectOptions);

  $$("#styleTabs button").forEach((b) =>
    b.addEventListener("click", () => {
      $$("#styleTabs button").forEach((x) => x.classList.remove("active"));
      b.classList.add("active");
      explainLesson(b.dataset.style);
    })
  );
  $("#reexplainBtn").addEventListener("click", () => explainLesson(null, true));
  $("#quizBtn").addEventListener("click", () => startQuiz());
  $("#askTutorBtn").addEventListener("click", () => {
    showView("tutor");
    if (state.lesson) $("#chatLessonSelect").value = state.lesson.id;
    $("#chatInput").focus();
  });
  $("#submitQuizBtn").addEventListener("click", submitQuiz);
  $("#nextRoundBtn").addEventListener("click", () => startQuiz());
  $("#resultReexplainBtn").addEventListener("click", () => {
    explainLesson(null, true);
    $("#lessonCard").scrollIntoView({ behavior: "smooth" });
  });
  $("#resultQuizBtn").addEventListener("click", () => {
    const weak = state.lastResult?.weakSkills || [];
    startQuiz(weak);
  });

  $("#chatForm").addEventListener("submit", (e) => {
    e.preventDefault();
    sendChat($("#chatInput").value);
  });
  $("#speakToggleBtn").addEventListener("click", () => {
    state.speakOn = !state.speakOn;
    $("#speakToggleBtn").textContent = `🔊 تشغيل نطق الردود: ${state.speakOn ? "مفتوح" : "مغلق"}`;
    if (!state.speakOn && "speechSynthesis" in window) speechSynthesis.cancel();
  });
  $("#buildPlanBtn").addEventListener("click", buildPlan);

  setupMic();

  // restore previous student session (pick a ready subject for their saved grade)
  const saved = localStorage.getItem("st_student");
  if (saved) {
    try {
      state.student = JSON.parse(saved);
      if (curriculumMap) {
        const grade = state.student.grade || "g6";
        const trackId = state.student.curriculum === "azhar" ? "azhar" : "general";
        $("#trackSelect").value = trackId;
        $("#gradeSelect").value = grade;
        refreshSubjectOptions();
      }
      const subjectId = $("#subjectSelectHome").value || "math-g6-national";
      selectSubject(subjectId).then(() => {
        $("#studentName").value = state.student.name;
        toast(`عدنا يا ${state.student.name} 👋`);
      });
    } catch {
      localStorage.removeItem("st_student");
    }
  }
}

document.addEventListener("DOMContentLoaded", init);

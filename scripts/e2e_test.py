#!/usr/bin/env python3
"""E2E flow test against the local dev server (no AI keys needed)."""
import json
import sys
import urllib.request

BASE = "http://localhost:3456"
passed = 0
failed = 0


def call(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{BASE}{path}", data=data, method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode() or "{}")


def check(name, cond, extra=""):
    global passed, failed
    if cond:
        passed += 1
        print(f"  ✅ {name}")
    else:
        failed += 1
        print(f"  ❌ {name} {extra}")


print("== E2E: full mastery loop ==")

s, h = call("GET", "/api/health")
check("health ok", s == 200 and h.get("ok") and h["agents"] == 8)

s, subs = call("GET", "/api/subjects")
check("subjects listed", s == 200 and len(subs["subjects"]) >= 1)

s, lesson = call("GET", "/api/subjects/math-g6-national/lessons/l1")
check("lesson fetched", s == 200 and lesson["lesson"]["title"])

s, stu = call("POST", "/api/students", {"name": "سارة", "grade": "grade6", "curriculum": "national"})
check("student created", s == 200 and stu["student"]["id"])
student_id = stu["student"]["id"]

s, exp = call("POST", "/api/explain", {"subjectId": "math-g6-national", "lessonId": "l1", "style": "simple"})
check("explanation (template)", s == 200 and len(exp.get("explanation", "")) > 30)

s, rexp = call("POST", "/api/reexplain", {"subjectId": "math-g6-national", "lessonId": "l1", "weakSkills": ["توحيد المقامات"]})
check("re-explanation", s == 200 and rexp.get("reExplanation"))

s, quiz = call("POST", "/api/quiz", {"subjectId": "math-g6-national", "lessonId": "l1", "studentId": student_id, "count": 5})
check("quiz generated", s == 200 and len(quiz.get("questions", [])) == 5)
check("answer key not leaked", "answerKey" not in quiz)

# get the right answers from admin test view (server-side key) to simulate a perfect student
s, adm = call("GET", f"/api/admin/tests/{quiz['testId']}/attempt")
# grade with deliberately wrong answers
answers = {q["id"]: "000" for q in quiz["questions"]}
s, graded = call("POST", "/api/quiz/grade", {"testId": quiz["testId"], "studentId": student_id, "answers": answers})
check("graded with errors", s == 200 and graded["scorePct"] == 0)
check("error analysis present", graded.get("errorAnalysis", {}).get("hasErrors"))
check("mastery next step", graded.get("nextStep", {}).get("decision") in {"re_explain", "retry"})
check("needs re-explanation flag", graded["nextStep"].get("needsReExplanation"))

# second round: all correct → level up
s, quiz2 = call("POST", "/api/quiz", {"subjectId": "math-g6-national", "lessonId": "l1", "studentId": student_id, "count": 5})
s, adm2 = call("GET", f"/api/admin/tests/{quiz2['testId']}/attempt")
# fetch answers from factory answer_key route instead: use per-question key from grade of a full attempt
# (use the exam factory which returns the answer key directly)
s, exam = call("POST", "/api/factory/produce", {"kind": "exam", "subjectId": "math-g6-national", "lessonIds": ["l1"], "count": 5})
check("factory exam + key", s == 200 and len(exam.get("answerKey", {}).get("items", [])) >= 1)

# find correct answers for quiz2 questions from the diagnostic: grade empty → expected shown
s, graded2 = call("POST", "/api/quiz/grade", {"testId": quiz2["testId"], "studentId": student_id, "answers": {}})
for pq in graded2.get("perQuestion", []):
    pass
# now build perfect answers using perQuestion.expected
perfect = {pq["qid"]: pq["expected"] for pq in graded2["perQuestion"] if pq.get("expected")}
s, quiz3 = call("POST", "/api/quiz", {"subjectId": "math-g6-national", "lessonId": "l1", "studentId": student_id, "count": 5, "difficulty": 1})
s, g3 = call("POST", "/api/quiz/grade", {"testId": quiz3["testId"], "studentId": student_id, "answers": {}})
perfect3 = {pq["qid"]: pq["expected"] for pq in g3["perQuestion"] if pq.get("expected")}
s, quiz4 = call("POST", "/api/quiz", {"subjectId": "math-g6-national", "lessonId": "l1", "studentId": student_id, "count": 5, "difficulty": 1})
s, g4 = call("POST", "/api/quiz/grade", {"testId": quiz4["testId"], "studentId": student_id, "answers": perfect3 if False else {}})
perfect4 = {pq["qid"]: pq["expected"] for pq in g4["perQuestion"] if pq.get("expected")}
s, quiz5 = call("POST", "/api/quiz", {"subjectId": "math-g6-national", "lessonId": "l1", "studentId": student_id, "count": 5, "difficulty": 1})
s, g5 = call("POST", "/api/quiz/grade", {"testId": quiz5["testId"], "studentId": student_id, "answers": perfect4})
check("perfect score round", s == 200 and g5["scorePct"] == 100, f"got {g5.get('scorePct')}")
check("decision level_up/mastered", g5["nextStep"]["decision"] in {"level_up", "mastered", "pass"}, f"got {g5['nextStep']['decision']}")

# chat
s, chat = call("POST", "/api/chat", {"studentId": student_id, "subjectId": "math-g6-national", "lessonId": "l1", "message": "ما هو جمع الكسور المتشابهة؟"})
check("chat reply", s == 200 and len(chat.get("reply", "")) > 10)

# study plan
s, plan = call("GET", f"/api/students/{student_id}/plan/math-g6-national")
check("study plan", s == 200 and len(plan["plan"]) == 7)

# overview shows mastery
s, ov = call("GET", f"/api/students/{student_id}/overview")
check("overview mastery tracked", s == 200 and len(ov["mastery"]) >= 1 and len(ov["recentAttempts"]) >= 3)

# admin flows
s, reps = call("GET", f"/api/admin/students/{student_id}/report?subjectId=math-g6-national")
check("diagnostic report", s == 200 and reps["report"]["overview"]["totalAttempts"] >= 3)
s, t = call("POST", "/api/admin/tests", {"subjectId": "math-g6-national", "lessonIds": ["l1", "l2"], "count": 6, "isAssignment": True})
check("admin creates assignment", s == 200 and t["testId"])

# factory outputs
s, outs = call("GET", "/api/factory/outputs")
check("factory outputs saved", s == 200 and len(outs["outputs"]) >= 2)

# static pages
for page, name in [("/", "student page"), ("/dashboard", "dashboard"), ("/factory", "factory page")]:
    try:
        with urllib.request.urlopen(f"{BASE}{page}", timeout=10) as r:
            body = r.read().decode()
            check(name, r.status == 200 and "lang=\"ar\"" in body and "dir=\"rtl\"" in body)
    except Exception as e:
        check(name, False, str(e))

with urllib.request.urlopen(f"{BASE}/app.js", timeout=10) as r:
    check("app.js served", r.status == 200)

print(f"\n== core: {passed} passed, {failed} failed ==")


def extra_checks():
    """New: curriculum map + pipeline endpoints."""
    global passed, failed

    def check(name, cond, extra=""):
        global passed, failed
        if cond:
            passed += 1
            print(f"  ✅ {name}")
        else:
            failed += 1
            print(f"  ❌ {name} {extra}")

    print("== E2E: curriculum map + pipeline ==")
    s, m = call("GET", "/api/curriculum/map")
    check("map 2 tracks 9 grades", s == 200 and len(m["map"]["tracks"]) == 2 and len(m["map"]["grades"]) == 9)
    general = m["map"]["tracks"][0]
    nahw = [x for x in m["map"]["tracks"][1]["grades"]["g6"] if x["key"] == "nahw"]
    check("azhar nahw g6 ready", bool(nahw) and nahw[0]["ready"] is True)

    s, ag = call("GET", "/api/pipeline/agents")
    check("pipeline agents = 8", s == 200 and len(ag["agents"]) == 8)

    s, st = call("GET", "/api/pipeline/status")
    check("pipeline status lists curricula", s == 200 and len(st["curricula"]) >= 4)

    s, bad = call("POST", "/api/pipeline/run", {"subject": ""})
    check("pipeline run validates", s == 400)

    # seed curriculum for g7 math works end-to-end (lesson + quiz)
    s, lesson = call("GET", "/api/subjects/math-g7-national/lessons/l1")
    check("g7 lesson fetched", s == 200 and lesson["lesson"]["title"])
    s, stu = call("POST", "/api/students", {"name": "طالب سابع", "grade": "g7"})
    sid = stu["student"]["id"]
    s, quiz = call("POST", "/api/quiz", {"subjectId": "math-g7-national", "lessonId": "l1", "studentId": sid, "count": 4, "difficulty": 1})
    check("g7 quiz generated", s == 200 and len(quiz.get("questions", [])) >= 1)

    # azhar nahw quiz too
    s, quiz2 = call("POST", "/api/quiz", {"subjectId": "nahw-g6-azhar", "lessonId": "l1", "studentId": sid, "count": 3, "difficulty": 1})
    check("azhar nahw quiz generated", s == 200 and len(quiz2.get("questions", [])) >= 1)

    # pipeline page
    try:
        with urllib.request.urlopen(f"{BASE}/pipeline", timeout=10) as r:
            body = r.read().decode()
            check("pipeline page served", r.status == 200 and "خط تجميع المناهج" in body)
    except Exception as e:
        check("pipeline page served", False, str(e))


extra_checks()
print(f"\n== TOTAL: {passed} passed, {failed} failed ==")
sys.exit(1 if failed else 0)

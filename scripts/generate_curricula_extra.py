#!/usr/bin/env python3
"""
Generate additional seed curricula with programmatically-computed question banks:

1. math-g7-national  — رياضيات الصف الأول الإعدادي (تعليم عام)
   Units per the Egyptian curriculum: الأعداد والعمليات، الجبر، الإحصاء، الهندسة والقياس
2. math-g9-national  — رياضيات الصف الثالث الإعدادي (تعليم عام)
   Units: العلاقات والدوال، النسبة والتناسب، الهندسة وحساب المثلثات، الإحصاء، الجبر
3. nahw-g6-azhar     — النحو للصف السادس الابتدائي الأزهري
   المبتدأ والخبر، الفاعل والمفعول به، الحالات الإعرابية...

Every math answer is computed in code; Arabic grammar answers follow
standard i'rab rules with explicit reasoning. Validated by validate_curriculum.py.
"""
import json
import random
from pathlib import Path

random.seed(7)
OUT_DIR = Path(__file__).resolve().parent.parent / "data" / "curricula"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def q_mcq(qid, prompt, options, answer, explanation, skill, difficulty):
    return {"id": qid, "kind": "mcq", "difficulty": difficulty, "prompt": prompt,
            "options": options, "answer": answer, "explanation": explanation, "skill": skill}


def q_tf(qid, prompt, answer, explanation, skill, difficulty):
    return {"id": qid, "kind": "truefalse", "difficulty": difficulty, "prompt": prompt,
            "options": ["صح", "خطأ"], "answer": answer, "explanation": explanation, "skill": skill}


def q_short(qid, prompt, answer, explanation, skill, difficulty):
    return {"id": qid, "kind": "short", "difficulty": difficulty, "prompt": prompt,
            "options": [], "answer": answer, "explanation": explanation, "skill": skill}


def shuffle_options(correct, wrongs):
    opts = [correct] + [w for w in wrongs if w != correct][:3]
    random.shuffle(opts)
    return opts, correct


def make_counter(prefix):
    state = {"i": 0}

    def nid():
        state["i"] += 1
        return f"{prefix}-q{state['i']}"
    return nid


# ======================================================================
# Grade 7 (first preparatory) math
# ======================================================================

def g7_integers(nid):
    qs = []
    # comparing/ordering
    for _ in range(3):
        a, b = random.randint(-15, -1), random.randint(-15, 15)
        if a == b:
            b += 2
        smaller = min(a, b)
        correct = str(smaller)
        opts, correct = shuffle_options(correct, [str(max(a, b)), str(a + b), str(a - b)])
        qs.append(q_mcq(nid(), f"أي العددين أصغر: {a} أم {b}؟", opts, correct,
                        f"على خط الأعداد يقع الأصغر يسار الأكبر؛ {smaller} < {max(a, b)}.",
                        "مقارنة الأعداد الصحيحة", 1))
    # add/sub with negatives
    for _ in range(3):
        a = random.randint(-20, 20)
        b = random.randint(-20, 20)
        c = a - b
        correct = str(c)
        opts, correct = shuffle_options(correct, [str(a + b), str(b - a), str(-c if c else c + 1)])
        qs.append(q_mcq(nid(), f"احسب: ({a}) − ({b}) = ؟", opts, correct,
                        f"({a}) − ({b}) = {a} + ({-b}) = {c}.",
                        "طرح الأعداد الصحيحة", 2))
    # multiplication of three signs
    for _ in range(3):
        a, b, c = (random.choice([-1, 1]) * random.randint(2, 9) for _ in range(3))
        r = a * b * c
        qs.append(q_short(nid(), f"احسب: ({a}) × ({b}) × ({c}) = ؟ (اكتب الناتج)", str(r),
                          f"نضرب المقدارين: {abs(a)}×{abs(b)}×{abs(c)} = {abs(r)}، والإشارات: "
                          f"{'موجبة لأن عدد السوالب زوجي' if (a<0)+(b<0)+(c<0) % 2 == 0 or r > 0 else 'سالبة لأن عدد السوالب فردي'}.",
                          "ضرب الأعداد الصحيحة", 3))
    qs.append(q_tf(nid(), "العدد السالب دائماً أصغر من الصفر.",
                   "صح", "كل سالب يقع يسار الصفر على خط الأعداد.", "خط الأعداد", 1))
    return qs


def g7_algebra(nid):
    qs = []
    # evaluate 2x + 3
    for _ in range(3):
        x = random.randint(2, 10)
        a, b = random.randint(2, 5), random.randint(1, 9)
        val = a * x + b
        correct = str(val)
        opts, correct = shuffle_options(correct, [str(a * x), str(a + x + b), str(val + a)])
        qs.append(q_mcq(nid(), f"إذا كان س = {x} فما قيمة المقدار {a}س + {b}؟", opts, correct,
                        f"{a}×{x} + {b} = {a*x} + {b} = {val}.",
                        "قيمة مقدار جبري", 1))
    # like terms
    for _ in range(3):
        a, b = random.randint(2, 9), random.randint(2, 9)
        s = a + b
        correct = f"{s}س"
        opts, correct = shuffle_options(correct, [f"{a*b}س", f"{s}س²", f"{a}س + {b}"])
        qs.append(q_mcq(nid(), f"بسّط: {a}س + {b}س = ؟", opts, correct,
                        f"حدان متشابهان: نجمع المعاملين {a} + {b} = {s} مع بقاء المتغير س.",
                        "الحدود المتشابهة", 2))
    # simple equation
    for _ in range(3):
        a = random.randint(2, 9)
        x = random.randint(2, 12)
        b = a * x
        qs.append(q_short(nid(), f"حل المعادلة: {a}س = {b} (اكتب قيمة س فقط)", str(x),
                          f"نقسم الطرفين على {a}: س = {b} ÷ {a} = {x}.",
                          "حل معادلة من الدرجة الأولى", 3))
    qs.append(q_tf(nid(), "5س + 3ص حدان غير متشابهين.",
                   "صح", "المتغيران مختلفان (س، ص) فلا يجمعان.", "الحدود المتشابهة", 1))
    return qs


def g7_statistics(nid):
    qs = []
    for _ in range(3):
        n = random.choice([4, 5])
        mean = random.randint(5, 10)
        nums = [random.randint(1, 15) for _ in range(n - 1)]
        nums.append(mean * n - sum(nums))
        if nums[-1] < 0:
            nums = [x + 2 for x in nums[:-1]]
            nums.append(mean * n - sum(nums))
        random.shuffle(nums)
        correct = str(mean)
        opts, correct = shuffle_options(correct, [str(sum(nums)), str(max(nums)), str(min(nums))])
        qs.append(q_mcq(nid(), f"المتوسط الحسابي للأعداد: {', '.join(map(str, nums))} = ؟", opts, correct,
                        f"المجموع {sum(nums)} ÷ العدد {n} = {mean}.",
                        "المتوسط الحسابي", 1))
    for _ in range(2):
        n = 5
        nums = sorted(random.sample(range(1, 60), n))
        correct = str(nums[2])
        opts, correct = shuffle_options(correct, [str(nums[0]), str(nums[4]), str(sum(nums) // n)])
        qs.append(q_mcq(nid(), f"الوسيط للبيانات: {', '.join(map(str, nums))} = ؟", opts, correct,
                        f"بعد الترتيب القيمة الوسطى هي {nums[2]}.",
                        "الوسيط", 2))
    for _ in range(3):
        total = random.choice([20, 40, 50, 100])
        part = random.randint(3, total // 2)
        frac_num, frac_den = part, total
        from math import gcd
        g = gcd(frac_num, frac_den)
        correct = f"{frac_num//g}/{frac_den//g}"
        qs.append(q_short(nid(),
                          f"في فصل به {total} طالباً نجح {part} طالباً. ما الكسر الذي يمثل الناجحين؟ (اكتبه بالشكل أ/ب بأبسط صورة)",
                          correct,
                          f"الكسر {part}/{total} وبقسمة الطرفين على {g} يكون {correct}.",
                          "تمثيل البيانات بالكسور", 3))
    qs.append(q_tf(nid(), "المتوسط الحسابي = مجموع القيم ÷ عددها.",
                   "صح", "هذا هو تعريف المتوسط الحسابي.", "المتوسط الحسابي", 1))
    return qs


def g7_geometry(nid):
    qs = []
    for _ in range(3):
        # angle sum in triangle
        a, b = random.randint(30, 80), random.randint(30, 80)
        if a + b >= 150:
            b = 150 - a - random.randint(5, 20)
            if b < 20:
                a, b = 50, 60
        c = 180 - a - b
        correct = str(c)
        opts, correct = shuffle_options(correct, [str(a + b), "90", "360"])
        qs.append(q_mcq(nid(), f"مثلث قياسا زاويتين فيه {a}° و {b}°. ما قياس الزاوية الثالثة؟", opts, correct,
                        f"مجموع زوايا المثلث 180°: الزاوية الثالثة = 180 − ({a}+{b}) = {c}°.",
                        "مجموع زوايا المثلث", 1))
    for _ in range(3):
        base, height = random.randint(6, 20), random.randint(4, 16)
        area = base * height / 2
        correct = str(int(area)) if area == int(area) else str(area)
        opts, correct = shuffle_options(correct, [str(base * height), str(base + height), str(2 * (base + height))])
        qs.append(q_mcq(nid(), f"مثلث قاعدته {base} سم وارتفاعه {height} سم. ما مساحته؟", opts, correct,
                        f"المساحة = ({base} × {height}) ÷ 2 = {correct} سم².",
                        "مساحة المثلث", 2))
    for _ in range(3):
        # circle: circumference ≈ 2πr with π = 22/7
        r = random.choice([7, 14, 21, 3, 6])
        # use π ≈ 3.14 → keep it clean with r multiples of 7 and 22/7
        if r % 7 == 0:
            c = 2 * 22 * r // 7
            correct = str(c)
            expl = f"المحيط = 2πن = 2 × 22/7 × {r} = {c} سم (بوحدة π = 22/7)."
        else:
            area = 3.14 * r * r
            correct = str(round(area, 2))
            expl = f"المساحة = πن² = 3.14 × {r}² = {correct} سم²."
        qs.append(q_short(nid(),
                          f"دائرة نصف قطرها {r} سم. "
                          + (f"ما محيطها؟ (استخدم π = 22/7 واكتب الرقم فقط)" if r % 7 == 0 else f"ما مساحتها؟ (استخدم π = 3.14 واكتب الرقم فقط)"),
                          correct, expl, "الدائرة: المحيط والمساحة", 3))
    qs.append(q_tf(nid(), "مجموع زوايا المثلث يساوي 180°.",
                   "صح", "قاعدة ثابتة في هندسة إقليدس.", "مجموع زوايا المثلث", 1))
    return qs


G7_UNITS = [
    {"id": "u1", "title": "الوحدة الأولى: الأعداد والعمليات عليها",
     "lessons": [
         {"id": "l1", "title": "الأعداد الصحيحة والعمليات عليها",
          "summary": "تمثيل الأعداد الصحيحة على خط الأعداد ومقارنتها وإجراء العمليات عليها.",
          "content": "قاعدة 1: خط الأعداد — الأعداد تزداد كلما اتجهنا يميناً؛ كل سالب أصغر من أي موجب.\n"
                     "قاعدة 2: الجمع بإشارتين مختلفتين — نطرح المقدارين ونأخذ إشارة الأكبر.\n"
                     "مثال: (−7) + 3 = −4.\n"
                     "قاعدة 3: الطرح — نحول الطرح إلى جمع للمقابل: أ − ب = أ + (−ب).\n"
                     "قاعدة 4: الضرب والقسمة — الإشارتان المتشابهتان تعطيان موجباً والمختلفتان تعطيان سالباً.",
          "skills": ["مقارنة الأعداد الصحيحة", "طرح الأعداد الصحيحة", "ضرب الأعداد الصحيحة", "خط الأعداد"],
          "prerequisites": [], "questions": []},
     ]},
    {"id": "u2", "title": "الوحدة الثانية: الجبر",
     "lessons": [
         {"id": "l2", "title": "المقادير الجبرية والمعادلات",
          "summary": "الحدود المتشابهة وتبسيط المقادير وحل معادلات من الدرجة الأولى.",
          "content": "قاعدة 1: الحد المتشابه لهما نفس المتغير — يجمع المعاملان: 3س + 5س = 8س.\n"
                     "قاعدة 2: قيمة مقدار جبري — نعوض المتغير بقيمته: إذا س=4 فإن 2س+3 = 11.\n"
                     "قاعدة 3: حل المعادلة — نعزل المتغير باستخدام العمليات العكسية.\n"
                     "مثال: 3س = 12 ← س = 4.",
          "skills": ["قيمة مقدار جبري", "الحدود المتشابهة", "حل معادلة من الدرجة الأولى"],
          "prerequisites": ["l1"], "questions": []},
     ]},
    {"id": "u3", "title": "الوحدة الثالثة: الإحصاء",
     "lessons": [
         {"id": "l3", "title": "مقاييس النزعة المركزية وتمثيل البيانات",
          "summary": "المتوسط الحسابي والوسيط وتمثيل البيانات بالكسور والجداول.",
          "content": "قاعدة 1: المتوسط = المجموع ÷ العدد.\n"
                     "قاعدة 2: الوسيط — القيمة الوسطى بعد الترتيب.\n"
                     "قاعدة 3: تمثيل جزء من كل بكسر: الجزء/الكل ثم تبسيط.",
          "skills": ["المتوسط الحسابي", "الوسيط", "تمثيل البيانات بالكسور"],
          "prerequisites": [], "questions": []},
     ]},
    {"id": "u4", "title": "الوحدة الرابعة: الهندسة والقياس",
     "lessons": [
         {"id": "l4", "title": "المثلثات والدوائر",
          "summary": "مجموع زوايا المثلث ومساحته ومحيط الدائرة ومساحتها.",
          "content": "قاعدة 1: مجموع زوايا المثلث = 180°.\n"
                     "قاعدة 2: مساحة المثلث = (القاعدة × الارتفاع) ÷ 2.\n"
                     "قاعدة 3: محيط الدائرة = 2πن والمساحة = πن² حيث π ≈ 22/7 أو 3.14.\n"
                     "مثال: ن=7 → المحيط = 2×22/7×7 = 44 سم.",
          "skills": ["مجموع زوايا المثلث", "مساحة المثلث", "الدائرة: المحيط والمساحة"],
          "prerequisites": [], "questions": []},
     ]},
]

G7_GENERATORS = {"l1": g7_integers, "l2": g7_algebra, "l3": g7_statistics, "l4": g7_geometry}


# ======================================================================
# Grade 9 (third preparatory) math
# ======================================================================

def g9_relations(nid):
    qs = []
    for _ in range(3):
        # ordered pair satisfies y = ax + b
        a, b = random.randint(2, 5), random.randint(-6, 6)
        x = random.randint(-5, 5)
        y = a * x + b
        correct = f"({x}, {y})"
        wrongs = [f"({x}, {y+1})", f"({x+1}, {y})", f"({-x}, {y})"]
        opts, correct = shuffle_options(correct, wrongs)
        qs.append(q_mcq(nid(), f"إذا كانت ص = {a}س + {b} فما قيمة ص عندما س = {x}؟ (اكتب الزوج المرتب (س، ص))",
                        opts, correct,
                        f"ص = {a}×({x}) + {b} = {y} فالزوج المرتب ({x}, {y}).",
                        "الدالة الخطية", 1))
    for _ in range(3):
        a = random.randint(2, 6)
        b = random.randint(-9, 9)
        root = -b / a
        if root != int(root):
            b = -a * random.randint(1, 9)
            root = -b / a
        correct = str(int(root))
        opts, correct = shuffle_options(correct, [str(-int(root)), str(int(b)), str(a)])
        qs.append(q_mcq(nid(), f"ما حل المعادلة {a}س + {b} = 0؟", opts, correct,
                        f"{a}س = {b*-1} ← س = {correct}.",
                        "أصفار الدالة", 2))
    for _ in range(3):
        x1, y1 = random.randint(-4, 4), random.randint(-4, 4)
        x2 = x1 + random.randint(1, 4)
        # line through with slope 2 or 3
        m = random.choice([2, 3])
        y2 = y1 + m * (x2 - x1)
        qs.append(q_short(nid(),
                          f"يمر خط مستقيم بالنقطتين ({x1}, {y1}) و ({x2}, {y2}). ما ميله؟ (اكتب الرقم فقط)",
                          str(m),
                          f"الميل = (ص₂ − ص₁) ÷ (س₂ − س₁) = ({y2} − {y1}) ÷ ({x2} − {x1}) = {y2 - y1} ÷ {x2 - x1} = {m}.",
                          "ميل المستقيم", 3))
    qs.append(q_tf(nid(), "الدالة الخطية رسمها البياني خط مستقيم.",
                   "صح", "ص = أس + ب تمثل خطاً مستقيماً بميل أ.", "الدالة الخطية", 1))
    return qs


def g9_ratio(nid):
    qs = []
    for _ in range(3):
        k = random.randint(2, 6)
        a, b = k * random.randint(1, 6), k * random.randint(1, 6)
        if a == b:
            b += k
        from math import gcd
        g = gcd(a, b)
        correct = f"{a//g}:{b//g}"
        opts, correct = shuffle_options(correct, [f"{a}:{b}", f"{b//g}:{a//g}", f"{a//g+1}:{b//g+1}"])
        qs.append(q_mcq(nid(), f"بسّط النسبة {a} : {b}.", opts, correct,
                        f"قسمة الطرفين على {g} تعطي {correct}.",
                        "تبسيط النسبة", 1))
    for _ in range(3):
        r1, r2, r3 = (random.randint(1, 4) for _ in range(3))
        if len({r1, r2, r3}) < 2:
            r3 += 1
        unit = random.choice([10, 15, 20, 25])
        total = (r1 + r2 + r3) * unit
        s1 = r1 * unit
        correct = str(s1)
        opts, correct = shuffle_options(correct, [str(r2 * unit), str(total // 3), str(total - s1)])
        qs.append(q_mcq(nid(), f"قُسم مبلغ {total} جنيهاً بين ثلاثة أشخاص بنسبة {r1} : {r2} : {r3}. كم نصيب الأول؟",
                        opts, correct,
                        f"مجموع الأجزاء {r1+r2+r3}، قيمة الجزء = {total}÷{r1+r2+r3} = {unit}، نصيب الأول = {r1}×{unit} = {correct}.",
                        "التقسيم بالنسبة", 2))
    for _ in range(3):
        price = random.choice([120, 240, 360, 500])
        pct = random.choice([10, 15, 20, 25])
        inc = price * (100 + pct) // 100
        qs.append(q_short(nid(),
                          f"سعر سلعة {price} جنيهاً وارتفع بنسبة {pct}٪. ما السعر الجديد؟ (اكتب الرقم فقط)",
                          str(inc),
                          f"الزيادة = {price}×{pct}/100 = {price*pct//100}، السعر الجديد = {price} + {price*pct//100} = {inc}.",
                          "النسبة المئوية والتغير", 3))
    qs.append(q_tf(nid(), "إذا زاد عدد بنسبة 20٪ من قيمة أولية 100 يصبح 120.",
                   "صح", "20٪ من 100 = 20، والجديد 100+20 = 120.", "النسبة المئوية والتغير", 1))
    return qs


def g9_geometry(nid):
    qs = []
    # pythagoras
    triples = [(3, 4, 5), (6, 8, 10), (5, 12, 13), (9, 12, 15), (8, 15, 17)]
    for _ in range(3):
        a, b, c = random.choice(triples)
        correct = str(c)
        opts, correct = shuffle_options(correct, [str(a + b), str(c + 1), str(b)])
        qs.append(q_mcq(nid(), f"مثلث قائم الضلعان القائمان {a} سم و {b} سم. ما طول الوتر؟", opts, correct,
                        f"نظرية فيثاغورس: الوتر² = {a}² + {b}² = {a*a} + {b*b} = {c*c} ← الوتر = {c}.",
                        "نظرية فيثاغورس", 2))
    for _ in range(3):
        a, b, c = random.choice(triples)
        correct = str(a)
        opts, correct = shuffle_options(correct, [str(b), str(c - b), str(a + 1)])
        qs.append(q_mcq(nid(), f"مثلث قائم وتره {c} سم وأحد ضلعي القائمة {b} سم. ما الضلع الآخر؟", opts, correct,
                        f"الضلع² = {c}² − {b}² = {c*c} − {b*b} = {a*a} ← الضلع = {a}.",
                        "نظرية فيثاغورس عكسياً", 3))
    for _ in range(3):
        # sin/cos of standard 30-60-90 or 45-45-90 triangles
        choice = random.choice(["sin30", "cos60", "tan45", "sin45"])
        table = {"sin30": ("جا 30° = ؟", "0.5", "جا 30 = 1/2 = 0.5"),
                 "cos60": ("جتا 60° = ؟", "0.5", "جتا 60 = 1/2 = 0.5"),
                 "tan45": ("ظا 45° = ؟", "1", "ظا 45 = 1"),
                 "sin45": ("جا 45° = ؟ (اكتب القيمة التقريبية)", "0.71", "جا 45 = 1/√2 ≈ 0.71")}
        prompt, correct, expl = table[choice]
        opts, correct = shuffle_options(correct, ["1", "0.5", "0.71", "0.87"][:3] if correct in ("0.5", "0.71") else ["0.5", "0.71", "1.41"][:3])
        qs.append(q_mcq(nid(), prompt, opts, correct, expl, "النسب المثلثية", 3))
    qs.append(q_tf(nid(), "في المثلث القائم، مربع الوتر يساوي مجموع مربعي الضلعين الآخرين.",
                   "صح", "هذا نص نظرية فيثاغورس.", "نظرية فيثاغورس", 1))
    return qs


def g9_algebra(nid):
    qs = []
    # expand (x+a)(x+b)
    for _ in range(3):
        a, b = random.randint(1, 6), random.randint(1, 6)
        correct = f"س² + {a+b}س + {a*b}"
        wrongs = [f"س² + {a*b}س + {a+b}", f"س² + {a+b}س + {a+b}", f"س² − {a+b}س + {a*b}"]
        opts, correct = shuffle_options(correct, wrongs)
        qs.append(q_mcq(nid(), f"فكّ الضرب: (س + {a})(س + {b}) = ؟", opts, correct,
                        f"(س+أ)(س+ب) = س² + (أ+ب)س + أب = س² + {a+b}س + {a*b}.",
                        "فك الأقواس", 2))
    # factor simple x² + (a+b)x + ab
    for _ in range(3):
        a, b = random.randint(1, 7), random.randint(1, 7)
        correct = f"(س + {a})(س + {b})"
        wrongs = [f"(س − {a})(س − {b})", f"(س + {a})(س − {b})", f"(س + {a+b})(س + {a*b})"]
        opts, correct = shuffle_options(correct, wrongs)
        qs.append(q_mcq(nid(), f"حلّل إلى العوامل: س² + {a+b}س + {a*b} = ؟", opts, correct,
                        f"نبحث عن عددين حاصل ضربهما {a*b} ومجموعهما {a+b} وهما {a} و {b}.",
                        "تحليل المثلوثات", 2))
    # solve quadratic by factoring
    for _ in range(3):
        a, b = random.randint(1, 6), random.randint(1, 6)
        qs.append(q_short(nid(),
                          f"حل المعادلة: س² + {a+b}س + {a*b} = 0 (اكتب الحل الأصغر فقط)",
                          str(-max(a, b)),
                          f"التحليل: (س+{a})(س+{b}) = 0 ← س = −{a} أو س = −{b}؛ الأصغر −{max(a,b)}.",
                          "حل المعادلة التربيعية بالتحليل", 3))
    qs.append(q_tf(nid(), "س² − 9 = (س − 3)(س + 3).",
                   "صح", "فرق مربعين: أ² − ب² = (أ−ب)(أ+ب).", "فرق مربعين", 1))
    return qs


G9_UNITS = [
    {"id": "u1", "title": "الوحدة الأولى: العلاقات والدوال",
     "lessons": [
         {"id": "l1", "title": "الدوال الخطية والميل",
          "summary": "الزوج المرتب والدمالة الخطية والميل وأصفار الدالة.",
          "content": "قاعدة 1: الدالة تربط كل س بقيمة واحدة ص.\n"
                     "قاعدة 2: الميل = (ص₂ − ص₁) ÷ (س₂ − س₁).\n"
                     "قاعدة 3: صفر الدالة هو قيمة س التي تجعل ص = 0.",
          "skills": ["الدالة الخطية", "أصفار الدالة", "ميل المستقيم"],
          "prerequisites": [], "questions": []},
     ]},
    {"id": "u2", "title": "الوحدة الثانية: النسبة والتناسب",
     "lessons": [
         {"id": "l2", "title": "النسبة والتناسب والنسبة المئوية",
          "summary": "تبسيط النسب والتقسيم بالنسبة والتغير بالنسبة المئوية.",
          "content": "قاعدة 1: النسبة تبسط بقسمة الطرفين على نفس العدد.\n"
                     "قاعدة 2: التقسيم بالنسبة — مجموع الأجزاء ثم قيمة الجزء.\n"
                     "قاعدة 3: نسبة التغير = (المقدار الجديد − القديم) ÷ القديم × 100.",
          "skills": ["تبسيط النسبة", "التقسيم بالنسبة", "النسبة المئوية والتغير"],
          "prerequisites": [], "questions": []},
     ]},
    {"id": "u3", "title": "الوحدة الثالثة: الهندسة وحساب المثلثات",
     "lessons": [
         {"id": "l3", "title": "نظرية فيثاغورس والنسب المثلثية",
          "summary": "حساب أطوال أضلاع المثلث القائم والنسب المثلثية الأساسية.",
          "content": "قاعدة 1: فيثاغورس — الوتر² = مجموع مربعي الضلعين.\n"
                     "قاعدة 2: النسب المثلثية جا = المقابل/الوتر، جتا = المجاور/الوتر، ظا = المقابل/المجاور.\n"
                     "قاعدة 3: قيم حفظ — جا30 = جتا60 = 0.5، ظا45 = 1، جا45 ≈ 0.71.",
          "skills": ["نظرية فيثاغورس", "نظرية فيثاغورس عكسياً", "النسب المثلثية"],
          "prerequisites": [], "questions": []},
     ]},
    {"id": "u4", "title": "الوحدة الرابعة: الجبر",
     "lessons": [
         {"id": "l4", "title": "الضرب والتحليل في الجبر",
          "summary": "فك الأقواس وتحليل المثلوثات وحل المعادلات التربيعية بالتحليل.",
          "content": "قاعدة 1: (س+أ)(س+ب) = س² + (أ+ب)س + أب.\n"
                     "قاعدة 2: تحليل س² + (أ+ب)س + أب = (س+أ)(س+ب) بالبحث عن العددين.\n"
                     "قاعدة 3: فرق مربعين أ² − ب² = (أ−ب)(أ+ب).\n"
                     "قاعدة 4: حل المعادلة التربيعية بعد التحليل: كل عامل = صفر.",
          "skills": ["فك الأقواس", "تحليل المثلوثات", "حل المعادلة التربيعية بالتحليل", "فرق مربعين"],
          "prerequisites": ["u1l1"], "questions": []},
     ]},
]

G9_GENERATORS = {"l1": g9_relations, "l2": g9_ratio, "l3": g9_geometry, "l4": g9_algebra}


# ======================================================================
# Al-Azhar grade 6 Arabic grammar (nahw)
# ======================================================================

def azhar_nahw(nid):
    qs = []
    # مبتدأ وخبر
    cases = [
        ("الطالبُ مجتهدٌ", "الطالبُ", "مبتدأ مرفوع"),
        ("العلمُ نورٌ", "العلمُ", "مبتدأ مرفوع"),
        ("الجوُّ صافٍ", "الجوُّ", "مبتدأ مرفوع"),
        ("الصلاةُ عمودُ الدينِ", "الصلاةُ", "مبتدأ مرفوع"),
    ]
    for sent, word, analysis in cases:
        correct = analysis
        opts, correct = shuffle_options(correct, ["خبر مرفوع", "فاعل مرفوع", "مفعول به منصوب"])
        qs.append(q_mcq(nid(), f"«{sent}» — ما إعراب «{word}»؟", opts, correct,
                        f"«{word}» اسم مرفوع في أول الجملة الاسمية يُخبر عنه، فهو {analysis}.",
                        "المبتدأ والخبر", 1))
    # فاعل
    fael = [
        ("كتبَ الطالبُ الدرسَ", "الطالبُ"),
        ("فهمَ التلميذُ القاعدةَ", "التلميذُ"),
        ("قرأتِ البنتُ القصةَ", "البنتُ"),
        ("نجحَ المجتهدُ", "المجتهدُ"),
    ]
    for sent, word in fael:
        correct = "فاعل مرفوع"
        opts, correct = shuffle_options(correct, ["مبتدأ مرفوع", "مفعول به منصوب", "خبر منصوب"])
        qs.append(q_mcq(nid(), f"«{sent}» — ما إعراب «{word}»؟", opts, correct,
                        f"«{word}» من قام بالفعل بعد فعل متعدٍّ، فهو فاعل مرفوع وعلامة رفعه الضمة.",
                        "الفاعل", 1))
    # مفعول به
    mafoul = [
        ("كتبَ الطالبُ الدرسَ", "الدرسَ"),
        ("فهمَ التلميذُ القاعدةَ", "القاعدةَ"),
        ("زرعَ الفلاحُ القمحَ", "القمحَ"),
        ("شربَ الطفلُ اللبنَ", "اللبنَ"),
    ]
    for sent, word in mafoul:
        correct = "مفعول به منصوب"
        opts, correct = shuffle_options(correct, ["فاعل مرفوع", "مبتدأ مرفوع", "حال منصوب"])
        qs.append(q_mcq(nid(), f"«{sent}» — ما إعراب «{word}»؟", opts, correct,
                        f"«{word}» وقع عليه فعل الفاعل، فهو مفعول به منصوب وعلامة نصبه الفتحة.",
                        "المفعول به", 2))
    # كان وأخواتها
    kana = [
        ("كان الجوُّ جميلاً", "الجوُّ", "اسم كان مرفوع"),
        ("أصبح الطالبُ نشيطاً", "الطالبُ", "اسم أصبح مرفوع"),
        ("صار العصيرُ بارداً", "العصيرُ", "اسم صار مرفوع"),
    ]
    for sent, word, analysis in kana:
        correct = analysis
        opts, correct = shuffle_options(correct, ["خبر كان منصوب", "فاعل مرفوع", "مبتدأ مرفوع"])
        qs.append(q_mcq(nid(), f"«{sent}» — ما إعراب «{word}»؟", opts, correct,
                        f"بعد كان وأخواتها يأتي الاسم مرفوعاً ({analysis}) والخبر منصوباً.",
                        "كان وأخواتها", 2))
    # short: أعرب
    qs.append(q_short(nid(), "أعرب كلمة «المعلمُ» في: «وقف المعلمُ أمام الطلابِ» (اكتب: فاعل مرفوع أو مبتدأ مرفوع)",
                      "فاعل مرفوع",
                      "الجملة فعلية (وقف فعل)، و«المعلمُ» من قام بالفعل فهو فاعل مرفوع بالضمة.",
                      "إعراب تطبيقي", 3))
    qs.append(q_short(nid(), "أكمل بالتذكير أو التأنيث الصحيح: «....... الحديقةُ نظيفةً» — أكتب كلمة كان أو كانت",
                      "كانت",
                      "الحديقة مؤنث فتأتي «كانت» بالتاء، واسمها مرفوع وخبرها «نظيفةً» منصوب.",
                      "مواضعة التذكير والتأنيث", 3))
    # true/false
    qs.append(q_tf(nid(), "الفاعل مرفوع دائماً.",
                   "صح", "الفاعل مرفوع وعلامة رفعه الضمة الظاهرة أو المقدرة.", "الفاعل", 1))
    qs.append(q_tf(nid(), "خبر كان وأخواتها يكون منصوباً.",
                   "صح", "كان وأخواتها ترفع الاسم وتنصب الخبر.", "كان وأخواتها", 2))
    qs.append(q_tf(nid(), "«إنّ» وأخواتها تنصب المبتدأ وترفع الخبر.",
                   "صح", "إنّ حرف نصب وتوكييد: تنصب اسمها وترفع خبرها.", "إنّ وأخواتها", 2))
    return qs


AZHAR_UNITS = [
    {"id": "u1", "title": "الوحدة الأولى: الجملة الاسمية — المبتدأ والخبر",
     "lessons": [
         {"id": "l1", "title": "المبتدأ والخبر",
          "summary": "تعريف الجملة الاسمية وإعراب المبتدأ والخبر وأنواع الخبر.",
          "content": "قاعدة 1: الجملة الاسمية تبدأ باسم — المبتدأ مرفوع والخبر مرفوع.\n"
                     "مثال: العلمُ نورٌ — العلم مبتدأ مرفوع ونور خبر مرفوع.\n"
                     "قاعدة 2: الخبر ثلاثة أنواع: مفرد، جملة (فعلية أو اسمية)، شبه جملة (ظرف أو جار ومجرور).\n"
                     "مثال: الكتابُ على الطاولةِ (خبر شبه جملة).\n"
                     "قاعدة 3: المطابقة — يتطابق المبتدأ والخبر في الإفراد والتثنية والجمع والتذكير والتأنيث.",
          "skills": ["المبتدأ والخبر", "أنواع الخبر"],
          "prerequisites": [], "questions": []},
     ]},
    {"id": "u2", "title": "الوحدة الثانية: الجملة الفعلية — الفاعل والمفعول به",
     "lessons": [
         {"id": "l2", "title": "الفاعل والمفعول به",
          "summary": "إعراب الفاعل والمفعول به وعلاماتهما.",
          "content": "قاعدة 1: الفاعل اسم مرفوع يدل على من قام بالفعل.\n"
                     "مثال: كتبَ الطالبُ الدرسَ — الطالب فاعل مرفوع.\n"
                     "قاعدة 2: المفعول به اسم منصوب وقع عليه فعل الفاعل.\n"
                     "مثال: الدرسَ مفعول به منصوب بالفتحة.\n"
                     "قاعدة 3: قد يلزم الفعلُ فاعلاً فقط (نجح المجتهدُ) أو يتعدى لمفعول أو اثنين.",
          "skills": ["الفاعل", "المفعول به", "إعراب تطبيقي"],
          "prerequisites": ["l1"], "questions": []},
     ]},
    {"id": "u3", "title": "الوحدة الثالثة: الأفعال الناقصة وأحرف المشابهة للفعل",
     "lessons": [
         {"id": "l3", "title": "كان وأخواتها وإنّ وأخواتها",
          "summary": "عمل كان وأخواتها وإنّ وأخواتها في الإعراب.",
          "content": "قاعدة 1: كان وأخواتها (أصبح، صار، ليس...) ترفع الاسم وتنصب الخبر.\n"
                     "مثال: كان الجوُّ جميلاً — الجو اسم كان مرفوع وجميلاً خبرها منصوب.\n"
                     "قاعدة 2: إنّ وأخواتها (أنّ، كأنّ، لكنّ، ليت، لعلّ) تنصب الاسم وترفع الخبر.\n"
                     "مثال: إنّ العلمَ نافعٌ.\n"
                     "قاعدة 3: تأتي إنّ في أول الكلام للاهتمام بالخبر وتوكيد الجملة.",
          "skills": ["كان وأخواتها", "إنّ وأخواتها", "مواضعة التذكير والتأنيث"],
          "prerequisites": ["l1", "l2"], "questions": []},
     ]},
]


def main():
    # ---- grade 7 math ----
    for unit in G7_UNITS:
        for lesson in unit["lessons"]:
            lesson["questions"] = G7_GENERATORS[lesson["id"]](make_counter(lesson["id"]))
    g7 = {
        "id": "math-g7-national", "name": "الرياضيات — الصف الأول الإعدادي",
        "grade": "g7", "curriculum": "national",
        "description": "منهج عينة محسوبة: الأعداد الصحيحة والجبر والإحصاء والهندسة وفق وحدات المنهج المصري.",
        "units": G7_UNITS,
    }

    # ---- grade 9 math ----
    for unit in G9_UNITS:
        for lesson in unit["lessons"]:
            lesson["questions"] = G9_GENERATORS[lesson["id"]](make_counter(lesson["id"]))
    g9 = {
        "id": "math-g9-national", "name": "الرياضيات — الصف الثالث الإعدادي",
        "grade": "g9", "curriculum": "national",
        "description": "منهج عينة محسوبة: الدوال والنسبة وفيثاغورس والنسب المثلثية والجبر وفق وحدات المنهج المصري.",
        "units": G9_UNITS,
    }

    # ---- Azhar nahw grade 6 ----
    for unit in AZHAR_UNITS:
        for lesson in unit["lessons"]:
            lesson["questions"] = azhar_nahw(make_counter(lesson["id"]))
    nahw = {
        "id": "nahw-g6-azhar", "name": "النحو — السادس الابتدائي الأزهري",
        "grade": "g6", "curriculum": "azhar",
        "description": "منهج عينة: المبتدأ والخبر والفاعل والمفعول به وكان وإنّ وأخواتهما وفق مقررات المعاهد الأزهرية.",
        "units": AZHAR_UNITS,
    }

    for data in (g7, g9, nahw):
        path = OUT_DIR / f"{data['id']}.json"
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        total = sum(len(l["questions"]) for u in data["units"] for l in u["lessons"])
        print(f"OK {data['id']}: {len(data['units'])} units, "
              f"{sum(len(u['lessons']) for u in data['units'])} lessons, {total} questions → {path.name}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
Generate the sample curriculum (Grade 6 national math) with a
programmatically-computed question bank, so every answer is mathematically
correct. Writes JSON to data/curricula/math-g6-national.json.

Each lesson gets MCQ / truefalse / short questions at difficulties 1-3
following a deterministic pattern per lesson type.
"""
import json
import random
from pathlib import Path

random.seed(42)

OUT = Path(__file__).resolve().parent.parent / "data" / "curricula" / "math-g6-national.json"


def q_mcq(qid, prompt, options, answer, explanation, skill, difficulty):
    return {
        "id": qid, "kind": "mcq", "difficulty": difficulty, "prompt": prompt,
        "options": options, "answer": answer, "explanation": explanation, "skill": skill,
    }


def q_tf(qid, prompt, answer, explanation, skill, difficulty):
    return {
        "id": qid, "kind": "truefalse", "difficulty": difficulty, "prompt": prompt,
        "options": ["صح", "خطأ"], "answer": answer, "explanation": explanation, "skill": skill,
    }


def q_short(qid, prompt, answer, explanation, skill, difficulty):
    return {
        "id": qid, "kind": "short", "difficulty": difficulty, "prompt": prompt,
        "options": [], "answer": answer, "explanation": explanation, "skill": skill,
    }


def ar_num(n):
    """Format a number for Arabic prompts (integers stay clean)."""
    if isinstance(n, float) and n.is_integer():
        return str(int(n))
    return str(n)


# ----------------------------------------------------------------------
# Lesson question generators — each computes its own correct answers
# ----------------------------------------------------------------------

def frac(a, b):
    from math import gcd
    g = gcd(a, b)
    return (a // g, b // g)


def gen_fractions(lesson_code, n_per_level=3):
    qs = []
    idx = 1

    def nid():
        nonlocal idx
        s = f"{lesson_code}-q{idx}"
        idx += 1
        return s

    # Level 1: same-denominator addition
    for _ in range(n_per_level):
        d = random.randint(3, 9)
        a, b = random.randint(1, d - 2), random.randint(1, d - 1)
        if a + b >= d:
            a = max(1, d - b - 1)
        num, den = frac(a + b, d)
        correct = f"{num}/{den}" if num != den else "1"
        wrongs = []
        for wnum, wden in [(a + b, d), (a + b, d + 1), (abs(a - b) or 1, d)]:
            wn, wd = frac(wnum, wden)
            w = f"{wn}/{wd}"
            if w != correct and w not in wrongs:
                wrongs.append(w)
        options = [correct] + wrongs[:3]
        random.shuffle(options)
        qs.append(q_mcq(
            nid(),
            f"احسب: {a}/{d} + {b}/{d} = ؟",
            options, correct,
            f"نجمع البسطين ونحتفظ بالمقام: ({a}+{b})/{d} = {a+b}/{d} ثم نبسّط فنحصل على {correct}.",
            "جمع الكسور المتشابهة", 1))

    # Level 2: different denominators
    for _ in range(n_per_level):
        d1, d2 = random.sample([2, 3, 4, 5, 6, 8], 2)
        a, b = random.randint(1, d1), random.randint(1, d2)
        num = a * d2 + b * d1
        den = d1 * d2
        num, den = frac(num, den)
        correct = f"{num}/{den}" if num != den else "1"
        wrongs = []
        for wnum, wden in [(a + b, d1 + d2), (a + b, d1 * d2), (a * b, d1 * d2)]:
            wn, wd = frac(wnum, wden)
            w = f"{wn}/{wd}"
            if w != correct and w not in wrongs:
                wrongs.append(w)
        options = [correct] + wrongs[:3]
        random.shuffle(options)
        qs.append(q_mcq(
            nid(),
            f"احسب: {a}/{d1} + {b}/{d2} = ؟ (بسّط الإجابة)",
            options, correct,
            f"نوحّد المقامين ({d1}×{d2}={d1*d2}): {a*d2}/{d1*d2} + {b*d1}/{d1*d2} = {correct}.",
            "توحيد المقامات", 2))

    # Level 3: word problem with short answer
    for _ in range(n_per_level):
        d = random.choice([3, 4, 5, 6])
        a = random.randint(1, d - 2)
        eaten = d - a if a < d - 1 else 1
        correct = f"{eaten}/{d}"
        qs.append(q_short(
            nid(),
            f"مع سارة كيس فيه {d} تفاحات. أكلت {a}/{d} الكيس. ما الكسر الذي بقي؟ (اكتبه بالشكل أ/ب)",
            correct,
            f"الكل = {d}/{d}، أكلت {a}/{d}، الباقي = {d}/{d} - {a}/{d} = {eaten}/{d}.",
            "طرح الكسور في مسألة كلامية", 3))

    # True/False sprinkled
    qs.append(q_tf(
        nid(), "عند جمع كسرين لهما نفس المقام نجمع البسطين ونحتفظ بالمقام.",
        "صح", "هذه هي قاعدة جمع الكسور المتشابهة.", "قواعد جمع الكسور", 1))
    num, den = frac(2, 4)
    qs.append(q_tf(
        nid(), f"الكسر 2/4 يساوي 1/2 عند التبسيط.",
        "صح", "نقسم البسط والمقام على 2 فنحصل على 1/2.", "تبسيط الكسور", 1))
    return qs


def gen_decimals(lesson_code, n_per_level=3):
    qs = []
    idx = 1

    def nid():
        nonlocal idx
        s = f"{lesson_code}-q{idx}"
        idx += 1
        return s

    # Level 1: addition of decimals
    for _ in range(n_per_level):
        a = round(random.uniform(0.1, 9.9), 1)
        b = round(random.uniform(0.1, 9.9), 1)
        c = round(a + b, 2)
        correct = ar_num(c)
        wrongs = [ar_num(round(a + b + 0.9, 2)), ar_num(round(abs(a - b), 2)), ar_num(round(a * b, 2))]
        wrongs = [w for w in wrongs if w != correct][:3]
        options = [correct] + wrongs
        random.shuffle(options)
        qs.append(q_mcq(
            nid(), f"احسب: {ar_num(a)} + {ar_num(b)} = ؟",
            options, correct,
            f"نرص الفاصلة تحت الفاصلة: {ar_num(a)} + {ar_num(b)} = {correct}.",
            "جمع الأعداد العشرية", 1))

    # Level 2: multiplication by 10/100
    for _ in range(n_per_level):
        a = round(random.uniform(1.5, 9.5), 1)
        m = random.choice([10, 100])
        c = a * m
        correct = ar_num(c)
        wrongs = [ar_num(a * m / 10), ar_num(a + m), ar_num(a * m * 10)]
        wrongs = [w for w in wrongs if w != correct][:3]
        options = [correct] + wrongs
        random.shuffle(options)
        qs.append(q_mcq(
            nid(), f"احسب: {ar_num(a)} × {m} = ؟",
            options, correct,
            f"عند الضرب في {m} نحرك الفاصلة العشرية {'منزلة' if m == 10 else 'منزلتين'} إلى اليمين: {correct}.",
            "ضرب الأعداد العشرية", 2))

    # Level 3: division short answer
    for _ in range(n_per_level):
        b = random.choice([2, 4, 5, 8])
        q = round(random.uniform(1.0, 9.0), 1)
        a = round(q * b, 2)
        correct = ar_num(q)
        qs.append(q_short(
            nid(), f"احسب: {ar_num(a)} ÷ {b} = ؟ (اكتب الناتج)",
            correct,
            f"{ar_num(a)} ÷ {b} = {correct}.",
            "قسمة الأعداد العشرية", 3))

    qs.append(q_tf(
        nid(), "عند ضرب عدد عشري في 100 نحرك الفاصلة منزلتين إلى اليمين.",
        "صح", "كل صفر يعني منزلة واحدة إلى اليمين.", "ضرب الأعداد العشرية", 1))
    return qs


def gen_geometry(lesson_code, n_per_level=3):
    qs = []
    idx = 1

    def nid():
        nonlocal idx
        s = f"{lesson_code}-q{idx}"
        idx += 1
        return s

    # Level 1: area of rectangle
    for _ in range(n_per_level):
        w, h = random.randint(3, 12), random.randint(3, 12)
        correct = str(w * h)
        wrongs = [str(2 * (w + h)), str(w + h), str(w * h + 2)]
        wrongs = [x for x in wrongs if x != correct][:3]
        options = [correct] + wrongs
        random.shuffle(options)
        qs.append(q_mcq(
            nid(), f"مستطيل طوله {w} سم وعرضه {h} سم. ما مساحته؟",
            options, correct,
            f"المساحة = الطول × العرض = {w} × {h} = {correct} سم².",
            "مساحة المستطيل", 1))

    # Level 2: triangle area
    for _ in range(n_per_level):
        b = random.choice([6, 8, 10, 12, 14])
        h = random.choice([4, 5, 7, 9, 11])
        area = b * h // 2
        correct = str(area)
        wrongs = [str(b * h), str(b + h), str((b + h) * 2)]
        wrongs = [x for x in wrongs if x != correct][:3]
        options = [correct] + wrongs
        random.shuffle(options)
        qs.append(q_mcq(
            nid(), f"مثلث قاعدته {b} سم وارتفاعه {h} سم. ما مساحته؟",
            options, correct,
            f"مساحة المثلث = (القاعدة × الارتفاع) ÷ 2 = ({b} × {h}) ÷ 2 = {correct} سم².",
            "مساحة المثلث", 2))

    # Level 3: missing side / perimeter problem
    for _ in range(n_per_level):
        w, h = random.randint(4, 15), random.randint(4, 15)
        perimeter = 2 * (w + h)
        qs.append(q_short(
            nid(),
            f"مستطيل محيطه {perimeter} سم وطوله {w} سم. ما عرضه؟ (اكتب الرقم فقط)",
            str(h),
            f"المحيط = 2×(الطول+العرض) → {perimeter} = 2×({w}+العرض) → العرض = {perimeter}÷2 - {w} = {h} سم.",
            "محيط المستطيل", 3))

    qs.append(q_tf(
        nid(), "محيط المستطيل = (الطول + العرض) × 2.",
        "صح", "نتجمع البعدين ثم نضرب في اثنين لأن لكل بعدين متساويين.", "محيط المستطيل", 1))
    return qs


def gen_ratio(lesson_code, n_per_level=3):
    qs = []
    idx = 1

    def nid():
        nonlocal idx
        s = f"{lesson_code}-q{idx}"
        idx += 1
        return s

    # Level 1: simplify a ratio
    for _ in range(n_per_level):
        k = random.randint(2, 6)
        a, b = k * random.randint(1, 5), k * random.randint(1, 5)
        if a == b:
            b += k
        from math import gcd
        g = gcd(a, b)
        correct = f"{a//g}:{b//g}"
        wrongs = [f"{a}:{b}", f"{b//g}:{a//g}", f"{a//g + 1}:{b//g}"]
        wrongs = [w for w in wrongs if w != correct][:3]
        options = [correct] + wrongs
        random.shuffle(options)
        qs.append(q_mcq(
            nid(), f"بسّط النسبة {a}:{b}.",
            options, correct,
            f"نقسم الطرفين على {g}: {a//g}:{b//g}.",
            "تبسيط النسب", 1))

    # Level 2: proportional sharing
    for _ in range(n_per_level):
        r1, r2 = random.randint(1, 4), random.randint(1, 4)
        if r1 == r2:
            r2 += 1
        unit = random.choice([10, 12, 15, 20])
        total = (r1 + r2) * unit
        s1 = r1 * unit
        correct = str(s1)
        wrongs = [str(r2 * unit), str(total // 2), str(total - unit)]
        wrongs = [w for w in wrongs if w != correct][:3]
        options = [correct] + wrongs
        random.shuffle(options)
        qs.append(q_mcq(
            nid(),
            f"قُسم مبلغ {total} ريالاً بين شخصين بنسبة {r1}:{r2}. كم نصيب الأول؟",
            options, correct,
            f"مجموع أجزاء النسبة = {r1}+{r2} = {r1+r2}. قيمة الجزء = {total}÷{r1+r2} = {unit}. نصيب الأول = {r1}×{unit} = {correct} ريالاً.",
            "التقسيم بالنسبة", 2))

    # Level 3: rate word problem
    for _ in range(n_per_level):
        items = random.choice([("كتاباً", 4, 6), ("قلماً", 3, 9), ("دفتراً", 5, 10)])
        name, per, count = items
        cost = count * per
        qs.append(q_short(
            nid(),
            f"ثمن الكتاب الواحد {per} ريالات. كم تدفع مقابل {count} {name}؟ (اكتب الرقم فقط)",
            str(cost),
            f"{count} × {per} = {cost} ريالاً.",
            "معدلات وسعر الوحدة", 3))

    qs.append(q_tf(
        nid(), "النسبة 3:6 تكافئ النسبة 1:2.",
        "صح", "نقسم طرفي النسبة الأولى على 3 فنحصل على 1:2.", "تكافؤ النسب", 1))
    return qs


def gen_percent(lesson_code, n_per_level=3):
    qs = []
    idx = 1

    def nid():
        nonlocal idx
        s = f"{lesson_code}-q{idx}"
        idx += 1
        return s

    nice = [(10, 10), (20, 5), (50, 2), (25, 4)]

    # Level 1: percent of a number
    for _ in range(n_per_level):
        p, base = random.choice([10, 20, 25, 50, 75]), random.choice([40, 60, 80, 100, 200])
        val = p * base // 100
        correct = str(val)
        wrongs = [str(val * 2), str(base - val), str(p + base)]
        wrongs = [w for w in wrongs if w != correct][:3]
        options = [correct] + wrongs
        random.shuffle(options)
        qs.append(q_mcq(
            nid(), f"احسب {p}٪ من {base}.",
            options, correct,
            f"{p}٪ من {base} = {base} × {p}/100 = {correct}.",
            "نسبة من عدد", 1))

    # Level 2: fraction ↔ percent
    for _ in range(n_per_level):
        num, den = random.choice(nice[:3] + [(10, 10)])
        pct = num * 100 // den
        qs.append(q_short(
            nid(),
            f"حوّل الكسر {num}/{den} إلى نسبة مئوية. (اكتب الرقم والرمز ٪)",
            f"{pct}٪",
            f"{num}/{den} = {num}÷{den} = {ar_num(num/den)} = {pct}٪.",
            "تحويل الكسر إلى نسبة مئوية", 2))

    # Level 3: discount word problem
    for _ in range(n_per_level):
        price = random.choice([100, 200, 300, 400])
        disc = random.choice([10, 20, 25, 50])
        final = price - price * disc // 100
        qs.append(q_short(
            nid(),
            f"سعر لعبة {price} ريالاً وخصمها {disc}٪. ما السعر بعد الخصم؟ (اكتب الرقم فقط)",
            str(final),
            f"قيمة الخصم = {price}×{disc}/100 = {price*disc//100} ريالاً. السعر النهائي = {price} - {price*disc//100} = {final} ريالاً.",
            "خصم بالنسبة المئوية", 3))

    qs.append(q_tf(
        nid(), "النصف يساوي 50٪.",
        "صح", "1/2 = 0.5 = 50٪.", "النسبة المئوية والكسور", 1))
    return qs


def gen_statistics(lesson_code, n_per_level=3):
    qs = []
    idx = 1

    def nid():
        nonlocal idx
        s = f"{lesson_code}-q{idx}"
        idx += 1
        return s

    # Level 1: mean of small set
    for _ in range(n_per_level):
        n = random.choice([4, 5])
        # build a set around a chosen mean, then fix the last value exactly
        mean = random.randint(4, 9)
        nums = [random.randint(1, 15) for _ in range(n - 1)]
        nums.append(mean * n - sum(nums))
        if nums[-1] < 0:
            # raise the known numbers so the last one stays non-negative
            nums = [x + abs(nums[-1]) // n + 1 for x in nums[: n - 1]]
            nums.append(mean * n - sum(nums))
        random.shuffle(nums)
        correct = str(mean)
        wrongs = [str(sum(nums)), str(max(nums)), str(min(nums))]
        wrongs = [w for w in wrongs if w != correct][:3]
        options = [correct] + wrongs
        random.shuffle(options)
        qs.append(q_mcq(
            nid(), f"أوجد المتوسط الحسابي للأعداد: {', '.join(map(str, nums))}.",
            options, correct,
            f"المجموع = {sum(nums)}، عدد الأعداد = {n}، المتوسط = {sum(nums)}÷{n} = {correct}.",
            "المتوسط الحسابي", 1))

    # Level 2: median
    for _ in range(n_per_level):
        n = random.choice([5, 7])
        nums = sorted(random.sample(range(1, 50), n))
        correct = str(nums[n // 2])
        wrongs = [str(nums[0]), str(nums[-1]), str(sum(nums) // n)]
        wrongs = [w for w in wrongs if w != correct][:3]
        options = [correct] + wrongs
        random.shuffle(options)
        qs.append(q_mcq(
            nid(), f"أوجد الوسيط للبيانات: {', '.join(map(str, nums))}.",
            options, correct,
            f"نرتب البيانات تصاعدياً (هي مرتبة) والوسيط هو العدد الأوسط: {correct}.",
            "الوسيط", 2))

    # Level 3: missing value
    for _ in range(n_per_level):
        n = 4
        target = random.randint(6, 12)
        known = [random.randint(2, 15) for _ in range(n - 1)]
        missing = target * n - sum(known)
        if missing <= 0:
            missing = target * n - sum(known) + n
            known[0] += n
            # recompute to stay consistent
            missing = target * n - sum(known)
            if missing <= 0:
                continue
        qs.append(q_short(
            nid(),
            f"المتوسط الحسابي لأربعة أعداد هو {target}. ثلاثة منها: {', '.join(map(str, known))}. ما العدد الرابع؟",
            str(missing),
            f"مجموع الأعداد = {target}×4 = {target*4}. العدد المفقود = {target*4} - ({' + '.join(map(str, known))}) = {missing}.",
            "المتوسط مع قيمة مفقودة", 3))

    qs.append(q_tf(
        nid(), "الوسيط هو القيمة التي تتوسط البيانات بعد ترتيبها.",
        "صح", "نرتب البيانات ثم نختار الأوسط.", "الوسيط", 1))
    return qs


def gen_integers(lesson_code, n_per_level=3):
    qs = []
    idx = 1

    def nid():
        nonlocal idx
        s = f"{lesson_code}-q{idx}"
        idx += 1
        return s

    # Level 1: ordering / comparing
    for _ in range(n_per_level):
        a, b = random.randint(-10, -1), random.randint(1, 10)
        qs.append(q_mcq(
            nid(), f"أي العددين أكبر: {a} أم {b}؟",
            [str(b), str(a), "متساويان"], str(b),
            f"كل عدد موجب أكبر من أي عدد سالب، إذن {b} > {a}.",
            "مقارنة الأعداد الصحيحة", 1))

    # Level 2: addition with negatives
    for _ in range(n_per_level):
        a = random.randint(-12, -1)
        b = random.randint(1, 12)
        c = a + b
        correct = str(c)
        wrongs = [str(a - b), str(abs(a) + b), str(-c if c != 0 else 99)]
        wrongs = [w for w in wrongs if w != correct][:3]
        options = [correct] + wrongs
        random.shuffle(options)
        qs.append(q_mcq(
            nid(), f"احسب: ({a}) + ({b}) = ؟",
            options, correct,
            f"إشارات مختلفة: نطرح المقدارين {abs(a)} - {abs(b)} ونأخذ إشارة الأكبر. الناتج {correct}.",
            "جمع الأعداد الصحيحة", 2))

    # Level 3: multiplication of negatives
    for _ in range(n_per_level):
        a = random.randint(-9, -2)
        b = random.randint(-9, -2)
        c = a * b
        correct = str(c)
        qs.append(q_short(
            nid(), f"احسب: ({a}) × ({b}) = ؟ (اكتب الناتج)",
            correct,
            f"سالب × سالب = موجب: {abs(a)} × {abs(b)} = {abs(c)} فالناتج {correct}.",
            "ضرب الأعداد الصحيحة", 3))

    qs.append(q_tf(
        nid(), "حاصل ضرب عددين سالبين عدد موجب.",
        "صح", "الإشارتان المتشابهتان تعطيان موجباً.", "ضرب الأعداد الصحيحة", 1))
    return qs


# ----------------------------------------------------------------------
# Curriculum structure
# ----------------------------------------------------------------------

UNITS = [
    {
        "id": "u1", "title": "الوحدة الأولى: الكسور والأعداد العشرية",
        "lessons": [
            {
                "id": "l1", "title": "جمع الكسور وطرحها",
                "summary": "تعلم جمع وطرح الكسور المتشابهة والمختلفة المقام وتبسيط الناتج.",
                "content": (
                    "قاعدة 1: الكسور المتشابهة (نفس المقام) — نجمع البسطين ونحتفظ بالمقام.\n"
                    "مثال: 1/5 + 2/5 = 3/5.\n"
                    "قاعدة 2: الكسور المختلفة المقام — نوحّد المقامين أولاً بالضرب التبادلي ثم نجمع.\n"
                    "مثال: 1/2 + 1/3 = 3/6 + 2/6 = 5/6.\n"
                    "قاعدة 3: التبسيط — نقسم البسط والمقام على أكبر قسم مشترك.\n"
                    "مثال: 4/8 = 1/2.\n"
                    "في المسائل الكلامية نمثل الكل بالكسر 1 ثم نطرح الجزء المأكول أو المستعمل."
                ),
                "skills": ["جمع الكسور المتشابهة", "توحيد المقامات", "تبسيط الكسور", "طرح الكسور في مسألة كلامية", "قواعد جمع الكسور"],
                "prerequisites": [],
                "questions": [],
            },
            {
                "id": "l2", "title": "الأعداد العشرية: العمليات",
                "summary": "جمع وضرب وقسمة الأعداد العشرية مع الرصّ الصحيح للفاصلة العشرية.",
                "content": (
                    "قاعدة 1: الجمع والطرح — نرص الفاصلة تحت الفاصلة ثم نجمع كالأعداد الصحيحة.\n"
                    "مثال: 3.5 + 2.4 = 5.9.\n"
                    "قاعدة 2: الضرب في 10 أو 100 — نحرك الفاصلة منزلة أو منزلتين إلى اليمين.\n"
                    "مثال: 2.3 × 10 = 23.\n"
                    "قاعدة 3: القسمة — نحوّل القاسم إلى عدد صحيح بضرب الطرفين في نفس العدد.\n"
                    "مثال: 4.8 ÷ 2 = 2.4."
                ),
                "skills": ["جمع الأعداد العشرية", "ضرب الأعداد العشرية", "قسمة الأعداد العشرية"],
                "prerequisites": ["l1"],
                "questions": [],
            },
        ],
    },
    {
        "id": "u2", "title": "الوحدة الثانية: النسبة والنسبة المئوية",
        "lessons": [
            {
                "id": "l3", "title": "النسبة والتقسيم بالنسبة",
                "summary": "مفهوم النسبة وتبسيطها وتقسيم الكميات بنسبة معطاة.",
                "content": (
                    "قاعدة 1: النسبة مقارنة بين كميتين بنفس الوحدة، وتكتب أ:ب.\n"
                    "قاعدة 2: التبسيط — نقسم الطرفين على نفس العدد. 6:8 = 3:4.\n"
                    "قاعدة 3: التقسيم بالنسبة — نوجد مجموع الأجزاء ثم قيمة الجزء الواحد ثم نضرب في نصيب كل طرف.\n"
                    "مثال: 120 ريالاً بنسبة 2:3 → الأجزاء 5، الجزء 24، النصيبان 48 و 72."
                ),
                "skills": ["تبسيط النسب", "التقسيم بالنسبة", "معدلات وسعر الوحدة", "تكافؤ النسب"],
                "prerequisites": [],
                "questions": [],
            },
            {
                "id": "l4", "title": "النسبة المئوية",
                "summary": "حساب النسبة المئوية من عدد وتحويل الكسور والخصومات.",
                "content": (
                    "قاعدة 1: النسبة المئوية كسر مقامه 100. 25٪ = 25/100 = 1/4.\n"
                    "قاعدة 2: نسبة من عدد = العدد × النسبة ÷ 100.\n"
                    "مثال: 20٪ من 50 = 10.\n"
                    "قاعدة 3: الخصم — نحسب قيمة الخصم ثم نطرحها من السعر الأصلي.\n"
                    "مثال: لعبة بـ 200 ريال وخصم 25٪ → الخصم 50 والسعر النهائي 150."
                ),
                "skills": ["نسبة من عدد", "تحويل الكسر إلى نسبة مئوية", "خصم بالنسبة المئوية", "النسبة المئوية والكسور"],
                "prerequisites": ["l3"],
                "questions": [],
            },
        ],
    },
    {
        "id": "u3", "title": "الوحدة الثالثة: الهندسة والقياس",
        "lessons": [
            {
                "id": "l5", "title": "المحيط والمساحة",
                "summary": "حساب محيط ومساحة المستطيل والمثلث وتطبيقاتها.",
                "content": (
                    "قاعدة 1: محيط المستطيل = (الطول + العرض) × 2.\n"
                    "قاعدة 2: مساحة المستطيل = الطول × العرض.\n"
                    "قاعدة 3: مساحة المثلث = (القاعدة × الارتفاع) ÷ 2.\n"
                    "مثال: مثلث قاعدته 8 وارتفاعه 5 → المساحة 20 سم².\n"
                    "لإيجاد بعد مفقود نستخدم القاعدة عكسياً بالقسمة."
                ),
                "skills": ["مساحة المستطيل", "مساحة المثلث", "محيط المستطيل"],
                "prerequisites": [],
                "questions": [],
            },
        ],
    },
    {
        "id": "u4", "title": "الوحدة الرابعة: الإحصاء والأعداد الصحيحة",
        "lessons": [
            {
                "id": "l6", "title": "مقاييس النزعة المركزية",
                "summary": "المتوسط الحسابي والوسيط وقراءة البيانات.",
                "content": (
                    "قاعدة 1: المتوسط الحسابي = مجموع القيم ÷ عددها.\n"
                    "مثال: (4+6+8)÷3 = 6.\n"
                    "قاعدة 2: الوسيط — نرتب القيم تصاعدياً ونختار الأوسط.\n"
                    "قاعدة 3: لإيجاد قيمة مفقودة مع متوسط معلوم: القيمة = المتوسط × العدد - مجموع المعلوم."
                ),
                "skills": ["المتوسط الحسابي", "الوسيط", "المتوسط مع قيمة مفقودة"],
                "prerequisites": [],
                "questions": [],
            },
            {
                "id": "l7", "title": "الأعداد الصحيحة",
                "summary": "مقارنة وجمع وضرب الأعداد الصحيحة الموجبة والسالبة.",
                "content": (
                    "قاعدة 1: كل عدد موجب أكبر من أي عدد سالب، والصفر بينهما.\n"
                    "قاعدة 2: جمع إشارتين مختلفتين — نطرح المقدارين ونأخذ إشارة الأكبر مقداراً.\n"
                    "مثال: (-7) + 3 = -4.\n"
                    "قاعدة 3: الضرب — إشارتان متشابهتان تعطيان موجباً ومختلفتان تعطيان سالباً.\n"
                    "مثال: (-4) × (-5) = 20."
                ),
                "skills": ["مقارنة الأعداد الصحيحة", "جمع الأعداد الصحيحة", "ضرب الأعداد الصحيحة"],
                "prerequisites": [],
                "questions": [],
            },
        ],
    },
]

GENERATORS = {
    "l1": gen_fractions,
    "l2": gen_decimals,
    "l3": gen_ratio,
    "l4": gen_percent,
    "l5": gen_geometry,
    "l6": gen_statistics,
    "l7": gen_integers,
}


def main():
    for unit in UNITS:
        for lesson in unit["lessons"]:
            gen = GENERATORS.get(lesson["id"])
            if gen:
                lesson["questions"] = gen(lesson["id"], n_per_level=3)
                print(f"  lesson {lesson['id']}: {len(lesson['questions'])} questions")

    curriculum = {
        "id": "math-g6-national",
        "name": "الرياضيات — الصف السادس الابتدائي",
        "grade": "grade6",
        "curriculum": "national",
        "description": "منهج عينة: الكسور والأعداد العشرية والنسبة والهندسة والإحصاء والأعداد الصحيحة.",
        "units": UNITS,
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(curriculum, ensure_ascii=False, indent=2), encoding="utf-8")

    total = sum(len(l["questions"]) for u in UNITS for l in u["lessons"])
    print(f"OK → {OUT}")
    print(f"   units: {len(UNITS)} | lessons: {sum(len(u['lessons']) for u in UNITS)} | questions: {total}")


if __name__ == "__main__":
    main()

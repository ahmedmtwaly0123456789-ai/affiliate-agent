# إدخال منهج يدوياً (بلا ذكاء اصطناعي)

1. انسخ `docs/curriculum-template.csv` وافتحه في Excel (احفظه بصيغة CSV UTF-8).
2. كل سطر = سؤال واحد. كرّر عمودي «الوحدة» و«الدرس» في كل سطر يخص الدرس نفسه. ملخص الدرس ومحتواه يُكتبان في أول سطر فقط.
3. الأعمدة: `subject_id` (مثل math-g5-general)، `subject`، `grade`، `track` (general أو azhar)، `unit`، `lesson`، `summary`، `content`، `skills` (افصل بـ |)، `q_prompt`، `q_options` (افصل بـ |)، `q_answer` (يطابق أحد الخيارات حرفياً)، `q_difficulty` (1 أو 2 أو 3)، `q_explanation`.
4. تحقق: `node scripts/import-curriculum.mjs ملفك.csv --check` — يعرض الأخطاء بأرقام الأسطر.
5. احفظ كمسودة: `node scripts/import-curriculum.mjs ملفك.csv --draft` (يلزم `DATABASE_URL`)، ثم افتح `/drafts` وراجع واضغط «اعتماد ونشر».
6. الحد الأدنى للنشر: لكل درس محتوى و3 أسئلة صالحة على الأقل.

## هيكل الدروس تلقائياً من موقع «الفهرس»
شغّله على جهازك أنت (خوادم GitHub محجوبة من الموقع):
`node scripts/elfahras-skeleton.mjs https://elfahras.com/eg/5pr/math/lessons/ math-g5-general "الرياضيات" "الصف الخامس الابتدائي" > math-g5.csv`
ثم أكمل المحتوى والأسئلة في Excel. المحلل مكتوب دون رؤية شكل الصفحة الحقيقي، فتأكد من عدد الدروس المطبوع.

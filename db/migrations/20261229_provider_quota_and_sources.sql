-- Durable provider quota cooldowns across Vercel serverless cold starts.
CREATE TABLE IF NOT EXISTS ai_provider_cooldowns (
  provider_id TEXT PRIMARY KEY,
  cooldown_until TIMESTAMPTZ NOT NULL,
  reason TEXT NOT NULL DEFAULT 'quota_exhausted',
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ai_provider_cooldowns_until_idx ON ai_provider_cooldowns(cooldown_until);

-- Curated Egyptian curriculum sources. URLs are discovery seeds, not evidence by themselves.
CREATE TABLE IF NOT EXISTS curriculum_source_catalog (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  url TEXT NOT NULL UNIQUE,
  domain TEXT NOT NULL,
  track TEXT NOT NULL DEFAULT 'both' CHECK (track IN ('general','azhar','both')),
  source_kind TEXT NOT NULL DEFAULT 'supplementary',
  trust NUMERIC(3,2) NOT NULL DEFAULT 0.50 CHECK (trust >= 0 AND trust <= 1),
  notes TEXT NOT NULL DEFAULT '',
  enabled BOOLEAN NOT NULL DEFAULT TRUE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS curriculum_source_catalog_track_idx
  ON curriculum_source_catalog(track, enabled, trust DESC);

INSERT INTO curriculum_source_catalog (id,name,url,domain,track,source_kind,trust,notes) VALUES
('moe_studentbooks','مكتبة الكتب المدرسية - وزارة التربية والتعليم','https://studentbooks.moe.gov.eg/','studentbooks.moe.gov.eg','general','official_textbooks',1.00,'المصدر الرسمي الأول للكتب المدرسية المصرية؛ تُستخدم النسخة المطابقة للعام الدراسي فقط.'),
('moe_elearning','بوابة التعليم الإلكتروني - وزارة التربية والتعليم','https://moe.gov.eg/elearningenterypage/e-learning/','moe.gov.eg','general','official_learning',0.95,'بوابة الوزارة للكتب والمواد التعليمية الرقمية.'),
('ekb_study','بنك المعرفة المصري - منصة التعلم','https://study.ekb.eg/','study.ekb.eg','both','official_reference',0.95,'مصدر مرجعي وتعليمي؛ قد تتطلب بعض المواد تسجيل الدخول.'),
('azhar_portal','بوابة الأزهر الشريف','https://azhar.eg/','azhar.eg','azhar','official_curriculum',1.00,'مصدر رسمي للمسار الأزهري؛ يجب مطابقة الصف والمعهد والعام الدراسي.'),
('mlzamty','ملزمتي - مذكرات وملخصات','https://www.mlzamty.com/educational-site/','mlzamty.com','general','supplementary_summaries',0.58,'مذكرات وملخصات واختبارات؛ مصدر مساعد لا يُعامل كمرجع رسمي منفرد.'),
('daafoor','دفور - المناهج المصرية','https://daafoor.com/schools/Egyptian-Curriculums','daafoor.com','general','supplementary_index',0.56,'فهرس موارد وكتب وملخصات وشروحات؛ يلزم التحقق من المصدر الأصلي لكل ملف.'),
('askar_online','عسكر أونلاين - المناهج التعليمية','https://www.askaronline.net/p/educational-curricula.html','askaronline.net','general','supplementary_index',0.56,'فهرس مذكرات ومراجعات واختبارات للصفوف؛ ليس مرجع اعتماد للمنهج.'),
('makhsous','منصة مخصوص التعليمية','https://makhsous.com/manhag/','makhsous.com','general','lesson_explanations',0.56,'شروحات وأسئلة وتدريبات؛ تستخدم لتوضيح الدرس بعد مطابقة المنهج الرسمي.'),
('highskills','هاي سكيلز - المكتبة المجانية','https://highskillsacademy.com/library','highskillsacademy.com','general','summaries_assessments',0.55,'ملخصات وتقييمات لبعض الصفوف؛ يجب التحقق من تغطية الصف والترم.'),
('madrsah','مدرسة دوت كوم','https://madrsah.com/','madrsah.com','general','lesson_explanations',0.55,'شرح وأمثلة وتمارين؛ مورد مساعد لا مصدر رسمي.'),
('aloostaz','ألو أستاذ - المناهج والمحتوى','https://aloostaz.com/eg/manahej','aloostaz.com','general','supplementary_files',0.55,'كتب وملخصات وحلول؛ تُراجع حقوق الملفات ومصادرها قبل إعادة الاستخدام.'),
('sahl_egypt','سهل - المنهج المصري','https://new.sahl.info/EG','new.sahl.info','general','lesson_summaries',0.60,'فهرسة كتب ومقررات ومواد شرح للمنهج المصري؛ يجب التحقق من تطابق الطبعة والعام الدراسي.')
ON CONFLICT (id) DO UPDATE SET
  name=EXCLUDED.name,url=EXCLUDED.url,domain=EXCLUDED.domain,track=EXCLUDED.track,
  source_kind=EXCLUDED.source_kind,trust=EXCLUDED.trust,notes=EXCLUDED.notes,
  enabled=TRUE,updated_at=NOW();

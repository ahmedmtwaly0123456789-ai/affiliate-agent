# Satellite Intelligence Research Platform

منصة بحثية سحابية لتحليل بيانات الاستشعار عن بعد متعددة المستشعرات ورسم خرائط احتمالية للمؤشرات السطحية المرتبطة بالتجاويف الطبيعية والظواهر الجيولوجية.

## مبادئ علمية
- لا تدّعي الأقمار الصناعية رؤية التجاويف مباشرة على عمق 20–25 متراً.
- المخرجات احتمالات ومؤشرات سطحية، وليست إثباتاً لوجود كهف أو عمقه.
- لا يتعلم النموذج من تنبؤاته باعتبارها حقائق؛ التدريب يتطلب عينات مرجعية موثقة.
- تحفظ مجموعات الاختبار الجغرافية مستقلة عن بيانات التدريب.
- كل نسخة نموذج وبياناتها وتقييمها قابلة للتتبع.

## البنية
- `api/`, `lib/`: واجهة API وواجهة الخدمة.
- `public/`: لوحة عربية أولية.
- `db/satellite/`: مخطط PostgreSQL مستقل باسم `satellite_research`.
- `satellite/catalog/`: سجل مصادر البيانات.
- `satellite/models/`: سجل النماذج التأسيسية وحالة مراجعة تراخيصها.
- `satellite/training/`: سياسات إعداد البيانات والتدريب والتعلم النشط.
- `scripts/`: ترحيل قاعدة البيانات وفحوصات المشروع.
- `.github/workflows/`: CI والترحيل والتنظيف.

## التشغيل السحابي
- GitHub Actions: الفحوصات، ترحيل المخطط، والمهام المجدولة.
- Neon PostgreSQL: بيانات الدراسة والبيانات الوصفية والنتائج.
- Vercel: الواجهة وAPI.
- تخزين الصور الخام والرقع الكبيرة يجب أن يكون في مخزن ملفات/كائنات، وليس داخل PostgreSQL.

## الإعداد
اضبط `DATABASE_URL` في GitHub Actions Secrets وVercel Environment Variables. لا تضع مفاتيح أو أسراراً في Git.

## الحالة الحالية
المرحلة الأولى: تأسيس البنية وقاعدة البيانات والواجهة وسجل النماذج. لم يبدأ تدريب نموذج فعلي أو إصدار نتائج علمية بعد.

## Scientific literature knowledge base (RAG)

- Curated registry: `data/research/satellite_literature_registry.json`.
- Retrieval chunks: `data/research/scientific_knowledge_chunks.jsonl`.
- Bibliography and scientific interpretation notes: `docs/EXPANDED_SATELLITE_SUBSURFACE_BIBLIOGRAPHY_V3.md`.
- Python index builder: `scripts/build-scientific-knowledge-index.py`.
- API: `GET /api/satellite/knowledge` and `GET /api/satellite/knowledge/search?q=desert+radar+penetration&limit=6`.
- The API returns ranked references, source URLs/DOIs, evidence classes, methods, findings, limitations and a citation-bearing context block for downstream AI reasoning.
- Every retrieved record distinguishes satellite-operational evidence from laboratory, ground, airborne or validation-only context.
- The current retrieval baseline is transparent lexical ranking with synonym expansion; it is not an embedding model and does not train model weights.
- Full-text availability is tracked per paper. Metadata/abstract-only records are not represented as full-text ingestion. Open-access full text is not copied into the repository unless the licence and source terms permit it.
- References are retrieval context, not ground truth. They must not be converted automatically into cavity labels or numerical depth targets.
- Any downstream AI answer must cite retrieved papers and explicitly state the relevant transfer limitations.

Build the chunk file:
```bash
python scripts/build-scientific-knowledge-index.py
```

### Current evidence corpus (schema 1.7; proposed in PR #91)
- 52 structured literature records and 249 citation-preserving retrieval chunks after the 2026 literature expansion.
- Bibliography entries 91–101 include 2026 spaceborne InSAR/deep-learning studies, a systematic karst review, a negative/limiting PSI-InSAR result, a low-confidence Giza VHR claim, and four additional 2026 studies (entries 98–101).
- Key methodological lesson: recent deep-learning papers segment *surface subsidence patterns* in interferograms; their labels are manually mapped surface-response polygons, not underground cavity geometry or depth.
- The 2026 TerraSAR-X/Sentinel-1 fringe study reports a large subsidence area around a roughly 500 m diameter sinkhole (the diameter describes the sinkhole, not the subsidence footprint). Its 0.98/0.92 values are maximum weighted F1 scores across 12 interferograms; class-imbalance metrics are lower, and none of these scores transfer to a 100 m² target.
- Mixed-platform studies retain explicit provenance for LiDAR, UAV, hydrochemical and field inputs; these are not operational satellite inputs in this project.
- The Giza chamber interpretation is retained as an unverified hypothesis only; it is not a confirmed find or a training label. The provider-backed AI route is disabled by default and requires explicit external-processing consent and administrator authorization.

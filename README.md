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

### Current evidence corpus (schema 2.0)
- 107 structured literature records and 520 citation-preserving retrieval chunks (rebuilt on 2027-01-02; all 107 records represented). 45 records are metadata/abstract-only; registry presence does not imply full-text review.
- Bibliography entries 91–101 include 2026 spaceborne InSAR/deep-learning studies, a systematic karst review, a negative/limiting PSI-InSAR result, a low-confidence Giza VHR claim, and four additional 2026 studies (entries 98–101).
- Key methodological lesson: recent deep-learning papers segment *surface subsidence patterns* in interferograms; their labels are manually mapped surface-response polygons, not underground cavity geometry or depth.
- The 2026 TerraSAR-X/Sentinel-1 fringe study reports a large subsidence area around a roughly 500 m diameter sinkhole (the diameter describes the sinkhole, not the subsidence footprint). Its 0.98/0.92 values are maximum weighted F1 scores across 12 interferograms; class-imbalance metrics are lower, and none of these scores transfer to a 100 m² target.
- Mixed-platform studies retain explicit provenance for LiDAR, UAV, hydrochemical and field inputs; these are not operational satellite inputs in this project.
- The Giza chamber interpretation is retained as an unverified hypothesis only; it is not a confirmed find or a training label. The provider-backed AI route is disabled by default and requires explicit external-processing consent and administrator authorization.

## Separate 10 m × 10 m sampling stress case

This section documents a deliberately smaller 100 m² sampling stress case; it is **not** the project's approved operating AOI. The approved study target is 30 m × 30 m (900 m²), as specified in `docs/research/target-specification-900m2-10m.md`. The multispectral screening code distinguishes *having a native sample* from having enough samples for a multi-pixel statistical summary. A 10 m Sentinel-2 pixel may intersect a 10 m × 10 m target only once (or not at all, depending on grid alignment and geolocation). The pipeline therefore reports:
- `not_observable`: zero valid native pixels intersect the target.
- `single_native_pixel_context_only`: one valid native pixel; retained and reported, but not treated as a reliable target statistic.
- `sparse_native_sampling_context_only`: 2–8 valid pixels; retained as limited context evidence, not a target-detection result.
- `adequate_for_internal_summary_only`: at least 9 valid pixels; permits only an internal surface-statistics summary, not underground observability.

The nine-pixel floor is a conservative software gate for a multi-pixel summary. It is **not** a universal remote-sensing law, a minimum for recording observations, or evidence that a 100 m² target is resolved. Native ground sampling, effective resolution, geolocation error, resampling history, and sensor point-spread characteristics must still be considered. Sentinel-1 GRD and HLS/Prithvi contextual embeddings do not become 10 m target-resolving data through resampling or cropping. No depth estimate or cavity probability is produced by this change.


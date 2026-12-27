# مُختار — نظام التسويق بالعمولة السحابي والأوتوماتيكي

نظام متكامل يعمل سحابياً عبر **Vercel + GitHub Actions** بدون خادم خاص، ويغطي:
- **اختيار وتحديث المنتجات تلقائياً** من سوق **Digistore24** (أو من `data/watchlist.json`) مع فحص يومي للروابط وتعطيل المعطّل.
- **اكتشاف متعدد الشبكات** من Digistore24 وPartnerStack عبر APIs رسمية، مع فحص الروابط ودمج المنتجات في الكتالوج.
- **صفحة هبوط عربية/إنجليزية متجاوبة (Link Hub)** على Vercel تُحدَّث تلقائياً من `catalog.json` ومنشورات الذكاء الاصطناعي.
- **بوت تيليجرام ذكي (Gemini)** يرد على استفسارات المستخدمين بأزرار تصنيفات + أوامر إدارة للمشرف (`/stats`, `/top`, `/post`).
- **نشر تلقائي متعدد القنوات** مرتين يومياً:
  - الموقع (`data/posts.json`)
  - خلاصة RSS 2.0 (`/feed.xml` و`/api/feed`) للربط مع **Make / Zapier / IFTTT / Buffer / Pinterest**
  - قناة تيليجرام (`TELEGRAM_CHANNEL_ID`)
  - Webhook عام (`AUTO_POST_WEBHOOK_URL`) للنشر التلقائي على X / Facebook / LinkedIn / Instagram / n8n
  - Discord (`DISCORD_WEBHOOK_URL`) اختياري
- **تتبّع حقيقي للنقرات والمبيعات**:
  - كل رابط يمر عبر `/api/r?id=...&ch=...` ويحفظ النقرة في **Upstash Redis / Vercel KV** أو **Cloudflare KV** مع تمرير `cid` و`sid1` و`sid2` إلى Digistore24.
  - نقطة استقبال **S2S Postback / IPN** جاهزة على `/api/postback` لتسجيل المبيعات تلقائياً وإرسال إشعار فوري على تيليجرام.
- **حلقة تعلم ذاتي أسبوعية** تعيد حساب `dynamic_score` تلقائياً لترتيب المنتجات الأعلى أداءً في المقدمة.
- **لوحة إحصائيات محمية** على `/dashboard`.
- **CRM وB2B على Neon PostgreSQL** مع مصادقة، عزل بيانات الشركات، اشتراكات، فواتير، مفاتيح API، وwebhooks.
- **وكلاء ذكاء اصطناعي حقيقيون** عبر Gemini tool-calling، تفويض، صلاحيات، ذاكرة، تقييم ذاتي، MCP، وإعادة محاولة.
- **حملات وروابط مختصرة** مع تتبع النقرات والتحويلات والإيرادات.

---

## هيكل المشروع
```text
api/
  index.js              # الموجه الرئيسي (كل الواجهات في دالة واحدة)
lib/
  storage.js        # طبقة تخزين موحدة (Upstash Redis / Vercel KV أو Cloudflare KV)
  catalog.js        # قراءة وتوحيد وترتيب الكتالوج وبناء روابط تتبع Digistore24
  gemini.js         # تكامل Gemini مع إفصاح إلزامي
  database.js       # عميل Neon PostgreSQL
  crm-b2b.js        # منطق CRM/B2B والمصادقة والعزل
  affiliate-campaigns.js # الحملات والروابط والتتبع
public/
  index.html            # صفحة الهبوط (عربي RTL + زر تبديل إنجليزي)
  styles.css            # تصميم تحريري نظيف (Vanilla CSS)
  app.js                # فلترة وبحث وترتيب وتحميل حي للمنتجات والمنشورات
  dashboard.html / .js  # لوحة إحصائيات محمية بـ ADMIN_SECRET
  feed.xml / sitemap.xml / robots.txt
scripts/
  common.py             # أدوات مشتركة بدون أي مكتبات خارجية
  agent_runtime.py      # Runtime الوكلاء الحقيقي مع Gemini tool-calling
  mcp_server.py         # MCP server لسجل الأدوات
  affiliate_networks.py # محولات Digistore24 وPartnerStack
  discover_products.py  # اكتشاف المنتجات وإثرائها عبر Gemini
  content_quality.py    # بوابة الجودة والامتثال
  seo_agent.py          # تحليل Niches وSEO
  audience_agent.py     # شخصيات الجمهور
  ab_hooks.py           # Hooks للاختبار
  performance_agent.py  # EPC والتحويل والإيرادات والـ ROI
  social_publisher.py   # TikTok/Facebook/Instagram عبر OAuth
  sync_catalog.py       # فحص الروابط ومزامنة KV وتوليد RSS/sitemap
  generate_and_publish.py # توليد ونشر المحتوى متعدد القنوات
  weekly_report.py      # التقرير الأسبوعي على تيليجرام
  learn_weights.py      # التعلم الذاتي وتحديث dynamic_score
```

---

## 1. إعداد المتغيرات السرية (Secrets)

أضف المفاتيح التالية في **GitHub** (`Settings → Secrets and variables → Actions`) وفي **Vercel** (`Project Settings → Environment Variables`). راجع `.env.example`.

| المتغير | مطلوب في | الوصف |
|---|---|---|
| `DIGISTORE24_ID` | Vercel + GitHub | معرّف الأفلييت الخاص بك |
| `SITE_BASE_URL` | GitHub | رابط مشروعك على Vercel (مثال: `https://affiliate-agent.vercel.app`) |
| `GEMINI_API_KEY` | Vercel + GitHub | مفتاح Google Gemini لتوليد الردود والمراجعات |
| `TELEGRAM_BOT_TOKEN` | Vercel + GitHub | توكن البوت من `@BotFather` |
| `TELEGRAM_CHAT_ID` | Vercel + GitHub | رقم محادثتك لاستلام التقارير وتنبيهات المبيعات وأوامر المشرف |
| `TELEGRAM_CHANNEL_ID` | GitHub (اختياري) | معرّف قناة تيليجرام للنشر التلقائي (مثال: `@mychannel`) |
| `ADMIN_SECRET` | Vercel | كلمة سر لوحة `/dashboard` وواجهة `/api/stats` |
| `POSTBACK_SECRET` | Vercel (إلزامي) | رمز سري لحماية رابط `/api/postback`، وبدونه تُرفض الطلبات |
| `TELEGRAM_WEBHOOK_SECRET` | Vercel (إلزامي للبوت) | يجب أن يطابق `secret_token` المرسل عند تفعيل الـ Webhook |
| `DIGISTORE24_API_KEY` | GitHub (لاكتشاف المنتجات تلقائياً) | مفتاح Digistore24 API لاختيار أفضل عروض السوق تلقائياً |
| `PARTNERSTACK_API_KEY` | GitHub | مفتاح PartnerStack Partner API |
| `DATABASE_URL` | Vercel + GitHub | connection string من Neon PostgreSQL |
| `CRM_ADMIN_SECRET` | Vercel + GitHub | سر حماية واجهات CRM والحملات |
| `VERCEL_TOKEN` | GitHub | توكن نشر Vercel الآلي |
| `VERCEL_ORG_ID` / `VERCEL_PROJECT_ID` | GitHub | معرفات مشروع Vercel للنشر الآلي |
| `KV_REST_API_URL` / `KV_REST_API_TOKEN` | Vercel + GitHub | الأسهل مع Vercel (إضافة **Upstash Redis** بنقرة واحدة من Vercel Marketplace) |
| `CF_ACCOUNT_ID` / `CF_CATALOG_KV_ID` / `CF_CHAT_KV_ID` / `CF_API_TOKEN` | Vercel + GitHub | بديل إذا كنت تفضل **Cloudflare KV** |
| `AUTO_POST_WEBHOOK_URL` | GitHub (اختياري) | رابط Webhook لـ Make / n8n / Zapier للنشر على بقية الشبكات |
| `DISCORD_WEBHOOK_URL` | GitHub (اختياري) | رابط Discord Webhook للنشر التلقائي في سيرفر Discord |

---

## 2. تفعيل Webhook بوت تيليجرام (مرة واحدة)
استبدل القيم وافتح الرابط في المتصفح أو عبر `curl`:
```bash
curl -X POST "https://api.telegram.org/bot<TELEGRAM_BOT_TOKEN>/setWebhook" \
  -d "url=https://<YOUR_VERCEL_DOMAIN>/api/telegram" \
  -d "secret_token=<TELEGRAM_WEBHOOK_SECRET>"
```
وللنشر التلقائي في قناة تيليجرام: أضف البوت كمشرف (**Admin**) في القناة بصلاحية **Post Messages**.

---

## 3. ربط تتبع المبيعات التلقائي (Digistore24 S2S Postback)
في حساب Digistore24 انتقل إلى: `Sales & partners → Integrations → Add New Integration → S2S Postback` وضع الرابط التالي:
```text
https://<YOUR_VERCEL_DOMAIN>/api/postback?secret=<POSTBACK_SECRET>&event=payment&product_id={product_id}&amount={earning_amount}&cid={cid}&sid1={sid1}&tx={transaction_id}
```
عند كل عملية بيع أو استرداد سيتم تسجيلها سحابياً، وتحديث أوزان التعلم الذاتي، وإرسال إشعار فوري لك على تيليجرام.

---

## 4. تشغيل الاختبارات محلياً
```bash
npm run check
npm run test:node
python3 -m unittest discover -s tests -p "test_*.py" -v
```

## 4.1 مسارات API المباشرة

تعرض ملفات `api/*.js` مسارات Vercel المباشرة مثل `/api/catalog` و`/api/health` و`/api/feed`
بدلاً من الاعتماد على rewrite عام. هذا يجعل التوجيه مستقلاً عن إعدادات إعادة الكتابة في Vercel.

عندما يكون تخزين KV مضبوطاً، تفشل عمليات الكتابة أو القراءة ذات الصلة بخطأ صريح
بدلاً من إخفاء الفشل والرد بنجاح. في وضع عدم وجود تخزين، تستمر المسارات العامة
في العمل، بينما تتطلب مسارات تتبع المبيعات والتقارير تخزيناً فعّالاً.

## 4.2 CRM وB2B على Neon PostgreSQL

يتضمن المشروع واجهات CRM وB2B تعمل على قاعدة بيانات PostgreSQL عبر Neon:

- CRM: جهات الاتصال، الصفقات، خط المبيعات، المهام، الملاحظات، الحملات، والتحليلات.
- B2B: الشركات، أعضاء الفرق، الاشتراكات، الفواتير، مفاتيح API، ولوحة الشريك.
- ضبط `DATABASE_URL` إلى connection string الخاص بـ Neon.
- تشغيل `npm run db:migrate` لإنشاء الجداول والفهارس.

المسارات الأساسية:

```text
/api/crm?resource=contacts
/api/crm?resource=deals
/api/crm?resource=pipeline
/api/crm?resource=analytics
/api/b2b?resource=companies
/api/b2b?resource=team_members
/api/b2b?resource=subscriptions
/api/b2b?resource=invoices
/api/b2b?resource=api_keys
/api/b2b?resource=partner_dashboard&company_id=<uuid>
```

تدعم الموارد العامة `GET` للقائمة أو `GET&id=<uuid>` للسجل، و`POST` لإنشاء سجل،
و`PUT/PATCH&id=<uuid>` للتعديل، و`DELETE&id=<uuid>` للحذف. تُعرض مفاتيح API الخام
مرة واحدة عند الإنشاء، ويُحفظ hash منها فقط في قاعدة البيانات.

يتم حماية واجهات CRM والحملات بـ `CRM_ADMIN_SECRET`، ويُستخدم `company_id`
لعزل سجلات الشركات. مفاتيح B2B تُستخدم كـ Bearer tokens وتدعم scopes.
لا تنشر هذه المسارات دون ضبط الأسرار وتهيئة Neon.

## 4.3 أتمتة الوكلاء الكاملة

يوجد Workflow باسم `AI Agent Orchestration` يعمل يومياً، وعند كل push إلى `main`
وعند التشغيل اليدوي. يستخدم `scripts/agent_runtime.py` Gemini function-calling
لتفويض المهام إلى وكلاء متخصصين، ويستخدم fallback حتمياً عند غياب Gemini.
يُشغل الاختبارات قبل أي مزامنة أو نشر.

الإجراءات المسموحة تشمل الاختبارات، مزامنة الكتالوج، نشر المحتوى، التعلم الذاتي،
مراقبة المنتجات، التقرير الأسبوعي، ترحيل قاعدة البيانات، SEO، الجودة،
المعرفة، الأداء، الحملات، النشر المعتمد، والنشر الاجتماعي.
لا ينفذ المنسق أوامر shell مولدة من الذكاء الاصطناعي؛ جميع الأوامر موجودة في allowlist ثابتة.

تُحفظ آخر 30 دورة في `data/agent_runs.json`. عند ضبط أسرار Vercel، ينشر Workflow
الإصدار الإنتاجي تلقائياً بعد commit. عند غياب الأسرار، تستمر العمليات المحلية
ويتم تخطي خطوات السحابة بأمان.

## 4.4 الحملات والروابط المختصرة

- إنشاء حملات عبر `/api/campaigns`.
- إنشاء رابط مختصر عبر `/api/links`.
- تحويل `/go/<code>` مع تسجيل النقرات والبلد والجهاز بشكل مجهّل.
- ربط النقرات بالحملات والمنتجات، وقياس التحويلات والإيرادات.
- واجهة إدارة في `/campaigns`.

## 4.5 بوابة جودة والتعلم من الفشل

يجب أن يجتاز المحتوى بوابة الجودة قبل النشر:

- إفصاح واضح.
- رابط تتبع موجود.
- CTA واحد.
- منع ادعاءات الربح والنتائج الطبية والمالية المضمونة.
- مراجعة أدلة اختيارية عبر Gemini.
- فحص قواعد المنصة لـTikTok وMeta وReddit وYouTube.

القيمة الافتراضية هي `REQUIRE_HUMAN_REVIEW=0`، لذلك يجتاز المحتوى بوابة الجودة
ويُنشر تلقائياً من دون موافقة بشرية.

إذا فشل المحتوى، تُحذف المسودة ولا يُنشر، ويُسجل سبب الفشل في
`data/knowledge/failures.json` ليستخدمه وكيل المعرفة في منع تكرار الخطأ.
يمكن إعادة تفعيل المراجعة البشرية مؤقتاً بإضافة GitHub Variable باسم
`REQUIRE_HUMAN_REVIEW` بقيمة `1`.

## 4.6 SEO، الجمهور، وA/B hooks

تولد الوكلاء الآلية:

- شخصيات جمهور ونقاط ألم ودوافع في `data/audience_personas.json`.
- Hooks للاختبار في `data/ab_hooks.json`.
- تحليل niche وكلمات مفتاحية ومخططات SEO في `data/seo_briefs.json`.
- تقارير EPC والتحويل والإيرادات والـ ROI في `data/performance_reports.json`.

## 4.7 النشر الاجتماعي عبر OAuth

يدعم `scripts/social_publisher.py` TikTok وFacebook وInstagram عند ضبط
اعتماديات OAuth. عند غياب الاعتماديات، يسجل الحالة `skipped` ولا يوقف المنسق.

## 4.8 CRM/B2B والأمان

- `CRM_ADMIN_SECRET` يحمي واجهات CRM والحملات.
- مفاتيح B2B تُحفظ كـ hash وتدعم scopes.
- جميع سجلات CRM وB2B تُعزل حسب `company_id`.
- سجل تدقيق في `crm_audit_log`.
- حدود اشتراك عبر `limits` و`b2b_usage`.
- Webhooks مع سر يظهر مرة واحدة عند الإنشاء.

## 4.9 Runtime الوكلاء الحقيقي

يستخدم `scripts/agent_runtime.py` Gemini function-calling لتفويض المهام إلى وكلاء
متخصصين، ويستبدل Gemini بخطة حتمية آمنة عند غياب المفتاح.

- تفويض بين الوكلاء وفق تعليمات `.github/agents`.
- صلاحيات لكل وكيل في `data/agent_permissions.json`.
- ذاكرة طويلة الأجل في `data/agent_memory.json`.
- تقييم ذاتي وإعادة محاولة واحدة عند الفشل.
- MCP server في `scripts/mcp_server.py`.
- تنفيذ أدوات ثابتة فقط؛ لا ينفذ shell مولداً من الذكاء الاصطناعي.
- Workflow السحابي يشغل Runtime، ويتحقق من سجل MCP قبل commit/deploy.

## 4.10 اكتشاف المنتجات عبر عدة شبكات

يدعم `scripts/discover_products.py` اكتشافاً تلقائياً من:

- Digistore24 Marketplace.
- PartnerStack active partnerships.

يتم اختيار الشبكات عبر `AFFILIATE_NETWORKS`، ويُضاف فقط رابط قابل للتتبع
ويُفحص قبل إدراجه في `catalog.json`.

المفاتيح المطلوبة:

```text
DIGISTORE24_API_KEY
PARTNERSTACK_API_KEY
```

إعدادات اختيارية:

```text
AFFILIATE_NETWORKS=digistore24,partnerstack
PARTNERSTACK_DISCOVERY_MAX_PAGES=5
DIGISTORE24_MIN_COMMISSION=40
DISCOVERY_MAX_ITEMS=12
```

تُضاف مفاتيح API إلى GitHub Secrets، بينما تُضاف القيم غير السرية إلى GitHub Variables.
لا يمكن إنشاء API Key تلقائياً؛ يجب إنشاءه مرة واحدة من حساب كل منصة.

## 4.11 الحماية والتعلم الذاتي المتقدم

يتضمن المشروع طبقات حماية وتشغيل إضافية:

- **Publish Guard:** يمنع النشر المكرر ويحتفظ بحالات publishing/published/verification_pending.
- **Kill Switch:** تعطيل كل الأتمتة عبر `AUTOMATION_ENABLED=0`.
- **Quotas:** حدود يومية للنشر وتشغيل الوكلاء والطلبات الشبكية.
- **Idempotency:** منع تكرار النقرات والتحويلات عبر مفاتيح فريدة.
- **Database retries:** إعادة محاولة deadlock وserialization failures.
- **Webhook security:** HTTPS فقط، حظر IP الداخلي، توقيع HMAC، retries.
- **Experiment engine:** تقييم التجارب، confidence threshold، promotion وrollback.
- **Knowledge engine:** إنشاء failure signatures وقواعد تعلم من الأخطاء المتكررة.
- **Evidence registry:** تسجيل الادعاءات والمصادر وأجزاء الأدلة.
- **Source freshness:** تصنيف المصادر إلى fresh/stale/unknown.
- **Agent evals:** اختبار صلاحيات الوكلاء واختيار الأدوات.
- **Observability:** correlation IDs، durations، tool calls، and cost fields.

المتغيرات المرتبطة:

```text
AUTOMATION_ENABLED=1
MAX_PUBLISHES_PER_DAY=5
MAX_AGENT_RUNS_PER_DAY=40
MAX_NETWORK_REQUESTS_PER_HOUR=100
MAX_FAILURES_BEFORE_PAUSE=3
WEBHOOK_SIGNING_SECRET=
WEBHOOK_MAX_ATTEMPTS=4
```

يُحفظ سجل التشغيل في `data/agent_trace.json`، وحالة الحماية في
`data/automation_state.json`، والتجارب في `data/experiments.json`,
والقواعد المتعلمة في `data/learned_rules.json`.

> **ملاحظة:** جميع الـ Workflows مصممة لتعمل بأمان بدون فشل متسلسل حتى قبل إضافة جميع المفاتيح الاختيارية؛ وبمجرد إضافة المفتاح تعمل القناة الخاصة به تلقائياً في الدورة التالية.

---

## 5. المقالات القصيرة الآلية

أضف موضوعاً في `data/topics.json`:
```json
{ "topics": [ {
  "slug": "example-product-review",
  "question": "هل يناسب المنتج (كذا) المبتدئين؟",
  "source_url": "https://رابط-صفحة-المنتج-الرسمية",
  "catalog_id": "",
  "link": "https://رابط-العمولة-الخاص-بك"
} ] }
```
- `slug`: حروف إنجليزية صغيرة وأرقام وشرطات.
- `catalog_id`: رقم المنتج في `catalog.json` لتُحسب النقرات. إن تركته فارغاً يُستخدم `link`.

1. من تبويب **Actions** شغّل **Draft Automatic Short Article** (أو انتظر يوم الإثنين).
2. تُشغّل الاختبارات داخل المهمة نفسها.
3. يُضاف المقال إلى `main` مباشرة، ثم يبني المنسق صفحته على `/articles`.
4. لا توجد مراجعة بشرية للمقالات القصيرة؛ الاعتماد هو الاختبارات وبوابة البناء.

مرة واحدة: فعّل `Settings → Actions → General → Allow GitHub Actions to create and approve pull requests`.

---

## 6. المساعد الذكي (Workflow: AI Assistant، أسبوعياً)
- ينبهك على تيليجرام إذا تعطلت صفحة منتج من `data/topics.json` أو تغيرت الأسعار الظاهرة فيها.
- يكتب منشورات وسيناريو فيديو لكل مقال معتمد، ويرسلها لك لتنشرها بنفسك.
- يقترح مواضيع من أسئلة البوت (يتطلب تخزين KV).
- البوت يعتمد على المقالات المعتمدة، والتقرير الأسبوعي يضيف اقتراحاً عند توفر 30 نقرة على الأقل.

---

## 7. خيارات المقالات
في `data/topics.json`:
```json
{
  "topics": [ { "slug": "first", "question": "...", "source_url": "https://...", "english": true, "question_en": "..." } ],
  "comparisons": [ { "slug": "first-vs-second", "question": "...", "articles": ["first", "second"], "link": "" } ]
}
```
- الترجمة والمقارنة تُنشأ وتُضاف تلقائياً بعد نجاح الاختبارات.
- عند تغير أسعار صفحة منتج يُفتح Pull Request تحديث، وتراجعه قبل الدمج.
- `title_b` في ترويسة المقال عنوان بديل للتجربة (يعمل مع `catalog_id` فقط)؛ احذفه لإيقافها.
- صورة المشاركة تُنشأ تلقائياً عند النشر.

---

## 8. الوكلاء يديرون كل المهام

المنسق (`.github/workflows/agent_orchestration.yml`) هو المجدول الوحيد. كل مهمة لها وكيل مسؤول، ويشغّلها المنسق وينتظر نتيجتها.

| المهمة | الوكيل | متى |
|---|---|---|
| الاختبارات | affiliate-testing | كل صباح 10:00 UTC |
| مزامنة الكتالوج | affiliate-deployment | يومياً |
| النشر | affiliate-content | 10:00 و18:00 UTC |
| التعلم الذاتي والتقرير الأسبوعي | affiliate-performance | الأحد |
| مقال جديد وبناء الصفحات | affiliate-content | الاثنين |
| مساعد المنتجات والأفكار | affiliate-knowledge | الاثنين |
| المراقبة ثم الإصلاح | affiliate-testing | يومياً |
| **رادار الطلب:** يبحث عمن يطلب سلعة ويجهز رداً | affiliate-intent-hunter | 10:00 و18:00 UTC |
| نشر المنشور على فيسبوك/إنستغرام/تيك توك | affiliate-social-publisher | يومياً |
| المحتوى المعتمد وقاعدة المعرفة | human-review و knowledge | يومياً |

- **حصة Gemini:** طلب واحد يومياً لمراجعة النتائج، إضافة إلى طلبات كتابة المحتوى. دفع الكود لا يشغّل الوكلاء. عند نفاد الحصة تعمل المهام بالسكربتات ويصلك تنبيه تيليجرام. كتابة المقالات والإصلاح ينتظران عودة الحصة.
- **الإصلاح التلقائي:** يُدمج في `main` بعد نجاح الاختبارات (في بيئة دون مفاتيح) وموافقة وكيل المراجعة. لا يستطيع تعديل `api/` ولا ملفات الأمان وقاعدة البيانات ولا الاختبارات ولا الـ workflows. للتراجع استخدم `git revert`.
- ملف `data/lessons.md` هو ذاكرة وكلاء الإصلاح.
- **للإيقاف:** أضف متغير المستودع `AUTOMATION_ENABLED=0`.
- **الإعداد:** فعّل **Issues** من إعدادات المستودع.

- **صورة المنشور:** صورة المنتج إن وُجدت في الكتالوج (`image_url`)، وإلا تُرسم صورة باسم المنتج وسعره في `public/assets/social/` وتُنشر على إنستغرام في الدورة التالية بعد أن تصبح متاحة على الموقع. و`META_MEDIA_URL` احتياطي أخير. تحتاج `SITE_BASE_URL`.

### رادار الطلب (`scripts/intent_hunter.py`)
النظام يبحث بنفسه عن الأشخاص الذين يطلبون سلعة، ولا ينتظر الزائر:
1. يختار عبارات بحث من منتجات الكتالوج (أربع كل دورة بالتناوب).
2. يبحث عبر واجهات رسمية عامة: Hacker News وStack Exchange، وReddit اختيارياً (`REDDIT_CLIENT_ID` و`REDDIT_CLIENT_SECRET`).
3. يرشّح المنشورات الحديثة التي فيها صيغة طلب، ثم يسأل Gemini في طلب واحد: هل الطلب حقيقي؟ وأي منتج يناسبه؟ ويكتب رداً صادقاً يذكر العيب.
4. يرسل لك الفرصة والرد المقترح على تيليجرام، ويحفظها في `data/leads.json`.
5. ينشر على قناتك جواباً عاماً للسؤال نفسه (يوقف بـ `INTENT_CHANNEL_POSTS=0`).
- **لا يرد آلياً على الغرباء**: ذلك يخالف قواعد المنتديات وقوانين الإزعاج التسويقي، وقد يحظر حساباتك. أنت من ينشر الرد.
- الرابط والإفصاح يضيفهما الكود دائماً، ولا يُترك ذلك للنموذج.
- دون Gemini يعتمد على تطابق كلمات صارم فقط.

### مزوّد الذكاء الاصطناعي البديل
Gemini هو الأساس. إذا فشل أي طلب (نفاد الحصة اليومية أو مفتاح غير صالح أو انقطاع) يجيب **z.ai** تلقائياً عبر `ZAI_API_KEY` (النموذج الافتراضي `glm-5.4` ويُغيَّر بالمتغير `ZAI_MODEL`). ينطبق هذا على الرادار والمقالات والتقارير وبوت تيليجرام. استدعاءات تفويض الأدوات تبقى على Gemini، وإذا تعطل تعمل المهام بالسكربتات.

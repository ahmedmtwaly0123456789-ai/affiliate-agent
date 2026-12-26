# مُختار — نظام التسويق بالعمولة السحابي والأوتوماتيكي

نظام متكامل يعمل سحابياً عبر **Vercel + GitHub Actions** بدون خادم خاص، ويغطي:
- **اختيار وتحديث المنتجات تلقائياً** من سوق **Digistore24** (أو من `data/watchlist.json`) مع فحص يومي للروابط وتعطيل المعطّل.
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

---

## هيكل المشروع
```text
api/
  index.js              # الموجه الرئيسي (health, catalog, posts, feed, r, postback, stats, telegram)
  lib/storage.js        # طبقة تخزين موحدة (Upstash Redis / Vercel KV أو Cloudflare KV)
  lib/catalog.js        # قراءة وتوحيد وترتيب الكتالوج وبناء روابط تتبع Digistore24
  lib/gemini.js         # تكامل Gemini مع إفصاح إلزامي
public/
  index.html            # صفحة الهبوط (عربي RTL + زر تبديل إنجليزي)
  styles.css            # تصميم تحريري نظيف (Vanilla CSS)
  app.js                # فلترة وبحث وترتيب وتحميل حي للمنتجات والمنشورات
  dashboard.html / .js  # لوحة إحصائيات محمية بـ ADMIN_SECRET
  feed.xml / sitemap.xml / robots.txt
scripts/
  common.py             # أدوات مشتركة بدون أي مكتبات خارجية
  discover_products.py  # اكتشاف المنتجات من Digistore24 وإثرائها عبر Gemini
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

> **ملاحظة:** جميع الـ Workflows مصممة لتعمل بأمان بدون فشل متسلسل حتى قبل إضافة جميع المفاتيح الاختيارية؛ وبمجرد إضافة المفتاح تعمل القناة الخاصة به تلقائياً في الدورة التالية.

---

## 5. المقالات (مسودة آلية ومراجعة منك)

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

1. من تبويب **Actions** شغّل **Draft Review Article** (أو انتظر يوم الإثنين).
2. افتح الـ Pull Request، وصحح المعلومات، واكتب رأيك مكان السطر المحدد، ثم **Merge**.
3. تُنشر الصفحة على `/articles`. لا يُنشر مقال ما دام السطر المحدد موجوداً.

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
- الترجمة والمقارنة تُفتحان كمسودات Pull Request بعد اعتماد المقالات الأصلية، ولا تُنشران قبل مراجعتك.
- عند تغير أسعار صفحة منتج يُفتح Pull Request بتحديث مقترح، دون المساس بقسم رأيك.
- `title_b` في ترويسة المقال عنوان بديل للتجربة (يعمل مع `catalog_id` فقط)؛ احذفه لإيقافها.
- صورة المشاركة تُنشأ تلقائياً عند النشر.

---

## 8. الوكلاء (المراقبة والإصلاح والتعلم)
| الوكيل | المهمة | متى |
|---|---|---|
| المراقب | يفحص الاختبارات والموقع والبوت والمهام الفاشلة ويفتح Issue | يومياً 07:00 UTC |
| المصلح | يقترح تعديلاً صغيراً لبلاغ واحد | يومياً 07:30 UTC |
| المراجع | يقبل التعديل أو يرفضه بعد نجاح الاختبارات | مع المصلح |

- لا يُدمج أي إصلاح دون موافقتك. ملف `data/lessons.md` هو ذاكرة الوكلاء ويمكنك تعديله.
- الإعداد: فعّل **Issues**، وخيار **Allow GitHub Actions to create and approve pull requests**.
- في Vercel اجعل المتغيرات السرية لبيئة **Production** فقط، حتى لا تصل إلى معاينات فروع الوكلاء.

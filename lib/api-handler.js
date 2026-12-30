import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { neon } from "@neondatabase/serverless";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");

function send(res, status, payload) {
  res.statusCode = status;
  res.setHeader?.("Content-Type", "application/json; charset=utf-8");
  res.setHeader?.("Cache-Control", "no-store");
  res.end ? res.end(JSON.stringify(payload)) : res.json?.(payload);
}

function readBundledCatalog() {
  const file = path.join(ROOT, "data", "claimfinder", "sources.json");
  const catalog = JSON.parse(fs.readFileSync(file, "utf8"));
  const reviewFile = path.join(ROOT, "data", "claimfinder", "source-verification.json");
  const review = JSON.parse(fs.readFileSync(reviewFile, "utf8"));
  const byId = new Map(review.entries.map((entry) => [entry.sourceId, entry]));
  return {
    ...catalog,
    countries: catalog.countries.map((country) => ({
      ...country,
      sources: country.sources.map((source) => {
        const entry = byId.get(source.id);
        return {
          ...source,
          contentVerificationStatus: entry?.status || "not_reviewed",
          contentVerifiedAt: entry ? review.reviewedAt : null,
          evidenceUrl: entry?.evidenceUrl || null,
          verificationNote: entry?.note || ""
        };
      })
    }))
  };
}

async function readCatalog() {
  const bundled = readBundledCatalog();
  if (!process.env.DATABASE_URL) return { catalog: bundled, source: "bundled" };

  try {
    const sql = neon(process.env.DATABASE_URL);
    const result = await sql.query(`
      SELECT source_id, country_code, name, authority, url, role, access_mode,
             automation_status, coverage, limitations, link_status, link_checked_at,
             content_verification_status, content_verified_at, evidence_url, verification_note
      FROM claimfinder.official_sources
      ORDER BY country_code, source_id
    `);
    const rows = Array.isArray(result) ? result : (result?.rows || []);
    if (!rows.length) return { catalog: bundled, source: "bundled" };

    const countries = bundled.countries.map((country) => ({
      ...country,
      sources: rows.filter((row) => row.country_code === country.code).map((row) => ({
        id: row.source_id,
        name: row.name,
        authority: row.authority || row.name,
        url: row.url,
        role: row.role,
        access: row.access_mode,
        automation: row.automation_status,
        coverage: Array.isArray(row.coverage) ? row.coverage : [],
        notes: row.limitations || "",
        linkStatus: row.link_status || "not_checked",
        linkCheckedAt: row.link_checked_at || null,
        contentVerificationStatus: row.content_verification_status || "not_reviewed",
        contentVerifiedAt: row.content_verified_at || null,
        evidenceUrl: row.evidence_url || null,
        verificationNote: row.verification_note || ""
      }))
    }));
    return { catalog: { ...bundled, countries }, source: "database" };
  } catch {
    return { catalog: bundled, source: "bundled" };
  }
}

const COUNTRY_GUIDANCE = {
  NZ: { title: "نيوزيلندا", steps: ["ابحث بالاسم عن الشخص أو المؤسسة في سجل Inland Revenue الرسمي.", "تقديم المطالبة يتطلب myIR وإثبات الملكية أو الصفة القانونية.", "قد تستغرق المطالبة 12 أسبوعاً على الأقل؛ لا ترسل بيانات myIR إلى ClaimFinder."], warning: "السجل لا يشمل كل أنواع الأموال أو المبالغ الضريبية المستردة؛ توجد مسارات منفصلة لدى Treasury وPublic Trust." },
  SG: { title: "سنغافورة", steps: ["استخدم سجل الحكومة للأموال غير المطالب بها لدى الجهات العامة المشاركة.", "تواصل مع الجهة الحكومية المدرجة وقدّم إثبات الحق إليها مباشرة.", "بعض أموال وزارة القانون لها سجلات منفصلة."], warning: "شروط الموقع تمنع نسخ أو إعادة توزيع محتواه دون إذن كتابي؛ ClaimFinder يضع رابطاً فقط." },
  FR: { title: "فرنسا", steps: ["استخدم Ciclade للبحث عن الأموال المحولة إلى Caisse des Dépôts.", "أدخل الاسم وتاريخ الميلاد وأي بيانات مطلوبة داخل Ciclade فقط.", "النتيجة المحتملة ليست إثباتاً للاستحقاق؛ الجهة تفحص المستندات."], warning: "الخدمة مجانية وقد تشمل مستفيدين من أي جنسية، لكن الحساب أو العقد يجب أن يكون ضمن النطاق الفرنسي." },
  ZA: { title: "جنوب أفريقيا", steps: ["هذا المسار يخص منافع صندوق GEPF المحددة، وليس كل الأموال غير المطالب بها.", "تواصل مع GPAA لتحديد وجود استحقاق محتمل.", "أرسل مستندات الهوية والبنك والوفاة مباشرة إلى GPAA عند انطباقها."], warning: "لا ترفع وثائق الهوية أو تفاصيل البنك إلى ClaimFinder." },
  US: {
    title: "الولايات المتحدة",
    steps: [
      "افحص كل ولاية عشت أو عملت أو مارست فيها نشاطاً تجارياً، وليس ولاية إقامتك الحالية فقط.",
      "استخدم دليل NAUPA للوصول إلى برنامج الولاية الرسمي. بوابة MissingMoney تغطي الولايات المشاركة فقط.",
      "للمدفوعات أو الأصول الفيدرالية، راجع الجهة المختصة؛ لا توجد قاعدة اتحادية واحدة لكل أنواع المستحقات."
    ],
    warning: "البحث والمطالبة عبر برامج الولايات الرسمية مجانيان. قد تختلف قواعد الوسطاء والرسوم حسب الولاية؛ لا توقع عقداً قبل التحقق من القواعد المحلية."
  },
  AU: {
    title: "أستراليا",
    steps: [
      "ابدأ بسجل ASIC عبر Moneysmart للبحث عن الحسابات والأسهم والتأمين والأموال المحددة غير المطالب بها.",
      "إذا كانت النتيجة لحساب بنكي، تواصل مع البنك الأصلي. نتائج Company money لها مسار مطالبة لدى ASIC.",
      "لأرصدة التقاعد Super، استخدم خدمات ATO عبر myGov مباشرة؛ لا تدخل بيانات myGov في ClaimFinder."
    ],
    warning: "البحث والمطالبة الرسمية مجانيان. قد تفرض خدمات المطالبات التجارية رسوماً، كما أن شروط سجل ASIC تقصر استخدام بياناته على البحث والمطالبة."
  },
  CA: {
    title: "كندا",
    steps: [
      "ابدأ بمكتب الممتلكات غير المطالب بها في بنك كندا للبحث عن أرصدة البنوك الخاضعة للتنظيم الفيدرالي.",
      "هذا ليس سجلاً وطنياً شاملاً: السندات والشيكات وبعض فئات الأصول لها خدمات منفصلة، والأرصدة الأقل من دولارين لا تظهر في بحث الأرصدة البنكية.",
      "افحص أيضاً الجهة أو السجل المحلي في المقاطعة التي عشت أو تعاملت فيها؛ لا تفترض أن بحث بنك كندا يغطي كل المقاطعات والأصول."
    ],
    warning: "أدخل الاسم والمدينة وأي تفاصيل مطلوبة داخل موقع بنك كندا الرسمي فقط، ولا ترسلها إلى ClaimFinder."
  },
  GB: {
    title: "المملكة المتحدة",
    steps: [
      "استخدم My Lost Account لإنشاء ملف وإرسال طلب تتبع للحسابات البنكية وجمعيات البناء ومنتجات NS&I.",
      "يُرسل الطلب إلى مزودي الحسابات الذين تختارهم، وتصل نتيجة البحث عادةً عبر البريد الإلكتروني أو خطاب.",
      "الخدمة مجانية، لكنها لا تمثل سجلاً شاملاً لكل الأصول؛ قد تحتاج إلى خدمات منفصلة للمعاشات أو الاستثمارات."
    ],
    warning: "لا تدفع لجهة تدّعي امتلاك قاعدة سرية أو ضمان العثور على أموال. أكمل الطلب والتحقق من الهوية مباشرة مع الخدمة أو مزود الحساب الرسمي."
  }
};

const ASSET_ALIASES = {
  bank_accounts: [
    "lost_bank_accounts",
    "federally_regulated_bank_balances",
    "personal_bank_accounts",
    "building_society_accounts",
    "state_unclaimed_property_programs",
    "participating_state_unclaimed_property",
    "failed_bank_deposits",
    "provincial_unclaimed_property",
    "inactive_financial_assets"
  ],
  investments: [
    "shares_and_investments",
    "eligible_bank_instruments",
    "state_unclaimed_property_programs",
    "participating_state_unclaimed_property",
    "provincial_unclaimed_property",
    "inactive_financial_assets"
  ],
  insurance: [
    "life_insurance",
    "state_unclaimed_property_programs",
    "participating_state_unclaimed_property"
  ],
  retirement: ["lost_and_unclaimed_superannuation", "unclaimed_employer_pensions", "lost_workplace_and_personal_pensions"],
  employment_income: ["unpaid_wages", "unpaid_salary"],
  government_payments: [
    "selected_federal_payments_and_securities",
    "separate_government_bonds_and_cheques_services",
    "unclaimed_successions"
  ],
  employment_income: ["unpaid_wages", "unpaid_salary", "employee_benefits"],
  government_payments: ["selected_federal_payments_and_securities", "separate_government_bonds_and_cheques_services", "unclaimed_successions", "government_tax_refunds", "public_sector_unclaimed_monies", "government_fees_and_bonds", "unclaimed_bank_deposits", "solicitor_trust_money", "life_insurance_proceeds"],
  estate: ["unclaimed_estates", "deceased_person_estates"],
  other: []
};

async function matchSources(countryCode, assetType) {
  const { catalog, source } = await readCatalog();
  const country = catalog.countries.find((item) => item.code === countryCode);
  if (!country) return { error: "unsupported_country" };
  if (!Object.hasOwn(ASSET_ALIASES, assetType)) return { error: "unsupported_asset_type" };

  const aliases = ASSET_ALIASES[assetType];
  const matches = country.sources.filter((item) =>
    assetType === "other" || (item.coverage || []).some((tag) => aliases.includes(tag))
  );
  return {
    ok: true,
    country: country.code,
    assetType,
    guidance: COUNTRY_GUIDANCE[countryCode],
    matches: matches.map(({ id, name, authority, url, role, notes, coverage, linkStatus, linkCheckedAt, contentVerificationStatus, contentVerifiedAt, evidenceUrl, verificationNote }) => ({
      id, name, authority, url, role, notes, coverage, linkStatus, linkCheckedAt,
      contentVerificationStatus, contentVerifiedAt, evidenceUrl, verificationNote
    })),
    limitations: "المطابقة إرشادية بحسب نطاق المصدر المعلن، ولا تثبت وجود أموال أو ملكيتها. قد توجد برامج أخرى غير مدرجة.",
    source
  };
}

export default async function handler(req, res) {
  const url = new URL(req.url || "/", "https://claimfinder.invalid");
  const routed = url.searchParams.get("__claimfinder_route");
  const route = (routed || url.pathname.replace(/^\/api\/?/, "")).replace(/^\/+|\/+$/g, "");

  if (req.method === "GET" && (route === "" || route === "health")) {
    return send(res, 200, {
      ok: true,
      service: "claimfinder",
      status: "research-foundation",
      countries: ["US", "AU", "CA", "GB", "NZ", "SG", "FR", "ZA"]
    });
  }

  if (req.method === "POST" && route === "claimfinder/match") {
    const body = req.body && typeof req.body === "object" && !Array.isArray(req.body) ? req.body : {};
    const keys = Object.keys(body);
    if (keys.some((key) => !["country", "assetType"].includes(key))) {
      return send(res, 400, { ok: false, error: "Only country and assetType are accepted. Do not send names or identity data." });
    }
    if (typeof body.country !== "string" || typeof body.assetType !== "string") {
      return send(res, 400, { ok: false, error: "Choose a country and an asset category." });
    }
    try {
      const result = await matchSources(body.country, body.assetType);
      if (result.error) return send(res, 400, { ok: false, error: result.error });
      return send(res, 200, result);
    } catch {
      return send(res, 503, { ok: false, error: "Matching is temporarily unavailable." });
    }
  }

  if (req.method === "GET" && route === "claimfinder/sources") {
    try {
      const { catalog, source } = await readCatalog();
      res.setHeader?.("Cache-Control", "public, max-age=3600, stale-while-revalidate=86400");
      return send(res, 200, { ok: true, catalog, source });
    } catch {
      return send(res, 503, { ok: false, error: "Official source directory is temporarily unavailable." });
    }
  }

  return send(res, 404, { ok: false, error: "Route not found." });
}

import fs from "node:fs";
import { neon } from "@neondatabase/serverless";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const catalog = JSON.parse(fs.readFileSync(path.join(root, "data/claimfinder/sources.json"), "utf8"));
const timeoutMs = Number(process.env.SOURCE_AUDIT_TIMEOUT_MS || 10000);
const strict = process.argv.includes("--strict");
const allowedHosts = new Set([
  "unclaimed.org", "missingmoney.com", "fiscal.treasury.gov", "www.dol.gov", "webapps.dol.gov",
  "www.pbgc.gov", "closedbanks.fdic.gov", "moneysmart.gov.au",
  "www.ato.gov.au", "www.unclaimedproperties.bankofcanada.ca",
  "www.alberta.ca", "www.revenuquebec.ca", "www.mylostaccount.org.uk", "www.gov.uk",
  "www.ird.govt.nz", "www.unclaimedmonies.gov.sg", "ciclade.caissedesdepots.fr", "www.gpaa.gov.za"
]);

function validateUrl(raw) {
  try {
    const url = new URL(raw);
    if (url.protocol !== "https:") return "non_https";
    if (!allowedHosts.has(url.hostname)) return "host_not_allowlisted";
    if (url.username || url.password) return "embedded_credentials";
    if (url.hostname === "localhost" || url.hostname.endsWith(".local")) return "non_public_host";
    if (url.port && url.port !== "443") return "unexpected_port";
    return null;
  } catch {
    return "invalid_url";
  }
}

async function check(source) {
  const invalid = validateUrl(source.url);
  if (invalid) return { id: source.id, url: source.url, status: "invalid", reason: invalid };
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    let response = await fetch(source.url, {
      method: "HEAD",
      redirect: "manual",
      signal: controller.signal,
      headers: { "user-agent": "ClaimFinder-Source-Audit/1.0" }
    });
    if (response.status === 405 || response.status === 501) {
      response = await fetch(source.url, {
        method: "GET",
        redirect: "manual",
        signal: controller.signal,
        headers: { "user-agent": "ClaimFinder-Source-Audit/1.0", range: "bytes=0-0" }
      });
      await response.body?.cancel();
    }
    const finalUrl = new URL(response.url || source.url);
    const safeRedirect = finalUrl.protocol === "https:" && !finalUrl.username && !finalUrl.password;
    const isRedirect = response.status >= 300 && response.status < 400;
    const ok = response.status >= 200 && response.status < 300 && safeRedirect;
    return {
      id: source.id,
      url: source.url,
      status: ok ? "reachable_needs_content_review" : "needs_review",
      httpStatus: response.status,
      finalHost: finalUrl.host,
      reason: !safeRedirect ? "unsafe_redirect" : (isRedirect ? "redirect_requires_human_review_no_redirect_followed" : (ok ? "http_reachable_only_content_and_authority_not_verified" : "http_status_requires_review"))
    };
  } catch (error) {
    return {
      id: source.id,
      url: source.url,
      status: "needs_review",
      reason: error?.name === "AbortError" ? "timeout" : "network_error"
    };
  } finally {
    clearTimeout(timer);
  }
}


function toLinkStatus(result) {
  if (result.status === "invalid") return "invalid";
  if (result.reason === "timeout") return "timeout";
  if (result.reason === "network_error") return "network_error";
  if (result.reason === "unsafe_redirect") return "redirect";
  if (result.httpStatus >= 300 && result.httpStatus < 400) return "redirect";
  if (result.httpStatus === 403) return "forbidden";
  if (result.httpStatus >= 400) return "http_error";
  if (result.status === "reachable_needs_content_review") return "reachable";
  return "http_error";
}

async function persistLinkAudit(results, checkedAt) {
  const databaseUrl = process.env.DATABASE_URL;
  if (!databaseUrl) return false;
  const sql = neon(databaseUrl);
  for (const result of results) {
    const linkStatus = toLinkStatus(result);
    const note = [result.reason, result.finalHost ? `final_host=${result.finalHost}` : null]
      .filter(Boolean).join("; ");
    await sql.query(
      `UPDATE claimfinder.official_sources
       SET link_status=$2, link_checked_at=$3
       WHERE source_id=$1`,
      [result.id, linkStatus, checkedAt]
    );
    await sql.query(
      `INSERT INTO claimfinder.source_audit_events
       (source_id,audit_kind,link_status,http_status,evidence_url,note,checked_at)
       VALUES ($1,'link',$2,$3,$4,$5,$6)`,
      [result.id, linkStatus, Number.isInteger(result.httpStatus) ? result.httpStatus : null,
       result.url, note, checkedAt]
    );
  }
  return true;
}

const sources = catalog.countries.flatMap(country =>
  country.sources.map(source => ({ ...source, countryCode: country.code }))
);
const results = await Promise.all(sources.map(check));
const report = {
  generatedAt: new Date().toISOString(),
  total: results.length,
  reachableNeedsContentReview: results.filter(x => x.status === "reachable_needs_content_review").length,
  needsReview: results.filter(x => x.status === "needs_review").length,
  invalid: results.filter(x => x.status === "invalid").length,
  results
};
report.persistedToDatabase = await persistLinkAudit(results, report.generatedAt);
console.log(JSON.stringify(report, null, 2));
if (report.invalid > 0 || (strict && report.needsReview > 0)) process.exitCode = 1;

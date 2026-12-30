import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import handler from "../api/index.js";

function response() {
  return { statusCode:200, headers:{}, body:"", setHeader(k,v){this.headers[k]=v;}, end(v){this.body=v;} };
}
async function call(method,url,body) {
  const res=response();
  await handler({method,url,body},res);
  return {status:res.statusCode,headers:res.headers,body:JSON.parse(res.body)};
}

test("homepage is the ClaimFinder product and contains no Smart Tutor branding",()=>{
 const html=fs.readFileSync(new URL("../public/index.html",import.meta.url),"utf8");
 assert.match(html,/ClaimFinder/);
 assert.doesNotMatch(html,/المدرّس الذكي|Smart Tutor/i);
});

test("health identifies ClaimFinder only",async()=>{
 const r=await call("GET","https://local.test/api/health");
 assert.equal(r.status,200);
 assert.equal(r.body.service,"claimfinder");
 assert.deepEqual(r.body.countries,["US","AU","CA","GB","NZ","SG","FR","ZA"]);
});
test("source directory contains the four target countries and official HTTPS links",async()=>{
 const r=await call("GET","https://local.test/api/claimfinder/sources");
 assert.equal(r.status,200);
 assert.deepEqual(r.body.catalog.countries.map(x=>x.code),["US","AU","CA","GB","NZ","SG","FR","ZA"]);
 assert.ok(["database","bundled"].includes(r.body.source));
 for(const country of r.body.catalog.countries) for(const source of country.sources) {
  assert.match(source.url,/^https:\/\//);
  assert.notEqual(source.automation,"approved");
  assert.equal(source.contentVerificationStatus,"verified");
  assert.equal(new URL(source.evidenceUrl).protocol,"https:");
  assert.ok(source.authority);
  assert.ok(source.verificationNote);
 }
});
test("legacy Smart Tutor endpoints are no longer exposed",async()=>{
 for(const route of ["subjects","students","curriculum/map","pipeline/status","teaching/session"]) {
  const r=await call("GET","https://local.test/api/"+route);
  assert.equal(r.status,404,route+" should be retired");
 }
});

test("matching returns relevant official sources without personal data",async()=>{
 const r=await call("POST","https://local.test/api/claimfinder/match",{country:"US",assetType:"bank_accounts"});
 assert.equal(r.status,200);
 assert.equal(r.body.ok,true);
 assert.ok(r.body.matches.length>0);
 assert.ok(r.body.matches.every(x=>x.url.startsWith("https://")));
});
test("matching rejects personal-data fields",async()=>{
 const r=await call("POST","https://local.test/api/claimfinder/match",{country:"US",assetType:"bank_accounts",name:"test"});
 assert.equal(r.status,400);
});
test("matching rejects unsupported countries and asset types",async()=>{
 const a=await call("POST","https://local.test/api/claimfinder/match",{country:"EG",assetType:"bank_accounts"});
 const b=await call("POST","https://local.test/api/claimfinder/match",{country:"US",assetType:"unknown"});
 assert.equal(a.status,400);assert.equal(b.status,400);
});

test("matcher provides country-specific guidance for all supported countries",async()=>{
 for(const country of ["US","AU","CA","GB"]){
  const r=await call("POST","https://local.test/api/claimfinder/match",{country,assetType:"other"});
  assert.equal(r.status,200,country);
  assert.equal(r.body.guidance.title.length>0,true,country);
  assert.ok(r.body.guidance.steps.length>=2,country);
  assert.ok(r.body.guidance.warning.length>0,country);
 }
});

test("asset matching covers documented official sources across all supported countries",async()=>{
 const cases = [["US","bank_accounts","us-fdic-unclaimed-deposits"],["US","retirement","us-pbgc-missing-benefits"],["US","employment_income","us-dol-workers-owed-wages"],["AU","bank_accounts","au-moneysmart-asic"],["AU","investments","au-moneysmart-asic"],["AU","insurance","au-moneysmart-asic"],["AU","retirement","au-ato-super"],["CA","bank_accounts","ca-bank-of-canada"],["CA","bank_accounts","ca-alberta-unclaimed-property"],["CA","bank_accounts","ca-quebec-unclaimed-property"],["CA","government_payments","ca-bank-of-canada"],["GB","bank_accounts","gb-my-lost-account"],["GB","retirement","gb-pension-tracing-service"],["GB","estate","gb-bona-vacantia-estates"],["NZ","bank_accounts","nz-ird-unclaimed-money"],["NZ","employment_income","nz-ird-unclaimed-money"],["SG","government_payments","sg-government-unclaimed-monies"],["FR","bank_accounts","fr-ciclade-unclaimed-assets"],["FR","insurance","fr-ciclade-unclaimed-assets"],["ZA","retirement","za-gpaa-gepf-unclaimed-benefits"]];
 for (const [country, assetType, expectedId] of cases) {
  const r = await call("POST","https://local.test/api/claimfinder/match",{country,assetType});
  assert.equal(r.status,200, country+"/"+assetType);
  assert.ok(r.body.matches.some(item=>item.id===expectedId), country+"/"+assetType+" should include "+expectedId);
 }
});

test("matching rejects array payloads and does not accept arbitrary query fields",async()=>{
 const a=await call("POST","https://local.test/api/claimfinder/match",["US","bank_accounts"]);
 const b=await call("POST","https://local.test/api/claimfinder/match",{country:"US",assetType:"bank_accounts",query:"John Smith"});
 assert.equal(a.status,400);
 assert.equal(b.status,400);
});

test("expanded catalog includes documented provincial and pension paths",async()=>{
 const r=await call("GET","https://local.test/api/claimfinder/sources");
 const countries=r.body.catalog.countries;
 const ca=countries.find(x=>x.code==="CA");
 const gb=countries.find(x=>x.code==="GB");
 assert.ok(ca.sources.some(x=>x.id==="ca-alberta-unclaimed-property"));
 assert.ok(ca.sources.some(x=>x.id==="ca-quebec-unclaimed-property"));
 assert.ok(gb.sources.some(x=>x.id==="gb-pension-tracing-service"));
});

test("source audit schema keeps link reachability separate from content verification", () => {
  const schema = fs.readFileSync(new URL("../db/claimfinder/schema.sql", import.meta.url), "utf8");
  const migration = fs.readFileSync(new URL("../scripts/migrate-claimfinder-db.mjs", import.meta.url), "utf8");
  assert.match(schema, /link_status TEXT NOT NULL DEFAULT 'not_checked'/);
  assert.match(schema, /content_verification_status TEXT NOT NULL DEFAULT 'not_reviewed'/);
  assert.match(schema, /source_audit_events/);
  assert.match(schema, /audit_kind = 'link'.*content_verification_status IS NULL/s);
  assert.match(schema, /audit_kind = 'content'.*link_status IS NULL/s);
  assert.match(migration, /content_verification_status = 'verified'/);
  assert.doesNotMatch(migration, /content_verification_status\s*=\s*'verified'\s*,/);
  assert.ok(!migration.includes("content_verification_status=EXCLUDED"));
});

test("link audit persists only reachability events and never verifies content", () => {
  const audit = fs.readFileSync(new URL("../scripts/audit-claimfinder-sources.mjs", import.meta.url), "utf8");
  assert.ok(audit.includes("UPDATE claimfinder.official_sources"));
  assert.ok(audit.includes("INSERT INTO claimfinder.source_audit_events"));
  assert.ok(audit.includes("SET link_status=$2, link_checked_at=$3"));
  assert.ok(!audit.includes("content_verification_status"));
});


test("manual source review has one HTTPS evidence record per catalog source", () => {
  const catalog = JSON.parse(fs.readFileSync(new URL("../data/claimfinder/sources.json", import.meta.url), "utf8"));
  const review = JSON.parse(fs.readFileSync(new URL("../data/claimfinder/source-verification.json", import.meta.url), "utf8"));
  const ids = catalog.countries.flatMap(country => country.sources.map(source => source.id));
  assert.equal(ids.length, 19);
  assert.equal(review.entries.length, ids.length);
  assert.deepEqual([...review.entries.map(entry => entry.sourceId)].sort(), [...ids].sort());
  assert.equal(new Set(review.entries.map(entry => entry.sourceId)).size, ids.length);
  for (const entry of review.entries) {
    assert.equal(entry.status, "verified");
    assert.equal(new URL(entry.evidenceUrl).protocol, "https:");
    assert.ok(entry.note.length > 20);
  }
  assert.ok(catalog.countries.flatMap(country => country.sources).every(source => source.automation !== "approved"));
});

test("content review persistence appends content events and does not depend on link status", () => {
  const script = fs.readFileSync(new URL("../scripts/record-claimfinder-content-review.mjs", import.meta.url), "utf8");
  assert.ok(script.includes("content_verification_status"));
  assert.ok(script.includes("INSERT INTO claimfinder.source_audit_events"));
  assert.ok(script.includes("audit_kind='content'"));
  assert.ok(!script.includes("SET link_status"));
});

test("new country coverage preserves source-specific privacy and reuse restrictions", async () => {
 const r=await call("GET","https://local.test/api/claimfinder/sources");
 const sources=r.body.catalog.countries.flatMap(c=>c.sources);
 const sg=sources.find(x=>x.id==="sg-government-unclaimed-monies");
 const fr=sources.find(x=>x.id==="fr-ciclade-unclaimed-assets");
 const za=sources.find(x=>x.id==="za-gpaa-gepf-unclaimed-benefits");
 assert.equal(sg.automation,"prohibited_without_written_permission");
 assert.match(sg.notes,/must not copy, scrape, index, or reuse/i);
 assert.match(fr.notes,/entered only on Ciclade/i);
 assert.match(za.notes,/never to ClaimFinder/i);
 assert.equal(sources.length,19);
});

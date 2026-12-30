import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import handler from "../api/index.js";

function response() {
  return { statusCode:200, headers:{}, body:"", setHeader(k,v){this.headers[k]=v;}, end(v){this.body=v;} };
}
async function call(method,url) {
  const res=response();
  await handler({method,url},res);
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
 assert.deepEqual(r.body.countries,["US","AU","CA","GB"]);
});
test("source directory contains the four target countries and official HTTPS links",async()=>{
 const r=await call("GET","https://local.test/api/claimfinder/sources");
 assert.equal(r.status,200);
 assert.deepEqual(r.body.catalog.countries.map(x=>x.code),["US","AU","CA","GB"]);
 assert.ok(["database","bundled"].includes(r.body.source));
 for(const country of r.body.catalog.countries) for(const source of country.sources) {
  assert.match(source.url,/^https:\/\//);
  assert.notEqual(source.automation,"approved");
 }
});
test("legacy Smart Tutor endpoints are no longer exposed",async()=>{
 for(const route of ["subjects","students","curriculum/map","pipeline/status","teaching/session"]) {
  const r=await call("GET","https://local.test/api/"+route);
  assert.equal(r.status,404,route+" should be retired");
 }
});

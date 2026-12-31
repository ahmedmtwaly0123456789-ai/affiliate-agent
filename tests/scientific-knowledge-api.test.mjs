import test from "node:test";
import assert from "node:assert/strict";
import handler from "../lib/api-handler.js";

function invoke(url) {
  const res = {
    headers:{},
    setHeader(name,value){this.headers[name]=value;},
    end(body){this.body=body;}
  };
  return handler({method:"GET",url},res).then(()=>({status:res.statusCode,body:JSON.parse(res.body)}));
}

test("knowledge endpoint reports corpus size without database credentials", async () => {
  const response = await invoke("/api/satellite/knowledge");
  assert.equal(response.status,200);
  assert.equal(response.body.ok,true);
  assert.ok(response.body.knowledge_base.total_records >= 29);
});

test("knowledge search endpoint returns cited Farafra evidence", async () => {
  const response = await invoke("/api/satellite/knowledge/search?q=Farafra+Egypt+PALSAR&limit=8");
  assert.equal(response.status,200);
  assert.equal(response.body.ok,true);
  assert.ok(response.body.results.some(item=>item.id==="mansour-2024-farafra"));
  assert.ok(response.body.knowledge_context.includes("10.1007/s11220-024-00472-7"));
});

test("knowledge search validates missing query and invalid limits", async () => {
  const missing = await invoke("/api/satellite/knowledge/search");
  assert.equal(missing.status,400);
  const invalid = await invoke("/api/satellite/knowledge/search?q=radar&limit=99");
  assert.equal(invalid.status,400);
});

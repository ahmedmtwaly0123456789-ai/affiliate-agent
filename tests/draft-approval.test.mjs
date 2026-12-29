import test from "node:test";
import assert from "node:assert/strict";
import { draftApprovalProblems, approveDraft, rejectDraft } from "../lib/draft-approval.js";

const q = (n) => ({ prompt: `سؤال رقم ${n} طويل بما يكفي`, options: ["أ", "ب", "ج"], answer: "أ", difficulty: 1 });
const good = { id: "s1", name: "x", units: [{ id: "u1", title: "وحدة", lessons: [{ id: "l1", title: "درس", content: "محتوى", questions: [q(1), q(2), q(3)] }] }] };

test("draftApprovalProblems accepts a complete draft and reports every shortfall", () => {
  assert.deepEqual(draftApprovalProblems(good), []);
  const bad = { units: [{ title: "ب", lessons: [{ title: "د", content: "", questions: [q(1)] }] }, { title: "فارغة", lessons: [] }] };
  const p = draftApprovalProblems(bad).join("|");
  assert.match(p, /سؤالاً صالحاً/); assert.match(p, /بلا محتوى/); assert.match(p, /بلا دروس/);
  assert.ok(draftApprovalProblems({ units: [] }).length);
});

test("approveDraft publishes with human-approval provenance, then removes the draft", async () => {
  const calls = [];
  const out = await approveDraft("s1", { note: "راجعته" }, {
    getDraft: async () => ({ curriculum: good, blockers: "التغطية" }),
    storeCurriculum: async (c) => { calls.push(["store", c.provenance.humanApproval]); return { subjectId: c.id }; },
    deleteDraft: async (id) => calls.push(["delete", id])
  });
  assert.equal(out.ok, true);
  assert.equal(calls[0][1].note, "راجعته"); assert.equal(calls[0][1].blockedBecause, "التغطية");
  assert.deepEqual(calls[1], ["delete", "s1"]);
});

test("approveDraft refuses drafts below the student minimum and leaves them in place", async () => {
  let deleted = false, stored = false;
  const weak = { units: [{ title: "و", lessons: [{ title: "د", content: "م", questions: [] }] }] };
  const out = await approveDraft("s1", {}, { getDraft: async () => ({ curriculum: weak }), storeCurriculum: async () => { stored = true; }, deleteDraft: async () => { deleted = true; } });
  assert.equal(out.ok, false); assert.equal(out.status, 422);
  assert.equal(stored, false); assert.equal(deleted, false);
  assert.equal((await approveDraft("x", {}, { getDraft: async () => null })).status, 404);
  await rejectDraft("s1", { deleteDraft: async () => { deleted = true; } });
  assert.equal(deleted, true);
});

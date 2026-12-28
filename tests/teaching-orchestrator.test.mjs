import test from "node:test";
import assert from "node:assert/strict";
import { TEACHING_AGENT_ROLES } from "../lib/teaching-orchestrator.js";

test("teaching agent registry has unique focused operations", () => {
  const ids = TEACHING_AGENT_ROLES.map(agent => agent.id);
  assert.equal(new Set(ids).size, ids.length);
  for (const agent of TEACHING_AGENT_ROLES) {
    assert.ok(agent.operation);
    assert.ok(agent.responsibility);
    assert.equal(agent.implemented, true);
  }
  assert.ok(ids.includes("teaching_orchestrator"));
  assert.ok(ids.includes("student_profiler"));
  assert.ok(ids.includes("mistake_analyzer"));
});

import test from "node:test";
import assert from "node:assert/strict";
import { queryRows } from "../lib/database.js";

test("queryRows accepts Neon HTTP arrays", () => {
  const rows = [{ id: "student-1" }];
  assert.equal(queryRows(rows), rows);
});

test("queryRows accepts node-postgres fullResults objects", () => {
  const rows = [{ id: "student-2" }];
  assert.equal(queryRows({ rows }), rows);
});

test("queryRows safely handles empty or unexpected results", () => {
  assert.deepEqual(queryRows(null), []);
  assert.deepEqual(queryRows({ rows: null }), []);
  assert.deepEqual(queryRows({}), []);
});

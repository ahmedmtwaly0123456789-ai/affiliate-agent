import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { parseCsv, buildCurriculaFromRows } from "../lib/curriculum-import.js";

test("parseCsv handles BOM, quotes, commas and newlines inside quotes", () => {
  const rows = parseCsv('\uFEFFa,b\r\n"x, y","l1\nl2"\n"he said ""hi""",z\n');
  assert.deepEqual(rows, [{ a: "x, y", b: "l1\nl2" }, { a: 'he said "hi"', b: "z" }]);
});

test("the shipped template imports cleanly into the live curriculum shape", () => {
  const { curricula, errors, warnings } = buildCurriculaFromRows(parseCsv(fs.readFileSync(new URL("../docs/curriculum-template.csv", import.meta.url), "utf8")));
  assert.deepEqual(errors, []);
  const c = curricula[0];
  assert.equal(c.id, "math-g5-general");
  assert.equal(c.units.length, 1);
  assert.equal(c.units[0].lessons.length, 1);
  assert.equal(c.units[0].lessons[0].questions.length, 3);
  assert.equal(c.units[0].lessons[0].questions[0].id, "l1-q1");
  assert.deepEqual(c.units[0].lessons[0].skills, ["القيمة المكانية", "الكسور العشرية"]);
  assert.equal(c.provenance.humanAuthored, true);
  assert.deepEqual(warnings, []);
});

test("invalid questions are reported with their CSV line and nothing is silently dropped", () => {
  const csv = "subject_id,subject,grade,unit,lesson,q_prompt,q_options,q_answer,q_difficulty\n" +
    "s1,مادة,صف,و1,د1,سؤال طويل بما يكفي هنا,أ|ب,ج,1\n" +
    ",مادة,صف,و1,د1,x,,,\n";
  const { errors } = buildCurriculaFromRows(parseCsv(csv));
  assert.equal(errors.length, 2);
  assert.match(errors[0], /سطر 2/); assert.match(errors[1], /سطر 3: subject_id فارغ/);
});

test("lesson skeleton rows (no question) import with a warning, not an error", () => {
  const csv = "subject_id,subject,grade,unit,lesson\ns1,مادة,صف,و1,درس بلا أسئلة\n";
  const { curricula, errors, warnings } = buildCurriculaFromRows(parseCsv(csv));
  assert.deepEqual(errors, []);
  assert.equal(curricula[0].units[0].lessons[0].questions.length, 0);
  assert.ok(warnings.some((w) => /سؤالاً صالحاً/.test(w)));
});

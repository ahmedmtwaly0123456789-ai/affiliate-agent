import test from "node:test";
import assert from "node:assert/strict";
import { parseLessonIndex, skeletonRows } from "../lib/elfahras-skeleton.js";

test("parseLessonIndex reads terms and lesson links in order, skipping 'view' links and duplicates", () => {
  const html = `<script>x</script><h2>الفصل الدراسي الأول</h2>
   <ul><li><a href="/eg/5pr/math/lessons/a">1. الكسور العشرية والتقريب</a> <a href="/eg/5pr/math/lessons/a">عرض المحتوى والحل الكامل</a></li>
   <li><a href="/eg/5pr/math/lessons/b">2. جمع الأعداد العشرية</a></li></ul>
   <h2>الفصل الدراسي الثاني</h2><li><a href="/eg/5pr/math/lessons/c">1- القسمة على عدد من رقمين</a></li><a href="/other">خارجي</a>`;
  const l = parseLessonIndex(html);
  assert.deepEqual(l.map((x) => [x.term, x.title]), [
    ["الفصل الدراسي الأول", "الكسور العشرية والتقريب"], ["الفصل الدراسي الأول", "جمع الأعداد العشرية"], ["الفصل الدراسي الثاني", "القسمة على عدد من رقمين"]]);
  const rows = skeletonRows(l, { subjectId: "s", subject: "م", grade: "ص" });
  assert.equal(rows.length, 3); assert.equal(rows[0].unit, "الفصل الدراسي الأول");
});

import test from "node:test";
import assert from "node:assert/strict";
import { validateMaintenanceChanges } from "../lib/curriculum-maintenance.js";

const lesson = {
  id: "l1",
  title: "Old lesson",
  summary: "Old summary",
  content: "A".repeat(100),
  skills: ["skill"],
  unitId: "u1",
  unitTitle: "Unit"
};
const pages = [
  { url: "https://ministry.example/page", title: "Official source", text: "This exact source quotation is long enough to verify one proposed curriculum update with confidence." },
  { url: "https://university.example/page", title: "Independent source", text: "This second exact quotation independently confirms the same fact for the proposed curriculum update." }
];
const updatedLesson = {
  title: "Updated lesson",
  summary: "Updated summary",
  content: "B".repeat(100),
  skills: ["skill", "new-skill"]
};

test("maintenance accepts only existing lessons with two independent exact quotations", () => {
  const result = validateMaintenanceChanges([{
    lessonId: "l1",
    rationale: "A documented correction",
    updatedLesson,
    evidence: [
      { url: pages[0].url, quote: "This exact source quotation is long enough to verify one proposed curriculum update with confidence." },
      { url: pages[1].url, quote: "This second exact quotation independently confirms the same fact for the proposed curriculum update." }
    ]
  }], [lesson], pages);
  assert.equal(result.accepted.length, 1);
  assert.equal(result.rejected.length, 0);
  assert.equal(result.accepted[0].updatedLesson.title, "Updated lesson");
  assert.equal("unitId" in result.accepted[0].updatedLesson, false);
});

test("maintenance rejects invented quotes, duplicate domains and unknown lessons", () => {
  const result = validateMaintenanceChanges([
    {
      lessonId: "l1",
      updatedLesson,
      evidence: [
        { url: pages[0].url, quote: "This exact source quotation is long enough to verify one proposed curriculum update with confidence." },
        { url: pages[0].url, quote: "This exact source quotation is long enough to verify one proposed curriculum update with confidence." }
      ]
    },
    {
      lessonId: "l1",
      updatedLesson,
      evidence: [
        { url: pages[0].url, quote: "This exact source quotation is long enough to verify one proposed curriculum update with confidence." },
        { url: pages[1].url, quote: "A fabricated quotation that does not exist in the source page text at all." }
      ]
    },
    { lessonId: "missing", updatedLesson, evidence: [] }
  ], [lesson], pages);
  assert.equal(result.accepted.length, 0);
  assert.equal(result.rejected.length, 3);
});

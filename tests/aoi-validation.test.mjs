import test from "node:test";
import assert from "node:assert/strict";
import { validateSmallAoiDimensions } from "../lib/aoi-validation.js";

test("accepts the requested 1–100 m² square target range", () => {
  assert.equal(validateSmallAoiDimensions(1, 0), true);
  assert.equal(validateSmallAoiDimensions(10, 1000), true);
  assert.equal(validateSmallAoiDimensions(5.5, 100), true);
});

test("rejects target dimensions outside the 1–10 m side limit", () => {
  assert.equal(validateSmallAoiDimensions(0.99, 100), false);
  assert.equal(validateSmallAoiDimensions(10.01, 100), false);
  assert.equal(validateSmallAoiDimensions(500, 100), false);
});

test("rejects negative, oversized, or non-finite context buffers", () => {
  assert.equal(validateSmallAoiDimensions(10, -0.1), false);
  assert.equal(validateSmallAoiDimensions(10, 1000.01), false);
  assert.equal(validateSmallAoiDimensions(10, Number.NaN), false);
  assert.equal(validateSmallAoiDimensions(Number.POSITIVE_INFINITY, 100), false);
});

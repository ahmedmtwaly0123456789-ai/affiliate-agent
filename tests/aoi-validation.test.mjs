import test from "node:test";
import assert from "node:assert/strict";
import { isValidRawDimension, validateSmallAoiDimensions } from "../lib/aoi-validation.js";

test("rejects missing and non-numeric raw dimensions while preserving explicit zero", () => {
  for (const value of [null, undefined, "", "   ", true, false, [], {}, Number.NaN, Number.POSITIVE_INFINITY]) {
    assert.equal(isValidRawDimension(value), false);
  }
  assert.equal(isValidRawDimension(0), true);
  assert.equal(isValidRawDimension("0"), true);
  assert.equal(isValidRawDimension("10"), true);
});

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

test("rejects invalid raw values before coercion in AOI dimension validation", () => {
  assert.equal(validateSmallAoiDimensions(10, null), false);
  assert.equal(validateSmallAoiDimensions(true, 100), false);
  assert.equal(validateSmallAoiDimensions(10, ""), false);
  assert.equal(validateSmallAoiDimensions([], 100), false);
});

test("rejects negative, oversized, or non-finite context buffers", () => {
  assert.equal(validateSmallAoiDimensions(10, -0.1), false);
  assert.equal(validateSmallAoiDimensions(10, 1000.01), false);
  assert.equal(validateSmallAoiDimensions(10, Number.NaN), false);
  assert.equal(validateSmallAoiDimensions(Number.POSITIVE_INFINITY, 100), false);
});

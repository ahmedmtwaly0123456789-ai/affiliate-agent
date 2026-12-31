import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";

const schema = fs.readFileSync(new URL("../db/satellite/schema.sql", import.meta.url), "utf8");

test("depth calibration requires independent verified measurements", () => {
  assert.match(schema, /depth_verified BOOLEAN NOT NULL DEFAULT FALSE/);
  assert.match(schema, /depth_measurement_method TEXT/);
  assert.match(schema, /depth_source TEXT/);
  assert.match(schema, /depth_validation_status TEXT NOT NULL DEFAULT 'not_estimable'/);
});

test("depth evaluation stores independent test metrics", () => {
  assert.match(schema, /depth_mae_m NUMERIC/);
  assert.match(schema, /depth_rmse_m NUMERIC/);
  assert.match(schema, /depth_bias_m NUMERIC/);
  assert.match(schema, /depth_test_count INTEGER NOT NULL DEFAULT 0/);
});

import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { prepareLearningSample, storeLearningSamples } from "../scripts/store-learning-samples.mjs";

function fixture() {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "learning-sample-"));
  const asset = Buffer.from("npz-fixture-bytes");
  fs.writeFileSync(path.join(root, "sample.npz"), asset);
  const metadata = {
    sample_id: "abcdef0123456789abcdef01",
    synthetic: false,
    sas_token_persisted: false,
    center_wgs84: { latitude: 1, longitude: 2 },
    scenes: [{ item_id: "scene-1" }],
  };
  fs.writeFileSync(path.join(root, "sample.metadata.json"), JSON.stringify(metadata));
  const row = {
    sample_id: metadata.sample_id,
    split_group: "independent-site-1",
    modality: "sentinel2",
    acquisition_date: "2026-01-01",
    asset_path: "sample.npz",
    metadata_path: "sample.metadata.json",
    source: "ESA:Sentinel-2-L2A",
    synthetic: false,
    label: { type: "none" },
  };
  fs.writeFileSync(path.join(root, "dataset-manifest.jsonl"), JSON.stringify(row) + "\n");
  return { root, row, metadata };
}

test("prepares a real unlabelled sample and hashes its NPZ bytes", () => {
  const { root, row } = fixture();
  try {
    const sample = prepareLearningSample(row, root);
    assert.equal(sample.sampleId, row.sample_id);
    assert.equal(sample.assetBytes.toString(), "npz-fixture-bytes");
    assert.match(sample.assetSha256, /^[a-f0-9]{64}$/);
    assert.equal(sample.metadata.sas_token_persisted, false);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("rejects synthetic or labelled samples", () => {
  const { root, row } = fixture();
  try {
    assert.throws(() => prepareLearningSample({ ...row, synthetic: true }, root), /only_real_sentinel2/);
    assert.throws(() => prepareLearningSample({ ...row, label: { type: "synthetic" } }, root), /must_remain_unlabelled/);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("rejects credential material in metadata", () => {
  const { root, row, metadata } = fixture();
  try {
    fs.writeFileSync(path.join(root, "sample.metadata.json"), JSON.stringify({ ...metadata, sas_token: "private-token" }));
    assert.throws(() => prepareLearningSample(row, root), /contains_credential_material/);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("rejects path traversal", () => {
  const { root, row } = fixture();
  try {
    assert.throws(() => prepareLearningSample({ ...row, asset_path: "../outside.npz" }, root), /escapes_input_directory/);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("stores sample bytes with idempotent immutable-hash checks", async () => {
  const { root, row } = fixture();
  try {
    const calls = [];
    const sql = {
      async query(statement, params) {
        calls.push({ statement, params });
        if (statement.includes("INSERT INTO satellite_research.learning_samples")) return [{ sample_id: row.sample_id }];
        return [];
      },
    };
    const result = await storeLearningSamples({ inputDir: root, databaseUrl: "postgres://test", sqlClient: sql });
    assert.equal(result.status, "persisted");
    assert.equal(result.inserted_count, 1);
    assert.equal(result.credentials_persisted, false);
    assert.equal(calls.length, 1);
    assert.match(calls[0].statement, /decode\(\$8,'base64'\)/);
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

test("does not overwrite an existing sample id with different bytes", async () => {
  const { root } = fixture();
  try {
    const sql = {
      async query(statement) {
        if (statement.includes("INSERT INTO satellite_research.learning_samples")) return [];
        return [{ asset_sha256: "different-hash" }];
      },
    };
    await assert.rejects(
      storeLearningSamples({ inputDir: root, databaseUrl: "postgres://test", sqlClient: sql }),
      /conflicts_with_different_asset_hash/,
    );
  } finally {
    fs.rmSync(root, { recursive: true, force: true });
  }
});

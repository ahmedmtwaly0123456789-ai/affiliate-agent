import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { neon } from "@neondatabase/serverless";

const MAX_SAMPLES = 48;
const MAX_SAMPLE_BYTES = 2 * 1024 * 1024;
const MAX_TOTAL_BYTES = 20 * 1024 * 1024;

function sha256(bytes) {
  return createHash("sha256").update(bytes).digest("hex");
}

function resolveInside(root, relative) {
  if (typeof relative !== "string" || !relative.trim() || path.isAbsolute(relative)) {
    throw new Error("sample_asset_path_must_be_relative");
  }
  const resolvedRoot = fs.realpathSync(root);
  const lexicalPath = path.resolve(resolvedRoot, relative);
  if (lexicalPath !== resolvedRoot && !lexicalPath.startsWith(resolvedRoot + path.sep)) {
    throw new Error("sample_asset_path_escapes_input_directory");
  }
  const resolved = fs.realpathSync(lexicalPath);
  if (resolved !== resolvedRoot && !resolved.startsWith(resolvedRoot + path.sep)) {
    throw new Error("sample_asset_path_escapes_input_directory");
  }
  if (!fs.statSync(resolved).isFile()) throw new Error("sample_asset_file_missing");
  return resolved;
}

function assertNoPersistedCredentials(value) {
  if (!value || typeof value !== "object") return;
  for (const [key, child] of Object.entries(value)) {
    if (/^(token|sas_token|access_token|authorization|client_secret)$/i.test(key)
        && typeof child === "string" && child.trim()) {
      throw new Error("sample_metadata_contains_credential_material");
    }
    assertNoPersistedCredentials(child);
  }
}

export function prepareLearningSample(row, inputDir) {
  if (!row || typeof row !== "object" || Array.isArray(row)) {
    throw new Error("sample_manifest_record_invalid");
  }
  if (typeof row.sample_id !== "string" || !/^[a-f0-9]{16,64}$/i.test(row.sample_id)) {
    throw new Error("sample_id_invalid");
  }
  if (row.synthetic !== false || row.modality !== "sentinel2") {
    throw new Error("only_real_sentinel2_unlabelled_samples_are_accepted");
  }
  if (row.label?.type !== "none") {
    throw new Error("satellite_intake_sample_must_remain_unlabelled");
  }
  if (typeof row.split_group !== "string" || !row.split_group.trim()) {
    throw new Error("sample_split_group_required");
  }
  const assetPath = resolveInside(inputDir, row.asset_path);
  const metadataPath = resolveInside(inputDir, row.metadata_path);
  const assetBytes = fs.readFileSync(assetPath);
  if (!assetBytes.length || assetBytes.length > MAX_SAMPLE_BYTES) {
    throw new Error("sample_asset_size_outside_limit");
  }
  const metadata = JSON.parse(fs.readFileSync(metadataPath, "utf8"));
  if (!metadata || metadata.sample_id !== row.sample_id || metadata.synthetic !== false) {
    throw new Error("sample_metadata_identity_or_synthetic_status_mismatch");
  }
  if (metadata.sas_token_persisted !== false) {
    throw new Error("sample_metadata_does_not_confirm_token_non_persistence");
  }
  assertNoPersistedCredentials(metadata);
  return {
    sampleId: row.sample_id,
    splitGroup: row.split_group,
    modality: row.modality,
    acquisitionDate: row.acquisition_date || null,
    source: row.source || "ESA:Sentinel-2-L2A via Microsoft Planetary Computer",
    label: row.label,
    metadata,
    assetBytes,
    assetSha256: sha256(assetBytes),
    manifestRecord: row,
  };
}

export async function storeLearningSamples({ inputDir, databaseUrl, sqlClient = null }) {
  if (!databaseUrl) throw new Error("DATABASE_URL is required.");
  const root = path.resolve(inputDir);
  const manifestPath = path.join(root, "dataset-manifest.jsonl");
  if (!fs.existsSync(manifestPath)) throw new Error("dataset_manifest_missing");
  const rows = fs.readFileSync(manifestPath, "utf8").split(/\r?\n/).filter(Boolean).map((line) => JSON.parse(line));
  if (!rows.length || rows.length > MAX_SAMPLES) throw new Error("dataset_sample_count_outside_limit");
  const sql = sqlClient || neon(databaseUrl);
  const seen = new Set();
  const prepared = [];
  let totalBytes = 0;
  for (const row of rows) {
    if (seen.has(row.sample_id)) throw new Error("duplicate_sample_id_in_manifest");
    seen.add(row.sample_id);
    const sample = prepareLearningSample(row, root);
    totalBytes += sample.assetBytes.length;
    if (totalBytes > MAX_TOTAL_BYTES) throw new Error("dataset_total_asset_bytes_exceed_limit");
    const manifestRecord = { ...sample.manifestRecord };
    delete manifestRecord.asset_origin_path;
    delete manifestRecord.metadata_origin_path;
    sample.manifestRecord = manifestRecord;
    prepared.push(sample);
  }

  let inserted = 0;
  let alreadyPresent = 0;
  for (const sample of prepared) {
    const result = await sql.query(
      `INSERT INTO satellite_research.learning_samples
        (sample_id, split_group, modality, acquisition_date, source, label,
         sample_metadata, asset_npz, asset_sha256, asset_size_bytes, manifest_record, synthetic)
       VALUES ($1,$2,$3,$4,$5,$6::jsonb,$7::jsonb,decode($8,'base64'),$9,$10,$11::jsonb,FALSE)
       ON CONFLICT (sample_id) DO NOTHING
       RETURNING sample_id`,
      [
        sample.sampleId, sample.splitGroup, sample.modality, sample.acquisitionDate,
        sample.source, JSON.stringify(sample.label), JSON.stringify(sample.metadata),
        sample.assetBytes.toString("base64"), sample.assetSha256, sample.assetBytes.length,
        JSON.stringify(sample.manifestRecord),
      ],
    );
    if (result?.length) {
      inserted += 1;
      continue;
    }
    const existing = await sql.query(
      "SELECT asset_sha256 FROM satellite_research.learning_samples WHERE sample_id = $1",
      [sample.sampleId],
    );
    if (!existing?.[0] || existing[0].asset_sha256 !== sample.assetSha256) {
      throw new Error("immutable_sample_id_conflicts_with_different_asset_hash");
    }
    alreadyPresent += 1;
  }

  return {
    status: "persisted",
    sample_count: rows.length,
    inserted_count: inserted,
    already_present_count: alreadyPresent,
    total_asset_bytes: totalBytes,
    credentials_persisted: false,
    scientific_scope: "Unlabelled Sentinel-2 surface reflectance samples only; no underground detection or depth inference.",
  };
}

async function main() {
  const inputDir = process.argv[2] || "data/learning";
  const result = await storeLearningSamples({
    inputDir,
    databaseUrl: process.env.DATABASE_URL,
  });
  console.log(JSON.stringify(result));
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main().catch((error) => {
    console.error(JSON.stringify({
      status: "sample_persistence_failed",
      error_code: error.message && /^[a-z0-9_]+$/.test(error.message) ? error.message : "unexpected_error",
      coordinates_logged: false,
      credentials_logged: false,
    }));
    process.exitCode = 1;
  });
}

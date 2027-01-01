export function validateMultimodalEvidenceLedger(evidenceLedger) {
  if (!evidenceLedger || evidenceLedger.method_version !== "multimodal-satellite-evidence-ledger-v1" ||
      !evidenceLedger.fusion_policy ||
      evidenceLedger.fusion_policy.numeric_fusion_score !== null ||
      evidenceLedger.fusion_policy.cavity_probability !== null ||
      evidenceLedger.fusion_policy.depth_estimate_m !== null) {
    throw new Error("Multimodal evidence ledger is invalid or violates no-fusion scientific policy.");
  }
  if (!Number.isInteger(evidenceLedger.evidence_family_count) || evidenceLedger.evidence_family_count < 0) {
    throw new Error("Multimodal evidence ledger family count is invalid.");
  }
}

function validateDate(value, field) {
  if (typeof value !== "string" || !/^\\d{4}-\\d{2}-\\d{2}$/.test(value) ||
      Number.isNaN(Date.parse(value)) || new Date(value).toISOString().slice(0, 10) !== value) {
    throw new Error(`Temporal ledger ${field} must be a valid YYYY-MM-DD date.`);
  }
}

export async function persistMultimodalEvidenceLedger(sql, { areaId, identity, report, evidenceLedger }) {
  // Validate the entire payload and date range before performing any database write.
  validateMultimodalEvidenceLedger(evidenceLedger);
  const periods = report?.temporal_design?.periods;
  if (!Array.isArray(periods) || periods.length === 0) {
    throw new Error("Temporal report must contain a non-empty temporal_design.periods list.");
  }
  const first = periods[0];
  const last = periods[periods.length - 1];
  validateDate(first?.start_date, "start_date");
  validateDate(last?.end_date, "end_date");
  if (first.start_date > last.end_date) {
    throw new Error("Temporal ledger date range is reversed.");
  }
  const observationKey = identity + ":multimodal-ledger:" + first.start_date + ":" + last.end_date;
  await sql.query(
    "INSERT INTO satellite_research.observations (area_id,indicator_type,value,method_version,observation_key,observed_at) VALUES ($1,$2,$3::jsonb,$4,$5,NOW()) ON CONFLICT(observation_key) DO UPDATE SET value=EXCLUDED.value,method_version=EXCLUDED.method_version,observed_at=NOW()",
    [areaId, "multimodal_surface_evidence_ledger", JSON.stringify(evidenceLedger), evidenceLedger.method_version, observationKey]
  );
  return observationKey;
}

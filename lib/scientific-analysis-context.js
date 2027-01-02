import { searchScientificKnowledge, getScientificQueryTerms } from "./scientific-knowledge.js";

const MAX_QUERY = 500;
const MAX_OBSERVATIONS = 6000;
const MAX_STUDY_CONTEXT = 2000;
const NON_SUBSTANTIVE_TERMS = new Set(["a","an","the","and","or","but","if","then","else","of","to","in","on","at","by","for","from","with","without","about","as","is","are","was","were","be","been","being","do","does","did","can","could","would","should","may","might","must","will","shall","i","we","you","they","he","she","it","my","our","your","their","this","that","these","those","what","which","who","whom","when","where","why","how","use","using","used","please","tell","show","explain","find","give","make","help","not","no","yes","data","information","result","results","evidence","study","research","system","method","methods","model","models","image","images","produce","produces","produced","identify","identifies","identified","detect","detects","detected","work","works","working","possible","possibility","using","via","based","new","different","good","best","هل","يمكن","ممكن","استخدام","استخدم","استعمال","ما","ماذا","كيف","هو","هي","هذا","هذه","ذلك","تلك","في","من","على","عن","مع","الى","إلى","هل","لقد","قد","تم","كان","كانت","يكون","تكون","هل","و","أو","او"]);

function boundedText(value, maxLength, fieldName, required = false) {
  if (value == null) {
    if (required) throw new TypeError(fieldName + " is required.");
    return "";
  }
  if (typeof value !== "string") throw new TypeError(fieldName + " must be a string.");
  const text = value.trim();
  if (required && !text) throw new TypeError(fieldName + " is required.");
  if (text.length > maxLength) throw new RangeError(fieldName + " must be " + maxLength + " characters or fewer.");
  return text;
}

// A review is not automatically satellite evidence. Require explicit spaceborne
// or satellite wording in the registry's platform metadata.
function hasExplicitSatellitePlatform(platform) {
  return /\b(spaceborne|satellite)\b/i.test(String(platform || ""));
}

function citationFor(record) {
  const operationalSatellite = record.operational_satellite_evidence === false ? false : (record.operational_satellite_evidence === true || hasExplicitSatellitePlatform(record.platform));
  return {
    id: record.id,
    title: record.title,
    year: record.year,
    doi: record.doi || null,
    url: record.url || record.full_text_url || (record.doi ? "https://doi.org/" + record.doi : null),
    evidence_class: record.evidence_class || "unclassified",
    platform: record.platform || "not specified",
    sensor: record.sensor || "not specified",
    operational_satellite_evidence: operationalSatellite,
    use_class: operationalSatellite ? "satellite_evidence_including_explicit_spaceborne_component" : "physics_or_validation_context_only",
    abstract_summary: record.abstract_summary || null,
    result: record.result || null,
    methodology: Array.isArray(record.methodology) ? record.methodology : [],
    key_findings: Array.isArray(record.key_findings) ? record.key_findings : [],
    limitations: Array.isArray(record.limitations) ? record.limitations : [],
    retrieved_chunks: Array.isArray(record.matched_chunks) ? record.matched_chunks : [],
    training_use: record.training_use || "not specified"
  };
}

export function buildScientificAnalysisContext(input = {}) {
  const question = boundedText(input.question, MAX_QUERY, "question", true);
  const observationSummary = boundedText(input.observation_summary, MAX_OBSERVATIONS, "observation_summary");
  const studyContext = boundedText(input.study_context, MAX_STUDY_CONTEXT, "study_context");
  const limit = input.limit == null ? 8 : Number(input.limit);
  if (!Number.isInteger(limit) || limit < 1 || limit > 12) {
    throw new RangeError("limit must be an integer from 1 to 12.");
  }

  // Question terms are authoritative. Background context may enrich retrieval,
  // but must never create relevance or displace question-matching evidence.
  const substantiveQuestionTerms = new Set(getScientificQueryTerms(question)
    .map(term => String(term).toLowerCase())
    .filter(term => !NON_SUBSTANTIVE_TERMS.has(term)));
  if (substantiveQuestionTerms.size === 0) {
    throw new RangeError("Provide at least one substantive searchable scientific term in the question.");
  }
  const retrievalQuery = [question, studyContext, observationSummary.slice(0, 1200)].filter(Boolean).join(" ");
  const retrieval = searchScientificKnowledge(retrievalQuery, {
    limit: 12,
    includeContext: true,
    requiredTerms: [...substantiveQuestionTerms],
    rankingQuery: question,
    namedSourceQuery: question
  });
  if (!retrieval.ok) {
    throw new RangeError("Provide at least one searchable scientific term in the question or context.");
  }
  const references = retrieval.results
    .filter(record => record.url || record.full_text_url || record.doi)
    .slice(0, limit)
    .map(citationFor);
  if (references.length === 0) {
    throw new RangeError("RAG evidence gate: no relevant citable scientific source was retrieved; analysis is blocked.");
  }
  const satelliteEvidence = references.filter(item => item.operational_satellite_evidence);
  const contextOnly = references.filter(item => !item.operational_satellite_evidence);

  const analysisInstructions = [
    "ROLE: You are a cautious scientific analyst for a satellite-only subsurface-indicator research project.",
    "EVIDENCE FIRST: Use the retrieved references below as scientific context. Cite each material scientific claim with the supplied reference id and DOI/URL. Never invent citations, measurements, sensor capabilities, or study results.",
    "RAG SOURCE OF TRUTH: The versioned, retrieved RAG records are the only permitted scientific evidence for project decisions and claims. Do not use pretrained model knowledge, unstored web claims, or uncited external assertions as evidence. User-supplied observations are inputs to evaluate, not independently verified facts. If RAG lacks sufficient cited evidence, block the proposed scientific action or recommendation and state that it is unknown or unsupported. New sources may guide project behavior only after provenance and scientific quality checks and registration in the RAG corpus.",
    "SENSOR SCOPE: Operational inputs are spaceborne satellite observations only. Ground, airborne, UAV, laboratory, and field instruments may explain physics or independent validation methods, but must never be represented as operational satellite inputs or satellite detection performance.",
    "EVIDENCE LABELS: Explicitly separate (A) directly measured satellite observations, (B) modelled outputs, (C) inferred interpretations, (D) untested hypotheses, and (E) literature reviews or syntheses. A review summarizes prior studies and is not a direct observation or independent validation. State which class supports every conclusion.",
    "NO FALSE DEPTH: Do not estimate or claim cavity depth (including 20–25 m) from surface proxies, optical indices, SAR backscatter, coherence, InSAR deformation, DEM differences, or foundation-model embeddings. Do not report a cavity probability unless a cavity-specific, independently calibrated model and suitable validation data exist.",
    "NO FALSE CONFIRMATION: A surface anomaly is not a confirmed cavity. Discuss competing explanations such as lithology, moisture, sediment texture, dunes, drainage, vegetation, agriculture, infrastructure, mining, and processing artefacts.",
    "OBSERVABILITY GATE: Evaluate target area and dimensions against effective native sensor resolution, not resampled pixel spacing. If the target is unresolved or evidence is inadequate, explicitly return 'not observable with available satellite data' or 'insufficient evidence'.",
    "TRANSFERABILITY: Check climate, aridity, soil texture, moisture, mineralogy, incidence geometry, polarization, sensor generation, spatial scale, and validation design before transferring findings between study regions.",
    "TRAINING POLICY: Literature summaries and synthetic simulations are retrieval/context material, not ground-truth labels. Never train or evaluate a detector by treating inferred targets, synthetic targets, or unverified candidate sites as confirmed cavities.",
    "UNCERTAINTY: State data gaps, assumptions, uncertainty sources, and what observation would falsify each interpretation. Prefer a negative or inconclusive result over unsupported confidence.",
    "OUTPUT: (1) question and available evidence; (2) observability assessment; (3) measured/modelled/inferred findings and separately identified review/synthesis findings; (4) competing explanations; (5) limitations and uncertainty; (6) cited references; (7) conclusion using only: candidate indirect anomaly, inconclusive, or not observable with available satellite data."
  ].join("\n");

  const evidenceContext = references.map((item, index) => {
    const findings = [
      item.abstract_summary || item.result,
      item.methodology.length ? "Methodology: " + item.methodology.join("; ") : null,
      item.key_findings.length ? "Key findings: " + item.key_findings.join("; ") : null
    ].filter(Boolean).join(" ");
    return "[" + (index + 1) + "] " + item.title + " (" + item.year + "); id=" + item.id +
      "; evidence=" + item.evidence_class + "; platform=" + item.platform + "; sensor=" + item.sensor +
      "; operational_satellite_evidence=" + item.operational_satellite_evidence +
      "; scientific_content=" + (findings || "No abstract summary or result recorded; do not infer findings from title alone.") +
      "; retrieved_passages=" + item.retrieved_chunks.map(chunk => "[" + chunk.section + "] " + chunk.text).join(" | ") +
      "; limitations=" + item.limitations.join(" | ") +
      "; citation=" + (item.url || "unavailable") + ".";
  }).join("\n");

  return {
    ok: true,
    mode: "retrieval_context_builder_no_model_inference",
    question,
    study_context: studyContext || null,
    observation_summary: observationSummary || null,
    retrieval: {
      registry_version: retrieval.registry_version,
      total_records: retrieval.total_records,
      returned: references.length,
      satellite_evidence_references: satelliteEvidence.length,
      context_only_references: contextOnly.length
    },
    references,
    analysis_instructions: analysisInstructions,
    evidence_context: evidenceContext,
    ready_for_model: false,
    model_status: "No generative inference provider is invoked by this endpoint. It prepares a cited, evidence-constrained context for a future model call."
  };
}

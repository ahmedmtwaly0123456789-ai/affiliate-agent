import fs from "node:fs";

const registryUrl = new URL("../data/research/satellite_literature_registry.json", import.meta.url);
const registry = JSON.parse(fs.readFileSync(registryUrl, "utf8"));

const SYNONYMS = {
  cavity:["void","cavern","cave","sinkhole","karst"],
  void:["cavity","cavern","cave","sinkhole"],
  depth:["penetration","attenuation","subsurface","buried"],
  penetration:["depth","attenuation","dielectric","subsurface"],
  radar:["sar","palsar","nisar","biomass","backscatter","polsar","insar"],
  satellite:["spaceborne","orbital","sar","multispectral"],
  desert:["hyperarid","sand","sahara","dry","arid"],
  egypt:["farafra","safSaf","western","sinai","sahara"],
  deformation:["insar","subsidence","uplift","sinkhole","coherence"],
  optical:["multispectral","landsat","sentinel2","vegetation","cropmark","ndvi"],
  moisture:["dielectric","water","humidity","loss","attenuation"],
  small:["resolution","pixel","scale","spatial"],
  urban:["residential","city","builtup","built-up","settlement","infrastructure"],
  residential:["urban","housing","buildings","settlement"],
  layover:["shadow","doublebounce","geometry","building"],
  sinkhole:["collapse","subsidence","karst","deformation"],
  thermal:["lst","temperature","uhi","heat"],
  multisensor:["multiplatform","multimission","fusion","optical","sar"],
  "سكنية":["residential","housing","urban","settlement"],
  "السكنية":["residential","housing","urban","settlement"],
  "سكني":["residential","housing","urban","settlement"],
  "السكني":["residential","housing","urban","settlement"],
  "مساكن":["residential","housing","buildings"],
  "مباني":["buildings","building","urban","residential"],
  "المباني":["buildings","building","urban","residential"],
  "عمراني":["urban","builtup","settlement"],
  "العمراني":["urban","builtup","settlement"],
  "عمران":["urban","builtup","settlement"],
  "القاهرة":["cairo","egypt","urban"],
  "مصر":["egypt","urban"],
  "هبوط":["subsidence","deformation","insar"],
  "الهبوط":["subsidence","deformation","insar"],
  "تشوه":["deformation","insar","subsidence"],
  "التشوه":["deformation","insar","subsidence"],
  "حراري":["thermal","lst","uhi"],
  "حرارة":["thermal","temperature","lst"],
  "رادار":["radar","sar","insar"],
  "تغير":["change","urban","landuse"],
  "التغير":["change","urban","landuse"],
  "توسع":["urban","expansion","builtup"],
  "التوسع":["urban","expansion","builtup"]
};

function tokens(value) {
  return String(value || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-z0-9\u0600-\u06ff]+/g, " ").trim().split(/\s+/).filter(x => x.length > 1);
}
function expand(queryTokens) {
  const out = new Set(queryTokens);
  for (const token of queryTokens) for (const synonym of SYNONYMS[token] || []) out.add(synonym);
  return out;
}
function recordText(record) {
  return [
    record.title, (record.authors || []).join(" "), record.sensor, record.platform,
    record.region, record.target, record.result, record.abstract_summary,
    ...(record.methodology || []), ...(record.key_findings || []),
    ...(record.limitations || []), ...(record.use_in_system || []),
    ...(record.integration_tags || [])
  ].join(" ");
}
function scoreRecord(record, queryTerms) {
  const fields = [
    [record.title, 9], [record.integration_tags?.join(" "), 6],
    [record.sensor, 4], [record.target, 4], [record.abstract_summary, 3],
    [record.key_findings?.join(" "), 3], [record.methodology?.join(" "), 2],
    [record.result, 2], [record.limitations?.join(" "), 1],
    [record.region, 1], [record.platform, 1]
  ];
  let score = 0;
  const matched = new Set();
  for (const [value, weight] of fields) {
    const fieldTokens = new Set(tokens(value));
    for (const term of queryTerms) if (fieldTokens.has(term)) {
      score += weight;
      matched.add(term);
    }
  }
  if (matched.size) score *= 1 + (matched.size / Math.max(1, queryTerms.size)) * 0.5;
  return {score, matched_terms:[...matched]};
}

export function searchScientificKnowledge(query, options = {}) {
  const queryTokens = tokens(query);
  if (queryTokens.length === 0) return {ok:false,error:"A non-empty scientific query is required.",results:[]};
  const queryTerms = expand(queryTokens);
  const limit = Math.max(1, Math.min(12, Number.isInteger(options.limit) ? options.limit : 6));
  const satelliteOnly = options.satelliteOnly !== false;
  const includeContext = options.includeContext !== false;
  const results = registry.records.map(record => {
    const scored = scoreRecord(record, queryTerms);
    const platform = String(record.platform || "").toLowerCase();
    const operationalSatellite = record.operational_satellite_evidence === true || (record.operational_satellite_evidence !== false && (platform.includes("spaceborne") || platform.includes("satellite")));
    return {...record, relevance_score:Number(scored.score.toFixed(3)), matched_terms:scored.matched_terms,
      operational_satellite_evidence:operationalSatellite,
      use_class:operationalSatellite ? "satellite_evidence_or_review" : "physics_or_validation_context_only"};
  }).filter(record => record.relevance_score > 0)
    .filter(record => !satelliteOnly || record.operational_satellite_evidence || includeContext)
    .sort((a,b) => b.relevance_score-a.relevance_score || b.year-a.year)
    .slice(0,limit);
  const knowledgeContext = results.map((r,i) =>
    "[" + (i+1) + "] " + r.title + " (" + r.year + "). Evidence: " + r.evidence_class +
    ". Platform: " + r.platform + "; sensor: " + r.sensor + ". Summary: " +
    (r.abstract_summary || r.result) + " Limitations: " + (r.limitations || []).join("; ") +
    " Citation: " + (r.url || (r.doi ? "https://doi.org/" + r.doi : "not available")) + "."
  ).join("\n\n");
  return {
    ok:true, query:String(query).slice(0,500), registry_version:registry.schema_version,
    total_records:registry.records.length, returned:results.length,
    policy:"Retrieved literature is evidence context, not ground truth. Do not infer cavity depth or detection probability from proxies. Cite sources and state transfer limitations.",
    results, knowledge_context:knowledgeContext
  };
}

export function scientificKnowledgeStats() {
  const byClass = {};
  const byYear = {};
  let totalChunks = 0;
  for (const record of registry.records) {
    byClass[record.evidence_class] = (byClass[record.evidence_class] || 0) + 1;
    const decade = Math.floor(record.year/10)*10;
    byYear[decade] = (byYear[decade] || 0) + 1;
    const sections = [
      [record.abstract_summary, record.result], record.methodology || [], record.key_findings || [],
      record.limitations || [], record.use_in_system || [], record.integration_tags || []
    ];
    totalChunks += sections.filter(values => values.some(value => value && String(value).trim())).length;
  }
  return {schema_version:registry.schema_version,total_records:registry.records.length,total_chunks:totalChunks,
    by_evidence_class:byClass,by_decade:byYear,policy:registry.knowledge_policy || registry.policy};
}

import fs from "node:fs";

const registryUrl = new URL("../data/research/satellite_literature_registry.json", import.meta.url);
const registry = JSON.parse(fs.readFileSync(registryUrl, "utf8"));
const chunkIndexUrl = new URL("../data/research/scientific_knowledge_chunks.jsonl", import.meta.url);
const knowledgeChunks = fs.readFileSync(chunkIndexUrl, "utf8").split(/\r?\n/).filter(Boolean).map(line => JSON.parse(line));
const recordsById = new Map(registry.records.map(record => [record.id, record]));
if (knowledgeChunks.length === 0 || knowledgeChunks.some(chunk => !recordsById.has(chunk.document_id) || !chunk.chunk_id || !chunk.text)) {
  throw new Error("Scientific RAG chunk index is empty or inconsistent with the literature registry.");
}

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
  "القاهرة":["cairo"],
  "مصر":["egypt"],
  "هبوط":["subsidence","deformation","insar"],
  "الهبوط":["subsidence","deformation","insar"],
  "تشوه":["deformation","insar","subsidence"],
  "التشوه":["deformation","insar","subsidence"],
  "حراري":["thermal","lst","uhi"],
  "حرارة":["thermal","temperature","lst"],
  "رادار":["radar","sar","insar"],
  "قمر":["satellite","spaceborne"],
  "اقمار":["satellite","spaceborne"],
  "فضائي":["satellite","spaceborne"],
  "فضائية":["satellite","spaceborne"],
  "تغير":["change","urban","landuse"],
  "التغير":["change","urban","landuse"],
  "توسع":["urban","expansion","builtup"],
  "التوسع":["urban","expansion","builtup"]
};

function normalizeArabic(value) {
  return String(value || "").normalize("NFKC")
    .replace(/[\u064B-\u065F\u0670\u0640]/g, "")
    .replace(/[أإآٱ]/g, "ا").replace(/ى/g, "ي");
}
function tokens(value) {
  const raw = normalizeArabic(value).toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").normalize("NFC")
    .replace(/[^a-z0-9\u0600-\u06ff]+/g, " ").trim().split(/\s+/).filter(x => x.length > 1);
  const out = [];
  for (let i = 0; i < raw.length; i++) {
    const current = raw[i], next = raw[i + 1];
    if (current === "land" && next === "use") { out.push("land", "use", "landuse"); i++; continue; }
    if (current === "built" && next === "up") { out.push("built", "up", "builtup"); i++; continue; }
    out.push(current);
  }
  return out;
}
function expand(queryTokens) {
  const out = new Set(queryTokens);
  const arabicPrefixes = ["وبال", "وب", "وال", "فال", "بال", "كال", "ولل", "فلل", "لل", "ال", "و", "ف", "ب", "ك", "ل"];
  for (const token of queryTokens) {
    if (SYNONYMS[token]) {
      for (const synonym of SYNONYMS[token]) out.add(synonym);
      continue;
    }
    if (!/[\u0600-\u06ff]/.test(token)) continue;

    // Strip only recognized Arabic clitics, and only keep a variant when it
    // resolves to a known scientific alias. This handles e.g. الرادار,
    // والسكنية and وبالمباني without turning place names into generic terms.
    const queue = [{ value: token, depth: 0 }];
    const visited = new Set([token]);
    while (queue.length) {
      const current = queue.shift();
      if (current.depth > 0 && SYNONYMS[current.value]) {
        out.add(current.value);
        for (const synonym of SYNONYMS[current.value]) out.add(synonym);
        break;
      }
      if (current.depth >= 3) continue;
      for (const prefix of arabicPrefixes) {
        if (!current.value.startsWith(prefix) || current.value.length <= prefix.length + 1) continue;
        const candidate = current.value.slice(prefix.length);
        if (visited.has(candidate)) continue;
        visited.add(candidate);
        queue.push({ value: candidate, depth: current.depth + 1 });
      }
    }
  }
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
function normalizeLookup(value) {
  return normalizeArabic(value).toLowerCase().normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "").normalize("NFC")
    .replace(/[^a-z0-9\u0600-\u06ff]+/g, " ").trim();
}
function hasNamedSourceMatch(record, query) {
  const normalizedQuery = " " + normalizeLookup(query) + " ";
  return (record.source_aliases || []).some(alias => {
    const normalizedAlias = normalizeLookup(alias);
    return normalizedAlias && normalizedQuery.includes(" " + normalizedAlias + " ");
  });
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

export function getScientificQueryTerms(query) {
  return [...expand(tokens(query))];
}

export function searchScientificKnowledge(query, options = {}) {
  const queryTokens = tokens(query);
  if (queryTokens.length === 0) return {ok:false,error:"A non-empty scientific query is required.",results:[]};
  const queryTerms = expand(queryTokens);
  const rankingQuery = String(options.rankingQuery || query);
  const rankingTerms = expand(tokens(rankingQuery));
  const namedSourceQuery = String(options.namedSourceQuery || rankingQuery);
  const limit = Math.max(1, Math.min(12, Number.isInteger(options.limit) ? options.limit : 6));
  const satelliteOnly = options.satelliteOnly !== false;
  const includeContext = options.includeContext !== false;
  const requiredTerms = Array.isArray(options.requiredTerms) ? new Set(options.requiredTerms) : null;

  // Retrieve from the versioned chunk index. Question relevance is primary;
  // background context can only break ties and cannot create a match.
  const grouped = new Map();
  for (const chunk of knowledgeChunks) {
    const source = recordsById.get(chunk.document_id);
    const chunkRecord = {
      ...source,
      title: chunk.title || source.title,
      sensor: chunk.sensor || source.sensor,
      platform: chunk.platform || source.platform,
      region: chunk.region || source.region,
      target: chunk.target || source.target,
      abstract_summary: chunk.text,
      result: "",
      methodology: [],
      key_findings: [],
      limitations: [],
      use_in_system: [],
      integration_tags: []
    };
    const questionScore = scoreRecord(chunkRecord, rankingTerms);
    const contextScore = scoreRecord(chunkRecord, queryTerms);
    const namedSourceMatch = hasNamedSourceMatch(source, namedSourceQuery);
    const hasRequiredQuestionMatch = !requiredTerms || questionScore.matched_terms.some(term => requiredTerms.has(term));
    if (questionScore.score <= 0 && !namedSourceMatch) continue;
    if (!hasRequiredQuestionMatch && !namedSourceMatch) continue;
    // An alias-only lookup should return the source overview, not arbitrary
    // chunks that happen to share no topical question terms.
    if (questionScore.score <= 0 && namedSourceMatch && chunk.section !== "overview") continue;

    const relevanceScore = questionScore.score + (contextScore.score * 0.001);
    const bucket = grouped.get(chunk.document_id) || {
      bestScore:0,matchedTerms:new Set(),contextMatchedTerms:new Set(),chunks:[],
      namedSourceMatch
    };
    bucket.bestScore = Math.max(bucket.bestScore, relevanceScore);
    for (const term of questionScore.matched_terms) bucket.matchedTerms.add(term);
    for (const term of contextScore.matched_terms) bucket.contextMatchedTerms.add(term);
    bucket.chunks.push({
      chunk_id:chunk.chunk_id,
      section:chunk.section,
      text:chunk.text,
      relevance_score:Number(relevanceScore.toFixed(3)),
      matched_terms:questionScore.matched_terms
    });
    grouped.set(chunk.document_id,bucket);
  }

  const results = [...grouped.entries()].map(([id,bucket]) => {
    const record = recordsById.get(id);
    const platform = String(record.platform || "").toLowerCase();
    const operationalSatellite = record.operational_satellite_evidence === true || (record.operational_satellite_evidence !== false && (platform.includes("spaceborne") || platform.includes("satellite")));
    const matchedChunks = bucket.chunks.sort((a,b) => b.relevance_score-a.relevance_score).slice(0,4);
    return {
      ...record,
      relevance_score:Number(bucket.bestScore.toFixed(3)),
      matched_terms:[...bucket.matchedTerms],
      context_matched_terms:[...bucket.contextMatchedTerms],
      named_source_match:bucket.namedSourceMatch,
      matched_chunks:matchedChunks,
      matched_sections:[...new Set(matchedChunks.map(chunk => chunk.section))],
      operational_satellite_evidence:operationalSatellite,
      use_class:operationalSatellite ? "satellite_evidence_or_review" : "physics_or_validation_context_only"
    };
  }).filter(record => !satelliteOnly || record.operational_satellite_evidence || includeContext)
    .sort((a,b) => Number(b.named_source_match)-Number(a.named_source_match) || b.relevance_score-a.relevance_score || b.year-a.year)
    .slice(0,limit);

  const knowledgeContext = results.map((r,i) =>
    "[" + (i+1) + "] " + r.title + " (" + r.year + "). Evidence: " + r.evidence_class +
    ". Retrieved passages: " + r.matched_chunks.map(chunk => "[" + chunk.section + "] " + chunk.text).join(" ") +
    " Limitations: " + (r.limitations || []).join("; ") +
    " Citation: " + (r.url || (r.doi ? "https://doi.org/" + r.doi : "not available")) + "."
  ).join("\n\n");
  return {
    ok:true, query:String(query).slice(0,500), registry_version:registry.schema_version,
    total_records:registry.records.length, total_chunks:knowledgeChunks.length, returned:results.length,
    policy:"Retrieved RAG chunks are scientific evidence context, not ground truth. Do not infer cavity depth or detection probability from proxies. Cite sources and state transfer limitations.",
    results, knowledge_context:knowledgeContext
  };
}

export function scientificKnowledgeStats() {
  const byClass = {};
  const byYear = {};
  for (const record of registry.records) {
    byClass[record.evidence_class] = (byClass[record.evidence_class] || 0) + 1;
    const decade = Math.floor(record.year/10)*10;
    byYear[decade] = (byYear[decade] || 0) + 1;
  }
  return {
    schema_version:registry.schema_version,
    total_records:registry.records.length,
    total_chunks:knowledgeChunks.length,
    retrieval_index:"versioned_jsonl_chunks",
    registry_coverage:[...new Set(knowledgeChunks.map(chunk => chunk.document_id))].length,
    by_evidence_class:byClass,
    by_decade:byYear,
    policy:registry.knowledge_policy || registry.policy
  };
}

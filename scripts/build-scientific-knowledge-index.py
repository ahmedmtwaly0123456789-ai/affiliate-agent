#!/usr/bin/env python3
"""Build citation-preserving retrieval chunks from the curated literature registry.

The output is a lightweight lexical/RAG corpus. It does not download copyrighted
papers, create labels, train model weights, or turn synthetic data into truth.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_REGISTRY = ROOT / "data/research/satellite_literature_registry.json"
DEFAULT_OUTPUT = ROOT / "data/research/scientific_knowledge_chunks.jsonl"

def chunks_for(record):
    citation = record.get("url") or (("https://doi.org/" + record["doi"]) if record.get("doi") else None)
    base = {
        "document_id": record["id"],
        "title": record["title"],
        "year": record["year"],
        "authors": record.get("authors", []),
        "doi": record.get("doi"),
        "citation_url": citation,
        "sensor": record.get("sensor"),
        "platform": record.get("platform"),
        "region": record.get("region"),
        "target": record.get("target"),
        "evidence_class": record.get("evidence_class"),
        "full_text_status": record.get("full_text_status", "metadata_or_abstract_only"),
        "operational_satellite_evidence": record.get("operational_satellite_evidence") is True or (
            record.get("operational_satellite_evidence") is not False and any(
                key in str(record.get("platform", "")).lower()
                for key in ("spaceborne", "satellite")
            )
        ),
        "training_use": record.get("training_use", "retrieval_only_no_direct_supervised_labels"),
        "citation_required": True,
    }
    sections = [
        ("overview", [record.get("abstract_summary"), record.get("result")]),
        ("methodology", record.get("methodology", [])),
        ("findings", record.get("key_findings", [])),
        ("limitations", record.get("limitations", [])),
        ("system_application", record.get("use_in_system", [])),
        ("search_terms", record.get("integration_tags", [])),
    ]
    output = []
    for section, values in sections:
        text = " ".join(str(value).strip() for value in values if value and str(value).strip())
        if text:
            output.append({**base, "chunk_id": record["id"] + ":" + section,
                           "section": section, "text": text})
    return output

def build(registry_path=DEFAULT_REGISTRY, output_path=DEFAULT_OUTPUT):
    registry = json.loads(Path(registry_path).read_text(encoding="utf-8"))
    records = registry.get("records")
    if not isinstance(records, list) or not records:
        raise ValueError("literature registry must contain records")
    rows = []
    seen = set()
    for record in records:
        if not record.get("id") or record["id"] in seen:
            raise ValueError("each literature record needs a unique id")
        seen.add(record["id"])
        if not (record.get("doi") or record.get("url")):
            raise ValueError(f"{record['id']}: citation URL or DOI is required")
        rows.extend(chunks_for(record))
    destination = Path(output_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text("".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in rows), encoding="utf-8")
    return {"records": len(records), "chunks": len(rows), "output": str(destination)}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", type=Path, default=DEFAULT_REGISTRY)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    print(json.dumps(build(args.registry, args.output), ensure_ascii=False))

if __name__ == "__main__":
    main()

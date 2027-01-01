#!/usr/bin/env python3
"""Deterministic train/validation/test split by independent site/group."""
import argparse, hashlib, json
from pathlib import Path


def group_split(group, seed, ratios=(0.70, 0.15, 0.15)):
    digest = hashlib.sha256((str(seed) + ":" + group).encode()).digest()
    value = int.from_bytes(digest[:8], "big") / 2**64
    if value < ratios[0]:
        return "train"
    if value < ratios[0] + ratios[1]:
        return "validation"
    return "test"


def build(input_path, output_path, seed=20270101):
    rows = [json.loads(x) for x in Path(input_path).read_text(encoding="utf-8").splitlines() if x.strip()]
    groups = sorted({r["split_group"] for r in rows})
    if len(groups) < 3:
        return {"status": "insufficient_independent_groups", "group_count": len(groups), "assignment": {}}
    ranked = sorted(groups, key=lambda g: hashlib.sha256((str(seed) + ":" + g).encode()).hexdigest())
    assignment = {ranked[0]: "train", ranked[1]: "validation", ranked[2]: "test"}
    for group in ranked[3:]:
        assignment[group] = group_split(group, seed)
    output = []
    for row in rows:
        item = dict(row)
        item["split"] = assignment[item["split_group"]]
        output.append(item)
    Path(output_path).write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in output), encoding="utf-8")
    return {"status": "ready_for_split_review", "group_count": len(groups), "record_count": len(output), "assignment": assignment}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--input", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--seed", type=int, default=20270101)
    a = p.parse_args()
    result = build(a.input, a.output, a.seed)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["status"] == "ready_for_split_review" else 2


if __name__ == "__main__":
    raise SystemExit(main())

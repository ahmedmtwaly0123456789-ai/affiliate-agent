"""Evidence tiers for how many native pixel centres fall inside the target.

The default remains tier A (nine native pixel centres). Lower tiers are
opt-in, are always recorded on the sample, and are never training-eligible.

Tier A (>= 9): target-level internal surface summary; training-eligible.
Tier B (4-8): exploratory, low-confidence surface summary; not training-eligible.
Tier C (1-3): time series of the mixed pixel(s) containing the target only;
              no spatial analysis; not training-eligible.
None  (0):    the target is not observed.

No tier establishes subsurface observability, cavities or depth.
"""

TIER_MINIMUM_NATIVE_PIXELS = {"A": 9, "B": 4, "C": 1}
_RANK = {"none": 0, "C": 1, "B": 2, "A": 3}

TIER_POLICY = {
    "A": {
        "training_eligible": True,
        "permitted_use": "target-level internal surface summary",
    },
    "B": {
        "training_eligible": False,
        "permitted_use": "exploratory low-confidence surface summary; no target-level claim",
    },
    "C": {
        "training_eligible": False,
        "permitted_use": "time series of the mixed pixel containing the target only; no spatial analysis",
    },
    "none": {
        "training_eligible": False,
        "permitted_use": "target not observed",
    },
}


def classify_evidence_tier(valid_native_pixels):
    count = int(valid_native_pixels)
    if count < 0:
        raise ValueError("valid target pixel count cannot be negative.")
    if count >= TIER_MINIMUM_NATIVE_PIXELS["A"]:
        return "A"
    if count >= TIER_MINIMUM_NATIVE_PIXELS["B"]:
        return "B"
    if count >= TIER_MINIMUM_NATIVE_PIXELS["C"]:
        return "C"
    return "none"


def minimum_pixels_for_tier(tier):
    if tier not in TIER_MINIMUM_NATIVE_PIXELS:
        raise ValueError("minimum_evidence_tier_must_be_A_B_or_C")
    return TIER_MINIMUM_NATIVE_PIXELS[tier]


def lowest_tier(counts):
    """Tier of the weakest acquisition; an empty list is not observed."""
    tiers = [classify_evidence_tier(count) for count in counts]
    return min(tiers, key=_RANK.__getitem__) if tiers else "none"


def is_training_eligible(tier):
    return TIER_POLICY[tier]["training_eligible"]

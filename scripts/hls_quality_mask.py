"""HLS V2 Fmask QA decoding used by Prithvi input preparation.

HLS V2 QA bits 1-5 identify cloud, cloud/shadow adjacency, cloud shadow,
snow/ice and water. Bits 6-7 encode qualitative aerosol level; they are
reported but not hard-masked here. Bit 0 is reserved in HLS V2.
"""
import numpy as np

CLOUD_BIT = 1 << 1
ADJACENT_CLOUD_SHADOW_BIT = 1 << 2
CLOUD_SHADOW_BIT = 1 << 3
SNOW_ICE_BIT = 1 << 4
WATER_BIT = 1 << 5
INVALID_MASK_BITS = (
    CLOUD_BIT
    | ADJACENT_CLOUD_SHADOW_BIT
    | CLOUD_SHADOW_BIT
    | SNOW_ICE_BIT
    | WATER_BIT
)
AEROSOL_LEVELS = {
    0: "climatology",
    1: "low",
    2: "medium",
    3: "high",
}


def decode_fmask(values):
    """Return (clear_pixel_mask, aerosol_level_codes) for HLS V2 uint8 QA."""
    array = np.asarray(values)
    if not np.issubdtype(array.dtype, np.integer):
        if not np.isfinite(array).all() or not np.equal(array, np.floor(array)).all():
            raise ValueError("Fmask values must be finite integers.")
    if array.size and (np.min(array) < 0 or np.max(array) > 255):
        raise ValueError("HLS V2 Fmask values must be in the uint8 range 0..255.")
    qa = array.astype(np.uint8, copy=False)
    clear = (qa & INVALID_MASK_BITS) == 0
    aerosol = (qa >> 6) & 0b11
    return clear, aerosol


def aerosol_histogram(values, valid_mask=None):
    """Count HLS qualitative aerosol classes; no aerosol class is silently dropped."""
    _, aerosol = decode_fmask(values)
    if valid_mask is not None:
        mask = np.asarray(valid_mask, dtype=bool)
        if mask.shape != aerosol.shape:
            raise ValueError("valid_mask shape must match Fmask.")
        aerosol = aerosol[mask]
    counts = {}
    for code, label in AEROSOL_LEVELS.items():
        counts[label] = int(np.count_nonzero(aerosol == code))
    return counts

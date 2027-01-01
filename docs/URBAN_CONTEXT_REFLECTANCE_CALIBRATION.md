# Sentinel-2 urban-context reflectance calibration

## Scientific basis

For Sentinel-2 Level-2A products processed with Processing Baseline (PB) 04.00 and later, the official BOA surface-reflectance conversion is:

```
DN = 0       -> NoData
SR = (DN + BOA_ADD_OFFSET[band]) / BOA_QUANTIFICATION_VALUE
```

Equivalently, the calibration manifest stores normalized coefficients:

```
scale[band]  = 1 / BOA_QUANTIFICATION_VALUE
offset[band] = BOA_ADD_OFFSET[band] / BOA_QUANTIFICATION_VALUE
SR = DN * scale[band] + offset[band]
```

The offset is band-dependent and must be read from the product metadata. Do not assume a fixed offset merely because -1000 is common in published product examples. Pre-PB-04.00 products must use their own applicable metadata/calibration convention; do not apply PB-04 offsets to them.

Authoritative references:
- Copernicus Sentinel-2 Products: https://sentiwiki.copernicus.eu/web/s2-products
- Sentinel-2 Processing Baseline and radiometric offset: https://sentiwiki.copernicus.eu/web/s2-processing
- Sentinel-2 L2A Data Quality Report (October 2026): https://sentiwiki.copernicus.eu/__attachments/a_05551f216ff3e0ff859cd12fcc162978f08d70b32eaace391ba2ee5423bdc86b/S2-OMPC.CS.DQR.002.09-2026-i102r0-MSI-L2A-DQR-October-2026.pdf

## Builder input contract

`scripts/urban_context_builder.py` no longer guesses input units.

- `--input-units dn` requires a calibration JSON manifest with source product, processing baseline, quantification value, and per-band scale/offset plus provenance for B02, B03, B04, B08 and B11.
- `--input-units reflectance` requires `--reflectance-provenance`; the values are not scaled again.
- DN=0 is masked as NoData before applying calibration.
- Missing, non-finite, implausible or unprovenanced calibration values are rejected.
- Calibration details are written to the JSON report.
- The calibration step changes radiometric values only; it does not change native pixel size, effective spatial resolution, target observability, or the subsurface interpretation.

Example for PB-04.00+ Level-2A, after reading each band's exact metadata values:

```json
{
  "source_product": "exact Sentinel-2 product identifier",
  "processing_baseline": "04.00",
  "quantification_value": 10000,
  "bands": {
    "B02": {
      "scale": 0.0001,
      "offset": -0.1,
      "scale_source": "BOA_QUANTIFICATION_VALUE in product metadata",
      "offset_source": "band-specific BOA_ADD_OFFSET / BOA_QUANTIFICATION_VALUE"
    }
  }
}
```

The example shows the manifest shape only; it is not a substitute for reading the actual values for every required band from the selected product. Complete all five required band entries before use.

Example invocation for an input stack containing raw DN:

```bash
python scripts/urban_context_builder.py \
  --input scene_stack.tif \
  --input-units dn \
  --calibration-json scene-calibration.json
```

For an input already converted to surface reflectance:

```bash
python scripts/urban_context_builder.py \
  --input reflectance_stack.tif \
  --input-units reflectance \
  --reflectance-provenance "documented upstream processor and product identifier"
```

No real Sentinel-2 scene was processed as part of this code change. Thresholds in the urban-context classifier remain screening heuristics requiring local validation; the classes describe surface context only and do not indicate a buried cavity, metal object, or depth.

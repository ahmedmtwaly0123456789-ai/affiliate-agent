# Satellite observability engine v1

## Purpose
The first executable research component is a conservative spatial-sampling screen. It answers a limited question: given a target footprint and the effective native resolution of one actual satellite product, how many independent resolution lengths/cells can represent the target?

It does **not** detect cavities, estimate depth, model radar penetration, or infer subsurface properties.

## Why this comes first
A 100 m² square has a side length of 10 m. If the effective resolution is 10 m in both axes, the target covers approximately one independent resolution cell. A 10 m output grid does not make a sensor with 20 m effective resolution a 10 m sensor. Therefore the calculator requires effective resolution separately from optional pixel spacing.

The default basic screen requires at least three effective resolution lengths across each target dimension. This is a conservative engineering screen for shape separation, not a universal theorem or a sensor detection threshold. The threshold is configurable and must be treated as a screening convention.

## Usage
```bash
python scripts/satellite-observability.py \
  --sensor NISAR_L \
  --target-area-m2 100 \
  --resolution-x-m 7 \
  --resolution-y-m 5 \
  --pixel-spacing-x-m 5 \
  --pixel-spacing-y-m 5
```

The resolution values above are illustrative only. A real analysis must read the actual NISAR product/acquisition metadata and use the applicable mode's effective resolution. Never copy illustrative values into a real product record.

## Interpretation
- `passes_basic_sampling_screen`: the target spans at least the configured number of effective resolution lengths in both axes. This is necessary for the chosen shape-separation screen, not sufficient for detecting any physical signal.
- `below_basic_sampling_screen`: too few effective resolution lengths in at least one axis. The target cannot be reliably shape-resolved under this screen.
- Pixel grid sample count is reported separately and explicitly labelled as non-independent.

## Next scientific layers
1. Product-specific metadata adapters for NISAR, BIOMASS, ALOS/PALSAR and Sentinel-1.
2. Geolocation uncertainty and point-spread/mixed-pixel treatment.
3. Radiometric noise, speckle and acquisition geometry.
4. Layered dielectric propagation and two-way attenuation with published parameter ranges.
5. Negative controls and synthetic forward-model benchmark.

A spatial-sampling pass must never be presented as evidence of 25 m penetration or cavity detection.

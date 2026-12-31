# Cross-sensor comparability engine v1

## Purpose
Evaluates whether two satellite-derived surface observations are suitable for descriptive comparison. It is not a cavity detector, depth estimator, subsurface imaging model, or probability model.

## Input contract
Each observation must supply a timezone-aware acquisition timestamp; target side length; native effective spatial resolution (one value or two axes); estimated co-registration error and a declared tolerance; processing and radiometric consistency flags; data-quality state; bounded-uncertainty flag; a physically justified shared comparison key; and a finite normalized signal. Pixel spacing is retained for audit but never substitutes for effective resolution. The pair supplies an application-specific maximum temporal gap; no universal temporal tolerance is assumed.

## Decision order
1. Spatial support: target side divided by native effective resolution on both axes.
2. Temporal alignment using the caller-declared window.
3. Co-registration error against declared sensor/product tolerance.
4. Processing and radiometric consistency.
5. Data quality and bounded uncertainty.
6. Shared comparison key and normalized values.

Spatial-support failure returns not_observable. Missing quality/uncertainty returns insufficient_evidence. Timing, registration, processing or radiometric mismatch returns not_comparable. If all gates pass, same-direction signals are concordant_surface_only and opposite directions discordant_surface_only. Neither is subsurface confirmation. Different physical indices such as NDVI and VV backscatter must not be assigned one shared key.

## Small AOI consequence
A 10 m target against Sentinel-2 10 m native bands has about one resolution element per axis. Sentinel-1 IW GRD effective resolution is coarser than nominal 10 m output pixel spacing. The default three-elements-per-axis screen is an internal conservative heuristic, not a universal published threshold and not calibrated for cavities. Under it these observations return not_observable. Resampling does not add native information.

## Scientific basis
- Sommervold, Gazzea & Arghandeh (2023), DOI 10.3390/rs15030850: SAR-optical registration challenges from geometry, radiometry, resolution and acquisition time.
- Ye et al. (2021), DOI 10.3390/rs13050928: Sentinel-1/Sentinel-2 co-registration methodology.
- Cigna et al. (2024), DOI 10.1080/10095020.2023.2223603: satellite SAR archaeological prospection and heritage monitoring.
- Zhang et al. (2026), DOI 10.3390/rs18010073: optical-SAR fusion methods and modality complementarity.
- Buławka et al. (2026), DOI 10.1002/arp.70053: multitemporal Landsat, Sentinel-1, Sentinel-2 and TanDEM-X with AI for ancient levees/irrigation mapping in central Iraq; not deep cavity detection.

These studies support registration, sensor quality and multisource workflow design. None demonstrates satellite-only detection of a <=100 m2 cavity at 20-25 m depth.

## Tests
Run: python -m unittest tests/test_cross_sensor_comparability.py
Synthetic fixtures test software states only; they are not training labels or performance evidence.

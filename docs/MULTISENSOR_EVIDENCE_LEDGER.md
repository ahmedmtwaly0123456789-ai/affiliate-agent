# Multisensor evidence ledger (metadata alignment only)

## Purpose
The evidence ledger is the first safe integration layer across Sentinel-2 optical, Sentinel-1 backscatter, Sentinel-1 InSAR, DEM and Prithvi contextual embeddings. It validates provenance and records each sensor's distinct evidence role. It does **not** fuse measurements, infer underground features, calculate cavity probabilities or estimate depth.

## Required metadata
Each evidence record must include:
- Unique evidence ID, sensor type and sensor-specific evidence type.
- Source URI, CRS, processing level and acquisition time (except static DEM references).
- WGS84 footprint bounding box.
- Native resolution, effective resolution and pixel spacing as separate fields.
- Resampling history and quality flags.

Dynamic acquisition times must include an explicit timezone and are normalized to UTC. Prithvi embeddings preserve their four (or more) chronological source acquisition times rather than being assigned a fabricated single timestamp. Static DEM references may omit an acquisition timestamp when marked explicitly as static.

Missing effective resolution is not silently replaced with native resolution or pixel spacing. A resampled grid does not gain native detail. The target-footprint screen is geometric only and uses the actual effective-resolution metadata when supplied.

## Sensor roles
| Sensor | Evidence role | Permitted interpretation |
|---|---|---|
| Sentinel-2 | Surface spectral context | Surface reflectance and indices |
| Sentinel-1 GRD | Surface backscatter context | Surface scattering, moisture/roughness/geometry context |
| Sentinel-1 InSAR | Surface displacement/coherence context | Line-of-sight surface change and coherence |
| DEM | Surface topography context | Elevation, slope and regional relief |
| Prithvi | Contextual EO embedding | General Earth-observation representation |

## Evidence dependence and non-independence

Every record receives a sensor-family label and a dependency group. Records from the same sensor family and acquisition event share a group by default. This prevents multiple indices or polarizations from one acquisition from being counted as separate confirmations. Sentinel-1 GRD backscatter and Sentinel-1 InSAR remain distinct measurement roles but share the Sentinel-1 family; agreement between them is not automatically independent corroboration. Different sensor families are not automatically statistically independent either, because rainfall, construction, vegetation and other common surface processes can affect multiple sensors.

Prithvi multi-temporal acquisition timestamps must be unique and chronological. Duplicate timestamps are rejected rather than treated as additional temporal evidence.

## Usage
Provide a JSON manifest containing `target_bbox_wgs84` and an `evidence` array, then run:

```bash
python scripts/multisensor-evidence-ledger.py --input evidence-manifest.json --output evidence-report.json
```

The report records footprint intersection and a conservative target-scale screen for each evidence item. It preserves acquisition times and quality metadata but does not impose an arbitrary time-alignment threshold. Downstream fusion must define and justify temporal windows from the research question and source data.

## Scientific guardrails
- The ledger is not a cavity detector.
- A footprint intersection is not evidence that a target is observable.
- A geometric support pass is not a detection claim.
- Do not sum correlated indices or treat sensors as independent without an explicit dependency model.
- No probability or depth output is available until geographically independent reference labels and external validation exist.

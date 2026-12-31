# Multi-temporal evidence quality screen v1

## Purpose

This module adds a conservative recurrence and sampling-quality summary to the existing quarterly Sentinel-1/2 surface-indicator pipeline. It evaluates target-versus-context robust z-scores already computed by the optical and SAR processors.

## Method

- Requires at least four temporal periods by default.
- Requires a valid target sampling status before using a period's robust z-score.
- Uses an explicitly configurable descriptive threshold (default absolute robust z >= 2).
- Calls a contrast recurrent only when at least three periods show the same signed contrast.
- Reports excluded periods and their reasons rather than silently treating missing values as zero.
- Does not pool optical and radar scores into a probability or composite cavity score.

## Scientific interpretation

A recurring contrast is a repeatable surface observation, not a subsurface detection. Moisture, rainfall, vegetation seasonality, agriculture, construction, orbit geometry, speckle, clouds and processing can create persistent or seasonal patterns. A 1–10 m target can remain sub-pixel for Sentinel-1 and for several Sentinel-2 bands. Finer output spacing does not improve native sensor resolution.

No cavity probability, depth, size, geometry, or confirmation is produced. If sampling is inadequate, the indicator is excluded. Synthetic data are not ground truth.

## Validation still required

Use independently labelled positive and negative sites, geographic holdouts, sensor-specific acquisition geometry checks, and explicit not-observable outcomes. Field/geophysical observations may be used only as independent validation references, not as operational sensors.

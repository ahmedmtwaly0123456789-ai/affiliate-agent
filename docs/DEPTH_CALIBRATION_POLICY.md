# Depth calibration and scientific release policy

The database now distinguishes surface anomaly observations from depth-verified reference evidence.

A reference sample can contribute to depth calibration only when:
- `depth_verified = true`;
- `depth_m` is a measured non-negative value;
- `depth_measurement_method` records how depth was independently measured;
- `depth_source` identifies the independent evidence source;
- the sample is geographically held out from other splits when required.

A candidate site defaults to `depth_validation_status = not_estimable`. It must not receive a numeric depth estimate until a depth model has been calibrated and independently evaluated. A future model release must report depth MAE, RMSE, bias and the number of independent test references. The current satellite-only pipeline cannot create these labels and must never fill them from its own predictions.

This database support is only a schema capability. No verified cavity-depth dataset, depth model, training run or validated depth estimate has been created.

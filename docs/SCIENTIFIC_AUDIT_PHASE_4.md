# Scientific Audit — Phase 4: Unsupervised Multispectral Anomaly Algorithms

## Audit status

This report checks whether the unsupervised methods currently present in the multispectral anomaly module are scientifically appropriate for the claims made. The module explicitly describes itself as a surface-anomaly screen and says its outputs are not cavity detections. This audit preserves that restriction. No production code, hyperparameter or threshold is changed.

## 1. Module and data scope

Repository trace: `scripts/analyze-multispectral-anomalies.py`.

The workflow applies PCA residuals, global Reed-Xiaoli (RX), Isolation Forest, Local Outlier Factor (LOF), One-Class SVM, K-means, DBSCAN and descriptive local Moran's I to the available multispectral context pixels. The Sentinel-2 intake used by this path contains four 10 m spectral bands (B02, B03, B04, B08) plus optional SCL quality information. These are surface-reflectance observations, not hyperspectral measurements and not underground measurements.

## 2. Method-source verification

### Reed-Xiaoli (RX)

Reed and Yu introduced adaptive multi-band CFAR detection for an optical pattern with unknown spectral distribution. The RX statistic is a multivariate background-distance score based on the background mean and covariance. Later hyperspectral anomaly literature uses it as a standard benchmark.

Sources:
- Reed, I.S. & Yu, X. (1990), “Adaptive Multiple-Band CFAR Detection of an Optical Pattern with Unknown Spectral Distribution,” IEEE Transactions on Acoustics, Speech, and Signal Processing 38(10), 1760–1770. DOI: https://doi.org/10.1109/29.60107
- Chang, C.-I. & Chiang, S.-S. (2002), “Anomaly Detection and Classification for Hyperspectral Imagery,” IEEE Transactions on Geoscience and Remote Sensing 40(6), 1314–1325. DOI: https://doi.org/10.1109/TGRS.2002.800280
- Systematic review, “Systematic Review of Anomaly Detection in Hyperspectral Remote Sensing Applications” (2021): https://www.mdpi.com/2076-3417/11/11/4878

Finding: **`supported_but_not_transferable`**. RX is a legitimate spectral-background anomaly statistic, but its presence does not make the output an underground detector. The classical method is designed to identify spectral vectors unusual relative to an estimated image background. It does not infer why a pixel is unusual, whether the cause is natural or anthropogenic, whether it is above or below ground, or its depth. A four-band Sentinel-2 result must not be presented as equivalent to a hyperspectral RX result without validation.

### PCA reconstruction residual

The code reconstructs each standardized sample using the first up-to-three principal components and uses the residual norm as a surface anomaly score. PCA reconstruction-error methods have been studied for hyperspectral anomaly detection, but their behavior depends on background dimensionality, number of retained components, noise, and the spectral variability represented in the training/background set.

Sources:
- Jablonski, J.A., Bihl, T.J. & Bauer, K.W. (2015), “Principal Component Reconstruction Error for Hyperspectral Anomaly Detection,” IEEE Geoscience and Remote Sensing Letters 12(8), 1725–1729. DOI: https://doi.org/10.1109/LGRS.2015.2421813
- Goovaerts, P., Jacquez, G.M. & Marcus, A. (2005), “Geostatistical and local cluster analysis of high resolution hyperspectral imagery for detection of anomalies,” Remote Sensing of Environment. DOI: https://doi.org/10.1016/j.rse.2004.12.021

Finding: **`supported_but_not_transferable`** for generic spectral residual screening; **`engineering_heuristic_unvalidated`** for the current fixed component-selection rule on four-band Sentinel-2. No cited source establishes that retaining exactly three components is optimal for the project's sensor, scene, urban materials or target scale.

### Isolation Forest, LOF and One-Class SVM

These are general-purpose unsupervised or one-class anomaly/novelty methods. Their original papers establish algorithmic approaches to unusual samples, not geophysical interpretation.

Sources:
- Liu, F.T., Ting, K.M. & Zhou, Z.-H. (2008), “Isolation Forest,” IEEE International Conference on Data Mining. DOI: https://doi.org/10.1109/ICDM.2008.17
- Breunig, M.M., Kriegel, H.-P., Ng, R.T. & Sander, J. (2000), “LOF: Identifying Density-Based Local Outliers,” ACM SIGMOD. DOI: https://doi.org/10.1145/335191.335388
- Schölkopf, B. et al. (2001), “Estimating the Support of a High-Dimensional Distribution,” Neural Computation 13(7), 1443–1471. DOI: https://doi.org/10.1162/089976601750264965

Finding: **`supported_but_not_transferable`** for identifying unusual surface spectral vectors. These methods can flag rare roofs, pavement, shadows, vegetation, moisture, construction materials, sensor artefacts and mixed pixels. They do not identify underground causes. Their scores are not mutually calibrated, and the module correctly avoids fusing them into a probability.

### Local Moran's I / LISA

Anselin's LISA framework defines local indicators of spatial association and supports exploratory identification of local clusters and spatial outliers. The repository computes a descriptive local Moran statistic on the RX score grid but does not calculate permutation p-values.

Source:
- Anselin, L. (1995), “Local Indicators of Spatial Association—LISA,” Geographical Analysis 27(2), 93–115. DOI: https://doi.org/10.1111/j.1538-4632.1995.tb00338.x

Finding: **`supported_within_scope`** as a descriptive spatial association statistic. Because the current implementation has no permutation inference or multiple-testing correction, its output must not be described as statistically significant clusters or validated anomalies.

## 3. Hyperparameters and sample floors

Repository defaults include:
- minimum background samples: 30;
- minimum background samples per feature: 5;
- PCA components: up to 3;
- Isolation Forest estimators: 200;
- contamination fraction: heuristic, bounded from 0.01 to 0.05;
- LOF neighbours: up to 20;
- One-Class SVM RBF kernel with `gamma=scale` and heuristic `nu`;
- K-means cluster count: heuristic based on `sqrt(n/50)`, capped at 4;
- DBSCAN epsilon: 1.5 standardized units, with a heuristic minimum-sample count;
- target summary floor: 9 valid native pixels, explicitly not a detection requirement.

Finding: **`engineering_heuristic_unvalidated`** for these defaults as a joint configuration on the project's four-band Sentinel-2 context data. The algorithm papers do not validate these exact values for this sensor, urban Egyptian conditions, a 10×10 m target, or subsurface targets. The software sample floor only permits a computation to run; it does not guarantee stable covariance estimation, statistical power, a controlled false-alarm rate, or target detectability.

## 4. Critical interpretation limits

1. An unsupervised anomaly is a deviation from the chosen background representation, not a geological class.
2. Surface spectral anomalies can be caused by materials, illumination, moisture, vegetation, shadows, construction, atmospheric residuals, cloud-mask errors, mixed pixels and registration differences.
3. The RX background model and all learned unsupervised models are scene/context dependent; an unusual pixel can be an ordinary but rare urban material.
4. The four-band Sentinel-2 input has limited spectral dimensionality. More algorithm names do not create additional physical observations.
5. The module's multiple outputs are correlated because they operate on the same acquisitions and bands. They cannot be counted as independent sensor evidence or majority votes.
6. Clustering labels (K-means/DBSCAN) are arbitrary partitions, not classes such as cavity, metal, water or building.
7. LISA without permutation p-values is descriptive only.
8. No output provides underground depth, cavity probability, metal probability, or proof of a buried feature.

## 5. Audit decision

The algorithms may remain as an exploratory **surface spectral anomaly research module**, provided their present guardrails remain intact. None is approved as a cavity/metal detector. Hyperparameters must not be called calibrated. No fusion of algorithm scores, cavity labels, depth labels or automated training from these anomaly outputs is scientifically approved.

Before any future upgrade:
- benchmark each algorithm on independent positive and negative sites with documented labels and acquisition provenance;
- use geographic holdouts and prevent leakage between nearby patches/scenes;
- report false-positive rate, precision/recall, uncertainty and stability across seasons/material types;
- include null and negative controls, and compare against simple baselines;
- preserve all algorithm-specific scores separately;
- demonstrate transferability from synthetic data to real satellite observations before any synthetic training labels are used;
- maintain the explicit surface-only status until evidence supports a narrower claim.

No production code or hyperparameter was modified in this phase.

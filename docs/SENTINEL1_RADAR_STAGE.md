# Sentinel-1 radar acquisition and analysis

The combined AOI workflow now acquires Sentinel-2 L2A optical reflectance and Sentinel-1 IW GRD dual-polarization VV/VH backscatter using the same Copernicus OAuth client secrets. Sentinel-1 processing requests Gamma0 ellipsoid, orthorectification, and a 5×5 Lee speckle filter. The radar output includes VV, VH, decibel summaries, and VH/VV ratio, with target-versus-context comparisons.

Important: requesting a 10 m output grid does not make Sentinel-1 native resolution 10 m. The target may be smaller than one effective radar resolution cell. All radar outputs are exploratory surface backscatter statistics only; they do not image underground voids or estimate depth. If a selected time window has no matching descending IW dual-polarization acquisition, the Sentinel-1 request may fail and the date range must be expanded.

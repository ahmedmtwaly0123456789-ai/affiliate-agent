"""Pure NumPy pooling for Prithvi/TerraTorch contextual feature tensors."""
import datetime as dt

import numpy as np


def pool_feature_array(array, num_features=192):
    """Spatially/temporally pool common TerraTorch feature tensor layouts."""
    values = np.asarray(array)
    if values.ndim == 2 and values.shape[-1] == num_features:
        pooled = values[0]
    elif values.ndim == 3 and values.shape[-1] == num_features:
        pooled = values[0].mean(axis=0)
    elif values.ndim == 3 and values.shape[1] == num_features:
        pooled = values[0].mean(axis=-1)
    elif values.ndim == 4 and values.shape[1] == num_features:
        pooled = values[0].mean(axis=(1, 2))
    elif values.ndim == 4 and values.shape[-1] == num_features:
        pooled = values[0].mean(axis=(0, 1))
    elif values.ndim == 5 and values.shape[1] == num_features:
        pooled = values[0].mean(axis=(1, 2, 3))
    elif values.ndim == 5 and values.shape[2] == num_features:
        pooled = values[0].mean(axis=(0, 2, 3))
    elif values.ndim == 5 and values.shape[-1] == num_features:
        pooled = values[0].mean(axis=(0, 1, 2))
    else:
        raise ValueError(f"Unsupported TerraTorch feature tensor shape {values.shape}; expected a {num_features}-channel feature axis.")
    pooled = np.asarray(pooled, dtype=np.float32).reshape(-1)
    if pooled.shape[0] != num_features or not np.isfinite(pooled).all():
        raise ValueError("Pooled Prithvi embedding has an invalid shape or non-finite values.")
    return pooled


def build_temporal_coordinates(dates):
    """Return the Prithvi training convention [year, 1-based Julian day]."""
    result = []
    for value in dates:
        date = value if isinstance(value, dt.date) else dt.date.fromisoformat(str(value))
        result.append([int(date.year), int(date.timetuple().tm_yday)])
    return result

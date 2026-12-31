#!/usr/bin/env python3
"""Validate untrusted AOI workflow inputs before any external data request."""
import argparse
import json
import math
import re
import sys
from datetime import date


def finite_number(value, name):
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError):
        raise ValueError(f"{name} must be a finite number.") from None
    if not math.isfinite(number):
        raise ValueError(f"{name} must be a finite number.")
    return number


def validate_aoi_inputs(center_lat, center_lon, side_meters, buffer_meters,
                        start_date, end_date, country_code):
    lat = finite_number(center_lat, "CENTER_LAT")
    lon = finite_number(center_lon, "CENTER_LON")
    side = finite_number(side_meters, "SIDE_METERS")
    buffer = finite_number(buffer_meters, "BUFFER_METERS")
    if not -90 <= lat <= 90 or abs(lat) >= 89.9:
        raise ValueError("CENTER_LAT must be between -89.9 and 89.9 degrees.")
    if not -180 <= lon <= 180:
        raise ValueError("CENTER_LON must be between -180 and 180 degrees.")
    if not 1 <= side <= 10:
        raise ValueError("SIDE_METERS must be between 1 and 10 metres (maximum target area 100 m²).")
    if not 0 <= buffer <= 1000:
        raise ValueError("BUFFER_METERS must be between 0 and 1000 metres.")
    try:
        start = date.fromisoformat(start_date)
        end = date.fromisoformat(end_date)
    except (TypeError, ValueError):
        raise ValueError("START_DATE and END_DATE must use valid YYYY-MM-DD dates.") from None
    if start.isoformat() != start_date or end.isoformat() != end_date:
        raise ValueError("START_DATE and END_DATE must use canonical YYYY-MM-DD format.")
    if start > end:
        raise ValueError("START_DATE must be on or before END_DATE.")
    if not isinstance(country_code, str) or not re.fullmatch(r"[A-Za-z]{2}", country_code):
        raise ValueError("COUNTRY_CODE must be a two-letter ISO country code.")
    half = (side + 2 * buffer) / 2
    lat_delta = half / 111320
    lon_delta = half / (111320 * math.cos(math.radians(lat)))
    if lat - lat_delta < -90 or lat + lat_delta > 90:
        raise ValueError("Buffered AOI crosses a latitude boundary.")
    if lon - lon_delta < -180 or lon + lon_delta > 180:
        raise ValueError("Buffered AOI crosses a longitude boundary.")
    return {
        "center_lat": lat, "center_lon": lon, "side_meters": side,
        "buffer_meters": buffer, "target_area_m2": side * side,
        "start_date": start.isoformat(), "end_date": end.isoformat(),
        "country_code": country_code.upper(), "validation": "passed",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("center-lat", "center-lon", "side-meters", "buffer-meters",
                 "start-date", "end-date", "country-code"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    try:
        result = validate_aoi_inputs(
            args.center_lat, args.center_lon, args.side_meters, args.buffer_meters,
            args.start_date, args.end_date, args.country_code,
        )
    except ValueError as exc:
        print(json.dumps({"validation": "failed", "error": str(exc)}), file=sys.stderr)
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

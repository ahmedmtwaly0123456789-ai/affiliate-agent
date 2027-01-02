#!/usr/bin/env python3
"""Private CORONA and Brown U-2 historical imagery discovery and guarded download."""
import hashlib, json, math, os, re, sys, xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urlencode
import requests
from shapely.geometry import box, shape

CAPS="https://geoserve.cast.uark.edu/geoserver/gwc/service/wms?REQUEST=GetCapabilities&tiled=true"
WMS="https://geoserve.cast.uark.edu/geoserver/corona/wms"
WCS="https://geoserve.cast.uark.edu/geoserver/wcs"
U2_INDEX="https://raw.githubusercontent.com/Brown-University-Library/u2/main/static/geolocated.geojson"
BDR="https://repository.library.brown.edu/api/items/"
TIMEOUT=(15,90)
MAX_DOWNLOADS=20

def targets_from_secret(raw):
    if not raw: raise ValueError("SATELLITE_AOI_CONFIG_JSON_secret_missing")
    try: cfg=json.loads(raw)
    except json.JSONDecodeError: raise ValueError("SATELLITE_AOI_CONFIG_JSON_invalid") from None
    sites=cfg.get("sites")
    if not isinstance(sites,list) or not sites: raise ValueError("sites_missing_or_invalid")
    out=[]
    for si,site in enumerate(sites):
        centers=site.get("patch_centers") or [site.get("center_wgs84")]
        if not isinstance(centers,list) or not centers: raise ValueError("site_centers_missing")
        w=float(site.get("target_width_m",cfg.get("target_width_m",10)))
        h=float(site.get("target_height_m",cfg.get("target_height_m",10)))
        if not (0<w<=30 and 0<h<=30 and w*h<=900):
            raise ValueError("target_area_must_not_exceed_900m2")
        for ci,c in enumerate(centers):
            lat,lon=float(c["latitude"]),float(c["longitude"])
            if not (math.isfinite(lat) and math.isfinite(lon) and -89.9<=lat<=89.9 and -180<=lon<=180):
                raise ValueError("center_outside_supported_wgs84_bounds")
            dy=h/2/111320; dx=w/2/(111320*math.cos(math.radians(lat)))
            out.append({"site_index":si,"center_index":ci,"geom":box(lon-dx,lat-dy,lon+dx,lat+dy)})
    return out

def get(session,url,**kw):
    timeout = kw.pop("timeout", TIMEOUT)
    r=session.get(url,timeout=timeout,**kw); r.raise_for_status(); return r

def verified_tiff_download(session,url,path):
    if not url.startswith("https://"): return False,"non_https_url"
    r=get(session,url,stream=True); data=bytearray()
    for chunk in r.iter_content(1024*1024):
        if chunk:
            data.extend(chunk)
            if len(data)>2_000_000_000: return False,"download_over_2gb_limit"
    if bytes(data[:4]) not in (b"II*\x00",b"MM\x00*",b"II+\x00",b"MM\x00+"):
        return False,"response_not_verified_tiff"
    path.parent.mkdir(parents=True,exist_ok=True); path.write_bytes(data)
    return True,{"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest(),
                 "content_type":r.headers.get("Content-Type","unknown").split(";")[0]}

MAX_INSPECTION_PIXELS = 4_000_000


def inspect_geotiff_metadata(path, target_geom):
    """Inspect WCS TIFF geospatial metadata without claiming native accuracy or eligibility."""
    try:
        import numpy as np
        import rasterio
    except ImportError:
        return {"status": "blocked", "reason": "rasterio_or_numpy_unavailable",
                "scientific_eligibility": "blocked"}
    try:
        with rasterio.open(path) as ds:
            if ds.crs is None or ds.crs.to_epsg() != 4326:
                return {"status": "blocked", "reason": "missing_or_non_wgs84_crs",
                        "scientific_eligibility": "blocked"}
            tr = ds.transform
            if not all(math.isfinite(v) for v in (tr.a, tr.b, tr.c, tr.d, tr.e, tr.f)):
                return {"status": "blocked", "reason": "non_finite_affine_transform",
                        "scientific_eligibility": "blocked"}
            determinant = tr.a * tr.e - tr.b * tr.d
            basis_scale = max(abs(tr.a), abs(tr.b), abs(tr.d), abs(tr.e), 1e-30)
            if abs(determinant) <= 1e-12 * basis_scale * basis_scale:
                return {"status": "blocked", "reason": "degenerate_affine_transform",
                        "scientific_eligibility": "blocked"}
            gcps, _ = ds.gcps
            # RPC/GCP metadata cannot be used by this affine-only pixel-grid
            # calculation. Never treat Rasterio's identity fallback as a real
            # geotransform, even when alternative georeferencing metadata exists.
            if tr == rasterio.Affine.identity():
                return {"status": "blocked", "reason": "missing_affine_georeferencing",
                        "scientific_eligibility": "blocked"}
            if ds.width <= 0 or ds.height <= 0 or ds.count < 1:
                return {"status": "blocked", "reason": "invalid_raster_dimensions",
                        "scientific_eligibility": "blocked"}
            if ds.width * ds.height > MAX_INSPECTION_PIXELS:
                return {"status": "blocked", "reason": "raster_pixel_limit_exceeded",
                        "pixel_limit": MAX_INSPECTION_PIXELS,
                        "raster_pixel_count": int(ds.width * ds.height),
                        "scientific_eligibility": "blocked"}
            values = ds.read(1, masked=True)
            rows, cols = np.indices((ds.height, ds.width))
            xs = tr.a * (cols + 0.5) + tr.b * (rows + 0.5) + tr.c
            ys = tr.d * (cols + 0.5) + tr.e * (rows + 0.5) + tr.f
            minx, miny, maxx, maxy = target_geom.bounds
            inside = ((xs >= minx) & (xs <= maxx) & (ys >= miny) & (ys <= maxy))
            valid = inside & ~np.ma.getmaskarray(values)
            nodata = ds.nodata
            if nodata is not None:
                valid &= values.data != nodata
            target_centres = int(inside.sum())
            valid_centres = int(valid.sum())
            mid_lat = target_geom.centroid.y
            lon_scale = max(0.01, math.cos(math.radians(mid_lat)))
            spacing_lon_m = math.hypot(tr.a * lon_scale, tr.d) * 111320.0
            spacing_lat_m = math.hypot(tr.b * lon_scale, tr.e) * 111320.0
            return {
                "status": "metadata_present_accuracy_unverified",
                "crs": ds.crs.to_string(),
                "width": int(ds.width), "height": int(ds.height),
                "band_count": int(ds.count), "dtype": ds.dtypes[0],
                "affine_transform": {
                    "a": float(tr.a), "b": float(tr.b), "c": float(tr.c),
                    "d": float(tr.d), "e": float(tr.e), "f": float(tr.f)
                },
                "grid_spacing_m_approx": {
                    "longitude_direction": round(spacing_lon_m, 3),
                    "latitude_direction": round(spacing_lat_m, 3)
                },
                "target_grid_pixel_centres": target_centres,
                "target_non_nodata_grid_centres": valid_centres,
                "gcps_present": bool(gcps),
                "rpcs_present": bool(ds.rpcs),
                "orthorectification_verified": False,
                "positional_accuracy_verified": False,
                "native_resolution_verified": False,
                "radiometric_calibration_verified": False,
                "scientific_eligibility": "blocked_pending_independent_geolocation_calibration_and_registration_review"
            }
    except Exception as exc:
        return {"status": "blocked", "reason": safe_failure_code("geotiff_metadata", exc),
                "scientific_eligibility": "blocked"}


def parse_layer_bbox(layer):
    for e in layer:
        tag=e.tag.rsplit("}",1)[-1]; a=e.attrib
        if tag=="LatLonBoundingBox" or (tag=="BoundingBox" and (a.get("SRS")=="EPSG:4326" or a.get("CRS")=="EPSG:4326")):
            keys=("minx","miny","maxx","maxy")
            try:
                b=tuple(float(a[k]) for k in keys)
                if all(map(math.isfinite,b)) and b[0]<b[2] and b[1]<b[3]: return b
            except (KeyError,ValueError): pass
    return None

def parse_gwc_capabilities(content):
    """Parse CAST GeoWebCache TileSet records, which are not WMS Layer records."""
    if isinstance(content, bytes):
        text = content.decode("utf-8-sig", errors="replace")
    else:
        text = str(content)
    layers = {}
    for match in re.findall(r"<TileSet\s*>(.*?)</TileSet\s*>", text, re.DOTALL):
        if "EPSG:4326" not in match:
            continue
        name_match = re.search(r"<Layers>\s*(corona:[^<]+?)\s*</Layers>", match)
        bbox_match = re.search(r"<BoundingBox\b([^>]*)/?>", match)
        if not (name_match and bbox_match):
            continue
        attrs = dict(re.findall(r'([A-Za-z_]+)="([^"]*)"', bbox_match.group(1)))
        if attrs.get("SRS") != "EPSG:4326":
            continue
        try:
            bbox = tuple(float(attrs[k]) for k in ("minx", "miny", "maxx", "maxy"))
        except (KeyError, ValueError):
            continue
        if not (all(map(math.isfinite, bbox)) and bbox[0] < bbox[2] and bbox[1] < bbox[3]):
            continue
        name = name_match.group(1).split(":", 1)[1]
        area = (bbox[2] - bbox[0]) * (bbox[3] - bbox[1])
        if name not in layers or area < layers[name][0]:
            layers[name] = (area, bbox)
    return [(name, value[1]) for name, value in sorted(layers.items())]


def parse_standard_wms_capabilities(content):
    """Fallback for standard WMS Capabilities documents."""
    root = ET.fromstring(content)
    root_name = root.tag.rsplit("}", 1)[-1].lower()
    if root_name not in ("wmt_ms_capabilities", "wms_capabilities"):
        raise ValueError("unexpected_wms_capabilities_document")
    out = []
    for layer in root.iter():
        if layer.tag.rsplit("}", 1)[-1] != "Layer":
            continue
        name = next((e.text for e in layer if e.tag.rsplit("}", 1)[-1] == "Name" and e.text), None)
        bbox = parse_layer_bbox(layer)
        if name and name.startswith("corona:") and bbox:
            out.append((name.split(":", 1)[1], bbox))
    return out


def corona_catalog(session):
    # CAST's GWC index exposes TileSet records; it is distinct from standard
    # WMS Layer records. Some edge/proxy responses are malformed HTML, so try
    # alternate WMS endpoints only if no usable GWC layers are extracted.
    endpoints = [
        (CAPS, None),
        (WMS, {"service": "WMS", "request": "GetCapabilities", "version": "1.1.1"}),
        ("https://geoserve.cast.uark.edu/geoserver/wms",
         {"service": "WMS", "request": "GetCapabilities", "version": "1.1.1"}),
    ]
    last_error = None
    for url, params in endpoints:
        try:
            response = get(session, url, **({"params": params} if params else {}))
            layers = parse_gwc_capabilities(response.content)
            if layers:
                return layers
            try:
                layers = parse_standard_wms_capabilities(response.content)
                if layers:
                    return layers
            except (ET.ParseError, ValueError):
                pass
            last_error = ValueError("no_usable_corona_layers_in_capabilities")
        except (requests.RequestException, ET.ParseError, ValueError) as exc:
            last_error = exc
    if last_error is not None:
        raise last_error
    raise ValueError("wms_capabilities_unavailable")

def corona_pixel_at_point(session,name,lon,lat):
    d=.02
    p={"service":"WMS","version":"1.1.1","request":"GetFeatureInfo","layers":"corona:"+name,
       "query_layers":"corona:"+name,"info_format":"application/json","srs":"EPSG:4326",
       "bbox":f"{lon-d},{lat-d},{lon+d},{lat+d}","width":11,"height":11,"x":5,"y":5,"feature_count":5}
    features=get(session,WMS,params=p,timeout=(10,20)).json().get("features",[])
    return any((f.get("properties") or {}).get("GRAY_INDEX",0) not in (0,None) for f in features)


def corona_layer_has_pixels(name, lon, lat, headers):
    # Each worker owns its Session; do not share mutable requests.Session state across threads.
    with requests.Session() as local:
        local.headers.update(headers)
        try:
            return name, corona_pixel_at_point(local, name, lon, lat), None
        except Exception as exc:
            return name, None, safe_failure_code("corona_featureinfo", exc)


def pass_frames(pass_name, all_layer_names):
    if pass_name.endswith("Fore"):
        prefix, frame_tag = pass_name[:-4], "df"
    elif pass_name.endswith("Aft"):
        prefix, frame_tag = pass_name[:-3], "da"
    else:
        return []
    return sorted(name for name in all_layer_names if name.startswith(prefix + frame_tag))

def parse_wcs_axis_labels(content):
    """Read axis labels from a WCS 2.0.1 DescribeCoverage response."""
    root = ET.fromstring(content)
    for element in root.iter():
        if element.tag.rsplit("}", 1)[-1] in ("Envelope", "EnvelopeWithTimePeriod"):
            labels = element.attrib.get("axisLabels", "").split()
            normalized = {label.lower(): label for label in labels}
            lat = next((label for key, label in normalized.items()
                        if key in ("lat", "latitude") or key.startswith("lat_")), None)
            lon = next((label for key, label in normalized.items()
                        if key in ("long", "longitude", "lon") or key.startswith(("long_", "lon_"))), None)
            if lat and lon and lat != lon:
                return lat, lon
    raise ValueError("wcs_lat_lon_axis_labels_unavailable")


def wcs_bounded_coverage_params(session, frame_name, target_geom):
    """Describe a coverage first, then request a small buffered geographic subset."""
    coverage_id = "corona__" + frame_name
    described = get(session, WCS, params={
        "service": "WCS", "version": "2.0.1", "request": "DescribeCoverage",
        "coverageId": coverage_id
    }).content
    lat_axis, lon_axis = parse_wcs_axis_labels(described)
    minx, miny, maxx, maxy = target_geom.bounds
    # A 500 m context buffer helps retain nearby registration features; it is
    # a browse subset only and does not change target dimensions or eligibility.
    lat_buffer = 500.0 / 111320.0
    mid_lat = (miny + maxy) / 2.0
    lon_buffer = 500.0 / (111320.0 * max(0.01, math.cos(math.radians(mid_lat))))
    min_lat, max_lat = max(-89.9, miny - lat_buffer), min(89.9, maxy + lat_buffer)
    min_lon, max_lon = max(-180.0, minx - lon_buffer), min(180.0, maxx + lon_buffer)
    return {
        "service": "WCS", "version": "2.0.1", "request": "GetCoverage",
        "coverageId": coverage_id, "format": "image/tiff",
        "subset": [f"{lat_axis}({min_lat:.8f},{max_lat:.8f})",
                   f"{lon_axis}({min_lon:.8f},{max_lon:.8f})"]
    }


def run_corona(session,targets,outdir,state=None):
    state = state if state is not None else {"confirmed": [], "downloads": []}
    confirmed_frames = state["confirmed"]
    downloaded = state["downloads"]
    layers = corona_catalog(session)
    by_name = dict(layers)
    layer_names = set(by_name)
    pass_candidates = []
    for target_index, target in enumerate(targets):
        lon, lat = target["geom"].centroid.x, target["geom"].centroid.y
        for name, bbox in layers:
            if not (name.endswith("Fore") or name.endswith("Aft")):
                continue
            if bbox[1] <= -89 and bbox[3] >= 89:
                continue
            if box(*bbox).intersects(target["geom"]):
                pass_candidates.append((target_index, name, lon, lat))
    # Deduplicate the same pass/target before querying the live image service.
    pass_candidates = list(dict.fromkeys(pass_candidates))
    pass_confirmed = []
    pass_errors = 0
    headers = dict(session.headers)
    with ThreadPoolExecutor(max_workers=12) as pool:
        futures = {pool.submit(corona_layer_has_pixels, name, lon, lat, headers): (target_index, name, lon, lat)
                   for target_index, name, lon, lat in pass_candidates}
        for future in as_completed(futures):
            target_index, name, lon, lat = futures[future]
            _, has_pixels, error = future.result()
            if error:
                pass_errors += 1
            elif has_pixels:
                pass_confirmed.append((target_index, name, lon, lat))
    frame_candidates = []
    for target_index, pass_name, lon, lat in pass_confirmed:
        for frame_name in pass_frames(pass_name, layer_names):
            frame_candidates.append((target_index, pass_name, frame_name, lon, lat))
    frame_candidates = list(dict.fromkeys(frame_candidates))
    frame_errors = 0
    frame_confirmed = []
    with ThreadPoolExecutor(max_workers=12) as pool:
        futures = {pool.submit(corona_layer_has_pixels, frame_name, lon, lat, headers):
                   (target_index, pass_name, frame_name, lon, lat)
                   for target_index, pass_name, frame_name, lon, lat in frame_candidates}
        for future in as_completed(futures):
            target_index, pass_name, frame_name, lon, lat = futures[future]
            _, has_pixels, error = future.result()
            if error:
                frame_errors += 1
            elif has_pixels:
                frame_confirmed.append((target_index, pass_name, frame_name))
    for target_index, pass_name, frame_name in sorted(frame_confirmed):
        rec = {"layer_id": frame_name, "pass_id": pass_name, "target_index": target_index,
               "historical_period": "1960-1972",
               "coverage_status": "nonzero_gray_index_confirmed_at_target_center",
               "download_status": "not_attempted"}
        confirmed_frames.append(rec)
        if len(downloaded) >= MAX_DOWNLOADS:
            rec["download_status"] = "download_limit_reached"
            continue
        try:
            q = wcs_bounded_coverage_params(session, frame_name, targets[target_index]["geom"])
            safe_frame = re.sub(r"[^A-Za-z0-9_.-]", "_", frame_name)
            output_name = f"{safe_frame}__target_{target_index:03d}.tif"
            output_path = outdir / "corona" / output_name
            ok, info = verified_tiff_download(session, WCS + "?" + urlencode(q, doseq=True), output_path)
            rec["download_status"] = "downloaded_tiff" if ok else "rejected"
            rec["download_info"] = info
            if ok:
                rec["artifact_relative_path"] = f"corona/{output_name}"
                rec["geospatial_metadata"] = inspect_geotiff_metadata(output_path, targets[target_index]["geom"])
                downloaded.append(rec)
        except Exception as exc:
            rec["download_status"] = "download_failed"
            rec["download_error_code"] = safe_failure_code("corona_wcs_download", exc)
    return {"catalogue_layer_count": len(layers), "candidate_pass_count": len(pass_candidates),
            "pass_pixel_confirmed_count": len(pass_confirmed),
            "frame_candidate_count": len(frame_candidates),
            "pixel_confirmed_count": len(frame_confirmed),
            "featureinfo_error_count": pass_errors + frame_errors,
            "confirmed_passes": [{"pass_id": p, "target_index": i} for i, p, _, _ in pass_confirmed],
            "confirmed": confirmed_frames, "downloads": downloaded}

def run_u2(session,targets,outdir,state=None):
    state = state if state is not None else {"confirmed": [], "downloads": [], "footprint_intersection_count": 0}
    confirmed = state["confirmed"]; downloaded = state["downloads"]
    fc=get(session,U2_INDEX).json(); overlaps=0
    for f in fc.get("features",[]):
        if not f.get("geometry"):
            continue
        try:
            footprint = shape(f["geometry"])
            if footprint.is_empty or not footprint.is_valid:
                continue
        except (TypeError, ValueError, KeyError):
            continue
        if not any(footprint.intersects(t["geom"]) for t in targets):
            continue
        overlaps+=1; p=f.get("properties") or {}; pid=p.get("pid")
        rec={"frame_id":p.get("Frame"),"canister":p.get("Canister"),"pid":pid,
             "historical_period":"1959","coverage_status":"published_geolocated_footprint_intersects_target",
             "download_status":"metadata_only"}
        if not isinstance(pid,str) or not re.fullmatch(r"bdr:[A-Za-z0-9]+",pid):
            rec["download_status"]="missing_public_pid"; confirmed.append(rec); continue
        try: item=get(session,BDR+pid.split(":",1)[1]+"/").json()
        except requests.RequestException: rec["download_status"]="bdr_metadata_unavailable"; confirmed.append(rec); continue
        links=item.get("links") or {}; ds=links.get("content_datastreams") or item.get("content_datastreams") or {}
        href=ds.get("highres") or ds.get("original")
        kind=item.get("object_type") or item.get("rel_object_type_ssi")
        if href and kind=="image" and len(downloaded)<MAX_DOWNLOADS:
            try:
                ok,info=verified_tiff_download(session,href,outdir/"u2"/(pid.replace(":","_")+".tif"))
                rec["download_status"]="downloaded_tiff" if ok else "rejected"; rec["download_info"]=info
                if ok: downloaded.append(rec)
            except requests.RequestException: rec["download_status"]="download_failed"
        else: rec["download_status"]="no_public_highres_datastream"
        rec["public_item_metadata_resolved"]=bool(item.get("pid")); confirmed.append(rec)
    state["footprint_intersection_count"] = overlaps
    return {"published_geolocated_frame_count":len(fc.get("features",[])),"footprint_intersection_count":overlaps,
            "confirmed":confirmed,"downloads":downloaded}

def safe_failure_code(source, exc):
    """Return a non-sensitive diagnostic code; never include URLs, coordinates or response bodies."""
    if isinstance(exc, (requests.exceptions.JSONDecodeError, json.JSONDecodeError, UnicodeDecodeError)):
        return source.lower()+"_json_parse_error"
    if isinstance(exc, requests.Timeout):
        return source.lower()+"_network_timeout"
    if isinstance(exc, requests.HTTPError):
        return source.lower()+"_http_error"
    if isinstance(exc, requests.RequestException):
        return source.lower()+"_network_error"
    if isinstance(exc, ET.ParseError):
        return source.lower()+"_xml_parse_error"
    if isinstance(exc, (KeyError, TypeError, AttributeError)):
        return source.lower()+"_response_schema_error"
    if isinstance(exc, ValueError):
        return source.lower()+"_invalid_response"
    return source.lower()+"_unexpected_"+type(exc).__name__.lower()


def main():
    stage = "configuration"
    out = Path(os.environ.get("HISTORICAL_OUTPUT_DIR", "historical-imagery"))
    try:
        targets = targets_from_secret(os.environ.get("SATELLITE_AOI_CONFIG_JSON", ""))
        s = requests.Session()
        s.headers.update({"User-Agent": "Satellite-Research-Historical-Intake/1.0"})
        corona_state = {"confirmed": [], "downloads": []}
        stage = "corona_cast"
        try:
            corona = run_corona(s, targets, out, state=corona_state)
            corona["status"] = "partial" if corona.get("featureinfo_error_count", 0) else "completed"
        except Exception as exc:
            corona = {"status": "failed", "error_code": safe_failure_code("corona_cast", exc),
                      "confirmed": corona_state["confirmed"], "downloads": corona_state["downloads"],
                      "pixel_confirmed_count": len(corona_state["confirmed"])}
        u2_state = {"confirmed": [], "downloads": [], "footprint_intersection_count": 0}
        stage = "brown_u2"
        try:
            u2 = run_u2(s, targets, out, state=u2_state)
            u2["status"] = "completed"
        except Exception as exc:
            u2 = {"status": "failed", "error_code": safe_failure_code("brown_u2", exc),
                  "confirmed": u2_state["confirmed"], "downloads": u2_state["downloads"],
                  "footprint_intersection_count": u2_state["footprint_intersection_count"]}
        out.mkdir(parents=True, exist_ok=True)
        downloaded_count = len(corona.get("downloads", [])) + len(u2.get("downloads", []))
        sources_ok = corona["status"] == "completed" and u2["status"] == "completed"
        report = {"schema_version": "1.1", "status": "completed" if sources_ok else "partial",
          "classification": "historical_imagery_only",
          "sources": {"CORONA_CAST": corona, "Brown_U2": u2},
          "downloaded_file_count": downloaded_count,
          "separation_policy": "Historical images are excluded from modern sensor tables and current training releases.",
          "limitations": ["CORONA requires non-zero GetFeatureInfo pixels; WCS downloads are bounded to a 500 m context subset after DescribeCoverage axis discovery.",
          "Downloaded WCS TIFFs receive a metadata-only CRS/affine/grid inspection; positional accuracy, orthorectification, native source resolution, calibration, and registration remain unverified and all historical TIFFs remain blocked from training and scientific eligibility.",
          "U-2 requires an actual published geolocated image-footprint intersection, not a flight path or nearby site point.",
          "TIFF signature alone does not establish orthorectification, positional accuracy, calibration, or native-pixel eligibility.",
          "CORONA CAST notes original NITF/RPC products may be unorthorectified; WCS TIFF is not assumed to be the original master.",
          "Historical imagery is not evidence of present-day subsurface conditions or depth."]}
        report_path = out / "historical-imagery-report.json"
        report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        print(json.dumps({"status": report["status"], "target_count": len(targets),
          "corona_pixel_confirmed": corona.get("pixel_confirmed_count", 0),
          "u2_geolocated_intersections": u2.get("footprint_intersection_count", 0),
          "downloaded_file_count": downloaded_count, "coordinates_written_to_logs": False,
          "report_path": str(report_path)}))
        return 0 if sources_ok else 1
    except Exception as exc:
        msg = str(exc)
        allowed = ("SATELLITE_AOI_CONFIG_JSON_secret_missing", "SATELLITE_AOI_CONFIG_JSON_invalid",
          "sites_missing_or_invalid", "site_centers_missing", "target_dimensions_must_remain_at_most_10m", "target_area_must_not_exceed_900m2",
          "center_outside_supported_wgs84_bounds")
        code = msg if msg in allowed else safe_failure_code(stage, exc)
        print(json.dumps({"status": "failed", "stage": stage, "error_code": code,
          "coordinates_written_to_logs": False}), file=sys.stderr)
        return 2

if __name__=="__main__": raise SystemExit(main())

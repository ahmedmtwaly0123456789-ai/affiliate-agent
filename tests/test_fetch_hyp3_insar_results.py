import importlib.util
import pathlib
import tempfile
import unittest
import zipfile

import numpy as np
import rasterio
from rasterio.transform import from_origin

ROOT = pathlib.Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "fetch_hyp3_insar_results", ROOT / "scripts" / "fetch-hyp3-insar-results.py"
)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def make_product_zip(directory):
    directory = pathlib.Path(directory)
    tif = directory / "product_corr.tif"
    with rasterio.open(
        tif, "w", driver="GTiff", height=2, width=2, count=1,
        dtype="float32", crs="EPSG:32636",
        transform=from_origin(500000, 1000, 40, 40), nodata=-9999
    ) as dst:
        dst.write(np.array([[0.05, 0.2], [0.8, 0.0]], dtype=np.float32), 1)
    meta = directory / "product.txt"
    meta.write_text("Resolution of output (m) 80\n", encoding="utf-8")
    archive = directory / "product.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.write(tif, "product_corr.tif")
        z.write(meta, "product.txt")
    return archive


class FakeJob:
    status_code = "SUCCEEDED"
    files = [{"filename": "product.zip"}]

    def __init__(self, archive=None, status="SUCCEEDED", expired=False):
        self.archive = archive
        self.status_code = status
        self.is_expired = expired
        self.download_calls = 0

    def expired(self):
        return self.is_expired

    def download_files(self, location, create=True):
        self.download_calls += 1
        target = pathlib.Path(location)
        if create:
            target.mkdir(parents=True, exist_ok=True)
        output = target / "product.zip"
        output.write_bytes(pathlib.Path(self.archive).read_bytes())
        return [output]


class FakeClient:
    def __init__(self, job):
        self.job = job
        self.requested = []

    def get_job_by_id(self, job_id):
        self.requested.append(job_id)
        return self.job


class Hyp3ResultsTests(unittest.TestCase):
    def test_classifies_documented_product_suffixes_without_conflating_phase_and_displacement(self):
        phase = module.classify_product_raster("sample_unw_phase.tif")
        los = module.classify_product_raster("sample_los_disp.tif")
        coherence = module.classify_product_raster("sample_corr.tif")
        self.assertEqual(phase["product_role"], "unwrapped_interferometric_phase")
        self.assertEqual(phase["units"], "radian")
        self.assertEqual(los["product_role"], "line_of_sight_displacement")
        self.assertEqual(los["units"], "meter")
        self.assertIn("positive toward sensor", los["sign_convention"])
        self.assertEqual(coherence["product_role"], "normalized_coherence")

    def test_extracts_reference_and_secondary_times_only_from_hyp3_metadata(self):
        with tempfile.TemporaryDirectory() as temp:
            metadata = pathlib.Path(temp) / "pair.txt"
            metadata.write_text(
                "Reference Granule: S1_136231_IW2_20200604T022312_VV_7C85-BURST\n"
                "Secondary Granule: S1_136231_IW2_20200616T022313_VV_5D11-BURST\n",
                encoding="utf-8"
            )
            pair = module.parse_pair_metadata([metadata])
        self.assertEqual(pair["reference_acquisition_timestamps_utc"], ["2020-06-04T02:23:12Z"])
        self.assertEqual(pair["secondary_acquisition_timestamps_utc"], ["2020-06-16T02:23:13Z"])
        self.assertNotEqual(pair["reference_acquisition_timestamps_utc"], pair["secondary_acquisition_timestamps_utc"])

    def test_extracts_reference_point_and_orbit_metadata(self):
        with tempfile.TemporaryDirectory() as temp:
            metadata = pathlib.Path(temp) / "pair.txt"
            metadata.write_text(
                "Reference Granule: S1A_IW_SLC__1SDV_20200116T032559_20200116T032627_030820_038928_F5DC\n"
                "Secondary Granule: S1B_IW_SLC__1SDV_20200128T032559_20200128T032627_030995_038F51_7D4F\n"
                "Reference Pass Direction: ASCENDING\n"
                "Secondary Pass Direction: ASCENDING\n"
                "Reference Orbit Number: 30741\n"
                "Secondary Orbit Number: 31091\n"
                "X coordinate of the reference point in the map projection: 589307.6248\n"
                "Y coordinate of the reference point in the map projection: 4112453.3223\n"
                "Latitude of the reference point (WGS84): 37.1542125\n"
                "Longitude of the reference point (WGS84): 40.00574707\n",
                encoding="utf-8"
            )
            pair = module.parse_pair_metadata([metadata])
        self.assertAlmostEqual(pair["reference_point"]["x_projected_m"], 589307.6248)
        self.assertAlmostEqual(pair["reference_point"]["y_projected_m"], 4112453.3223)
        self.assertEqual(pair["orbit_metadata"]["reference_pass_direction"], "ASCENDING")
        self.assertEqual(pair["orbit_metadata"]["secondary_orbit_number"], 31091)

    def test_requires_download_confirmation_and_token(self):
        with self.assertRaisesRegex(ValueError, "Explicit download"):
            module.fetch("job-1", "token")
        with self.assertRaisesRegex(ValueError, "EARTHDATA_TOKEN"):
            module.fetch("job-1", None, confirm_download=True)

    def test_pending_job_is_not_downloaded(self):
        job = FakeJob(status="RUNNING")
        client = FakeClient(job)
        result = module.fetch("job-1", "token", True, client_factory=lambda token: client)
        self.assertEqual(result["status"], "job_not_complete")
        self.assertFalse(result["download_performed"])
        self.assertEqual(job.download_calls, 0)

    def test_failed_job_is_not_downloaded(self):
        job = FakeJob(status="FAILED")
        client = FakeClient(job)
        result = module.fetch("job-1", "token", True, client_factory=lambda token: client)
        self.assertEqual(result["status"], "job_failed")
        self.assertEqual(job.download_calls, 0)

    def test_expired_job_is_not_downloaded(self):
        job = FakeJob(expired=True)
        client = FakeClient(job)
        result = module.fetch("job-1", "token", True, client_factory=lambda token: client)
        self.assertEqual(result["status"], "product_expired")
        self.assertEqual(job.download_calls, 0)

    def test_success_downloads_and_summarizes_coherence_without_depth_claim(self):
        with tempfile.TemporaryDirectory() as temp:
            archive = make_product_zip(temp)
            job = FakeJob(archive=archive)
            client = FakeClient(job)
            result = module.fetch(
                "job-1", "secret-token", True, 10,
                output_dir=str(pathlib.Path(temp) / "out"),
                client_factory=lambda token: client
            )
            self.assertEqual(result["status"], "downloaded_and_summarized")
            summary = result["product_summary"]
            self.assertEqual(summary["effective_resolution_m"], 80)
            self.assertEqual(summary["target_observability"], "not_observable_at_target_scale")
            self.assertEqual(summary["raster_count"], 1)
            raster = summary["rasters"][0]
            self.assertEqual(raster["pixel_spacing_m"], [40, 40])
            self.assertEqual(raster["product_role"], "normalized_coherence")
            self.assertAlmostEqual(raster["coherence_fraction_below_0_1"], 0.5)
            self.assertIn("do not image underground cavities", summary["interpretation"])
            self.assertNotIn("secret-token", str(result))

    def test_target_and_context_aoi_are_reprojected_and_small_target_stats_suppressed(self):
        with tempfile.TemporaryDirectory() as temp:
            archive = make_product_zip(temp)
            extracted = module.safe_extract(archive, pathlib.Path(temp) / "extract")
            tif = next(path for path in extracted if path.endswith(".tif"))
            # WGS84 geometry covering the UTM raster; the transform is exercised by the analyzer.
            bbox = [32.99, 0.0, 33.01, 0.02]
            result = module.summarize_raster(
                tif, target_bbox=bbox, context_bbox=bbox,
                effective_resolution_m=80, target_side_m=10
            )
            self.assertEqual(result["target_aoi"]["raster_pixel_count"], 4)
            self.assertEqual(result["target_aoi"]["valid_pixel_count"], 4)
            self.assertEqual(result["target_aoi"]["observability"], "not_observable_at_target_scale")
            self.assertIsNone(result["target_aoi"]["statistics"])
            self.assertEqual(result["context_aoi"]["valid_pixel_count"], 4)

    def test_target_aoi_outside_raster_is_not_observable(self):
        with tempfile.TemporaryDirectory() as temp:
            archive = make_product_zip(temp)
            extracted = module.safe_extract(archive, pathlib.Path(temp) / "extract")
            tif = next(path for path in extracted if path.endswith(".tif"))
            result = module.summarize_raster(
                tif, target_bbox=[34.0, 0.0, 34.01, 0.01],
                effective_resolution_m=80, target_side_m=10
            )
            self.assertEqual(result["target_aoi"]["raster_pixel_count"], 0)
            self.assertEqual(result["target_aoi"]["valid_pixel_count"], 0)
            self.assertIsNone(result["target_aoi"]["statistics"])

    def test_archive_path_traversal_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            archive = pathlib.Path(temp) / "unsafe.zip"
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr("../outside.txt", "unsafe")
            with self.assertRaisesRegex(ValueError, "Unsafe path"):
                module.safe_extract(archive, pathlib.Path(temp) / "extract")


if __name__ == "__main__":
    unittest.main()

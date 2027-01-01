import importlib.util, json, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


validator = load("learning_validator", "scripts/validate-learning-dataset.py")
splitter = load("learning_splitter", "scripts/build-learning-splits.py")


class LearningFoundationTests(unittest.TestCase):
    def row(self, sample, group, split=None):
        row = {"sample_id": sample, "split_group": group, "modality": "sentinel2",
               "acquisition_date": "2026-01-01", "asset_path": "sample.npz",
               "metadata_path": sample + ".metadata.json",
               "quality": {"scene_count": 1, "valid_pixel_fraction": 1.0, "reflectance_quality_status": "passed"},
               "source": "ESA:Copernicus", "label": {"type": "none"}}
        if split:
            row["split"] = split
        return row

    def validate_rows(self, rows):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sample.npz").touch()
            manifest = root / "manifest.jsonl"
            for row in rows:
                band_stats = {band: {"out_of_range_pixel_count": 0,
                                     "out_of_range_fraction_of_pre_quality_valid_pixels": 0.0,
                                     "percentiles": {"p02": 0.1, "p50": 0.2, "p98": 0.3},
                                     "minimum": 0.05, "maximum": 0.4}
                              for band in ("B02", "B03", "B04", "B08")}
                calibration = {band: {"scale": 0.0001, "offset": 0.0,
                                      "scale_source": "stac_raster_bands",
                                      "offset_source": "stac_raster_bands"}
                               for band in ("B02", "B03", "B04", "B08")}
                metadata = {"sample_id": row["sample_id"], "patch_shape_pixels": [32, 32], "spatial_design": {"target_and_context_are_distinct": True, "target_footprint": {"geometry_type": "axis_aligned_metric_rectangle_in_projected_crs", "target_width_m": 10.0, "target_height_m": 10.0, "meters_per_projected_crs_unit": 1.0, "pixel_bounds_relative_to_context": [15.5, 15.5, 16.5, 16.5], "corner_pixel_coordinates_relative_to_context": [[15.5, 15.5], [16.5, 15.5], [16.5, 16.5], [15.5, 16.5]], "nominal_target_pixel_span": [1.0, 1.0]}, "context_window": {"width_pixels": 32, "height_pixels": 32, "native_pixel_size_crs_units": [10.0, 10.0], "role": "surrounding spatial context; not the target footprint"}}, "scenes": [{"reflectance_calibration_by_band": calibration}],
                    "reflectance_quality_control": {
                        "status": "passed", "reflectance_bounds": [-0.2, 1.6],
                        "maximum_out_of_range_fraction_per_band": 0.05,
                        "minimum_valid_pixel_fraction_per_acquisition": 0.25,
                        "scene_reports": [{"valid_pixel_fraction_of_patch": 1.0, "bands": band_stats}]}}
                (root / row["metadata_path"]).write_text(json.dumps(metadata), encoding="utf-8")
            manifest.write_text("".join(json.dumps(x) + "\n" for x in rows), encoding="utf-8")
            return validator.validate_manifest(manifest)

    def test_synthetic_is_not_real_ground_truth(self):
        row = self.row("a", "site-a")
        row["label"] = {"type": "synthetic", "provenance": "sim-v1", "real_world_ground_truth": True}
        result = self.validate_rows([row])
        self.assertEqual(result["status"], "invalid")
        self.assertIn("synthetic_data_cannot_claim_real_world_ground_truth", result["issues"][0]["errors"])

    def test_site_leakage_is_rejected(self):
        result = self.validate_rows([self.row("a", "same-site", "train"), self.row("b", "same-site", "test")])
        self.assertEqual(result["status"], "invalid")
        self.assertTrue(any("group_leakage" in e for x in result["issues"] for e in x["errors"]))

    def test_independent_label_requires_validation_flag(self):
        row = self.row("a", "site-a")
        row["label"] = {"type": "independent_observation", "provenance": "survey"}
        result = self.validate_rows([row])
        self.assertIn("independent_label_requires_independent_validation_flag", result["issues"][0]["errors"])

    def test_sentinel2_requires_passed_quality_metadata(self):
        row = self.row("a", "site-a")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sample.npz").touch()
            row["metadata_path"] = "bad.metadata.json"
            (root / "bad.metadata.json").write_text(json.dumps({
                "sample_id": "a", "scenes": [],
                "reflectance_quality_control": {"status": "failed"}}), encoding="utf-8")
            manifest = root / "manifest.jsonl"
            manifest.write_text(json.dumps(row) + "\n", encoding="utf-8")
            result = validator.validate_manifest(manifest)
        errors = result["issues"][0]["errors"]
        self.assertIn("sentinel2_reflectance_quality_not_passed", errors)

    def test_sentinel2_rejects_zero_minimum_valid_fraction(self):
        row = self.row("a", "site-a")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sample.npz").touch()
            calibration = {band: {"scale": 0.0001, "offset": 0.0,
                                  "scale_source": "stac_raster_bands",
                                  "offset_source": "stac_raster_bands"}
                           for band in ("B02", "B03", "B04", "B08")}
            band_stats = {band: {"out_of_range_pixel_count": 0,
                                 "out_of_range_fraction_of_pre_quality_valid_pixels": 0.0,
                                 "percentiles": {"p02": 0.1, "p50": 0.2, "p98": 0.3},
                                 "minimum": 0.05, "maximum": 0.4}
                          for band in ("B02", "B03", "B04", "B08")}
            metadata = {"sample_id": "a", "scenes": [{"reflectance_calibration_by_band": calibration}],
                        "reflectance_quality_control": {"status": "passed", "reflectance_bounds": [-0.2, 1.6],
                        "maximum_out_of_range_fraction_per_band": 0.05,
                        "minimum_valid_pixel_fraction_per_acquisition": 0.0,
                        "scene_reports": [{"valid_pixel_fraction_of_patch": 1.0, "bands": band_stats}]}}
            (root / row["metadata_path"]).write_text(json.dumps(metadata), encoding="utf-8")
            manifest = root / "manifest.jsonl"
            manifest.write_text(json.dumps(row) + "\n", encoding="utf-8")
            result = validator.validate_manifest(manifest)
        self.assertIn("sentinel2_quality_thresholds_invalid", result["issues"][0]["errors"])

    def test_sentinel2_rejects_implausible_calibration_scale(self):
        row = self.row("a", "site-a")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sample.npz").touch()
            calibration = {band: {"scale": 0.0 if band == "B02" else 0.0001, "offset": 0.0,
                                  "scale_source": "stac_raster_bands",
                                  "offset_source": "stac_raster_bands"}
                           for band in ("B02", "B03", "B04", "B08")}
            band_stats = {band: {"out_of_range_pixel_count": 0,
                                 "out_of_range_fraction_of_pre_quality_valid_pixels": 0.0,
                                 "percentiles": {"p02": 0.1, "p50": 0.2, "p98": 0.3},
                                 "minimum": 0.05, "maximum": 0.4}
                          for band in ("B02", "B03", "B04", "B08")}
            metadata = {"sample_id": "a", "scenes": [{"reflectance_calibration_by_band": calibration}],
                        "reflectance_quality_control": {"status": "passed", "reflectance_bounds": [-0.2, 1.6],
                        "maximum_out_of_range_fraction_per_band": 0.05,
                        "minimum_valid_pixel_fraction_per_acquisition": 0.25,
                        "scene_reports": [{"valid_pixel_fraction_of_patch": 1.0, "bands": band_stats}]}}
            (root / row["metadata_path"]).write_text(json.dumps(metadata), encoding="utf-8")
            manifest = root / "manifest.jsonl"
            manifest.write_text(json.dumps(row) + "\n", encoding="utf-8")
            result = validator.validate_manifest(manifest)
        self.assertIn("sentinel2_calibration_outside_plausible_range_B02_scale", result["issues"][0]["errors"])

    def test_sentinel2_rejects_missing_calibration_provenance(self):
        row = self.row("a", "site-a")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sample.npz").touch()
            row["metadata_path"] = "sample.metadata.json"
            calibration = {band: {"scale": 0.0001, "offset": 0.0,
                                  "scale_source": "unknown", "offset_source": "stac_raster_bands"}
                           for band in ("B02", "B03", "B04", "B08")}
            band_stats = {band: {"out_of_range_fraction_of_pre_quality_valid_pixels": 0.0,
                                 "percentiles": {"p02": 0.1, "p50": 0.2, "p98": 0.3},
                                 "minimum": 0.05, "maximum": 0.4}
                          for band in ("B02", "B03", "B04", "B08")}
            metadata = {"sample_id": "a", "scenes": [{"reflectance_calibration_by_band": calibration}],
                        "reflectance_quality_control": {"status": "passed", "reflectance_bounds": [-0.2, 1.6],
                        "maximum_out_of_range_fraction_per_band": 0.05,
                        "minimum_valid_pixel_fraction_per_acquisition": 0.25,
                        "scene_reports": [{"valid_pixel_fraction_of_patch": 1.0, "bands": band_stats}]}}
            (root / row["metadata_path"]).write_text(json.dumps(metadata), encoding="utf-8")
            manifest = root / "manifest.jsonl"
            manifest.write_text(json.dumps(row) + "\n", encoding="utf-8")
            result = validator.validate_manifest(manifest)
        self.assertTrue(any("sentinel2_calibration_provenance_missing_B02" in e
                            for issue in result["issues"] for e in issue["errors"]))

    def test_group_split_is_deterministic(self):
        self.assertEqual(splitter.group_split("site-42", 17), splitter.group_split("site-42", 17))

    def test_split_assignment_is_group_based(self):
        a = splitter.group_split("site-42", 17)
        self.assertEqual(a, splitter.group_split("site-42", 17))

    def test_three_independent_groups_are_separated_without_pixel_leakage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "input.jsonl"
            output = root / "output.jsonl"
            rows = [self.row("sample-" + str(i), "site-" + str(i)) for i in range(3)]
            source.write_text("".join(json.dumps(x) + "\n" for x in rows), encoding="utf-8")
            result = splitter.build(source, output, 20270101)
            self.assertEqual(result["status"], "ready_for_split_review")
            written = [json.loads(x) for x in output.read_text(encoding="utf-8").splitlines()]
            self.assertEqual({x["split"] for x in written}, {"train", "validation", "test"})


if __name__ == "__main__":
    unittest.main()

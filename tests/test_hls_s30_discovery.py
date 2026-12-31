import datetime as dt
import importlib.util
import pathlib
import unittest

path = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "discover-hls-s30.py"
spec = importlib.util.spec_from_file_location("discover_hls_s30", path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

BBOX = [-101.0, 35.0, -100.9, 35.1]


def item(date, tile="T13SDV", cloud=10, bbox=None, missing=()):
    day = dt.date.fromisoformat(date).strftime("%Y%j")
    product = f"HLS.S30.{tile}.{day}T175739.v2.0"
    assets = {
        key: {"href": f"https://data.lpdaac.earthdatacloud.nasa.gov/lp-prod-protected/{product}/{product}.{key}.tif"}
        for key in module.REQUIRED_ASSETS
    }
    for key in missing:
        assets.pop(key, None)
    return {
        "id": product,
        "bbox": bbox or BBOX,
        "properties": {
            "datetime": date + "T17:57:39Z",
            "eo:cloud_cover": cloud
        },
        "assets": assets
    }


class HlsS30DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.start = dt.date(2025, 1, 1)
        self.end = dt.date(2025, 12, 31)
        self.scenes = [
            item("2025-01-20", cloud=30),
            item("2025-02-15", cloud=5),
            item("2025-05-10", cloud=12),
            item("2025-08-10", cloud=8),
            item("2025-11-10", cloud=3)
        ]

    def test_selects_four_chronological_scenes_across_time_bins(self):
        selected, selection = module.select_four_scenes(
            [module.summarize_item(x, BBOX) for x in self.scenes], self.start, self.end
        )
        self.assertEqual(len(selected), 4)
        self.assertEqual([x["date"] for x in selected],
                         ["2025-02-15", "2025-05-10", "2025-08-10", "2025-11-10"])
        self.assertEqual(selection["selected_tile"], "T13SDV")

    def test_discovery_emits_manifest_but_never_claims_download_or_model_run(self):
        result = module.discover(BBOX, self.start, self.end, 35.05, -100.95,
                                 fetcher=lambda *_: {"features": self.scenes, "links": []})
        self.assertEqual(result["status"], "hls_s30_manifest_ready")
        self.assertEqual(result["selected_scene_count"], 4)
        self.assertFalse(result["assets_downloaded"])
        self.assertFalse(result["prithvi_run"])
        manifest = result["manifest"]
        self.assertTrue(manifest["earthdata_login_required_for_assets"])
        self.assertEqual(len(manifest["scenes"]), 4)
        self.assertIn("Fmask", module.REQUIRED_ASSETS)

    def test_missing_assets_are_retained_as_rejected_metadata(self):
        bad = item("2025-01-20", missing=["Fmask"])
        result = module.discover(BBOX, self.start, self.end,
                                 35.05, -100.95,
                                 fetcher=lambda *_: {"features": [bad], "links": []})
        self.assertEqual(result["status"], "insufficient_hls_s30_temporal_coverage")
        self.assertEqual(result["rejected_items"][0]["rejection_reason"], "missing_required_cog_assets")
        self.assertIn("Fmask", result["rejected_items"][0]["missing_assets"])

    def test_context_bbox_must_be_covered_by_granule_bbox(self):
        bad = item("2025-01-20", bbox=[-101.0, 35.0, -100.95, 35.05])
        summary = module.summarize_item(bad, BBOX)
        self.assertFalse(summary["eligible"])
        self.assertEqual(summary["rejection_reason"], "granule_bbox_does_not_cover_full_context_bbox")

    def test_requires_one_tile_to_cover_all_four_time_bins(self):
        split = [
            item("2025-01-20", tile="T13SDV"),
            item("2025-05-10", tile="T13SDV"),
            item("2025-08-10", tile="T14SDE"),
            item("2025-11-10", tile="T14SDE")
        ]
        result = module.discover(BBOX, self.start, self.end, 35.05, -100.95,
                                 fetcher=lambda *_: {"features": split, "links": []})
        self.assertEqual(result["status"], "insufficient_hls_s30_temporal_coverage")
        self.assertEqual(result["selected_scene_count"], 0)

    def test_untrusted_asset_hosts_are_rejected(self):
        bad = item("2025-01-20")
        bad["assets"]["B02"]["href"] = "https://example.com/fake.tif"
        summary = module.summarize_item(bad, BBOX)
        self.assertFalse(summary["eligible"])
        self.assertIn("B02", summary["missing_assets"])

    def test_short_date_range_cannot_fill_four_distinct_bins(self):
        selected, reason = module.select_four_scenes(
            [], dt.date(2025, 1, 1), dt.date(2025, 1, 3)
        )
        self.assertEqual(selected, [])
        self.assertEqual(reason["reason"], "date_range_too_short_for_four_distinct_temporal_bins")

    def test_provider_failure_is_not_reported_as_no_observations(self):
        def fail(*_):
            raise RuntimeError("CMR unavailable")
        result = module.discover(BBOX, self.start, self.end, 35.05, -100.95, fetcher=fail)
        self.assertEqual(result["status"], "provider_unavailable_or_search_failed")
        self.assertIn("CMR unavailable", result["provider_error"])

    def test_stac_pagination_is_followed_and_deduplicated(self):
        page2 = item("2025-05-10")
        calls = []
        def fetcher(url, payload):
            calls.append(url)
            if len(calls) == 1:
                return {"features": [self.scenes[0]], "links": [
                    {"rel": "next", "href": "https://cmr.earthdata.nasa.gov/stac/LPCLOUD/search?page=2", "method": "GET"}
                ]}
            return {"features": [self.scenes[0], page2], "links": []}
        items, pages, truncated = module.search_items(BBOX, self.start, self.end, fetcher=fetcher)
        self.assertEqual(pages, 2)
        self.assertFalse(truncated)
        self.assertEqual(len(items), 2)


if __name__ == "__main__":
    unittest.main()

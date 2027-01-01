import importlib.util
import pathlib
import sys
import unittest

MODULE_PATH = pathlib.Path(__file__).resolve().parents[1] / "scripts" / "fetch-sentinel2-timeseries.py"
sys.path.insert(0, str(MODULE_PATH.parent))
SPEC = importlib.util.spec_from_file_location("fetch_sentinel2_timeseries", MODULE_PATH)
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)
select_temporal_items = MODULE.select_temporal_items


def feature(item_id, stamp, tile, cloud):
    return {"id": item_id, "properties": {"datetime": stamp, "s2:mgrs_tile": tile, "eo:cloud_cover": cloud}}


class Sentinel2TimeseriesSelectionTests(unittest.TestCase):
    def test_selects_low_cloud_distinct_dates_on_common_tile(self):
        items = [
            feature("S2A_T36RXX_1", "2025-01-10T08:00:00Z", "36RXX", 30),
            feature("S2B_T36RXX_2", "2025-04-10T08:00:00Z", "36RXX", 10),
            feature("S2A_T36RXX_3", "2025-07-10T08:00:00Z", "36RXX", 20),
            feature("S2B_T36RXX_4", "2025-10-10T08:00:00Z", "36RXX", 15),
            feature("S2A_T37RXX_1", "2025-01-11T08:00:00Z", "37RXX", 1),
        ]
        selected = select_temporal_items(items, "2025-01-01", "2025-12-31", 4, 80)
        self.assertEqual({x["tile"] for x in selected}, {"36RXX"})
        self.assertEqual(len(selected), 4)
        self.assertEqual([x["date"] for x in selected], sorted(x["date"] for x in selected))

    def test_rejects_single_date_only(self):
        items = [feature("S2A_T36RXX_1", "2025-02-10T08:00:00Z", "36RXX", 10)]
        with self.assertRaisesRegex(ValueError, "Fewer than two"):
            select_temporal_items(items, "2025-01-01", "2025-12-31", 4, 80)

    def test_rejects_no_tile_or_cloud_candidates(self):
        items = [feature("bad", "2025-02-10T08:00:00Z", None, 99)]
        with self.assertRaisesRegex(ValueError, "no usable"):
            select_temporal_items(items, "2025-01-01", "2025-12-31", 4, 80)


if __name__ == "__main__":
    unittest.main()

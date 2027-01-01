import importlib.util, sys, tempfile, unittest
from pathlib import Path
import numpy as np
import rasterio
from rasterio.transform import from_origin

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))

def load(name,path):
    spec=importlib.util.spec_from_file_location(name,ROOT/"scripts"/path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod

context=load("urban_context_builder","urban_context_builder.py")
history=load("historical_urban_change","historical_urban_change.py")
sar=load("urban_sar_quality_masks","urban_sar_quality_masks.py")

class UrbanResidentialModulesTests(unittest.TestCase):
    def acquisition_metadata(self, product_id, date):
        return {
            "source_id": "Copernicus Data Space Catalog",
            "product_id": product_id,
            "acquisition_date": date,
            "processing_baseline": "04.00",
            "reflectance_provenance": "Sentinel-2 L2A BOA reflectance; per-band product metadata reviewed",
        }

    def test_context_classes_keep_ambiguous_pixels_separate(self):
        shape=(2,3)
        bands={
          "B02":np.array([[.1,.1,.05],[.1,.1,.1]],dtype="float32"),
          "B03":np.array([[.1,.1,.1],[.1,.1,.1]],dtype="float32"),
          "B04":np.array([[.1,.1,.3],[.1,.1,.1]],dtype="float32"),
          "B08":np.array([[.7,.16,.2],[.1,.1,.1]],dtype="float32"),
          "B11":np.array([[.1,.5,.1],[.1,.1,.1]],dtype="float32")}
        valid=np.ones(shape,dtype=bool)
        classes,indices,masks=context.classify(bands,valid)
        self.assertEqual(classes.shape,shape)
        self.assertEqual(classes[0,0],2) # vegetation
        self.assertEqual(classes[0,1],3) # built-up candidate
        self.assertEqual(classes[0,2],4) # bare-soil candidate
        self.assertEqual(int(masks["mixed_or_uncertain"].sum()),3)
        self.assertTrue(np.isfinite(indices["NDVI"][0,0]))

    def write_raster(self,path,offset=0):
        data=np.zeros((5,4,4),dtype="float32")
        data[0]=.1;data[1]=.1;data[2]=.1;data[3]=.2+offset;data[4]=.5
        profile={"driver":"GTiff","height":4,"width":4,"count":5,"dtype":"float32","crs":"EPSG:32636","transform":from_origin(300000,3500000,10,10)}
        with rasterio.open(path,"w",**profile) as dst:dst.write(data)

    def test_historical_change_requires_identical_grid_and_reports_surface_only(self):
        with tempfile.TemporaryDirectory() as d:
            before=Path(d)/"before.tif";after=Path(d)/"after.tif"
            self.write_raster(before,0);self.write_raster(after,.2)
            result=history.analyze(
                    before, after, {"B02":1,"B03":2,"B04":3,"B08":4,"B11":5},
                    self.acquisition_metadata("S2_BEFORE", "2024-05-10"),
                    self.acquisition_metadata("S2_AFTER", "2024-05-20"))
            self.assertEqual(result["module"],"historical-urban-change-v1")
            self.assertEqual(result["common_valid_pixels"],16)
            self.assertIn("surface",result["interpretation"])

    def test_historical_change_requires_acquisition_and_reflectance_provenance(self):
        with tempfile.TemporaryDirectory() as d:
            before=Path(d)/"before.tif";after=Path(d)/"after.tif"
            self.write_raster(before,0);self.write_raster(after,.1)
            with self.assertRaisesRegex(ValueError, "before_metadata_must_be_object"):
                history.analyze(before, after, {"B02":1,"B03":2,"B04":3,"B08":4,"B11":5}, None,
                                self.acquisition_metadata("S2_AFTER", "2024-05-20"))
            invalid=self.acquisition_metadata("S2_BEFORE", "2024-05-10")
            invalid["reflectance_provenance"]=""
            with self.assertRaisesRegex(ValueError, "before_metadata_missing_reflectance_provenance"):
                history.analyze(before, after, {"B02":1,"B03":2,"B04":3,"B08":4,"B11":5}, invalid,
                                self.acquisition_metadata("S2_AFTER", "2024-05-20"))

    def test_historical_change_flags_season_mismatch_and_disables_screening(self):
        with tempfile.TemporaryDirectory() as d:
            before=Path(d)/"before.tif";after=Path(d)/"after.tif"
            self.write_raster(before,0);self.write_raster(after,.1)
            result=history.analyze(
                before, after, {"B02":1,"B03":2,"B04":3,"B08":4,"B11":5},
                self.acquisition_metadata("S2_BEFORE", "2024-01-10"),
                self.acquisition_metadata("S2_AFTER", "2024-07-10"))
            self.assertFalse(result["temporal_comparability"]["seasonally_comparable_under_configured_screen"])
            self.assertFalse(result["change_results_usable_for_screening"])

    def test_historical_change_requires_distinct_chronological_products(self):
        with tempfile.TemporaryDirectory() as d:
            before=Path(d)/"before.tif";after=Path(d)/"after.tif"
            self.write_raster(before,0);self.write_raster(after,.1)
            with self.assertRaisesRegex(ValueError, "before_and_after_product_ids_must_differ"):
                history.analyze(
                    before, after, {"B02":1,"B03":2,"B04":3,"B08":4,"B11":5},
                    self.acquisition_metadata("SAME", "2024-05-10"),
                    self.acquisition_metadata("SAME", "2024-05-20"))

    def test_historical_change_rejects_misaligned_rasters(self):
        with tempfile.TemporaryDirectory() as d:
            before=Path(d)/"before.tif";after=Path(d)/"after.tif"
            self.write_raster(before,0)
            data=np.zeros((5,4,4),dtype="float32")
            with rasterio.open(after,"w",driver="GTiff",height=4,width=4,count=5,dtype="float32",crs="EPSG:32636",transform=from_origin(300010,3500000,10,10)) as dst:dst.write(data)
            with self.assertRaises(ValueError):
                history.analyze(
                    before, after, {"B02":1,"B03":2,"B04":3,"B08":4,"B11":5},
                    self.acquisition_metadata("S2_BEFORE", "2024-05-10"),
                    self.acquisition_metadata("S2_AFTER", "2024-05-20"))

    def test_sar_quality_screen_does_not_emit_log_zero_warning(self):
        import warnings
        vv=np.array([[0.0,0.1]])
        vh=np.array([[0.0,0.02]])
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            result=sar.assess(vv,vh)
        self.assertEqual(len(caught),0)
        self.assertFalse(result["valid"][0,0])
        self.assertEqual(int(result["accepted"].sum()),1)

    def test_sar_coherence_threshold_must_be_finite_and_unit_interval(self):
        vv=np.full((1,1),0.1);vh=np.full((1,1),0.02)
        for value in (-0.1, 1.1, float("nan")):
            with self.assertRaisesRegex(ValueError,"coherence_min"):
                sar.assess(vv,vh,coherence_min=value)

    def test_sar_mask_does_not_claim_geometry_without_inputs(self):
        vv=np.full((3,3),.1);vh=np.full((3,3),.02)
        result=sar.assess(vv,vh)
        self.assertEqual(result["geometry_status"],"not_computed_missing_dem_incidence_or_look_azimuth")
        self.assertEqual(int(result["layover"].sum()),0)
        self.assertEqual(int(result["shadow"].sum()),0)
        self.assertEqual(int(result["accepted"].sum()),9)

    def test_sar_mask_applies_coherence_threshold(self):
        vv=np.full((2,2),.1);vh=np.full((2,2),.02)
        coherence=np.array([[.9,.2],[.8,.1]])
        result=sar.assess(vv,vh,coherence=coherence,coherence_min=.35)
        self.assertEqual(result["counts"]["low_coherence"],2)
        self.assertEqual(result["counts"]["accepted"],2)

    def test_sar_quality_codes_do_not_relabel_invalid_or_low_signal_pixels(self):
        vv=np.array([[.1,.1,0.0]])
        vh=np.array([[.02,.00001,.02]])
        coherence=np.array([[.1,.1,.1]])
        result=sar.assess(vv,vh,coherence=coherence,coherence_min=.35)
        self.assertFalse(result["low_coherence"][0,2])
        self.assertFalse(result["low_coherence"][0,1])
        self.assertTrue(result["low_coherence"][0,0])
        self.assertTrue(result["low_signal"][0,1])

if __name__=="__main__": unittest.main()

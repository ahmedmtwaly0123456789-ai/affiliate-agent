import importlib.util, tempfile, unittest
from pathlib import Path
import numpy as np
import rasterio
from rasterio.transform import from_origin

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("urban_context_support",ROOT/"scripts"/"urban_context_support.py")
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class UrbanContextSupportTests(unittest.TestCase):
    def test_reports_target_and_context_surface_fractions(self):
        target=np.array([[1,1,0],[0,0,0]],dtype=bool)
        context=np.array([[0,0,1],[1,1,1]],dtype=bool)
        building=np.array([[1,0,1],[0,0,1]],dtype=bool)
        result=module.summarize(target,context,{"building":building},{"crs":"EPSG:32636"})
        self.assertEqual(result["target_pixels"],2)
        self.assertEqual(result["context_pixels"],4)
        self.assertEqual(result["layers"]["building"]["target"]["fraction"],0.5)
        self.assertEqual(result["layers"]["building"]["context"]["fraction"],0.5)
        self.assertIn("not evidence",result["layers"]["building"]["interpretation"])

    def test_rejects_overlapping_target_and_context(self):
        with self.assertRaisesRegex(ValueError,"must not overlap"):
            module.summarize(np.array([[1,0]],bool),np.array([[1,1]],bool),{},{})

    def test_rejects_grid_mismatch_without_resampling(self):
        with tempfile.TemporaryDirectory() as d:
            a=Path(d)/"a.tif";b=Path(d)/"b.tif"
            for path,transform in ((a,from_origin(0,2,1,1)),(b,from_origin(1,2,1,1))):
                with rasterio.open(path,"w",driver="GTiff",height=2,width=2,count=1,dtype="uint8",crs="EPSG:32636",transform=transform) as dst:
                    dst.write(np.ones((2,2),dtype="uint8"),1)
            _,ma=module._read_mask(a);_,mb=module._read_mask(b)
            with self.assertRaisesRegex(ValueError,"exactly match"):
                module._assert_same_grid(ma,mb,"Building")

    def test_empty_target_is_not_silently_accepted(self):
        with self.assertRaisesRegex(ValueError,"no pixels"):
            module.summarize(np.zeros((1,2),bool),np.ones((1,2),bool),{},{})

if __name__=="__main__": unittest.main()

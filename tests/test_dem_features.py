import importlib.util, unittest
from pathlib import Path
import numpy as np
P=Path(__file__).resolve().parents[1]/"scripts"/"analyze-dem-raster.py"
S=importlib.util.spec_from_file_location("dem_analyzer",P)
M=importlib.util.module_from_spec(S);S.loader.exec_module(M)
class DemFeatureTests(unittest.TestCase):
 def test_summary_statistics(self):
  result=M.summarize(np.array([1.0,2.0,3.0]))
  self.assertEqual(result["valid_pixels"],3)
  self.assertEqual(result["median_m"],2.0)
 def test_empty_summary(self):
  self.assertEqual(M.summarize(np.array([np.nan]))["valid_pixels"],0)
 def test_target_sampling_classes(self):
  self.assertEqual(M.classify_target_sampling(0),"not_observable")
  self.assertEqual(M.classify_target_sampling(1),"single_native_pixel_context_only")
  self.assertEqual(M.classify_target_sampling(8),"sparse_native_sampling_context_only")
  self.assertEqual(M.classify_target_sampling(9),"adequate_for_internal_summary_only")
 def test_negative_target_sampling_rejected(self):
  with self.assertRaises(ValueError): M.classify_target_sampling(-1)
if __name__=="__main__":unittest.main()

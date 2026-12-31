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
if __name__=="__main__":unittest.main()

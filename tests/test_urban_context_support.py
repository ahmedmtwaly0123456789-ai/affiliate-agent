import importlib.util, subprocess, sys, tempfile, unittest
from affine import Affine
from pathlib import Path
import numpy as np, rasterio
from rasterio.transform import from_origin
ROOT=Path(__file__).resolve().parents[1]; SCRIPT=ROOT/"scripts"/"urban_context_support.py"
spec=importlib.util.spec_from_file_location("urban_context_support",SCRIPT); module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
class UrbanContextSupportTests(unittest.TestCase):
 def test_fraction_and_context(self):
  t=np.array([[1,1,0],[0,0,0]],bool); c=np.array([[0,0,1],[1,1,1]],bool); b=np.array([[1,0,1],[0,0,1]],bool)
  r=module.summarize(t,c,{"building":b},{})
  self.assertEqual(r["layers"]["building"]["target"]["fraction"],.5)
  self.assertEqual(r["layers"]["building"]["context"]["fraction"],.5)
 def test_nodata_excluded_and_no_observation_is_null(self):
  t=np.array([[1,1,0]],bool); c=np.array([[0,0,1]],bool); b=np.array([[1,0,0]],bool); v=np.array([[1,0,0]],bool)
  r=module.summarize(t,c,{"building":b},{},{"building":v})
  self.assertEqual(r["layers"]["building"]["target"]["fraction"],1.0)
  self.assertEqual(r["layers"]["building"]["target"]["coverage_fraction"],.5)
  self.assertIsNone(r["layers"]["building"]["context"]["fraction"])
  self.assertIsNone(r["layers"]["building"]["target_minus_context_fraction"])
 def test_overlap_and_empty_rejected(self):
  with self.assertRaisesRegex(ValueError,"must not overlap"): module.summarize(np.array([[1]],bool),np.array([[1]],bool),{},{})
  with self.assertRaisesRegex(ValueError,"no pixels"): module.summarize(np.zeros((1,2),bool),np.ones((1,2),bool),{},{})
 def test_grid_mismatch_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   a=Path(d)/"a.tif"; b=Path(d)/"b.tif"
   for p,tr in ((a,from_origin(0,2,1,1)),(b,from_origin(1,2,1,1))):
    with rasterio.open(p,"w",driver="GTiff",height=2,width=2,count=1,dtype="uint8",crs="EPSG:32636",transform=tr) as ds: ds.write(np.ones((2,2),dtype="uint8"),1)
   _,_,ma=module._read_mask(a); _,_,mb=module._read_mask(b)
   with self.assertRaisesRegex(ValueError,"exactly match"): module._assert_same_grid(ma,mb,"test")
 def test_rotated_grid_spacing_uses_both_affine_basis_vectors(self):
  tr=Affine(0,-10,100,10,0,200)
  result=module.summarize(np.array([[1,0]],bool),np.array([[0,1]],bool),{},{"transform":list(tr),"pixel_spacing_crs_units":[10,10]})
  self.assertEqual(result["grid"]["pixel_spacing_crs_units"],[10.0,10.0])
 def test_missing_affine_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/"no_transform.tif"
   with rasterio.open(p,"w",driver="GTiff",height=2,width=2,count=1,dtype="uint8",crs="EPSG:32636") as ds: ds.write(np.ones((2,2),dtype="uint8"),1)
   with self.assertRaisesRegex(ValueError,"no explicit affine"): module._read_mask(p)
 def test_cli_cannot_overwrite_input_through_symlink(self):
  with tempfile.TemporaryDirectory() as d:
   t=Path(d)/"t.tif"; c=Path(d)/"c.tif"
   for p,tr,a in ((t,from_origin(0,2,1,1),np.array([[1,0],[0,0]],"uint8")),(c,from_origin(0,2,1,1),np.array([[0,1],[1,1]],"uint8"))):
    with rasterio.open(p,"w",driver="GTiff",height=2,width=2,count=1,dtype="uint8",crs="EPSG:32636",transform=tr) as ds: ds.write(a,1)
   alias=Path(d)/"alias.tif"; alias.symlink_to(t); before=t.read_bytes()
   r=subprocess.run([sys.executable,str(SCRIPT),"--target-mask",str(t),"--context-mask",str(c),"--output",str(alias)],capture_output=True,text=True)
   self.assertEqual(r.returncode,2); self.assertIn("alias",r.stderr); self.assertEqual(t.read_bytes(),before)
if __name__=="__main__": unittest.main()

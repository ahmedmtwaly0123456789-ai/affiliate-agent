import importlib.util, pathlib, unittest
p=pathlib.Path(__file__).resolve().parents[1]/"scripts"/"cross-sensor-comparability.py"
s=importlib.util.spec_from_file_location("cross_sensor_comparability",p); m=importlib.util.module_from_spec(s); s.loader.exec_module(m)
def obs(sensor,when,res,signal=1.0):
 return {"sensor":sensor,"target_side_m":10,"effective_resolution_m":res,"pixel_spacing_m":10,"acquired_at":when,"registration_error_m":1,"registration_tolerance_m":2,"processing_consistent":True,"radiometric_consistent":True,"quality_status":"adequate","uncertainty_bounded":True,"comparison_key":"surface_anomaly_direction","normalized_signal":signal}
class Tests(unittest.TestCase):
 def test_small_target_not_observable_despite_fine_pixel_spacing(self):
  self.assertEqual(m.assess_pair(obs("S2","2025-01-01T10:00:00Z",10),obs("S1","2025-01-02T10:00:00Z",[20.4,22.5]),72)["status"],"not_observable")
 def test_tiny_positive_signals_do_not_underflow_to_discordance(self):
  r=m.assess_pair(obs("a","2025-01-01T10:00:00Z",2,1e-200),obs("b","2025-01-02T10:00:00Z",2,1e-200),48,3)
  self.assertEqual(r["status"],"concordant_surface_only")
 def test_concordance_is_surface_only(self):
  r=m.assess_pair(obs("a","2025-01-01T10:00:00Z",2,1.5),obs("b","2025-01-02T10:00:00Z",2,.8),48,3)
  self.assertEqual(r["status"],"concordant_surface_only"); self.assertTrue(r["comparison_permitted"])
 def test_temporal_mismatch(self):
  self.assertEqual(m.assess_pair(obs("a","2025-01-01T10:00:00Z",2),obs("b","2025-01-10T10:00:00Z",2),48,3)["status"],"not_comparable")
 def test_registration_failure(self):
  a,b=obs("a","2025-01-01T10:00:00Z",2),obs("b","2025-01-02T10:00:00Z",2); b["registration_error_m"]=5
  self.assertEqual(m.assess_pair(a,b,48,3)["status"],"not_comparable")
 def test_unbounded_uncertainty(self):
  a,b=obs("a","2025-01-01T10:00:00Z",2),obs("b","2025-01-02T10:00:00Z",2); b["uncertainty_bounded"]=False
  self.assertEqual(m.assess_pair(a,b,48,3)["status"],"insufficient_evidence")
 def test_discordance_retained(self):
  self.assertEqual(m.assess_pair(obs("a","2025-01-01T10:00:00Z",2,1),obs("b","2025-01-02T10:00:00Z",2,-1),48,3)["status"],"discordant_surface_only")
 def test_spatial_verdict_is_order_independent_when_one_resolution_is_missing(self):
  unknown=obs("unknown","2025-01-01T10:00:00Z",2); unknown["effective_resolution_m"]=None
  too_coarse=obs("coarse","2025-01-02T10:00:00Z",20)
  self.assertEqual(m.assess_pair(unknown,too_coarse,48)["status"],"not_observable")
  self.assertEqual(m.assess_pair(too_coarse,unknown,48)["status"],"not_observable")
 def test_same_sensor_family_is_not_cross_sensor_confirmation(self):
  a,b=obs("Sentinel-1 GRD","2025-01-01T10:00:00Z",2),obs("Sentinel-1 InSAR","2025-01-02T10:00:00Z",2)
  a["sensor_family"]=b["sensor_family"]="sentinel-1"
  r=m.assess_pair(a,b,48,3)
  self.assertEqual(r["status"],"not_comparable")
  self.assertEqual(r["reason"],"observations_share_sensor_family_not_independent_cross_sensor_evidence")
 def test_shared_dependency_group_is_not_independent_comparison(self):
  a,b=obs("Sentinel-2","2025-01-01T10:00:00Z",2),obs("Sentinel-1","2025-01-01T10:00:00Z",2)
  a["dependency_group"]=b["dependency_group"]="joint-acquisition-fixture"
  r=m.assess_pair(a,b,48,3)
  self.assertEqual(r["status"],"not_comparable")
  self.assertEqual(r["reason"],"observations_share_dependency_group")
 def test_zero_hour_window_allows_exact_simultaneous_acquisitions(self):
  a=obs("a","2025-01-01T10:00:00Z",2); b=obs("b","2025-01-01T10:00:00Z",2)
  self.assertEqual(m.assess_pair(a,b,0,3)["status"],"concordant_surface_only")
 def test_missing_registration_is_not_comparable(self):
  a=obs("a","2025-01-01T10:00:00Z",2); b=obs("b","2025-01-02T10:00:00Z",2); b["registration_error_m"]=None
  self.assertEqual(m.assess_pair(a,b,48,3)["status"],"not_comparable")
 def test_naive_timestamp_rejected(self):
  self.assertEqual(m.assess_pair(obs("a","2025-01-01T10:00:00",2),obs("b","2025-01-02T10:00:00Z",2),48,3)["status"],"not_comparable")
if __name__=="__main__": unittest.main()

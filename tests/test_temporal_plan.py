import importlib.util
import unittest
from datetime import date
from pathlib import Path

PATH=Path(__file__).resolve().parents[1]/"scripts"/"run-temporal-aoi.py"
spec=importlib.util.spec_from_file_location("temporal_aoi",PATH)
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class TemporalPlanTests(unittest.TestCase):
 def test_quarterly_windows_cover_full_year(self):
  result=module.periods(date(2024,1,1),date(2024,12,31),3)
  self.assertEqual(len(result),4)
  self.assertEqual(result[0],(date(2024,1,1),date(2024,3,31)))
  self.assertEqual(result[-1],(date(2024,10,1),date(2024,12,31)))
  for left,right in zip(result,result[1:]): self.assertEqual((right[0]-left[1]).days,1)
 def test_monthly_windows_include_leap_day(self):
  result=module.periods(date(2024,1,1),date(2024,3,31),1)
  self.assertEqual(result[1],(date(2024,2,1),date(2024,2,29)))
 def test_month_end_increment(self):
  self.assertEqual(module.add_months(date(2024,1,31),1),date(2024,2,29))

if __name__=="__main__": unittest.main()

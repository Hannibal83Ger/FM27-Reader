import struct,unittest
from datetime import date
from types import SimpleNamespace as N
from career_evidence import hall_candidates,corroborate
class CareerWitness(unittest.TestCase):
 def test_valid_and_wrong_id(self):
  b=struct.pack('<HHII',1,1980,123,456)+struct.pack('<HHII',366,1981,123,457)+struct.pack('<HHII',1,1980,999,458)
  self.assertEqual(hall_candidates(b,123,2030),[(456,'1980-01-01')])
 def test_single_coincidence_not_proof(self):
  x=corroborate([(123,'1980-01-01')],[N(unique_id=123,birth_date=date(1980,1,1))]);self.assertEqual(x['exact_staff_uid_and_birth_date'],1);self.assertEqual(x['status'],'HOF_CORROBORATION_NOT_ESTABLISHED')
 def test_mismatch_and_duplicate_rejected(self):
  x=corroborate([(123,'1980-01-02'),(124,'1980-01-01'),(124,'1980-01-01')],[N(unique_id=123,birth_date=date(1980,1,1)),N(unique_id=124,birth_date=date(1980,1,1))]);self.assertEqual(x['birth_date_mismatches'],1);self.assertEqual(x['ambiguous_pairs'],2)
if __name__=='__main__':unittest.main()

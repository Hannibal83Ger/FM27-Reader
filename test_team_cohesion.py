import unittest,struct
from team_cohesion import decode_entries,decode_saved,current_value,pack_summary
def row(i=1,k=1,v=100,f=0):return struct.pack('<IBbB',i,k,v,f)
class Cohesion(unittest.TestCase):
 def test_save_and_live_same_values(self):
  raw=row(1)+row(2,2,65,1)
  s=decode_saved(b'\xff'+struct.pack('<I',2)+raw,0,19)
  l=decode_entries(row(1)+b'\x25'+row(2,2,65,1)+b'\x00',True)
  self.assertEqual(s,[{k:v for k,v in r.items() if k!='paddingRaw'} for r in l]);self.assertEqual(l[0]['paddingRaw'],37)
 def test_explicit_empty_list(self):
  self.assertEqual(decode_saved(b'\xff\0\0\0\0',0,5),[])
 def test_invalid_framing(self):
  for b in (b'\x00\x01\0\0\0'+row(),b'\xff\xff\0\0\0',b'\xff\x01\0\0\0'+row()[:-1]):
   self.assertRaises(ValueError,decode_saved,b,0,len(b))
 def test_valid_ranges_and_kind(self):
  self.assertEqual(decode_entries(row(0,2,0))[0]['valueRaw'],0)
  for b in (row(1,1,0),row(1,2,-1),row(1,3,100),row(1,1,100,1),row(1,2,101),row(1,2,100,2)):
   self.assertRaises(ValueError,decode_entries,b)
 def test_duplicates(self):
  self.assertRaises(ValueError,decode_entries,row()+row())
  self.assertEqual(len(decode_entries(row()+row(1,2,10))),2)
 def test_missing_and_namespace(self):
  e=decode_entries(row(3,2,100)+row(4,1,60))
  self.assertIsNone(current_value(e,3));self.assertEqual(current_value(e,4),60);self.assertIsNone(current_value(None,4))
 def test_summary_excludes_missing_and_loans_from_senior_mean(self):
  r=[dict(requestedClubCohesionRaw=80,isRequestedClubSenior=True,entries=[],status='x'),dict(requestedClubCohesionRaw=None,isRequestedClubSenior=True,entries=None,status='missing'),dict(requestedClubCohesionRaw=20,isRequestedClubSenior=False,entries=[],status='x')]
  out=pack_summary(r,1,9,'2026-01-01','test')
  self.assertEqual(out['seniorObservedMean'],80);self.assertEqual(out['seniorValues'],1);self.assertEqual(out['seniorPeople'],2);self.assertEqual(out['requestedClubObservedMean'],50);self.assertFalse(out['dynamicsUiValueVerified'])
if __name__=='__main__':unittest.main()

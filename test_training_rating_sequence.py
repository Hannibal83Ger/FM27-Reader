import struct,unittest,io,json
from contextlib import redirect_stdout
from unittest.mock import patch
from types import SimpleNamespace as S
from training_rating_sequence import discover,link,MARKER
def table(n=8):
 return b'\x01'+struct.pack('<I',n)+b''.join(struct.pack('<I',i+1)+MARKER+struct.pack('<4f',7.0,8.0,9.0,10.0) for i in range(n))
class RatingSequence(unittest.TestCase):
 def test_counted_table(self):
  r=discover(b'prefix'+table()+b'tail');self.assertEqual(len(r),8);self.assertEqual(r[1],(7.,8.,9.,10.))
 def test_bad_rows_and_truncation(self):
  v=bytearray(table());v[-4:]=struct.pack('<f',float('nan'));self.assertRaises(ValueError,discover,v)
  self.assertRaises(ValueError,discover,table()[:-1])
  v=bytearray(table());v[30:34]=v[5:9];self.assertRaises(ValueError,discover,v)
 def test_ambiguity(self):
  self.assertRaises(ValueError,discover,table()+table())
 def test_selector_native_identity(self):
  players=[S(uid=10+i,unique_id=100+i,name='test',club_uid=1 if i<4 else 2,loan_parent_club_uid=None,team_slot=0,raw_condition=9999,raw_fatigue=-350,raw_match_sharpness=8800,individual_training_intensity='normal') for i in range(8)]
  records=S(position_by_pindex={i:i for i in range(8)},uids=list(range(10,18)),ambiguous_positions=frozenset())
  r=link(discover(table()),records,players,1);self.assertEqual(r['linkedRows'],8);self.assertEqual(r['scopeRows'],4);self.assertFalse(r['rows'][0]['uiCurrentRatingVerified']);self.assertIsNone(r['rows'][0]['uiCurrentRating']);self.assertEqual(r['rows'][0]['saveRawFatigue'],-350);self.assertEqual(r['rows'][0]['individualTrainingIntensity'],'normal')
 def test_unresolved_not_invented(self):
  players=[S(uid=10,unique_id=100,name='test',club_uid=1,loan_parent_club_uid=None,team_slot=0)]
  rec=S(position_by_pindex={0:0},uids=[10],ambiguous_positions=frozenset())
  r=link(discover(table()),rec,players,1);self.assertEqual(r['unresolvedSelectors'],7);self.assertEqual(r['scopeRows'],1)
 def test_cli_unicode_safe(self):
  from training_rating_sequence import main
  result={'rows':[{'name':'\u0141ukasz'}]}
  buf=io.StringIO()
  with patch('training_rating_sequence.read',return_value=result),redirect_stdout(buf):
   self.assertEqual(main(['sample.fm','--club-uid','1','--details']),0)
  buf.getvalue().encode('ascii')
  self.assertEqual(json.loads(buf.getvalue()),result)
if __name__=='__main__':unittest.main()

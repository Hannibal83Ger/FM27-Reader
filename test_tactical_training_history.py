import struct,unittest
from types import SimpleNamespace as S
from tactical_training_history import ENTRY,discover,decode_entry,link
def row(day=120,area=0,marker=5):return ENTRY.pack(day,marker,0x0C8C,area,4,10,2,0,20,19,156)
def table(n=8):
 return struct.pack('<I',n)+b''.join(struct.pack('<IBI',i+1,5,2)+row()+row(area=i%8) for i in range(n))
class TacticalTrainingHistory(unittest.TestCase):
 def test_entry(self):
  r=decode_entry(row());self.assertEqual(r['dayOfYearRaw'],120);self.assertEqual(r['areaReferenceLabel'],'Line of Engagement');self.assertEqual(r['priorSessionCodeReferenceLabel'],'Passing Style');self.assertEqual(r['tagRaw'],3212);self.assertEqual(r['weeksFactorRaw'],156)
 def test_counted_history(self):
  r,end,total=discover(b'prefix'+table()+b'tail');self.assertEqual(len(r),8);self.assertEqual(total,16);self.assertEqual(end,len(b'prefix'+table()))
 def test_bad_framing(self):
  for b in (table()[:-1],table()+table()):
   self.assertRaises(ValueError,discover,b)
  b=bytearray(table());b[4+9+2]=4;self.assertRaises(ValueError,discover,b)
  self.assertRaises(ValueError,decode_entry,row(day=366));self.assertRaises(ValueError,decode_entry,row(area=8))
 def test_link(self):
  r,_,_=discover(table());p=[S(uid=10+i,unique_id=100+i,name='test',club_uid=1 if i<4 else 2,loan_parent_club_uid=None,team_slot=0) for i in range(8)]
  rec=S(position_by_pindex={i:i for i in range(8)},uids=list(range(10,18)),ambiguous_positions=frozenset())
  x=link(r,rec,p,1,details=True);self.assertEqual(x['linkedPeople'],8);self.assertEqual(x['scopePeople'],4);self.assertEqual(x['scopeEntries'],8);self.assertEqual(x['rows'][0]['entries'][0]['dayOfYearRaw'],120)
 def test_unresolved(self):
  r,_,_=discover(table());p=[S(uid=10,unique_id=100,name='test',club_uid=1,loan_parent_club_uid=None,team_slot=0)]
  rec=S(position_by_pindex={0:0},uids=[10],ambiguous_positions=frozenset())
  x=link(r,rec,p,1);self.assertEqual(x['unresolvedSelectors'],7);self.assertNotIn('entries',x['rows'][0])
if __name__=='__main__':unittest.main()

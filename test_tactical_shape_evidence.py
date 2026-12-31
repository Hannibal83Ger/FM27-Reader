import unittest
from tactical_shape_evidence import group_player,join
def shape(tag,suffix=1,val=9000):
 return dict(tagRaw=tag,formationRawHex=(tag.to_bytes(2,'little')+bytes([suffix])*11).hex(),valueRaw=val)
def entry(tag,area=6,**kw):
 e=dict(tagRaw=tag,areaRaw=area,dayOfYearRaw=100,kindRaw=0,shapeFlagRaw=1,optionRaw=255);e.update(kw);return e
def person(shapes):return dict(nativeUniqueId=1,name='Example',teamSlot=0,record=dict(shapes=shapes))
def hist(entries):return dict(nativeUniqueId=1,name='Example',teamSlot=0,entries=entries)
class ShapeEvidence(unittest.TestCase):
 def test_duplicate_rows_are_not_distinct_keys(self):
  r=group_player(person([shape(1),shape(1,val=100)]),hist([entry(1)]))['groups'][0]
  self.assertEqual(r['distinctPersonalKeys'],1);self.assertEqual(len(r['personalRows']),2)
 def test_tag_collision(self):
  r=group_player(person([shape(1),shape(1,2)]),hist([entry(1)]))['groups'][0]
  self.assertEqual(r['linkStatus'],'AMBIGUOUS_PERSONAL_KEYS')
 def test_missing_tag_never_becomes_present(self):
  r=group_player(person([]),hist([entry(1),entry(1)]))['groups'][0]
  self.assertEqual(r['linkStatus'],'NO_PERSONAL_KEY');self.assertEqual(r['historyEntries'],2)
 def test_phase_and_flags(self):
  r=group_player(person([shape(8193)]),hist([entry(8193,7)]))['groups'][0]
  self.assertEqual(r['areaRaw'],7)
  for e in (entry(8193),entry(1,shapeFlagRaw=0),entry(1,optionRaw=2)):
   self.assertRaises(ValueError,group_player,person([]),hist([e]))
 def test_missing_history(self):
  r=group_player(person([shape(1)]),None)
  self.assertFalse(r['historyAvailable']);self.assertIsNone(r['groups'][0]['historyEntries'])
 def test_join_accounting(self):
  p=dict(savedDate='2026-01-01',build='x',rows=[person([shape(1),shape(2),shape(2,2)])])
  h=dict(savedDate='2026-01-01',build='x',rows=[hist([entry(1),entry(2),entry(3),entry(3)])])
  r=join(p,h,1)
  self.assertEqual(r['historyShapeEvents'],4)
  self.assertEqual(r['historyEventsByLinkStatus'],{'ONE_PERSONAL_KEY':1,'AMBIGUOUS_PERSONAL_KEYS':1,'NO_PERSONAL_KEY':2})
  self.assertFalse(r['explicitTacticShapeMappingVerified']);self.assertFalse(r['fullFormationKeyFromHistoryVerified'])
  h['savedDate']='2026-01-02';self.assertRaises(ValueError,join,p,h,1)
 def test_key_tag_conflict(self):
  s=shape(1);s['tagRaw']=2
  self.assertRaises(ValueError,group_player,person([s]),None)
if __name__=='__main__':unittest.main()

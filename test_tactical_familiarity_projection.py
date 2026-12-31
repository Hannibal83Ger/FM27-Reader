import struct,unittest
from tactical_familiarity_projection import area_options,record_score,history_points,per_player,project
class FamiliarityProjection(unittest.TestCase):
 def test_reference_vectors(self):
  self.assertEqual(area_options(bytes(12))[0],[10]*6)
  self.assertEqual(area_options(struct.pack('<QQ',0x8261100A108A1088,0x8064))[0],[5,17,10,4,20,10])
  self.assertEqual(area_options(struct.pack('<QQ',0x2261100A108A1088,0x8064))[0],[19,17,10,4,20,10])
  self.assertEqual(area_options(struct.pack('<QQ',1<<63|1<<59,0))[0][0],1)
 def test_conflict_detected(self):
  self.assertTrue(area_options(struct.pack('<QQ',1<<61|1<<63,0))[1])
  self.assertRaises(ValueError,area_options,bytes(13))
 def test_record_score(self):
  self.assertEqual(record_score([dict(optionRaw=10,valueRaw=9900)],10),99)
  self.assertEqual(record_score([dict(optionRaw=10,valueRaw=9900)],11),89)
  self.assertEqual(record_score([dict(optionRaw=1,valueRaw=2000)],20),10)
  self.assertEqual(record_score([],10),0)
 def test_history_weight(self):
  e=dict(areaRaw=0,shapeFlagRaw=0,optionRaw=10,ageFlagRaw=0,dayOfYearRaw=120,kindRaw=0,sessionFactorRaw=20,playerFactorRaw=20,weeksFactorRaw=156)
  self.assertEqual(history_points(e,10,120),12);self.assertAlmostEqual(history_points(e,11,120),10.8);self.assertEqual(history_points(e,10,120+252),0)
  e['kindRaw']=4;self.assertAlmostEqual(history_points(e,10,120),1.2)
 def test_projection_no_fabricated_shapes_or_missing_history(self):
  person=dict(nativeUniqueId=1,name='x',teamSlot=0,record=dict(areas=[dict(areaRaw=i,options=[dict(optionRaw=10,valueRaw=8000)]) for i in range(6)]))
  out=per_player(person,None,[10]*6,120);self.assertIsNone(out['sixAreaMeanCandidate']);self.assertTrue(out['shapeAreasUnresolved'])
  p=dict(savedDate='2026-01-01',build='x',rows=[person]);h=dict(savedDate='2026-01-01',build='x',rows=[])
  t=dict(instructionsHex=bytes(12).hex(),name='test',sha256='test')
  r=project(p,h,t,1);self.assertFalse(r['currentUiPercentVerified']);self.assertEqual(r['shapeAreasUnresolved'],[6,7])
  h['savedDate']='2026-01-02';self.assertRaises(ValueError,project,p,h,t,1)
if __name__=='__main__':unittest.main()

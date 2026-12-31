import struct,unittest
from saved_player_familiarity import MARKER,decode,parse
def shape(tag=0x1a89,val=9999):
 return bytes([5])+struct.pack('<H',tag)+b'\x01'+bytes([0xf0]*11)+struct.pack('<I',val)
def record():
 return MARKER+struct.pack('<I',2)+shape()+shape(val=9600)+b''.join(struct.pack('<I',2)+struct.pack('<BI',10,5000)+struct.pack('<BI',19,9900) for i in range(6))+struct.pack('<HHB',120,2030,1)
class SavedPlayerFamiliarity(unittest.TestCase):
 def test_shape_duplicates_and_six_areas(self):
  r=decode(b'junk'+record()+b'end');self.assertEqual(len(r['shapes']),2);self.assertEqual(r['shapes'][0]['formationRawHex'],r['shapes'][1]['formationRawHex']);self.assertEqual([x['valueRaw'] for x in r['shapes']],[9999,9600]);self.assertEqual(len(r['areas']),6);self.assertEqual(r['areas'][0]['options'][1]['optionRaw'],19);self.assertEqual(r['areas'][0]['areaReferenceLabel'],'Line of Engagement');self.assertEqual(r['areas'][0]['priorSessionCodeReferenceLabel'],'Passing Style');self.assertEqual(r['recordYearRaw'],2030)
 def test_ambiguity(self):
  self.assertRaises(ValueError,decode,record()+record())
 def test_bad_values_and_bounds(self):
  r=bytearray(record());r[7+15:7+19]=struct.pack('<I',10001);self.assertIsNone(decode(r));self.assertIsNone(decode(record()[:-1]));self.assertIsNone(decode(b'not a record'))
 def test_markers(self):
  r=bytearray(record());r[7]=6;self.assertRaises(ValueError,parse,r,0)
 def test_bad_date(self):
  r=bytearray(record());r[-3:-1]=struct.pack('<H',1500);self.assertIsNone(decode(r))
if __name__=='__main__':unittest.main()

import unittest,struct
from native_attribute_template import decode,ATTR,PERSON,POS
class ATP(unittest.TestCase):
 def synthetic(self):
  b=bytearray(bytes.fromhex('03017074612e010000')+bytes([190,14])+bytes([15]*8)+bytes([1])+bytes([20]*15)+bytes([80]*54));b[59:61]=bytes([85,100]);return bytes(b)
 def test_schema_and_exact_foot_positions(self):
  b=self.synthetic();d=decode(b);self.assertEqual(d['ca'],190);self.assertEqual(len(d['attrs']),52);self.assertEqual(len(d['positions']),15);self.assertEqual(len(d['person']),8);self.assertEqual(d['feet'],(17,20));self.assertEqual(d['attrs']['first_touch'],16);self.assertEqual(d['attrs']['flair'],16);self.assertFalse(d['trait_storage'])
 def test_reject_trailers_and_out_of_range(self):
  b=self.synthetic();self.assertRaises(ValueError,decode,b+bytes(8));self.assertRaises(ValueError,decode,b[:-1]);self.assertRaises(ValueError,decode,b[:-1]+bytes([101]))
if __name__=='__main__':unittest.main()

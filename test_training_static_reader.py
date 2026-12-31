import struct,unittest
try:
    from training_static_reader import JSB
except ImportError:
    raise unittest.SkipTest("Static training reader requires Python 3.14 compression.zstd")
class StaticTraining(unittest.TestCase):
 def test_primitives(self):
  self.assertEqual(JSB(bytes([0x82])).parse(),0)
  self.assertEqual(JSB(bytes([0x72])).parse(),-1)
  self.assertEqual(JSB(bytes([2])+struct.pack('<i',-153)).parse(),-153)
  self.assertEqual(JSB(bytes([0x28])+b'a').parse(),'a')
 def test_duplicate_keys(self):
  with self.assertRaises(ValueError):JSB(bytes([0x3A,1])+b'a'+bytes([0x82,1])+b'a'+bytes([0x82])).parse()
 def test_invalid_framing(self):
  for payload in (b'',bytes([0x28]),bytes([0x82,0x82]),bytes([0xff])):
   with self.assertRaises(ValueError):JSB(payload).parse()

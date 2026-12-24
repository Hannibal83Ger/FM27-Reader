import tempfile,unittest
from pathlib import Path
import reader21
class Tests(unittest.TestCase):
 def test_hash_and_scope(self):
  with tempfile.TemporaryDirectory() as d:
   f=Path(d)/'synthetic.save';f.write_bytes(b'fiction')
   scope={'club_uid':1,'team_id':2,'revision':'synthetic'}
   r={'schema':reader21.SCHEMA,'reader':'0.24.0','wheel_sha256':reader21.WHEEL_SHA,'scope':scope,'source_signature':reader21.stamp(f)}
   r['integrity_sha256']=reader21.report_sha(r)
   self.assertTrue(reader21.validate_report(r,f,scope))
   self.assertFalse(reader21.validate_report(r,f,{'club_uid':999}))
   f.write_bytes(b'changed source');self.assertFalse(reader21.validate_report(r,f,scope))
if __name__=='__main__':unittest.main()

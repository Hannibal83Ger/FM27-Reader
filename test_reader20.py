import pathlib,sys,unittest,struct
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
import reader20 as r
from uid_bridge import correlate
class Memory:
    def __init__(self):self.d={}
    def write(self,a,b):
        for i,v in enumerate(b):self.d[a+i]=v
    def read(self,a,n):
        try:return bytes(self.d[a+i] for i in range(n))
        except KeyError:raise r.ReaderError("UNREADABLE")
class ReaderTests(unittest.TestCase):
    def test_leap_and_flags(self):
        self.assertEqual(r.fmdate(struct.pack("<HH",0x8000|60,2028)),"2028-02-29")
        self.assertIsNone(r.fmdate(struct.pack("<HH",366,2027)))
    def test_unset_date(self):self.assertIsNone(r.fmdate(struct.pack("<HH",0,2028)))
    def test_fm_string_unaligned(self):
        m=Memory();m.write(0x10004,struct.pack("<I",4)+b"Test");self.assertEqual(r.fmtext(m,0x10004),"Test")
    def test_string_invalid_length(self):
        m=Memory();m.write(0x10004,struct.pack("<I",1025));self.assertIsNone(r.fmtext(m,0x10004))
    def test_vector_bounded(self):
        m=Memory();m.write(0x10000,struct.pack("<QQ",0x10080,0x10090));m.write(0x10080,struct.pack("<QQ",0x20000,0x30000))
        self.assertEqual(r.vector(m,0x10000,2),[0x20000,0x30000])
        with self.assertRaises(r.ReaderError):r.vector(m,0x10000,1)
    def test_invalid_pe(self):
        with self.assertRaises(r.ReaderError):r.pe_meta_bytes(bytes(4096))
    def test_role_known_but_flagged(self):
        x=r.candidates("in_possession",1<<4,(1<<1)|(1<<21));self.assertEqual(x["role_code_candidate"]["value"],"CB");self.assertEqual(x["role_code_candidate"]["status"],r.TEST)
    def test_role_no_guess(self):
        x=r.candidates("in_possession",1<<5,1<<1);self.assertIsNone(x["role_code_candidate"]["value"]);self.assertIsNone(x["position_candidate"]["value"])
    def test_slot_pairing_exact(self):
        b=bytearray(0x7d0);b[0x79c:0x79c+11]=bytes([0,1,2,3,4,7,8,5,6,9,10])
        x=r.slot_block(b);self.assertTrue(x["pairing_permutation_0_10"]);self.assertEqual(len(x["out_of_possession"]),11)
        b[0x79c]=1;self.assertFalse(r.slot_block(b)["pairing_permutation_0_10"])
class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.s=[{"save_uid":100,"unique_id":809,"name":"Max Test","birth_date":"2010-01-03"}]
        self.l=[{"native_uid":809,"native_person_id":15,"name":"Max Test","date_of_birth":"2010-01-03"}]
        self.c={"save_club_uid":10001,"native_club_uid":10001,"save_team_id":20001,"native_team_id":20001,"save_date":"2032-01-01","live_date":"2032-01-02"}
    def test_three_distinct_ids(self):
        a=correlate(self.s,self.l,self.c);self.assertEqual(a["coverage"]["matched"],1);self.assertEqual(a["matched"][0]["save_join_uid"],100);self.assertEqual(a["matched"][0]["native_unique_id"],809);self.assertEqual(a["matched"][0]["live_person_id"],15);self.assertTrue(a["not_an_automatic_data_join"])
    def test_name_is_not_uid(self):
        self.l[0]["native_uid"]=999;self.assertEqual(correlate(self.s,self.l,self.c)["coverage"]["matched"],0)
    def test_uid_reuse(self):
        self.l[0]["date_of_birth"]="2011-01-03";self.assertEqual(correlate(self.s,self.l,self.c)["coverage"]["matched"],0)
    def test_duplicate_identity(self):
        self.l.append(self.l[0].copy());self.assertEqual(correlate(self.s,self.l,self.c)["coverage"]["matched"],0)
    def test_club_mismatch(self):
        self.c["native_club_uid"]=99
        with self.assertRaises(ValueError):correlate(self.s,self.l,self.c)
    def test_future_save(self):
        self.c["live_date"]="2027-01-01"
        with self.assertRaises(ValueError):correlate(self.s,self.l,self.c)
    def test_missing_unique_id(self):
        self.s[0]["unique_id"]=None;self.assertEqual(correlate(self.s,self.l,self.c)["coverage"]["matched"],0)
if __name__=="__main__":unittest.main(verbosity=2)


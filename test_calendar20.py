import datetime as dt, pathlib,struct,sys,unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent))
import calendar20 as c
from test_reader20 import Memory
def record(day,codes):
    d=dt.date.fromisoformat(day);data=bytearray(0x48)
    struct.pack_into("<HH",data,0xc,d.timetuple().tm_yday,d.year)
    for i,arr in enumerate(codes):struct.pack_into("<HHHH",data,0x10+i*8,0xeb00+i*256,*arr)
    return data
class CalendarTests(unittest.TestCase):
    def setUp(self):
        self.mem=Memory();self.witness={
            "2032-05-03":[[1,2,3],[200,301,302],[101,None,106],[108,103,105],[300,500,300],[302,301,300],[7,4,0]],
            "2032-05-10":[[300,301,302],[4,3,2],[5,6,7],[200,300,302],[103,None,105],[107,108,106],[402,500,402]],
            "2032-05-17":[[301,300,200],[102,200,300],[302,103,300],[105,104,300],[106,107,108],[402,500,402],[301,300,300]]}
        for i,(d,days) in enumerate(self.witness.items()):
            arr=[[100 if v is None else v for v in x] for x in days];self.mem.write(0x20000+i*0x100,record(d,arr))
        self.mem.write(0x10000,struct.pack("<QQ",0x11000,0x11018))
        self.mem.write(0x11000,struct.pack("<QQQ",0x20000,0x20100,0x20200))
    def test_exact_61(self):
        hit=c.candidate(self.mem,0x10000,self.witness);self.assertEqual(hit["screen_matched"],61);self.assertEqual(hit["screen_known"],61);self.assertEqual(hit["week_records_unresolved"],0)
    def test_unmapped_raw_preserved(self):
        hit=c.candidate(self.mem,0x10000,self.witness);self.assertEqual(hit["weeks"]["2032-05-03"][2][1],100)
    def test_wrong_week_rejected(self):
        self.mem.write(0x20000,record("2032-05-04",[[301,300,300]]*7))
        self.assertIsNone(c.candidate(self.mem,0x10000,self.witness))
    def test_calendar_mismatch_rejected(self):
        self.mem.write(0x20000,record("2032-05-03",[[301,300,300]]*7))
        self.assertIsNone(c.candidate(self.mem,0x10000,self.witness))
    def test_vacation_raw_not_inferred(self):
        self.mem.write(0x20300,record("2032-05-24",[[300,300,300]]*7));self.mem.write(0x10000,struct.pack("<QQ",0x11000,0x11020));self.mem.write(0x11018,struct.pack("<Q",0x20300))
        hit=c.candidate(self.mem,0x10000,self.witness);self.assertEqual(hit["all_valid_calendar_weeks_RAW_TEST"]["2032-05-24"],[[300]*3]*7)
if __name__=="__main__":unittest.main(verbosity=2)


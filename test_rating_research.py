"""Synthetic FMLENS rating records, no private identities or game data."""
import unittest,struct,zlib,tempfile
from pathlib import Path
from fmlens_archive import Reader
from rating_research import RatingResearch,PLAYER_MASK,decode_stats,read_model,summarize_rating,STAT_FIELDS

def u(n):
    out=bytearray()
    while n>127:out.append((n&127)|128);n>>=7
    return bytes(out)+bytes([n])
def v(n):return u((n<<1) if n>=0 else ((-n<<1)-1))
def text(s):b=s.encode();return u(len(b))+b
def crc(b):return struct.pack('<I',zlib.crc32(b))
def rec(k,b):return bytes([k])+struct.pack('<I',len(b))+crc(b)+b
MODEL=dict(activeBaseline=6700,homeBackgroundInput=.5,awayBackgroundInput=-.5)
PACKED=struct.pack('<f22B4h2B',1.25,*range(1,23),-2,300,-30,10,22,23)

def player():
    return u(PLAYER_MASK)+u((1<<36)-1)+PACKED+v(-2)+v(7)+bytes((255,254,1,4,5,6))+v(6759)+u(0x8000000000000000)+u(32)+bytes((253,2))+v(360)+u(0)+u(1)+b'\x08'*16+bytes((10,20,30,40))
def first(n=1):return b'\x01'+u(7)+u(4)+b'\x02\x01'+player()*n

def fixture(rating=True,bad_index=False):
    mid=text('synthetic-rating');header=b'FMLENS2\0\2\0\r\0';header+=struct.pack('<I',24+len(mid)+4)+bytes(8)+mid;header+=crc(header)
    meta=u(0)+v(0)+u(2)+text('Synthetic Home')+text('Synthetic Away')
    for team,club,name in [(101,201,1),(102,202,2)]:meta+=b'\x01'+u(team)+b'\x01'+u(club)+u(name)+bytes(3)+u(0)+bytes(14)
    meta+=u(0)+b'\x01'+text('2032-01-02')
    prefix=header+rec(1,meta)+(rec(7,v(6700)+struct.pack('<ff',.5,-.5)) if rating else b'')
    data=b'\x03'+v(0)+v(1)+v(1)+v(0)+v(1)+b'\x01'+u(0)+struct.pack('<ff',34,52)+u(3)+v(0)+u(0)+u(3)+v(0)+u(0)+u(2)
    for slot,pid,side in [(0,11,0),(1,12,1)]:
        data+=u(slot)+v(pid)+bytes([side])+struct.pack('<hh',100,200)+u(0)+u(0)
        data+=bytes(int(i==2) for i in range(44) if i!=36)+v(0)
    data+=bytes(6)+(first(2) if rating else b'\x00')+b'\x00'
    comp=zlib.compress(data);block=b'\x02'+struct.pack('<IHiiHIII',0x324b4c42,1,1,1,1,len(data),len(comp),zlib.crc32(data));block+=crc(block)+comp
    index=u(1)+v(1)+v(1)+v(0)+v(0)+u(1)+v(1)+v(1)+u(len(prefix)+(1 if bad_index else 0))+u(len(comp))+u(1)
    return prefix+block+rec(3,index)+rec(4,bytes(8))

class RatingTests(unittest.TestCase):
    def test_stats_order_signed_and_nullable(self):
        a=decode_stats(PACKED);self.assertEqual(len(STAT_FIELDS),29);self.assertEqual(a['openPlayXa'],1.25);self.assertEqual(a['penaltyAttempts'],1);self.assertEqual(a['pressesWon'],22);self.assertEqual(a['shortPassesAttemptedCandidate'],-2);self.assertEqual(a['longPassesAttemptedCandidate'],300);self.assertEqual(a['shortPassesCompletedCandidate'],-30);self.assertEqual(a['sprints'],23)
    def test_keyframe_delta_events(self):
        d=RatingResearch(MODEL);p=[{'slot':1}];r=Reader(first());m=d.read(r,p);self.assertEqual(r.i,len(r.data));self.assertEqual(m,dict(ratingBaseCondition=4,matchPhase=2,eventRewardBranch=1));old=p[0]['ratingResearch'];self.assertEqual(old['internalW25'],-2);self.assertEqual(old['specialW2C'],-1);self.assertEqual(old['inPossessionRoleDuty'],'0x8000000000000000');self.assertEqual(old['rawInternalRating'],6759)
        raw=b'\x01'+u(1)+u(2)+u((1<<0)|(1<<9)|(1<<18))+u(1<<4)+b'\x03'+v(-9)+u(1)+u(1)+b'\x09'*16;r=Reader(raw);m=d.read(r,p);new=p[0]['ratingResearch'];self.assertEqual(r.i,len(raw));self.assertEqual(m['ratingBaseCondition'],6);self.assertEqual(new['stats']['penaltyAttempts'],2);self.assertEqual(new['rawInternalRating'],6750);self.assertEqual(new['ratingEventsRawHex'],('08'*16,'09'*16));self.assertEqual(old['rawInternalRating'],6759)
        d.read(Reader(b'\x01\x00\x00'),p);self.assertIs(p[0]['ratingResearch'],new)
    def test_unavailable_resets_and_rejects_delta(self):
        d=RatingResearch(MODEL);p=[{'slot':1}];d.read(Reader(first()),p);self.assertIsNone(d.read(Reader(b'\x00'),p));self.assertNotIn('ratingResearch',p[0]);self.assertRaises(ValueError,d.read,Reader(b'\x01\x00\x00'),p)
    def test_invalid_keyframe_unknown_mask_model(self):
        p=[{'slot':1}];self.assertRaises(ValueError,RatingResearch(None).read,Reader(first()),p);self.assertRaises(ValueError,RatingResearch(MODEL).read,Reader(b'\x01'+u(7)+u(0)+b'\x00\x00'+u(1<<17)),p)
        d=RatingResearch(MODEL);d.read(Reader(first()),p);self.assertRaises(ValueError,d.read,Reader(b'\x01\x00'+u(1<<18)+u(2)+u(0)),p)
    def test_model_record(self):
        self.assertEqual(read_model(Reader(v(6700)+struct.pack('<ff',.5,-.5))),MODEL);self.assertRaises(ValueError,read_model,Reader(v(10001)+struct.pack('<ff',0.,0.)))
    def test_full_archive_valid_and_absent(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'synthetic.fmlens';p.write_bytes(fixture());a=summarize_rating(p,True);self.assertEqual(a['frames'],1);self.assertEqual(a['playerSamples'],2);self.assertEqual(a['players'][0]['ratingResearch']['stats']['sprints'],23);self.assertEqual(a['ratingModel'],MODEL);self.assertEqual(a['players'][0]['uid'],None)
            p.write_bytes(fixture(False));self.assertEqual(summarize_rating(p)['status'],'NO_RATING_OBSERVATIONS')
    def test_final_index_mismatch(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'synthetic.fmlens';p.write_bytes(fixture(bad_index=True));self.assertRaises(ValueError,summarize_rating,p)
if __name__=='__main__':unittest.main()

"""Invented FMLENS2 wire fixtures; no real capture, player, match or club data."""
import struct,zlib,pathlib,tempfile,time,os,unittest,subprocess,sys,json
from unittest.mock import patch
import matcharchive as m
def u(n):
    b=bytearray()
    while n>=128:b.append((n&127)|128);n>>=7
    b.append(n);return bytes(b)
def v(n):return u((n<<1) if n>=0 else ((-n<<1)-1))
def text(s):
    b=s.encode();return u(len(b))+b
def crc(x):return struct.pack("<I",zlib.crc32(x))
def rec(k,x):return bytes([k])+struct.pack("<I",len(x))+crc(x)+x
def fixture(full=True):
    match=text("synthetic-demo-match")
    header=b"FMLENS2\0\2\0\r\0"
    header+=struct.pack("<I",16+8+len(match)+4)+bytes(8)+match
    header+=crc(header)
    meta=u(0)+v(0)+u(2)+text("Synthetic Home")+text("Synthetic Away")
    for team,club,name in [(101,201,1),(102,202,2)]:
        meta+=b"\x01"+u(team)+b"\x01"+u(club)+u(name)+bytes(3)+u(0)+bytes(14)
    meta+=u(0)+b"\x01"+text("2032-01-02")
    if full:
        data=b"\x03"+v(0)+v(1)+v(1)+v(0)+v(1)+b"\x01"+u(0)+struct.pack("<ff",34,52)
        data+=u(3)+v(0)+u(0)+u(3)+v(0)+u(0)+u(2)
        for slot,pid,side in [(0,11,0),(1,12,1)]:
            data+=u(slot)+v(pid)+bytes([side])+struct.pack("<hh",100,200)+u(0)+u(0)
            for bit in range(44):
                if bit!=36:data+=bytes([int(bit==2)])
            data+=u(0)
        data+=u(0)+u(1)+v(1)+v(1)+struct.pack("<ff",1,2)+b"\x00"
        data+=b"".join(v(x) for x in [0,11,-1,-1,99,7,1,1])+u(0)
        data+=u(0)+u(0)+u(0)+u(0)+b"\x00\x00"
    else:data=b"\xff"
    zipdata=zlib.compress(data)
    block=b"\x02"+struct.pack("<IHiiHIII",0x324b4c42,1,1,1,1,len(data),len(zipdata),zlib.crc32(data))
    block+=crc(block)+zipdata
    return header+rec(1,meta)+block+rec(3,u(1)+v(1)+v(1)+v(0)+v(0)+u(1))+rec(4,bytes(8))
class TestArchive(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.base=pathlib.Path(self.tmp.name);self.src=self.base/"src";self.src.mkdir();self.dst=self.base/"dst"
    def put(self,name,raw):
        p=self.src/name;p.write_bytes(raw);os.utime(p,(time.time()-60,time.time()-60));return p
    def test_exact_unknown_and_frames(self):
        raw=fixture();p=self.put("one.fmlens",raw)
        row=m.poll_new(self.src,self.dst,5)[0];self.assertEqual(row["status"],"VERIFIED");self.assertEqual(row["frames"],1);self.assertEqual(row["codes"],{99:1})
        r=m.report(self.dst);self.assertTrue(r["objects"][0]["verified_object_hash"]);self.assertEqual(p.read_bytes(),raw)
        frames=list(m.iter_frames(self.dst,row["sha256"]));self.assertEqual(frames[0]["event_tail"][0]["type"],99);self.assertEqual(len(frames[0]["players"]),2)
    def test_raw_only_and_bad_crc(self):
        self.put("a.fmlens",fixture(False));raw=fixture();self.put("b.fmlens",raw[:-1]+bytes([raw[-1]^1]));r=m.poll_new(self.src,self.dst,5)
        self.assertEqual(r[0]["status"],"RAW_FRAMING_ONLY");self.assertEqual(r[1]["state"],"SKIPPED")
        with self.assertRaises(ValueError):list(m.iter_frames(self.dst,r[0]["sha256"]))
    def test_cache_and_clone(self):
        raw=fixture();self.put("a.fmlens",raw);self.put("b.fmlens",raw)
        self.assertEqual([x["state"] for x in m.poll_new(self.src,self.dst,5)],["IMPORTED","DEDUPED"])
        with patch.object(m,"digest",side_effect=AssertionError("unexpected full hash")):
            self.assertEqual([x["state"] for x in m.poll_new(self.src,self.dst,5)],["UNCHANGED","UNCHANGED"])
            self.assertEqual(m.summary_status(self.dst)["archives"],1)
    def test_pending_and_gate(self):
        (self.src/".pending").mkdir();self.put(".pending/a.fmlens",fixture())
        with m.scan_gate(self.dst) as ok:
            self.assertTrue(ok);self.assertEqual(m.poll_new(self.src,self.dst,5)[0]["state"],"BUSY")
            cmd=[sys.executable,"-B",str(pathlib.Path(m.__file__)),"--source",str(self.src),"--store",str(self.dst),"--fast-known"]
            self.assertEqual(json.loads(subprocess.run(cmd,capture_output=True,check=True,text=True).stdout)["state"],"BUSY")
        self.assertEqual(m.poll_new(self.src,self.dst,5),[])
if __name__=="__main__":unittest.main(verbosity=2)

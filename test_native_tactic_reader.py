import copy,struct,unittest
from compression import zstd
from native_tactic_reader import decode_tactic,compare_config
from fmf_directory import parse_directory,DirectoryError,HEADER

def tactic(schema):
    extra=int(schema==0x42)
    name=b'Test';style=b'Test'
    b=bytearray(16);b[2:6]=b'cat.';b[9]=schema
    b+=struct.pack('<I',len(name))+name+bytes(12)+bytes((0,0,4,0,0,0))+bytes(range(12))+bytes(1)+struct.pack('<I',len(style))+style+bytes(4)
    for i in range(22):
        h=bytearray(14+extra);h[:3]=bytes((schema,0,2));struct.pack_into('<I',h,3,1<<(i//2));struct.pack_into('<I',h,10+extra,1)
        b+=h+struct.pack('<Q',i+1)+bytes((1 if extra else 2,2,2))+struct.pack('<Q',1<<(i%12))+bytes.fromhex('ff00000000')+bytes(4)+struct.pack('<Q',i+1)
        if i%2:b.append(i//2)
    return bytes(b)+bytes(204)

def captured(d):
    c=copy.deepcopy(d);c['instructionsHex']+='00000000'
    for k in ('inPossession','outOfPossession'):
        for slot in c[k]:
            for r in slot['roleInstructions']:
                r['markPosition']=r['markPositionCandidate'];r['markPlayer']=r['markPlayerCandidate']
    return c

def envelope(gap=0, internal_gap=0, bad_marker=False):
    def label(t):return struct.pack('<I',len(t))+t
    def member(stem,offset):return label(stem)+label(b'.tac')+struct.pack('<QQQ',offset,41,20)+bytes(16)
    raw=label(b'Test')+struct.pack('<I',2)+member(b'a',gap)+member(b'b',gap+41+internal_gap)+bytes(4)
    lead=(struct.pack('<II',16,16)+bytes(gap-8)) if gap else b''
    body=lead+bytes(82+internal_gap)
    footer=b'\x02\x01fmf.\x08\x00\x00' if not bad_marker else bytes(9)
    offset=26+len(body)+len(footer)
    return HEADER+struct.pack('<Q',offset-18)+bytes(9)+body+footer+zstd.compress(raw)

class NativeTactic(unittest.TestCase):
    def test_schemas(self):
        for schema in (0x42,0x44):
            d=decode_tactic(tactic(schema));self.assertEqual(d['schema'],hex(schema));self.assertEqual(len(d['inPossession']),11);self.assertEqual(len(d['outOfPossession']),11);self.assertFalse(d['trailerDecoded']);self.assertTrue(compare_config(d,captured(d))['exactCapturedConfiguration'])
    def test_wrong_team_role_mapping(self):
        d=decode_tactic(tactic(0x44));c=captured(d)
        c['instructionsHex']='01'+c['instructionsHex'][2:];self.assertFalse(compare_config(d,c)['exactCapturedConfiguration'])
        c=captured(d);c['inPossession'][0]['roleDuty']='0xffff';self.assertEqual(compare_config(d,c)['roleMatches'],21)
        c=captured(d);c['phaseMappingHex']='ff'+c['phaseMappingHex'][2:];self.assertFalse(compare_config(d,c)['exactCapturedConfiguration'])
    def test_instruction_and_missing(self):
        d=decode_tactic(tactic(0x44));c=captured(d);c['outOfPossession'][2]['roleInstructions'][0]['bits']='0xffff';self.assertEqual(compare_config(d,c)['instructionMatches'],21)
        c=captured(d);c['outOfPossession'][2]['roleInstructions']=None;self.assertEqual(compare_config(d,c)['unavailableInstructionSlots'],1);self.assertFalse(compare_config(d,c)['exactCapturedConfiguration'])
    def test_nondefault_marking(self):
        d=decode_tactic(tactic(0x42));d['inPossession'][0]['roleInstructions'][0]['markPositionCandidate']=64
        r=compare_config(d,captured(d));self.assertEqual(r['instructionMatches'],22);self.assertEqual(r['nondefaultMarkingSlots'],1);self.assertFalse(r['exactCapturedConfiguration'])
    def test_malformed(self):
        data=tactic(0x44)
        for b in (data[:100],data[:9]+bytes([0x45])+data[10:], data[:-205]+bytes(205)):
            self.assertRaises((ValueError,struct.error),decode_tactic,b)
    def test_leading_gap_opt_in_only(self):
        data=envelope(48);self.assertRaises(DirectoryError,parse_directory,data);self.assertEqual(parse_directory(data,allow_leading_unreferenced=True)['leading_unreferenced_bytes'],48)
        self.assertEqual(parse_directory(envelope(),allow_leading_unreferenced=True)['leading_unreferenced_bytes'],0);self.assertNotIn('leading_unreferenced_bytes',parse_directory(envelope()))
    def test_invalid_gap_rejected(self):
        for data in (envelope(32),envelope(48,internal_gap=1),envelope(48,bad_marker=True)):
            self.assertRaises(DirectoryError,parse_directory,data,allow_leading_unreferenced=True)

if __name__=='__main__':unittest.main()

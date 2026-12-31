import struct,unittest
from individual_training_reader import decode_record,TRAILER

def fixture(*,focus=True,duplicate=False):
    b=bytearray(600);record=0;start=122;stop=590;t=400
    struct.pack_into('<I',b,129,12);j=160;b[j:j+3]=b"\x01\x02\x01";b[j+3:j+5]=b"\x04\x05";struct.pack_into('<h',b,j+11,47);b[j+3+18]=0x3b
    b[t-15]=2;b[t-10]=0x20;b[t-32]=2;b[t:t+len(TRAILER)]=TRAILER
    if focus:
        j=t-58;b[j:j+2]=b"\x01\x03";b[j+2]=9;b[j+12:j+14]=b"\x01\x01";struct.pack_into('<h',b,j+20,4);b[j-8:j]=b"\x01\x01\x14\x00\x00\xc5\x02\x00"
    if duplicate:b[470:470+len(TRAILER)]=TRAILER
    return bytes(b),record,start,stop

class TrainingRecord(unittest.TestCase):
    def test_controlled_shape(self):
        r=decode_record(*fixture());self.assertEqual(r['intensity_raw'],2);self.assertEqual(r['focus']['known_label'],'Quickness');self.assertEqual(r['oop_role']['known_label'],'Centre Forward');self.assertEqual(r['ip_entries'][0]['known_role_label'],'Target Forward');self.assertEqual(r['trait_training']['known_label'],'Plays One-Twos')
    def test_ambiguous_anchor(self):self.assertEqual(decode_record(*fixture(duplicate=True))['status'],'TRAINING_ANCHOR_UNAVAILABLE')
    def test_absence_does_not_invent_assignment(self):
        r=decode_record(*fixture(focus=False));self.assertIsNone(r['focus']);self.assertIsNone(r['trait_training']);self.assertEqual(r['focus_block_state'],'ABSENT_STRUCTURAL_MARKER')
    def test_unverified_code(self):
        b,*rest=fixture();v=bytearray(b);v[400-58+2]=20;r=decode_record(bytes(v),*rest);self.assertIsNone(r['focus']['known_label']);self.assertEqual(r['focus']['raw'],20)
if __name__=='__main__':unittest.main()

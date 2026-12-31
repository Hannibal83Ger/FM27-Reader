"""Synthetic codec regression for newly retained MatchLens v0.9.2 fields (MIT reference)."""
import struct
import unittest
from fmlens_archive import Reader, tactics


def u(n):
    out = bytearray()
    while n >= 128:
        out.append((n & 127) | 128)
        n >>= 7
    out.append(n)
    return bytes(out)


def v(n):
    return u(2*n if n >= 0 else -2*n-1)


def array(values):
    return b"\x00" if values is None else u(len(values)+1)+b"".join(values)


def blob(data):
    return b"\x00" if data is None else u(len(data)+1)+data


def position():
    instructions = struct.pack("<QQ", 0x1122334455667788, 0x8000000000000001)+u(9)+v(-1)
    applicability = v(42)+struct.pack("<Q", 0x40)
    return u(1)+u(2)+b"\x00\x00"+struct.pack("<Q",0x8)+array([instructions])+array([applicability])


def configuration():
    return (u(1)+blob(bytes(16))+u(55)+blob(b"T")+b"\x00\x04"+blob(bytes(range(11)))
            +array([position()]*11)+array([position()]*11)+array([u(9)+array([position()])])+array(None))


def team():
    return b"\x3f\x00"+configuration()+u(0)+blob(b"\x12\x34")+array([u(5)+u(0x1234)])+b"\x01"+u(0)


class ArchiveFields(unittest.TestCase):
    def test_exact_raw_payload_and_deltas(self):
        ctx=[[],[],{}]
        payload=v(0)+v(0)+u(1)+team()+team()
        first=tactics(Reader(payload),ctx)
        home=first['home']; config=home['processing']; slot=config['inPossession'][0]
        self.assertEqual(slot['roleInstructions'],[{'roleKey':'0x1122334455667788','bits':'0x8000000000000001','markPosition':9,'markPlayer':-1}])
        self.assertEqual(slot['applicability'],[{'instructionId':42,'roleMask':'0x40'}])
        self.assertEqual(config['inPossessionOverrides'][0]['personKey'],9)
        self.assertIsNone(config['outOfPossessionOverrides'])
        self.assertEqual(home['personalOppositionHex'],'1234')
        self.assertEqual(home['positionOpposition'],[{'positionKey':5,'packedInstructions':0x1234}])
        delta=tactics(Reader(v(1)+v(2)+u(2)+b"\x00\x00"),ctx)
        self.assertEqual(delta['home'],home)

if __name__ == '__main__':
    unittest.main()

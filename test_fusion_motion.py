"""Synthetic v2.13 movement keyframe and deltas, no match data."""
import unittest,struct
import fmlens_archive as wire

def u(n):
    out=bytearray()
    while n>127:out.append((n&127)|128);n>>=7
    return bytes(out)+bytes([n])
def v(n):return u((n<<1) if n>=0 else ((-n<<1)-1))
def prefix(flags):return bytes([flags])+v(0)+v(1)+v(1)+v(0)+v(1 if flags&2 else 0)+b'\x01'+u(0)
def tails():return b'\x00'*8

def frame0(speed=300,angle=360,distance=100):
    data=prefix(3)+struct.pack('<ff',34,52)+u(3)+v(0)+u(0)+u(3)+v(0)+u(0)+u(1)
    data+=u(0)+v(11)+b'\x00'+struct.pack('<hh',100,200)+u(speed)+u(angle)
    data+=bytes(int(i==2) for i in range(44) if i!=36)+v(distance)
    return data+tails()
def delta(speed=-25,angle=1,distance=3):
    return prefix(0)+u(0)+u(0)+v(0)+v(0)+b'\x0e'+v(speed)+v(angle)+v(distance)+tails()
class Motion(unittest.TestCase):
    def test_native_signed_delta_unknown_wrap(self):
        rows=[]
        for f in wire.block(1,3,3,wire.Reader(frame0()+delta()+delta(10,1,1))):
            p=f[8][0];rows.append((p['speedCentimetersPerSecond'],p['angleDegrees'],p['distanceM']))
        self.assertEqual(rows,[(300,360,100),(275,None,103),(285,0,104)])
    def test_invalid_keyframe(self):
        for data in (frame0(speed=65536),frame0(angle=362),frame0(distance=-1)):
            with self.assertRaises(ValueError):list(wire.block(1,1,1,wire.Reader(data)))
    def test_invalid_delta(self):
        for data in (delta(speed=-301),delta(angle=181),delta(distance=-101)):
            with self.assertRaises(ValueError):list(wire.block(1,2,2,wire.Reader(frame0()+data)))
if __name__=='__main__':unittest.main()

import contextlib,io,unittest
from nxgn_reader import self_test
class NXGN(unittest.TestCase):
    def test_synthetic_suite(self):
        with contextlib.redirect_stdout(io.StringIO()): self_test()
if __name__=='__main__':unittest.main()

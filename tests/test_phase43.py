import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from phase43_controller import axis, parse_joystick, parse_status, Lines


class TestController(unittest.TestCase):
    def test_axis(self):
        for value, expected in [(0,-127),(512,0),(552,0),(1023,127)]:
            self.assertEqual(axis(value,512),expected)
        self.assertEqual(axis(1023,512,True),-127)

    def test_raw(self):
        self.assertEqual(parse_joystick("512,501,1"),(512,501,False))
        self.assertEqual(parse_joystick("512,501,0"),(512,501,True))
        self.assertTrue(parse_joystick("512,501,1",True)[2])
        self.assertIsNone(parse_joystick("1024,501,1"))
        self.assertIsNone(parse_joystick("1,2"))
        self.assertIsNone(parse_joystick("noise"))

    def test_status(self):
        self.assertEqual(parse_status("STAT,2,1,1,10,9,0,6,50,-50"),
                         (2,1,1,10,9,0,6,50,-50))
        self.assertIsNone(parse_status("STAT,2,1,1,1,2,0,6,0,0"))
        self.assertIsNone(parse_status("STATUS: READY"))

    def test_framing(self):
        lines = Lines()
        self.assertEqual(lines.feed(b"512,5"),[])
        self.assertEqual(lines.feed(b"01,1\r\n"),["512,501,1"])
        self.assertEqual(lines.feed(b"x"*200+b"\nvalid\n"),["valid"])


if __name__ == "__main__":
    unittest.main()

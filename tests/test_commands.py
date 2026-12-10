
import sys
import unittest
import json
import time
from pathlib import Path

# Add src directory to Python import path
sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "src")
)

from commands import create_command, encode_command


class TestCommandGeneration(unittest.TestCase):

    def test_neutral_command(self):
        command = create_command(0, 0, False, True)

        self.assertEqual(command["steering"], 0)
        self.assertEqual(command["throttle"], 0)

    def test_full_left(self):
        command = create_command(-100, 0, False, True)

        self.assertEqual(command["steering"], -127)

    def test_full_right(self):
        command = create_command(100, 0, False, True)

        self.assertEqual(command["steering"], 127)

    def test_full_forward(self):
        command = create_command(0, 100, False, True)

        self.assertEqual(command["throttle"], 127)

    def test_full_reverse(self):
        command = create_command(0, -100, False, True)

        self.assertEqual(command["throttle"], -127)

    def test_partial_steering(self):
        command = create_command(50, 0, False, True)

        self.assertEqual(command["steering"], 64)

    def test_partial_throttle(self):
        command = create_command(0, 50, False, True)

        self.assertEqual(command["throttle"], 64)

    def test_combined_command(self):
        command = create_command(-50, 75, False, True)

        self.assertEqual(command["steering"], -64)
        self.assertEqual(command["throttle"], 95)

    def test_positive_clamping(self):
        command = create_command(200, 200, False, True)

        self.assertEqual(command["steering"], 127)
        self.assertEqual(command["throttle"], 127)

    def test_negative_clamping(self):
        command = create_command(-200, -200, False, True)

        self.assertEqual(command["steering"], -127)
        self.assertEqual(command["throttle"], -127)

    def test_command_mode(self):
        command = create_command(0, 0, False, True)

        self.assertEqual(command["mode"], "manual")

    def test_command_timestamp(self):
        before = time.time()

        command = create_command(0, 0, False, True)

        after = time.time()

        self.assertGreaterEqual(
            command["timestamp"], before
        )

        self.assertLessEqual(
            command["timestamp"], after
        )

    def test_integer_outputs(self):
        command = create_command(33, -67, False, True)

        self.assertIsInstance(command["steering"], int)
        self.assertIsInstance(command["throttle"], int)


class TestCommandSafety(unittest.TestCase):

    def test_emergency_stop(self):
        command = create_command(100, 100, True, True)

        self.assertEqual(command["steering"], 0)
        self.assertEqual(command["throttle"], 0)
        self.assertTrue(command["emergency_stop"])

    def test_disconnected_controller(self):
        command = create_command(100, 100, False, False)

        self.assertEqual(command["steering"], 0)
        self.assertEqual(command["throttle"], 0)
        self.assertFalse(command["connected"])

    def test_stop_and_disconnect(self):
        command = create_command(-100, -100, True, False)

        self.assertEqual(command["steering"], 0)
        self.assertEqual(command["throttle"], 0)
        self.assertTrue(command["emergency_stop"])
        self.assertFalse(command["connected"])

    def test_connected_controller(self):
        command = create_command(50, 50, False, True)

        self.assertTrue(command["connected"])
        self.assertFalse(command["emergency_stop"])

    def test_stop_overrides_reverse(self):
        command = create_command(-100, -100, True, True)

        self.assertEqual(command["steering"], 0)
        self.assertEqual(command["throttle"], 0)

    def test_stop_overrides_out_of_range(self):
        command = create_command(999, -999, True, True)

        self.assertEqual(command["steering"], 0)
        self.assertEqual(command["throttle"], 0)


class TestCommandEncoding(unittest.TestCase):

    def test_json_encoding(self):
        command = create_command(50, 50, False, True)

        encoded = encode_command(command)

        self.assertIsInstance(encoded, str)

    def test_json_roundtrip(self):
        command = create_command(-50, 75, False, True)

        encoded = encode_command(command)
        decoded = json.loads(encoded)

        self.assertEqual(decoded, command)

    def test_required_fields(self):
        command = create_command(0, 0, False, True)

        expected_fields = {
            "timestamp",
            "mode",
            "steering",
            "throttle",
            "emergency_stop",
            "connected"
        }

        self.assertEqual(
            set(command.keys()),
            expected_fields
        )

    def test_encoded_safety_command(self):
        command = create_command(100, 100, True, False)

        decoded = json.loads(
            encode_command(command)
        )

        self.assertEqual(decoded["steering"], 0)
        self.assertEqual(decoded["throttle"], 0)
        self.assertTrue(decoded["emergency_stop"])
        self.assertFalse(decoded["connected"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
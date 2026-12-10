
import sys
import unittest
from pathlib import Path

# Add src directory to Python import path
sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "src")
)

from xbox_controller import (
    steering_command,
    trigger_value
)


class TestXboxSteering(unittest.TestCase):

    def test_center(self):
        self.assertEqual(steering_command(0.0), 0)

    def test_full_left(self):
        self.assertEqual(steering_command(-1.0), -127)

    def test_full_right(self):
        self.assertEqual(steering_command(1.0), 127)

    def test_positive_deadzone(self):
        self.assertEqual(steering_command(0.05), 0)

    def test_negative_deadzone(self):
        self.assertEqual(steering_command(-0.05), 0)

    def test_deadzone_boundary(self):
        self.assertEqual(steering_command(0.08), 0)
        self.assertEqual(steering_command(-0.08), 0)

    def test_partial_right(self):
        self.assertGreater(steering_command(0.5), 0)
        self.assertLess(steering_command(0.5), 127)

    def test_partial_left(self):
        self.assertLess(steering_command(-0.5), 0)
        self.assertGreater(steering_command(-0.5), -127)

    def test_steering_symmetry(self):
        self.assertEqual(
            steering_command(-0.5),
            -steering_command(0.5)
        )

    def test_upper_limit(self):
        self.assertEqual(steering_command(2.0), 127)

    def test_lower_limit(self):
        self.assertEqual(steering_command(-2.0), -127)

    def test_monotonic_steering(self):
        values = [
            steering_command(i / 100)
            for i in range(-100, 101)
        ]

        self.assertEqual(values, sorted(values))


class TestXboxTriggers(unittest.TestCase):

    def test_trigger_released(self):
        self.assertEqual(trigger_value(-1.0), 0.0)

    def test_trigger_fully_pressed(self):
        self.assertAlmostEqual(trigger_value(1.0), 1.0)

    def test_trigger_half_pressed(self):
        self.assertAlmostEqual(
            trigger_value(0.0),
            (0.5 - 0.05) / 0.95
        )

    def test_trigger_deadzone(self):
        self.assertEqual(trigger_value(-0.95), 0.0)

    def test_trigger_above_deadzone(self):
        self.assertGreater(trigger_value(-0.8), 0.0)

    def test_trigger_upper_limit(self):
        self.assertAlmostEqual(trigger_value(2.0), 1.0)

    def test_trigger_lower_limit(self):
        self.assertEqual(trigger_value(-2.0), 0.0)

    def test_trigger_monotonic(self):
        values = [
            trigger_value(i / 100)
            for i in range(-100, 101)
        ]

        self.assertEqual(values, sorted(values))


if __name__ == "__main__":
    unittest.main(verbosity=2)

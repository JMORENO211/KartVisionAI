
"""
KartVision AI
Phase 5.1.6.6 - Hardware Failsafe Unit Tests

These tests require no physical hardware.
They verify host-side status interpretation.
"""

import sys
import unittest

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

if str(ROOT) not in sys.path:

    sys.path.insert(
        0,
        str(ROOT)
    )

from verify_failsafe import (
    BridgeStatus,
    parse_status,
    STOP,
    ARM,
    DRIVE,
)


class TestStatusParser(unittest.TestCase):

    def test_valid_stopped_status(self):

        status = parse_status(
            "STAT,0,1,0,100,100,0,5,0,0"
        )

        self.assertEqual(status.mode, STOP)
        self.assertTrue(status.stopped)
        self.assertTrue(status.connected)
        self.assertTrue(status.neutral)

    def test_valid_arm_status(self):

        status = parse_status(
            "STAT,1,1,0,100,100,0,5,0,0"
        )

        self.assertEqual(status.mode, ARM)
        self.assertFalse(status.stopped)
        self.assertFalse(status.armed)

    def test_valid_drive_status(self):

        status = parse_status(
            "STAT,2,1,1,100,100,0,5,0,0"
        )

        self.assertEqual(status.mode, DRIVE)
        self.assertTrue(status.armed)
        self.assertFalse(status.stopped)

    def test_disconnected_status(self):

        status = parse_status(
            "STAT,0,0,0,100,90,10,5,0,0"
        )

        self.assertFalse(status.connected)
        self.assertTrue(status.stopped)

    def test_one_outstanding_packet(self):

        status = parse_status(
            "STAT,0,1,0,101,100,0,5,0,0"
        )

        self.assertEqual(
            status.outstanding,
            1
        )

    def test_zero_outstanding_packets(self):

        status = parse_status(
            "STAT,0,1,0,101,100,1,5,0,0"
        )

        self.assertEqual(
            status.outstanding,
            0
        )

    def test_invalid_field_count(self):

        with self.assertRaises(ValueError):

            parse_status(
                "STAT,0,1,0"
            )

    def test_extra_field(self):

        with self.assertRaises(ValueError):

            parse_status(
                "STAT,0,1,0,100,100,0,5,0,0,1"
            )

    def test_invalid_prefix(self):

        with self.assertRaises(ValueError):

            parse_status(
                "DATA,0,1,0,100,100,0,5,0,0"
            )

    def test_invalid_mode(self):

        with self.assertRaises(ValueError):

            parse_status(
                "STAT,9,1,0,100,100,0,5,0,0"
            )

    def test_invalid_link_state(self):

        with self.assertRaises(ValueError):

            parse_status(
                "STAT,0,2,0,100,100,0,5,0,0"
            )

    def test_invalid_remote_armed_state(self):

        with self.assertRaises(ValueError):

            parse_status(
                "STAT,0,1,2,100,100,0,5,0,0"
            )

    def test_negative_counter(self):

        with self.assertRaises(ValueError):

            parse_status(
                "STAT,0,1,0,-1,0,0,5,0,0"
            )

    def test_counter_overflow(self):

        with self.assertRaises(ValueError):

            parse_status(
                "STAT,0,1,0,4294967296,0,0,5,0,0"
            )

    def test_negative_rtt(self):

        with self.assertRaises(ValueError):

            parse_status(
                "STAT,0,1,0,100,100,0,-1,0,0"
            )

    def test_non_numeric_counter(self):

        with self.assertRaises(ValueError):

            parse_status(
                "STAT,0,1,0,abc,100,0,5,0,0"
            )

    def test_invalid_steering(self):

        with self.assertRaises(ValueError):

            parse_status(
                "STAT,0,1,0,100,100,0,5,128,0"
            )

    def test_invalid_throttle(self):

        with self.assertRaises(ValueError):

            parse_status(
                "STAT,0,1,0,100,100,0,5,0,-128"
            )

    def test_inconsistent_ack_counter(self):

        with self.assertRaises(ValueError):

            parse_status(
                "STAT,0,1,0,100,101,0,5,0,0"
            )

    def test_too_many_outstanding_packets(self):

        with self.assertRaises(ValueError):

            parse_status(
                "STAT,0,1,0,100,98,0,5,0,0"
            )

    def test_elapsed_seconds_preserved(self):

        status = parse_status(
            "STAT,0,1,0,100,100,0,5,0,0",
            elapsed_seconds=12.5,
        )

        self.assertEqual(
            status.elapsed_seconds,
            12.5
        )

    def test_newline_handling(self):

        status = parse_status(
            "STAT,0,1,0,100,100,0,5,0,0\r\n"
        )

        self.assertTrue(status.stopped)


class TestSafetyState(unittest.TestCase):

    def test_stop_with_remote_armed_is_not_safe_stop(self):

        status = parse_status(
            "STAT,0,1,1,100,100,0,5,0,0"
        )

        self.assertFalse(status.stopped)

    def test_nonzero_steering_is_not_neutral(self):

        status = parse_status(
            "STAT,2,1,1,100,100,0,5,20,0"
        )

        self.assertFalse(status.neutral)
        self.assertFalse(status.armed)

    def test_nonzero_throttle_is_not_neutral(self):

        status = parse_status(
            "STAT,2,1,1,100,100,0,5,0,20"
        )

        self.assertFalse(status.neutral)

    def test_disconnected_drive_is_not_confirmed_armed(self):

        status = parse_status(
            "STAT,2,0,1,100,99,1,5,0,0"
        )

        self.assertFalse(status.armed)

    def test_neutral_arm_requires_gateway_confirmation(self):

        status = parse_status(
            "STAT,2,1,0,100,100,0,5,0,0"
        )

        self.assertFalse(status.armed)

    def test_stopped_state_requires_zero_axes(self):

        status = parse_status(
            "STAT,0,1,0,100,100,0,5,5,5"
        )

        self.assertFalse(status.stopped)

    def test_connected_stop_state(self):

        status = parse_status(
            "STAT,0,1,0,200,199,1,4,0,0"
        )

        self.assertTrue(status.connected)
        self.assertTrue(status.stopped)


if __name__ == "__main__":

    unittest.main(verbosity=2)

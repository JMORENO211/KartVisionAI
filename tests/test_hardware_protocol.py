"""
KartVision AI
Phase 5.2.2 - Hardware Protocol Unit Tests

No hardware connection required.
"""

import sys
import unittest

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"

if str(SRC) not in sys.path:

    sys.path.insert(0, str(SRC))


from hardware_protocol import (
    CommandEncodingError,
    StatusParsingError,
    CounterValidationError,
    FrameBufferError,
    HardwareStatus,
    SerialFrameBuffer,
    OperatingMode,
    encode_stop,
    encode_arm,
    encode_drive,
    validate_axis,
    parse_status,
    calculate_packet_delta,
    is_status_message,
)


VALID_STATUS = (
    "STAT,0,1,0,100,99,1,5,0,0"
)


# ============================================================
# COMMAND ENCODING
# ============================================================

class TestCommandEncoding(unittest.TestCase):

    def test_stop_encoding(self):

        self.assertEqual(
            encode_stop(),
            b"S\n"
        )

    def test_arm_encoding(self):

        self.assertEqual(
            encode_arm(),
            b"A\n"
        )

    def test_default_drive_encoding(self):

        self.assertEqual(
            encode_drive(),
            b"D,0,0\n"
        )

    def test_explicit_neutral_encoding(self):

        self.assertEqual(
            encode_drive(0, 0),
            b"D,0,0\n"
        )

    def test_nonzero_steering_rejected(self):

        with self.assertRaises(CommandEncodingError):

            encode_drive(50, 0)

    def test_nonzero_throttle_rejected(self):

        with self.assertRaises(CommandEncodingError):

            encode_drive(0, 50)

    def test_negative_drive_rejected(self):

        with self.assertRaises(CommandEncodingError):

            encode_drive(-50, -50)

    def test_float_axis_rejected(self):

        with self.assertRaises(CommandEncodingError):

            encode_drive(0.0, 0)

    def test_boolean_axis_rejected(self):

        with self.assertRaises(CommandEncodingError):

            encode_drive(False, False)

    def test_string_axis_rejected(self):

        with self.assertRaises(CommandEncodingError):

            encode_drive("0", "0")

    def test_positive_range_limit(self):

        self.assertEqual(
            validate_axis(127),
            127
        )

    def test_negative_range_limit(self):

        self.assertEqual(
            validate_axis(-127),
            -127
        )

    def test_above_range_rejected(self):

        with self.assertRaises(CommandEncodingError):

            validate_axis(128)

    def test_below_range_rejected(self):

        with self.assertRaises(CommandEncodingError):

            validate_axis(-128)


# ============================================================
# STATUS PARSING
# ============================================================

class TestStatusParsing(unittest.TestCase):

    def test_valid_string(self):

        status = parse_status(
            VALID_STATUS
        )

        self.assertIsInstance(
            status,
            HardwareStatus
        )

    def test_valid_bytes(self):

        status = parse_status(
            VALID_STATUS.encode("ascii")
        )

        self.assertTrue(
            status.reported_stopped
        )

    def test_lf_ending(self):

        status = parse_status(
            VALID_STATUS + "\n"
        )

        self.assertEqual(
            status.sent,
            100
        )

    def test_crlf_ending(self):

        status = parse_status(
            VALID_STATUS + "\r\n"
        )

        self.assertEqual(
            status.acked,
            99
        )

    def test_stop_mode(self):

        status = parse_status(
            VALID_STATUS
        )

        self.assertEqual(
            status.mode,
            OperatingMode.STOP
        )

    def test_arm_mode(self):

        status = parse_status(
            "STAT,1,1,0,100,100,0,5,0,0"
        )

        self.assertEqual(
            status.mode,
            OperatingMode.ARM
        )

    def test_drive_mode(self):

        status = parse_status(
            "STAT,2,1,1,100,100,0,5,0,0"
        )

        self.assertTrue(
            status.reported_armed
        )

    def test_disconnected_status(self):

        status = parse_status(
            "STAT,0,0,0,100,90,10,5,0,0"
        )

        self.assertFalse(status.link)

    def test_initial_zero_counters(self):

        status = parse_status(
            "STAT,0,0,0,0,0,0,0,0,0"
        )

        self.assertIsNone(
            status.delivery_percent
        )

    def test_timestamp_preserved(self):

        status = parse_status(
            VALID_STATUS,
            received_at=10.0
        )

        self.assertEqual(
            status.received_at,
            10.0
        )

    def test_invalid_prefix(self):

        with self.assertRaises(StatusParsingError):

            parse_status(
                "DATA,0,1,0,100,99,1,5,0,0"
            )

    def test_missing_fields(self):

        with self.assertRaises(StatusParsingError):

            parse_status(
                "STAT,0,1,0"
            )

    def test_extra_fields(self):

        with self.assertRaises(StatusParsingError):

            parse_status(
                VALID_STATUS + ",1"
            )

    def test_invalid_mode(self):

        with self.assertRaises(StatusParsingError):

            parse_status(
                "STAT,3,1,0,100,100,0,5,0,0"
            )

    def test_invalid_link(self):

        with self.assertRaises(StatusParsingError):

            parse_status(
                "STAT,0,2,0,100,100,0,5,0,0"
            )

    def test_invalid_armed(self):

        with self.assertRaises(StatusParsingError):

            parse_status(
                "STAT,0,1,2,100,100,0,5,0,0"
            )

    def test_negative_counter(self):

        with self.assertRaises(StatusParsingError):

            parse_status(
                "STAT,0,0,0,-1,0,0,0,0,0"
            )

    def test_counter_overflow(self):

        with self.assertRaises(StatusParsingError):

            parse_status(
                "STAT,0,0,0,4294967296,0,0,0,0,0"
            )

    def test_invalid_positive_steering(self):

        with self.assertRaises(StatusParsingError):

            parse_status(
                "STAT,0,1,0,100,100,0,5,128,0"
            )

    def test_invalid_negative_throttle(self):

        with self.assertRaises(StatusParsingError):

            parse_status(
                "STAT,0,1,0,100,100,0,5,0,-128"
            )

    def test_invalid_rtt(self):

        with self.assertRaises(StatusParsingError):

            parse_status(
                "STAT,0,1,0,100,100,0,61,0,0"
            )

    def test_negative_rtt(self):

        with self.assertRaises(StatusParsingError):

            parse_status(
                "STAT,0,1,0,100,100,0,-1,0,0"
            )

    def test_maximum_rtt_allowed(self):

        status = parse_status(
            "STAT,0,1,0,100,100,0,60,0,0"
        )

        self.assertEqual(status.rtt_ms, 60)

    def test_invalid_encoding(self):

        with self.assertRaises(StatusParsingError):

            parse_status(b"\xff")

    def test_invalid_timestamp(self):

        with self.assertRaises(StatusParsingError):

            parse_status(
                VALID_STATUS,
                received_at=float("nan")
            )

    def test_negative_timestamp(self):

        with self.assertRaises(StatusParsingError):

            parse_status(
                VALID_STATUS,
                received_at=-1
            )

    def test_embedded_newline(self):

        with self.assertRaises(StatusParsingError):

            parse_status(
                VALID_STATUS + "\n" + VALID_STATUS
            )

    def test_non_numeric_field(self):

        with self.assertRaises(StatusParsingError):

            parse_status(
                "STAT,0,1,0,abc,99,1,5,0,0"
            )

    def test_whitespace_field_rejected(self):

        with self.assertRaises(StatusParsingError):

            parse_status(
                "STAT,0,1,0, 100,99,1,5,0,0"
            )

    def test_oversized_status_rejected(self):

        with self.assertRaises(StatusParsingError):

            parse_status(
                "STAT," + "1" * 300
            )

    def test_healthy_link_requires_ack(self):

        with self.assertRaises(StatusParsingError):

            parse_status(
                "STAT,0,1,0,1,0,0,0,0,0"
            )


# ============================================================
# PACKET COUNTERS
# ============================================================

class TestPacketCounters(unittest.TestCase):

    def test_resolved_packets(self):

        status = parse_status(
            VALID_STATUS
        )

        self.assertEqual(
            status.resolved_packets,
            100
        )

    def test_delivery_percent(self):

        status = parse_status(
            VALID_STATUS
        )

        self.assertAlmostEqual(
            status.delivery_percent,
            99.0
        )

    def test_loss_percent(self):

        status = parse_status(
            VALID_STATUS
        )

        self.assertAlmostEqual(
            status.loss_percent,
            1.0
        )

    def test_zero_outstanding(self):

        status = parse_status(
            VALID_STATUS
        )

        self.assertEqual(
            status.outstanding_packets,
            0
        )

    def test_one_outstanding(self):

        status = parse_status(
            "STAT,0,1,0,101,99,1,5,0,0"
        )

        self.assertEqual(
            status.outstanding_packets,
            1
        )

    def test_negative_outstanding(self):

        with self.assertRaises(CounterValidationError):

            parse_status(
                "STAT,0,1,0,100,101,0,5,0,0"
            )

    def test_multiple_outstanding(self):

        with self.assertRaises(CounterValidationError):

            parse_status(
                "STAT,0,1,0,100,98,0,5,0,0"
            )

    def test_zero_resolved_loss_percent(self):

        status = parse_status(
            "STAT,0,0,0,1,0,0,0,0,0"
        )

        self.assertIsNone(
            status.loss_percent
        )


# ============================================================
# SAFETY AND FRESHNESS
# ============================================================

class TestSafetyAndFreshness(unittest.TestCase):

    def setUp(self):

        self.status = parse_status(
            VALID_STATUS,
            received_at=10.0
        )

    def test_reported_neutral(self):

        self.assertTrue(
            self.status.reported_neutral
        )

    def test_status_age(self):

        self.assertAlmostEqual(
            self.status.age_seconds(now=10.1),
            0.1
        )

    def test_fresh_status(self):

        self.assertTrue(
            self.status.is_fresh(now=10.2)
        )

    def test_stale_status(self):

        self.assertFalse(
            self.status.is_fresh(now=10.4)
        )

    def test_confirmed_stop(self):

        self.assertTrue(
            self.status.is_confirmed_stopped(
                now=10.1
            )
        )

    def test_stale_stop_not_confirmed(self):

        self.assertFalse(
            self.status.is_confirmed_stopped(
                now=11.0
            )
        )

    def test_confirmed_remote_armed_false(self):

        self.assertFalse(
            self.status.confirmed_remote_armed(
                now=10.1
            )
        )

    def test_stale_remote_state_unknown(self):

        self.assertIsNone(
            self.status.confirmed_remote_armed(
                now=11.0
            )
        )

    def test_stale_axes_unknown(self):

        self.assertIsNone(
            self.status.confirmed_axes(
                now=11.0
            )
        )

    def test_confirmed_axes(self):

        self.assertEqual(
            self.status.confirmed_axes(
                now=10.1
            ),
            (0, 0)
        )

    def test_confirmed_rtt(self):

        self.assertEqual(
            self.status.confirmed_rtt(
                now=10.1
            ),
            5
        )

    def test_stale_rtt_unknown(self):

        self.assertIsNone(
            self.status.confirmed_rtt(
                now=11.0
            )
        )

    def test_disconnected_stop_not_confirmed(self):

        status = parse_status(
            "STAT,0,0,0,100,90,10,5,0,0",
            received_at=10.0
        )

        self.assertFalse(
            status.is_confirmed_stopped(
                now=10.1
            )
        )

    def test_neutral_armed_state(self):

        status = parse_status(
            "STAT,2,1,1,100,100,0,5,0,0",
            received_at=10.0
        )

        self.assertTrue(
            status.is_confirmed_armed(
                now=10.1
            )
        )

    def test_backward_clock(self):

        with self.assertRaises(StatusParsingError):

            self.status.age_seconds(
                now=9.0
            )

    def test_non_neutral_report_detected(self):

        status = parse_status(
            "STAT,2,1,1,100,100,0,5,10,20",
            received_at=10.0
        )

        self.assertFalse(
            status.is_confirmed_armed(
                now=10.1
            )
        )

    def test_invalid_freshness_timeout(self):

        with self.assertRaises(ValueError):

            self.status.is_fresh(
                now=10.1,
                timeout_ms=0
            )

    def test_remote_armed_while_stop(self):

        status = parse_status(
            "STAT,0,1,1,100,100,0,5,0,0",
            received_at=10.0
        )

        self.assertFalse(
            status.is_confirmed_stopped(
                now=10.1
            )
        )


# ============================================================
# PACKET DELTAS
# ============================================================

class TestPacketDeltas(unittest.TestCase):

    def setUp(self):

        self.previous = parse_status(
            "STAT,0,1,0,100,99,1,5,0,0",
            received_at=10.0
        )

        self.current = parse_status(
            "STAT,0,1,0,150,148,2,5,0,0",
            received_at=11.0
        )

    def test_sent_delta(self):

        delta = calculate_packet_delta(
            self.previous,
            self.current
        )

        self.assertEqual(
            delta.sent,
            50
        )

    def test_ack_delta(self):

        delta = calculate_packet_delta(
            self.previous,
            self.current
        )

        self.assertEqual(
            delta.acked,
            49
        )

    def test_lost_delta(self):

        delta = calculate_packet_delta(
            self.previous,
            self.current
        )

        self.assertEqual(
            delta.lost,
            1
        )

    def test_transmission_frequency(self):

        delta = calculate_packet_delta(
            self.previous,
            self.current
        )

        self.assertAlmostEqual(
            delta.transmission_frequency,
            50.0
        )

    def test_delivery_delta(self):

        delta = calculate_packet_delta(
            self.previous,
            self.current
        )

        self.assertAlmostEqual(
            delta.delivery_percent,
            98.0
        )

    def test_loss_delta(self):

        delta = calculate_packet_delta(
            self.previous,
            self.current
        )

        self.assertAlmostEqual(
            delta.loss_percent,
            2.0
        )

    def test_counter_reset_detected(self):

        current = parse_status(
            "STAT,0,1,0,5,5,0,5,0,0",
            received_at=11.0
        )

        with self.assertRaises(CounterValidationError):

            calculate_packet_delta(
                self.previous,
                current
            )

    def test_equal_timestamps_rejected(self):

        with self.assertRaises(CounterValidationError):

            calculate_packet_delta(
                self.previous,
                self.previous
            )

    def test_previous_pending_packet_resolved(self):

        previous = parse_status(
            "STAT,0,1,0,101,100,0,5,0,0",
            received_at=10.0
        )

        current = parse_status(
            "STAT,0,1,0,101,101,0,5,0,0",
            received_at=11.0
        )

        delta = calculate_packet_delta(
            previous,
            current
        )

        self.assertEqual(delta.sent, 0)
        self.assertEqual(delta.acked, 1)
        self.assertEqual(delta.delivery_percent, 100.0)


# ============================================================
# SERIAL FRAMING
# ============================================================

class TestSerialFrameBuffer(unittest.TestCase):

    def test_complete_frame(self):

        buffer = SerialFrameBuffer()

        self.assertEqual(
            buffer.feed(b"HELLO\n"),
            [b"HELLO"]
        )

    def test_fragmented_frame(self):

        buffer = SerialFrameBuffer()

        self.assertEqual(
            buffer.feed(b"HEL"),
            []
        )

        self.assertEqual(
            buffer.feed(b"LO\n"),
            [b"HELLO"]
        )

    def test_multiple_frames(self):

        buffer = SerialFrameBuffer()

        self.assertEqual(
            buffer.feed(b"ONE\nTWO\n"),
            [b"ONE", b"TWO"]
        )

    def test_crlf_frame(self):

        buffer = SerialFrameBuffer()

        self.assertEqual(
            buffer.feed(b"HELLO\r\n"),
            [b"HELLO"]
        )

    def test_empty_frames_ignored(self):

        buffer = SerialFrameBuffer()

        self.assertEqual(
            buffer.feed(b"\n\r\n"),
            []
        )

    def test_partial_frame_preserved(self):

        buffer = SerialFrameBuffer()

        buffer.feed(b"ABC")

        self.assertEqual(
            buffer.buffered_bytes,
            3
        )

    def test_buffer_clear(self):

        buffer = SerialFrameBuffer()

        buffer.feed(b"ABC")

        buffer.clear()

        self.assertEqual(
            buffer.buffered_bytes,
            0
        )

    def test_oversized_complete_frame(self):

        buffer = SerialFrameBuffer(
            max_line_bytes=5,
            max_buffer_bytes=20
        )

        with self.assertRaises(FrameBufferError):

            buffer.feed(b"123456\n")

    def test_oversized_partial_frame(self):

        buffer = SerialFrameBuffer(
            max_line_bytes=5,
            max_buffer_bytes=20
        )

        with self.assertRaises(FrameBufferError):

            buffer.feed(b"123456")

    def test_maximum_length_crlf(self):

        buffer = SerialFrameBuffer(
            max_line_bytes=5,
            max_buffer_bytes=20
        )

        self.assertEqual(
            buffer.feed(b"12345\r"),
            []
        )

        self.assertEqual(
            buffer.feed(b"\n"),
            [b"12345"]
        )

    def test_receive_buffer_overflow(self):

        buffer = SerialFrameBuffer(
            max_line_bytes=5,
            max_buffer_bytes=10
        )

        with self.assertRaises(FrameBufferError):

            buffer.feed(b"12345678901")

        self.assertEqual(
            buffer.buffered_bytes,
            0
        )

    def test_invalid_data_type(self):

        buffer = SerialFrameBuffer()

        with self.assertRaises(TypeError):

            buffer.feed("HELLO\n")


# ============================================================
# MESSAGE CLASSIFICATION
# ============================================================

class TestMessageClassification(unittest.TestCase):

    def test_status_string(self):

        self.assertTrue(
            is_status_message(
                VALID_STATUS
            )
        )

    def test_status_bytes(self):

        self.assertTrue(
            is_status_message(
                VALID_STATUS.encode("ascii")
            )
        )

    def test_boot_message(self):

        self.assertFalse(
            is_status_message(
                "[BOOT 07] Bridge initialization complete"
            )
        )

    def test_invalid_message_type(self):

        self.assertFalse(
            is_status_message(None)
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)
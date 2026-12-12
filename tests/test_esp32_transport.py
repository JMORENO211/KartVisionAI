"""
KartVision AI
Phase 5.2.3 - ESP32 Transport Unit Tests

Hardware-independent verification using fake serial data.

No physical hardware communication is performed.
"""

import sys
import time
import unittest

from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SRC = ROOT / "src"

if str(SRC) not in sys.path:

    sys.path.insert(
        0,
        str(SRC)
    )


from hardware_config import HardwareConfig

from esp32_transport import (
    ESP32Transport,
    ConnectionState,
    TransportError,
    TransportSafetyError,
)

from hardware_protocol import CommandEncodingError


# ============================================================
# FAKE SERIAL DEVICE
# ============================================================

class FakeSerial:

    def __init__(self, **kwargs):

        self.settings = kwargs

        self.is_open = True

        self.writes = []

        self._buffer = bytearray()

        self._sent = 0

        self._acked = 0

        self._last_report = time.monotonic()

        self.silent = False

        self.link = True

        self.steering = 0

        self.throttle = 0

        self.fail_write = False

        self.partial_write = False

        self.malformed = False

        self.freeze_ack = False

    @property
    def in_waiting(self):

        return len(self._buffer)

    def reset_input_buffer(self):

        self._buffer.clear()

    def write(self, data):

        if not self.is_open:

            raise OSError(
                "Serial device closed"
            )

        if self.fail_write:

            raise OSError(
                "Simulated write failure"
            )

        self.writes.append(data)

        if self.partial_write:

            return max(
                0,
                len(data) - 1
            )

        return len(data)

    def read(self, count):

        if not self.is_open:

            raise OSError(
                "Serial device closed"
            )

        now = time.monotonic()

        report_interval = 0.03

        if (
            not self.silent
            and not self._buffer
            and now - self._last_report
            >= report_interval
        ):

            if not self.freeze_ack:

                self._sent += 1

                if self.link:

                    self._acked += 1

            lost = (
                self._sent - self._acked
            )

            if self.malformed:

                message = (
                    "STAT,INVALID\n"
                )

            else:

                message = (
                    f"STAT,0,"
                    f"{int(self.link)},0,"
                    f"{self._sent},"
                    f"{self._acked},"
                    f"{lost},5,"
                    f"{self.steering},"
                    f"{self.throttle}\n"
                )

            self._buffer.extend(
                message.encode("ascii")
            )

            self._last_report = now

        if not self._buffer:

            time.sleep(0.001)

            return b""

        data = bytes(
            self._buffer[:count]
        )

        del self._buffer[:count]

        return data

    def close(self):

        self.is_open = False


# ============================================================
# TEST HELPERS
# ============================================================

def test_configuration():

    return replace(
        HardwareConfig(),
        startup_timeout=0.7,
        status_freshness_timeout_ms=150,
        arm_confirmation_timeout=0.5,
        stop_confirmation_timeout=0.5,
    )


def wait_for(
    predicate,
    timeout=2.0
):

    deadline = (
        time.monotonic()
        + timeout
    )

    while time.monotonic() < deadline:

        if predicate():

            return True

        time.sleep(0.01)

    return False


# ============================================================
# INITIAL STATE TESTS
# ============================================================

class TestInitialTransportState(unittest.TestCase):

    def test_initial_disconnected_state(self):

        transport = ESP32Transport()

        self.assertEqual(
            transport.connection_state,
            ConnectionState.DISCONNECTED,
        )

    def test_initial_serial_not_connected(self):

        snapshot = (
            ESP32Transport().snapshot()
        )

        self.assertFalse(
            snapshot.serial_connected
        )

    def test_initial_link_unhealthy(self):

        snapshot = (
            ESP32Transport().snapshot()
        )

        self.assertFalse(
            snapshot.link_healthy
        )

    def test_initial_remote_state_unknown(self):

        snapshot = (
            ESP32Transport().snapshot()
        )

        self.assertIsNone(
            snapshot.remote_armed
        )

    def test_initial_axes_unknown(self):

        snapshot = (
            ESP32Transport().snapshot()
        )

        self.assertIsNone(
            snapshot.steering
        )

        self.assertIsNone(
            snapshot.throttle
        )

    def test_initial_rtt_unknown(self):

        self.assertIsNone(
            ESP32Transport()
            .snapshot()
            .rtt_ms
        )

    def test_initial_not_running(self):

        self.assertFalse(
            ESP32Transport().is_running
        )

    def test_invalid_config_rejected(self):

        with self.assertRaises(TypeError):

            ESP32Transport(
                config="INVALID"
            )


# ============================================================
# COMMAND SAFETY TESTS
# ============================================================

class TestTransportCommandSafety(unittest.TestCase):

    def setUp(self):

        self.transport = (
            ESP32Transport()
        )

    def test_arm_prohibited(self):

        with self.assertRaises(
            TransportSafetyError
        ):

            self.transport.request_arm()

    def test_nonzero_steering_prohibited(self):

        with self.assertRaises(
            TransportSafetyError
        ):

            self.transport.send_drive(
                50,
                0
            )

    def test_nonzero_throttle_prohibited(self):

        with self.assertRaises(
            TransportSafetyError
        ):

            self.transport.send_drive(
                0,
                50
            )

    def test_neutral_drive_disabled(self):

        with self.assertRaises(
            TransportSafetyError
        ):

            self.transport.send_drive(
                0,
                0
            )

    def test_invalid_axis_rejected(self):

        with self.assertRaises(
            CommandEncodingError
        ):

            self.transport.send_drive(
                128,
                0
            )

    def test_stop_request(self):

        self.transport.request_stop()

        self.assertTrue(
            self.transport
            ._stop_requested.is_set()
        )

    def test_emergency_stop_request(self):

        self.transport.emergency_stop()

        self.assertTrue(
            self.transport
            ._stop_requested.is_set()
        )


# ============================================================
# LIVE WORKER TESTS WITH FAKE SERIAL
# ============================================================

class TestFakeSerialTransport(unittest.TestCase):

    def setUp(self):

        self.fake = FakeSerial()

        self.transport = ESP32Transport(
            config=test_configuration(),
            serial_factory=(
                lambda **kwargs: self.fake
            ),
        )

    def tearDown(self):

        self.transport.disconnect(
            timeout=2.0
        )

    def start_transport(self):

        self.transport.connect()

        self.assertTrue(
            self.transport.wait_until_connected(
                timeout=2.0
            )
        )

    def test_connection_success(self):

        self.start_transport()

        self.assertEqual(
            self.transport.connection_state,
            ConnectionState.CONNECTED,
        )

    def test_status_received(self):

        self.start_transport()

        snapshot = self.transport.snapshot()

        self.assertGreater(
            snapshot.status_messages_received,
            0,
        )

    def test_healthy_link(self):

        self.start_transport()

        self.assertTrue(
            self.transport
            .snapshot()
            .link_healthy
        )

    def test_confirmed_neutral_state(self):

        self.start_transport()

        snapshot = self.transport.snapshot()

        self.assertTrue(
            snapshot.confirmed_stopped
        )

        self.assertFalse(
            snapshot.remote_armed
        )

        self.assertEqual(
            snapshot.steering,
            0,
        )

        self.assertEqual(
            snapshot.throttle,
            0,
        )

    def test_only_stop_commands_transmitted(self):

        self.start_transport()

        time.sleep(0.1)

        self.assertGreater(
            len(self.fake.writes),
            0,
        )

        self.assertTrue(
            all(
                message == b"S\n"
                for message in self.fake.writes
            )
        )

    def test_duplicate_connect_rejected(self):

        self.start_transport()

        with self.assertRaises(
            TransportError
        ):

            self.transport.connect()

    def test_clean_disconnect(self):

        self.start_transport()

        self.assertTrue(
            self.transport.disconnect()
        )

        snapshot = self.transport.snapshot()

        self.assertTrue(
            snapshot.clean_shutdown
        )

        self.assertTrue(
            snapshot.final_neutral_confirmed
        )

        self.assertFalse(
            snapshot.serial_connected
        )

    def test_remote_state_unknown_after_disconnect(self):

        self.start_transport()

        self.transport.disconnect()

        snapshot = self.transport.snapshot()

        self.assertIsNone(
            snapshot.remote_armed
        )

        self.assertIsNone(
            snapshot.steering
        )

        self.assertFalse(
            snapshot.confirmed_stopped
        )

    def test_startup_timeout(self):

        self.fake.silent = True

        self.transport.connect()

        self.assertFalse(
            self.transport.wait_until_connected(
                timeout=2.0
            )
        )

        self.assertEqual(
            self.transport.connection_state,
            ConnectionState.FAULT,
        )

    def test_link_loss_fault(self):

        self.start_transport()

        self.fake.link = False

        self.assertTrue(
            wait_for(
                lambda: (
                    self.transport.connection_state
                    == ConnectionState.FAULT
                )
            )
        )

        self.assertFalse(
            self.transport.snapshot().link_healthy
        )

    def test_stale_status_fault(self):

        self.start_transport()

        self.fake.silent = True

        self.assertTrue(
            wait_for(
                lambda: (
                    self.transport.connection_state
                    == ConnectionState.FAULT
                )
            )
        )

    def test_no_ack_progress_fault(self):

        self.start_transport()

        self.fake.freeze_ack = True

        self.assertTrue(
            wait_for(
                lambda: (
                    self.transport.connection_state
                    == ConnectionState.FAULT
                )
            )
        )

    def test_malformed_status_fault(self):

        self.start_transport()

        self.fake.malformed = True

        self.assertTrue(
            wait_for(
                lambda: (
                    self.transport.connection_state
                    == ConnectionState.FAULT
                )
            )
        )

        self.assertGreater(
            self.transport
            .snapshot()
            .malformed_messages,
            0,
        )

    def test_non_neutral_status_fault(self):

        self.start_transport()

        self.fake.throttle = 20

        self.assertTrue(
            wait_for(
                lambda: (
                    self.transport.connection_state
                    == ConnectionState.FAULT
                )
            )
        )

    def test_serial_write_failure(self):

        self.start_transport()

        self.fake.fail_write = True

        self.assertTrue(
            wait_for(
                lambda: (
                    self.transport.connection_state
                    == ConnectionState.FAULT
                )
            )
        )

    def test_partial_serial_write_failure(self):

        self.fake.partial_write = True

        self.transport.connect()

        self.assertFalse(
            self.transport.wait_until_connected(
                timeout=2.0
            )
        )

        self.assertEqual(
            self.transport.connection_state,
            ConnectionState.FAULT,
        )


# ============================================================
# SERIAL OPEN FAILURE
# ============================================================

class TestSerialOpenFailure(unittest.TestCase):

    def test_serial_open_failure(self):

        def failing_factory(**kwargs):

            raise OSError(
                "Simulated unavailable COM port"
            )

        transport = ESP32Transport(
            config=test_configuration(),
            serial_factory=failing_factory,
        )

        try:

            transport.connect()

            self.assertFalse(
                transport.wait_until_connected(
                    timeout=2.0
                )
            )

            self.assertEqual(
                transport.connection_state,
                ConnectionState.FAULT,
            )

            self.assertIsNotNone(
                transport.last_error
            )

        finally:

            transport.disconnect()


if __name__ == "__main__":

    unittest.main(verbosity=2)
    
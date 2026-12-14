"""
KartVision AI
Phase 5.2.4.3 - Hardware Controller Unit Tests

Tests STOP-only hardware supervision without
requiring a physical ESP32 or serial connection.
"""

import sys
import unittest

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock


sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "src")
)

from esp32_transport import ConnectionState, ESP32Transport
from hardware_controller import HardwareController


class TestHardwareController(unittest.TestCase):

    def setUp(self):

        self.transport = Mock(spec=ESP32Transport)

        self.status = SimpleNamespace(
            connection_state=ConnectionState.CONNECTED,
            serial_connected=True,
            link_healthy=True,
            confirmed_stopped=True,
            remote_armed=False,
            steering=0,
            throttle=0,
            rtt_ms=12,
            error=None,
        )

        self.transport.snapshot.return_value = self.status

        self.controller = HardwareController(
            transport=self.transport
        )

    # ========================================================
    # INITIALIZATION
    # ========================================================

    def test_01_initial_disarmed(self):
        self.assertFalse(self.controller.armed)

    def test_02_initial_emergency_stop(self):
        self.assertTrue(
            self.controller.safety.emergency_stop
        )

    def test_03_initial_stop_reason(self):
        self.assertEqual(
            self.controller.safety.stop_reason,
            "STARTUP"
        )

    def test_04_initial_bench_only(self):
        snapshot = self.controller.snapshot()
        self.assertTrue(snapshot.bench_only)

    def test_05_initial_drive_disabled(self):
        snapshot = self.controller.snapshot()
        self.assertFalse(snapshot.drive_enabled)

    # ========================================================
    # CONNECTION MANAGEMENT
    # ========================================================

    def test_06_connect(self):

        self.controller.connect()

        self.transport.request_stop.assert_called_once()
        self.transport.connect.assert_called_once()

    def test_07_connection_failure(self):

        self.transport.connect.side_effect = RuntimeError(
            "Connection failed"
        )

        with self.assertRaises(RuntimeError):
            self.controller.connect()

        self.assertEqual(
            self.controller.safety.stop_reason,
            "CONNECTION_ERROR"
        )

        self.assertFalse(self.controller.armed)

    def test_08_connected_snapshot(self):

        snapshot = self.controller.snapshot()

        self.assertTrue(snapshot.connected)
        self.assertTrue(snapshot.link_healthy)

    def test_09_disconnected_snapshot(self):

        self.status.connection_state = (
            ConnectionState.DISCONNECTED
        )

        self.status.serial_connected = False

        self.assertFalse(
            self.controller.snapshot().connected
        )

    # ========================================================
    # ARMING RESTRICTIONS
    # ========================================================

    def test_10_arm_rejected(self):

        self.assertFalse(
            self.controller.request_arm()
        )

        self.transport.request_arm.assert_not_called()

    def test_11_arm_rejection_reason(self):

        self.controller.request_arm()

        self.assertEqual(
            self.controller.safety.stop_reason,
            "BENCH_ONLY"
        )

    def test_12_neutral_reset_rejected(self):

        result = self.controller.update(
            steering=0,
            throttle=0,
            reset_requested=True
        )

        self.assertEqual(result, (0, 0))
        self.assertFalse(self.controller.armed)

    # ========================================================
    # DRIVE RESTRICTIONS
    # ========================================================

    def test_13_neutral_commands(self):

        self.assertEqual(
            self.controller.update(0, 0),
            (0, 0)
        )

    def test_14_forward_blocked(self):

        self.assertEqual(
            self.controller.update(0, 127),
            (0, 0)
        )

    def test_15_reverse_blocked(self):

        self.assertEqual(
            self.controller.update(0, -127),
            (0, 0)
        )

    def test_16_left_steering_blocked(self):

        self.assertEqual(
            self.controller.update(-127, 0),
            (0, 0)
        )

    def test_17_right_steering_blocked(self):

        self.assertEqual(
            self.controller.update(127, 0),
            (0, 0)
        )

    def test_18_combined_drive_blocked(self):

        self.assertEqual(
            self.controller.update(100, 100),
            (0, 0)
        )

        self.transport.send_drive.assert_not_called()

        self.assertEqual(
            self.controller.safety.stop_reason,
            "DRIVE_BLOCKED"
        )

    # ========================================================
    # EMERGENCY STOP
    # ========================================================

    def test_19_emergency_stop(self):

        self.controller.emergency_stop()

        self.transport.emergency_stop.assert_called_once()

        self.assertFalse(self.controller.armed)

    def test_20_stop_overrides_reset(self):

        self.controller.update(
            stop_requested=True,
            reset_requested=True
        )

        self.assertEqual(
            self.controller.safety.stop_reason,
            "EMERGENCY_STOP"
        )

    def test_21_stop_button(self):

        self.controller.update(
            button_pressed=True
        )

        self.assertEqual(
            self.controller.safety.stop_reason,
            "EMERGENCY_STOP"
        )

    def test_22_input_disconnect(self):

        result = self.controller.update(
            steering=127,
            throttle=127,
            input_connected=False
        )

        self.assertEqual(result, (0, 0))

        self.assertEqual(
            self.controller.safety.stop_reason,
            "INPUT_DISCONNECTED"
        )

    # ========================================================
    # HARDWARE FAILSAFE
    # ========================================================

    def test_23_transport_fault(self):

        self.status.connection_state = (
            ConnectionState.FAULT
        )

        self.controller.update()

        self.assertEqual(
            self.controller.safety.stop_reason,
            "TRANSPORT_FAULT"
        )

    def test_24_hardware_disconnected(self):

        self.status.serial_connected = False

        self.controller.update()

        self.assertEqual(
            self.controller.safety.stop_reason,
            "HARDWARE_DISCONNECTED"
        )

    def test_25_unhealthy_link(self):

        self.status.link_healthy = False

        self.controller.update()

        self.assertEqual(
            self.controller.safety.stop_reason,
            "LINK_UNHEALTHY"
        )

    def test_26_unconfirmed_stop(self):

        self.status.confirmed_stopped = False

        self.controller.update()

        self.assertEqual(
            self.controller.safety.stop_reason,
            "STOP_NOT_CONFIRMED"
        )

    def test_27_unexpected_remote_arm(self):

        self.status.remote_armed = True

        self.controller.update()

        self.assertEqual(
            self.controller.safety.stop_reason,
            "UNEXPECTED_REMOTE_ARM"
        )

        self.transport.emergency_stop.assert_called_once()

    def test_28_reconnection_does_not_arm(self):

        self.status.serial_connected = False

        self.controller.update()

        self.status.serial_connected = True
        self.status.link_healthy = True
        self.status.confirmed_stopped = True

        self.controller.update()

        self.assertFalse(self.controller.armed)

        self.transport.request_arm.assert_not_called()
        self.transport.send_drive.assert_not_called()

    # ========================================================
    # SHUTDOWN
    # ========================================================

    def test_29_shutdown_priority(self):

        result = self.controller.update(
            steering=127,
            throttle=127,
            reset_requested=True,
            stop_requested=True,
            running=False,
        )

        self.assertEqual(result, (0, 0))

        self.assertEqual(
            self.controller.safety.stop_reason,
            "SHUTDOWN"
        )

    def test_30_disconnect(self):

        self.transport.disconnect.return_value = True

        result = self.controller.disconnect(
            timeout=3.0
        )

        self.assertTrue(result)

        self.transport.emergency_stop.assert_called_once()

        self.transport.disconnect.assert_called_once_with(
            timeout=3.0
        )

        self.assertFalse(self.controller.armed)
    def test_31_repeated_updates_do_not_flood_stop(self):

        for _ in range(600):

            self.controller.update()

        self.transport.emergency_stop.assert_called_once()

    def test_32_repeated_drive_requests_do_not_flood(self):

        for _ in range(600):

            result = self.controller.update(
                steering=127,
                throttle=127
            )

            self.assertEqual(
                result,
                (0, 0)
            )

        self.transport.emergency_stop.assert_called_once()

        self.transport.send_drive.assert_not_called()

    def test_33_safety_transition_requests_stop(self):

        self.controller.update()

        self.controller.update(
            input_connected=False
        )

        self.assertEqual(
            self.transport.emergency_stop.call_count,
            2
        )

    def test_34_explicit_emergency_stop_prioritized(self):

        self.controller.update()

        self.controller.emergency_stop()

        self.assertEqual(
            self.transport.emergency_stop.call_count,
            2
        )

    def test_35_repeated_fault_monitoring_no_flood(self):

        self.status.connection_state = (
            ConnectionState.FAULT
        )

        for _ in range(600):

            self.controller.update()

        self.transport.emergency_stop.assert_called_once()

        self.assertFalse(
            self.controller.armed
        )

    def test_36_shutdown_always_requests_stop(self):

        self.controller.update()

        self.transport.disconnect.return_value = True

        self.controller.disconnect()

        self.assertEqual(
            self.transport.emergency_stop.call_count,
            2
        )

        self.transport.disconnect.assert_called_once()

if __name__ == "__main__":
    unittest.main(verbosity=2)

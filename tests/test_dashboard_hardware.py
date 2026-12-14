"""
KartVision AI
Phase 5.2.5.3 - Dashboard Hardware State Tests

Validates hardware visualization state, connectivity,
freshness, safety restrictions, and backward compatibility.

No physical hardware connection is required.
"""

import sys
import unittest

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "src")
)

from dashboard_state import DashboardState


class TestDashboardHardware(unittest.TestCase):

    def setUp(self):

        self.state = DashboardState()

        self.snapshot = SimpleNamespace(
            connection_state="CONNECTED",
            connected=True,
            link_healthy=True,
            confirmed_stopped=True,
            remote_armed=False,
            armed=False,
            emergency_stop=True,
            stop_reason="BENCH_ONLY",
            steering=0,
            throttle=0,
            rtt_ms=6,
            error=None,
            bench_only=True,
            drive_enabled=False,
        )

    # ========================================================
    # DEFAULT STATE
    # ========================================================

    def test_01_monitoring_disabled_by_default(self):

        self.assertFalse(
            self.state.hardware_monitoring_active
        )

    def test_02_initial_connection_state(self):

        self.assertEqual(
            self.state.hardware_connection_state,
            "DISCONNECTED"
        )

    def test_03_initial_link_unhealthy(self):

        self.assertFalse(
            self.state.hardware_link_healthy
        )

    def test_04_initial_stop_unconfirmed(self):

        self.assertFalse(
            self.state.hardware_confirmed_stopped
        )

    def test_05_initial_remote_armed_unknown(self):

        self.assertIsNone(
            self.state.hardware_remote_armed
        )

    def test_06_initial_rtt_unknown(self):

        self.assertIsNone(
            self.state.hardware_rtt_ms
        )

    def test_07_initial_bench_only(self):

        self.assertTrue(
            self.state.hardware_bench_only
        )

    def test_08_initial_drive_disabled(self):

        self.assertFalse(
            self.state.hardware_drive_enabled
        )

    def test_09_initial_status_not_fresh(self):

        self.assertFalse(
            self.state.hardware_status_fresh
        )

    def test_10_initial_link_display(self):

        self.assertEqual(
            self.state.hardware_link_status,
            "NOT MONITORED"
        )

    # ========================================================
    # HEALTHY HARDWARE UPDATE
    # ========================================================

    def test_11_monitoring_activated(self):

        self.state.update_hardware(self.snapshot)

        self.assertTrue(
            self.state.hardware_monitoring_active
        )

    def test_12_connection_state_updated(self):

        self.state.update_hardware(self.snapshot)

        self.assertEqual(
            self.state.hardware_connection_state,
            "CONNECTED"
        )

    def test_13_bridge_connected(self):

        self.state.update_hardware(self.snapshot)

        self.assertTrue(
            self.state.bridge_connected
        )

    def test_14_gateway_connected(self):

        self.state.update_hardware(self.snapshot)

        self.assertTrue(
            self.state.gateway_connected
        )

    def test_15_healthy_link(self):

        self.state.update_hardware(self.snapshot)

        self.assertTrue(
            self.state.hardware_link_healthy
        )

    def test_16_confirmed_gateway_stop(self):

        self.state.update_hardware(self.snapshot)

        self.assertTrue(
            self.state.hardware_confirmed_stopped
        )

    def test_17_remote_disarmed(self):

        self.state.update_hardware(self.snapshot)

        self.assertIs(
            self.state.hardware_remote_armed,
            False
        )

    def test_18_rtt_updated(self):

        self.state.update_hardware(self.snapshot)

        self.assertEqual(
            self.state.hardware_rtt_ms,
            6
        )

    def test_19_rtt_display(self):

        self.state.update_hardware(self.snapshot)

        self.assertEqual(
            self.state.hardware_rtt_display,
            "6 ms"
        )

    def test_20_healthy_link_display(self):

        self.state.update_hardware(self.snapshot)

        self.assertEqual(
            self.state.hardware_link_status,
            "HEALTHY"
        )

    # ========================================================
    # FAILSAFE VISUALIZATION
    # ========================================================

    def test_21_stopped_gateway_display(self):

        self.state.update_hardware(self.snapshot)

        self.assertEqual(
            self.state.hardware_gateway_status,
            "STOPPED"
        )

    def test_22_disconnected_bridge(self):

        self.snapshot.connected = False

        self.state.update_hardware(self.snapshot)

        self.assertFalse(
            self.state.bridge_connected
        )

    def test_23_disconnect_clears_gateway(self):

        self.state.update_hardware(self.snapshot)

        self.snapshot.connected = False

        self.state.update_hardware(self.snapshot)

        self.assertFalse(
            self.state.gateway_connected
        )

    def test_24_disconnect_clears_remote_armed(self):

        self.snapshot.connected = False

        self.state.update_hardware(self.snapshot)

        self.assertIsNone(
            self.state.hardware_remote_armed
        )

    def test_25_disconnect_clears_rtt(self):

        self.snapshot.connected = False

        self.state.update_hardware(self.snapshot)

        self.assertIsNone(
            self.state.hardware_rtt_ms
        )

    def test_26_unhealthy_link(self):

        self.snapshot.link_healthy = False

        self.state.update_hardware(self.snapshot)

        self.assertEqual(
            self.state.hardware_link_status,
            "UNAVAILABLE"
        )

    def test_27_unconfirmed_stop(self):

        self.snapshot.confirmed_stopped = False

        self.state.update_hardware(self.snapshot)

        self.assertEqual(
            self.state.hardware_gateway_status,
            "UNKNOWN"
        )

    def test_28_unexpected_remote_arm(self):

        self.snapshot.remote_armed = True

        self.state.update_hardware(self.snapshot)

        self.assertEqual(
            self.state.hardware_gateway_status,
            "ARMED"
        )

        self.assertFalse(
            self.state.hardware_confirmed_stopped
        )

    def test_29_fault_message_preserved(self):

        self.snapshot.error = "Serial link lost"

        self.state.update_hardware(self.snapshot)

        self.assertEqual(
            self.state.hardware_error,
            "Serial link lost"
        )

    def test_30_stop_reason_preserved(self):

        self.snapshot.stop_reason = "TRANSPORT_FAULT"

        self.state.update_hardware(self.snapshot)

        self.assertEqual(
            self.state.hardware_stop_reason,
            "TRANSPORT_FAULT"
        )

    # ========================================================
    # TIMESTAMP FRESHNESS
    # ========================================================

    def test_31_fresh_hardware_status(self):

        with patch(
            "dashboard_state.monotonic",
            return_value=100.0
        ):

            self.state.update_hardware(self.snapshot)

        with patch(
            "dashboard_state.monotonic",
            return_value=100.1
        ):

            self.assertTrue(
                self.state.hardware_status_fresh
            )

    def test_32_expired_hardware_status(self):

        with patch(
            "dashboard_state.monotonic",
            return_value=100.0
        ):

            self.state.update_hardware(self.snapshot)

        with patch(
            "dashboard_state.monotonic",
            return_value=100.5
        ):

            self.assertFalse(
                self.state.hardware_status_fresh
            )

            self.assertEqual(
                self.state.hardware_link_status,
                "STALE"
            )

    def test_33_stale_gateway_unknown(self):

        with patch(
            "dashboard_state.monotonic",
            return_value=100.0
        ):

            self.state.update_hardware(self.snapshot)

        with patch(
            "dashboard_state.monotonic",
            return_value=101.0
        ):

            self.assertEqual(
                self.state.hardware_gateway_status,
                "UNKNOWN"
            )

    def test_34_stale_rtt_hidden(self):

        with patch(
            "dashboard_state.monotonic",
            return_value=100.0
        ):

            self.state.update_hardware(self.snapshot)

        with patch(
            "dashboard_state.monotonic",
            return_value=101.0
        ):

            self.assertEqual(
                self.state.hardware_rtt_display,
                "N/A"
            )

    def test_35_future_timestamp_rejected(self):

        with patch(
            "dashboard_state.monotonic",
            return_value=100.0
        ):

            self.state.update_hardware(self.snapshot)

        with patch(
            "dashboard_state.monotonic",
            return_value=99.0
        ):

            self.assertFalse(
                self.state.hardware_status_fresh
            )

    # ========================================================
    # BENCH RESTRICTIONS AND COMPATIBILITY
    # ========================================================

    def test_36_bench_mode_display(self):

        self.state.update_hardware(self.snapshot)

        self.assertEqual(
            self.state.hardware_operating_mode,
            "BENCH ONLY"
        )

    def test_37_drive_enabled_claim_rejected(self):

        self.snapshot.drive_enabled = True

        self.state.update_hardware(self.snapshot)

        self.assertFalse(
            self.state.hardware_drive_enabled
        )

    def test_38_vehicle_connection_not_assumed(self):

        self.state.vehicle_connected = True

        self.state.update_hardware(self.snapshot)

        self.assertFalse(
            self.state.vehicle_connected
        )

    def test_39_controller_state_preserved(self):

        self.state.update_connection(
            "xbox",
            True
        )

        self.state.update_hardware(self.snapshot)

        self.assertTrue(
            self.state.xbox_connected
        )

        self.assertTrue(
            self.state.controller_connected
        )

    def test_40_clear_hardware(self):

        self.state.update_hardware(self.snapshot)

        self.state.clear_hardware()

        self.assertFalse(
            self.state.hardware_monitoring_active
        )

        self.assertFalse(
            self.state.bridge_connected
        )

        self.assertFalse(
            self.state.gateway_connected
        )

        self.assertIsNone(
            self.state.hardware_updated_at
        )

        self.assertEqual(
            self.state.hardware_gateway_status,
            "UNKNOWN"
        )

        self.assertEqual(
            self.state.hardware_rtt_display,
            "N/A"
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
"""Hardware-free dashboard integration checks for the STOP-only service."""
from contextlib import redirect_stdout
from dataclasses import replace
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
import sys
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from controller import update_hardware_frame, shutdown_hardware
from dashboard_state import DashboardState
from safety import SafetyController
from hardware_service_protocol import (
    HardwareServiceStatus, HardwareConnectionState, ServiceState,
)
from hardware_service_client import HardwareServiceClient
from test_hardware_service_integration import FakeHardwareSpawnContext


def healthy_status(**changes):
    status = HardwareServiceStatus(
        service_state=ServiceState.RUNNING,
        connection_state=HardwareConnectionState.CONNECTED,
        serial_connected=True, link_healthy=True, confirmed_stopped=True,
        remote_armed=False, rtt_ms=12, status_age_seconds=0.05,
    )
    return replace(status, **changes)


def terminal_status():
    return HardwareServiceStatus(
        service_state=ServiceState.STOPPED,
        connection_state=HardwareConnectionState.DISCONNECTED,
        clean_shutdown=True, final_neutral_confirmed=True,
    )


class TestDashboardServiceState(unittest.TestCase):

    def setUp(self):
        self.state = DashboardState()

    def test_service_snapshot_renders_healthy_gateway(self):
        self.state.update_hardware(healthy_status())
        self.assertEqual(self.state.hardware_connection_state, "CONNECTED")
        self.assertEqual(self.state.hardware_gateway_status, "STOPPED")
        self.assertEqual(self.state.hardware_rtt_display, "12 ms")
        self.assertTrue(self.state.bridge_connected)
        self.assertFalse(self.state.vehicle_connected)
        self.assertFalse(self.state.hardware_drive_enabled)

    def test_starting_snapshot_does_not_confirm_gateway(self):
        self.state.update_hardware(HardwareServiceStatus(service_state=ServiceState.STARTING))
        self.assertEqual(self.state.hardware_connection_state, "CONNECTING")
        self.assertFalse(self.state.hardware_confirmed_stopped)
        self.assertFalse(self.state.hardware_link_healthy)
        self.assertEqual(self.state.hardware_gateway_status, "UNKNOWN")

    def test_service_age_is_preserved_across_repaints(self):
        with patch("dashboard_state.monotonic", return_value=100.0):
            self.state.update_hardware(healthy_status(status_age_seconds=.30))
            self.assertTrue(self.state.hardware_status_fresh)
            self.assertAlmostEqual(self.state.hardware_updated_at, 99.70)
        with patch("dashboard_state.monotonic", return_value=100.06):
            self.assertFalse(self.state.hardware_status_fresh)
            self.assertEqual(self.state.hardware_rtt_display, "N/A")

    def test_stale_service_snapshot_is_not_refreshed(self):
        self.state.update_hardware(healthy_status(status_age_seconds=.50))
        self.assertFalse(self.state.hardware_status_fresh)
        self.assertFalse(self.state.hardware_confirmed_stopped)
        self.assertFalse(self.state.gateway_connected)
        self.assertIsNone(self.state.hardware_remote_armed)

    def test_unknown_service_age_cannot_confirm_stop(self):
        self.state.update_hardware(healthy_status(status_age_seconds=None))
        self.assertFalse(self.state.hardware_status_fresh)
        self.assertEqual(self.state.hardware_gateway_status, "UNKNOWN")

    def test_fault_clears_previous_healthy_state(self):
        self.state.update_hardware(healthy_status())
        self.state.update_hardware(HardwareServiceStatus(
            service_state=ServiceState.FAULT,
            connection_state=HardwareConnectionState.FAULT,
            error="Injected fault",
        ))
        self.assertEqual(self.state.hardware_connection_state, "FAULT")
        self.assertEqual(self.state.hardware_error, "Injected fault")
        self.assertFalse(self.state.gateway_connected)
        self.assertEqual(self.state.hardware_rtt_display, "N/A")

    def test_legacy_snapshot_remains_compatible(self):
        legacy = SimpleNamespace(
            connection_state="CONNECTED", connected=True, link_healthy=True,
            confirmed_stopped=True, remote_armed=False, rtt_ms=5,
            error=None, stop_reason="LEGACY_STOP", bench_only=True,
        )
        self.state.update_hardware(legacy)
        self.assertTrue(self.state.hardware_status_fresh)
        self.assertEqual(self.state.hardware_gateway_status, "STOPPED")
        self.assertEqual(self.state.hardware_stop_reason, "LEGACY_STOP")


class TestDashboardServiceBoundary(unittest.TestCase):

    def setUp(self):
        self.client = Mock()
        self.client.update.return_value = (127, 127)  # defensive neutral output
        self.client.snapshot.return_value = healthy_status()
        self.client.running = False
        self.client.last_error = None
        self.state = DashboardState()
        self.safety = SafetyController()

    def test_nonzero_client_output_is_never_used(self):
        result = update_hardware_frame(self.client, self.state, self.safety, connected=True)
        self.assertEqual(result, (0, 0))
        self.assertFalse(self.safety.armed)
        self.assertEqual(self.client.update.call_args.kwargs["steering"], 0)
        self.assertEqual(self.client.update.call_args.kwargs["throttle"], 0)

    def test_stop_overrides_reset_and_shutdown_forwarded(self):
        update_hardware_frame(self.client, self.state, self.safety,
                              connected=True, reset_requested=True, stop_requested=True)
        self.assertEqual(self.safety.stop_reason, "EMERGENCY_STOP")
        self.assertTrue(self.client.update.call_args.kwargs["stop_requested"])
        update_hardware_frame(self.client, self.state, self.safety, connected=False, running=False)
        self.assertFalse(self.client.update.call_args.kwargs["running"])
        self.assertEqual(self.safety.stop_reason, "SHUTDOWN")

    def test_fault_is_latched_locally(self):
        self.client.snapshot.return_value = HardwareServiceStatus(
            service_state=ServiceState.FAULT,
            connection_state=HardwareConnectionState.FAULT, error="fault")
        update_hardware_frame(self.client, self.state, self.safety, connected=True, reset_requested=True)
        self.assertEqual(self.safety.stop_reason, "HARDWARE_FAULT")
        self.assertFalse(self.safety.armed)

    def test_shutdown_requires_terminal_confirmation(self):
        self.client.snapshot.side_effect = [healthy_status(), terminal_status()]
        self.client.disconnect.return_value = True
        with redirect_stdout(StringIO()):
            self.assertTrue(shutdown_hardware(self.client))
        self.client.disconnect.assert_called_once_with()

    def test_shutdown_runs_even_if_pre_snapshot_raises(self):
        self.client.snapshot.side_effect = [RuntimeError("diagnostic failed"), terminal_status()]
        self.client.disconnect.return_value = True
        with redirect_stdout(StringIO()):
            self.assertTrue(shutdown_hardware(self.client))
        self.client.disconnect.assert_called_once_with()

    def test_false_shutdown_confirmation_rejected(self):
        self.client.snapshot.side_effect = [healthy_status(), terminal_status()]
        self.client.disconnect.return_value = False
        with redirect_stdout(StringIO()):
            self.assertFalse(shutdown_hardware(self.client))


class TestDashboardRealService(unittest.TestCase):

    def test_spawn_worker_continues_through_ui_pause(self):
        context = FakeHardwareSpawnContext()
        client = HardwareServiceClient(context=context)
        self.addCleanup(client.disconnect)
        state = DashboardState()
        safety = SafetyController()
        client.start()
        self.assertTrue(client.wait_until_ready(8), client.last_error)
        update_hardware_frame(client, state, safety, connected=True)
        self.assertEqual(state.hardware_gateway_status, "STOPPED")

        # Simulate an OS window drag longer than the freshness limit.
        time.sleep(1.2)
        self.assertTrue(client.running)
        self.assertFalse(state.hardware_status_fresh)

        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            update_hardware_frame(client, state, safety, connected=True)
            if state.hardware_gateway_status == "STOPPED":
                break
            time.sleep(.02)
        self.assertEqual(state.hardware_gateway_status, "STOPPED")
        self.assertFalse(safety.armed)
        self.assertIsNone(client.last_error)
        with redirect_stdout(StringIO()):
            self.assertTrue(shutdown_hardware(client), client.last_error)


if __name__ == "__main__":
    unittest.main(verbosity=2)

"""Real spawn-process IPC integration tests, without serial or physical hardware."""

import multiprocessing
import os
from pathlib import Path
from queue import Full
import sys
import time
import unittest
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from hardware_service import HardwareService
from hardware_service_client import HardwareServiceClient
from hardware_service_config import HardwareServiceConfig
from hardware_service_protocol import (
    CommandType, HardwareConnectionState, ServiceState,
)


def wait_for(predicate, timeout=8.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return bool(predicate())


class FakeController:
    """Child-local fake, with shared events for deterministic observations."""

    def __init__(self, signals):
        self.signals = signals
        self.transport = self
        self.connected = False
        self.closed = False
        self.samples = 0

    def connect(self):
        self.connected = True

    def emergency_stop(self, reason="EMERGENCY_STOP"):
        if reason == "PRIORITY_EMERGENCY_STOP":
            self.signals["priority_stop"].set()
        if reason == "SERVICE_FAULT":
            self.signals["fault_stop"].set()

    def update(self):
        self.samples += 1
        if self.signals["pause"].is_set():
            self.signals["paused"].set()
            # Bounded artificial pause; never wait indefinitely.
            self.signals["resume"].wait(2.0)
        return (0, 0)

    def snapshot(self):
        fault = self.signals["fault"].is_set() and not self.closed
        healthy = self.connected and not fault
        connection = (
            HardwareConnectionState.FAULT if fault else
            HardwareConnectionState.CONNECTED if self.connected else
            HardwareConnectionState.DISCONNECTED
        )
        return SimpleNamespace(
            connection_state=connection,
            serial_connected=self.connected,
            link_healthy=healthy,
            confirmed_stopped=healthy,
            remote_armed=False if healthy else None,
            rtt_ms=8 if healthy else None,
            status_age_seconds=0.01 if healthy else None,
            commands_sent=self.samples,
            status_messages_received=self.samples,
            malformed_messages=0,
            unexpected_restarts=0,
            clean_shutdown=self.closed,
            final_neutral_confirmed=self.closed and not self.signals["bad_shutdown"].is_set(),
            error="Injected transport fault" if fault else None,
        )

    def disconnect(self, timeout=None):
        self.connected = False
        self.closed = True
        self.signals["disconnected"].set()
        return not self.signals["bad_shutdown"].is_set()


def spawn_test_worker(command_queue, status_queue, emergency_stop_event,
                      shutdown_event, config, shutdown_sender, signals):
    """Top-level spawn entry, executing the production worker with a fake."""
    service = HardwareService(
        command_queue, status_queue, emergency_stop_event, shutdown_event,
        config=config, controller_factory=lambda: FakeController(signals),
        shutdown_sender=shutdown_sender,
    )
    service.run()


class FakeHardwareSpawnContext:
    """Real multiprocessing primitives; replaces only the child entry point."""

    def __init__(self):
        self.context = multiprocessing.get_context("spawn")
        self.signals = {
            name: self.context.Event() for name in (
                "priority_stop", "fault_stop", "disconnected", "fault",
                "bad_shutdown", "pause", "paused", "resume",
            )
        }

    def Queue(self, *args, **kwargs):
        return self.context.Queue(*args, **kwargs)

    def Event(self):
        return self.context.Event()

    def Pipe(self, duplex=False):
        return self.context.Pipe(duplex=duplex)

    def Process(self, *, target, args, **kwargs):
        # Never invoke the production default hardware-controller factory.
        return self.context.Process(
            target=spawn_test_worker, args=(*args, self.signals), **kwargs
        )


class TestHardwareServiceIntegration(unittest.TestCase):
    def setUp(self):
        self.context = FakeHardwareSpawnContext()
        self.signals = self.context.signals
        self.client = HardwareServiceClient(
            config=HardwareServiceConfig(), context=self.context
        )
        self.addCleanup(self.cleanup_worker)
        self.client.start()
        self.assertTrue(
            self.client.wait_until_ready(timeout=8.0), self.client.last_error
        )

    def cleanup_worker(self):
        self.signals["resume"].set()
        try:
            self.client.disconnect(timeout=3.0)
        finally:
            process = self.client._process
            if process is not None and process.is_alive():
                process.kill()
                process.join(2.0)
            if process is not None:
                self.assertFalse(process.is_alive(), "Orphaned worker")

    def test_01_real_process_and_ready(self):
        self.assertNotEqual(self.client._process.pid, os.getpid())
        self.assertTrue(self.client.running)
        status = self.client.snapshot()
        self.assertEqual(status.service_state, ServiceState.RUNNING)
        self.assertTrue(status.confirmed_stopped)
        self.assertFalse(status.remote_armed)

    def test_02_status_request_and_heartbeat_progress(self):
        initial = self.client.snapshot().commands_sent
        self.assertTrue(self.client.request_status())
        self.assertTrue(wait_for(
            lambda: self.client.snapshot().commands_sent > initial
        ))
        # Longer than the parent heartbeat timeout; poll while waiting.
        end = time.monotonic() + 0.8
        while time.monotonic() < end:
            self.client.poll()
            time.sleep(0.02)
        self.assertTrue(self.client.running)
        self.assertTrue(self.client.snapshot().confirmed_stopped)

    def test_03_priority_stop_reaches_worker(self):
        self.assertTrue(self.client.emergency_stop())
        self.assertTrue(self.signals["priority_stop"].wait(2.0))
        self.assertEqual(self.client.update(127, 127), (0, 0))
        self.assertFalse(self.client.request_arm())
        self.assertFalse(self.client.armed)

    def test_04_heartbeat_expiration(self):
        self.client._heartbeat_stop.set()
        self.client._heartbeat_thread.join(1.0)
        self.assertTrue(wait_for(lambda: not self.client.running))
        self.client.poll()
        self.assertTrue(self.signals["fault_stop"].is_set())
        self.assertTrue(self.signals["disconnected"].is_set())
        self.assertIn("heartbeat expired", self.client.last_error or "")
        self.assertFalse(self.client.disconnect())

    def test_05_transport_fault_propagation(self):
        self.signals["fault"].set()
        self.assertTrue(wait_for(
            lambda: (self.client.poll(), self.client.last_error)[1]
        ))
        self.assertIn("Injected transport fault", self.client.last_error)
        self.assertFalse(self.client.snapshot().confirmed_stopped)
        self.assertFalse(self.client.disconnect())

    def test_06_main_thread_pause_does_not_expire_heartbeat(self):
        before = self.client.snapshot().commands_sent
        # Simulate a blocked UI without blocking the background heartbeat.
        time.sleep(1.2)
        self.assertTrue(self.client.running, self.client.last_error)
        self.assertTrue(wait_for(
            lambda: self.client.snapshot().confirmed_stopped
            and self.client.snapshot().commands_sent > before
        ))
        self.assertTrue(self.client.disconnect())

    def test_07_controlled_shutdown_is_idempotent(self):
        self.assertTrue(self.client.disconnect(), self.client.last_error)
        self.assertTrue(self.signals["disconnected"].is_set())
        self.assertFalse(self.client.running)
        self.assertEqual(self.client._process.exitcode, 0)
        self.assertTrue(self.client.snapshot().final_neutral_confirmed)
        self.assertTrue(self.client.disconnect())

    def test_08_unconfirmed_neutral_rejected(self):
        self.signals["bad_shutdown"].set()
        self.assertFalse(self.client.disconnect())
        self.assertFalse(self.client.snapshot().final_neutral_confirmed)
        self.assertFalse(self.client.disconnect())

    def test_09_priority_stop_with_full_command_queue(self):
        self.signals["pause"].set()
        self.assertTrue(self.signals["paused"].wait(2.0))
        # Fill the queue through the real nonblocking client interface.
        try:
            self.assertTrue(any(
                not self.client.request_status()
                for _ in range(self.client.config.command_queue_size + 1)
            ), "Expected queue saturation")
            self.assertTrue(self.client.emergency_stop())
        finally:
            self.signals["resume"].set()
        self.assertTrue(self.signals["priority_stop"].wait(2.0))

    def test_10_saturated_status_queue_preserves_shutdown_confirmation(self):
        # No client polling: periodic responses fill the real status queue.
        self.assertTrue(wait_for(self.client.status_queue.full))
        self.assertTrue(self.client.running)
        self.client.emergency_stop_event.set()
        self.client.shutdown_event.set()
        # Wait for the dedicated pipe before draining any status messages.
        self.assertTrue(self.signals["disconnected"].wait(2.0))
        self.assertTrue(self.client._shutdown_receiver.poll(3.0))
        self.assertTrue(self.client.status_queue.full())
        self.assertTrue(self.client.disconnect(), self.client.last_error)
        self.assertTrue(self.client.snapshot().final_neutral_confirmed)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    unittest.main(verbosity=2)

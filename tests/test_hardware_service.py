"""
KartVision AI
Phase 5.2.5.6.28 - Independent Hardware Service Tests
Version 0.5.4

Tests:
- Service initialization and startup
- Parent heartbeat expiration
- IPC command processing
- Priority emergency STOP events
- Queue saturation
- Hardware fault propagation
- Controlled shutdown

No physical hardware is required.
"""

import sys
import unittest

from pathlib import Path
from queue import Queue, Empty
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock


sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "src")
)


from hardware_service import (
    HardwareService,
    HardwareServiceError,
    ParentHeartbeatError,
)

from hardware_service_config import (
    HardwareServiceConfig,
)

from hardware_service_protocol import (
    CommandType,
    ResponseType,
    ServiceState,
    HardwareConnectionState,
    HardwareServiceStatus,
    ServiceCommand,
    ServiceProtocolError,
)


# ============================================================
# CONTROLLABLE TEST CLOCK
# ============================================================

class FakeClock:

    def __init__(self, initial=100.0):

        self.current = initial

    def __call__(self):

        return self.current

    def advance(self, seconds):

        self.current += seconds


# ============================================================
# SHARED TEST FIXTURE
# ============================================================

class HardwareServiceTestCase(unittest.TestCase):

    def setUp(self):

        self.clock = FakeClock()

        self.command_queue = Queue(maxsize=32)

        self.status_queue = Queue(maxsize=8)

        self.stop_event = Event()

        self.shutdown_event = Event()

        self.config = HardwareServiceConfig()

        self.controller = Mock()

        self.transport = Mock()

        self.controller.transport = self.transport

        self.controller.disconnect.return_value = True

        self.transport_status = SimpleNamespace(

            connection_state=(
                HardwareConnectionState.CONNECTED
            ),

            serial_connected=True,

            link_healthy=True,

            confirmed_stopped=True,

            remote_armed=False,

            steering=0,

            throttle=0,

            rtt_ms=8,

            status_age_seconds=0.100,

            commands_sent=100,

            status_messages_received=50,

            malformed_messages=0,

            unexpected_restarts=0,

            clean_shutdown=False,

            final_neutral_confirmed=False,

            error=None,
        )

        self.transport.snapshot.return_value = (
            self.transport_status
        )

        self.controller_factory = Mock(
            return_value=self.controller
        )

        self.service = HardwareService(

            command_queue=self.command_queue,

            status_queue=self.status_queue,

            emergency_stop_event=self.stop_event,

            shutdown_event=self.shutdown_event,

            config=self.config,

            controller_factory=self.controller_factory,

            clock=self.clock,
        )

    def make_command(
        self,
        command_type,
        sequence=1,
        timestamp=None,
    ):

        if timestamp is None:

            timestamp = self.clock()

        return ServiceCommand(

            command_type=command_type,

            sequence=sequence,

            timestamp=timestamp,
        )

    def start_service(self):

        self.service.start()

    def drain_status_queue(self):

        messages = []

        while True:

            try:

                messages.append(
                    self.status_queue.get_nowait()
                )

            except Empty:

                break

        return messages

    def simulate_clean_shutdown(self):

        self.controller.disconnect.return_value = True

        self.transport_status.connection_state = (
            HardwareConnectionState.DISCONNECTED
        )

        self.transport_status.serial_connected = False

        self.transport_status.link_healthy = False

        self.transport_status.confirmed_stopped = False

        self.transport_status.remote_armed = None

        self.transport_status.rtt_ms = None

        self.transport_status.clean_shutdown = True

        self.transport_status.final_neutral_confirmed = True


# ============================================================
# INITIALIZATION AND STARTUP
# ============================================================

class TestHardwareServiceStartup(
    HardwareServiceTestCase
):

    def test_01_initial_service_state(self):

        self.assertEqual(
            self.service.state,
            ServiceState.CREATED
        )

    def test_02_initial_not_running(self):

        self.assertFalse(
            self.service.running
        )

    def test_03_no_hardware_created_at_initialization(self):

        self.assertIsNone(
            self.service.controller
        )

        self.controller_factory.assert_not_called()

    def test_04_default_snapshot(self):

        status = self.service.snapshot()

        self.assertFalse(status.connected)
        self.assertFalse(status.armed)
        self.assertFalse(status.drive_enabled)
        self.assertTrue(status.emergency_stop)
        self.assertTrue(status.bench_only)

    def test_05_start_creates_controller(self):

        self.start_service()

        self.controller_factory.assert_called_once()

        self.controller.connect.assert_called_once()

        self.assertTrue(self.service.running)

    def test_06_start_requests_stop(self):

        self.start_service()

        self.controller.emergency_stop.assert_called_once_with(
            "SERVICE_STARTUP"
        )

    def test_07_duplicate_start_rejected(self):

        self.start_service()

        with self.assertRaises(HardwareServiceError):

            self.service.start()

    def test_08_ready_response_after_confirmed_connection(self):

        self.start_service()

        self.service._supervise_hardware()

        messages = self.drain_status_queue()

        ready = [
            message
            for message in messages
            if message.response_type
            == ResponseType.READY
        ]

        self.assertEqual(len(ready), 1)

        self.assertTrue(
            ready[0].status.confirmed_stopped
        )

        self.assertEqual(
            self.service.state,
            ServiceState.RUNNING
        )


# ============================================================
# PARENT HEARTBEAT MONITORING
# ============================================================

class TestParentHeartbeat(
    HardwareServiceTestCase
):

    def test_09_initial_heartbeat_registered(self):

        self.start_service()

        self.assertEqual(
            self.service.last_parent_heartbeat,
            self.clock()
        )

    def test_10_fresh_heartbeat_accepted(self):

        self.start_service()

        self.clock.advance(0.100)

        command = self.make_command(
            CommandType.HEARTBEAT
        )

        self.service.process_command(command)

        self.assertEqual(
            self.service.last_parent_heartbeat,
            self.clock()
        )

    def test_11_heartbeat_before_timeout(self):

        self.start_service()

        self.clock.advance(0.490)

        self.service._check_parent_heartbeat()

    def test_12_heartbeat_timeout_boundary(self):

        self.start_service()

        self.clock.advance(0.500)

        with self.assertRaises(ParentHeartbeatError):

            self.service._check_parent_heartbeat()

    def test_13_heartbeat_expiration(self):

        self.start_service()

        self.clock.advance(1.0)

        with self.assertRaises(ParentHeartbeatError):

            self.service._check_parent_heartbeat()

    def test_14_delayed_heartbeat_uses_original_timestamp(self):

        self.start_service()

        self.clock.advance(0.300)

        command = self.make_command(

            CommandType.HEARTBEAT,

            timestamp=100.100
        )

        self.service.process_command(command)

        self.assertAlmostEqual(
            self.service.last_parent_heartbeat,
            100.100
        )

    def test_15_expired_heartbeat_command_rejected(self):

        self.start_service()

        self.clock.advance(1.0)

        command = self.make_command(

            CommandType.HEARTBEAT,

            timestamp=100.0
        )

        with self.assertRaises(ServiceProtocolError):

            self.service.process_command(command)

    def test_16_future_heartbeat_rejected(self):

        self.start_service()

        command = self.make_command(

            CommandType.HEARTBEAT,

            timestamp=self.clock() + 1.0
        )

        with self.assertRaises(ServiceProtocolError):

            self.service.process_command(command)


# ============================================================
# IPC COMMAND PROCESSING
# ============================================================

class TestHardwareServiceCommands(
    HardwareServiceTestCase
):

    def test_17_request_status_response(self):

        self.start_service()

        self.drain_status_queue()

        command = self.make_command(
            CommandType.REQUEST_STATUS
        )

        self.service.process_command(command)

        response = self.status_queue.get_nowait()

        self.assertEqual(
            response.response_type,
            ResponseType.STATUS
        )

        self.assertEqual(
            response.correlation_id,
            command.message_id
        )

    def test_18_invalid_command_type_rejected(self):

        self.start_service()

        with self.assertRaises(ServiceProtocolError):

            self.service.process_command(
                {"command": "ARM"}
            )

    def test_19_repeated_sequence_rejected(self):

        self.start_service()

        command = self.make_command(
            CommandType.HEARTBEAT,
            sequence=1
        )

        self.service.process_command(command)

        with self.assertRaises(ServiceProtocolError):

            self.service.process_command(command)

    def test_20_out_of_order_sequence_rejected(self):

        self.start_service()

        first = self.make_command(
            CommandType.HEARTBEAT,
            sequence=10
        )

        second = self.make_command(
            CommandType.HEARTBEAT,
            sequence=9
        )

        self.service.process_command(first)

        with self.assertRaises(ServiceProtocolError):

            self.service.process_command(second)

    def test_21_sequence_progression(self):

        self.start_service()

        for sequence in range(1, 11):

            command = self.make_command(
                CommandType.HEARTBEAT,
                sequence=sequence
            )

            self.service.process_command(command)

        self.assertEqual(
            self.service.last_command_sequence,
            10
        )

    def test_22_emergency_stop_command(self):

        self.start_service()

        command = self.make_command(
            CommandType.EMERGENCY_STOP
        )

        self.service.process_command(command)

        self.controller.emergency_stop.assert_called_with(
            "OPERATOR_EMERGENCY_STOP"
        )

    def test_23_shutdown_command(self):

        self.start_service()

        command = self.make_command(
            CommandType.SHUTDOWN
        )

        self.service.process_command(command)

        self.assertFalse(self.service.running)

        self.assertEqual(
            self.service.state,
            ServiceState.STOPPING
        )

    def test_24_invalid_queued_command_requests_stop(self):

        self.start_service()

        self.command_queue.put_nowait(
            "INVALID"
        )

        self.service._process_commands()

        self.controller.emergency_stop.assert_called_with(
            "INVALID_IPC_COMMAND"
        )


# ============================================================
# PRIORITY EMERGENCY STOP EVENTS
# ============================================================

class TestPriorityEmergencyStop(
    HardwareServiceTestCase
):

    def test_25_priority_stop_event(self):

        self.start_service()

        self.stop_event.set()

        self.service._check_emergency_stop_event()

        self.controller.emergency_stop.assert_called_with(
            "PRIORITY_EMERGENCY_STOP"
        )

    def test_26_stop_event_processed_once(self):

        self.start_service()

        self.controller.emergency_stop.reset_mock()

        self.stop_event.set()

        for _ in range(100):

            self.service._check_emergency_stop_event()

        self.controller.emergency_stop.assert_called_once_with(
            "PRIORITY_EMERGENCY_STOP"
        )

    def test_27_priority_stop_event_latched(self):

        self.start_service()

        self.stop_event.set()

        self.service._check_emergency_stop_event()

        self.assertTrue(
            self.service.emergency_event_handled
        )

    def test_28_old_emergency_stop_sequence_accepted(self):

        self.start_service()

        heartbeat = self.make_command(
            CommandType.HEARTBEAT,
            sequence=100
        )

        stop = self.make_command(
            CommandType.EMERGENCY_STOP,
            sequence=1
        )

        self.service.process_command(heartbeat)

        self.service.process_command(stop)

        self.controller.emergency_stop.assert_called_with(
            "OPERATOR_EMERGENCY_STOP"
        )

        self.assertEqual(
            self.service.last_command_sequence,
            100
        )

    def test_29_old_shutdown_sequence_accepted(self):

        self.start_service()

        heartbeat = self.make_command(
            CommandType.HEARTBEAT,
            sequence=100
        )

        shutdown = self.make_command(
            CommandType.SHUTDOWN,
            sequence=1
        )

        self.service.process_command(heartbeat)

        self.service.process_command(shutdown)

        self.assertFalse(
            self.service.running
        )

    def test_30_priority_stop_before_queued_heartbeat(self):

        self.start_service()

        self.stop_event.set()

        self.command_queue.put_nowait(
            self.make_command(
                CommandType.HEARTBEAT
            )
        )

        self.service._process_commands()

        self.controller.emergency_stop.assert_called_with(
            "PRIORITY_EMERGENCY_STOP"
        )


# ============================================================
# QUEUE SATURATION
# ============================================================

class TestQueueSaturation(
    HardwareServiceTestCase
):

    def test_31_full_status_queue_does_not_raise(self):

        self.start_service()

        while not self.status_queue.full():

            self.status_queue.put_nowait(
                "FILLER"
            )

        result = self.service.publish_status()

        self.assertFalse(result)

    def test_32_full_status_queue_does_not_stop_service(self):

        self.start_service()

        while not self.status_queue.full():

            self.status_queue.put_nowait(
                "FILLER"
            )

        self.service.publish_status()

        self.assertTrue(
            self.service.running
        )

    def test_33_stop_event_with_full_command_queue(self):

        self.start_service()

        for sequence in range(
            1,
            self.config.command_queue_size + 1
        ):

            self.command_queue.put_nowait(
                self.make_command(
                    CommandType.HEARTBEAT,
                    sequence=sequence
                )
            )

        self.assertTrue(
            self.command_queue.full()
        )

        self.stop_event.set()

        self.service._check_emergency_stop_event()

        self.controller.emergency_stop.assert_called_with(
            "PRIORITY_EMERGENCY_STOP"
        )

    def test_34_stop_event_with_full_status_queue(self):

        self.start_service()

        while not self.status_queue.full():

            self.status_queue.put_nowait(
                "FILLER"
            )

        self.stop_event.set()

        self.service._check_emergency_stop_event()

        self.controller.emergency_stop.assert_called_with(
            "PRIORITY_EMERGENCY_STOP"
        )

    def test_35_shutdown_event_with_full_command_queue(self):

        self.start_service()

        for sequence in range(
            1,
            self.config.command_queue_size + 1
        ):

            self.command_queue.put_nowait(
                self.make_command(
                    CommandType.HEARTBEAT,
                    sequence=sequence
                )
            )

        self.shutdown_event.set()

        self.service._process_commands()

        self.assertFalse(self.service.running)

        self.controller.emergency_stop.assert_called_with(
            "SHUTDOWN"
        )


# ============================================================
# HARDWARE FAULT PROPAGATION
# ============================================================

class TestHardwareServiceFaults(
    HardwareServiceTestCase
):

    def test_36_fault_state_recorded(self):

        self.start_service()

        self.service._set_fault(
            "Transport disconnected"
        )

        self.assertEqual(
            self.service.state,
            ServiceState.FAULT
        )

    def test_37_fault_stops_service_loop(self):

        self.start_service()

        self.service._set_fault(
            "Transport fault"
        )

        self.assertFalse(
            self.service.running
        )

    def test_38_fault_requests_emergency_stop(self):

        self.start_service()

        self.service._set_fault(
            "Transport fault"
        )

        self.controller.emergency_stop.assert_called_with(
            "SERVICE_FAULT"
        )

    def test_39_fault_publishes_error(self):

        self.start_service()

        self.drain_status_queue()

        self.service._set_fault(
            "ESP-NOW link lost"
        )

        messages = self.drain_status_queue()

        errors = [

            message

            for message in messages

            if message.response_type
            == ResponseType.ERROR
        ]

        self.assertEqual(len(errors), 1)

        self.assertEqual(
            errors[0].error,
            "ESP-NOW link lost"
        )

    def test_40_transport_fault_detected(self):

        self.start_service()

        self.transport_status.connection_state = (
            HardwareConnectionState.FAULT
        )

        self.transport_status.serial_connected = False

        self.transport_status.link_healthy = False

        self.transport_status.confirmed_stopped = False

        self.transport_status.error = (
            "STATUS_STALE"
        )

        with self.assertRaisesRegex(
            HardwareServiceError,
            "STATUS_STALE"
        ):

            self.service._supervise_hardware()

    def test_41_unexpected_remote_arm_detected(self):

        self.start_service()

        self.transport_status.remote_armed = True

        with self.assertRaisesRegex(
            HardwareServiceError,
            "Unexpected remote arming"
        ):

            self.service._supervise_hardware()

        self.controller.emergency_stop.assert_called_with(
            "UNEXPECTED_REMOTE_ARM"
        )

    def test_42_fault_error_length_bounded(self):

        self.start_service()

        self.service._set_fault(
            "x" * 5000
        )

        self.assertLessEqual(
            len(self.service.error),
            1024
        )


# ============================================================
# CONTROLLED SHUTDOWN
# ============================================================

class TestHardwareServiceShutdown(
    HardwareServiceTestCase
):

    def test_43_shutdown_requests_stop(self):

        self.start_service()

        self.service.request_shutdown()

        self.controller.emergency_stop.assert_called_with(
            "SHUTDOWN"
        )

    def test_44_shutdown_sets_stopping_state(self):

        self.start_service()

        self.service.request_shutdown()

        self.assertEqual(
            self.service.state,
            ServiceState.STOPPING
        )

        self.assertFalse(
            self.service.running
        )

    def test_45_clean_shutdown_confirmed(self):

        self.start_service()

        self.simulate_clean_shutdown()

        self.service.close()

        self.assertTrue(
            self.service.clean_shutdown
        )

        self.assertTrue(
            self.service.final_neutral_confirmed
        )

        self.assertEqual(
            self.service.state,
            ServiceState.STOPPED
        )

    def test_46_transport_disconnect_called(self):

        self.start_service()

        self.simulate_clean_shutdown()

        self.service.close()

        self.controller.disconnect.assert_called_once_with(
            timeout=self.config.shutdown_timeout
        )

    def test_47_shutdown_complete_response_published(self):

        self.start_service()

        self.drain_status_queue()

        self.simulate_clean_shutdown()

        self.service.close()

        messages = self.drain_status_queue()

        shutdown_responses = [

            message

            for message in messages

            if message.response_type
            == ResponseType.SHUTDOWN_COMPLETE
        ]

        self.assertEqual(
            len(shutdown_responses),
            1
        )

        self.assertTrue(
            shutdown_responses[0]
            .status.final_neutral_confirmed
        )

    def test_48_unconfirmed_shutdown_sets_fault(self):

        self.start_service()

        self.controller.disconnect.return_value = False

        self.transport_status.final_neutral_confirmed = False

        self.service.close()

        self.assertEqual(
            self.service.state,
            ServiceState.FAULT
        )

        self.assertFalse(
            self.service.final_neutral_confirmed
        )

    def test_49_shutdown_exception_sets_fault(self):

        self.start_service()

        self.controller.disconnect.side_effect = (
            RuntimeError("Serial close failed")
        )

        self.service.close()

        self.assertEqual(
            self.service.state,
            ServiceState.FAULT
        )

        self.assertIn(
            "Serial close failed",
            self.service.error
        )

    def test_50_existing_fault_preserved_after_shutdown(self):

        self.start_service()

        self.service._set_fault(
            "Original transport fault"
        )

        self.simulate_clean_shutdown()

        self.service.close()

        self.assertEqual(
            self.service.state,
            ServiceState.FAULT
        )

        self.assertEqual(
            self.service.error,
            "Original transport fault"
        )


# ============================================================
# TEST ENTRY POINT
# ============================================================

if __name__ == "__main__":

    unittest.main(verbosity=2)
    
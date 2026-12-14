"""
KartVision AI
Phase 5.2.5.6.30 - Hardware Service Client Tests
Version 0.5.4

Tests:
- Client initialization and startup
- Heartbeat publication
- Command queue saturation
- Hardware status polling
- Emergency STOP events
- Status freshness
- Worker fault detection
- Shutdown confirmation
- Forced process termination

No physical hardware is required.
"""

import sys
import unittest

from pathlib import Path
from queue import Queue, Empty
from threading import Event
from unittest.mock import Mock, patch


sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "src")
)


from hardware_service_client import (
    HardwareServiceClient,
    HardwareServiceClientError,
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
    ServiceResponse,
)


# ============================================================
# CONTROLLABLE CLOCK
# ============================================================

class FakeClock:

    def __init__(self, initial=100.0):

        self.current = initial

    def __call__(self):

        return self.current

    def advance(self, seconds):

        self.current += seconds


# ============================================================
# SIMULATED MULTIPROCESSING QUEUE
# ============================================================

class FakeQueue(Queue):

    def __init__(self, maxsize=0):

        super().__init__(maxsize=maxsize)

        self.closed = False

        self.cancelled = False

    def close(self):

        self.closed = True

    def cancel_join_thread(self):

        self.cancelled = True


# ============================================================
# SIMULATED WORKER PROCESS
# ============================================================

class FakeProcess:

    def __init__(self, *args, **kwargs):

        self.args = args

        self.kwargs = kwargs

        self.alive = False

        self.exitcode = None

        self.started = False

        self.terminated = False

        self.killed = False

        self.join_calls = []

        self.start_error = None

        self.exit_on_join = True

        self.terminate_stops_worker = True

    def start(self):

        if self.start_error is not None:

            raise self.start_error

        self.started = True

        self.alive = True

    def is_alive(self):

        return self.alive

    def join(self, timeout=None):

        self.join_calls.append(timeout)

        if self.exit_on_join and self.alive:

            self.alive = False

            self.exitcode = 0

    def terminate(self):

        self.terminated = True

        if self.terminate_stops_worker:

            self.alive = False

            self.exitcode = -15

    def kill(self):

        self.killed = True

        self.alive = False

        self.exitcode = -9


# ============================================================
# SIMULATED MULTIPROCESSING CONTEXT
# ============================================================

class FakePipeReader:

    def __init__(self, messages):
        self.messages = messages
        self.closed = False

    def poll(self, timeout=0):
        return bool(self.messages)

    def recv(self):
        if not self.messages:
            raise EOFError()
        return self.messages.pop(0)

    def close(self):
        self.closed = True


class FakePipeWriter:

    def __init__(self, messages):
        self.messages = messages
        self.closed = False

    def send(self, message):
        if self.closed:
            raise OSError("Writer closed")
        self.messages.append(message)

    def close(self):
        self.closed = True


class FakeContext:

    def __init__(self):

        self.process = None

        self.queues = []

        self.events = []

        self.start_error = None

    def Queue(self, maxsize=0):

        queue = FakeQueue(maxsize)

        self.queues.append(queue)

        return queue

    def Event(self):

        event = Event()

        self.events.append(event)

        return event

    def Pipe(self, duplex=False):
        assert duplex is False
        messages = []
        self.pipe_reader = FakePipeReader(messages)
        self.parent_writer = FakePipeWriter(messages)
        # A spawned child owns a separate copy of the sending endpoint.
        self.child_writer = FakePipeWriter(messages)
        return self.pipe_reader, self.parent_writer

    def Process(self, *args, **kwargs):

        self.process = FakeProcess(
            *args,
            **kwargs
        )

        self.process.start_error = (
            self.start_error
        )

        return self.process


# ============================================================
# SHARED CLIENT TEST FIXTURE
# ============================================================

class HardwareServiceClientTestCase(unittest.TestCase):

    def setUp(self):

        self.clock = FakeClock()

        self.context = FakeContext()

        self.config = HardwareServiceConfig()

        self.client = HardwareServiceClient(

            config=self.config,

            context=self.context,

            clock=self.clock,
        )

        # Prevent automatic heartbeat thread execution.
        # Individual tests invoke heartbeat behavior directly.

        self.thread_patcher = patch(
            "hardware_service_client.threading.Thread"
        )

        self.mock_thread_class = (
            self.thread_patcher.start()
        )

        self.addCleanup(
            self.thread_patcher.stop
        )

        self.mock_thread = (
            self.mock_thread_class.return_value
        )

    def start_client(self):

        self.client.start()

    def healthy_status(self):

        return HardwareServiceStatus(

            service_state=ServiceState.RUNNING,

            connection_state=(
                HardwareConnectionState.CONNECTED
            ),

            serial_connected=True,

            link_healthy=True,

            confirmed_stopped=True,

            remote_armed=False,

            rtt_ms=8,

            status_age_seconds=0.050,
        )

    def stopped_status(self):

        return HardwareServiceStatus(

            service_state=ServiceState.STOPPED,

            connection_state=(
                HardwareConnectionState.DISCONNECTED
            ),

            clean_shutdown=True,

            final_neutral_confirmed=True,
        )

    def make_response(
        self,
        response_type=ResponseType.STATUS,
        sequence=1,
        status=None,
        error=None,
        timestamp=None,
    ):

        if timestamp is None:

            timestamp = self.clock()

        if (
            status is None
            and response_type != ResponseType.ERROR
        ):

            status = self.healthy_status()

        return ServiceResponse(

            response_type=response_type,

            sequence=sequence,

            status=status,

            error=error,

            timestamp=timestamp,
        )

    def publish_ready(self):

        response = self.make_response(
            ResponseType.READY
        )

        self.client.status_queue.put_nowait(
            response
        )

        self.client.poll()

    def publish_shutdown(self, status=None):

        if status is None:

            status = self.stopped_status()

        response = self.make_response(

            ResponseType.SHUTDOWN_COMPLETE,

            sequence=100,

            status=status,
        )

        self.context.child_writer.send(
            response
        )

    def drain_commands(self):

        commands = []

        while True:

            try:

                commands.append(
                    self.client.command_queue.get_nowait()
                )

            except Empty:

                break

        return commands


# ============================================================
# INITIALIZATION AND STARTUP
# ============================================================

class TestHardwareClientStartup(
    HardwareServiceClientTestCase
):

    def test_01_initial_not_running(self):

        self.assertFalse(
            self.client.running
        )

    def test_02_initial_not_ready(self):

        self.assertFalse(
            self.client.ready
        )

    def test_03_initial_disarmed(self):

        self.assertFalse(
            self.client.armed
        )

    def test_04_initial_snapshot(self):

        status = self.client.snapshot()

        self.assertEqual(
            status.service_state,
            ServiceState.CREATED
        )

        self.assertFalse(status.connected)

        self.assertTrue(status.emergency_stop)

    def test_05_invalid_config_rejected(self):

        with self.assertRaises(TypeError):

            HardwareServiceClient(
                config="INVALID"
            )

    def test_06_start_creates_worker(self):

        self.start_client()

        self.assertTrue(
            self.context.process.started
        )

        self.assertTrue(
            self.client.running
        )

    def test_07_start_creates_ipc_channels(self):

        self.start_client()

        self.assertEqual(
            self.client.command_queue.maxsize,
            self.config.command_queue_size
        )

        self.assertEqual(
            self.client.status_queue.maxsize,
            self.config.status_queue_size
        )

        self.assertIsNotNone(
            self.client.emergency_stop_event
        )

        self.assertIsNotNone(
            self.client.shutdown_event
        )

    def test_08_start_creates_heartbeat_thread(self):

        self.start_client()

        self.mock_thread_class.assert_called_once()

        self.mock_thread.start.assert_called_once()

    def test_09_duplicate_start_rejected(self):

        self.start_client()

        with self.assertRaises(
            HardwareServiceClientError
        ):

            self.client.start()

    def test_10_worker_start_failure(self):

        self.context.start_error = RuntimeError(
            "Process startup failed"
        )

        with self.assertRaises(
            HardwareServiceClientError
        ):

            self.client.start()

        self.assertIn(
            "Worker startup failed",
            self.client.last_error
        )

        self.assertFalse(
            self.client.running
        )


# ============================================================
# HEARTBEAT AND COMMAND PUBLICATION
# ============================================================

class TestHardwareClientHeartbeat(
    HardwareServiceClientTestCase
):

    def test_11_command_before_start_rejected(self):

        self.assertFalse(
            self.client._send_command(
                CommandType.HEARTBEAT
            )
        )

    def test_12_heartbeat_command_publication(self):

        self.start_client()

        self.assertTrue(
            self.client._send_command(
                CommandType.HEARTBEAT
            )
        )

        command = (
            self.client.command_queue.get_nowait()
        )

        self.assertEqual(
            command.command_type,
            CommandType.HEARTBEAT
        )

    def test_13_command_sequence_starts_at_one(self):

        self.start_client()

        self.client._send_command(
            CommandType.HEARTBEAT
        )

        command = (
            self.client.command_queue.get_nowait()
        )

        self.assertEqual(
            command.sequence,
            1
        )

    def test_14_command_sequence_increases(self):

        self.start_client()

        for _ in range(5):

            self.client._send_command(
                CommandType.HEARTBEAT
            )

        commands = self.drain_commands()

        self.assertEqual(

            [command.sequence for command in commands],

            [1, 2, 3, 4, 5]
        )

    def test_15_full_command_queue_returns_false(self):

        self.start_client()

        for _ in range(
            self.config.command_queue_size
        ):

            self.client._send_command(
                CommandType.HEARTBEAT
            )

        result = self.client._send_command(
            CommandType.HEARTBEAT
        )

        self.assertFalse(result)

    def test_16_heartbeat_loop_sends_command(self):

        self.start_client()

        def stop_after_wait(timeout):

            self.client._heartbeat_stop.set()

            return True

        with patch.object(

            self.client._heartbeat_stop,

            "wait",

            side_effect=stop_after_wait,
        ):

            self.client._heartbeat_loop()

        commands = self.drain_commands()

        self.assertEqual(
            len(commands),
            1
        )

        self.assertEqual(

            commands[0].command_type,

            CommandType.HEARTBEAT
        )

    def test_17_heartbeat_queue_saturation_fault(self):

        self.start_client()

        for _ in range(
            self.config.command_queue_size
        ):

            self.client._send_command(
                CommandType.HEARTBEAT
            )

        self.client._heartbeat_loop()

        self.assertIn(
            "heartbeat queue full",
            self.client.last_error
        )

        self.assertTrue(
            self.client.emergency_stop_event.is_set()
        )

        self.assertTrue(
            self.client.shutdown_event.is_set()
        )

    def test_18_worker_exit_detected_by_heartbeat(self):

        self.start_client()

        self.context.process.alive = False

        self.context.process.exitcode = 1

        self.client._heartbeat_loop()

        self.assertIn(
            "exited unexpectedly",
            self.client.last_error
        )

    def test_19_status_request_publication(self):

        self.start_client()

        self.assertTrue(
            self.client.request_status()
        )

        command = (
            self.client.command_queue.get_nowait()
        )

        self.assertEqual(

            command.command_type,

            CommandType.REQUEST_STATUS
        )

    def test_20_status_request_without_worker(self):

        self.assertFalse(
            self.client.request_status()
        )


# ============================================================
# STATUS POLLING AND RESPONSE PROCESSING
# ============================================================

class TestHardwareClientResponses(
    HardwareServiceClientTestCase
):

    def test_21_poll_before_start(self):

        self.assertEqual(
            self.client.poll(),
            0
        )

    def test_22_poll_empty_queue(self):

        self.start_client()

        self.assertEqual(
            self.client.poll(),
            0
        )

    def test_23_poll_status_response(self):

        self.start_client()

        self.client.status_queue.put_nowait(
            self.make_response()
        )

        self.assertEqual(
            self.client.poll(),
            1
        )

    def test_24_ready_response_sets_ready(self):

        self.start_client()

        self.publish_ready()

        self.assertTrue(
            self.client.ready
        )

    def test_25_healthy_status_snapshot(self):

        self.start_client()

        self.publish_ready()

        status = self.client.snapshot()

        self.assertTrue(status.connected)

        self.assertTrue(status.link_healthy)

        self.assertTrue(status.confirmed_stopped)

        self.assertFalse(status.remote_armed)

    def test_26_status_response_updates_rtt(self):

        self.start_client()

        self.publish_ready()

        self.assertEqual(
            self.client.snapshot().rtt_ms,
            8
        )

    def test_27_invalid_response_sets_fault(self):

        self.start_client()

        self.client.status_queue.put_nowait(
            "INVALID_RESPONSE"
        )

        self.client.poll()

        self.assertIn(
            "Invalid hardware service response",
            self.client.last_error
        )

    def test_28_duplicate_response_ignored(self):

        self.start_client()

        response = self.make_response(
            sequence=1
        )

        self.client._process_response(response)

        self.clock.advance(0.100)

        self.client._process_response(response)

        self.assertEqual(
            self.client._last_status_at,
            response.timestamp
        )

    def test_29_out_of_order_response_ignored(self):

        self.start_client()

        first = self.make_response(
            sequence=10
        )

        second = self.make_response(
            sequence=9
        )

        self.client._process_response(first)

        self.client._process_response(second)

        self.assertEqual(
            self.client._last_response_sequence,
            10
        )

    def test_30_ready_without_healthy_link_rejected(self):

        self.start_client()

        response = self.make_response(

            ResponseType.READY,

            status=HardwareServiceStatus(
                service_state=ServiceState.STARTING
            )
        )

        self.client._process_response(response)

        self.assertFalse(
            self.client.ready
        )


# ============================================================
# EMERGENCY STOP AND SAFETY RESTRICTIONS
# ============================================================

class TestHardwareClientSafety(
    HardwareServiceClientTestCase
):

    def test_31_emergency_stop_before_start(self):

        self.assertFalse(
            self.client.emergency_stop()
        )

    def test_32_emergency_stop_sets_event(self):

        self.start_client()

        self.assertTrue(
            self.client.emergency_stop()
        )

        self.assertTrue(
            self.client.emergency_stop_event.is_set()
        )

    def test_33_emergency_stop_full_command_queue(self):

        self.start_client()

        for _ in range(
            self.config.command_queue_size
        ):

            self.client._send_command(
                CommandType.HEARTBEAT
            )

        self.assertTrue(
            self.client.command_queue.full()
        )

        self.assertTrue(
            self.client.emergency_stop()
        )

        self.assertTrue(
            self.client.emergency_stop_event.is_set()
        )

    def test_34_arm_request_rejected(self):

        self.start_client()

        self.assertFalse(
            self.client.request_arm()
        )

        self.assertFalse(
            self.client.armed
        )

    def test_35_arm_request_sets_stop_event(self):

        self.start_client()

        self.client.request_arm()

        self.assertTrue(
            self.client.emergency_stop_event.is_set()
        )

    def test_36_nonzero_drive_commands_blocked(self):

        self.start_client()

        result = self.client.update(
            steering=127,
            throttle=127
        )

        self.assertEqual(
            result,
            (0, 0)
        )

        self.assertTrue(
            self.client.command_queue.empty()
        )

    def test_37_stop_requested_sets_event(self):

        self.start_client()

        result = self.client.update(
            stop_requested=True
        )

        self.assertEqual(
            result,
            (0, 0)
        )

        self.assertTrue(
            self.client.emergency_stop_event.is_set()
        )

    def test_38_button_pressed_sets_event(self):

        self.start_client()

        self.client.update(
            button_pressed=True
        )

        self.assertTrue(
            self.client.emergency_stop_event.is_set()
        )

    def test_39_input_disconnect_sets_stop_event(self):

        self.start_client()

        self.client.update(
            input_connected=False
        )

        self.assertTrue(
            self.client.emergency_stop_event.is_set()
        )

    def test_40_application_shutdown_sets_events(self):

        self.start_client()

        result = self.client.update(
            running=False
        )

        self.assertEqual(
            result,
            (0, 0)
        )

        self.assertTrue(
            self.client.emergency_stop_event.is_set()
        )

        self.assertTrue(
            self.client.shutdown_event.is_set()
        )


# ============================================================
# STATUS FRESHNESS AND FAULT DETECTION
# ============================================================

class TestHardwareClientFreshness(
    HardwareServiceClientTestCase
):

    def test_41_fresh_status_remains_valid(self):

        self.start_client()

        self.publish_ready()

        self.clock.advance(0.100)

        status = self.client.snapshot()

        self.assertTrue(status.link_healthy)

        self.assertTrue(status.confirmed_stopped)

    def test_42_expired_status_is_not_healthy(self):

        self.start_client()

        self.publish_ready()

        self.clock.advance(0.500)

        status = self.client.snapshot()

        self.assertFalse(status.link_healthy)

        self.assertFalse(status.confirmed_stopped)

    def test_43_expired_status_hides_remote_arming(self):

        self.start_client()

        self.publish_ready()

        self.clock.advance(0.500)

        self.assertIsNone(
            self.client.snapshot().remote_armed
        )

    def test_44_expired_status_hides_rtt(self):

        self.start_client()

        self.publish_ready()

        self.clock.advance(0.500)

        self.assertIsNone(
            self.client.snapshot().rtt_ms
        )

    def test_45_old_queued_status_rejected(self):

        self.start_client()

        response = self.make_response(

            timestamp=self.clock() - 1.0
        )

        self.client._process_response(
            response
        )

        self.assertIsNone(
            self.client._last_status_at
        )

    def test_46_original_publication_timestamp_preserved(self):

        self.start_client()

        response = self.make_response(

            timestamp=self.clock() - 0.100
        )

        self.client._process_response(
            response
        )

        self.assertEqual(

            self.client._last_status_at,

            response.timestamp
        )

    def test_47_effective_transport_status_age(self):

        self.start_client()

        self.publish_ready()

        self.clock.advance(0.100)

        status = self.client.snapshot()

        self.assertAlmostEqual(
            status.status_age_seconds,
            0.150
        )

    def test_48_effective_transport_age_exceeds_limit(self):

        self.start_client()

        status = HardwareServiceStatus(

            service_state=ServiceState.RUNNING,

            connection_state=(
                HardwareConnectionState.CONNECTED
            ),

            serial_connected=True,

            link_healthy=True,

            confirmed_stopped=True,

            remote_armed=False,

            status_age_seconds=0.300,
        )

        self.client._process_response(
            self.make_response(status=status)
        )

        self.clock.advance(0.100)

        result = self.client.snapshot()

        self.assertFalse(result.link_healthy)

        self.assertFalse(result.confirmed_stopped)

    def test_49_service_error_propagation(self):

        self.start_client()

        response = self.make_response(

            ResponseType.ERROR,

            error="ESP-NOW link lost"
        )

        self.client._process_response(response)

        self.assertEqual(
            self.client.last_error,
            "ESP-NOW link lost"
        )

        self.assertEqual(

            self.client.snapshot().service_state,

            ServiceState.FAULT
        )

    def test_50_future_status_sets_fault(self):

        self.start_client()

        response = self.make_response(

            timestamp=self.clock() + 1.0
        )

        self.client._process_response(response)

        self.assertIsNotNone(
            self.client.last_error
        )


# ============================================================
# SHUTDOWN AND PROCESS LIFECYCLE
# ============================================================

class TestHardwareClientShutdown(
    HardwareServiceClientTestCase
):

    def test_51_disconnect_before_start(self):

        self.assertFalse(
            self.client.disconnect()
        )

    def test_52_shutdown_sets_priority_events(self):

        self.start_client()

        stop_event = (
            self.client.emergency_stop_event
        )

        shutdown_event = (
            self.client.shutdown_event
        )

        self.client.disconnect()

        self.assertTrue(
            stop_event.is_set()
        )

        self.assertTrue(
            shutdown_event.is_set()
        )

    def test_53_confirmed_shutdown_success(self):

        self.start_client()

        self.publish_shutdown()

        self.assertTrue(
            self.client.disconnect()
        )

    def test_54_missing_shutdown_response_fails(self):

        self.start_client()

        self.assertFalse(
            self.client.disconnect()
        )

        self.assertIn(

            "Final hardware shutdown not confirmed",

            self.client.last_error
        )

    def test_55_unconfirmed_final_neutral_fails(self):

        self.start_client()

        status = HardwareServiceStatus(

            service_state=ServiceState.FAULT,

            connection_state=(
                HardwareConnectionState.FAULT
            ),

            clean_shutdown=True,

            final_neutral_confirmed=False,
        )

        self.publish_shutdown(
            status=status
        )

        self.assertFalse(
            self.client.disconnect()
        )

    def test_56_heartbeat_thread_joined_on_shutdown(self):

        self.start_client()

        self.publish_shutdown()

        self.client.disconnect()

        self.mock_thread.join.assert_called_once_with(
            timeout=1.0
        )

    def test_57_queues_closed_on_shutdown(self):

        self.start_client()

        command_queue = self.client.command_queue

        status_queue = self.client.status_queue

        self.publish_shutdown()

        self.client.disconnect()

        self.assertTrue(command_queue.closed)

        self.assertTrue(status_queue.closed)

    def test_58_shutdown_timeout_forces_termination(self):

        self.start_client()

        self.context.process.exit_on_join = False

        self.publish_shutdown()

        # Advance the fake clock deterministically
        # so timeout testing cannot hang.

        def advancing_clock():

            self.clock.advance(0.100)

            return self.clock()

        self.client.clock = advancing_clock

        result = self.client.disconnect(
            timeout=0.200
        )

        self.assertTrue(
            self.context.process.terminated
        )

        self.assertFalse(result)

    def test_59_failed_worker_exit_cannot_confirm_shutdown(self):

        self.start_client()

        self.publish_shutdown()

        self.context.process.alive = False

        self.context.process.exitcode = 1

        self.assertFalse(
            self.client.disconnect()
        )

    def test_60_client_cannot_restart_after_disconnect(self):

        self.start_client()

        self.publish_shutdown()

        self.client.disconnect()

        with self.assertRaises(
            HardwareServiceClientError
        ):

            self.client.start()


class TestDedicatedShutdownPipe(HardwareServiceClientTestCase):

    def test_61_parent_closes_sending_endpoint(self):
        self.start_client()
        self.assertTrue(self.context.parent_writer.closed)
        self.assertFalse(self.context.pipe_reader.closed)

    def test_62_receiver_closed_after_confirmation(self):
        self.start_client()
        self.publish_shutdown()
        self.assertTrue(self.client.disconnect())
        self.assertTrue(self.context.pipe_reader.closed)

    def test_63_receiver_closed_after_missing_confirmation(self):
        self.start_client()
        self.assertFalse(self.client.disconnect())
        self.assertTrue(self.context.pipe_reader.closed)

    def test_64_queue_confirmation_cannot_replace_pipe(self):
        self.start_client()
        self.client.status_queue.put_nowait(self.make_response(
            ResponseType.SHUTDOWN_COMPLETE, status=self.stopped_status()
        ))
        self.assertFalse(self.client.disconnect())
        self.assertFalse(self.client.snapshot().final_neutral_confirmed)

    def test_65_wrong_pipe_message_type_rejected(self):
        self.start_client()
        self.context.child_writer.send("INVALID_RESPONSE")
        self.assertFalse(self.client.disconnect())
        self.assertIn("Invalid shutdown confirmation", self.client.last_error)

    def test_66_nonterminal_response_rejected(self):
        self.start_client()
        self.context.child_writer.send(self.make_response())
        self.assertFalse(self.client.disconnect())

    def test_67_future_terminal_response_rejected(self):
        self.start_client()
        self.context.child_writer.send(self.make_response(
            ResponseType.SHUTDOWN_COMPLETE, status=self.stopped_status(),
            timestamp=self.clock() + 1.0,
        ))
        self.assertFalse(self.client.disconnect())

    def test_68_unsolicited_success_rejected(self):
        self.start_client()
        self.publish_shutdown()
        self.client.poll()
        self.assertFalse(self.client.disconnect())

    def test_69_terminal_fault_details_retained(self):
        self.start_client()
        self.publish_shutdown(HardwareServiceStatus(
            service_state=ServiceState.FAULT,
            connection_state=HardwareConnectionState.DISCONNECTED,
            clean_shutdown=True, error="Injected shutdown error",
        ))
        self.assertFalse(self.client.disconnect())
        self.assertEqual(self.client.last_error, "Injected shutdown error")

    def test_70_start_failure_closes_both_parent_endpoints(self):
        self.context.start_error = RuntimeError("Injected startup failure")
        with self.assertRaises(HardwareServiceClientError):
            self.client.start()
        self.assertTrue(self.context.parent_writer.closed)
        self.assertTrue(self.context.pipe_reader.closed)


# ============================================================
# TEST ENTRY POINT
# ============================================================

if __name__ == "__main__":

    unittest.main(verbosity=2)

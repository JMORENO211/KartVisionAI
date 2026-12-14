"""
KartVision AI
Phase 5.2.5.6.26 - Hardware Service IPC Protocol Tests
Version 0.5.4

Validates:
- IPC command and response validation
- Message identifiers and sequence numbers
- Timestamp validation
- Serialization
- STOP-only safety restrictions
- Transport snapshot conversion
- Shutdown confirmation

No physical hardware is required.
"""

import pickle
import sys
import unittest

from dataclasses import FrozenInstanceError
from pathlib import Path
from types import SimpleNamespace


sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "src")
)


from hardware_service_protocol import (
    PROTOCOL_VERSION,
    MAX_SEQUENCE,
    MAX_ERROR_LENGTH,
    CommandType,
    ResponseType,
    ServiceState,
    HardwareConnectionState,
    ServiceProtocolError,
    ServiceSafetyError,
    HardwareServiceStatus,
    ServiceCommand,
    ServiceResponse,
    create_command,
    create_response,
    status_from_transport,
    validate_sequence,
    validate_timestamp,
    validate_message_id,
    validate_version,
)


# ============================================================
# PROTOCOL VALIDATION
# ============================================================

class TestProtocolValidation(unittest.TestCase):

    def test_01_protocol_version(self):

        self.assertEqual(
            PROTOCOL_VERSION,
            "1.0.0"
        )

    def test_02_zero_sequence_accepted(self):

        self.assertEqual(
            validate_sequence(0),
            0
        )

    def test_03_max_sequence_accepted(self):

        self.assertEqual(
            validate_sequence(MAX_SEQUENCE),
            MAX_SEQUENCE
        )

    def test_04_negative_sequence_rejected(self):

        with self.assertRaises(ServiceProtocolError):

            validate_sequence(-1)

    def test_05_sequence_overflow_rejected(self):

        with self.assertRaises(ServiceProtocolError):

            validate_sequence(MAX_SEQUENCE + 1)

    def test_06_invalid_sequence_types(self):

        for value in (
            True,
            False,
            1.5,
            "1",
            None,
        ):

            with self.subTest(value=value):

                with self.assertRaises(
                    ServiceProtocolError
                ):

                    validate_sequence(value)

    def test_07_valid_timestamp(self):

        self.assertEqual(
            validate_timestamp(100.25),
            100.25
        )

    def test_08_invalid_timestamps(self):

        for value in (
            -1,
            float("nan"),
            float("inf"),
            float("-inf"),
            True,
            "100",
            None,
        ):

            with self.subTest(value=value):

                with self.assertRaises(
                    ServiceProtocolError
                ):

                    validate_timestamp(value)

    def test_09_invalid_message_identifiers(self):

        for value in (
            "",
            " ",
            None,
            123,
            "x" * 129,
        ):

            with self.subTest(value=value):

                with self.assertRaises(
                    ServiceProtocolError
                ):

                    validate_message_id(value)

    def test_10_invalid_protocol_version(self):

        with self.assertRaises(ServiceProtocolError):

            validate_version("99.0.0")


# ============================================================
# COMMAND MESSAGE TESTS
# ============================================================

class TestServiceCommands(unittest.TestCase):

    def test_11_heartbeat_creation(self):

        command = create_command(
            CommandType.HEARTBEAT,
            sequence=1
        )

        self.assertEqual(
            command.command_type,
            CommandType.HEARTBEAT
        )

        self.assertEqual(command.sequence, 1)

    def test_12_status_request_creation(self):

        command = create_command(
            "REQUEST_STATUS",
            sequence=2
        )

        self.assertEqual(
            command.command_type,
            CommandType.REQUEST_STATUS
        )

    def test_13_emergency_stop_priority(self):

        command = create_command(
            CommandType.EMERGENCY_STOP,
            sequence=3
        )

        self.assertTrue(command.priority)

    def test_14_shutdown_priority(self):

        command = create_command(
            CommandType.SHUTDOWN,
            sequence=4
        )

        self.assertTrue(command.priority)

    def test_15_normal_commands_not_priority(self):

        for command_type in (
            CommandType.HEARTBEAT,
            CommandType.REQUEST_STATUS,
        ):

            with self.subTest(command=command_type):

                command = create_command(
                    command_type,
                    sequence=1
                )

                self.assertFalse(command.priority)

    def test_16_arm_rejected(self):

        with self.assertRaises(ServiceProtocolError):

            create_command("ARM", sequence=1)

    def test_17_drive_rejected(self):

        with self.assertRaises(ServiceProtocolError):

            create_command("DRIVE", sequence=1)

    def test_18_invalid_command_rejected(self):

        with self.assertRaises(ServiceProtocolError):

            create_command(
                "INVALID_COMMAND",
                sequence=1
            )

    def test_19_unique_message_ids(self):

        first = create_command(
            CommandType.HEARTBEAT,
            sequence=1
        )

        second = create_command(
            CommandType.HEARTBEAT,
            sequence=2
        )

        self.assertNotEqual(
            first.message_id,
            second.message_id
        )

    def test_20_command_immutability(self):

        command = create_command(
            CommandType.HEARTBEAT,
            sequence=1
        )

        with self.assertRaises(FrozenInstanceError):

            command.sequence = 99

    def test_21_command_age(self):

        command = ServiceCommand(
            command_type=CommandType.HEARTBEAT,
            sequence=1,
            timestamp=100.0
        )

        self.assertAlmostEqual(
            command.age_seconds(now=100.25),
            0.25
        )

    def test_22_future_command_rejected(self):

        command = ServiceCommand(
            command_type=CommandType.HEARTBEAT,
            sequence=1,
            timestamp=100.0
        )

        with self.assertRaises(ServiceProtocolError):

            command.age_seconds(now=99.0)


# ============================================================
# HARDWARE STATUS SAFETY TESTS
# ============================================================

class TestHardwareServiceStatus(unittest.TestCase):

    def test_23_default_service_state(self):

        status = HardwareServiceStatus()

        self.assertEqual(
            status.service_state,
            ServiceState.CREATED
        )

    def test_24_default_disconnected(self):

        status = HardwareServiceStatus()

        self.assertFalse(status.connected)

        self.assertEqual(
            status.connection_state,
            HardwareConnectionState.DISCONNECTED
        )

    def test_25_default_safety_state(self):

        status = HardwareServiceStatus()

        self.assertFalse(status.armed)
        self.assertTrue(status.emergency_stop)
        self.assertTrue(status.bench_only)
        self.assertFalse(status.drive_enabled)

    def test_26_default_neutral_output(self):

        status = HardwareServiceStatus()

        self.assertEqual(status.steering, 0)
        self.assertEqual(status.throttle, 0)

    def test_27_default_remote_state_unknown(self):

        status = HardwareServiceStatus()

        self.assertIsNone(status.remote_armed)
        self.assertIsNone(status.rtt_ms)

    def test_28_valid_connected_status(self):

        status = HardwareServiceStatus(
            service_state=ServiceState.RUNNING,
            connection_state=(
                HardwareConnectionState.CONNECTED
            ),
            serial_connected=True,
            link_healthy=True,
            confirmed_stopped=True,
            remote_armed=False,
            rtt_ms=8
        )

        self.assertTrue(status.connected)
        self.assertTrue(status.link_healthy)
        self.assertTrue(status.confirmed_stopped)

    def test_29_nonzero_movement_rejected(self):

        for steering, throttle in (
            (127, 0),
            (-127, 0),
            (0, 127),
            (0, -127),
            (127, 127),
        ):

            with self.subTest(
                steering=steering,
                throttle=throttle
            ):

                with self.assertRaises(
                    ServiceSafetyError
                ):

                    HardwareServiceStatus(
                        steering=steering,
                        throttle=throttle
                    )

    def test_30_arming_rejected(self):

        with self.assertRaises(ServiceSafetyError):

            HardwareServiceStatus(
                armed=True
            )

    def test_31_emergency_stop_release_rejected(self):

        with self.assertRaises(ServiceSafetyError):

            HardwareServiceStatus(
                emergency_stop=False
            )

    def test_32_bench_mode_disable_rejected(self):

        with self.assertRaises(ServiceSafetyError):

            HardwareServiceStatus(
                bench_only=False
            )

    def test_33_drive_enable_rejected(self):

        with self.assertRaises(ServiceSafetyError):

            HardwareServiceStatus(
                drive_enabled=True
            )

    def test_34_healthy_disconnected_link_rejected(self):

        with self.assertRaises(ServiceProtocolError):

            HardwareServiceStatus(
                link_healthy=True
            )

    def test_35_unhealthy_stop_confirmation_rejected(self):

        with self.assertRaises(ServiceProtocolError):

            HardwareServiceStatus(
                confirmed_stopped=True,
                remote_armed=False
            )

    def test_36_remote_armed_stop_conflict(self):

        with self.assertRaises(ServiceProtocolError):

            HardwareServiceStatus(
                connection_state=(
                    HardwareConnectionState.CONNECTED
                ),
                serial_connected=True,
                link_healthy=True,
                confirmed_stopped=True,
                remote_armed=True
            )

    def test_37_invalid_rtt_rejected(self):

        for value in (-1, 1.5, True, "8"):

            with self.subTest(value=value):

                with self.assertRaises(
                    ServiceProtocolError
                ):

                    HardwareServiceStatus(
                        rtt_ms=value
                    )

    def test_38_invalid_status_age_rejected(self):

        for value in (
            -1,
            float("nan"),
            float("inf"),
            True,
        ):

            with self.subTest(value=value):

                with self.assertRaises(
                    ServiceProtocolError
                ):

                    HardwareServiceStatus(
                        status_age_seconds=value
                    )

    def test_39_negative_counters_rejected(self):

        for name in (
            "commands_sent",
            "status_messages_received",
            "malformed_messages",
            "unexpected_restarts",
        ):

            with self.subTest(field=name):

                with self.assertRaises(
                    ServiceProtocolError
                ):

                    HardwareServiceStatus(
                        **{name: -1}
                    )

    def test_40_inconsistent_shutdown_rejected(self):

        with self.assertRaises(ServiceProtocolError):

            HardwareServiceStatus(
                clean_shutdown=False,
                final_neutral_confirmed=True
            )


# ============================================================
# SERVICE RESPONSE TESTS
# ============================================================

class TestServiceResponses(unittest.TestCase):

    def setUp(self):

        self.status = HardwareServiceStatus()

    def test_41_ready_response(self):

        response = create_response(
            ResponseType.READY,
            sequence=1,
            status=self.status
        )

        self.assertEqual(
            response.response_type,
            ResponseType.READY
        )

        self.assertEqual(
            response.status,
            self.status
        )

    def test_42_status_response(self):

        response = create_response(
            "STATUS",
            sequence=1,
            status=self.status
        )

        self.assertEqual(
            response.response_type,
            ResponseType.STATUS
        )

    def test_43_error_response(self):

        response = create_response(
            ResponseType.ERROR,
            sequence=1,
            error="Serial unavailable"
        )

        self.assertEqual(
            response.error,
            "Serial unavailable"
        )

    def test_44_shutdown_complete_response(self):

        status = HardwareServiceStatus(
            service_state=ServiceState.STOPPED,
            clean_shutdown=True,
            final_neutral_confirmed=True
        )

        response = create_response(
            ResponseType.SHUTDOWN_COMPLETE,
            sequence=1,
            status=status
        )

        self.assertTrue(
            response.status.final_neutral_confirmed
        )

    def test_45_missing_status_rejected(self):

        for response_type in (
            ResponseType.READY,
            ResponseType.STATUS,
            ResponseType.SHUTDOWN_COMPLETE,
        ):

            with self.subTest(response=response_type):

                with self.assertRaises(
                    ServiceProtocolError
                ):

                    create_response(
                        response_type,
                        sequence=1
                    )

    def test_46_missing_error_rejected(self):

        for error in (None, "", " "):

            with self.subTest(error=error):

                with self.assertRaises(
                    ServiceProtocolError
                ):

                    create_response(
                        ResponseType.ERROR,
                        sequence=1,
                        error=error
                    )

    def test_47_oversized_error_rejected(self):

        with self.assertRaises(ServiceProtocolError):

            create_response(
                ResponseType.ERROR,
                sequence=1,
                error="x" * (MAX_ERROR_LENGTH + 1)
            )

    def test_48_correlation_identifier(self):

        command = create_command(
            CommandType.REQUEST_STATUS,
            sequence=1
        )

        response = create_response(
            ResponseType.STATUS,
            sequence=2,
            status=self.status,
            correlation_id=command.message_id
        )

        self.assertEqual(
            response.correlation_id,
            command.message_id
        )

    def test_49_response_age(self):

        response = ServiceResponse(
            response_type=ResponseType.STATUS,
            sequence=1,
            status=self.status,
            timestamp=100.0
        )

        self.assertAlmostEqual(
            response.age_seconds(now=100.2),
            0.2
        )

    def test_50_future_response_rejected(self):

        response = ServiceResponse(
            response_type=ResponseType.STATUS,
            sequence=1,
            status=self.status,
            timestamp=100.0
        )

        with self.assertRaises(ServiceProtocolError):

            response.age_seconds(now=99.0)


# ============================================================
# MULTIPROCESSING SERIALIZATION
# ============================================================

class TestIPCSerialization(unittest.TestCase):

    def test_51_command_pickle_roundtrip(self):

        command = create_command(
            CommandType.HEARTBEAT,
            sequence=1
        )

        result = pickle.loads(
            pickle.dumps(command)
        )

        self.assertEqual(
            result,
            command
        )

    def test_52_priority_command_pickle_roundtrip(self):

        command = create_command(
            CommandType.EMERGENCY_STOP,
            sequence=1
        )

        result = pickle.loads(
            pickle.dumps(command)
        )

        self.assertTrue(result.priority)

        self.assertEqual(
            result,
            command
        )

    def test_53_status_pickle_roundtrip(self):

        status = HardwareServiceStatus()

        result = pickle.loads(
            pickle.dumps(status)
        )

        self.assertEqual(
            result,
            status
        )

    def test_54_response_pickle_roundtrip(self):

        response = create_response(
            ResponseType.STATUS,
            sequence=1,
            status=HardwareServiceStatus()
        )

        result = pickle.loads(
            pickle.dumps(response)
        )

        self.assertEqual(
            result,
            response
        )

    def test_55_enum_pickle_roundtrip(self):

        for value in (
            CommandType.HEARTBEAT,
            ResponseType.STATUS,
            ServiceState.RUNNING,
            HardwareConnectionState.CONNECTED,
        ):

            with self.subTest(value=value):

                result = pickle.loads(
                    pickle.dumps(value)
                )

                self.assertIs(
                    result,
                    value
                )


# ============================================================
# TRANSPORT SNAPSHOT ADAPTER
# ============================================================

class TestTransportSnapshotAdapter(unittest.TestCase):

    def setUp(self):

        self.snapshot = SimpleNamespace(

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

    def test_56_healthy_snapshot_conversion(self):

        status = status_from_transport(
            self.snapshot
        )

        self.assertTrue(status.connected)
        self.assertTrue(status.link_healthy)
        self.assertTrue(status.confirmed_stopped)

        self.assertIs(
            status.remote_armed,
            False
        )

        self.assertEqual(status.rtt_ms, 8)

        self.assertEqual(
            status.commands_sent,
            100
        )

        self.assertEqual(
            status.status_messages_received,
            50
        )

    def test_57_fault_snapshot_conversion(self):

        self.snapshot.connection_state = (
            HardwareConnectionState.FAULT
        )

        self.snapshot.serial_connected = False

        self.snapshot.error = "Transport fault"

        status = status_from_transport(
            self.snapshot,
            service_state=ServiceState.FAULT
        )

        self.assertFalse(status.connected)
        self.assertFalse(status.link_healthy)
        self.assertFalse(status.confirmed_stopped)

        self.assertIsNone(status.remote_armed)
        self.assertIsNone(status.rtt_ms)

        self.assertEqual(
            status.error,
            "Transport fault"
        )

    def test_58_unexpected_remote_arming(self):

        self.snapshot.remote_armed = True

        status = status_from_transport(
            self.snapshot
        )

        self.assertIs(
            status.remote_armed,
            True
        )

        self.assertFalse(status.confirmed_stopped)

        # Local hardware commands remain blocked.

        self.assertFalse(status.armed)
        self.assertFalse(status.drive_enabled)
        self.assertTrue(status.emergency_stop)

    def test_59_confirmed_shutdown_conversion(self):

        self.snapshot.connection_state = (
            HardwareConnectionState.DISCONNECTED
        )

        self.snapshot.serial_connected = False

        self.snapshot.link_healthy = False

        self.snapshot.confirmed_stopped = False

        self.snapshot.clean_shutdown = True

        self.snapshot.final_neutral_confirmed = True

        status = status_from_transport(
            self.snapshot,
            service_state=ServiceState.STOPPED
        )

        self.assertTrue(status.clean_shutdown)

        self.assertTrue(
            status.final_neutral_confirmed
        )

        self.assertFalse(status.connected)
        self.assertFalse(status.armed)

    def test_60_fault_cannot_confirm_shutdown(self):

        self.snapshot.connection_state = (
            HardwareConnectionState.FAULT
        )

        self.snapshot.serial_connected = False

        self.snapshot.clean_shutdown = True

        self.snapshot.final_neutral_confirmed = True

        status = status_from_transport(
            self.snapshot,
            service_state=ServiceState.FAULT
        )

        self.assertTrue(status.clean_shutdown)

        self.assertFalse(
            status.final_neutral_confirmed
        )


# ============================================================
# TEST ENTRY POINT
# ============================================================

if __name__ == "__main__":

    unittest.main(verbosity=2)
    
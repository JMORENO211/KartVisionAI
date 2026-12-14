"""
KartVision AI
Phase 5.2.5.6.25 - Hardware Service IPC Protocol
Version 0.5.4

Interprocess communication between the main application
and an independent hardware service.

STOP-only bench operation.
"""

from dataclasses import dataclass, field
from enum import Enum
from math import isfinite
from time import monotonic
from typing import Any
from uuid import uuid4


# ============================================================
# PROTOCOL INFORMATION
# ============================================================

PROTOCOL_VERSION = "1.0.0"

MAX_SEQUENCE = (2 ** 63) - 1

MAX_ERROR_LENGTH = 1024


# ============================================================
# PROTOCOL EXCEPTIONS
# ============================================================

class ServiceProtocolError(ValueError):
    """Invalid hardware service message."""


class ServiceSafetyError(ServiceProtocolError):
    """Operation prohibited by bench safety restrictions."""


# ============================================================
# COMMAND TYPES
# ============================================================

class CommandType(str, Enum):

    HEARTBEAT = "HEARTBEAT"

    REQUEST_STATUS = "REQUEST_STATUS"

    EMERGENCY_STOP = "EMERGENCY_STOP"

    SHUTDOWN = "SHUTDOWN"


# ============================================================
# RESPONSE TYPES
# ============================================================

class ResponseType(str, Enum):

    READY = "READY"

    STATUS = "STATUS"

    ERROR = "ERROR"

    SHUTDOWN_COMPLETE = "SHUTDOWN_COMPLETE"


# ============================================================
# SERVICE STATES
# ============================================================

class ServiceState(str, Enum):

    CREATED = "CREATED"

    STARTING = "STARTING"

    RUNNING = "RUNNING"

    STOPPING = "STOPPING"

    STOPPED = "STOPPED"

    FAULT = "FAULT"


class HardwareConnectionState(str, Enum):

    DISCONNECTED = "DISCONNECTED"

    CONNECTING = "CONNECTING"

    CONNECTED = "CONNECTED"

    STOPPING = "STOPPING"

    FAULT = "FAULT"


# ============================================================
# VALIDATION FUNCTIONS
# ============================================================

def validate_sequence(value):

    if (
        type(value) is not int
        or not 0 <= value <= MAX_SEQUENCE
    ):

        raise ServiceProtocolError(
            "Sequence must be a valid "
            "non-negative integer"
        )

    return value


def validate_timestamp(value):

    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not isfinite(value)
        or value < 0
    ):

        raise ServiceProtocolError(
            "Invalid message timestamp"
        )

    return float(value)


def validate_message_id(value):

    if (
        not isinstance(value, str)
        or not value.strip()
        or len(value) > 128
    ):

        raise ServiceProtocolError(
            "Invalid message identifier"
        )

    return value


def validate_version(value):

    if value != PROTOCOL_VERSION:

        raise ServiceProtocolError(
            f"Unsupported IPC protocol version: {value}"
        )

    return value


def validate_boolean(value, name):

    if type(value) is not bool:

        raise ServiceProtocolError(
            f"{name} must be a boolean"
        )

    return value


def validate_optional_boolean(value, name):

    if value is not None:

        validate_boolean(value, name)

    return value


def validate_optional_rtt(value):

    if value is None:

        return None

    if type(value) is not int or value < 0:

        raise ServiceProtocolError(
            "RTT must be a non-negative integer"
        )

    return value


def validate_optional_error(value):

    if value is None:

        return None

    if (
        not isinstance(value, str)
        or len(value) > MAX_ERROR_LENGTH
    ):

        raise ServiceProtocolError(
            "Invalid error message"
        )

    return value


def validate_optional_age(value):

    if value is None:

        return None

    return validate_timestamp(value)


# ============================================================
# HARDWARE STATUS PAYLOAD
# ============================================================

@dataclass(frozen=True, slots=True)
class HardwareServiceStatus:

    service_state: ServiceState = (
        ServiceState.CREATED
    )

    connection_state: HardwareConnectionState = (
        HardwareConnectionState.DISCONNECTED
    )

    serial_connected: bool = False

    link_healthy: bool = False

    confirmed_stopped: bool = False

    remote_armed: bool | None = None

    steering: int = 0

    throttle: int = 0

    rtt_ms: int | None = None

    status_age_seconds: float | None = None

    commands_sent: int = 0

    status_messages_received: int = 0

    malformed_messages: int = 0

    unexpected_restarts: int = 0

    emergency_stop: bool = True

    armed: bool = False

    bench_only: bool = True

    drive_enabled: bool = False

    clean_shutdown: bool = False

    final_neutral_confirmed: bool = False

    error: str | None = None

    def __post_init__(self):

        if not isinstance(
            self.service_state,
            ServiceState
        ):

            raise ServiceProtocolError(
                "Invalid service state"
            )

        if not isinstance(
            self.connection_state,
            HardwareConnectionState
        ):

            raise ServiceProtocolError(
                "Invalid hardware connection state"
            )

        for name in (
            "serial_connected",
            "link_healthy",
            "confirmed_stopped",
            "emergency_stop",
            "armed",
            "bench_only",
            "drive_enabled",
            "clean_shutdown",
            "final_neutral_confirmed",
        ):

            validate_boolean(
                getattr(self, name),
                name
            )

        validate_optional_boolean(
            self.remote_armed,
            "remote_armed"
        )

        validate_optional_rtt(
            self.rtt_ms
        )

        validate_optional_age(
            self.status_age_seconds
        )

        validate_optional_error(
            self.error
        )

        for name in (
            "commands_sent",
            "status_messages_received",
            "malformed_messages",
            "unexpected_restarts",
        ):

            validate_sequence(
                getattr(self, name)
            )

        for name in (
            "steering",
            "throttle",
        ):

            if type(getattr(self, name)) is not int:

                raise ServiceProtocolError(
                    f"{name} must be an integer"
                )

        # Local service movement commands remain prohibited.

        if (
            self.steering != 0
            or self.throttle != 0
        ):

            raise ServiceSafetyError(
                "Nonzero output prohibited "
                "during bench operation"
            )

        if self.armed:

            raise ServiceSafetyError(
                "Hardware arming is prohibited"
            )

        if not self.emergency_stop:

            raise ServiceSafetyError(
                "STOP-only service must remain disarmed"
            )

        if not self.bench_only:

            raise ServiceSafetyError(
                "Bench-only mode is mandatory"
            )

        if self.drive_enabled:

            raise ServiceSafetyError(
                "Physical drive control is prohibited"
            )

        # Reject contradictory hardware confirmations.

        if self.link_healthy:

            if (
                not self.serial_connected
                or self.connection_state
                != HardwareConnectionState.CONNECTED
            ):

                raise ServiceProtocolError(
                    "Healthy link requires an "
                    "active hardware connection"
                )

        if self.confirmed_stopped:

            if (
                not self.link_healthy
                or self.remote_armed is not False
            ):

                raise ServiceProtocolError(
                    "Confirmed STOP requires "
                    "a healthy, disarmed gateway"
                )

        if (
            self.final_neutral_confirmed
            and not self.clean_shutdown
        ):

            raise ServiceProtocolError(
                "Final shutdown confirmation "
                "requires clean shutdown"
            )

    @property
    def connected(self):

        return (
            self.serial_connected
            and self.connection_state
            == HardwareConnectionState.CONNECTED
        )


# ============================================================
# CLIENT COMMAND MESSAGE
# ============================================================

@dataclass(frozen=True, slots=True)
class ServiceCommand:

    command_type: CommandType

    sequence: int

    message_id: str = field(
        default_factory=lambda: uuid4().hex
    )

    timestamp: float = field(
        default_factory=monotonic
    )

    version: str = PROTOCOL_VERSION

    def __post_init__(self):

        if not isinstance(
            self.command_type,
            CommandType
        ):

            raise ServiceProtocolError(
                "Unsupported service command"
            )

        validate_sequence(
            self.sequence
        )

        validate_message_id(
            self.message_id
        )

        validate_timestamp(
            self.timestamp
        )

        validate_version(
            self.version
        )

    @property
    def priority(self):

        if self.command_type in (
            CommandType.EMERGENCY_STOP,
            CommandType.SHUTDOWN,
        ):

            return True

        return False

    def age_seconds(self, now=None):

        if now is None:

            now = monotonic()

        now = validate_timestamp(now)

        if now < self.timestamp:

            raise ServiceProtocolError(
                "Message timestamp is in the future"
            )

        return now - self.timestamp


# ============================================================
# SERVICE RESPONSE MESSAGE
# ============================================================

@dataclass(frozen=True, slots=True)
class ServiceResponse:

    response_type: ResponseType

    sequence: int

    status: HardwareServiceStatus | None = None

    error: str | None = None

    correlation_id: str | None = None

    message_id: str = field(
        default_factory=lambda: uuid4().hex
    )

    timestamp: float = field(
        default_factory=monotonic
    )

    version: str = PROTOCOL_VERSION

    def __post_init__(self):

        if not isinstance(
            self.response_type,
            ResponseType
        ):

            raise ServiceProtocolError(
                "Unsupported service response"
            )

        validate_sequence(
            self.sequence
        )

        validate_message_id(
            self.message_id
        )

        validate_timestamp(
            self.timestamp
        )

        validate_version(
            self.version
        )

        validate_optional_error(
            self.error
        )

        if self.correlation_id is not None:

            validate_message_id(
                self.correlation_id
            )

        if (
            self.status is not None
            and not isinstance(
                self.status,
                HardwareServiceStatus
            )
        ):

            raise ServiceProtocolError(
                "Invalid hardware status payload"
            )

        if self.response_type in (
            ResponseType.READY,
            ResponseType.STATUS,
            ResponseType.SHUTDOWN_COMPLETE,
        ):

            if self.status is None:

                raise ServiceProtocolError(
                    "Response requires hardware status"
                )

        if self.response_type == ResponseType.ERROR:

            if not self.error or not self.error.strip():

                raise ServiceProtocolError(
                    "ERROR response requires a message"
                )

    def age_seconds(self, now=None):

        if now is None:

            now = monotonic()

        now = validate_timestamp(now)

        if now < self.timestamp:

            raise ServiceProtocolError(
                "Response timestamp is in the future"
            )

        return now - self.timestamp


# ============================================================
# COMMAND FACTORY
# ============================================================

def create_command(command_type, sequence):

    try:

        command_type = CommandType(command_type)

    except (ValueError, TypeError) as error:

        raise ServiceProtocolError(
            "Unsupported service command"
        ) from error

    return ServiceCommand(
        command_type=command_type,
        sequence=sequence
    )


# ============================================================
# RESPONSE FACTORY
# ============================================================

def create_response(
    response_type,
    sequence,
    status=None,
    error=None,
    correlation_id=None,
):

    try:

        response_type = ResponseType(
            response_type
        )

    except (ValueError, TypeError) as exc:

        raise ServiceProtocolError(
            "Unsupported service response"
        ) from exc

    return ServiceResponse(
        response_type=response_type,
        sequence=sequence,
        status=status,
        error=error,
        correlation_id=correlation_id
    )


# ============================================================
# TRANSPORT SNAPSHOT ADAPTER
# ============================================================

def status_from_transport(
    snapshot: Any,
    service_state=ServiceState.RUNNING,
):

    try:

        connection_state = HardwareConnectionState(
            snapshot.connection_state.value
        )

    except (AttributeError, ValueError) as error:

        raise ServiceProtocolError(
            "Invalid transport connection state"
        ) from error

    connected = (
        snapshot.serial_connected
        and connection_state
        == HardwareConnectionState.CONNECTED
    )

    healthy = bool(
        snapshot.link_healthy
        and connected
    )

    return HardwareServiceStatus(

        service_state=service_state,

        connection_state=connection_state,

        serial_connected=snapshot.serial_connected,

        link_healthy=healthy,

        confirmed_stopped=bool(
            snapshot.confirmed_stopped
            and healthy
            and snapshot.remote_armed is False
        ),

        remote_armed=(
            snapshot.remote_armed
            if healthy
            else None
        ),

        steering=0,

        throttle=0,

        rtt_ms=(
            snapshot.rtt_ms
            if healthy
            else None
        ),

        status_age_seconds=(
            snapshot.status_age_seconds
            if connected
            else None
        ),

        commands_sent=snapshot.commands_sent,

        status_messages_received=(
            snapshot.status_messages_received
        ),

        malformed_messages=(
            snapshot.malformed_messages
        ),

        unexpected_restarts=(
            snapshot.unexpected_restarts
        ),

        emergency_stop=True,

        armed=False,

        bench_only=True,

        drive_enabled=False,

        clean_shutdown=snapshot.clean_shutdown,

        final_neutral_confirmed=(
            snapshot.final_neutral_confirmed
            and snapshot.clean_shutdown
            and connection_state
            == HardwareConnectionState.DISCONNECTED
        ),

        error=snapshot.error,
    )


# ============================================================
# PROTOCOL DEMONSTRATION
# ============================================================

def demonstrate_protocol():

    print("=" * 65)
    print("KARTVISION AI - HARDWARE SERVICE IPC PROTOCOL")
    print("=" * 65)

    print(f"Protocol version: {PROTOCOL_VERSION}")

    print("\nSUPPORTED COMMANDS")

    for command_type in CommandType:

        print(f" - {command_type.value}")

    print("\nSUPPORTED RESPONSES")

    for response_type in ResponseType:

        print(f" - {response_type.value}")

    print("\nHEARTBEAT TEST")

    heartbeat = create_command(
        CommandType.HEARTBEAT,
        sequence=1
    )

    print(
        f"Command: {heartbeat.command_type.value}"
    )

    print(
        f"Priority: {heartbeat.priority}"
    )

    print("\nEMERGENCY STOP TEST")

    stop = create_command(
        CommandType.EMERGENCY_STOP,
        sequence=2
    )

    print(
        f"Command: {stop.command_type.value}"
    )

    print(
        f"Priority: {stop.priority}"
    )

    print("\nDEFAULT HARDWARE STATE")

    status = HardwareServiceStatus()

    print(
        f"Service state: {status.service_state.value}"
    )

    print(f"Connected: {status.connected}")
    print(f"Armed: {status.armed}")
    print(f"Emergency stop: {status.emergency_stop}")
    print(f"Drive enabled: {status.drive_enabled}")
    print(f"Bench only: {status.bench_only}")

    print("\nARM COMMAND REJECTION TEST")

    try:

        create_command(
            "ARM",
            sequence=3
        )

    except ServiceProtocolError:

        print("ARM request correctly rejected.")

    print("=" * 65)
    print("IPC PROTOCOL DEMONSTRATION COMPLETE")
    print("No hardware connection opened.")
    print("=" * 65)


if __name__ == "__main__":

    demonstrate_protocol()
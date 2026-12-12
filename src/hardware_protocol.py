"""
KartVision AI
Phase 5.2.2 - Hardware Communication Protocol

Version: 0.5.0-dev

ESP32 serial command encoding, status parsing,
message framing and packet counter validation.

BENCH ONLY.

This module does not open serial connections
or transmit commands to physical hardware.
"""

import math
import re
import time

from dataclasses import dataclass
from typing import Optional

from hardware_config import (
    OperatingMode,
    AXIS_MIN,
    AXIS_MAX,
    AXIS_NEUTRAL,
    UINT32_MAX,
    STOP_COMMAND,
    ARM_COMMAND,
    SERIAL_ENCODING,
    SERIAL_NEWLINE,
    MAX_COMMAND_BYTES,
    MAX_STATUS_BYTES,
    MAX_RECEIVE_BUFFER_BYTES,
    STATUS_PREFIX,
    STATUS_FIELD_COUNT,
    ACK_TIMEOUT_MS,
    MAX_OUTSTANDING_PACKETS,
    STATUS_FRESHNESS_TIMEOUT_MS,
)


# ============================================================
# EXCEPTIONS
# ============================================================

class ProtocolError(ValueError):
    """Invalid hardware protocol data."""


class CommandEncodingError(ProtocolError):
    """Invalid outgoing command."""


class StatusParsingError(ProtocolError):
    """Invalid incoming status message."""


class CounterValidationError(ProtocolError):
    """Invalid packet counter transition."""


class FrameBufferError(ProtocolError):
    """Invalid serial message framing."""


# ============================================================
# VALIDATION HELPERS
# ============================================================

INTEGER_PATTERN = re.compile(r"-?[0-9]+")


def validate_axis(value):

    if type(value) is not int:

        raise CommandEncodingError(
            "Axis value must be an integer"
        )

    if not AXIS_MIN <= value <= AXIS_MAX:

        raise CommandEncodingError(
            f"Axis value must be between "
            f"{AXIS_MIN} and {AXIS_MAX}"
        )

    return value


def validate_timestamp(value):

    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
        or value < 0
    ):

        raise StatusParsingError(
            "Timestamp must be finite and nonnegative"
        )

    return float(value)


def parse_integer(value, field_name):

    if not INTEGER_PATTERN.fullmatch(value):

        raise StatusParsingError(
            f"Invalid integer field: {field_name}"
        )

    if len(value) > 11:

        raise StatusParsingError(
            f"Integer field too long: {field_name}"
        )

    return int(value)


def validate_unsigned(value, field_name):

    if not 0 <= value <= UINT32_MAX:

        raise StatusParsingError(
            f"Invalid unsigned field: {field_name}"
        )

    return value


# ============================================================
# COMMAND ENCODING
# ============================================================

def _encode_command(command):

    try:

        payload = command.encode(
            SERIAL_ENCODING
        )

    except UnicodeEncodeError as error:

        raise CommandEncodingError(
            "Command must use ASCII encoding"
        ) from error

    if len(payload) > MAX_COMMAND_BYTES:

        raise CommandEncodingError(
            "Command exceeds firmware buffer size"
        )

    if b"\n" in payload or b"\r" in payload:

        raise CommandEncodingError(
            "Embedded line delimiters are not allowed"
        )

    return (
        payload
        + SERIAL_NEWLINE.encode(
            SERIAL_ENCODING
        )
    )


def encode_stop():
    """Encode an explicit STOP command."""

    return _encode_command(
        STOP_COMMAND
    )


def encode_arm():
    """
    Encode an explicit neutral ARM request.

    The transport layer must independently authorize
    this request before sending it to the bridge.
    """

    return _encode_command(
        ARM_COMMAND
    )


def encode_drive(
    steering=AXIS_NEUTRAL,
    throttle=AXIS_NEUTRAL
):
    """
    Encode a neutral bench drive command.

    Nonzero commands are prohibited by the
    current development implementation.
    """

    steering = validate_axis(
        steering
    )

    throttle = validate_axis(
        throttle
    )

    if (
        steering != AXIS_NEUTRAL
        or throttle != AXIS_NEUTRAL
    ):

        raise CommandEncodingError(
            "Nonzero drive commands are disabled "
            "during bench-only development"
        )

    return _encode_command(
        f"D,{steering},{throttle}"
    )


# ============================================================
# STATUS DATA MODEL
# ============================================================

@dataclass(frozen=True, slots=True)
class HardwareStatus:

    mode: OperatingMode

    link: bool

    remote_armed: bool

    sent: int

    acked: int

    lost: int

    rtt_ms: int

    steering: int

    throttle: int

    received_at: float

    # --------------------------------------------------------
    # PACKET STATISTICS
    # --------------------------------------------------------

    @property
    def resolved_packets(self):

        return self.acked + self.lost

    @property
    def outstanding_packets(self):

        return (
            self.sent
            - self.acked
            - self.lost
        )

    @property
    def delivery_percent(self):

        if self.resolved_packets == 0:

            return None

        return (
            100.0
            * self.acked
            / self.resolved_packets
        )

    @property
    def loss_percent(self):

        if self.resolved_packets == 0:

            return None

        return (
            100.0
            * self.lost
            / self.resolved_packets
        )

    # --------------------------------------------------------
    # REPORTED SAFETY STATE
    # --------------------------------------------------------

    @property
    def reported_neutral(self):

        return (
            self.steering == AXIS_NEUTRAL
            and self.throttle == AXIS_NEUTRAL
        )

    @property
    def reported_stopped(self):

        return (
            self.mode == OperatingMode.STOP
            and not self.remote_armed
            and self.reported_neutral
        )

    @property
    def reported_armed(self):

        return (
            self.mode == OperatingMode.DRIVE
            and self.remote_armed
        )

    # --------------------------------------------------------
    # DATA FRESHNESS
    # --------------------------------------------------------

    def age_seconds(self, now=None):

        if now is None:

            now = time.monotonic()

        now = validate_timestamp(now)

        if now < self.received_at:

            raise StatusParsingError(
                "Clock moved backward"
            )

        return now - self.received_at

    def is_fresh(
        self,
        now=None,
        timeout_ms=STATUS_FRESHNESS_TIMEOUT_MS
    ):

        if (
            type(timeout_ms) is not int
            or timeout_ms <= 0
        ):

            raise ValueError(
                "Freshness timeout must be "
                "a positive integer"
            )

        return (
            self.age_seconds(now)
            < timeout_ms / 1000.0
        )

    def has_confirmed_link(
        self,
        now=None,
        timeout_ms=STATUS_FRESHNESS_TIMEOUT_MS
    ):

        return (
            self.link
            and self.acked > 0
            and self.is_fresh(now, timeout_ms)
        )

    def is_confirmed_stopped(
        self,
        now=None,
        timeout_ms=STATUS_FRESHNESS_TIMEOUT_MS
    ):

        return (
            self.reported_stopped
            and self.has_confirmed_link(
                now,
                timeout_ms
            )
        )

    def is_confirmed_armed(
        self,
        now=None,
        timeout_ms=STATUS_FRESHNESS_TIMEOUT_MS
    ):

        return (
            self.reported_armed
            and self.reported_neutral
            and self.has_confirmed_link(
                now,
                timeout_ms
            )
        )

    def confirmed_remote_armed(
        self,
        now=None,
        timeout_ms=STATUS_FRESHNESS_TIMEOUT_MS
    ):

        if not self.has_confirmed_link(
            now,
            timeout_ms
        ):

            return None

        return self.remote_armed

    def confirmed_axes(
        self,
        now=None,
        timeout_ms=STATUS_FRESHNESS_TIMEOUT_MS
    ):

        if not self.has_confirmed_link(
            now,
            timeout_ms
        ):

            return None

        return self.steering, self.throttle

    def confirmed_rtt(
        self,
        now=None,
        timeout_ms=STATUS_FRESHNESS_TIMEOUT_MS
    ):

        if not self.has_confirmed_link(
            now,
            timeout_ms
        ):

            return None

        return self.rtt_ms


# ============================================================
# STATUS PARSER
# ============================================================

def parse_status(
    message,
    received_at=None
):

    if received_at is None:

        received_at = time.monotonic()

    received_at = validate_timestamp(
        received_at
    )

    if isinstance(message, bytes):

        if len(message) > MAX_STATUS_BYTES + 2:

            raise StatusParsingError(
                "Status message too long"
            )

        try:

            message = message.decode(
                SERIAL_ENCODING,
                errors="strict"
            )

        except UnicodeDecodeError as error:

            raise StatusParsingError(
                "Invalid status encoding"
            ) from error

    elif not isinstance(message, str):

        raise StatusParsingError(
            "Status must be a string or bytes"
        )

    # Accept a single trailing LF or CRLF.

    if message.endswith("\r\n"):

        message = message[:-2]

    elif message.endswith("\n"):

        message = message[:-1]

    if "\r" in message or "\n" in message:

        raise StatusParsingError(
            "Unexpected embedded line delimiter"
        )

    try:

        encoded = message.encode(
            SERIAL_ENCODING
        )

    except UnicodeEncodeError as error:

        raise StatusParsingError(
            "Non-ASCII status message"
        ) from error

    if len(encoded) > MAX_STATUS_BYTES:

        raise StatusParsingError(
            "Status message too long"
        )

    fields = message.split(",")

    if len(fields) != STATUS_FIELD_COUNT:

        raise StatusParsingError(
            "Invalid status field count"
        )

    if fields[0] != STATUS_PREFIX:

        raise StatusParsingError(
            "Invalid status prefix"
        )

    names = (
        "mode",
        "link",
        "remote_armed",
        "sent",
        "acked",
        "lost",
        "rtt_ms",
        "steering",
        "throttle",
    )

    values = {

        name: parse_integer(raw, name)

        for name, raw in zip(
            names,
            fields[1:]
        )
    }

    # --------------------------------------------------------
    # VALIDATE OPERATING STATE
    # --------------------------------------------------------

    try:

        mode = OperatingMode(
            values["mode"]
        )

    except ValueError as error:

        raise StatusParsingError(
            "Invalid operating mode"
        ) from error

    if values["link"] not in (0, 1):

        raise StatusParsingError(
            "Invalid link indicator"
        )

    if values["remote_armed"] not in (0, 1):

        raise StatusParsingError(
            "Invalid remote armed indicator"
        )

    # --------------------------------------------------------
    # VALIDATE COUNTERS
    # --------------------------------------------------------

    for name in (
        "sent",
        "acked",
        "lost",
        "rtt_ms",
    ):

        validate_unsigned(
            values[name],
            name
        )

    outstanding = (
        values["sent"]
        - values["acked"]
        - values["lost"]
    )

    if not 0 <= outstanding <= MAX_OUTSTANDING_PACKETS:

        raise CounterValidationError(
            "Inconsistent packet counters"
        )

    # --------------------------------------------------------
    # VALIDATE LATENCY
    # --------------------------------------------------------

    if values["rtt_ms"] > ACK_TIMEOUT_MS:

        raise StatusParsingError(
            "RTT exceeds firmware ACK timeout"
        )

    if values["link"] == 1 and values["acked"] == 0:

        raise StatusParsingError(
            "Healthy link requires an acknowledgment"
        )

    # --------------------------------------------------------
    # VALIDATE REPORTED AXES
    # --------------------------------------------------------

    for name in (
        "steering",
        "throttle",
    ):

        if not AXIS_MIN <= values[name] <= AXIS_MAX:

            raise StatusParsingError(
                f"Invalid axis field: {name}"
            )

    return HardwareStatus(
        mode=mode,
        link=bool(values["link"]),
        remote_armed=bool(
            values["remote_armed"]
        ),
        sent=values["sent"],
        acked=values["acked"],
        lost=values["lost"],
        rtt_ms=values["rtt_ms"],
        steering=values["steering"],
        throttle=values["throttle"],
        received_at=received_at,
    )


# ============================================================
# COUNTER DELTA MODEL
# ============================================================

@dataclass(frozen=True, slots=True)
class PacketDelta:

    elapsed_seconds: float

    sent: int

    acked: int

    lost: int

    initial_outstanding: int

    final_outstanding: int

    @property
    def resolved_packets(self):

        return self.acked + self.lost

    @property
    def delivery_percent(self):

        if self.resolved_packets == 0:

            return None

        return (
            100.0
            * self.acked
            / self.resolved_packets
        )

    @property
    def loss_percent(self):

        if self.resolved_packets == 0:

            return None

        return (
            100.0
            * self.lost
            / self.resolved_packets
        )

    @property
    def transmission_frequency(self):

        if self.elapsed_seconds <= 0:

            return None

        return (
            self.sent
            / self.elapsed_seconds
        )


def calculate_packet_delta(
    previous,
    current
):

    if not isinstance(
        previous,
        HardwareStatus
    ):

        raise TypeError(
            "Previous status must be HardwareStatus"
        )

    if not isinstance(
        current,
        HardwareStatus
    ):

        raise TypeError(
            "Current status must be HardwareStatus"
        )

    elapsed = (
        current.received_at
        - previous.received_at
    )

    if elapsed <= 0:

        raise CounterValidationError(
            "Status timestamps must increase"
        )

    sent = current.sent - previous.sent

    acked = current.acked - previous.acked

    lost = current.lost - previous.lost

    if min(sent, acked, lost) < 0:

        raise CounterValidationError(
            "Packet counters moved backward; "
            "possible restart or counter rollover"
        )

    outstanding_change = (
        current.outstanding_packets
        - previous.outstanding_packets
    )

    if sent - acked - lost != outstanding_change:

        raise CounterValidationError(
            "Packet counter delta is inconsistent"
        )

    return PacketDelta(
        elapsed_seconds=elapsed,
        sent=sent,
        acked=acked,
        lost=lost,
        initial_outstanding=(
            previous.outstanding_packets
        ),
        final_outstanding=(
            current.outstanding_packets
        ),
    )


# ============================================================
# SERIAL FRAME BUFFER
# ============================================================

class SerialFrameBuffer:
    """
    Collect newline-delimited serial messages.

    Supports fragmented messages and multiple
    messages arriving in the same serial read.
    """

    def __init__(
        self,
        max_line_bytes=MAX_STATUS_BYTES,
        max_buffer_bytes=MAX_RECEIVE_BUFFER_BYTES
    ):

        if (
            type(max_line_bytes) is not int
            or max_line_bytes <= 0
        ):

            raise ValueError(
                "Invalid maximum line size"
            )

        if (
            type(max_buffer_bytes) is not int
            or max_buffer_bytes < max_line_bytes + 2
        ):

            raise ValueError(
                "Invalid maximum receive buffer size"
            )

        self.max_line_bytes = max_line_bytes

        self.max_buffer_bytes = max_buffer_bytes

        self._buffer = bytearray()

    @property
    def buffered_bytes(self):

        return len(self._buffer)

    def clear(self):

        self._buffer.clear()

    def feed(self, data):

        if not isinstance(
            data,
            (bytes, bytearray)
        ):

            raise TypeError(
                "Serial data must contain bytes"
            )

        if (
            len(self._buffer) + len(data)
            > self.max_buffer_bytes
        ):

            self.clear()

            raise FrameBufferError(
                "Serial receive buffer overflow"
            )

        self._buffer.extend(data)

        frames = []

        while True:

            index = self._buffer.find(b"\n")

            if index == -1:

                break

            raw = bytes(
                self._buffer[:index]
            )

            del self._buffer[:index + 1]

            if raw.endswith(b"\r"):

                raw = raw[:-1]

            if len(raw) > self.max_line_bytes:

                self.clear()

                raise FrameBufferError(
                    "Serial line exceeds size limit"
                )

            if raw:

                frames.append(raw)

        # Allow one extra byte for a possible
        # trailing carriage return.

        if len(self._buffer) > self.max_line_bytes:

            valid_partial_cr = (
                len(self._buffer)
                == self.max_line_bytes + 1
                and self._buffer.endswith(b"\r")
            )

            if not valid_partial_cr:

                self.clear()

                raise FrameBufferError(
                    "Incomplete serial line exceeds limit"
                )

        return frames


# ============================================================
# MESSAGE CLASSIFICATION
# ============================================================

def is_status_message(message):

    if isinstance(message, bytes):

        return message.startswith(
            b"STAT,"
        )

    if isinstance(message, str):

        return message.startswith(
            "STAT,"
        )

    return False


# ============================================================
# STANDALONE DEMONSTRATION
# ============================================================

def demonstrate_protocol():

    print("=" * 65)
    print("KARTVISION AI - HARDWARE PROTOCOL")
    print("=" * 65)

    print("Phase: 5.2.2")
    print("Version: 0.5.0-dev")
    print("Mode: OFFLINE BENCH DEMONSTRATION")

    print("-" * 65)
    print("COMMAND ENCODING")
    print("-" * 65)

    print(f"STOP: {encode_stop()!r}")
    print(f"ARM: {encode_arm()!r}")
    print(f"NEUTRAL: {encode_drive()!r}")

    print("-" * 65)
    print("STATUS PARSING")
    print("-" * 65)

    raw = (
        "STAT,0,1,0,"
        "5821,5817,4,8,0,0"
    )

    print(f"Raw status: {raw}")

    status = parse_status(
        raw,
        received_at=100.0
    )

    print(f"Mode: {status.mode.name}")
    print(f"Link: {status.link}")
    print(f"Remote armed: {status.remote_armed}")

    print(f"Packets sent: {status.sent}")
    print(f"Packets acknowledged: {status.acked}")
    print(f"Packets lost: {status.lost}")

    print(
        f"Outstanding: "
        f"{status.outstanding_packets}"
    )

    print(
        f"Delivery: "
        f"{status.delivery_percent:.3f}%"
    )

    print(
        f"Packet loss: "
        f"{status.loss_percent:.3f}%"
    )

    print(f"RTT: {status.rtt_ms} ms")
    print(f"Steering: {status.steering}")
    print(f"Throttle: {status.throttle}")

    print(
        "Confirmed STOP (reported): "
        f"{status.is_confirmed_stopped(now=100.1)}"
    )

    print(
        "Stale data confirmation: "
        f"{status.is_confirmed_stopped(now=101.0)}"
    )

    print("-" * 65)
    print("MESSAGE FRAMING")
    print("-" * 65)

    buffer = SerialFrameBuffer()

    frames_a = buffer.feed(
        b"STAT,0,1,0,100,"
    )

    frames_b = buffer.feed(
        b"100,0,5,0,0\n"
    )

    print(f"Initial fragment: {frames_a}")
    print(f"Completed frame: {frames_b}")

    print("-" * 65)
    print("BENCH COMMAND RESTRICTION")
    print("-" * 65)

    try:

        encode_drive(50, 50)

    except CommandEncodingError as error:

        print(f"[PASS] {error}")

    print("=" * 65)
    print("PROTOCOL DEMONSTRATION COMPLETED")
    print("No hardware connection opened.")
    print("=" * 65)


if __name__ == "__main__":

    demonstrate_protocol()
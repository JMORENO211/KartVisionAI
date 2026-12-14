"""
KartVision AI
Phase 5.2.3 - ESP32 Serial Transport

Version: 0.5.0-dev

Thread-safe serial communication with the ESP32 bridge.

BENCH ONLY:
- STOP-only hardware communication.
- No ARM commands.
- No nonzero DRIVE commands.
- No automatic reconnection or rearming.
- No physical vehicle control.
"""

import threading
import time

from dataclasses import dataclass
from enum import Enum
from typing import Optional

from hardware_config import (
    HardwareConfig,
    DEFAULT_HARDWARE_CONFIG,
    MAX_RECEIVE_BUFFER_BYTES,
)

from hardware_protocol import (
    HardwareStatus,
    SerialFrameBuffer,
    encode_stop,
    parse_status,
    is_status_message,
    validate_axis,
    ProtocolError,
)


# ============================================================
# CONNECTION STATE
# ============================================================

class ConnectionState(Enum):

    DISCONNECTED = "DISCONNECTED"
    CONNECTING = "CONNECTING"
    CONNECTED = "CONNECTED"
    FAULT = "FAULT"
    STOPPING = "STOPPING"


# ============================================================
# TRANSPORT EXCEPTIONS
# ============================================================

class TransportError(RuntimeError):
    """Base ESP32 transport exception."""


class TransportSafetyError(TransportError):
    """Operation prohibited by bench safety restrictions."""


# ============================================================
# TRANSPORT SNAPSHOT
# ============================================================

@dataclass(frozen=True, slots=True)
class TransportSnapshot:

    connection_state: ConnectionState

    port: str

    serial_connected: bool

    status: Optional[HardwareStatus]

    status_age_seconds: Optional[float]

    link_healthy: bool

    confirmed_stopped: bool

    remote_armed: Optional[bool]

    steering: Optional[int]

    throttle: Optional[int]

    rtt_ms: Optional[int]

    commands_sent: int

    status_messages_received: int

    malformed_messages: int

    unexpected_restarts: int

    error: Optional[str]

    clean_shutdown: bool

    final_neutral_confirmed: bool


# ============================================================
# ESP32 SERIAL TRANSPORT
# ============================================================

class ESP32Transport:

    def __init__(
        self,
        config=None,
        serial_factory=None,
        clock=None,
    ):

        self.config = (
            config
            if config is not None
            else DEFAULT_HARDWARE_CONFIG
        )

        if not isinstance(
            self.config,
            HardwareConfig
        ):

            raise TypeError(
                "config must be HardwareConfig"
            )

        self._serial_factory = serial_factory

        self._clock = (
            clock
            if clock is not None
            else time.monotonic
        )

        self._lock = threading.RLock()

        self._shutdown_event = threading.Event()
        self._stop_requested = threading.Event()

        self._worker = None

        self._serial = None

        self._state = ConnectionState.DISCONNECTED

        self._frame_buffer = SerialFrameBuffer()

        self._latest_status = None

        self._commands_sent = 0
        self._status_messages_received = 0
        self._malformed_messages = 0
        self._unexpected_restarts = 0

        self._serial_connected = False

        self._last_ack_progress_at = None

        self._error = None

        self._clean_shutdown = False

        self._final_neutral_confirmed = False

    # --------------------------------------------------------
    # PUBLIC PROPERTIES
    # --------------------------------------------------------

    @property
    def connection_state(self):

        with self._lock:

            return self._state

    @property
    def is_running(self):

        with self._lock:

            worker = self._worker

        return (
            worker is not None
            and worker.is_alive()
        )

    @property
    def last_error(self):

        with self._lock:

            return self._error

    # --------------------------------------------------------
    # SERIAL FACTORY
    # --------------------------------------------------------

    def _open_serial(self):

        factory = self._serial_factory

        if factory is None:

            import serial

            factory = serial.Serial

        return factory(
            port=self.config.bridge_port,
            baudrate=self.config.baud_rate,
            timeout=self.config.read_timeout,
            write_timeout=self.config.write_timeout,
        )

    # --------------------------------------------------------
    # CONNECTION INITIALIZATION
    # --------------------------------------------------------

    def connect(self):
        """
        Start the serial worker.

        This method does not block until an ESP-NOW
        connection is established.

        Use wait_until_connected() when confirmation
        is required.
        """

        with self._lock:

            if (
                self._worker is not None
                and self._worker.is_alive()
            ):

                raise TransportError(
                    "Transport is already running"
                )

            self._shutdown_event.clear()

            self._stop_requested.set()

            self._frame_buffer.clear()

            self._latest_status = None

            self._last_ack_progress_at = None

            self._commands_sent = 0
            self._status_messages_received = 0
            self._malformed_messages = 0
            self._unexpected_restarts = 0

            self._serial_connected = False

            self._error = None

            self._clean_shutdown = False

            self._final_neutral_confirmed = False

            self._state = ConnectionState.CONNECTING

            self._worker = threading.Thread(
                target=self._worker_loop,
                name="KartVisionESP32Transport",
                daemon=True,
            )

            self._worker.start()

    # --------------------------------------------------------
    # WAIT FOR CONNECTION
    # --------------------------------------------------------

    def wait_until_connected(
        self,
        timeout=None
    ):

        if timeout is None:

            timeout = (
                self.config.startup_timeout
                + 1.0
            )

        if timeout <= 0:

            raise ValueError(
                "Timeout must be positive"
            )

        deadline = (
            time.monotonic()
            + timeout
        )

        while time.monotonic() < deadline:

            snapshot = self.snapshot()

            if (
                snapshot.connection_state
                == ConnectionState.CONNECTED
                and snapshot.confirmed_stopped
            ):

                return True

            if snapshot.connection_state in (
                ConnectionState.FAULT,
                ConnectionState.DISCONNECTED,
            ):

                return False

            time.sleep(0.01)

        return False

    # --------------------------------------------------------
    # PUBLIC STOP COMMAND
    # --------------------------------------------------------

    def request_stop(self):
        """
        Request prioritized STOP transmission.

        No serial writes are performed by the calling
        thread. The background worker owns the port.
        """

        self._stop_requested.set()

    def emergency_stop(self):

        self.request_stop()

    # --------------------------------------------------------
    # BENCH SAFETY RESTRICTIONS
    # --------------------------------------------------------

    def request_arm(self):

        raise TransportSafetyError(
            "ARM is disabled in Phase 5.2.3 "
            "STOP-only transport"
        )

    def send_drive(
        self,
        steering=0,
        throttle=0
    ):

        validate_axis(steering)
        validate_axis(throttle)

        if steering != 0 or throttle != 0:

            raise TransportSafetyError(
                "Nonzero drive commands are prohibited"
            )

        raise TransportSafetyError(
            "DRIVE is disabled in Phase 5.2.3"
        )

    # --------------------------------------------------------
    # INTERNAL STOP TRANSMISSION
    # --------------------------------------------------------

    def _write_stop(self):

        if self._serial is None:

            raise TransportError(
                "Serial connection unavailable"
            )

        payload = encode_stop()

        written = self._serial.write(payload)

        if written != len(payload):

            raise TransportError(
                "Incomplete STOP transmission"
            )

        with self._lock:

            self._commands_sent += 1

    # --------------------------------------------------------
    # FAULT MANAGEMENT
    # --------------------------------------------------------

    def _set_fault(self, message):

        with self._lock:

            self._error = str(message)

            self._state = ConnectionState.FAULT

            self._latest_status = None

            self._last_ack_progress_at = None

        self._stop_requested.set()

    # --------------------------------------------------------
    # FIRMWARE RESTART DETECTION
    # --------------------------------------------------------

    @staticmethod
    def _is_restart_message(frame):

        return (
            b"rst:" in frame
            or b"[BOOT 01]" in frame
            or b"BRIDGE READY" in frame
        )

    # --------------------------------------------------------
    # STATUS PROCESSING
    # --------------------------------------------------------

    def _process_status(
        self,
        frame
    ):

        now = self._clock()

        try:

            status = parse_status(
                frame,
                received_at=now,
            )

        except ProtocolError as error:

            with self._lock:

                self._malformed_messages += 1

            raise TransportError(
                f"Invalid ESP32 status: {error}"
            ) from error

        with self._lock:

            previous = self._latest_status

            if previous is not None:

                if (
                    status.sent < previous.sent
                    or status.acked < previous.acked
                    or status.lost < previous.lost
                ):

                    self._unexpected_restarts += 1

                    raise TransportError(
                        "ESP32 packet counters reset"
                    )

            if (
                status.steering != 0
                or status.throttle != 0
            ):

                raise TransportSafetyError(
                    "Non-neutral axes reported during "
                    "STOP-only operation"
                )

            if (
                previous is not None
                and status.acked > previous.acked
                and status.link
            ):

                self._last_ack_progress_at = now

            self._latest_status = status

            self._status_messages_received += 1

            if (
                self._state
                == ConnectionState.CONNECTED
            ):

                if not status.link:

                    raise TransportError(
                        "ESP-NOW link lost"
                    )

                if not status.reported_stopped:

                    raise TransportSafetyError(
                        "Unexpected active hardware state"
                    )

    # --------------------------------------------------------
    # SERIAL READ
    # --------------------------------------------------------

    def _read_serial(self):

        # Measure USB serial buffer inspection.

        waiting_start = self._clock()

        waiting = self._serial.in_waiting

        waiting_duration = (
            self._clock() - waiting_start
        )

        if waiting_duration >= 0.050:

            print(
                "[SERIAL TIMING] "
                f"in_waiting: "
                f"{waiting_duration * 1000:.1f} ms"
            )

        count = max(
            1,
            min(
                waiting,
                MAX_RECEIVE_BUFFER_BYTES,
            ),
        )

        available = (
            MAX_RECEIVE_BUFFER_BYTES
            - self._frame_buffer.buffered_bytes
        )

        count = min(count, available)

        if count <= 0:

            raise TransportError(
                "Serial receive buffer full"
            )

        # Measure the actual PySerial read operation.

        read_start = self._clock()

        data = self._serial.read(count)

        read_duration = (
            self._clock() - read_start
        )

        if read_duration >= 0.050:

            print(
                "[SERIAL TIMING] "
                f"read(): {read_duration * 1000:.1f} ms | "
                f"Requested: {count} | "
                f"Received: {len(data)}"
            )

        if not data:

            return

        # Measure serial frame parsing.

        parse_start = self._clock()

        frames = self._frame_buffer.feed(data)

        parse_duration = (
            self._clock() - parse_start
        )

        if parse_duration >= 0.050:

            print(
                "[SERIAL TIMING] "
                f"Frame parsing: "
                f"{parse_duration * 1000:.1f} ms"
            )

        # Process complete serial frames.

        for frame in frames:

            if is_status_message(frame):

                status_start = self._clock()

                self._process_status(frame)

                status_duration = (
                    self._clock() - status_start
                )

                if status_duration >= 0.050:

                    print(
                        "[SERIAL TIMING] "
                        f"Status processing: "
                        f"{status_duration * 1000:.1f} ms"
                    )

            elif self._is_restart_message(frame):

                with self._lock:

                    connected = (
                        self._state
                        == ConnectionState.CONNECTED
                    )

                if connected:

                    with self._lock:

                        self._unexpected_restarts += 1

                    raise TransportError(
                        "Unexpected ESP32 restart"
                    )

    # --------------------------------------------------------
    # STATUS HEALTH
    # --------------------------------------------------------

    def _healthy_status(self, now):

        status = self._latest_status

        progress = self._last_ack_progress_at

        if (
            status is None
            or progress is None
        ):

            return False

        if not status.is_confirmed_stopped(
            now=now,
            timeout_ms=(
                self.config
                .status_freshness_timeout_ms
            ),
        ):

            return False

        if (
            now - progress
            >= self.config.status_freshness_timeout
        ):

            return False

        return True

    # --------------------------------------------------------
    # CONNECTION MONITORING
    # --------------------------------------------------------

    def _check_connection(
        self,
        startup_deadline
    ):

        now = self._clock()

        with self._lock:

            if (
                self._state
                == ConnectionState.CONNECTING
            ):

                if self._healthy_status(now):

                    self._state = (
                        ConnectionState.CONNECTED
                    )

                elif now >= startup_deadline:

                    raise TransportError(
                        "ESP32 startup timeout"
                    )

            elif (
                self._state
                == ConnectionState.CONNECTED
            ):

                if not self._healthy_status(now):

                    detail = (
                        self._hardware_health_failure(now)
                    )

                    raise TransportError(
                        "Hardware status stale, "
                        "unhealthy or not neutral"
                        f" | Detail: {detail}"
                    )
    def _hardware_health_failure(self, now):

        status = self._latest_status
        progress = self._last_ack_progress_at

        if status is None:
            return "NO_HARDWARE_STATUS"

        if progress is None:
            return "NO_ACK_PROGRESS"

        timeout = self.config.status_freshness_timeout
        age = status.age_seconds(now)

        if not status.link:
            return "ESP_NOW_LINK_LOST"

        if not status.reported_stopped:
            return (
                "GATEWAY_NOT_STOPPED | "
                f"Mode={status.mode} | "
                f"Remote armed={status.remote_armed} | "
                f"Steering={status.steering} | "
                f"Throttle={status.throttle}"
            )

        if status.acked <= 0:
            return "NO_ACKNOWLEDGED_PACKETS"

        if age >= timeout:
            return (
                "STATUS_STALE | "
                f"Age={age * 1000:.1f} ms | "
                f"Sent={status.sent} | "
                f"Acked={status.acked} | "
                f"Lost={status.lost}"
            )

        ack_age = now - progress

        if ack_age >= timeout:
            return (
                "ACK_PROGRESS_STALE | "
                f"ACK age={ack_age * 1000:.1f} ms | "
                f"Status age={age * 1000:.1f} ms | "
                f"Sent={status.sent} | "
                f"Acked={status.acked} | "
                f"Lost={status.lost}"
            )

        return "UNKNOWN_HARDWARE_HEALTH_FAILURE"
    # --------------------------------------------------------
    # BACKGROUND WORKER
    # --------------------------------------------------------

    def _worker_loop(self):

        try:

            self._serial = self._open_serial()

            self._serial.reset_input_buffer()

            with self._lock:
                self._serial_connected = True

            startup_deadline = (
                self._clock()
                + self.config.startup_timeout
            )

            next_stop = self._clock()
            previous_iteration = self._clock()

            while not self._shutdown_event.is_set():

                now = self._clock()

                # Detect background worker scheduling delays.

                loop_gap = now - previous_iteration
                previous_iteration = now

                if loop_gap >= 0.100:

                    print(
                        "[TRANSPORT TIMING] "
                        f"Worker gap: {loop_gap * 1000:.1f} ms"
                    )

                # Monitor STOP transmission duration.

                if (
                    self._stop_requested.is_set()
                    or now >= next_stop
                ):

                    self._stop_requested.clear()

                    write_start = self._clock()

                    self._write_stop()

                    write_duration = (
                        self._clock() - write_start
                    )

                    if write_duration >= 0.050:

                        print(
                            "[TRANSPORT TIMING] "
                            f"STOP write: "
                            f"{write_duration * 1000:.1f} ms"
                        )

                    next_stop = (
                        now
                        + self.config.keepalive_interval
                    )

                # Monitor serial reception duration.

                read_start = self._clock()

                self._read_serial()

                read_duration = (
                    self._clock() - read_start
                )

                if read_duration >= 0.050:

                    print(
                        "[TRANSPORT TIMING] "
                        f"Serial read: "
                        f"{read_duration * 1000:.1f} ms"
                    )

                # Existing hardware safety validation.

                self._check_connection(
                    startup_deadline
                )

                self._shutdown_event.wait(0.001)

        except Exception as error:

            self._set_fault(
                f"{type(error).__name__}: {error}"
            )

        finally:

            self._close_serial()

    # --------------------------------------------------------
    # FINAL STOP VERIFICATION
    # --------------------------------------------------------

    def _verify_final_stop(self):

        if self._serial is None:

            return False

        # Discard previous read fragments and queued data.
        # Require subsequent acknowledgment progress.

        self._serial.reset_input_buffer()

        self._frame_buffer.clear()

        with self._lock:

            self._latest_status = None

            self._last_ack_progress_at = None

        self._write_stop()

        deadline = (
            self._clock()
            + self.config.stop_confirmation_timeout
        )

        next_stop = (
            self._clock()
            + self.config.keepalive_interval
        )

        while self._clock() < deadline:

            now = self._clock()

            if now >= next_stop:

                self._write_stop()

                next_stop = (
                    now
                    + self.config.keepalive_interval
                )

            self._read_serial()

            with self._lock:

                if self._healthy_status(
                    self._clock()
                ):

                    return True

            time.sleep(0.001)

        return False

    # --------------------------------------------------------
    # WORKER-OWNED SERIAL CLEANUP
    # --------------------------------------------------------

    def _close_serial(self):

        final_neutral = False

        clean_shutdown = False

        with self._lock:

            had_fault = (
                self._state == ConnectionState.FAULT
            )

            if not had_fault:

                self._state = (
                    ConnectionState.STOPPING
                )

        try:

            if self._serial is not None:

                if self._serial.is_open:

                    if had_fault:

                        # Best-effort STOP on fault.
                        # Do not claim confirmed safety.

                        self._write_stop()

                    else:

                        final_neutral = (
                            self._verify_final_stop()
                        )

        except Exception as error:

            self._set_fault(
                f"Final STOP failed: {error}"
            )

        finally:

            if self._serial is not None:

                try:

                    self._serial.close()

                    clean_shutdown = (
                        not self._serial.is_open
                    )

                except Exception as error:

                    self._set_fault(
                        f"Serial close failed: {error}"
                    )

            with self._lock:

                self._serial_connected = False

                self._serial = None

                self._latest_status = None

                self._last_ack_progress_at = None

                self._clean_shutdown = clean_shutdown

                self._final_neutral_confirmed = (
                    final_neutral
                )

                if (
                    self._state
                    != ConnectionState.FAULT
                ):

                    if not (
                        clean_shutdown
                        and final_neutral
                    ):

                        self._error = (
                            "Final neutral shutdown "
                            "not confirmed"
                        )

                        self._state = (
                            ConnectionState.FAULT
                        )

                    else:

                        self._state = (
                            ConnectionState.DISCONNECTED
                        )

    # --------------------------------------------------------
    # PUBLIC DISCONNECT
    # --------------------------------------------------------

    def disconnect(
        self,
        timeout=3.0
    ):

        if timeout <= 0:

            raise ValueError(
                "Disconnect timeout must be positive"
            )

        self.request_stop()

        self._shutdown_event.set()

        with self._lock:

            worker = self._worker

        if worker is not None:

            if worker is threading.current_thread():

                raise TransportError(
                    "Worker cannot join itself"
                )

            worker.join(timeout=timeout)

            if worker.is_alive():

                self._set_fault(
                    "Serial worker shutdown timed out"
                )

                return False

        with self._lock:

            return (
                self._clean_shutdown
                and self._final_neutral_confirmed
                and self._state
                == ConnectionState.DISCONNECTED
            )

    # --------------------------------------------------------
    # STATUS SNAPSHOT
    # --------------------------------------------------------

    def snapshot(self):

        now = self._clock()

        with self._lock:

            status = self._latest_status

            age = None

            healthy = False

            if (
                status is not None
                and self._state
                == ConnectionState.CONNECTED
                and self._serial_connected
            ):

                age = status.age_seconds(now)

                healthy = (
                    self._healthy_status(now)
                )

            return TransportSnapshot(
                connection_state=self._state,
                port=self.config.bridge_port,
                serial_connected=(
                    self._serial_connected
                ),
                status=status,
                status_age_seconds=age,
                link_healthy=healthy,
                confirmed_stopped=healthy,
                remote_armed=(
                    status.remote_armed
                    if healthy
                    else None
                ),
                steering=(
                    status.steering
                    if healthy
                    else None
                ),
                throttle=(
                    status.throttle
                    if healthy
                    else None
                ),
                rtt_ms=(
                    status.rtt_ms
                    if healthy
                    else None
                ),
                commands_sent=self._commands_sent,
                status_messages_received=(
                    self._status_messages_received
                ),
                malformed_messages=(
                    self._malformed_messages
                ),
                unexpected_restarts=(
                    self._unexpected_restarts
                ),
                error=self._error,
                clean_shutdown=(
                    self._clean_shutdown
                ),
                final_neutral_confirmed=(
                    self._final_neutral_confirmed
                ),
            )


# ============================================================
# LIVE BENCH DEMONSTRATION
# ============================================================

def demonstrate_transport():

    print("=" * 65)
    print("KARTVISION AI - ESP32 SERIAL TRANSPORT")
    print("=" * 65)
    print("Phase: 5.2.3")
    print("Version: 0.5.0-dev")
    print("Mode: STOP-ONLY BENCH TEST")
    print("No ARM or DRIVE commands transmitted.")
    print("=" * 65)

    confirmation = input(
        "Confirm physical kart and actuators "
        "are disconnected (YES): "
    )

    if confirmation.strip().upper() != "YES":

        print("Test cancelled.")

        return 1

    transport = ESP32Transport()

    success = False

    try:

        print(
            f"Opening "
            f"{transport.config.bridge_port}..."
        )

        transport.connect()

        if not transport.wait_until_connected():

            raise TransportError(
                transport.last_error
                or "Connection confirmation failed"
            )

        print(
            "[PASS] ESP32 bridge connected"
        )

        print(
            "[PASS] Fresh neutral gateway status"
        )

        print("-" * 65)

        deadline = time.monotonic() + 30.0

        while time.monotonic() < deadline:

            snapshot = transport.snapshot()

            if not snapshot.link_healthy:

                raise TransportError(
                    snapshot.error
                    or "Link unhealthy"
                )

            status = snapshot.status

            print(
                f"State: "
                f"{snapshot.connection_state.value} | "
                f"STOP: {snapshot.confirmed_stopped} | "
                f"Sent: {status.sent} | "
                f"ACK: {status.acked} | "
                f"Lost: {status.lost} | "
                f"RTT: {snapshot.rtt_ms} ms"
            )

            time.sleep(1.0)

        success = True

    except KeyboardInterrupt:

        print("Demo interrupted by user.")

    except Exception as error:

        print(f"[FAIL] {error}")

    finally:

        shutdown_ok = transport.disconnect()

        final = transport.snapshot()

        print()
        print("=" * 65)
        print("TRANSPORT DEMONSTRATION SUMMARY")
        print("=" * 65)

        print(
            f"Commands sent: "
            f"{final.commands_sent}"
        )

        print(
            f"Status messages received: "
            f"{final.status_messages_received}"
        )

        print(
            f"Malformed messages: "
            f"{final.malformed_messages}"
        )

        print(
            f"Unexpected restarts: "
            f"{final.unexpected_restarts}"
        )

        print(
            f"Final neutral confirmed: "
            f"{final.final_neutral_confirmed}"
        )

        print(
            f"Clean shutdown: "
            f"{final.clean_shutdown}"
        )

        success = (
            success
            and shutdown_ok
            and final.malformed_messages == 0
            and final.unexpected_restarts == 0
            and final.error is None
        )

        print(
            "RESULT: "
            + ("PASS" if success else "FAIL")
        )

        if final.error:

            print(f"Error: {final.error}")

        print("=" * 65)

    return 0 if success else 1


if __name__ == "__main__":

    raise SystemExit(
        demonstrate_transport()
    )
"""
KartVision AI
Phase 5.2.4.2 - Hardware Controller
Version 0.5.2

STOP-only hardware supervision.
Physical vehicle control remains disabled.
"""

from dataclasses import dataclass

from esp32_transport import ConnectionState
from esp32_transport import ESP32Transport
from safety import SafetyController


@dataclass(frozen=True, slots=True)
class HardwareControllerSnapshot:
    connected: bool
    link_healthy: bool
    confirmed_stopped: bool
    remote_armed: bool | None
    armed: bool
    emergency_stop: bool
    stop_reason: str | None
    steering: int
    throttle: int
    rtt_ms: int | None
    connection_state: str
    error: str | None
    bench_only: bool = True
    drive_enabled: bool = False


class HardwareController:

    def __init__(self, transport=None):

        self.transport = (
            transport
            if transport is not None
            else ESP32Transport()
        )

        self.safety = SafetyController()

    @property
    def armed(self):
        return False

    def connect(self):

        self.safety.stop("CONNECTING")
        self.transport.request_stop()

        try:
            return self.transport.connect()

        except Exception:
            self.safety.stop("CONNECTION_ERROR")
            self.transport.request_stop()
            raise

    def emergency_stop(self, reason="EMERGENCY_STOP"):

        self.safety.stop(reason)
        self.transport.emergency_stop()

    def request_arm(self):

        self.emergency_stop("BENCH_ONLY")

        return False

    def update(
        self,
        steering=0,
        throttle=0,
        input_connected=True,
        reset_requested=False,
        stop_requested=False,
        button_pressed=False,
        running=True,
    ):

        try:
            status = self.transport.snapshot()

            if not running:
                reason = "SHUTDOWN"

            elif stop_requested or button_pressed:
                reason = "EMERGENCY_STOP"

            elif not input_connected:
                reason = "INPUT_DISCONNECTED"

            elif status.connection_state == ConnectionState.FAULT:
                reason = "TRANSPORT_FAULT"

            elif not status.serial_connected:
                reason = "HARDWARE_DISCONNECTED"

            elif (
                status.connection_state
                != ConnectionState.CONNECTED
            ):
                reason = "HARDWARE_UNAVAILABLE"

            elif status.remote_armed is True:
                reason = "UNEXPECTED_REMOTE_ARM"

            elif not status.link_healthy:
                reason = "LINK_UNHEALTHY"

            elif not status.confirmed_stopped:
                reason = "STOP_NOT_CONFIRMED"

            elif reset_requested:
                reason = "BENCH_ONLY"

            elif steering != 0 or throttle != 0:
                reason = "DRIVE_BLOCKED"

            else:
                reason = self.safety.stop_reason or "BENCH_ONLY"

            self.emergency_stop(reason)

            return 0, 0

        except Exception:
            self.emergency_stop("CONTROLLER_ERROR")
            raise

    def snapshot(self):

        status = self.transport.snapshot()

        connected = (
            status.connection_state == ConnectionState.CONNECTED
            and status.serial_connected
        )

        return HardwareControllerSnapshot(
            connected=connected,
            link_healthy=status.link_healthy,
            confirmed_stopped=status.confirmed_stopped,
            remote_armed=status.remote_armed,
            armed=False,
            emergency_stop=True,
            stop_reason=self.safety.stop_reason,
            steering=0,
            throttle=0,
            rtt_ms=status.rtt_ms,
            connection_state=status.connection_state.value,
            error=status.error,
            bench_only=True,
            drive_enabled=False,
        )

    def disconnect(self, timeout=3.0):

        self.emergency_stop("SHUTDOWN")

        return self.transport.disconnect(
            timeout=timeout
        )
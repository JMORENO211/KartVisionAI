"""
KartVision AI
Phase 5.2.5.6.3 - Hardware Controller
Version 0.5.3

STOP-only hardware supervision.

Features:
- Independent ESP32 transport scheduling
- Transition-based STOP requests
- Emergency stop prioritization
- Hardware connection monitoring
- Safe shutdown
- Physical vehicle control disabled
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

        # Track safety-state transitions so the
        # dashboard does not continuously trigger
        # redundant STOP transmissions.

        self._last_stop_reason = None

    # ========================================================
    # ARMING STATUS
    # ========================================================

    @property
    def armed(self):

        # Physical hardware arming remains disabled.

        return False

    # ========================================================
    # CONNECTION MANAGEMENT
    # ========================================================

    def connect(self):

        self._last_stop_reason = None

        self.safety.stop("CONNECTING")

        self.transport.request_stop()

        try:

            return self.transport.connect()

        except Exception:

            self.safety.stop("CONNECTION_ERROR")

            self.transport.request_stop()

            raise

    # ========================================================
    # EXPLICIT EMERGENCY STOP
    # ========================================================

    def emergency_stop(
        self,
        reason="EMERGENCY_STOP"
    ):

        # Explicit emergency stop requests always
        # receive priority.

        self.safety.stop(reason)

        self._last_stop_reason = reason

        self.transport.emergency_stop()

    # ========================================================
    # TRANSITION-BASED STOP MANAGEMENT
    # ========================================================

    def _maintain_stop(self, reason):

        # Software remains stopped on every update.

        self.safety.stop(reason)

        # Request prioritized STOP when the safety
        # condition changes.
        #
        # The transport worker independently maintains
        # periodic STOP keepalive transmissions.

        if reason != self._last_stop_reason:

            self.transport.emergency_stop()

            self._last_stop_reason = reason

    # ========================================================
    # ARMING RESTRICTIONS
    # ========================================================

    def request_arm(self):

        self.emergency_stop("BENCH_ONLY")

        return False

    # ========================================================
    # HARDWARE SUPERVISION
    # ========================================================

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

            # Shutdown takes priority.

            if not running:

                reason = "SHUTDOWN"

            # Explicit operator stop requests
            # take priority over normal monitoring.

            elif stop_requested or button_pressed:

                reason = "EMERGENCY_STOP"

            elif not input_connected:

                reason = "INPUT_DISCONNECTED"

            elif (
                status.connection_state
                == ConnectionState.FAULT
            ):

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

                reason = (
                    self.safety.stop_reason
                    or "BENCH_ONLY"
                )

            self._maintain_stop(reason)

            # Hardware movement remains prohibited,
            # regardless of the requested input.

            return 0, 0

        except Exception:

            self.emergency_stop(
                "CONTROLLER_ERROR"
            )

            raise

    # ========================================================
    # READ-ONLY HARDWARE SNAPSHOT
    # ========================================================

    def snapshot(self):

        status = self.transport.snapshot()

        connected = (
            status.connection_state
            == ConnectionState.CONNECTED
            and status.serial_connected
        )

        return HardwareControllerSnapshot(

            connected=connected,

            link_healthy=status.link_healthy,

            confirmed_stopped=(
                status.confirmed_stopped
            ),

            remote_armed=status.remote_armed,

            armed=False,

            emergency_stop=True,

            stop_reason=self.safety.stop_reason,

            steering=0,

            throttle=0,

            rtt_ms=status.rtt_ms,

            connection_state=(
                status.connection_state.value
            ),

            error=status.error,

            bench_only=True,

            drive_enabled=False,
        )

    # ========================================================
    # SAFE SHUTDOWN
    # ========================================================

    def disconnect(self, timeout=3.0):

        self.emergency_stop("SHUTDOWN")

        return self.transport.disconnect(
            timeout=timeout
        )
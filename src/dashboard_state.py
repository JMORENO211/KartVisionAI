
"""
KartVision AI
Phase 4E - Dashboard State Model
Version 0.4.5

Features:
- Xbox and Arduino controller state
- Hardware connectivity tracking
- Safety-state classification
- Raw and normalized controller inputs
- Safety-filtered vehicle commands
- Telemetry recording status
- Active telemetry filename and path
- Session timing and sample tracking

Visualization only.
Safety enforcement remains in safety.py.
"""

from dataclasses import dataclass, field
from time import monotonic
from math import isfinite
from hardware_service_protocol import HardwareServiceStatus, ServiceState

from dashboard_config import (
    MODE_MANUAL,
    MAX_PERCENT,
    MAX_COMMAND
)


@dataclass
class DashboardState:

    # ======================================
    # APPLICATION INFORMATION
    # ======================================

    mode: str = MODE_MANUAL
    input_source: str = "xbox"

    # ======================================
    # CONTROLLER CONNECTION
    # ======================================

    controller_connected: bool = False

    # ======================================
    # HARDWARE CONNECTIONS
    # ======================================

    xbox_connected: bool = False
    arduino_connected: bool = False
    bridge_connected: bool = False
    gateway_connected: bool = False
    vehicle_connected: bool = False
    vision_active: bool = False
     # ======================================
    # LIVE ESP32 HARDWARE STATUS
    # ======================================

    hardware_monitoring_active: bool = False

    hardware_connection_state: str = "DISCONNECTED"

    hardware_link_healthy: bool = False

    hardware_confirmed_stopped: bool = False

    hardware_remote_armed: bool | None = None

    hardware_rtt_ms: int | None = None

    hardware_error: str | None = None

    hardware_stop_reason: str | None = None

    hardware_bench_only: bool = True

    hardware_drive_enabled: bool = False

    hardware_updated_at: float | None = None

    # ======================================
    # SAFETY INFORMATION
    # ======================================

    armed: bool = False
    emergency_stop: bool = True
    stop_reason: str | None = "STARTUP"

    # ======================================
    # RAW CONTROLLER INPUTS
    # ======================================

    raw_x: float = 0.0
    raw_y: float = 0.0

    # ======================================
    # NORMALIZED CONTROLLER INPUTS
    # ======================================

    steering_pct: float = 0.0
    throttle_pct: float = 0.0

    # ======================================
    # FINAL CONTROLLER COMMANDS
    # ======================================

    steering_cmd: int = 0
    throttle_cmd: int = 0

    # ======================================
    # TELEMETRY INFORMATION
    # ======================================

    recording: bool = False
    sample_count: int = 0
    telemetry_hz: float = 0.0

    telemetry_filename: str = ""
    telemetry_filepath: str = ""

    # ======================================
    # SESSION INFORMATION
    # ======================================

    session_start: float = field(
        default_factory=monotonic
    )

    # ======================================
    # SESSION TIMER
    # ======================================

    @property
    def elapsed_seconds(self):

        return max(
            0.0,
            monotonic() - self.session_start
        )

    @property
    def elapsed_formatted(self):

        seconds = int(self.elapsed_seconds)

        hours, remainder = divmod(
            seconds,
            3600
        )

        minutes, seconds = divmod(
            remainder,
            60
        )

        return (
            f"{hours:02d}:"
            f"{minutes:02d}:"
            f"{seconds:02d}"
        )

    # ======================================
    # SAFETY STATUS
    # ======================================

    @property
    def safety_status(self):

        # Controller connectivity takes
        # priority in the visual indicator.

        if not self.controller_connected:
            return "DISCONNECTED"

        # Distinguish normal startup disarming
        # from an active safety stop.

        if self.emergency_stop:

            if self.stop_reason == "STARTUP":
                return "DISARMED"

            return "EMERGENCY STOP"

        if self.armed:
            return "ARMED"

        return "DISARMED"

    # ======================================
    # CONNECTION STATUS
    # ======================================

    @property
    def connection_status(self):

        if self.controller_connected:
            return "ONLINE"

        return "OFFLINE"

    # ======================================
    # VEHICLE STATUS
    # ======================================

    @property
    def vehicle_status(self):

        if self.vehicle_connected:
            return "CONNECTED"

        return "DISCONNECTED"

    # ======================================
    # TELEMETRY RECORDING STATUS
    # ======================================

    @property
    def telemetry_status(self):

        if self.recording:
            return "RECORDING"

        return "NOT RECORDING"

    # ======================================
    # TELEMETRY DISPLAY FILENAME
    # ======================================

    @property
    def telemetry_display_filename(self):

        if self.telemetry_filename:
            return self.telemetry_filename

        return "NO RECORDING FILE"

    # ======================================
    # UPDATE CONTROLLER INPUT
    # ======================================

    def update_input(
        self,
        raw_x,
        raw_y,
        steering,
        throttle
    ):

        self.raw_x = float(raw_x)
        self.raw_y = float(raw_y)

        self.steering_pct = max(
            -MAX_PERCENT,
            min(
                MAX_PERCENT,
                float(steering)
            )
        )

        self.throttle_pct = max(
            -MAX_PERCENT,
            min(
                MAX_PERCENT,
                float(throttle)
            )
        )

    # ======================================
    # UPDATE FINAL COMMAND
    # ======================================

    def update_command(self, command):

        self.steering_cmd = max(
            -MAX_COMMAND,
            min(
                MAX_COMMAND,
                int(command["steering"])
            )
        )

        self.throttle_cmd = max(
            -MAX_COMMAND,
            min(
                MAX_COMMAND,
                int(command["throttle"])
            )
        )

    # ======================================
    # UPDATE SAFETY STATE
    # ======================================

    def update_safety(
        self,
        armed,
        emergency_stop,
        connected,
        stop_reason="EMERGENCY_STOP"
    ):

        self.controller_connected = bool(
            connected
        )

        self.emergency_stop = bool(
            emergency_stop
        )

        self.stop_reason = (
            stop_reason
            if self.emergency_stop
            else None
        )

        # Never report an armed state when
        # disconnected or safety-locked.

        self.armed = (
            bool(armed)
            and self.controller_connected
            and not self.emergency_stop
        )

    # ======================================
    # UPDATE CONTROLLER CONNECTION
    # ======================================

    def update_connection(
        self,
        input_source,
        connected
    ):

        if input_source not in (
            "xbox",
            "arduino"
        ):

            raise ValueError(
                "Invalid input source"
            )

        self.input_source = input_source

        self.controller_connected = bool(
            connected
        )

        self.xbox_connected = (
            input_source == "xbox"
            and self.controller_connected
        )

        self.arduino_connected = (
            input_source == "arduino"
            and self.controller_connected
        )

        # Prevent an armed dashboard indicator
        # when the controller is disconnected.

        if not self.controller_connected:
            self.armed = False

    # ======================================
    # UPDATE TELEMETRY
    # ======================================

    def update_telemetry(
        self,
        recording,
        sample_count,
        telemetry_hz,
        filename=None,
        filepath=None
    ):

        self.recording = bool(recording)

        self.sample_count = max(
            0,
            int(sample_count)
        )

        self.telemetry_hz = max(
            0.0,
            float(telemetry_hz)
        )

        # Optional parameters preserve
        # compatibility with existing calls.

        if filename is not None:

            self.telemetry_filename = str(
                filename
            )

        if filepath is not None:

            self.telemetry_filepath = str(
                filepath
            )

    # ======================================
    # SET TELEMETRY RECORDING FILE
    # ======================================

    def set_telemetry_file(
        self,
        filename,
        filepath
    ):

        self.telemetry_filename = str(
            filename
        )

        self.telemetry_filepath = str(
            filepath
        )

    # ======================================
    # CLEAR TELEMETRY RECORDING FILE
    # ======================================

    def clear_telemetry_file(self):

        self.telemetry_filename = ""
        self.telemetry_filepath = ""
        self.recording = False

    # ======================================
    # RESET SESSION
    # ======================================

    def reset_session(self):

        self.session_start = monotonic()

        self.sample_count = 0
        self.telemetry_hz = 0.0

        self.clear_telemetry_file()

        # ======================================
    # HARDWARE STATUS PROPERTIES
    # ======================================

    @property
    def hardware_status_fresh(self):

        if self.hardware_updated_at is None:
            return False

        age = monotonic() - self.hardware_updated_at

        return 0 <= age <= 0.350

    @property
    def hardware_link_status(self):

        if not self.hardware_monitoring_active:
            return "NOT MONITORED"

        if not self.hardware_status_fresh:
            return "STALE"

        if self.hardware_link_healthy:
            return "HEALTHY"

        return "UNAVAILABLE"

    @property
    def hardware_gateway_status(self):

        if (
            not self.hardware_monitoring_active
            or not self.hardware_status_fresh
        ):
            return "UNKNOWN"

        if self.hardware_remote_armed is True:
            return "ARMED"

        if (
            self.hardware_link_healthy
            and self.hardware_confirmed_stopped
            and self.hardware_remote_armed is False
        ):
            return "STOPPED"

        return "UNKNOWN"

    @property
    def hardware_rtt_display(self):

        if (
            not self.hardware_status_fresh
            or not self.hardware_link_healthy
            or self.hardware_rtt_ms is None
        ):
            return "N/A"

        return f"{self.hardware_rtt_ms} ms"

    @property
    def hardware_operating_mode(self):

        if self.hardware_bench_only:
            return "BENCH ONLY"

        return "UNKNOWN"

    # ======================================
    # UPDATE LIVE HARDWARE STATUS
    # ======================================

    def update_hardware(self, snapshot, *, stop_reason=None):

        self.hardware_monitoring_active = True

        connection = snapshot.connection_state
        self.hardware_connection_state = getattr(connection, "value", connection)

        self.bridge_connected = bool(
            snapshot.connected
        )

        self.hardware_link_healthy = bool(
            snapshot.link_healthy
            and snapshot.connected
        )

        self.gateway_connected = (
            self.hardware_link_healthy
        )

        self.hardware_confirmed_stopped = bool(
            snapshot.confirmed_stopped
            and self.hardware_link_healthy
            and snapshot.remote_armed is False
        )

        self.hardware_remote_armed = (
            snapshot.remote_armed
            if snapshot.connected
            else None
        )

        self.hardware_rtt_ms = (
            snapshot.rtt_ms
            if self.hardware_link_healthy
            else None
        )

        self.hardware_error = snapshot.error

        self.hardware_stop_reason = (
            stop_reason if stop_reason is not None
            else getattr(snapshot, "stop_reason", "BENCH_ONLY")
        )

        self.hardware_bench_only = bool(
            snapshot.bench_only
        )

        # Preserve this phase's STOP-only restriction.
        self.hardware_drive_enabled = False

        # ESP32 gateway connectivity does not prove
        # physical vehicle connectivity.
        self.vehicle_connected = False

        now = monotonic()
        if isinstance(snapshot, HardwareServiceStatus):
            # The IPC client already includes transport and queue age.
            # Repainting a cached snapshot must not refresh its timestamp.
            age = snapshot.status_age_seconds
            if (snapshot.service_state == ServiceState.STARTING
                    and self.hardware_connection_state in ("DISCONNECTED", "CONNECTING")
                    and age is None):
                self.hardware_connection_state = "CONNECTING"
                self.hardware_updated_at = now
                fresh = False  # startup indicator only; no confirmed hardware
            else:
                valid_age = age is not None and isfinite(age) and age >= 0
                self.hardware_updated_at = now - age if valid_age else None
                fresh = valid_age and age < 0.350
            if not fresh or snapshot.service_state != ServiceState.RUNNING:
                self.hardware_link_healthy = False
                self.gateway_connected = False
                self.hardware_confirmed_stopped = False
                self.hardware_remote_armed = None
                self.hardware_rtt_ms = None
                if not fresh:
                    self.bridge_connected = False
        else:
            # Preserve the legacy controller snapshot interface used by
            # existing dashboard tests and simulation tools.
            self.hardware_updated_at = now

    # ======================================
    # CLEAR LIVE HARDWARE STATUS
    # ======================================

    def clear_hardware(self):

        self.hardware_monitoring_active = False
        self.hardware_connection_state = "DISCONNECTED"

        self.bridge_connected = False
        self.gateway_connected = False
        self.vehicle_connected = False

        self.hardware_link_healthy = False
        self.hardware_confirmed_stopped = False
        self.hardware_remote_armed = None
        self.hardware_rtt_ms = None
        self.hardware_error = None
        self.hardware_stop_reason = None

        self.hardware_bench_only = True
        self.hardware_drive_enabled = False

        self.hardware_updated_at = None

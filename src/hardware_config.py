"""
KartVision AI
Phase 5.2.1 - Hardware Configuration

Version: 0.5.0-dev

Centralized configuration for ESP32 bench communication.

This module does not open serial ports, transmit commands,
arm hardware, or perform physical vehicle control.
"""

import math

from dataclasses import dataclass
from enum import IntEnum


# ============================================================
# PROJECT INFORMATION
# ============================================================

PROJECT_NAME = "KartVision AI"
VERSION = "0.5.0-dev"
HARDWARE_PHASE = "5.2.1"

FIRMWARE_PROTOCOL_VERSION = "0.3.0"

BENCH_ONLY = True
PHYSICAL_VEHICLE_CONTROL_ENABLED = False
AUTO_REARM_ENABLED = False


# ============================================================
# SERIAL PARAMETERS
# ============================================================

BRIDGE_PORT = "COM7"
GATEWAY_PORT = "COM6"
ARDUINO_PORT = "COM5"

BAUD_RATE = 115200

SERIAL_READ_TIMEOUT_SECONDS = 0.01
SERIAL_WRITE_TIMEOUT_SECONDS = 0.10

SERIAL_STARTUP_TIMEOUT_SECONDS = 15.0

SERIAL_ENCODING = "ascii"
SERIAL_NEWLINE = "\n"

MAX_COMMAND_BYTES = 47
MAX_STATUS_BYTES = 256
MAX_RECEIVE_BUFFER_BYTES = 4096


# ============================================================
# ESP-NOW CONFIGURATION
# ============================================================

ESP_NOW_CHANNEL = 6

ESP_NOW_PACKET_BYTES = 24

COMMAND_MAGIC = 0x4B563330
ACK_MAGIC = 0x4B564143

BRIDGE_MAC = "F4:65:0B:C5:23:7C"
GATEWAY_MAC = "4C:C3:82:09:99:5C"

ESP_NOW_ENCRYPTION_ENABLED = False

MAX_OUTSTANDING_PACKETS = 1


# ============================================================
# TIMING CONFIGURATION
# ============================================================

COMMAND_INTERVAL_MS = 20
STATUS_INTERVAL_MS = 100

COMMAND_FREQUENCY_HZ = (
    1000.0 / COMMAND_INTERVAL_MS
)

STATUS_FREQUENCY_HZ = (
    1000.0 / STATUS_INTERVAL_MS
)

HOST_WATCHDOG_MS = 250
GATEWAY_WATCHDOG_MS = 250
ACK_TIMEOUT_MS = 60

HOST_KEEPALIVE_INTERVAL_MS = 50

STATUS_FRESHNESS_TIMEOUT_MS = 350

RECONNECT_INITIAL_DELAY_SECONDS = 1.0
RECONNECT_MAX_DELAY_SECONDS = 5.0

ARM_CONFIRMATION_TIMEOUT_SECONDS = 2.0
STOP_CONFIRMATION_TIMEOUT_SECONDS = 1.0


# ============================================================
# PERFORMANCE ACCEPTANCE TARGETS
# ============================================================

MIN_PACKET_DELIVERY_PERCENT = 99.0
MAX_PACKET_LOSS_PERCENT = 1.0

MIN_COMMAND_FREQUENCY_HZ = 45.0
MAX_COMMAND_FREQUENCY_HZ = 51.0

MIN_STATUS_FREQUENCY_HZ = 8.0

MAX_AVERAGE_RTT_MS = 10.0
MAX_ACCEPTED_RTT_MS = ACK_TIMEOUT_MS


# ============================================================
# COMMAND RANGE
# ============================================================

AXIS_MIN = -127
AXIS_MAX = 127
AXIS_NEUTRAL = 0

STOP_COMMAND = "S"
ARM_COMMAND = "A"

NEUTRAL_DRIVE_COMMAND = "D,0,0"

STATUS_PREFIX = "STAT"
STATUS_FIELD_COUNT = 10

UINT32_MAX = 0xFFFFFFFF


# ============================================================
# OPERATING MODES
# ============================================================

class OperatingMode(IntEnum):

    STOP = 0
    ARM = 1
    DRIVE = 2


DEFAULT_OPERATING_MODE = OperatingMode.STOP


# ============================================================
# HARDWARE CONFIGURATION MODEL
# ============================================================

@dataclass(frozen=True, slots=True)
class HardwareConfig:
    """
    Immutable runtime configuration.

    The firmware timing constants remain fixed unless the
    corresponding ESP32 firmware is explicitly updated.
    """

    bridge_port: str = BRIDGE_PORT

    gateway_port: str = GATEWAY_PORT

    arduino_port: str = ARDUINO_PORT

    baud_rate: int = BAUD_RATE

    read_timeout: float = (
        SERIAL_READ_TIMEOUT_SECONDS
    )

    write_timeout: float = (
        SERIAL_WRITE_TIMEOUT_SECONDS
    )

    startup_timeout: float = (
        SERIAL_STARTUP_TIMEOUT_SECONDS
    )

    keepalive_interval_ms: int = (
        HOST_KEEPALIVE_INTERVAL_MS
    )

    status_freshness_timeout_ms: int = (
        STATUS_FRESHNESS_TIMEOUT_MS
    )

    reconnect_initial_delay: float = (
        RECONNECT_INITIAL_DELAY_SECONDS
    )

    reconnect_max_delay: float = (
        RECONNECT_MAX_DELAY_SECONDS
    )

    arm_confirmation_timeout: float = (
        ARM_CONFIRMATION_TIMEOUT_SECONDS
    )

    stop_confirmation_timeout: float = (
        STOP_CONFIRMATION_TIMEOUT_SECONDS
    )

    def __post_init__(self):

        ports = (
            self.bridge_port,
            self.gateway_port,
            self.arduino_port,
        )

        for port in ports:

            if (
                not isinstance(port, str)
                or not port.strip()
                or port != port.strip()
            ):

                raise ValueError(
                    "Serial ports must be nonempty "
                    "strings without surrounding whitespace"
                )

        normalized_ports = {
            port.upper()
            for port in ports
        }

        if len(normalized_ports) != len(ports):

            raise ValueError(
                "Hardware serial ports must be unique"
            )

        if (
            type(self.baud_rate) is not int
            or self.baud_rate != BAUD_RATE
        ):

            raise ValueError(
                "Baud rate must match the current "
                "ESP32 firmware"
            )

        positive_values = {
            "read_timeout": self.read_timeout,
            "write_timeout": self.write_timeout,
            "startup_timeout": self.startup_timeout,
            "reconnect_initial_delay": (
                self.reconnect_initial_delay
            ),
            "reconnect_max_delay": (
                self.reconnect_max_delay
            ),
            "arm_confirmation_timeout": (
                self.arm_confirmation_timeout
            ),
            "stop_confirmation_timeout": (
                self.stop_confirmation_timeout
            ),
        }

        for name, value in positive_values.items():

            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or value <= 0
            ):

                raise ValueError(
                    f"{name} must be finite and positive"
                )

        if (
            type(self.keepalive_interval_ms) is not int
            or not 0 < self.keepalive_interval_ms <= 100
        ):

            raise ValueError(
                "Keepalive interval must be "
                "between 1 and 100 ms"
            )

        if self.read_timeout >= self.keepalive_interval:

            raise ValueError(
                "Serial read timeout must be shorter "
                "than the keepalive interval"
            )

        if (
            self.write_timeout
            + self.keepalive_interval
            >= HOST_WATCHDOG_MS / 1000.0
        ):

            raise ValueError(
                "Write timeout and keepalive interval "
                "leave insufficient host watchdog margin"
            )

        if (
            type(self.status_freshness_timeout_ms)
            is not int
            or not STATUS_INTERVAL_MS
            < self.status_freshness_timeout_ms
            <= 500
        ):

            raise ValueError(
                "Status freshness timeout must be "
                "greater than 100 ms and no more "
                "than 500 ms"
            )

        if (
            self.reconnect_initial_delay
            > self.reconnect_max_delay
        ):

            raise ValueError(
                "Initial reconnect delay cannot "
                "exceed maximum reconnect delay"
            )

        if (
            self.arm_confirmation_timeout
            <= self.status_freshness_timeout
        ):

            raise ValueError(
                "ARM confirmation timeout is too short"
            )

        if (
            self.stop_confirmation_timeout
            <= self.status_freshness_timeout
        ):

            raise ValueError(
                "STOP confirmation timeout is too short"
            )

    # --------------------------------------------------------
    # CONVERT TIMING VALUES
    # --------------------------------------------------------

    @property
    def keepalive_interval(self):

        return self.keepalive_interval_ms / 1000.0

    @property
    def status_freshness_timeout(self):

        return self.status_freshness_timeout_ms / 1000.0

    @property
    def host_watchdog_timeout(self):

        return HOST_WATCHDOG_MS / 1000.0

    @property
    def gateway_watchdog_timeout(self):

        return GATEWAY_WATCHDOG_MS / 1000.0

    @property
    def ack_timeout(self):

        return ACK_TIMEOUT_MS / 1000.0

    @property
    def bench_only(self):

        return BENCH_ONLY

    @property
    def physical_vehicle_control_enabled(self):

        return PHYSICAL_VEHICLE_CONTROL_ENABLED

    @property
    def auto_rearm_enabled(self):

        return AUTO_REARM_ENABLED


# ============================================================
# DEFAULT CONFIGURATION
# ============================================================

DEFAULT_HARDWARE_CONFIG = HardwareConfig()


# ============================================================
# CONFIGURATION DISPLAY
# ============================================================

def print_hardware_configuration(
    config=DEFAULT_HARDWARE_CONFIG
):

    print("=" * 65)
    print("KARTVISION AI - HARDWARE CONFIGURATION")
    print("=" * 65)

    print(f"Version: {VERSION}")
    print(f"Phase: {HARDWARE_PHASE}")

    print(
        f"Firmware protocol: "
        f"{FIRMWARE_PROTOCOL_VERSION}"
    )

    print("-" * 65)
    print("SERIAL CONFIGURATION")
    print("-" * 65)

    print(f"Bridge port: {config.bridge_port}")
    print(f"Gateway port: {config.gateway_port}")
    print(f"Arduino port: {config.arduino_port}")
    print(f"Baud rate: {config.baud_rate}")

    print("-" * 65)
    print("WIRELESS CONFIGURATION")
    print("-" * 65)

    print(f"Bridge MAC: {BRIDGE_MAC}")
    print(f"Gateway MAC: {GATEWAY_MAC}")
    print(f"ESP-NOW channel: {ESP_NOW_CHANNEL}")

    print(
        f"Packet size: "
        f"{ESP_NOW_PACKET_BYTES} bytes"
    )

    print(
        "Encryption enabled: "
        f"{ESP_NOW_ENCRYPTION_ENABLED}"
    )

    print("-" * 65)
    print("TIMING CONFIGURATION")
    print("-" * 65)

    print(
        f"Command frequency: "
        f"{COMMAND_FREQUENCY_HZ:.1f} Hz"
    )

    print(
        f"Status frequency: "
        f"{STATUS_FREQUENCY_HZ:.1f} Hz"
    )

    print(f"ACK timeout: {ACK_TIMEOUT_MS} ms")

    print(
        f"Host watchdog: "
        f"{HOST_WATCHDOG_MS} ms"
    )

    print(
        f"Gateway watchdog: "
        f"{GATEWAY_WATCHDOG_MS} ms"
    )

    print(
        f"Keepalive interval: "
        f"{config.keepalive_interval_ms} ms"
    )

    print(
        f"Status freshness timeout: "
        f"{config.status_freshness_timeout_ms} ms"
    )

    print("-" * 65)
    print("SAFETY CONFIGURATION")
    print("-" * 65)

    print(
        f"Default operating mode: "
        f"{DEFAULT_OPERATING_MODE.name}"
    )

    print(f"Axis range: {AXIS_MIN} to {AXIS_MAX}")
    print(f"Neutral command: {NEUTRAL_DRIVE_COMMAND}")

    print(f"Bench only: {config.bench_only}")

    print(
        "Physical vehicle control enabled: "
        f"{config.physical_vehicle_control_enabled}"
    )

    print(
        "Automatic rearming enabled: "
        f"{config.auto_rearm_enabled}"
    )

    print("=" * 65)
    print("CONFIGURATION VALIDATED")
    print("No hardware connection opened.")
    print("=" * 65)


# ============================================================
# STANDALONE CONFIGURATION VERIFICATION
# ============================================================

if __name__ == "__main__":

    print_hardware_configuration()
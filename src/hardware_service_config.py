"""
KartVision AI
Phase 5.2.5.6.24 - Hardware Service Configuration
Version 0.5.4

Independent hardware process configuration.

STOP-only bench operation remains mandatory.
"""

from dataclasses import dataclass
import math


SERVICE_VERSION = "0.5.4"

START_METHOD = "spawn"

# Main application heartbeat.

HEARTBEAT_INTERVAL_SECONDS = 0.100

PARENT_HEARTBEAT_TIMEOUT_SECONDS = 0.500

# Hardware status publication.

STATUS_INTERVAL_SECONDS = 0.100

STATUS_TIMEOUT_SECONDS = 0.350

# Service lifecycle.

SERVICE_STARTUP_TIMEOUT_SECONDS = 20.0

SERVICE_SHUTDOWN_TIMEOUT_SECONDS = 5.0

SERVICE_POLL_INTERVAL_SECONDS = 0.010

# Interprocess communication limits.

COMMAND_QUEUE_SIZE = 32

STATUS_QUEUE_SIZE = 8

# Mandatory safety restrictions.

BENCH_ONLY = True

HARDWARE_ARMING_ENABLED = False

PHYSICAL_VEHICLE_CONTROL_ENABLED = False

AUTO_REARM_ENABLED = False


@dataclass(frozen=True, slots=True)
class HardwareServiceConfig:

    start_method: str = START_METHOD

    heartbeat_interval: float = (
        HEARTBEAT_INTERVAL_SECONDS
    )

    parent_heartbeat_timeout: float = (
        PARENT_HEARTBEAT_TIMEOUT_SECONDS
    )

    status_interval: float = (
        STATUS_INTERVAL_SECONDS
    )

    status_timeout: float = (
        STATUS_TIMEOUT_SECONDS
    )

    startup_timeout: float = (
        SERVICE_STARTUP_TIMEOUT_SECONDS
    )

    shutdown_timeout: float = (
        SERVICE_SHUTDOWN_TIMEOUT_SECONDS
    )

    poll_interval: float = (
        SERVICE_POLL_INTERVAL_SECONDS
    )

    command_queue_size: int = COMMAND_QUEUE_SIZE

    status_queue_size: int = STATUS_QUEUE_SIZE

    bench_only: bool = BENCH_ONLY

    hardware_arming_enabled: bool = (
        HARDWARE_ARMING_ENABLED
    )

    physical_vehicle_control_enabled: bool = (
        PHYSICAL_VEHICLE_CONTROL_ENABLED
    )

    auto_rearm_enabled: bool = AUTO_REARM_ENABLED

    def __post_init__(self):

        if self.start_method != "spawn":

            raise ValueError(
                "Hardware service requires spawn mode"
            )

        timing_values = {
            "heartbeat_interval": self.heartbeat_interval,
            "parent_heartbeat_timeout": (
                self.parent_heartbeat_timeout
            ),
            "status_interval": self.status_interval,
            "status_timeout": self.status_timeout,
            "startup_timeout": self.startup_timeout,
            "shutdown_timeout": self.shutdown_timeout,
            "poll_interval": self.poll_interval,
        }

        for name, value in timing_values.items():

            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or value <= 0
            ):

                raise ValueError(
                    f"{name} must be a finite "
                    "positive number"
                )

        if (
            self.heartbeat_interval
            >= self.parent_heartbeat_timeout
        ):

            raise ValueError(
                "Heartbeat interval must be shorter "
                "than the parent heartbeat timeout"
            )

        if (
            self.status_interval
            >= self.status_timeout
        ):

            raise ValueError(
                "Status interval must be shorter "
                "than the status timeout"
            )

        if (
            self.poll_interval
            >= self.heartbeat_interval
        ):

            raise ValueError(
                "Service polling must be faster "
                "than heartbeat publication"
            )

        if (
            self.status_timeout
            > STATUS_TIMEOUT_SECONDS
        ):

            raise ValueError(
                "Status timeout exceeds the "
                "current safety limit"
            )

        if (
            self.parent_heartbeat_timeout
            > PARENT_HEARTBEAT_TIMEOUT_SECONDS
        ):

            raise ValueError(
                "Parent heartbeat timeout exceeds "
                "the bench configuration limit"
            )

        for name, value in (
            ("command_queue_size", self.command_queue_size),
            ("status_queue_size", self.status_queue_size),
        ):

            if type(value) is not int or value <= 0:

                raise ValueError(
                    f"{name} must be a positive integer"
                )

        if self.bench_only is not True:

            raise ValueError(
                "Bench-only operation is mandatory"
            )

        if self.hardware_arming_enabled is not False:

            raise ValueError(
                "Hardware arming is prohibited"
            )

        if (
            self.physical_vehicle_control_enabled
            is not False
        ):

            raise ValueError(
                "Physical vehicle control is prohibited"
            )

        if self.auto_rearm_enabled is not False:

            raise ValueError(
                "Automatic rearming is prohibited"
            )


DEFAULT_SERVICE_CONFIG = HardwareServiceConfig()


def demonstrate_configuration():

    config = DEFAULT_SERVICE_CONFIG

    print("=" * 65)
    print("KARTVISION AI - HARDWARE SERVICE CONFIGURATION")
    print("=" * 65)

    print(f"Version: {SERVICE_VERSION}")
    print(f"Process start method: {config.start_method}")

    print("-" * 65)
    print("INTERPROCESS COMMUNICATION")
    print("-" * 65)

    print(
        f"Heartbeat interval: "
        f"{config.heartbeat_interval * 1000:.0f} ms"
    )

    print(
        f"Parent heartbeat timeout: "
        f"{config.parent_heartbeat_timeout * 1000:.0f} ms"
    )

    print(
        f"Status interval: "
        f"{config.status_interval * 1000:.0f} ms"
    )

    print(
        f"Status timeout: "
        f"{config.status_timeout * 1000:.0f} ms"
    )

    print(
        f"Service poll interval: "
        f"{config.poll_interval * 1000:.0f} ms"
    )

    print(
        f"Command queue size: "
        f"{config.command_queue_size}"
    )

    print(
        f"Status queue size: "
        f"{config.status_queue_size}"
    )

    print("-" * 65)
    print("SAFETY CONFIGURATION")
    print("-" * 65)

    print(f"Bench only: {config.bench_only}")

    print(
        "Hardware arming: "
        f"{config.hardware_arming_enabled}"
    )

    print(
        "Physical vehicle control: "
        f"{config.physical_vehicle_control_enabled}"
    )

    print(
        "Automatic rearming: "
        f"{config.auto_rearm_enabled}"
    )

    print("=" * 65)
    print("CONFIGURATION VALIDATED")
    print("No hardware connection opened.")
    print("=" * 65)


if __name__ == "__main__":

    demonstrate_configuration()
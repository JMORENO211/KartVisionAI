"""
KartVision AI
Phase 5.2.1 - Hardware Configuration Unit Tests

Hardware-independent tests.
No serial connections or wireless transmissions.
"""

import sys
import unittest

from dataclasses import FrozenInstanceError, replace
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"

if str(SRC) not in sys.path:

    sys.path.insert(0, str(SRC))


from hardware_config import (
    HardwareConfig,
    DEFAULT_HARDWARE_CONFIG,

    BRIDGE_PORT,
    GATEWAY_PORT,
    ARDUINO_PORT,

    BAUD_RATE,

    BRIDGE_MAC,
    GATEWAY_MAC,

    ESP_NOW_CHANNEL,
    ESP_NOW_PACKET_BYTES,
    COMMAND_MAGIC,
    ACK_MAGIC,

    COMMAND_INTERVAL_MS,
    STATUS_INTERVAL_MS,

    COMMAND_FREQUENCY_HZ,
    STATUS_FREQUENCY_HZ,

    HOST_WATCHDOG_MS,
    GATEWAY_WATCHDOG_MS,
    ACK_TIMEOUT_MS,

    AXIS_MIN,
    AXIS_MAX,
    AXIS_NEUTRAL,

    STOP_COMMAND,
    ARM_COMMAND,
    NEUTRAL_DRIVE_COMMAND,

    STATUS_FIELD_COUNT,
    MAX_OUTSTANDING_PACKETS,

    BENCH_ONLY,
    PHYSICAL_VEHICLE_CONTROL_ENABLED,
    AUTO_REARM_ENABLED,

    OperatingMode,
    DEFAULT_OPERATING_MODE,
)


# ============================================================
# DEFAULT CONFIGURATION
# ============================================================

class TestHardwareDefaults(unittest.TestCase):

    def test_default_bridge_port(self):

        self.assertEqual(BRIDGE_PORT, "COM7")

    def test_default_gateway_port(self):

        self.assertEqual(GATEWAY_PORT, "COM6")

    def test_default_arduino_port(self):

        self.assertEqual(ARDUINO_PORT, "COM5")

    def test_default_baud_rate(self):

        self.assertEqual(BAUD_RATE, 115200)

    def test_bridge_mac(self):

        self.assertEqual(
            BRIDGE_MAC,
            "F4:65:0B:C5:23:7C"
        )

    def test_gateway_mac(self):

        self.assertEqual(
            GATEWAY_MAC,
            "4C:C3:82:09:99:5C"
        )

    def test_wireless_channel(self):

        self.assertEqual(ESP_NOW_CHANNEL, 6)

    def test_packet_size(self):

        self.assertEqual(
            ESP_NOW_PACKET_BYTES,
            24
        )

    def test_command_magic(self):

        self.assertEqual(
            COMMAND_MAGIC,
            0x4B563330
        )

    def test_ack_magic(self):

        self.assertEqual(
            ACK_MAGIC,
            0x4B564143
        )

    def test_packet_magic_values_are_distinct(self):

        self.assertNotEqual(
            COMMAND_MAGIC,
            ACK_MAGIC
        )

    def test_status_field_count(self):

        self.assertEqual(
            STATUS_FIELD_COUNT,
            10
        )

    def test_maximum_outstanding_packets(self):

        self.assertEqual(
            MAX_OUTSTANDING_PACKETS,
            1
        )


# ============================================================
# TIMING CONFIGURATION
# ============================================================

class TestHardwareTiming(unittest.TestCase):

    def test_command_interval(self):

        self.assertEqual(
            COMMAND_INTERVAL_MS,
            20
        )

    def test_status_interval(self):

        self.assertEqual(
            STATUS_INTERVAL_MS,
            100
        )

    def test_command_frequency(self):

        self.assertEqual(
            COMMAND_FREQUENCY_HZ,
            50.0
        )

    def test_status_frequency(self):

        self.assertEqual(
            STATUS_FREQUENCY_HZ,
            10.0
        )

    def test_host_watchdog(self):

        self.assertEqual(
            HOST_WATCHDOG_MS,
            250
        )

    def test_gateway_watchdog(self):

        self.assertEqual(
            GATEWAY_WATCHDOG_MS,
            250
        )

    def test_ack_timeout(self):

        self.assertEqual(
            ACK_TIMEOUT_MS,
            60
        )

    def test_keepalive_conversion(self):

        config = HardwareConfig()

        self.assertAlmostEqual(
            config.keepalive_interval,
            0.05
        )

    def test_status_timeout_conversion(self):

        config = HardwareConfig()

        self.assertAlmostEqual(
            config.status_freshness_timeout,
            0.35
        )

    def test_host_watchdog_conversion(self):

        self.assertAlmostEqual(
            HardwareConfig().host_watchdog_timeout,
            0.25
        )

    def test_gateway_watchdog_conversion(self):

        self.assertAlmostEqual(
            HardwareConfig().gateway_watchdog_timeout,
            0.25
        )

    def test_ack_timeout_conversion(self):

        self.assertAlmostEqual(
            HardwareConfig().ack_timeout,
            0.06
        )


# ============================================================
# SAFETY CONFIGURATION
# ============================================================

class TestSafetyConfiguration(unittest.TestCase):

    def test_bench_only(self):

        self.assertTrue(BENCH_ONLY)

    def test_physical_vehicle_disabled(self):

        self.assertFalse(
            PHYSICAL_VEHICLE_CONTROL_ENABLED
        )

    def test_auto_rearm_disabled(self):

        self.assertFalse(
            AUTO_REARM_ENABLED
        )

    def test_default_mode_is_stop(self):

        self.assertEqual(
            DEFAULT_OPERATING_MODE,
            OperatingMode.STOP
        )

    def test_mode_numeric_values(self):

        self.assertEqual(OperatingMode.STOP, 0)
        self.assertEqual(OperatingMode.ARM, 1)
        self.assertEqual(OperatingMode.DRIVE, 2)

    def test_axis_range(self):

        self.assertEqual(AXIS_MIN, -127)
        self.assertEqual(AXIS_MAX, 127)
        self.assertEqual(AXIS_NEUTRAL, 0)

    def test_stop_command(self):

        self.assertEqual(
            STOP_COMMAND,
            "S"
        )

    def test_arm_command(self):

        self.assertEqual(
            ARM_COMMAND,
            "A"
        )

    def test_neutral_drive_command(self):

        self.assertEqual(
            NEUTRAL_DRIVE_COMMAND,
            "D,0,0"
        )


# ============================================================
# CONFIGURATION VALIDATION
# ============================================================

class TestConfigurationValidation(unittest.TestCase):

    def test_valid_default_configuration(self):

        config = HardwareConfig()

        self.assertEqual(
            config,
            DEFAULT_HARDWARE_CONFIG
        )

    def test_custom_bridge_port(self):

        config = HardwareConfig(
            bridge_port="COM10"
        )

        self.assertEqual(
            config.bridge_port,
            "COM10"
        )

    def test_empty_port_rejected(self):

        with self.assertRaises(ValueError):

            HardwareConfig(
                bridge_port=""
            )

    def test_duplicate_ports_rejected(self):

        with self.assertRaises(ValueError):

            HardwareConfig(
                bridge_port="COM6"
            )

    def test_case_insensitive_duplicate_ports(self):

        with self.assertRaises(ValueError):

            HardwareConfig(
                bridge_port="com6"
            )

    def test_port_whitespace_rejected(self):

        with self.assertRaises(ValueError):

            HardwareConfig(
                bridge_port=" COM7 "
            )

    def test_invalid_baud_rate_rejected(self):

        with self.assertRaises(ValueError):

            HardwareConfig(
                baud_rate=9600
            )

    def test_negative_read_timeout_rejected(self):

        with self.assertRaises(ValueError):

            HardwareConfig(
                read_timeout=-1
            )

    def test_zero_write_timeout_rejected(self):

        with self.assertRaises(ValueError):

            HardwareConfig(
                write_timeout=0
            )

    def test_nan_timeout_rejected(self):

        with self.assertRaises(ValueError):

            HardwareConfig(
                startup_timeout=float("nan")
            )

    def test_infinite_timeout_rejected(self):

        with self.assertRaises(ValueError):

            HardwareConfig(
                startup_timeout=float("inf")
            )

    def test_excessive_keepalive_rejected(self):

        with self.assertRaises(ValueError):

            HardwareConfig(
                keepalive_interval_ms=250
            )

    def test_zero_keepalive_rejected(self):

        with self.assertRaises(ValueError):

            HardwareConfig(
                keepalive_interval_ms=0
            )

    def test_short_status_timeout_rejected(self):

        with self.assertRaises(ValueError):

            HardwareConfig(
                status_freshness_timeout_ms=50
            )

    def test_long_status_timeout_rejected(self):

        with self.assertRaises(ValueError):

            HardwareConfig(
                status_freshness_timeout_ms=1000
            )

    def test_read_timeout_exceeds_keepalive(self):

        with self.assertRaises(ValueError):

            HardwareConfig(
                read_timeout=0.2
            )

    def test_write_timeout_exceeds_watchdog_margin(self):

        with self.assertRaises(ValueError):

            HardwareConfig(
                write_timeout=0.3
            )

    def test_reconnect_delay_validation(self):

        with self.assertRaises(ValueError):

            HardwareConfig(
                reconnect_initial_delay=10,
                reconnect_max_delay=5
            )

    def test_arm_confirmation_timeout_validation(self):

        with self.assertRaises(ValueError):

            HardwareConfig(
                arm_confirmation_timeout=0.1
            )

    def test_stop_confirmation_timeout_validation(self):

        with self.assertRaises(ValueError):

            HardwareConfig(
                stop_confirmation_timeout=0.1
            )

    def test_configuration_is_immutable(self):

        config = HardwareConfig()

        with self.assertRaises(FrozenInstanceError):

            config.bridge_port = "COM10"

    def test_configuration_replace(self):

        original = HardwareConfig()

        modified = replace(
            original,
            bridge_port="COM10"
        )

        self.assertEqual(
            original.bridge_port,
            "COM7"
        )

        self.assertEqual(
            modified.bridge_port,
            "COM10"
        )

    def test_runtime_bench_only_property(self):

        self.assertTrue(
            HardwareConfig().bench_only
        )

    def test_runtime_physical_control_disabled(self):

        self.assertFalse(
            HardwareConfig()
            .physical_vehicle_control_enabled
        )

    def test_runtime_auto_rearm_disabled(self):

        self.assertFalse(
            HardwareConfig().auto_rearm_enabled
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)
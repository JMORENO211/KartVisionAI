
import sys
import unittest
from pathlib import Path

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "src")
)

from safety import SafetyController
from commands import create_command


class TestSafetyController(unittest.TestCase):

    def setUp(self):
        self.safety = SafetyController()

    def arm_controller(self):
        self.safety.update(
            connected=True,
            neutral=True,
            reset_requested=True
        )

    def test_startup_disarmed(self):
        self.assertTrue(self.safety.emergency_stop)
        self.assertFalse(self.safety.armed)

    def test_startup_commands_zero(self):
        result = self.safety.filter_commands(
            100, 100, True
        )

        self.assertEqual(result, (0, 0))

    def test_neutral_arming(self):
        self.arm_controller()

        self.assertTrue(self.safety.armed)

    def test_non_neutral_arming_blocked(self):
        self.safety.update(
            connected=True,
            neutral=False,
            reset_requested=True
        )

        self.assertFalse(self.safety.armed)

    def test_disconnected_arming_blocked(self):
        self.safety.update(
            connected=False,
            neutral=True,
            reset_requested=True
        )

        self.assertFalse(self.safety.armed)

    def test_no_automatic_arming(self):
        self.safety.update(
            connected=True,
            neutral=True
        )

        self.assertFalse(self.safety.armed)

    def test_emergency_stop(self):
        self.arm_controller()

        self.safety.update(
            connected=True,
            neutral=False,
            stop_requested=True
        )

        self.assertFalse(self.safety.armed)

    def test_stop_button(self):
        self.arm_controller()

        self.safety.update(
            connected=True,
            neutral=False,
            button_pressed=True
        )

        self.assertFalse(self.safety.armed)

    def test_stop_priority_over_reset(self):
        self.arm_controller()

        self.safety.update(
            connected=True,
            neutral=True,
            reset_requested=True,
            stop_requested=True
        )

        self.assertFalse(self.safety.armed)

    def test_button_priority_over_reset(self):
        self.safety.update(
            connected=True,
            neutral=True,
            reset_requested=True,
            button_pressed=True
        )

        self.assertFalse(self.safety.armed)

    def test_disconnect_stops_controller(self):
        self.arm_controller()

        self.safety.update(
            connected=False,
            neutral=False
        )

        self.assertFalse(self.safety.armed)

    def test_reconnect_does_not_rearm(self):
        self.arm_controller()

        self.safety.update(
            connected=False,
            neutral=False
        )

        self.safety.update(
            connected=True,
            neutral=True
        )

        self.assertFalse(self.safety.armed)

    def test_stop_remains_latched(self):
        self.arm_controller()
        self.safety.stop()

        self.safety.update(
            connected=True,
            neutral=True
        )

        self.assertFalse(self.safety.armed)

    def test_neutral_rearming(self):
        self.arm_controller()
        self.safety.stop()

        self.arm_controller()

        self.assertTrue(self.safety.armed)

    def test_unsafe_rearming_blocked(self):
        self.arm_controller()
        self.safety.stop()

        self.safety.update(
            connected=True,
            neutral=False,
            reset_requested=True
        )

        self.assertFalse(self.safety.armed)

    def test_armed_commands_pass_through(self):
        self.arm_controller()

        result = self.safety.filter_commands(
            -50, 75, True
        )

        self.assertEqual(result, (-50, 75))

    def test_stopped_commands_zero(self):
        self.arm_controller()
        self.safety.stop()

        result = self.safety.filter_commands(
            100, -100, True
        )

        self.assertEqual(result, (0, 0))

    def test_disconnected_commands_zero(self):
        self.arm_controller()

        result = self.safety.filter_commands(
            100, 100, False
        )

        self.assertEqual(result, (0, 0))
        self.assertFalse(self.safety.armed)

    def test_application_shutdown(self):
        self.arm_controller()

        self.safety.update(
            connected=True,
            neutral=True,
            running=False
        )

        self.assertFalse(self.safety.armed)

    def test_shutdown_priority_over_reset(self):
        self.safety.update(
            connected=True,
            neutral=True,
            reset_requested=True,
            running=False
        )

        self.assertFalse(self.safety.armed)

    def test_command_pipeline_armed(self):
        self.arm_controller()

        steering, throttle = (
            self.safety.filter_commands(
                -100, 100, True
            )
        )

        command = create_command(
            steering,
            throttle,
            self.safety.emergency_stop,
            True
        )

        self.assertEqual(command["steering"], -127)
        self.assertEqual(command["throttle"], 127)

    def test_command_pipeline_stopped(self):
        self.arm_controller()
        self.safety.stop()

        steering, throttle = (
            self.safety.filter_commands(
                100, 100, True
            )
        )

        command = create_command(
            steering,
            throttle,
            self.safety.emergency_stop,
            True
        )

        self.assertEqual(command["steering"], 0)
        self.assertEqual(command["throttle"], 0)
        self.assertTrue(command["emergency_stop"])


if __name__ == "__main__":
    unittest.main(verbosity=2)

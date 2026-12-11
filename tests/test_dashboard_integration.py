
"""
KartVision AI

Phase 4E.9.4.2
Dashboard Integration and Edge-Case Verification

Tests:
    - Simulated safety transitions
    - Controller disconnection and reconnection
    - Input source switching
    - Command visualization
    - Telemetry recording transitions
    - Session statistics
    - Live chart history limits
    - Session reset
    - Repeated rendering
    - Read-only dashboard behavior

No physical hardware is required.
"""

import copy
import math
import os
import sys
import unittest

from pathlib import Path
from time import monotonic


# =========================================================
# Project configuration
# =========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


# Configure Pygame for headless testing.

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"


import pygame

from dashboard import Dashboard
from dashboard_state import DashboardState
from live_charts import LiveCharts
from session_stats import SessionStats

from dashboard_config import (
    SCREEN_WIDTH,
    SCREEN_HEIGHT,
    TELEMETRY_HZ,
    CHART_MAX_SAMPLES,
    CHART_HISTORY_SECONDS,
)


# =========================================================
# Integration test class
# =========================================================

class TestDashboardIntegration(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        """Initialize headless Pygame."""

        pygame.init()
        pygame.font.init()

        cls.screen = pygame.display.set_mode(
            (SCREEN_WIDTH, SCREEN_HEIGHT)
        )

    @classmethod
    def tearDownClass(cls):
        """Release Pygame resources."""

        pygame.quit()

    def setUp(self):
        """Create an isolated dashboard session."""

        if not pygame.display.get_init():
            pygame.display.init()

        if not pygame.font.get_init():
            pygame.font.init()

        self.screen = pygame.display.set_mode(
            (SCREEN_WIDTH, SCREEN_HEIGHT)
        )

        self.dashboard = Dashboard(self.screen)
        self.state = DashboardState()
        self.charts = LiveCharts()
        self.stats = SessionStats()

        self.timestamp = monotonic()

        self.state.update_connection(
            "xbox",
            True,
        )

        self.state.update_safety(
            False,
            False,
            True,
        )

        self.state.update_telemetry(
            False,
            0,
            0.0,
        )

    # -----------------------------------------------------
    # Integration helpers
    # -----------------------------------------------------

    def render(self, fps=60.0):
        """Render a complete dashboard frame."""

        self.dashboard.draw(
            self.state,
            self.charts,
            self.stats,
            fps=fps,
        )

    def set_safety(
        self,
        connected=True,
        armed=False,
        emergency_stop=False,
    ):
        """Apply simulated safety and connection state."""

        self.state.update_connection(
            self.state.input_source,
            connected,
        )

        self.state.update_safety(
            armed,
            emergency_stop,
            connected,
        )

        self.stats.update_status(
            connected,
            armed,
            emergency_stop,
        )

    def add_sample(
        self,
        steering=0.0,
        throttle=0.0,
        connected=True,
        armed=True,
        emergency_stop=False,
    ):
        """
        Feed one simulated telemetry sample into the
        dashboard, charts, and session statistics.

        This helper simulates safe command output.
        It does not replace or test SafetyController.
        """

        self.timestamp += 1.0

        self.set_safety(
            connected=connected,
            armed=armed,
            emergency_stop=emergency_stop,
        )

        # Simulated safety filtering.

        if not connected or not armed or emergency_stop:
            steering = 0.0
            throttle = 0.0

        # Simulated raw input values.

        raw_x = int(
            512 + steering * 5.11
        )

        raw_y = int(
            512 + throttle * 5.11
        )

        raw_x = max(0, min(1023, raw_x))
        raw_y = max(0, min(1023, raw_y))

        self.state.update_input(
            raw_x,
            raw_y,
            steering,
            throttle,
        )

        # Simulated signed command values.

        steering_command = int(
            round(steering * 127 / 100)
        )

        throttle_command = int(
            round(throttle * 127 / 100)
        )

        self.state.update_command(
            {
                "steering": steering_command,
                "throttle": throttle_command,
            }
        )

        self.charts.update(
            steering,
            throttle,
            timestamp=self.timestamp,
        )

        self.stats.update(
            steering,
            throttle,
            connected=connected,
            armed=armed,
            emergency_stop=emergency_stop,
            timestamp=self.timestamp,
        )

        self.state.update_telemetry(
            True,
            self.stats.total_samples,
            float(TELEMETRY_HZ),
        )

    # =====================================================
    # Safety transition tests
    # =====================================================

    def test_01_initial_disarmed_state(self):
        """Dashboard starts with a disarmed test state."""

        self.assertFalse(self.state.armed)

        self.render()

    def test_02_disarmed_to_armed(self):
        """Dashboard reflects an armed state."""

        self.set_safety(
            connected=True,
            armed=True,
        )

        self.assertTrue(self.state.armed)
        self.assertFalse(self.state.emergency_stop)

        self.render()

    def test_03_emergency_stop_transition(self):
        """Emergency stop is visible in dashboard state."""

        self.set_safety(
            connected=True,
            armed=True,
        )

        self.set_safety(
            connected=True,
            armed=False,
            emergency_stop=True,
        )

        self.assertFalse(self.state.armed)
        self.assertTrue(self.state.emergency_stop)

        self.render()

    def test_04_emergency_stop_zero_commands(self):
        """Dashboard receives simulated neutral commands."""

        self.add_sample(
            steering=80.0,
            throttle=100.0,
        )

        self.assertNotEqual(
            self.state.throttle_cmd,
            0,
        )

        self.add_sample(
            steering=80.0,
            throttle=100.0,
            armed=False,
            emergency_stop=True,
        )

        self.assertEqual(
            self.state.steering_cmd,
            0,
        )

        self.assertEqual(
            self.state.throttle_cmd,
            0,
        )

        self.assertTrue(
            self.state.emergency_stop
        )

        self.render()

    def test_05_disconnect_while_armed(self):
        """Disconnected state is reflected correctly."""

        self.set_safety(
            connected=True,
            armed=True,
        )

        self.set_safety(
            connected=False,
            armed=False,
            emergency_stop=True,
        )

        self.assertFalse(
            self.state.controller_connected
        )

        self.assertFalse(self.state.armed)

        self.render()

    def test_06_reconnect_remains_disarmed(self):
        """Simulated reconnect is displayed as disarmed."""

        self.set_safety(
            connected=False,
            armed=False,
            emergency_stop=True,
        )

        self.set_safety(
            connected=True,
            armed=False,
            emergency_stop=True,
        )

        self.assertTrue(
            self.state.controller_connected
        )

        self.assertFalse(self.state.armed)

        self.assertTrue(
            self.state.emergency_stop
        )

        self.render()

    def test_07_stop_reset_to_disarmed(self):
        """Cleared stop condition can be shown as disarmed."""

        self.set_safety(
            connected=True,
            armed=False,
            emergency_stop=True,
        )

        self.set_safety(
            connected=True,
            armed=False,
            emergency_stop=False,
        )

        self.assertFalse(self.state.armed)

        self.assertFalse(
            self.state.emergency_stop
        )

        self.render()

    # =====================================================
    # Controller input integration tests
    # =====================================================

    def test_08_switch_xbox_to_arduino(self):
        """Dashboard reflects the Arduino input source."""

        self.state.update_connection(
            "arduino",
            True,
        )

        self.assertEqual(
            self.state.input_source,
            "arduino",
        )

        self.render()

    def test_09_switch_arduino_to_xbox(self):
        """Dashboard reflects the Xbox input source."""

        self.state.update_connection(
            "arduino",
            True,
        )

        self.state.update_connection(
            "xbox",
            True,
        )

        self.assertEqual(
            self.state.input_source,
            "xbox",
        )

        self.render()

    def test_10_neutral_input(self):
        """Neutral input produces zero displayed commands."""

        self.add_sample(
            steering=0.0,
            throttle=0.0,
        )

        self.assertEqual(
            self.state.steering_cmd,
            0,
        )

        self.assertEqual(
            self.state.throttle_cmd,
            0,
        )

        self.render()

    def test_11_maximum_positive_input(self):
        """Maximum positive values render correctly."""

        self.add_sample(
            steering=100.0,
            throttle=100.0,
        )

        self.assertEqual(
            self.state.steering_cmd,
            127,
        )

        self.assertEqual(
            self.state.throttle_cmd,
            127,
        )

        self.render()

    def test_12_maximum_negative_input(self):
        """Maximum negative values render correctly."""

        self.add_sample(
            steering=-100.0,
            throttle=-100.0,
        )

        self.assertEqual(
            self.state.steering_cmd,
            -127,
        )

        self.assertEqual(
            self.state.throttle_cmd,
            -127,
        )

        self.render()

    # =====================================================
    # Telemetry integration tests
    # =====================================================

    def test_13_recording_start(self):
        """Dashboard displays recording metadata."""

        filename = "driving_integration_test.csv"

        filepath = str(
            PROJECT_ROOT / "logs" / filename
        )

        self.state.set_telemetry_file(
            filename=filename,
            filepath=filepath,
        )

        self.state.update_telemetry(
            True,
            0,
            float(TELEMETRY_HZ),
        )

        self.assertTrue(
            self.state.recording
        )

        self.assertEqual(
            self.state.telemetry_filename,
            filename,
        )

        self.render()

    def test_14_recording_sample_count(self):
        """Dashboard sample count matches session statistics."""

        for _ in range(25):

            self.add_sample(
                steering=25.0,
                throttle=40.0,
            )

        self.assertEqual(
            self.stats.total_samples,
            25,
        )

        self.assertEqual(
            self.state.sample_count,
            25,
        )

        self.assertEqual(
            self.state.telemetry_hz,
            float(TELEMETRY_HZ),
        )

        self.render()

    def test_15_recording_stop(self):
        """Dashboard displays a stopped recording state."""

        for _ in range(10):
            self.add_sample()

        self.state.update_telemetry(
            False,
            10,
            0.0,
        )

        self.assertFalse(
            self.state.recording
        )

        self.assertEqual(
            self.state.sample_count,
            10,
        )

        self.render()

    def test_16_recording_metadata_preserved(self):
        """Stopping recording preserves the file reference."""

        filename = "driving_finished.csv"

        filepath = str(
            PROJECT_ROOT / "logs" / filename
        )

        self.state.set_telemetry_file(
            filename=filename,
            filepath=filepath,
        )

        self.state.update_telemetry(
            True,
            25,
            10.0,
        )

        self.state.update_telemetry(
            False,
            25,
            0.0,
        )

        self.render()

        self.assertEqual(
            self.state.telemetry_filename,
            filename,
        )

        self.assertEqual(
            self.state.telemetry_filepath,
            filepath,
        )

    # =====================================================
    # Session statistics integration tests
    # =====================================================

    def test_17_statistics_sample_tracking(self):
        """Session statistics count every supplied sample."""

        for _ in range(20):

            self.add_sample(
                steering=50.0,
                throttle=30.0,
            )

        self.assertEqual(
            self.stats.total_samples,
            20,
        )

        self.assertEqual(
            self.stats.connected_samples,
            20,
        )

        self.assertEqual(
            self.stats.armed_samples,
            20,
        )

        self.render()

    def test_18_statistics_disarmed_samples(self):
        """Disarmed samples are distinguished from armed."""

        for _ in range(5):

            self.add_sample(
                armed=True,
            )

        for _ in range(5):

            self.add_sample(
                armed=False,
            )

        self.assertEqual(
            self.stats.total_samples,
            10,
        )

        self.assertEqual(
            self.stats.armed_samples,
            5,
        )

        self.render()

    def test_19_statistics_emergency_stop_events(self):
        """Emergency stop transitions increment event count."""

        self.stats.update_status(
            True,
            True,
            False,
        )

        before = self.stats.emergency_stops

        self.stats.update_status(
            True,
            False,
            True,
        )

        self.assertEqual(
            self.stats.emergency_stops,
            before + 1,
        )

        # Repeated stopped status should not create
        # additional emergency-stop events.

        self.stats.update_status(
            True,
            False,
            True,
        )

        self.assertEqual(
            self.stats.emergency_stops,
            before + 1,
        )

        self.render()

    def test_20_statistics_disconnect_events(self):
        """Disconnection increments the event counter once."""

        self.stats.update_status(
            True,
            True,
            False,
        )

        before = self.stats.disconnects

        self.stats.update_status(
            False,
            False,
            True,
        )

        self.assertEqual(
            self.stats.disconnects,
            before + 1,
        )

        self.stats.update_status(
            False,
            False,
            True,
        )

        self.assertEqual(
            self.stats.disconnects,
            before + 1,
        )

        self.render()

    # =====================================================
    # Live chart edge-case tests
    # =====================================================

    def test_21_chart_empty_history(self):
        """Empty chart history renders successfully."""

        self.assertEqual(
            self.charts.sample_count,
            0,
        )

        self.render()

    def test_22_chart_single_sample(self):
        """A chart can render one telemetry sample."""

        self.charts.update(
            25.0,
            50.0,
            timestamp=self.timestamp,
        )

        self.assertEqual(
            self.charts.sample_count,
            1,
        )

        self.render()

    def test_23_chart_history_capacity(self):
        """Chart storage does not exceed configured capacity."""

        timestamp = self.timestamp

        interval = (
            1.0 / TELEMETRY_HZ
        ) + 0.001

        for _ in range(CHART_MAX_SAMPLES + 100):

            timestamp += interval

            self.charts.update(
                50.0,
                50.0,
                timestamp=timestamp,
            )

        self.assertGreater(
            self.charts.sample_count,
            0,
        )

        self.assertLessEqual(
            self.charts.sample_count,
            CHART_MAX_SAMPLES,
        )

        self.render()

    def test_24_chart_expired_history(self):
        """Samples outside the history window are pruned."""

        self.charts.update(
            50.0,
            50.0,
            timestamp=self.timestamp,
        )

        self.charts.prune(
            self.timestamp
            + CHART_HISTORY_SECONDS
            + 1.0
        )

        self.assertEqual(
            self.charts.sample_count,
            0,
        )

        self.render()

    def test_25_chart_clear(self):
        """Clearing charts removes stored telemetry samples."""

        for _ in range(10):
            self.add_sample()

        self.assertGreater(
            self.charts.sample_count,
            0,
        )

        self.charts.clear()

        self.assertEqual(
            self.charts.sample_count,
            0,
        )

        self.render()

    def test_26_chart_out_of_range_input(self):
        """Chart accepts and safely renders clamped values."""

        self.charts.update(
            500.0,
            -500.0,
            timestamp=self.timestamp,
        )

        self.assertEqual(
            self.charts.sample_count,
            1,
        )

        self.render()

    # =====================================================
    # Session reset integration tests
    # =====================================================

    def test_27_complete_session_reset(self):
        """Reset clears charts, statistics, and sample count."""

        for _ in range(20):
            self.add_sample()

        self.state.update_telemetry(
            False,
            20,
            0.0,
        )

        self.charts.clear()
        self.stats.reset()
        self.state.reset_session()

        self.assertEqual(
            self.charts.sample_count,
            0,
        )

        self.assertEqual(
            self.stats.total_samples,
            0,
        )

        self.assertEqual(
            self.state.sample_count,
            0,
        )

        self.render()

    def test_28_restart_after_session_reset(self):
        """A new session starts collecting samples again."""

        for _ in range(10):
            self.add_sample()

        self.state.update_telemetry(
            False,
            10,
            0.0,
        )

        self.charts.clear()
        self.stats.reset()
        self.state.reset_session()

        for _ in range(5):
            self.add_sample()

        self.assertEqual(
            self.stats.total_samples,
            5,
        )

        self.assertEqual(
            self.state.sample_count,
            5,
        )

        self.render()

    # =====================================================
    # Extended rendering tests
    # =====================================================

    def test_29_repeated_rendering(self):
        """Dashboard handles 100 consecutive render cycles."""

        for index in range(100):

            steering = (
                math.sin(index / 10.0) * 100.0
            )

            throttle = (
                math.cos(index / 15.0) * 100.0
            )

            self.add_sample(
                steering=steering,
                throttle=throttle,
            )

            self.render()

        self.assertEqual(
            self.stats.total_samples,
            100,
        )

        self.assertEqual(
            self.state.sample_count,
            100,
        )

    def test_30_render_preserves_dashboard_state(self):
        """Rendering does not modify dashboard state."""

        self.add_sample(
            steering=50.0,
            throttle=75.0,
        )

        before = copy.deepcopy(
            vars(self.state)
        )

        for _ in range(10):
            self.render()

        self.assertEqual(
            before,
            vars(self.state),
        )

    def test_31_state_transition_sequence(self):
        """Dashboard renders an entire simulated fault cycle."""

        transitions = [

            # connected, armed, emergency_stop

            (True, False, False),
            (True, True, False),
            (True, False, True),
            (False, False, True),
            (True, False, True),
            (True, False, False),
            (True, True, False),
            (True, False, True),

        ]

        for connected, armed, stopped in transitions:

            with self.subTest(
                connected=connected,
                armed=armed,
                emergency_stop=stopped,
            ):

                self.add_sample(
                    steering=40.0,
                    throttle=60.0,
                    connected=connected,
                    armed=armed,
                    emergency_stop=stopped,
                )

                self.render()

                self.assertEqual(
                    self.state.armed,
                    armed,
                )

                self.assertEqual(
                    self.state.emergency_stop,
                    stopped,
                )

                self.assertEqual(
                    self.state.controller_connected,
                    connected,
                )

                if not connected or not armed or stopped:

                    self.assertEqual(
                        self.state.steering_cmd,
                        0,
                    )

                    self.assertEqual(
                        self.state.throttle_cmd,
                        0,
                    )

        self.assertFalse(
            self.state.armed
        )

        self.assertTrue(
            self.state.emergency_stop
        )

    def test_32_render_preserves_screen_dimensions(self):
        """Integrated operation retains dashboard resolution."""

        for _ in range(10):

            self.add_sample(
                steering=75.0,
                throttle=50.0,
            )

            self.render()

        self.assertEqual(
            self.screen.get_size(),
            (1600, 900),
        )


# =========================================================
# Test runner
# =========================================================

if __name__ == "__main__":
    unittest.main(verbosity=2)

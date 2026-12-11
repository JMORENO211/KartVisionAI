"""
KartVision AI
Phase 4E.9.5.1 - Live Chart Regression Tests
"""

import math
import os
import sys
import unittest

from pathlib import Path
from time import monotonic


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"

import pygame

from live_charts import LiveCharts

from dashboard_config import (
    CHART_MAX_SAMPLES,
    CHART_HISTORY_SECONDS,
    TELEMETRY_HZ,
)


class TestLiveCharts(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        pygame.font.init()

    @classmethod
    def tearDownClass(cls):
        pygame.font.quit()

    def setUp(self):

        if not pygame.font.get_init():
            pygame.font.init()

        self.charts = LiveCharts()
        self.base_time = monotonic()
        self.interval = 1.0 / TELEMETRY_HZ

    def test_exact_rate_sampling(self):
        """Accept all samples delivered at exactly 10 Hz."""

        for index in range(300):

            accepted = self.charts.update(
                50.0,
                -50.0,
                timestamp=(
                    self.base_time
                    + index * self.interval
                ),
            )

            self.assertTrue(accepted)

        self.assertEqual(
            self.charts.sample_count,
            300,
        )

    def test_scheduler_jitter_sampling(self):
        """Accept alternating 90 ms and 110 ms intervals."""

        for index in range(300):

            jitter = (
                0.010 if index % 2 else 0.0
            )

            timestamp = (
                self.base_time
                + index * self.interval
                + jitter
            )

            accepted = self.charts.update(
                25.0,
                75.0,
                timestamp=timestamp,
            )

            self.assertTrue(accepted)

        self.assertEqual(
            self.charts.sample_count,
            300,
        )

    def test_duplicate_timestamp_rejected(self):
        """Duplicate timestamps must not create samples."""

        self.assertTrue(
            self.charts.update(
                10.0,
                20.0,
                timestamp=self.base_time,
            )
        )

        self.assertFalse(
            self.charts.update(
                30.0,
                40.0,
                timestamp=self.base_time,
            )
        )

        self.assertEqual(
            self.charts.sample_count,
            1,
        )

    def test_out_of_order_timestamp_rejected(self):
        """Reject timestamps older than the last sample."""

        self.charts.update(
            10.0,
            20.0,
            timestamp=self.base_time,
        )

        with self.assertRaises(ValueError):

            self.charts.update(
                20.0,
                30.0,
                timestamp=self.base_time - 1.0,
            )

        self.assertEqual(
            self.charts.sample_count,
            1,
        )

    def test_non_finite_timestamp_rejected(self):
        """Reject NaN and infinite timestamps."""

        for value in (
            math.nan,
            math.inf,
            -math.inf,
        ):

            with self.subTest(timestamp=value):

                with self.assertRaises(ValueError):

                    self.charts.update(
                        10.0,
                        20.0,
                        timestamp=value,
                    )

        self.assertEqual(
            self.charts.sample_count,
            0,
        )

    def test_non_finite_chart_values_rejected(self):
        """Reject invalid steering and throttle values."""

        with self.assertRaises(ValueError):

            self.charts.update(
                math.nan,
                50.0,
                timestamp=self.base_time,
            )

        with self.assertRaises(ValueError):

            self.charts.update(
                50.0,
                math.inf,
                timestamp=self.base_time,
            )

        self.assertEqual(
            self.charts.sample_count,
            0,
        )

    def test_chart_value_clamping(self):
        """Clamp chart values to the valid percentage range."""

        self.charts.update(
            500.0,
            -500.0,
            timestamp=self.base_time,
        )

        self.assertEqual(
            self.charts.steering_history[-1],
            100.0,
        )

        self.assertEqual(
            self.charts.throttle_history[-1],
            -100.0,
        )

    def test_bounded_chart_capacity(self):
        """Never exceed the maximum chart sample capacity."""

        for index in range(1000):

            self.charts.update(
                50.0,
                50.0,
                timestamp=(
                    self.base_time
                    + index * 0.01
                ),
            )

            self.assertLessEqual(
                self.charts.sample_count,
                CHART_MAX_SAMPLES,
            )

        self.assertEqual(
            self.charts.sample_count,
            CHART_MAX_SAMPLES,
        )

    def test_history_expiration(self):
        """Remove samples outside the 30-second history."""

        self.charts.update(
            10.0,
            20.0,
            timestamp=self.base_time,
        )

        self.charts.prune(
            self.base_time
            + CHART_HISTORY_SECONDS
            + 1.0
        )

        self.assertEqual(
            self.charts.sample_count,
            0,
        )

    def test_clear_resets_timestamp(self):
        """Clearing a chart allows a new session to begin."""

        self.charts.update(
            10.0,
            20.0,
            timestamp=self.base_time,
        )

        self.charts.clear()

        self.assertEqual(
            self.charts.sample_count,
            0,
        )

        self.assertIsNone(
            self.charts.last_sample_time
        )

        accepted = self.charts.update(
            50.0,
            50.0,
            timestamp=self.base_time - 10.0,
        )

        self.assertTrue(accepted)

        self.assertEqual(
            self.charts.sample_count,
            1,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)

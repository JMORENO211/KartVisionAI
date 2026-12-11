
"""
KartVision AI
Phase 4E.9.4.1 - Dashboard Unit Tests

Tests dashboard initialization, text fitting, rendering,
telemetry file integration, and visualization-only behavior.

Hardware is not required.
"""

import ast
import copy
import os
import sys
import unittest

from collections import Counter
from pathlib import Path
from unittest.mock import patch


# ---------------------------------------------------------
# Project configuration
# ---------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


# Configure Pygame for headless automated testing.
# These variables must be configured before importing pygame.

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"


import pygame

from dashboard import Dashboard
from dashboard_config import SCREEN_WIDTH, SCREEN_HEIGHT
from dashboard_state import DashboardState
from live_charts import LiveCharts
from session_stats import SessionStats


# ---------------------------------------------------------
# Dashboard unit tests
# ---------------------------------------------------------

class TestDashboard(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        """Initialize Pygame once for the test suite."""

        pygame.init()
        pygame.font.init()

        cls.screen = pygame.display.set_mode(
            (SCREEN_WIDTH, SCREEN_HEIGHT)
        )

    @classmethod
    def tearDownClass(cls):
        """Release Pygame display and font resources."""

        pygame.quit()

    def setUp(self):
        """Create fresh dashboard objects for every test."""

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

        self.font = pygame.font.Font(None, 28)

    def render_dashboard(self, fps=60.0):
        """Render one complete dashboard frame."""

        self.dashboard.draw(
            self.state,
            self.charts,
            self.stats,
            fps=fps,
        )

    # -----------------------------------------------------
    # Initialization tests
    # -----------------------------------------------------

    def test_dashboard_initialization(self):
        """Dashboard can be initialized successfully."""

        self.assertIsInstance(
            self.dashboard,
            Dashboard,
        )

    def test_dashboard_screen_reference(self):
        """Dashboard retains the provided screen."""

        self.assertIs(
            self.dashboard.screen,
            self.screen,
        )

    def test_dashboard_resolution(self):
        """Dashboard uses the configured 1600 x 900 size."""

        self.assertEqual(
            self.screen.get_size(),
            (1600, 900),
        )

    def test_dashboard_dependencies(self):
        """Dashboard dependencies initialize successfully."""

        self.assertIsInstance(
            self.state,
            DashboardState,
        )

        self.assertIsInstance(
            self.charts,
            LiveCharts,
        )

        self.assertIsInstance(
            self.stats,
            SessionStats,
        )

    # -----------------------------------------------------
    # Text fitting tests
    # -----------------------------------------------------

    def test_fit_text_short_value(self):
        """Short text remains unchanged."""

        original = "CONNECTED"

        result = self.dashboard.fit_text(
            original,
            300,
            font=self.font,
        )

        self.assertEqual(result, original)

    def test_fit_text_long_value(self):
        """Long text is shortened to the available width."""

        original = (
            "KartVision AI Dashboard Telemetry "
            "Recording Filename Verification"
        )

        result = self.dashboard.fit_text(
            original,
            150,
            font=self.font,
        )

        self.assertIsInstance(result, str)
        self.assertNotEqual(result, original)

        rendered_width = self.font.size(result)[0]

        self.assertLessEqual(rendered_width, 150)

    def test_fit_text_empty_value(self):
        """Empty text is handled without an exception."""

        result = self.dashboard.fit_text(
            "",
            200,
            font=self.font,
        )

        self.assertEqual(result, "")

    def test_fit_text_numeric_value(self):
        """Numeric values can be converted to text."""

        result = self.dashboard.fit_text(
            1436,
            200,
            font=self.font,
        )

        self.assertEqual(result, "1436")

    def test_fit_text_exact_width(self):
        """Text fitting exactly within its limit is retained."""

        original = "DISARMED"
        width = self.font.size(original)[0]

        result = self.dashboard.fit_text(
            original,
            width,
            font=self.font,
        )

        self.assertEqual(result, original)

    def test_fit_text_long_telemetry_filename(self):
        """Long telemetry filenames fit the available space."""

        original = (
            "driving_20261211_004531_132562.csv"
        )

        result = self.dashboard.fit_text(
            original,
            160,
            font=self.font,
        )

        self.assertIsInstance(result, str)

        self.assertLessEqual(
            self.font.size(result)[0],
            160,
        )

    # -----------------------------------------------------
    # Dashboard rendering tests
    # -----------------------------------------------------

    def test_draw_default_dashboard(self):
        """Default dashboard state renders successfully."""

        self.render_dashboard()

    def test_draw_zero_fps(self):
        """Dashboard handles zero FPS."""

        self.render_dashboard(fps=0.0)

    def test_draw_fractional_fps(self):
        """Dashboard handles fractional FPS values."""

        self.render_dashboard(fps=59.94)

    def test_draw_repeated_frames(self):
        """Dashboard can render multiple consecutive frames."""

        for _ in range(10):
            self.render_dashboard()

    def test_draw_modifies_screen(self):
        """Rendering modifies pixels on the target surface."""

        self.screen.fill((255, 0, 255))

        before = pygame.image.tobytes(
            self.screen,
            "RGB",
        )

        self.render_dashboard()

        after = pygame.image.tobytes(
            self.screen,
            "RGB",
        )

        self.assertNotEqual(before, after)

    def test_draw_preserves_resolution(self):
        """Rendering does not change display dimensions."""

        before = self.screen.get_size()

        self.render_dashboard()

        self.assertEqual(
            self.screen.get_size(),
            before,
        )

    # -----------------------------------------------------
    # Dashboard component integration tests
    # -----------------------------------------------------

    def test_draw_calls_header(self):
        """Main draw method invokes the header renderer."""

        with patch.object(
            self.dashboard,
            "draw_header",
            wraps=self.dashboard.draw_header,
        ) as mock_header:

            self.render_dashboard()

            mock_header.assert_called_once_with(
                self.state
            )

    def test_draw_calls_hardware(self):
        """Main draw method invokes the hardware renderer."""

        with patch.object(
            self.dashboard,
            "draw_hardware",
            wraps=self.dashboard.draw_hardware,
        ) as mock_hardware:

            self.render_dashboard()

            mock_hardware.assert_called_once_with(
                self.state
            )

    def test_draw_calls_controller(self):
        """Main draw method invokes the controller renderer."""

        with patch.object(
            self.dashboard,
            "draw_controller",
            wraps=self.dashboard.draw_controller,
        ) as mock_controller:

            self.render_dashboard()

            mock_controller.assert_called_once_with(
                self.state
            )

    def test_draw_calls_statistics(self):
        """Main draw method invokes the statistics renderer."""

        with patch.object(
            self.dashboard,
            "draw_statistics",
            wraps=self.dashboard.draw_statistics,
        ) as mock_statistics:

            self.render_dashboard()

            mock_statistics.assert_called_once_with(
                self.stats
            )

    def test_draw_calls_safety(self):
        """Main draw method invokes the safety renderer."""

        with patch.object(
            self.dashboard,
            "draw_safety",
            wraps=self.dashboard.draw_safety,
        ) as mock_safety:

            self.render_dashboard()

            mock_safety.assert_called_once_with(
                self.state
            )

    def test_draw_calls_telemetry_file(self):
        """Main rendering includes telemetry file information."""

        with patch.object(
            self.dashboard,
            "draw_telemetry_file",
            wraps=self.dashboard.draw_telemetry_file,
        ) as mock_telemetry:

            self.render_dashboard()

            mock_telemetry.assert_called_once()

    def test_draw_calls_footer(self):
        """Main draw method invokes the footer renderer."""

        with patch.object(
            self.dashboard,
            "draw_footer",
            wraps=self.dashboard.draw_footer,
        ) as mock_footer:

            self.render_dashboard(fps=60.0)

            mock_footer.assert_called_once_with(
                self.state,
                60.0,
            )

    def test_draw_calls_live_charts(self):
        """Main draw method invokes live chart rendering."""

        with patch.object(
            self.charts,
            "draw",
            wraps=self.charts.draw,
        ) as mock_charts:

            self.render_dashboard()

            mock_charts.assert_called_once()

            args = mock_charts.call_args.args

            self.assertIs(
                args[0],
                self.screen,
            )

    # -----------------------------------------------------
    # Telemetry file integration tests
    # -----------------------------------------------------

    def test_telemetry_filename_assignment(self):
        """Dashboard state stores the telemetry filename."""

        filename = (
            "driving_20261211_004531_132562.csv"
        )

        filepath = str(
            PROJECT_ROOT / "logs" / filename
        )

        self.state.set_telemetry_file(
            filename=filename,
            filepath=filepath,
        )

        self.assertEqual(
            self.state.telemetry_filename,
            filename,
        )

    def test_telemetry_filepath_assignment(self):
        """Dashboard state stores the telemetry filepath."""

        filename = "driving_test.csv"

        filepath = str(
            PROJECT_ROOT / "logs" / filename
        )

        self.state.set_telemetry_file(
            filename=filename,
            filepath=filepath,
        )

        self.assertEqual(
            self.state.telemetry_filepath,
            filepath,
        )

    def test_draw_with_telemetry_file(self):
        """Dashboard renders assigned telemetry information."""

        filename = (
            "driving_20261211_004531_132562.csv"
        )

        filepath = str(
            PROJECT_ROOT / "logs" / filename
        )

        self.state.set_telemetry_file(
            filename=filename,
            filepath=filepath,
        )

        self.render_dashboard()

        self.assertEqual(
            self.state.telemetry_filename,
            filename,
        )

    def test_draw_with_long_telemetry_filepath(self):
        """Dashboard handles unusually long telemetry paths."""

        filename = "driving_long_path_test.csv"

        filepath = str(
            PROJECT_ROOT
            / "logs"
            / ("long_directory_name_" * 8)
            / filename
        )

        self.state.set_telemetry_file(
            filename=filename,
            filepath=filepath,
        )

        self.render_dashboard()

        self.assertEqual(
            self.state.telemetry_filepath,
            filepath,
        )

    def test_draw_without_telemetry_file(self):
        """Dashboard renders before a telemetry file is assigned."""

        self.render_dashboard()

    # -----------------------------------------------------
    # Visualization-only behavior tests
    # -----------------------------------------------------

    def test_draw_does_not_modify_dashboard_state(self):
        """Dashboard rendering is read-only."""

        before = copy.deepcopy(vars(self.state))

        self.render_dashboard()

        after = vars(self.state)

        self.assertEqual(before, after)

    def test_draw_preserves_telemetry_information(self):
        """Repeated drawing does not modify telemetry metadata."""

        filename = "driving_test.csv"

        filepath = str(
            PROJECT_ROOT / "logs" / filename
        )

        self.state.set_telemetry_file(
            filename=filename,
            filepath=filepath,
        )

        for _ in range(5):
            self.render_dashboard()

        self.assertEqual(
            self.state.telemetry_filename,
            filename,
        )

        self.assertEqual(
            self.state.telemetry_filepath,
            filepath,
        )

    # -----------------------------------------------------
    # Dashboard source integrity tests
    # -----------------------------------------------------

    def test_no_duplicate_dashboard_methods(self):
        """Dashboard must not contain duplicate methods."""

        source_path = SRC_DIR / "dashboard.py"

        source = source_path.read_text(
            encoding="utf-8-sig"
        )

        tree = ast.parse(source)

        dashboard_class = next(
            (
                node
                for node in tree.body
                if isinstance(node, ast.ClassDef)
                and node.name == "Dashboard"
            ),
            None,
        )

        self.assertIsNotNone(
            dashboard_class,
            "Dashboard class was not found.",
        )

        methods = [
            node.name
            for node in dashboard_class.body
            if isinstance(
                node,
                (ast.FunctionDef, ast.AsyncFunctionDef),
            )
        ]

        duplicates = [
            name
            for name, count in Counter(methods).items()
            if count > 1
        ]

        self.assertEqual(
            duplicates,
            [],
            f"Duplicate dashboard methods: {duplicates}",
        )

    def test_required_dashboard_methods_exist(self):
        """Required public rendering methods are available."""

        required_methods = (
            "fit_text",
            "draw_header",
            "draw_hardware",
            "draw_controller",
            "draw_statistics",
            "draw_safety",
            "draw_telemetry_file",
            "draw_footer",
            "draw",
        )

        for method_name in required_methods:

            with self.subTest(method=method_name):

                self.assertTrue(
                    callable(
                        getattr(
                            self.dashboard,
                            method_name,
                            None,
                        )
                    ),
                    f"Missing method: {method_name}",
                )


# ---------------------------------------------------------
# Test runner
# ---------------------------------------------------------

if __name__ == "__main__":
    unittest.main(verbosity=2)

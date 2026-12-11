
"""
KartVision AI

Phase 4E.9.4.3
Extended Dashboard Stability and Endurance Testing

Features:
    - Deadline-based telemetry scheduler
    - Actual telemetry sampling frequency
    - Frame rate monitoring
    - Rendering latency measurement
    - Process memory monitoring
    - Python allocation monitoring
    - Simulated safety transitions
    - Live chart capacity verification
    - CSV performance metrics
    - JSON stability report

Simulation only.
No physical hardware communication.
"""

import argparse
import csv
import json
import math
import os
import statistics
import sys
import traceback
import tracemalloc

from collections import deque
from datetime import datetime
from pathlib import Path
from time import monotonic, perf_counter


# =========================================================
# Project configuration
# =========================================================

PROJECT_ROOT = Path(__file__).resolve().parent
SRC_DIR = PROJECT_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"
os.environ["SDL_AUDIODRIVER"] = "dummy"


# =========================================================
# Stability thresholds
# =========================================================

MIN_TELEMETRY_HZ = 9.5
MIN_SAMPLE_ATTAINMENT = 95.0
MIN_AVERAGE_FPS = 55.0
MAX_P95_RENDER_MS = 25.0

MAX_RSS_GROWTH_MB = 50.0
MAX_PYTHON_GROWTH_MB = 10.0

MEMORY_WARMUP_SECONDS = 30.0
METRICS_INTERVAL_SECONDS = 5.0

FAULT_INTERVAL_SECONDS = 10.0
MIB = 1024 * 1024


# =========================================================
# Utility functions
# =========================================================

def percentile(values, percent):
    """Calculate a percentile using the nearest-rank method."""

    if not values:
        return 0.0

    ordered = sorted(values)

    index = math.ceil(
        (percent / 100.0) * len(ordered)
    ) - 1

    index = max(
        0,
        min(index, len(ordered) - 1)
    )

    return ordered[index]


def safe_divide(numerator, denominator):
    """Avoid division-by-zero errors."""

    if denominator == 0:
        return 0.0

    return numerator / denominator


def bytes_to_mb(value):
    """Convert bytes to MiB."""

    return value / MIB


def clamp(value, minimum, maximum):
    """Limit a numeric value to a defined range."""

    return max(minimum, min(maximum, value))


def format_duration(seconds):
    """Convert seconds to HH:MM:SS."""

    seconds = int(seconds)

    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)

    return (
        f"{hours:02d}:"
        f"{minutes:02d}:"
        f"{seconds:02d}"
    )


# =========================================================
# Stability test runner
# =========================================================

class StabilityTest:

    def __init__(
        self,
        duration_seconds,
        headless=False,
    ):

        self.duration_seconds = duration_seconds
        self.headless = headless

        # -------------------------------------------------
        # Headless configuration must occur before importing
        # Pygame and the dashboard modules.
        # -------------------------------------------------

        if headless:
            os.environ["SDL_VIDEODRIVER"] = "dummy"

        import pygame
        import psutil

        from dashboard import Dashboard
        from dashboard_state import DashboardState
        from live_charts import LiveCharts
        from session_stats import SessionStats

        from dashboard_config import (
            SCREEN_WIDTH,
            SCREEN_HEIGHT,
            FPS,
            TELEMETRY_HZ,
            CHART_MAX_SAMPLES,
        )

        self.pygame = pygame
        self.psutil = psutil

        self.Dashboard = Dashboard
        self.DashboardState = DashboardState
        self.LiveCharts = LiveCharts
        self.SessionStats = SessionStats

        self.screen_width = SCREEN_WIDTH
        self.screen_height = SCREEN_HEIGHT

        self.fps_target = FPS
        self.telemetry_target = TELEMETRY_HZ
        self.chart_capacity = CHART_MAX_SAMPLES

        self.telemetry_interval = (
            1.0 / self.telemetry_target
        )

        self.process = psutil.Process(os.getpid())

        # -------------------------------------------------
        # Output paths
        # -------------------------------------------------

        session_id = datetime.now().strftime(
            "%Y%m%d_%H%M%S_%f"
        )

        self.output_directory = (
            PROJECT_ROOT
            / "logs"
            / "stability"
        )

        self.output_directory.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.csv_path = (
            self.output_directory
            / f"stability_metrics_{session_id}.csv"
        )

        self.json_path = (
            self.output_directory
            / f"stability_report_{session_id}.json"
        )

        # -------------------------------------------------
        # Runtime counters
        # -------------------------------------------------

        self.frame_count = 0
        self.telemetry_samples = 0
        self.missed_samples = 0

        self.unsafe_commands = 0
        self.fault_transitions = 0
        self.chart_overflows = 0

        self.max_chart_samples = 0
        self.exception_count = 0

        self.clean_shutdown = False
        self.completed_duration = False

        self.stop_reason = "NOT_STARTED"
        self.error_details = None

        self.elapsed = 0.0

        # A bounded rolling latency window prevents the
        # verifier itself from retaining unlimited samples.

        self.render_times = deque(
            maxlen=6000
        )

        self.render_time_sum = 0.0
        self.render_time_max = 0.0

        self.telemetry_lateness_sum = 0.0
        self.telemetry_lateness_max = 0.0

        self.rss_initial_mb = 0.0
        self.rss_final_mb = 0.0
        self.rss_peak_mb = 0.0

        self.python_initial_mb = 0.0
        self.python_final_mb = 0.0
        self.python_peak_mb = 0.0

        self.rss_warmup_mb = None
        self.python_warmup_mb = None

        self.previous_fault_state = None

        self.start_time = None
        self.csv_file = None
        self.csv_writer = None

        self.screen = None
        self.dashboard = None
        self.state = None
        self.charts = None
        self.stats = None

        # Independent scheduling information.

        self.last_metrics_elapsed = 0.0
        self.last_metrics_frames = 0
        self.last_metrics_samples = 0

    # =====================================================
    # Initialization
    # =====================================================

    def initialize(self):

        pygame = self.pygame

        pygame.init()
        pygame.font.init()

        self.screen = pygame.display.set_mode(
            (
                self.screen_width,
                self.screen_height,
            )
        )

        pygame.display.set_caption(
            "KartVision AI - Stability Test"
        )

        self.dashboard = self.Dashboard(
            self.screen
        )

        self.state = self.DashboardState()
        self.charts = self.LiveCharts()
        self.stats = self.SessionStats()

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

        self.csv_file = self.csv_path.open(
            "w",
            newline="",
            encoding="utf-8",
        )

        self.csv_writer = csv.DictWriter(
            self.csv_file,
            fieldnames=[
                "timestamp",
                "elapsed_seconds",
                "frame_count",
                "average_fps",
                "interval_fps",
                "telemetry_samples",
                "telemetry_hz",
                "interval_telemetry_hz",
                "expected_samples",
                "sample_attainment_percent",
                "missed_samples",
                "average_render_ms",
                "rolling_p95_render_ms",
                "max_render_ms",
                "max_telemetry_lateness_ms",
                "rss_mb",
                "rss_growth_mb",
                "python_memory_mb",
                "python_peak_mb",
                "chart_samples",
                "fault_transitions",
                "unsafe_commands",
                "connected",
                "armed",
                "emergency_stop",
                "input_source",
            ],
        )

        self.csv_writer.writeheader()
        self.csv_file.flush()

        tracemalloc.start(1)

        self.rss_initial_mb = self.get_rss_mb()
        self.rss_final_mb = self.rss_initial_mb

        current, peak = tracemalloc.get_traced_memory()

        self.python_initial_mb = bytes_to_mb(
            current
        )

        self.python_final_mb = (
            self.python_initial_mb
        )

        self.python_peak_mb = bytes_to_mb(
            peak
        )

        self.rss_peak_mb = self.rss_initial_mb

        self.start_time = monotonic()

    # =====================================================
    # Memory monitoring
    # =====================================================

    def get_rss_mb(self):

        return bytes_to_mb(
            self.process.memory_info().rss
        )

    def update_memory(self, elapsed):

        rss = self.get_rss_mb()

        current, peak = tracemalloc.get_traced_memory()

        python_current = bytes_to_mb(current)
        python_peak = bytes_to_mb(peak)

        self.rss_final_mb = rss

        self.rss_peak_mb = max(
            self.rss_peak_mb,
            rss,
        )

        self.python_final_mb = python_current

        self.python_peak_mb = max(
            self.python_peak_mb,
            python_peak,
        )

        if (
            elapsed >= MEMORY_WARMUP_SECONDS
            and self.rss_warmup_mb is None
        ):

            self.rss_warmup_mb = rss

            self.python_warmup_mb = (
                python_current
            )

    # =====================================================
    # Simulated safety cycle
    # =====================================================

    def get_simulated_state(self, elapsed):

        phase = int(
            elapsed / FAULT_INTERVAL_SECONDS
        ) % 8

        # connected, armed, emergency_stop

        states = [
            (True, True, False),
            (True, True, False),
            (True, False, True),
            (False, False, True),
            (True, False, True),
            (True, False, False),
            (True, True, False),
            (True, False, True),
        ]

        connected, armed, stopped = states[phase]

        input_source = (
            "xbox"
            if int(elapsed / 40.0) % 2 == 0
            else "arduino"
        )

        return (
            connected,
            armed,
            stopped,
            input_source,
        )

    def update_safety_state(self, elapsed):

        (
            connected,
            armed,
            stopped,
            input_source,
        ) = self.get_simulated_state(
            elapsed
        )

        current_state = (
            connected,
            armed,
            stopped,
            input_source,
        )

        if current_state != self.previous_fault_state:

            if self.previous_fault_state is not None:

                self.fault_transitions += 1

            self.previous_fault_state = (
                current_state
            )

        self.state.update_connection(
            input_source,
            connected,
        )

        self.state.update_safety(
            armed,
            stopped,
            connected,
        )

        return (
            connected,
            armed,
            stopped,
        )

    # =====================================================
    # Telemetry updates
    # =====================================================

    def update_telemetry(
        self,
        elapsed,
        timestamp,
    ):

        (
            connected,
            armed,
            stopped,
        ) = self.update_safety_state(
            elapsed
        )

        # Synthetic controller input.

        steering = (
            math.sin(elapsed * 1.7)
            * 100.0
        )

        throttle = (
            math.sin(elapsed * 0.8)
            * 100.0
        )

        raw_x = int(
            512 + steering * 5.11
        )

        raw_y = int(
            512 + throttle * 5.11
        )

        raw_x = clamp(raw_x, 0, 1023)
        raw_y = clamp(raw_y, 0, 1023)

        self.state.update_input(
            raw_x,
            raw_y,
            steering,
            throttle,
        )

        # Synthetic safe output.
        # This is not production SafetyController logic.

        if not connected or not armed or stopped:

            output_steering = 0.0
            output_throttle = 0.0

        else:

            output_steering = steering
            output_throttle = throttle

        steering_command = int(
            round(
                output_steering * 127.0 / 100.0
            )
        )

        throttle_command = int(
            round(
                output_throttle * 127.0 / 100.0
            )
        )

        steering_command = clamp(
            steering_command,
            -127,
            127,
        )

        throttle_command = clamp(
            throttle_command,
            -127,
            127,
        )

        self.state.update_command(
            {
                "steering": steering_command,
                "throttle": throttle_command,
            }
        )

        # Verify displayed output agrees with the
        # simulated inhibited-command state.

        if not connected or not armed or stopped:

            if (
                self.state.steering_cmd != 0
                or self.state.throttle_cmd != 0
            ):

                self.unsafe_commands += 1

        self.charts.update(
            output_steering,
            output_throttle,
            timestamp=timestamp,
        )

        self.stats.update(
            output_steering,
            output_throttle,
            connected=connected,
            armed=armed,
            emergency_stop=stopped,
            timestamp=timestamp,
        )

        self.telemetry_samples += 1

        actual_hz = safe_divide(
            self.telemetry_samples,
            elapsed,
        )

        self.state.update_telemetry(
            True,
            self.telemetry_samples,
            actual_hz,
        )

        chart_samples = (
            self.charts.sample_count
        )

        self.max_chart_samples = max(
            self.max_chart_samples,
            chart_samples,
        )

        if chart_samples > self.chart_capacity:

            self.chart_overflows += 1

    # =====================================================
    # Dashboard rendering
    # =====================================================

    def render_frame(self, fps):

        render_start = perf_counter()

        self.dashboard.draw(
            self.state,
            self.charts,
            self.stats,
            fps=fps,
        )

        self.pygame.display.flip()

        render_ms = (
            perf_counter() - render_start
        ) * 1000.0

        self.render_times.append(
            render_ms
        )

        self.render_time_sum += render_ms

        self.render_time_max = max(
            self.render_time_max,
            render_ms,
        )

        self.frame_count += 1

    # =====================================================
    # Performance calculations
    # =====================================================

    def get_metrics(self, elapsed):

        expected_samples = int(
            elapsed * self.telemetry_target
        )

        average_fps = safe_divide(
            self.frame_count,
            elapsed,
        )

        actual_telemetry_hz = safe_divide(
            self.telemetry_samples,
            elapsed,
        )

        sample_attainment = (
            safe_divide(
                self.telemetry_samples,
                expected_samples,
            ) * 100.0
        )

        average_render_ms = safe_divide(
            self.render_time_sum,
            self.frame_count,
        )

        rolling_p95_render_ms = percentile(
            self.render_times,
            95,
        )

        rss_growth = (
            self.rss_final_mb
            - self.rss_initial_mb
        )

        interval_elapsed = (
            elapsed - self.last_metrics_elapsed
        )

        interval_fps = safe_divide(
            self.frame_count
            - self.last_metrics_frames,
            interval_elapsed,
        )

        interval_telemetry_hz = safe_divide(
            self.telemetry_samples
            - self.last_metrics_samples,
            interval_elapsed,
        )

        return {
            "timestamp":
                datetime.now().isoformat(
                    timespec="seconds"
                ),

            "elapsed_seconds":
                round(elapsed, 3),

            "frame_count":
                self.frame_count,

            "average_fps":
                round(average_fps, 3),

            "interval_fps":
                round(interval_fps, 3),

            "telemetry_samples":
                self.telemetry_samples,

            "telemetry_hz":
                round(actual_telemetry_hz, 3),

            "interval_telemetry_hz":
                round(interval_telemetry_hz, 3),

            "expected_samples":
                expected_samples,

            "sample_attainment_percent":
                round(sample_attainment, 3),

            "missed_samples":
                self.missed_samples,

            "average_render_ms":
                round(average_render_ms, 3),

            "rolling_p95_render_ms":
                round(rolling_p95_render_ms, 3),

            "max_render_ms":
                round(self.render_time_max, 3),

            "max_telemetry_lateness_ms":
                round(
                    self.telemetry_lateness_max,
                    3,
                ),

            "rss_mb":
                round(self.rss_final_mb, 3),

            "rss_growth_mb":
                round(rss_growth, 3),

            "python_memory_mb":
                round(self.python_final_mb, 3),

            "python_peak_mb":
                round(self.python_peak_mb, 3),

            "chart_samples":
                self.charts.sample_count,

            "fault_transitions":
                self.fault_transitions,

            "unsafe_commands":
                self.unsafe_commands,

            "connected":
                self.state.controller_connected,

            "armed":
                self.state.armed,

            "emergency_stop":
                self.state.emergency_stop,

            "input_source":
                self.state.input_source,
        }

    # =====================================================
    # CSV logging and console monitoring
    # =====================================================

    def record_metrics(self, elapsed):

        self.update_memory(elapsed)

        metrics = self.get_metrics(elapsed)

        self.csv_writer.writerow(
            metrics
        )

        self.csv_file.flush()

        self.last_metrics_elapsed = elapsed

        self.last_metrics_frames = (
            self.frame_count
        )

        self.last_metrics_samples = (
            self.telemetry_samples
        )

        print(
            f"[{format_duration(elapsed)}] "
            f"FPS={metrics['interval_fps']:.1f} | "
            f"Hz={metrics['interval_telemetry_hz']:.2f} | "
            f"Samples={self.telemetry_samples} | "
            f"RSS={self.rss_final_mb:.1f} MB | "
            f"Chart={self.charts.sample_count} | "
            f"Missed={self.missed_samples}",
            flush=True,
        )

    # =====================================================
    # Main stability testing loop
    # =====================================================

    def run(self):

        pygame = self.pygame

        try:

            self.initialize()

            clock = pygame.time.Clock()

            next_sample_index = 1

            next_metrics = (
                self.start_time
                + METRICS_INTERVAL_SECONDS
            )

            end_time = (
                self.start_time
                + self.duration_seconds
            )

            self.stop_reason = "RUNNING"

            self.print_test_header()

            running = True

            while running:

                now = monotonic()

                self.elapsed = (
                    now - self.start_time
                )

                if now >= end_time:

                    self.completed_duration = True

                    self.stop_reason = (
                        "DURATION_COMPLETED"
                    )

                    break

                # -----------------------------------------
                # Application events
                # -----------------------------------------

                for event in pygame.event.get():

                    if event.type == pygame.QUIT:

                        self.stop_reason = (
                            "WINDOW_CLOSED"
                        )

                        running = False

                    elif (
                        event.type == pygame.KEYDOWN
                        and event.key == pygame.K_ESCAPE
                    ):

                        self.stop_reason = (
                            "USER_ESCAPE"
                        )

                        running = False

                if not running:
                    break

                # -----------------------------------------
                # Deadline-based telemetry scheduling
                # -----------------------------------------

                now = monotonic()

                elapsed = (
                    now - self.start_time
                )

                next_sample = (
                    self.start_time
                    + next_sample_index
                    * self.telemetry_interval
                )

                if now >= next_sample:

                    # Count late or skipped deadlines rather
                    # than manufacturing catch-up samples.

                    due_index = int(
                        elapsed
                        / self.telemetry_interval
                    )

                    due_index = max(
                        next_sample_index,
                        due_index,
                    )

                    skipped = (
                        due_index
                        - next_sample_index
                    )

                    self.missed_samples += skipped

                    lateness_ms = (
                        now - next_sample
                    ) * 1000.0

                    self.telemetry_lateness_sum += (
                        lateness_ms
                    )

                    self.telemetry_lateness_max = max(
                        self.telemetry_lateness_max,
                        lateness_ms,
                    )

                    self.update_telemetry(
                        elapsed,
                        now,
                    )

                    next_sample_index = (
                        due_index + 1
                    )

                # -----------------------------------------
                # Render dashboard
                # -----------------------------------------

                self.render_frame(
                    clock.get_fps()
                )

                # -----------------------------------------
                # Periodic performance metrics
                # -----------------------------------------

                now = monotonic()

                if now >= next_metrics:

                    self.record_metrics(
                        now - self.start_time
                    )

                    while next_metrics <= now:

                        next_metrics += (
                            METRICS_INTERVAL_SECONDS
                        )

                # Maintain the target rendering frame rate.

                clock.tick(
                    self.fps_target
                )

        except KeyboardInterrupt:

            self.stop_reason = (
                "KEYBOARD_INTERRUPT"
            )

        except Exception:

            self.exception_count += 1

            self.stop_reason = "EXCEPTION"

            self.error_details = (
                traceback.format_exc()
            )

            print(self.error_details)

        finally:

            try:

                if self.start_time is not None:

                    self.elapsed = (
                        monotonic()
                        - self.start_time
                    )

                    if (
                        self.completed_duration
                        and self.elapsed
                        >= self.duration_seconds
                    ):

                        expected = int(
                            self.duration_seconds
                            * self.telemetry_target
                        )

                        self.missed_samples = max(
                            self.missed_samples,
                            expected
                            - self.telemetry_samples,
                        )

                    self.finalize_state()

                    if self.csv_writer is not None:

                        self.record_metrics(
                            self.elapsed
                        )

            except Exception:

                self.exception_count += 1

                self.error_details = (
                    traceback.format_exc()
                )

                print(self.error_details)

            finally:

                self.shutdown()

        return self.generate_report()

    # =====================================================
    # Final dashboard state
    # =====================================================

    def finalize_state(self):

        if self.state is None:
            return

        self.state.update_connection(
            self.state.input_source,
            False,
        )

        self.state.update_safety(
            False,
            True,
            False,
        )

        self.state.update_command(
            {
                "steering": 0,
                "throttle": 0,
            }
        )

        self.state.update_telemetry(
            False,
            self.telemetry_samples,
            safe_divide(
                self.telemetry_samples,
                self.elapsed,
            ),
        )

    # =====================================================
    # Shutdown
    # =====================================================

    def shutdown(self):

        shutdown_errors = []

        try:

            if self.csv_file is not None:

                self.csv_file.close()

        except Exception as exc:

            shutdown_errors.append(
                str(exc)
            )

        try:

            if tracemalloc.is_tracing():

                tracemalloc.stop()

        except Exception as exc:

            shutdown_errors.append(
                str(exc)
            )

        try:

            self.pygame.quit()

        except Exception as exc:

            shutdown_errors.append(
                str(exc)
            )

        self.clean_shutdown = (
            len(shutdown_errors) == 0
        )

        if shutdown_errors:

            self.exception_count += len(
                shutdown_errors
            )

            print(
                "Shutdown errors:",
                shutdown_errors,
            )

    # =====================================================
    # Report generation
    # =====================================================

    def generate_report(self):

        actual_rate = safe_divide(
            self.telemetry_samples,
            self.elapsed,
        )

        average_fps = safe_divide(
            self.frame_count,
            self.elapsed,
        )

        expected_samples = int(
            self.duration_seconds
            * self.telemetry_target
        )

        attainment = (
            safe_divide(
                self.telemetry_samples,
                expected_samples,
            ) * 100.0
        )

        average_render_ms = safe_divide(
            self.render_time_sum,
            self.frame_count,
        )

        p95_render_ms = percentile(
            self.render_times,
            95,
        )

        warmup_available = (
            self.rss_warmup_mb is not None
            and self.python_warmup_mb is not None
        )

        if warmup_available:

            rss_growth = (
                self.rss_final_mb
                - self.rss_warmup_mb
            )

            python_growth = (
                self.python_final_mb
                - self.python_warmup_mb
            )

        else:

            rss_growth = (
                self.rss_final_mb
                - self.rss_initial_mb
            )

            python_growth = (
                self.python_final_mb
                - self.python_initial_mb
            )

        final_state_safe = (
            self.state is not None
            and not self.state.armed
            and self.state.steering_cmd == 0
            and self.state.throttle_cmd == 0
            and not self.state.recording
        )

        checks = {
            "completed_requested_duration":
                self.completed_duration,

            "telemetry_frequency":
                actual_rate >= MIN_TELEMETRY_HZ,

            "sample_attainment":
                attainment >= MIN_SAMPLE_ATTAINMENT,

            "average_fps":
                average_fps >= MIN_AVERAGE_FPS,

            "rolling_p95_render_latency":
                p95_render_ms <= MAX_P95_RENDER_MS,

            "chart_capacity":
                self.chart_overflows == 0
                and self.max_chart_samples
                <= self.chart_capacity,

            "memory_warmup_completed":
                warmup_available,

            "rss_memory_growth":
                rss_growth <= MAX_RSS_GROWTH_MB,

            "python_memory_growth":
                python_growth
                <= MAX_PYTHON_GROWTH_MB,

            "fault_simulation_exercised":
                self.fault_transitions > 0,

            "no_unsafe_simulated_commands":
                self.unsafe_commands == 0,

            "no_unhandled_exceptions":
                self.exception_count == 0,

            "final_safe_state":
                final_state_safe,

            "clean_shutdown":
                self.clean_shutdown,
        }

        passed = sum(
            bool(value)
            for value in checks.values()
        )

        failed = (
            len(checks) - passed
        )

        report = {
            "project": "KartVision AI",

            "phase": "4E.9.4.3",

            "test_type":
                "dashboard_stability_simulation",

            "created_at":
                datetime.now().isoformat(),

            "headless":
                self.headless,

            "requested_duration_seconds":
                self.duration_seconds,

            "actual_duration_seconds":
                round(self.elapsed, 3),

            "stop_reason":
                self.stop_reason,

            "completed_duration":
                self.completed_duration,

            "fps_target":
                self.fps_target,

            "average_fps":
                round(average_fps, 3),

            "total_frames":
                self.frame_count,

            "telemetry_target_hz":
                self.telemetry_target,

            "actual_telemetry_hz":
                round(actual_rate, 4),

            "expected_samples":
                expected_samples,

            "actual_samples":
                self.telemetry_samples,

            "sample_attainment_percent":
                round(attainment, 3),

            "missed_samples":
                self.missed_samples,

            "average_telemetry_lateness_ms":
                round(
                    safe_divide(
                        self.telemetry_lateness_sum,
                        self.telemetry_samples,
                    ),
                    3,
                ),

            "max_telemetry_lateness_ms":
                round(
                    self.telemetry_lateness_max,
                    3,
                ),

            "average_render_ms":
                round(average_render_ms, 3),

            "rolling_p95_render_ms":
                round(p95_render_ms, 3),

            "max_render_ms":
                round(
                    self.render_time_max,
                    3,
                ),

            "rss_initial_mb":
                round(self.rss_initial_mb, 3),

            "rss_warmup_mb":
                self.rss_warmup_mb,

            "rss_final_mb":
                round(self.rss_final_mb, 3),

            "rss_sampled_peak_mb":
                round(self.rss_peak_mb, 3),

            "rss_growth_after_warmup_mb":
                round(rss_growth, 3),

            "python_initial_mb":
                round(self.python_initial_mb, 3),

            "python_warmup_mb":
                self.python_warmup_mb,

            "python_final_mb":
                round(self.python_final_mb, 3),

            "python_peak_mb":
                round(self.python_peak_mb, 3),

            "python_growth_after_warmup_mb":
                round(python_growth, 3),

            "memory_warmup_completed":
                warmup_available,

            "chart_capacity":
                self.chart_capacity,

            "max_chart_samples":
                self.max_chart_samples,

            "chart_overflows":
                self.chart_overflows,

            "simulated_fault_transitions":
                self.fault_transitions,

            "unsafe_simulated_commands":
                self.unsafe_commands,

            "exceptions":
                self.exception_count,

            "error_details":
                self.error_details,

            "clean_shutdown":
                self.clean_shutdown,

            "checks":
                checks,

            "checks_total":
                len(checks),

            "checks_passed":
                passed,

            "checks_failed":
                failed,

            "result":
                "PASS" if failed == 0 else "FAIL",

            "metrics_file":
                str(self.csv_path),

            "report_file":
                str(self.json_path),

            "limitations": [
                "Simulation only.",
                "No physical controller or kart tested.",
                "Telemetry CSV logging is not benchmarked.",
                "Production SafetyController is not tested.",
                "P95 uses the latest 6000 render measurements.",
                "RSS peak is sampled periodically.",
                "Memory and latency instrumentation adds overhead.",
            ],
        }

        with self.json_path.open(
            "w",
            encoding="utf-8",
        ) as report_file:

            json.dump(
                report,
                report_file,
                indent=4,
            )

        self.print_final_report(
            report
        )

        return report

    # =====================================================
    # Console reports
    # =====================================================

    def print_test_header(self):

        print("=" * 65)
        print("KARTVISION AI - STABILITY VERIFICATION")
        print("=" * 65)

        print("Phase: 4E.9.4.3")
        print("Mode: SIMULATION ONLY")

        print(
            "Duration:",
            format_duration(
                self.duration_seconds
            ),
        )

        print(
            "Headless:",
            self.headless,
        )

        print(
            "FPS target:",
            self.fps_target,
        )

        print(
            "Telemetry target:",
            self.telemetry_target,
            "Hz",
        )

        print(
            "Chart capacity:",
            self.chart_capacity,
        )

        print(
            "Metrics file:",
            self.csv_path,
        )

        print(
            "Press ESC or Ctrl+C to abort."
        )

        print("=" * 65)

    def print_final_report(self, report):

        print()
        print("=" * 65)
        print("STABILITY TEST SUMMARY")
        print("=" * 65)

        print(
            "Duration:",
            f"{report['actual_duration_seconds']:.2f}s",
        )

        print(
            "Average FPS:",
            report["average_fps"],
        )

        print(
            "Telemetry frequency:",
            f"{report['actual_telemetry_hz']} Hz",
        )

        print(
            "Expected samples:",
            report["expected_samples"],
        )

        print(
            "Actual samples:",
            report["actual_samples"],
        )

        print(
            "Sample attainment:",
            f"{report['sample_attainment_percent']:.2f}%",
        )

        print(
            "Missed samples:",
            report["missed_samples"],
        )

        print(
            "Average rendering:",
            f"{report['average_render_ms']} ms",
        )

        print(
            "Rolling P95 rendering:",
            f"{report['rolling_p95_render_ms']} ms",
        )

        print(
            "Peak sampled RSS:",
            f"{report['rss_sampled_peak_mb']} MB",
        )

        print(
            "RSS growth after warm-up:",
            f"{report['rss_growth_after_warmup_mb']} MB",
        )

        print(
            "Python memory growth:",
            f"{report['python_growth_after_warmup_mb']} MB",
        )

        print(
            "Maximum chart samples:",
            report["max_chart_samples"],
        )

        print(
            "Simulated fault transitions:",
            report["simulated_fault_transitions"],
        )

        print(
            "Unsafe simulated commands:",
            report["unsafe_simulated_commands"],
        )

        print(
            "Exceptions:",
            report["exceptions"],
        )

        print(
            "Clean shutdown:",
            report["clean_shutdown"],
        )

        print("-" * 65)

        for name, result in report["checks"].items():

            status = (
                "PASS" if result else "FAIL"
            )

            print(
                f"[{status}] {name}"
            )

        print("-" * 65)

        print(
            "Checks:",
            report["checks_total"],
        )

        print(
            "Passed:",
            report["checks_passed"],
        )

        print(
            "Failed:",
            report["checks_failed"],
        )

        print(
            "RESULT:",
            report["result"],
        )

        print("-" * 65)

        print(
            "CSV metrics:",
            report["metrics_file"],
        )

        print(
            "JSON report:",
            report["report_file"],
        )

        print("=" * 65)


# =========================================================
# Command-line configuration
# =========================================================

def main():

    parser = argparse.ArgumentParser(
        description=(
            "KartVision AI extended dashboard "
            "stability testing"
        )
    )

    parser.add_argument(
        "--minutes",
        type=float,
        default=5.0,
        help=(
            "Test duration in minutes. "
            "Default: 5."
        ),
    )

    parser.add_argument(
        "--headless",
        action="store_true",
        help=(
            "Run using SDL dummy video driver."
        ),
    )

    args = parser.parse_args()

    if (
        not math.isfinite(args.minutes)
        or args.minutes <= 0
    ):

        parser.error(
            "Duration must be a positive finite number."
        )

    if args.minutes < 1.0:

        parser.error(
            "Use at least one minute to allow "
            "memory warm-up and fault transitions."
        )

    duration_seconds = (
        args.minutes * 60.0
    )

    try:

        test = StabilityTest(
            duration_seconds=duration_seconds,
            headless=args.headless,
        )

        report = test.run()

        return (
            0 if report["result"] == "PASS"
            else 1
        )

    except ImportError as exc:

        print(
            "Missing dependency:",
            exc,
        )

        print(
            "Install required dependencies with:"
        )

        print(
            "py -m pip install pygame-ce psutil"
        )

        return 1


if __name__ == "__main__":

    sys.exit(main())

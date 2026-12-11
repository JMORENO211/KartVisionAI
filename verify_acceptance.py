
"""
KartVision AI
Phase 4E.9.5 - Final Dashboard Acceptance

Verifies:
    - Required project files
    - Python source compilation
    - Complete automated regression suite
    - Existing integration verifier
    - Recorded 30-minute endurance results
    - Live chart sampling accuracy and capacity
    - Chart expiration and reset behavior
    - Dashboard rendering
    - Manual visual acceptance evidence

Generates:
    - JSON acceptance report
    - Markdown acceptance report
    - Regression and integration output logs

Simulation only.
No physical hardware communication.
"""

import argparse
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import traceback

from datetime import datetime
from pathlib import Path
from time import monotonic


# =========================================================
# Project configuration
# =========================================================

PROJECT_ROOT = Path(__file__).resolve().parent
SRC_DIR = PROJECT_ROOT / "src"

if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

os.environ["PYGAME_HIDE_SUPPORT_PROMPT"] = "1"


# =========================================================
# Acceptance thresholds
# =========================================================

MIN_REGRESSION_TESTS = 167
MIN_INTEGRATION_CHECKS = 22
EXPECTED_STABILITY_CHECKS = 14

MIN_ENDURANCE_SECONDS = 1800.0

MIN_TELEMETRY_HZ = 9.5
MIN_SAMPLE_ATTAINMENT = 95.0

MIN_AVERAGE_FPS = 55.0
MAX_P95_RENDER_MS = 25.0

MAX_RSS_GROWTH_MB = 50.0
MAX_PYTHON_GROWTH_MB = 10.0

MIN_CHART_ATTAINMENT = 95.0

REQUIRED_FILES = [
    "src/controller.py",
    "src/safety.py",
    "src/telemetry.py",
    "src/dashboard.py",
    "src/dashboard_config.py",
    "src/dashboard_demo.py",
    "src/dashboard_state.py",
    "src/live_charts.py",
    "src/session_stats.py",
    "tests/test_dashboard.py",
    "tests/test_dashboard_integration.py",
    "tests/test_live_charts.py",
    "verify_integration.py",
    "verify_stability.py",
]

MANUAL_CHECKS = [
    "Dashboard layout",
    "Header and version",
    "Hardware status panel",
    "Controller visualization",
    "Live steering and throttle charts",
    "Session statistics",
    "Safety status transitions",
    "Emergency stop visualization",
    "Disconnect and reconnect visualization",
    "Telemetry status and filename",
    "Text readability and alignment",
    "Clean dashboard shutdown",
]

STABILITY_CHECK_NAMES = [
    "completed_requested_duration",
    "telemetry_frequency",
    "sample_attainment",
    "average_fps",
    "rolling_p95_render_latency",
    "chart_capacity",
    "memory_warmup_completed",
    "rss_memory_growth",
    "python_memory_growth",
    "fault_simulation_exercised",
    "no_unsafe_simulated_commands",
    "no_unhandled_exceptions",
    "final_safe_state",
    "clean_shutdown",
]


# =========================================================
# Utilities
# =========================================================

def timestamp_id():

    return datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )


def sha256_file(path):

    digest = hashlib.sha256()

    with path.open("rb") as file:

        for block in iter(
            lambda: file.read(65536),
            b"",
        ):

            digest.update(block)

    return digest.hexdigest()


def numeric(value):

    if isinstance(value, bool):
        return None

    if not isinstance(value, (int, float)):
        return None

    if not math.isfinite(value):
        return None

    return float(value)


def at_least(value, minimum):

    number = numeric(value)

    return (
        number is not None
        and number >= minimum
    )


def at_most(value, maximum):

    number = numeric(value)

    return (
        number is not None
        and number <= maximum
    )


def run_command(command, timeout=300):

    return subprocess.run(
        command,
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
    )


# =========================================================
# Acceptance verifier
# =========================================================

class AcceptanceVerifier:

    def __init__(
        self,
        stability_report=None,
        manual_confirmed=False,
        manual_notes="",
    ):

        self.session_id = timestamp_id()

        self.manual_confirmed = manual_confirmed
        self.manual_notes = manual_notes

        self.requested_stability_report = (
            stability_report
        )

        self.output_directory = (
            PROJECT_ROOT
            / "logs"
            / "acceptance"
            / self.session_id
        )

        self.output_directory.mkdir(
            parents=True,
            exist_ok=True,
        )

        self.checks = []
        self.evidence = {}

        self.started_at = (
            datetime.now().isoformat()
        )

        self.start_time = monotonic()

    # =====================================================
    # Check registration
    # =====================================================

    def add_check(
        self,
        name,
        passed,
        details="",
        category="general",
    ):

        result = {
            "name": name,
            "category": category,
            "passed": bool(passed),
            "details": str(details),
        }

        self.checks.append(result)

        status = (
            "PASS"
            if passed
            else "FAIL"
        )

        print(
            f"[{status}] {name}"
        )

        if details:

            print(
                f"       {details}"
            )

    # =====================================================
    # Git information
    # =====================================================

    def collect_git_information(self):

        try:

            branch = run_command(
                [
                    "git",
                    "branch",
                    "--show-current",
                ]
            )

            commit = run_command(
                [
                    "git",
                    "rev-parse",
                    "HEAD",
                ]
            )

            status = run_command(
                [
                    "git",
                    "status",
                    "--porcelain",
                ]
            )

            valid = all(
                item.returncode == 0
                for item in (
                    branch,
                    commit,
                    status,
                )
            )

            self.evidence["git"] = {
                "branch": branch.stdout.strip(),
                "commit": commit.stdout.strip(),
                "working_tree_clean": (
                    not status.stdout.strip()
                ),
                "working_tree_status": (
                    status.stdout.strip()
                ),
            }

            self.add_check(
                "Git checkpoint captured",
                valid,
                commit.stdout.strip(),
                "project",
            )

        except Exception as exc:

            self.add_check(
                "Git checkpoint captured",
                False,
                exc,
                "project",
            )

    # =====================================================
    # Required files
    # =====================================================

    def verify_project_files(self):

        missing = [
            filename
            for filename in REQUIRED_FILES
            if not (
                PROJECT_ROOT / filename
            ).is_file()
        ]

        self.evidence["missing_files"] = missing

        self.add_check(
            "Required project files exist",
            not missing,
            (
                ", ".join(missing)
                if missing
                else f"{len(REQUIRED_FILES)} files found"
            ),
            "project",
        )

        hashes = {}

        for filename in REQUIRED_FILES:

            path = PROJECT_ROOT / filename

            if path.is_file():

                hashes[filename] = (
                    sha256_file(path)
                )

        hashes["verify_acceptance.py"] = (
            sha256_file(Path(__file__).resolve())
        )

        self.evidence["source_sha256"] = hashes

    # =====================================================
    # Python compilation
    # =====================================================

    def verify_compilation(self):

        result = run_command(
            [
                sys.executable,
                "-m",
                "compileall",
                "-q",
                "src",
                "tests",
                "verify_integration.py",
                "verify_stability.py",
                "verify_acceptance.py",
            ]
        )

        log_path = (
            self.output_directory
            / "compilation_output.txt"
        )

        log_path.write_text(
            result.stdout
            + "\n"
            + result.stderr,
            encoding="utf-8",
        )

        self.add_check(
            "Python source compilation",
            result.returncode == 0,
            f"Exit code: {result.returncode}",
            "project",
        )

    # =====================================================
    # Automated regression tests
    # =====================================================

    def verify_regression_tests(self):

        print()
        print("Running regression tests...")

        result = run_command(
            [
                sys.executable,
                "-m",
                "unittest",
                "discover",
                "-s",
                "tests",
                "-v",
            ],
            timeout=300,
        )

        output = (
            result.stdout
            + "\n"
            + result.stderr
        )

        log_path = (
            self.output_directory
            / "regression_output.txt"
        )

        log_path.write_text(
            output,
            encoding="utf-8",
        )

        match = re.search(
            r"Ran\s+(\d+)\s+tests?\s+in\s+([\d.]+)s",
            output,
        )

        total = (
            int(match.group(1))
            if match
            else 0
        )

        duration = (
            float(match.group(2))
            if match
            else None
        )

        skipped_match = re.search(
            r"skipped=(\d+)",
            output,
        )

        skipped = (
            int(skipped_match.group(1))
            if skipped_match
            else 0
        )

        skipped = max(
            skipped,
            0,
        )

        special_outcomes = bool(
            re.search(
                r"expected failures=\d+"
                r"|unexpected successes=\d+",
                output,
            )
        )

        passed = (
            result.returncode == 0
            and total >= MIN_REGRESSION_TESTS
            and skipped == 0
            and not special_outcomes
            and bool(
                re.search(
                    r"(?m)^OK\s*$",
                    output,
                )
            )
        )

        self.evidence["regression"] = {
            "total_tests": total,
            "skipped_tests": skipped,
            "duration_seconds": duration,
            "exit_code": result.returncode,
            "log_file": str(log_path),
        }

        self.add_check(
            "Complete regression test suite",
            passed,
            f"{total} tests; {skipped} skipped; "
            f"exit code {result.returncode}",
            "regression",
        )

    # =====================================================
    # Existing integration verifier
    # =====================================================

    def verify_integration(self):

        print()
        print("Running integration verifier...")

        result = run_command(
            [
                sys.executable,
                "verify_integration.py",
            ],
            timeout=300,
        )

        output = (
            result.stdout
            + "\n"
            + result.stderr
        )

        log_path = (
            self.output_directory
            / "integration_output.txt"
        )

        log_path.write_text(
            output,
            encoding="utf-8",
        )

        def extract(pattern):

            match = re.search(
                pattern,
                output,
                re.MULTILINE,
            )

            return (
                int(match.group(1))
                if match
                else None
            )

        total = extract(
            r"^Checks:\s*(\d+)"
        )

        passed = extract(
            r"^Passed:\s*(\d+)"
        )

        failed = extract(
            r"^Failed:\s*(\d+)"
        )

        successful = (
            result.returncode == 0
            and total is not None
            and total >= MIN_INTEGRATION_CHECKS
            and passed == total
            and failed == 0
            and "ALL INTEGRATION CHECKS PASSED"
            in output
        )

        self.evidence["integration"] = {
            "total": total,
            "passed": passed,
            "failed": failed,
            "exit_code": result.returncode,
            "log_file": str(log_path),
        }

        self.add_check(
            "Complete integration verification",
            successful,
            f"{passed}/{total} checks passed",
            "integration",
        )

    # =====================================================
    # Find endurance report
    # =====================================================

    def find_stability_report(self):

        if self.requested_stability_report:

            path = Path(
                self.requested_stability_report
            )

            if not path.is_absolute():

                path = PROJECT_ROOT / path

            return path.resolve()

        directory = (
            PROJECT_ROOT
            / "logs"
            / "stability"
        )

        candidates = []

        for path in directory.glob(
            "stability_report_*.json"
        ):

            try:

                data = json.loads(
                    path.read_text(
                        encoding="utf-8-sig"
                    )
                )

                if (
                    at_least(
                        data.get(
                            "requested_duration_seconds"
                        ),
                        MIN_ENDURANCE_SECONDS,
                    )
                    and data.get(
                        "completed_duration"
                    ) is True
                ):

                    candidates.append(path)

            except (
                OSError,
                ValueError,
            ):

                continue

        if not candidates:

            return None

        return max(
            candidates,
            key=lambda path: path.stat().st_mtime,
        )

    # =====================================================
    # Endurance verification
    # =====================================================

    def verify_stability(self):

        path = self.find_stability_report()

        if path is None or not path.is_file():

            self.add_check(
                "Endurance report available",
                False,
                "No completed 30-minute report found.",
                "stability",
            )

            return

        report = json.loads(
            path.read_text(
                encoding="utf-8-sig"
            )
        )

        self.evidence["stability"] = report

        self.evidence[
            "stability_report_sha256"
        ] = sha256_file(path)

        self.add_check(
            "Endurance report available",
            True,
            str(path),
            "stability",
        )

        self.add_check(
            "Endurance report identity",
            (
                report.get("project")
                == "KartVision AI"
                and report.get("phase")
                == "4E.9.4.3"
                and report.get("test_type")
                == "dashboard_stability_simulation"
            ),
            "Expected project, phase and test type",
            "stability",
        )

        checks = report.get(
            "checks",
            {},
        )

        original_checks_passed = (
            isinstance(checks, dict)
            and set(checks)
            == set(STABILITY_CHECK_NAMES)
            and all(
                checks[name] is True
                for name in STABILITY_CHECK_NAMES
            )
            and report.get("checks_total")
            == EXPECTED_STABILITY_CHECKS
            and report.get("checks_passed")
            == EXPECTED_STABILITY_CHECKS
            and report.get("checks_failed") == 0
            and report.get("result") == "PASS"
        )

        self.add_check(
            "Original stability checks passed",
            original_checks_passed,
            (
                f"{report.get('checks_passed')}/"
                f"{report.get('checks_total')}"
            ),
            "stability",
        )

        self.add_check(
            "Minimum endurance duration",
            (
                report.get("completed_duration")
                is True
                and report.get("stop_reason")
                == "DURATION_COMPLETED"
                and at_least(
                    report.get(
                        "requested_duration_seconds"
                    ),
                    MIN_ENDURANCE_SECONDS,
                )
                and at_least(
                    report.get(
                        "actual_duration_seconds"
                    ),
                    MIN_ENDURANCE_SECONDS,
                )
                and at_least(
                    report.get(
                        "actual_duration_seconds"
                    ),
                    report.get(
                        "requested_duration_seconds"
                    ),
                )
            ),
            (
                f"{report.get('actual_duration_seconds')} "
                "seconds"
            ),
            "stability",
        )

        self.add_check(
            "Endurance telemetry frequency",
            (
                report.get("telemetry_target_hz") == 10
                and at_least(
                    report.get(
                        "actual_telemetry_hz"
                    ),
                    MIN_TELEMETRY_HZ,
                )
            ),
            (
                f"{report.get('actual_telemetry_hz')} Hz"
            ),
            "stability",
        )

        actual = numeric(
            report.get("actual_samples")
        )

        expected = numeric(
            report.get("expected_samples")
        )

        missed = numeric(
            report.get("missed_samples")
        )

        calculated_attainment = 0.0

        if (
            actual is not None
            and expected is not None
            and expected > 0
        ):

            calculated_attainment = (
                actual / expected * 100.0
            )

        self.add_check(
            "Endurance sample attainment",
            (
                actual is not None
                and expected is not None
                and missed is not None
                and actual >= 0
                and missed >= 0
                and expected >= 18000
                and actual <= expected
                and actual + missed == expected
                and calculated_attainment
                >= MIN_SAMPLE_ATTAINMENT
            ),
            (
                f"{actual}/{expected}; "
                f"{calculated_attainment:.3f}%"
            ),
            "stability",
        )

        self.add_check(
            "Endurance average rendering FPS",
            at_least(
                report.get("average_fps"),
                MIN_AVERAGE_FPS,
            ),
            str(report.get("average_fps")),
            "stability",
        )

        self.add_check(
            "Endurance rolling P95 latency",
            (
                at_least(
                    report.get("rolling_p95_render_ms"),
                    0.0,
                )
                and at_most(
                    report.get("rolling_p95_render_ms"),
                    MAX_P95_RENDER_MS,
                )
            ),
            (
                f"{report.get('rolling_p95_render_ms')} ms"
            ),
            "stability",
        )

        self.add_check(
            "Endurance memory utilization",
            (
                report.get(
                    "memory_warmup_completed"
                ) is True
                and at_most(
                    report.get(
                        "rss_growth_after_warmup_mb"
                    ),
                    MAX_RSS_GROWTH_MB,
                )
                and at_most(
                    report.get(
                        "python_growth_after_warmup_mb"
                    ),
                    MAX_PYTHON_GROWTH_MB,
                )
            ),
            (
                "RSS growth: "
                f"{report.get('rss_growth_after_warmup_mb')}"
                " MiB; Python growth: "
                f"{report.get('python_growth_after_warmup_mb')}"
                " MiB"
            ),
            "stability",
        )

        self.add_check(
            "Endurance chart capacity",
            (
                report.get("chart_capacity") == 300
                and at_most(
                    report.get("max_chart_samples"),
                    300,
                )
                and report.get("chart_overflows") == 0
            ),
            (
                f"{report.get('max_chart_samples')}/300"
            ),
            "stability",
        )

        self.add_check(
            "Endurance fault simulation",
            (
                at_least(
                    report.get(
                        "simulated_fault_transitions"
                    ),
                    1,
                )
                and report.get(
                    "unsafe_simulated_commands"
                ) == 0
            ),
            (
                f"{report.get('simulated_fault_transitions')}"
                " simulated transitions"
            ),
            "stability",
        )

        self.add_check(
            "Endurance shutdown and exceptions",
            (
                report.get("exceptions") == 0
                and report.get("clean_shutdown")
                is True
                and isinstance(checks, dict)
                and checks.get("final_safe_state")
                is True
            ),
            "Clean shutdown and safe simulated final state",
            "stability",
        )

        display_mode = (
            "headless"
            if report.get("headless") is True
            else "windowed"
            if report.get("headless") is False
            else "unknown"
        )

        self.add_check(
            "Endurance windowed display mode",
            report.get("headless") is False,
            f"Recorded display mode: {display_mode}",
            "stability",
        )

    # =====================================================
    # Live chart verification
    # =====================================================

    def verify_live_charts(self):

        # Initialize Pygame for headless chart verification.
        os.environ["SDL_VIDEODRIVER"] = "dummy"
        os.environ["SDL_AUDIODRIVER"] = "dummy"

        import pygame

        if not pygame.font.get_init():
            pygame.font.init()

        from live_charts import LiveCharts

        from dashboard_config import (
            TELEMETRY_HZ,
            CHART_MAX_SAMPLES,
            CHART_HISTORY_SECONDS,
        )

        interval = (
            1.0 / TELEMETRY_HZ
        )

        charts = LiveCharts()

        base_time = monotonic()

        offered = CHART_MAX_SAMPLES

        # -------------------------------------------------
        # Exact-rate synthetic sampling
        # -------------------------------------------------

        for index in range(offered):

            charts.update(
                50.0,
                -50.0,
                timestamp=(
                    base_time
                    + index * interval
                ),
            )

        retained = charts.sample_count

        attainment = (
            retained / offered * 100.0
        )

        self.evidence["live_charts"] = {
            "target_hz": TELEMETRY_HZ,
            "history_seconds":
                CHART_HISTORY_SECONDS,
            "maximum_samples":
                CHART_MAX_SAMPLES,
            "exact_rate_offered": offered,
            "exact_rate_retained": retained,
            "exact_rate_attainment_percent":
                attainment,
        }

        self.add_check(
            "Chart capacity configuration",
            (
                TELEMETRY_HZ == 10
                and CHART_MAX_SAMPLES == 300
                and CHART_HISTORY_SECONDS == 30
            ),
            (
                f"{TELEMETRY_HZ} Hz; "
                f"{CHART_MAX_SAMPLES} samples; "
                f"{CHART_HISTORY_SECONDS}s history"
            ),
            "charts",
        )

        self.add_check(
            "Chart exact-rate sampling accuracy",
            attainment >= MIN_CHART_ATTAINMENT,
            (
                f"{retained}/{offered} retained; "
                f"{attainment:.2f}%"
            ),
            "charts",
        )

        self.add_check(
            "Chart exact-rate capacity",
            (
                0 < retained
                <= CHART_MAX_SAMPLES
            ),
            f"{retained}/{CHART_MAX_SAMPLES}",
            "charts",
        )

        # -------------------------------------------------
        # Realistic scheduler jitter
        #
        # Intervals alternate between 90 ms and 110 ms,
        # averaging approximately 100 ms.
        # -------------------------------------------------

        charts.clear()

        base_time += 100.0

        for index in range(offered):

            jitter = (
                0.010
                if index % 2
                else 0.0
            )

            timestamp = (
                base_time
                + index * interval
                + jitter
            )

            charts.update(
                math.sin(index / 10.0) * 100,
                math.cos(index / 10.0) * 100,
                timestamp=timestamp,
            )

        jitter_retained = charts.sample_count

        jitter_attainment = (
            jitter_retained
            / offered
            * 100.0
        )

        self.evidence["live_charts"].update(
            {
                "jitter_offered": offered,
                "jitter_retained":
                    jitter_retained,
                "jitter_attainment_percent":
                    jitter_attainment,
            }
        )

        self.add_check(
            "Chart sampling with scheduler jitter",
            (
                jitter_attainment
                >= MIN_CHART_ATTAINMENT
            ),
            (
                f"{jitter_retained}/{offered}; "
                f"{jitter_attainment:.2f}%"
            ),
            "charts",
        )

        # -------------------------------------------------
        # Capacity under extended sample delivery
        # -------------------------------------------------

        charts.clear()

        base_time += 100.0

        maximum_observed = 0

        for index in range(
            CHART_MAX_SAMPLES * 3
        ):

            charts.update(
                25.0,
                75.0,
                timestamp=(
                    base_time
                    + index
                    * (interval + 0.001)
                ),
            )

            maximum_observed = max(
                maximum_observed,
                charts.sample_count,
            )

        self.add_check(
            "Chart bounded history under load",
            (
                0 < maximum_observed
                <= CHART_MAX_SAMPLES
            ),
            (
                f"Maximum observed: "
                f"{maximum_observed}"
            ),
            "charts",
        )

        # -------------------------------------------------
        # History expiration
        # -------------------------------------------------

        charts.prune(
            base_time
            + CHART_MAX_SAMPLES
            * 3
            * (interval + 0.001)
            + CHART_HISTORY_SECONDS
            + 1.0
        )

        self.add_check(
            "Chart expired history removal",
            charts.sample_count == 0,
            (
                f"Remaining samples: "
                f"{charts.sample_count}"
            ),
            "charts",
        )

        # -------------------------------------------------
        # Clear and restart
        # -------------------------------------------------

        charts.clear()

        charts.update(
            10.0,
            20.0,
            timestamp=monotonic() + 1000,
        )

        restart_success = (
            charts.sample_count == 1
        )

        charts.clear()

        self.add_check(
            "Chart clear and restart",
            (
                restart_success
                and charts.sample_count == 0
            ),
            "Chart can restart and clear successfully",
            "charts",
        )

    # =====================================================
    # Dashboard rendering verification
    # =====================================================

    def verify_dashboard_rendering(self):

        os.environ["SDL_VIDEODRIVER"] = "dummy"
        os.environ["SDL_AUDIODRIVER"] = "dummy"

        import pygame

        from dashboard import Dashboard
        from dashboard_state import DashboardState
        from live_charts import LiveCharts
        from session_stats import SessionStats

        from dashboard_config import (
            SCREEN_WIDTH,
            SCREEN_HEIGHT,
        )

        try:

            pygame.init()
            pygame.font.init()

            screen = pygame.display.set_mode(
                (
                    SCREEN_WIDTH,
                    SCREEN_HEIGHT,
                )
            )

            dashboard = Dashboard(screen)

            state = DashboardState()
            charts = LiveCharts()
            stats = SessionStats()

            self.add_check(
                "Dashboard resolution",
                screen.get_size() == (1600, 900),
                str(screen.get_size()),
                "rendering",
            )

            transitions = [
                (True, False, False),
                (True, True, False),
                (True, False, True),
                (False, False, True),
                (True, False, True),
                (True, False, False),
            ]

            frames = 0

            for index, transition in enumerate(
                transitions
            ):

                connected, armed, stopped = (
                    transition
                )

                source = (
                    "xbox"
                    if index % 2 == 0
                    else "arduino"
                )

                state.update_connection(
                    source,
                    connected,
                )

                state.update_safety(
                    armed,
                    stopped,
                    connected,
                )

                state.update_input(
                    512,
                    512,
                    0.0,
                    0.0,
                )

                state.update_command(
                    {
                        "steering": 0,
                        "throttle": 0,
                    }
                )

                state.update_telemetry(
                    True,
                    index,
                    10.0,
                )

                snapshot = dict(
                    vars(state)
                )

                for _ in range(10):

                    dashboard.draw(
                        state,
                        charts,
                        stats,
                        fps=60.0,
                    )

                    pygame.display.flip()

                    frames += 1

                if vars(state) != snapshot:

                    raise AssertionError(
                        "Dashboard state changed "
                        "during rendering."
                    )

            self.add_check(
                "Dashboard fault-state rendering",
                frames == 60,
                f"{frames} frames rendered",
                "rendering",
            )

            self.add_check(
                "Dashboard read-only rendering",
                True,
                "No top-level state changes detected",
                "rendering",
            )

        finally:

            pygame.quit()

    # =====================================================
    # Manual visual acceptance
    # =====================================================

    def verify_manual_acceptance(self):

        self.evidence["manual_acceptance"] = {
            "operator_confirmed":
                self.manual_confirmed,
            "checklist": MANUAL_CHECKS,
            "notes": self.manual_notes,
        }

        self.add_check(
            "Manual visual acceptance",
            (
                self.manual_confirmed
                and bool(
                    self.manual_notes.strip()
                )
            ),
            (
                self.manual_notes
                if self.manual_confirmed
                else "Operator verification pending"
            ),
            "manual",
        )

    # =====================================================
    # Execute verification
    # =====================================================

    def run(self):

        print("=" * 65)
        print("KARTVISION AI - FINAL DASHBOARD ACCEPTANCE")
        print("=" * 65)
        print("Phase: 4E.9.5")
        print("Mode: SIMULATION / EVIDENCE VERIFICATION")
        print("=" * 65)

        stages = [
            (
                "Git information",
                self.collect_git_information,
            ),
            (
                "Project files",
                self.verify_project_files,
            ),
            (
                "Source compilation",
                self.verify_compilation,
            ),
            (
                "Regression verification",
                self.verify_regression_tests,
            ),
            (
                "Integration verification",
                self.verify_integration,
            ),
            (
                "Endurance verification",
                self.verify_stability,
            ),
            (
                "Live chart verification",
                self.verify_live_charts,
            ),
            (
                "Dashboard rendering",
                self.verify_dashboard_rendering,
            ),
            (
                "Manual visual acceptance",
                self.verify_manual_acceptance,
            ),
        ]

        for name, function in stages:

            print()
            print("-" * 65)
            print(name.upper())
            print("-" * 65)

            try:

                function()

            except Exception:

                details = traceback.format_exc()

                self.add_check(
                    f"{name} completed",
                    False,
                    details,
                    "error",
                )

        return self.generate_reports()

    # =====================================================
    # Generate acceptance reports
    # =====================================================

    def generate_reports(self):

        passed = sum(
            check["passed"]
            for check in self.checks
        )

        failed = (
            len(self.checks) - passed
        )

        result = (
            "PASS"
            if failed == 0
            else "FAIL"
        )

        json_path = (
            self.output_directory
            / "acceptance_report.json"
        )

        markdown_path = (
            self.output_directory
            / "acceptance_report.md"
        )

        report = {
            "project": "KartVision AI",
            "phase": "4E.9.5",
            "verification_id": self.session_id,
            "started_at": self.started_at,
            "completed_at":
                datetime.now().isoformat(),
            "verification_duration_seconds":
                round(
                    monotonic() - self.start_time,
                    3,
                ),
            "result": result,
            "checks_total": len(self.checks),
            "checks_passed": passed,
            "checks_failed": failed,
            "checks": self.checks,
            "evidence": self.evidence,
            "limitations": [
                "Software and simulation acceptance only.",
                "The endurance report is historical evidence.",
                "Current source hashes do not prove which "
                "source revision generated that report.",
                "The manual visual check is operator-attested.",
                "Headless rendering is not pixel-perfect "
                "visual verification.",
                "Rolling P95 is not whole-run P95.",
                "Physical hardware safety is not certified.",
            ],
        }

        json_path.write_text(
            json.dumps(
                report,
                indent=4,
                allow_nan=False,
            ),
            encoding="utf-8",
        )

        lines = [
            "# KartVision AI",
            "",
            "## Phase 4E.9.5 - Final Dashboard Acceptance",
            "",
            f"Verification ID: {self.session_id}",
            "",
            f"Result: **{result}**",
            "",
            f"Passed: {passed}/{len(self.checks)}",
            "",
            f"Failed: {failed}",
            "",
            "## Verification Results",
            "",
            "| Check | Result | Details |",
            "|---|---|---|",
        ]

        for check in self.checks:

            details = (
                check["details"]
                .replace("|", "/")
                .replace("\n", " ")
                .replace("\r", " ")
            )

            status = (
                "PASS"
                if check["passed"]
                else "FAIL"
            )

            lines.append(
                f"| {check['name']} "
                f"| {status} "
                f"| {details} |"
            )

        stability = self.evidence.get(
            "stability",
            {},
        )

        if stability:

            lines.extend(
                [
                    "",
                    "## Endurance Evidence",
                    "",
                    "| Metric | Recorded value |",
                    "|---|---:|",
                    "| Duration (seconds) | "
                    f"{stability.get('actual_duration_seconds')} |",
                    "| Average FPS | "
                    f"{stability.get('average_fps')} |",
                    "| Telemetry frequency (Hz) | "
                    f"{stability.get('actual_telemetry_hz')} |",
                    "| Collected samples | "
                    f"{stability.get('actual_samples')} |",
                    "| Sample attainment (%) | "
                    f"{stability.get('sample_attainment_percent')} |",
                    "| Peak sampled RSS (MiB) | "
                    f"{stability.get('rss_sampled_peak_mb')} |",
                    "| Unsafe simulated commands | "
                    f"{stability.get('unsafe_simulated_commands')} |",
                    "| Exceptions | "
                    f"{stability.get('exceptions')} |",
                ]
            )

        lines.extend(
            [
                "",
                "## Verification Limitations",
                "",
            ]
        )

        for limitation in report["limitations"]:

            lines.append(
                f"- {limitation}"
            )

        markdown_path.write_text(
            "\n".join(lines) + "\n",
            encoding="utf-8",
        )

        print()
        print("=" * 65)
        print("FINAL ACCEPTANCE SUMMARY")
        print("=" * 65)

        print(
            "Checks:",
            len(self.checks),
        )

        print(
            "Passed:",
            passed,
        )

        print(
            "Failed:",
            failed,
        )

        print(
            "RESULT:",
            result,
        )

        if failed:

            print()
            print("Unresolved acceptance checks:")

            for check in self.checks:

                if not check["passed"]:

                    print(
                        f" - {check['name']}"
                    )

        print()
        print("JSON report:", json_path)
        print("Markdown report:", markdown_path)
        print("=" * 65)

        return report


# =========================================================
# Command-line interface
# =========================================================

def main():

    parser = argparse.ArgumentParser(
        description=(
            "KartVision AI final dashboard "
            "acceptance verification"
        )
    )

    parser.add_argument(
        "--stability-report",
        type=str,
        default=None,
        help=(
            "Path to a completed endurance JSON report. "
            "Defaults to the newest completed "
            "30-minute report."
        ),
    )

    parser.add_argument(
        "--manual-confirmed",
        action="store_true",
        help=(
            "Confirm the visual acceptance "
            "checklist was completed."
        ),
    )

    parser.add_argument(
        "--manual-notes",
        type=str,
        default="",
        help=(
            "Operator notes documenting "
            "manual verification."
        ),
    )

    args = parser.parse_args()

    verifier = AcceptanceVerifier(
        stability_report=args.stability_report,
        manual_confirmed=args.manual_confirmed,
        manual_notes=args.manual_notes,
    )

    report = verifier.run()

    return (
        0
        if report["result"] == "PASS"
        else 1
    )


if __name__ == "__main__":

    sys.exit(main())

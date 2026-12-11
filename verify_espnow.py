
"""
KartVision AI
Phase 5.1.5 - ESP-NOW Communication Verification

Version: 0.5.0-dev

BENCH TEST ONLY

Reads ESP32 bridge status messages and verifies
neutral wireless communication.

No ARM or DRIVE commands are transmitted.
No physical vehicle control is performed.
"""

import argparse
import csv
import json
import math
import statistics
import sys
import time

from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path

import serial


# ============================================================
# CONFIGURATION
# ============================================================

PROJECT = "KartVision AI"
PHASE = "5.1.5"
VERSION = "0.5.0-dev"

DEFAULT_PORT = "COM7"
BAUD_RATE = 115200

DEFAULT_DURATION = 60.0
WARMUP_SECONDS = 5.0
STARTUP_TIMEOUT = 15.0

MIN_DELIVERY_PERCENT = 99.0
MAX_LOSS_PERCENT = 1.0

MIN_SEND_HZ = 45.0
MAX_SEND_HZ = 51.0

MAX_AVERAGE_RTT_MS = 10.0
ACK_TIMEOUT_MS = 60

MIN_STATUS_HZ = 8.0
MAX_STATUS_GAP_SECONDS = 1.0

UINT32_MAX = 4294967295

REPORT_DIRECTORY = (
    Path(__file__).resolve().parent
    / "logs"
    / "hardware"
)


# ============================================================
# DATA MODEL
# ============================================================

@dataclass(frozen=True)
class BridgeStatus:

    elapsed_seconds: float

    mode: int
    link: int
    remote_armed: int

    sent: int
    acked: int
    lost: int

    rtt_ms: int

    applied_steering: int
    applied_throttle: int

    @property
    def outstanding(self):

        return (
            self.sent
            - self.acked
            - self.lost
        )

    @property
    def is_neutral(self):

        return (
            self.mode == 0
            and self.remote_armed == 0
            and self.applied_steering == 0
            and self.applied_throttle == 0
        )


# ============================================================
# STATUS PARSING
# ============================================================

def parse_status(line, elapsed_seconds):

    parts = line.strip().split(",")

    if len(parts) != 10:
        raise ValueError(
            "Expected 10 STAT fields"
        )

    if parts[0] != "STAT":
        raise ValueError(
            "Not a STAT message"
        )

    values = [
        int(value)
        for value in parts[1:]
    ]

    status = BridgeStatus(
        elapsed_seconds=float(elapsed_seconds),
        mode=values[0],
        link=values[1],
        remote_armed=values[2],
        sent=values[3],
        acked=values[4],
        lost=values[5],
        rtt_ms=values[6],
        applied_steering=values[7],
        applied_throttle=values[8],
    )

    if status.mode not in (0, 1, 2):
        raise ValueError("Invalid mode")

    if status.link not in (0, 1):
        raise ValueError("Invalid link state")

    if status.remote_armed not in (0, 1):
        raise ValueError("Invalid remote armed state")

    for counter in (
        status.sent,
        status.acked,
        status.lost,
        status.rtt_ms,
    ):

        if not 0 <= counter <= UINT32_MAX:
            raise ValueError(
                "Invalid unsigned counter"
            )

    if not -127 <= status.applied_steering <= 127:
        raise ValueError(
            "Invalid steering value"
        )

    if not -127 <= status.applied_throttle <= 127:
        raise ValueError(
            "Invalid throttle value"
        )

    if status.outstanding not in (0, 1):
        raise ValueError(
            "Inconsistent packet counters"
        )

    return status


# ============================================================
# STATISTICS
# ============================================================

def percentile(values, percent):

    if not values:
        return None

    ordered = sorted(values)

    index = (
        (len(ordered) - 1)
        * percent
        / 100.0
    )

    lower = math.floor(index)
    upper = math.ceil(index)

    if lower == upper:
        return float(ordered[lower])

    fraction = index - lower

    return (
        ordered[lower]
        + (
            ordered[upper] - ordered[lower]
        ) * fraction
    )


def calculate_metrics(samples):

    if len(samples) < 2:
        return {}

    first = samples[0]
    last = samples[-1]

    duration = (
        last.elapsed_seconds
        - first.elapsed_seconds
    )

    if duration <= 0:
        return {}

    sent = last.sent - first.sent
    acked = last.acked - first.acked
    lost = last.lost - first.lost

    resolved = acked + lost

    delivery_percent = (
        100.0 * acked / resolved
        if resolved > 0
        else 0.0
    )

    loss_percent = (
        100.0 * lost / resolved
        if resolved > 0
        else 0.0
    )

    # The firmware exposes only the latest RTT.
    # Sample it when the ACK counter has advanced.
    # This is not a complete per-packet RTT history.

    rtt_values = []

    gaps = []

    counter_resets = 0
    inconsistent_deltas = 0

    for previous, current in zip(
        samples,
        samples[1:]
    ):

        gaps.append(
            current.elapsed_seconds
            - previous.elapsed_seconds
        )

        ds = current.sent - previous.sent
        da = current.acked - previous.acked
        dl = current.lost - previous.lost

        if min(ds, da, dl) < 0:

            counter_resets += 1
            continue

        expected_change = (
            current.outstanding
            - previous.outstanding
        )

        if ds - da - dl != expected_change:
            inconsistent_deltas += 1

        if (
            da > 0
            and current.link == 1
        ):

            rtt_values.append(
                current.rtt_ms
            )

    unsafe_samples = sum(
        not sample.is_neutral
        for sample in samples
    )

    unhealthy_samples = sum(
        sample.link == 0
        for sample in samples
    )

    healthy_percent = (
        100.0
        * (
            len(samples)
            - unhealthy_samples
        )
        / len(samples)
    )

    return {
        "duration_seconds": duration,
        "status_samples": len(samples),
        "status_frequency_hz": (
            (len(samples) - 1)
            / duration
        ),
        "sent": sent,
        "acked": acked,
        "lost": lost,
        "resolved_packets": resolved,
        "initial_outstanding": first.outstanding,
        "final_outstanding": last.outstanding,
        "delivery_percent": delivery_percent,
        "loss_percent": loss_percent,
        "send_frequency_hz": sent / duration,
        "rtt_sample_count": len(rtt_values),
        "minimum_rtt_ms": (
            min(rtt_values)
            if rtt_values else None
        ),
        "average_rtt_ms": (
            statistics.mean(rtt_values)
            if rtt_values else None
        ),
        "median_rtt_ms": (
            statistics.median(rtt_values)
            if rtt_values else None
        ),
        "p95_rtt_ms": percentile(
            rtt_values,
            95
        ),
        "maximum_rtt_ms": (
            max(rtt_values)
            if rtt_values else None
        ),
        "maximum_status_gap_seconds": (
            max(gaps)
            if gaps else None
        ),
        "unsafe_status_samples": unsafe_samples,
        "unhealthy_status_samples": (
            unhealthy_samples
        ),
        "healthy_status_percent": (
            healthy_percent
        ),
        "counter_resets": counter_resets,
        "inconsistent_deltas": (
            inconsistent_deltas
        ),
        "final_neutral": last.is_neutral,
        "final_link_healthy": last.link == 1,
    }


# ============================================================
# ACCEPTANCE CHECKS
# ============================================================

def evaluate_checks(
    metrics,
    requested_duration,
    malformed_messages,
    startup_ok,
    clean_shutdown,
    errors,
    warmup_unsafe_samples,
):

    expected_samples = max(
        2,
        int(requested_duration * MIN_STATUS_HZ)
    )

    duration = metrics.get(
        "duration_seconds",
        0
    )

    average_rtt = metrics.get(
        "average_rtt_ms"
    )

    maximum_rtt = metrics.get(
        "maximum_rtt_ms"
    )

    maximum_gap = metrics.get(
        "maximum_status_gap_seconds"
    )

    # Allow one status-report interval at each
    # measurement boundary.

    duration_tolerance = 0.25

    checks = {

        "serial_startup": startup_ok,

        "completed_requested_duration": (
            duration >=
            requested_duration - duration_tolerance
        ),

        "minimum_status_samples": (
            metrics.get("status_samples", 0)
            >= expected_samples
        ),

        "status_frequency": (
            metrics.get(
                "status_frequency_hz", 0
            ) >= MIN_STATUS_HZ
        ),

        "packet_transmission_frequency": (
            MIN_SEND_HZ
            <= metrics.get(
                "send_frequency_hz", 0
            )
            <= MAX_SEND_HZ
        ),

        "packet_delivery_rate": (
            metrics.get(
                "delivery_percent", 0
            ) >= MIN_DELIVERY_PERCENT
        ),

        "packet_loss_rate": (
            metrics.get(
                "loss_percent", 100
            ) <= MAX_LOSS_PERCENT
        ),

        "acknowledgments_received": (
            metrics.get("acked", 0) > 0
        ),

        "average_sampled_rtt": (
            average_rtt is not None
            and average_rtt
            <= MAX_AVERAGE_RTT_MS
        ),

        "maximum_sampled_rtt": (
            maximum_rtt is not None
            and maximum_rtt
            <= ACK_TIMEOUT_MS
        ),

        "status_reporting_gaps": (
            maximum_gap is not None
            and maximum_gap
            <= MAX_STATUS_GAP_SECONDS
        ),

        "counter_monotonicity": (
            metrics.get(
                "counter_resets", 1
            ) == 0
        ),

        "counter_consistency": (
            metrics.get(
                "inconsistent_deltas", 1
            ) == 0
        ),

        "link_health": (
            metrics.get(
                "healthy_status_percent", 0
            ) >= 99.0
        ),

        "valid_status_messages": (
            malformed_messages == 0
        ),

        "no_unsafe_reported_commands": (
            metrics.get(
                "unsafe_status_samples", 1
            ) == 0
            and warmup_unsafe_samples == 0
        ),

        "final_neutral_state": (
            metrics.get(
                "final_neutral", False
            )
        ),

        "final_link_healthy": (
            metrics.get(
                "final_link_healthy", False
            )
        ),

        "no_unhandled_exceptions": (
            len(errors) == 0
        ),

        "clean_serial_shutdown": (
            clean_shutdown
        ),
    }

    return {
        name: bool(result)
        for name, result in checks.items()
    }


# ============================================================
# CSV AND JSON REPORTING
# ============================================================

def save_reports(
    samples,
    metrics,
    checks,
    settings,
    errors,
):

    REPORT_DIRECTORY.mkdir(
        parents=True,
        exist_ok=True
    )

    timestamp = datetime.now().strftime(
        "%Y%m%d_%H%M%S_%f"
    )

    csv_path = (
        REPORT_DIRECTORY
        / f"espnow_metrics_{timestamp}.csv"
    )

    json_path = (
        REPORT_DIRECTORY
        / f"espnow_report_{timestamp}.json"
    )

    fields = list(
        BridgeStatus.__dataclass_fields__
    )

    fields.append("outstanding")

    with csv_path.open(
        "w",
        newline="",
        encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fields
        )

        writer.writeheader()

        for sample in samples:

            row = asdict(sample)

            row["outstanding"] = (
                sample.outstanding
            )

            writer.writerow(row)

    passed = sum(checks.values())

    report = {
        "project": PROJECT,
        "phase": PHASE,
        "version": VERSION,
        "test_type": "espnow_neutral_bench",
        "timestamp": (
            datetime.now()
            .astimezone()
            .isoformat()
        ),
        "settings": settings,
        "metrics": metrics,
        "checks": checks,
        "errors": errors,
        "summary": {
            "checks": len(checks),
            "passed": passed,
            "failed": len(checks) - passed,
            "result": (
                "PASS"
                if all(checks.values())
                else "FAIL"
            ),
        },
        "limitations": [
            "Bench communication only.",
            "No ARM or DRIVE commands sent.",
            "No physical vehicle control verified.",
            "RTT statistics use sampled latest ACK latency.",
            "Safety observations are limited to reported states.",
            "Delivery rate uses resolved packet counter deltas.",
        ],
        "csv_file": str(csv_path),
    }

    with json_path.open(
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            report,
            file,
            indent=4,
            allow_nan=False
        )

    return csv_path, json_path


# ============================================================
# OUTPUT HELPERS
# ============================================================

def metric_text(value, decimals=3):

    if value is None:
        return "N/A"

    if isinstance(value, float):
        return f"{value:.{decimals}f}"

    return str(value)


def print_summary(
    metrics,
    checks,
    csv_path,
    json_path,
):

    print()
    print("=" * 65)
    print("ESP-NOW VERIFICATION SUMMARY")
    print("=" * 65)

    labels = (
        ("Duration", "duration_seconds", "s"),
        ("Status samples", "status_samples", ""),
        ("Status frequency", "status_frequency_hz", "Hz"),
        ("Packets transmitted", "sent", ""),
        ("Packets acknowledged", "acked", ""),
        ("Packets lost", "lost", ""),
        ("Packet delivery", "delivery_percent", "%"),
        ("Packet loss", "loss_percent", "%"),
        ("Transmission frequency", "send_frequency_hz", "Hz"),
        ("RTT samples", "rtt_sample_count", ""),
        ("Minimum RTT", "minimum_rtt_ms", "ms"),
        ("Average RTT", "average_rtt_ms", "ms"),
        ("Median RTT", "median_rtt_ms", "ms"),
        ("P95 RTT", "p95_rtt_ms", "ms"),
        ("Maximum RTT", "maximum_rtt_ms", "ms"),
        ("Healthy link samples", "healthy_status_percent", "%"),
        ("Unsafe reported samples", "unsafe_status_samples", ""),
        ("Counter resets", "counter_resets", ""),
    )

    for label, key, unit in labels:

        value = metric_text(
            metrics.get(key)
        )

        print(
            f"{label}: {value} {unit}".rstrip()
        )

    print("-" * 65)

    for name, result in checks.items():

        status = "PASS" if result else "FAIL"

        print(f"[{status}] {name}")

    passed = sum(checks.values())
    failed = len(checks) - passed

    print("-" * 65)

    print(f"Checks: {len(checks)}")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")

    print(
        "RESULT: "
        + ("PASS" if failed == 0 else "FAIL")
    )

    print("-" * 65)
    print(f"CSV metrics: {csv_path}")
    print(f"JSON report: {json_path}")
    print("=" * 65)


# ============================================================
# HARDWARE VERIFICATION
# ============================================================

def run_verification(port, duration):

    samples = []
    errors = []

    malformed_messages = 0
    warmup_unsafe_samples = 0

    startup_ok = False
    clean_shutdown = False

    connection = None

    print("=" * 65)
    print("KARTVISION AI - ESP-NOW VERIFICATION")
    print("=" * 65)
    print(f"Phase: {PHASE}")
    print(f"Version: {VERSION}")
    print("Mode: NEUTRAL BENCH ONLY")
    print(f"Bridge port: {port}")
    print(f"Baud rate: {BAUD_RATE}")
    print(f"Requested duration: {duration:.1f}s")
    print(f"Warm-up duration: {WARMUP_SECONDS:.1f}s")
    print("=" * 65)

    try:

        connection = serial.Serial(
            port=port,
            baudrate=BAUD_RATE,
            timeout=0.2,
            write_timeout=1.0,
        )

        print(f"[PASS] Opened {port}")

        # No serial commands are transmitted.
        # Opening the serial port may reset the ESP32.

        startup_deadline = (
            time.monotonic()
            + STARTUP_TIMEOUT
        )

        print(
            "Waiting for valid bridge status..."
        )

        while time.monotonic() < startup_deadline:

            raw = connection.readline()

            if not raw:
                continue

            line = raw.decode(
                "utf-8",
                errors="replace"
            ).strip()

            if not line.startswith("STAT,"):

                if line:
                    print(line)

                continue

            try:

                status = parse_status(
                    line,
                    0.0
                )

            except ValueError:

                malformed_messages += 1
                continue

            if not status.is_neutral:

                warmup_unsafe_samples += 1

                raise RuntimeError(
                    "Unexpected non-neutral startup"
                )

            if status.link == 1:

                startup_ok = True

                print(
                    "[PASS] Healthy bridge status received"
                )

                break

        if not startup_ok:

            raise RuntimeError(
                "No healthy bridge status within "
                "startup timeout"
            )

        print("Beginning warm-up...")

        warmup_deadline = (
            time.monotonic()
            + WARMUP_SECONDS
        )

        while time.monotonic() < warmup_deadline:

            raw = connection.readline()

            if not raw:
                continue

            line = raw.decode(
                "utf-8",
                errors="replace"
            ).strip()

            if not line.startswith("STAT,"):
                continue

            try:

                status = parse_status(
                    line,
                    0.0
                )

            except ValueError:

                malformed_messages += 1
                continue

            if not status.is_neutral:

                warmup_unsafe_samples += 1

                raise RuntimeError(
                    "Unexpected non-neutral warm-up state"
                )

        print("[PASS] Warm-up completed")
        print()
        print("Recording ESP-NOW metrics...")
        print("-" * 65)

        measurement_start = (
            time.monotonic()
        )

        deadline = (
            measurement_start
            + duration
        )

        next_update = 5.0

        while time.monotonic() < deadline:

            raw = connection.readline()

            now = time.monotonic()

            elapsed = (
                now - measurement_start
            )

            if raw:

                line = raw.decode(
                    "utf-8",
                    errors="replace"
                ).strip()

                if line.startswith("STAT,"):

                    try:

                        status = parse_status(
                            line,
                            elapsed
                        )

                    except ValueError:

                        malformed_messages += 1

                    else:

                        samples.append(status)

                        if not status.is_neutral:

                            raise RuntimeError(
                                "Unexpected non-neutral "
                                "measurement state"
                            )

                elif (
                    "BRIDGE READY" in line
                    or "POWERON_RESET" in line
                    or "rst:" in line
                ):

                    raise RuntimeError(
                        "Unexpected device restart: "
                        + line
                    )

            if elapsed >= next_update:

                if len(samples) >= 2:

                    current = calculate_metrics(
                        samples
                    )

                    if current:

                        print(
                            f"{elapsed:7.1f}s | "
                            f"Sent: {current['sent']:6d} | "
                            f"ACK: {current['acked']:6d} | "
                            f"Lost: {current['lost']:4d} | "
                            f"Delivery: "
                            f"{current['delivery_percent']:.3f}%"
                        )

                next_update += 5.0

    except KeyboardInterrupt:

        errors.append(
            "Verification interrupted by user"
        )

        print()
        print("[FAIL] Verification interrupted")

    except Exception as error:

        description = (
            f"{type(error).__name__}: {error}"
        )

        errors.append(description)

        print(f"[FAIL] {description}")

    finally:

        if connection is not None:

            try:

                connection.close()

                clean_shutdown = (
                    not connection.is_open
                )

            except Exception as error:

                errors.append(
                    f"Serial close failed: {error}"
                )

                clean_shutdown = False

    metrics = calculate_metrics(samples)

    checks = evaluate_checks(
        metrics=metrics,
        requested_duration=duration,
        malformed_messages=malformed_messages,
        startup_ok=startup_ok,
        clean_shutdown=clean_shutdown,
        errors=errors,
        warmup_unsafe_samples=warmup_unsafe_samples,
    )

    settings = {
        "port": port,
        "baud_rate": BAUD_RATE,
        "requested_duration": duration,
        "warmup_seconds": WARMUP_SECONDS,
        "malformed_messages": malformed_messages,
        "warmup_unsafe_samples": warmup_unsafe_samples,
        "minimum_delivery_percent": MIN_DELIVERY_PERCENT,
        "maximum_loss_percent": MAX_LOSS_PERCENT,
        "minimum_send_hz": MIN_SEND_HZ,
        "maximum_send_hz": MAX_SEND_HZ,
        "maximum_average_rtt_ms": MAX_AVERAGE_RTT_MS,
        "ack_timeout_ms": ACK_TIMEOUT_MS,
        "minimum_status_hz": MIN_STATUS_HZ,
        "maximum_status_gap_seconds": MAX_STATUS_GAP_SECONDS,
    }

    csv_path, json_path = save_reports(
        samples=samples,
        metrics=metrics,
        checks=checks,
        settings=settings,
        errors=errors,
    )

    print_summary(
        metrics,
        checks,
        csv_path,
        json_path,
    )

    return 0 if all(checks.values()) else 1


# ============================================================
# COMMAND LINE INTERFACE
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description=(
            "KartVision AI ESP-NOW neutral "
            "bench communication verifier"
        )
    )

    parser.add_argument(
        "--port",
        default=DEFAULT_PORT,
        help="ESP32 bridge serial port"
    )

    parser.add_argument(
        "--duration",
        type=float,
        default=DEFAULT_DURATION,
        help="Measurement duration in seconds"
    )

    args = parser.parse_args()

    if (
        not math.isfinite(args.duration)
        or args.duration < 10.0
    ):

        parser.error(
            "Duration must be at least 10 seconds"
        )

    return run_verification(
        port=args.port,
        duration=args.duration,
    )


if __name__ == "__main__":

    sys.exit(main())

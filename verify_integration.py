
"""
KartVision AI
Phase 4E.9.3.5 - Integration Verification

Read-only validation of the latest telemetry CSV.
"""

import csv
import math

from pathlib import Path
from datetime import datetime
from statistics import mean, median


LOG_DIR = Path(__file__).resolve().parent / "logs"

EXPECTED_COLUMNS = [
    "timestamp",
    "raw_x",
    "raw_y",
    "steering_pct",
    "throttle_pct",
    "steering_cmd",
    "throttle_cmd",
    "emergency_stop",
    "connected",
    "input_source"
]

TARGET_HZ = 10.0

results = []


def check(name, condition):

    passed = bool(condition)

    results.append((name, passed))

    status = "PASS" if passed else "FAIL"

    print(f"[{status}] {name}")


def main():

    files = list(
        LOG_DIR.glob("driving_*.csv")
    )

    if not files:

        raise SystemExit(
            "No telemetry recordings found."
        )

    latest = max(
        files,
        key=lambda file: file.stat().st_mtime
    )

    print("=" * 65)
    print("KARTVISION AI - INTEGRATION VERIFICATION")
    print("=" * 65)

    print(f"File: {latest.name}")
    print(f"Size: {latest.stat().st_size:,} bytes")

    with latest.open(
        "r",
        newline="",
        encoding="utf-8"
    ) as file:

        reader = csv.DictReader(file)

        columns = reader.fieldnames
        rows = list(reader)

    print(f"Samples: {len(rows):,}")
    print()

    check(
        "CSV schema matches expected 10 columns",
        columns == EXPECTED_COLUMNS
    )

    check(
        "Recording contains telemetry samples",
        len(rows) > 1
    )

    if columns != EXPECTED_COLUMNS or len(rows) < 2:

        raise SystemExit(
            "Cannot continue: invalid CSV structure."
        )

    # ======================================
    # VALIDATE DATA COMPLETENESS
    # ======================================

    complete = all(
        None not in row
        and all(
            row.get(column) not in (None, "")
            for column in EXPECTED_COLUMNS
        )
        for row in rows
    )

    check(
        "All telemetry rows are complete",
        complete
    )

    if not complete:

        raise SystemExit(
            "Cannot continue: incomplete telemetry."
        )

    # ======================================
    # VALIDATE NUMERIC FIELDS
    # ======================================

    numeric_columns = [
        "raw_x",
        "raw_y",
        "steering_pct",
        "throttle_pct",
        "steering_cmd",
        "throttle_cmd"
    ]

    try:

        numeric_valid = all(
            math.isfinite(float(row[column]))
            for row in rows
            for column in numeric_columns
        )

    except (ValueError, TypeError):

        numeric_valid = False

    check(
        "Numeric telemetry values are finite",
        numeric_valid
    )

    if not numeric_valid:

        raise SystemExit(
            "Cannot continue: invalid numeric data."
        )

    check(
        "Steering percentages remain within bounds",
        all(
            -100 <= float(row["steering_pct"]) <= 100
            for row in rows
        )
    )

    check(
        "Throttle percentages remain within bounds",
        all(
            -100 <= float(row["throttle_pct"]) <= 100
            for row in rows
        )
    )

    check(
        "Steering commands remain within bounds",
        all(
            -127 <= float(row["steering_cmd"]) <= 127
            for row in rows
        )
    )

    check(
        "Throttle commands remain within bounds",
        all(
            -127 <= float(row["throttle_cmd"]) <= 127
            for row in rows
        )
    )

    # ======================================
    # VALIDATE BOOLEAN FIELDS
    # ======================================

    check(
        "Safety and connection flags are valid",
        all(
            row["emergency_stop"] in ("True", "False")
            and row["connected"] in ("True", "False")
            for row in rows
        )
    )

    # ======================================
    # VALIDATE CONTROLLER SOURCE
    # ======================================

    sources = {
        row["input_source"]
        for row in rows
    }

    check(
        "Recording contains one valid input source",
        len(sources) == 1
        and sources.issubset({"xbox", "arduino"})
    )

    # ======================================
    # VALIDATE SAFETY OUTPUTS
    # ======================================

    stopped_rows = [
        row for row in rows
        if row["emergency_stop"] == "True"
    ]

    disconnected_rows = [
        row for row in rows
        if row["connected"] == "False"
    ]

    check(
        "Emergency-stop samples exist",
        len(stopped_rows) > 0
    )

    check(
        "Emergency-stop commands are zero",
        len(stopped_rows) > 0
        and all(
            float(row["steering_cmd"]) == 0
            and float(row["throttle_cmd"]) == 0
            for row in stopped_rows
        )
    )

    check(
        "Disconnected samples exist",
        len(disconnected_rows) > 0
    )

    check(
        "Disconnected commands are zero",
        len(disconnected_rows) > 0
        and all(
            float(row["steering_cmd"]) == 0
            and float(row["throttle_cmd"]) == 0
            for row in disconnected_rows
        )
    )

    # ======================================
    # VALIDATE MOVEMENT COVERAGE
    # ======================================

    steering_values = [
        float(row["steering_cmd"])
        for row in rows
    ]

    throttle_values = [
        float(row["throttle_cmd"])
        for row in rows
    ]

    check(
        "Left steering was recorded",
        min(steering_values) < 0
    )

    check(
        "Right steering was recorded",
        max(steering_values) > 0
    )

    check(
        "Forward throttle was recorded",
        max(throttle_values) > 0
    )

    check(
        "Reverse throttle was recorded",
        min(throttle_values) < 0
    )

    # ======================================
    # VALIDATE FINAL SHUTDOWN SAMPLE
    # ======================================

    final = rows[-1]

    check(
        "Final shutdown sample is safe",
        float(final["steering_pct"]) == 0
        and float(final["throttle_pct"]) == 0
        and float(final["steering_cmd"]) == 0
        and float(final["throttle_cmd"]) == 0
        and final["emergency_stop"] == "True"
        and final["connected"] == "False"
    )

    # ======================================
    # ANALYZE TELEMETRY TIMING
    # ======================================

    # Exclude the final shutdown sample.
    # It is not part of the 10 Hz scheduler.

    regular_rows = rows[:-1]

    try:

        timestamps = [
            datetime.fromisoformat(row["timestamp"])
            for row in regular_rows
        ]

    except ValueError:

        check("Timestamps are valid", False)

        raise SystemExit(
            "Invalid timestamp format."
        )

    check("Timestamps are valid", True)

    intervals = [
        (current - previous).total_seconds()
        for previous, current in zip(
            timestamps,
            timestamps[1:]
        )
    ]

    check(
        "Regular sample timestamps increase",
        bool(intervals)
        and all(interval > 0 for interval in intervals)
    )

    print()
    print("-" * 65)
    print("TELEMETRY PERFORMANCE")
    print("-" * 65)

    if intervals and sum(intervals) > 0:

        duration = sum(intervals)

        sampling_rate = (
            len(intervals) / duration
        )

        delayed_intervals = sum(
            interval > 0.15
            for interval in intervals
        )

        print(
            f"Recorded duration: {duration:.2f} seconds"
        )

        print(
            f"Average sampling rate: {sampling_rate:.2f} Hz"
        )

        print(
            f"Mean interval: {mean(intervals)*1000:.2f} ms"
        )

        print(
            f"Median interval: {median(intervals)*1000:.2f} ms"
        )

        print(
            f"Minimum interval: {min(intervals)*1000:.2f} ms"
        )

        print(
            f"Maximum interval: {max(intervals)*1000:.2f} ms"
        )

        print(
            f"Intervals above 150 ms: {delayed_intervals}"
        )

        check(
            "Average sampling rate within 5% of target",
            TARGET_HZ * 0.95
            <= sampling_rate
            <= TARGET_HZ * 1.05
        )

    else:

        check(
            "Average sampling rate within 5% of target",
            False
        )

    # ======================================
    # FINAL VERIFICATION SUMMARY
    # ======================================

    passed = sum(
        result for _, result in results
    )

    failed = len(results) - passed

    print()
    print("=" * 65)
    print("INTEGRATION TEST SUMMARY")
    print("=" * 65)

    print(f"Checks: {len(results)}")
    print(f"Passed: {passed}")
    print(f"Failed: {failed}")

    if failed == 0:

        print("RESULT: ALL INTEGRATION CHECKS PASSED")

    else:

        print("RESULT: INTEGRATION CHECKS FAILED")

        for name, result in results:

            if not result:
                print(f" - {name}")

    print("=" * 65)

    return 0 if failed == 0 else 1


if __name__ == "__main__":

    raise SystemExit(main())

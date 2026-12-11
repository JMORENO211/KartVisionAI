
# KartVision AI — Dashboard Verification Report

**Release:** v0.4.5  
**Developer:** Jonathan Moreno  
**Acceptance date:** December 11, 2026

## Executive Summary

The enhanced dashboard completed software verification, integration testing, extended endurance simulation, chart sampling correction, and final acceptance.

The documented results establish readiness for the dashboard software release.

## Verification Results

| Category | Result |
|---|---|
| Regression baseline | At least 167 tests passed |
| Integration verification | 22/22 passed |
| Endurance verification | 14/14 passed |
| Final acceptance verification | 29/29 passed |
| Manual visual acceptance | Operator confirmed |

## Live Chart Sampling Defect

During preliminary final acceptance, the chart retained only 151 of 300 offered samples when timestamps alternated between 90 ms and 110 ms intervals.

The root cause was a redundant sampling limiter in LiveCharts.update(), which rejected valid samples received less than 100 ms after the preceding accepted sample.

The correction removed the minimum interval restriction while retaining duplicate rejection, timestamp validation, time-based expiration and maximum capacity enforcement.

| Measurement | Before | After |
|---|---:|---:|
| Jittered synthetic samples retained | 151 | 300 |
| Jittered sample retention | 50.33% | 100% |
| Maximum endurance chart samples | 172 | 300 |

## Corrected Endurance Results

| Metric | Result |
|---|---:|
| Actual duration | 1,800.004 seconds |
| Average FPS | 61.359 |
| Average telemetry frequency | 9.9978 Hz |
| Expected samples | 18,000 |
| Recorded samples | 17,996 |
| Sample attainment | 99.978% |
| Missed samples | 4 |
| Mean rendering latency | 8.186 ms |
| Rolling P95 rendering latency | 8.744 ms |
| Peak sampled process memory | 49.875 MiB |
| RSS growth after warm-up | 0.965 MiB |
| Python allocation growth | 0.126 MiB |
| Maximum chart samples | 300 |
| Simulated fault transitions | 156 |
| Unsafe simulated commands | 0 |
| Unhandled exceptions | 0 |

## Acceptance Thresholds

| Metric | Threshold | Result |
|---|---:|---|
| Telemetry frequency | At least 9.5 Hz | PASS |
| Sample attainment | At least 95% | PASS |
| Average FPS | At least 55 | PASS |
| Rolling P95 latency | At most 25 ms | PASS |
| RSS growth | At most 50 MiB | PASS |
| Python allocation growth | At most 10 MiB | PASS |
| Chart capacity | At most 300 samples | PASS |
| Synthetic chart retention | At least 95% | PASS |
| Unhandled exceptions | Zero | PASS |
| Unsafe simulated commands | Zero | PASS |

## Evidence References

Feature branch checkpoint:

cc5a5b0 — Phase 4E.9.5.1 - Correct chart sampling and complete dashboard acceptance

Endurance evidence:

- stability_report_20261211_094836_519537.json
- stability_metrics_20261211_094836_519537.csv

Final acceptance evidence:

- logs/acceptance/20261211_102440_499697/acceptance_report.json
- logs/acceptance/20261211_102440_499697/acceptance_report.md

The endurance and acceptance evidence was generated in the Windows development environment.

## Evidence Limitations

- The verification categories contain overlapping checks.
- The endurance test used simulated input rather than physical driving.
- Memory measurements represent sampled process usage.
- Rolling P95 does not represent the entire endurance run.
- Manual visual acceptance is operator-attested.
- Physical safety certification is outside the scope of this release.

## Conclusion

The enhanced dashboard passed its documented software acceptance requirements. The corrected chart subsystem preserves valid scheduled telemetry during ordinary timing jitter and operates within the specified rendering, memory and storage thresholds.

The dashboard is approved for the v0.4.5 software release, subject to final repository and release verification.

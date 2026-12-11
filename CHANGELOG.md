
# Changelog

All notable changes to KartVision AI are documented in this file.

## [0.4.5] — 2026-12-11

### Added

- Enhanced 1600 × 900 Pygame dashboard.
- Real-time steering and throttle telemetry charts.
- Bounded 30-second chart history.
- Session statistics and operational analytics.
- Hardware connection and controller status visualization.
- Safety state and emergency stop visualization.
- Telemetry recording filename and path display.
- Hardware-independent dashboard simulation.
- Dashboard unit tests.
- Dashboard integration and edge-case tests.
- Dedicated live chart regression tests.
- Extended stability and endurance verification.
- JSON and Markdown acceptance report generation.

### Changed

- Extended controller integration with dashboard state.
- Improved telemetry scheduling and performance monitoring.
- Consolidated dashboard visualization into modular components.
- Established a 167-test regression baseline.
- Separated visualization responsibilities from safety enforcement.

### Fixed

- Pygame font initialization in the acceptance verifier.
- Live chart verification method indentation.
- Redundant chart sampling rate limiter rejecting legitimate telemetry.
- Sample retention during ordinary scheduler timing jitter.
- Duplicate timestamp handling while preserving monotonic timestamp validation.

### Verification

- Regression baseline: 167 tests.
- Integration verification: 22/22 checks passed.
- Endurance verification: 14/14 checks passed.
- Final dashboard acceptance: 29/29 checks passed.
- Exact-rate chart sampling: 300/300 samples retained.
- Jittered chart sampling: 300/300 samples retained.

### Performance

The corrected dashboard completed a 30-minute windowed endurance simulation with:

- 61.359 average FPS.
- 9.9978 Hz telemetry sampling.
- 17,996 of 18,000 expected samples.
- 99.978% sample attainment.
- 300-sample maximum chart utilization.
- 8.744 ms rolling P95 rendering latency.
- 0.965 MiB process memory growth after warm-up.
- Zero unhandled exceptions.
- Zero unsafe simulated commands.

### Known Limitations

This release establishes dashboard software readiness. Physical safety, wireless kart communication and autonomous navigation require independent verification.

## Previous Releases

Retain the existing release history below this entry.


# KartVision AI — Enhanced Dashboard Architecture

**Version:** 0.4.5  
**Author:** Jonathan Moreno  
**Phase:** 4E.9.6

## 1. Purpose

The enhanced dashboard provides real-time visualization of controller input, command output, safety conditions, telemetry recording, and session statistics.

Its primary purpose is operational monitoring and debugging during the development of the KartVision AI platform.

## 2. Component Architecture

| Module | Responsibility |
|---|---|
| controller.py | Application orchestration and controller processing |
| safety.py | Safety state and command inhibition |
| telemetry.py | Telemetry recording |
| dashboard.py | Dashboard rendering |
| dashboard_config.py | Visual configuration and timing parameters |
| dashboard_state.py | Dashboard-facing operational state |
| live_charts.py | Bounded telemetry history and chart rendering |
| session_stats.py | Session analytics and event counters |
| dashboard_demo.py | Hardware-independent simulation |

## 3. Dashboard Configuration

- Resolution: 1600 × 900 pixels.
- Rendering target: 60 FPS.
- Telemetry target: 10 Hz.
- Chart history: 30 seconds.
- Maximum chart capacity: 300 samples.

## 4. Sampling Architecture

The telemetry scheduler provides samples to the chart subsystem.

The chart accepts valid telemetry samples with strictly increasing timestamps. Duplicate timestamps are rejected, and out-of-order timestamps raise a validation error.

The chart no longer applies a redundant 100 ms sampling limiter.

This design prevents ordinary scheduler jitter from causing unnecessary loss of valid visualization samples.

Chart history is bounded by both the configured sample capacity and the time window.

## 5. Memory Management

Live chart data is maintained in a bounded deque.

Expired telemetry samples are removed from the history window. The chart does not retain the entire driving session in memory.

Session statistics maintain aggregate counters and measurements independently of the rolling visualization history.

## 6. Safety Separation

The dashboard displays safety status and received command values.

It does not independently enforce the physical movement of the kart.

Safety enforcement remains the responsibility of the application's safety and communication components.

Physical disconnection behavior, emergency stop delivery and hardware fail-safe operation require separate controlled verification.

## 7. Verification Architecture

The project uses several complementary verification layers:

1. Unit testing with Python unittest.
2. Dashboard component integration testing.
3. Telemetry CSV integration verification.
4. Extended simulation endurance verification.
5. Final acceptance reporting.
6. Operator-attested visual inspection.

## 8. Architectural Benefits

- Modular responsibility separation.
- Hardware-independent dashboard testing.
- Bounded visualization storage.
- Improved telemetry observability.
- Tolerance of normal timing jitter.
- Reproducible software verification.
- Foundation for future AI and computer vision instrumentation.

## 9. Future Integration

The enhanced dashboard establishes monitoring infrastructure for future camera processing, inference latency measurement, computer vision diagnostics and AI-assisted driving experiments.

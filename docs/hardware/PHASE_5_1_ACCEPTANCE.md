# KartVision AI - Phase 5.1 Acceptance Report

Author: Jonathan Moreno
Version: 0.5.0-dev
Scope: Isolated ESP32 Hardware Bench Verification

## 1. Objective

Establish a reliable hardware communication
foundation before integrating the ESP32 transport
layer with the KartVision AI dashboard.

## 2. Initial Communication Results

| Metric | Result |
|---|---|
| Packets attempted | 5821 |
| Acknowledged | 5817 |
| Lost | 4 |
| Delivery | 99.931% |
| Latest RTT | 8 ms |
| Maximum observed sampled RTT | 31 ms |

## 3. Firmware Restoration Results

| Metric | Result |
|---|---|
| Attempted packets | 2874 |
| Acknowledged | 2873 |
| Lost | 0 |
| Outstanding | 1 |
| Resolved packet delivery | 100% |
| Latest RTT | 5 ms |
| Maximum observed sampled RTT | 20 ms |

## 4. Reset Regression Results

| Test | Session | ACK | Lost | Avg RTT | Max RTT |
|---|---|---|---|---|---|
| Reset 1 | 28CDCBCA | 1072 | 0 | 5.96 ms | 38 ms |
| Reset 2 | E3C3EB30 | 713 | 0 | 7.14 ms | 23 ms |
| Reset 3 | 36E2BB11 | 947 | 0 | 6.45 ms | 25 ms |

Three consecutive restarts completed successfully.

## 5. Host Watchdog

- Status records analyzed: 998
- Simulated arming cycles: 3
- Successful automatic disarming cycles: 3
- Lost packets: 0
- Unexpected nonzero reported axes: 0

Result: PASS - observed bench behavior.

Exact timeout measurement remains pending.

## 6. Independent Gateway Watchdog

| Check | Result |
|---|---|
| Simulated arming confirmed | PASS |
| Bridge disconnection detected | PASS |
| Gateway watchdog triggered | PASS |
| Gateway neutral state | PASS |

Checks: 4
Passed: 4
Failed: 0

Result: PASS

## 7. Automated Verification

| Verification | Status |
|---|---|
| Full Python regression suite | Pending evidence |
| Automated ESP-NOW baseline | User confirmed |
| Five-minute communication test | User confirmed |
| Failsafe parser unit tests | Pending evidence |
| Automated failsafe acceptance | Pending evidence |
| Final neutral shutdown | Pending final acceptance |

## 8. Known Limitations

- Physical vehicle control remains unverified.
- Exact watchdog timing remains unverified.
- RTT statistics are sampled rather than per-packet.
- Wireless communication is unencrypted.
- Stale remote state must be treated as unknown.
- Automated test causality and timing require review.

## 9. Final Acceptance Criteria

- Both ESP32 boards initialize successfully.
- Wireless communication automatically recovers.
- Resolved packet delivery is at least 99%.
- Average sampled RTT does not exceed 10 ms.
- No unexpected nonzero reported axes.
- Independent gateway watchdog verified.
- Host watchdog verified.
- All automated failsafe checks pass.
- All regression unit tests pass.
- Final neutral state confirmed.
- Git working tree clean.

## 10. Final Status

CONDITIONAL - PENDING FINAL AUTOMATED TEST EVIDENCE

Phase 5.1 may be closed for bench communication
development once outstanding evidence is reviewed.

This acceptance does not authorize physical
vehicle operation.

## 11. Next Phase

Phase 5.2 - Python Hardware Transport Layer

The next phase will implement a reusable serial
transport, a hardware status parser, connection
health monitoring, a safety state interface and
hardware-independent unit tests.
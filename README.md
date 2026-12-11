
# KartVision AI

## AI-Powered Robotic Kart Control and Telemetry Platform

**Version:** 0.4.5  
**Development phase:** Phase 4E — Enhanced Dashboard  
**Platform:** Windows PC  
**Developer:** Jonathan Moreno  
**Project type:** Artificial Intelligence and Machine Learning Capstone

## Project Overview

KartVision AI is a modular robotic kart research and development platform designed to explore artificial intelligence, computer vision, controller integration, hardware communication, telemetry collection, and autonomous navigation.

The project establishes a foundation for future AI-assisted driving through controlled manual input, safety monitoring, telemetry analytics, and real-time visualization.

The current release focuses on the enhanced dashboard and telemetry monitoring subsystem.

## Current Release — v0.4.5

### Enhanced Dashboard and Telemetry Monitoring

- 1600 × 900 Pygame dashboard.
- Xbox and Arduino input-source visualization.
- Real-time steering and throttle indicators.
- Live telemetry charts.
- Thirty-second rolling chart history.
- Maximum capacity of 300 chart samples.
- Session statistics and operational analytics.
- Emergency stop and connection status indicators.
- Telemetry recording filename and path display.
- Deadline-based telemetry scheduling.
- Scheduler jitter-tolerant live chart sampling.
- Automated regression and integration verification.
- Extended endurance verification.
- Final acceptance report generation.

## System Architecture

The system is divided into input, safety, command generation, telemetry, visualization, and verification components.

The dashboard operates as a visualization layer. It does not replace the application's safety controller or enforce physical hardware safety.

## Development Environment

### Validated Development Hardware

- AMD Ryzen 7 7800X3D
- NVIDIA GeForce RTX 4090 with 24 GB VRAM
- 64 GB system memory
- ASUS ProArt X670E-CREATOR motherboard
- Windows development environment

### Project Hardware

- Xbox controller
- ELEGOO Arduino UNO R3
- Dual ESP32 development boards for communication experiments
- Mario Kart Live: Home Circuit kart

Physical kart and wireless communication validation are separate from dashboard software acceptance.

### Software Environment

- Python 3.15.2
- Pygame CE 2.5.8
- SDL 2.32.10
- PySerial
- psutil
- Visual Studio Code
- Git and GitHub

The RTX 4090 is intended for future AI and computer vision development. The dashboard itself does not require that GPU.

## Installation

Clone the repository:

```bash
git clone https://github.com/JMORENO211/KartVisionAI.git
cd KartVisionAI
```

Install dashboard and verification dependencies:

```bash
py -m pip install pygame-ce pyserial psutil
```

Additional project components may have their own dependency requirements.

## Dashboard Simulation

Launch the hardware-independent dashboard simulation:

```bash
py src/dashboard_demo.py
```

### Simulation Controls

| Key | Function |
|---|---|
| A | Arm simulation |
| B or Space | Simulated emergency stop |
| D | Disconnect or reconnect |
| I | Switch simulated input source |
| R | Reset simulated session |
| Esc | Exit simulation |

## Automated Verification

Run the regression suite:

```bash
py -m unittest discover -s tests -v
```

Run telemetry integration verification:

```bash
py verify_integration.py
```

The integration verifier requires an appropriate recorded telemetry CSV.

Run a short stability test:

```bash
py verify_stability.py --minutes 1
```

Run the full endurance test:

```bash
py verify_stability.py --minutes 30
```

Run final acceptance verification:

```bash
py verify_acceptance.py --stability-report PATH_TO_ENDURANCE_REPORT
```

Confirm manual visual acceptance only after completing the documented checklist.

## Verified Performance

The corrected enhanced dashboard completed a 30-minute windowed simulation endurance test.

| Metric | Recorded Result |
|---|---:|
| Duration | 1,800.004 seconds |
| Average FPS | 61.359 |
| Target telemetry frequency | 10 Hz |
| Measured telemetry frequency | 9.9978 Hz |
| Expected telemetry samples | 18,000 |
| Actual telemetry samples | 17,996 |
| Sample attainment | 99.978% |
| Missed samples | 4 |
| Average rendering latency | 8.186 ms |
| Rolling P95 rendering latency | 8.744 ms |
| Peak sampled process memory | 49.875 MiB |
| RSS growth after warm-up | 0.965 MiB |
| Python allocation growth | 0.126 MiB |
| Maximum chart samples | 300 |
| Simulated fault transitions | 156 |
| Unsafe simulated commands | 0 |
| Unhandled exceptions | 0 |

## Verification Summary

- Automated regression baseline: 167 tests.
- Telemetry integration verification: 22 of 22 checks passed.
- Endurance stability verification: 14 of 14 checks passed.
- Final dashboard acceptance: 29 of 29 checks passed.

These verification categories contain overlapping evidence and should not be interpreted as independent coverage percentages.

## Known Limitations

- Autonomous navigation is not certified or complete.
- Dashboard endurance tests use simulated controller input.
- Physical kart communication requires separate verification.
- Simulated safety results do not establish physical safety.
- Rolling P95 latency represents the verifier's recent measurement window.
- Peak process memory is sampled periodically.
- Performance measurements represent the documented development environment.

## Future Development

- Continued wireless hardware communication verification.
- Camera and video acquisition.
- Computer vision processing.
- Track and obstacle detection.
- AI-assisted driving experimentation.
- Autonomous navigation research.
- Model training and evaluation.

## Author

Jonathan Moreno

Artificial Intelligence and Machine Learning Capstone Project


# KartVision AI

## Project Overview

KartVision AI is an artificial intelligence capstone
project focused on autonomous miniature vehicle
navigation using Nintendo Mario Kart Live: Home Circuit.

The system combines computer vision, machine learning,
embedded hardware, real-time telemetry, and autonomous
vehicle control.

## Hardware

- Windows desktop PC
- NVIDIA RTX 4090 24GB
- ASUS ProArt X670E-CREATOR
- ELEGOO Arduino UNO R3
- Analog joystick
- Nintendo Mario Kart Live
- Dual ESP32 boards (planned)

## Software

- Python
- Arduino IDE
- Visual Studio Code
- PySerial
- Pygame Community Edition
- Pandas
- NumPy
- Matplotlib
- OpenCV (planned)
- PyTorch (planned)

## Development Roadmap

- [x] Phase 1: Hardware and Python integration
- [x] Phase 2: Graphical driving controller
- [x] Phase 3: Telemetry and command processing
- [ ] Phase 4: Dual ESP32 communication
- [ ] Phase 5: Mario Kart manual driving
- [ ] Phase 6: Live camera and computer vision
- [ ] Phase 7: AI model training
- [ ] Phase 8: Autonomous navigation
- [ ] Phase 9: Performance analytics dashboard

## Installation

Install Python dependencies:

    python -m pip install -r requirements.txt

## Usage

Test joystick communication:

    python src/joystick_test.py

Launch the graphical controller:

    python src/controller.py

Analyze recorded driving telemetry:

    python src/analytics.py

## Current Status

Phase 3 completed and tested.

The system supports manual joystick input, graphical
visualization, software emergency stop, standardized
vehicle commands, and CSV telemetry recording.

Physical vehicle communication is pending.

## Academic Purpose

Artificial Intelligence and Machine Learning
Capstone Project.

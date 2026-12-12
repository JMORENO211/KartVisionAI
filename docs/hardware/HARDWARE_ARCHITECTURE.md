# KartVision AI - Hardware Architecture

Version: 0.5.0-dev
Phase: 5.1
Author: Jonathan Moreno
Project: KartVision AI Capstone

## 1. Development Environment

- Operating system: Windows
- CPU: AMD Ryzen 7 7800X3D
- GPU: NVIDIA RTX 4090 24 GB
- RAM: 64 GB
- Development IDE: Visual Studio Code
- Embedded IDE: Arduino IDE
- Stable dashboard version: v0.4.5

## 2. Hardware Inventory

| Device | Role | Port |
|---|---|---|
| Windows workstation | Host and AI processing | USB |
| Xbox controller | Primary manual input | USB/Bluetooth |
| Arduino UNO R3 | Optional joystick input | COM5 |
| ESP32 Gateway | Remote command receiver | COM6 |
| ESP32 Bridge | Host communication bridge | COM7 |
| Mario Kart Live vehicle | Future physical integration | Pending |

## 3. ESP32 Configuration

### Bridge

- Port: COM7
- Station MAC: F4:65:0B:C5:23:7C
- Firmware: esp32_bridge_v030
- Baud rate: 115200
- Wireless channel: 6
- Mode: Wi-Fi STA
- Startup state: STOP

### Gateway

- Port: COM6
- Station MAC: 4C:C3:82:09:99:5C
- Firmware: esp32_gateway_v030
- Baud rate: 115200
- Wireless channel: 6
- Mode: Wi-Fi STA
- Startup state: DISARMED

## 4. Communication Architecture

Xbox Controller
    |
    v
Windows Host / KartVision AI
    |
    | USB Serial
    v
ESP32 Bridge
    |
    | ESP-NOW
    v
ESP32 Gateway
    |
    v
Simulated Control State

Application acknowledgments are returned from the
gateway to the bridge.

Physical vehicle communication is not implemented
or verified by this architecture.

## 5. Safety Mechanisms

- Explicit neutral arming
- Latched STOP state
- Host communication watchdog
- Application acknowledgment timeout
- Independent gateway watchdog
- Command range validation
- Session identification
- Sequence validation
- Neutral startup
- Neutral recovery following communication loss

## 6. Configured Timing

| Parameter | Value |
|---|---|
| Transmission interval | 20 ms |
| Target command frequency | 50 Hz |
| ACK timeout | 60 ms |
| Host watchdog | 250 ms |
| Gateway watchdog | 250 ms |
| Status reporting interval | 100 ms |

These values represent firmware configuration,
not independently measured worst-case response times.

## 7. Firmware Startup Correction

During Phase 5.1.6, the bridge intermittently failed
to produce application output following reset.

The basic Arduino runtime and ESP-NOW diagnostics
completed successfully.

The bridge initialization sequence was modified to:

1. Initialize USB serial.
2. Establish the neutral local state.
3. Initialize the wireless subsystem.
4. Generate a session identifier.
5. Initialize host timing.
6. Enable the main communication loop.

Three consecutive reset tests subsequently passed.

The precise original root cause remains unconfirmed.

## 8. Current Limitations

- ESP-NOW encryption is disabled.
- Physical motor control is not implemented.
- Watchdog timing requires additional instrumentation.
- Status reports do not capture every intermediate state.
- Session replay protection requires further development.
- Physical kart connectivity remains under investigation.

## 9. Acceptance Scope

This architecture is accepted only for isolated
development-board bench testing.

It is not authorization to operate a physical vehicle.
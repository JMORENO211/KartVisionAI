
"""
KartVision AI
Phase 5 - Independent Hardware Service Dashboard
Dashboard v0.4.5 / hardware service v0.5.4

Features:
- Xbox and Arduino controller support
- Shared safety controller
- Safety-state classification
- Live dashboard visualization
- Hardware connection indicators
- Deadline-based telemetry sampling
- Live steering and throttle charts
- Session analytics
- Active telemetry filename and path
- Safe shutdown

Bench mode only.
No physical vehicle transmission.
"""

import argparse
import math
import multiprocessing
import time
import re


from dashboard_config import (
    SCREEN_WIDTH,
    SCREEN_HEIGHT,
    FPS,
    TELEMETRY_HZ,
    MODE_MANUAL
)


# ==========================================
# CONFIGURATION
# ==========================================

BAUD_RATE = 115200
DEAD_ZONE = 40
TIMEOUT = 0.5

LOG_INTERVAL = 1.0 / TELEMETRY_HZ

CENTER_X = 512
CENTER_Y = 512

INVERT_X = False
INVERT_Y = False

STEERING_AXIS = 0
LEFT_TRIGGER = 4
RIGHT_TRIGGER = 5

ARM_BUTTON = 0
STOP_BUTTON = 1

SERIAL_PATTERN = re.compile(
    r"X:\s*(\d+)\s*\|\s*Y:\s*(\d+)"
    r"\s*\|\s*Button:\s*(PRESSED|RELEASED)"
)


# ==========================================
# COMMAND LINE ARGUMENTS
# ==========================================

def parse_args():

    parser = argparse.ArgumentParser(
        description="KartVision AI Controller"
    )

    parser.add_argument(
        "--input",
        choices=["xbox", "arduino"],
        default="xbox"
    )

    parser.add_argument(
        "--port",
        default="COM5"
    )
    parser.add_argument(
        "--hardware",
        action="store_true",
        help="Enable live ESP32 STOP-only hardware monitoring"
    )
    return parser.parse_args()


# ==========================================
# NORMALIZE ARDUINO INPUT
# ==========================================

def normalize(value, center=512, invert=False):

    offset = value - center

    if abs(offset) <= DEAD_ZONE:
        return 0

    if offset > 0:

        maximum = 1023 - center - DEAD_ZONE
        adjusted = offset - DEAD_ZONE

    else:

        maximum = center - DEAD_ZONE
        adjusted = offset + DEAD_ZONE

    result = round(
        adjusted / maximum * 100
    )

    result = max(
        -100,
        min(100, result)
    )

    if invert:
        result = -result

    return result


def update_hardware_frame(hardware, state, safety, *, connected,
                          reset_requested=False, stop_requested=False,
                          button_pressed=False, running=True):
    """Keep all UI-side outputs neutral and send only STOP-safe IPC."""
    # Establish the local safe state before touching IPC.
    if not running:
        reason = "SHUTDOWN"
    elif stop_requested or button_pressed:
        reason = "EMERGENCY_STOP"
    elif not connected:
        reason = "DISCONNECTED"
    else:
        reason = "BENCH_ONLY"
    safety.stop(reason)

    # Intentionally omit controller axes: the independent worker may
    # only receive STOP/heartbeat/status/shutdown operations.
    hardware.update(
        steering=0, throttle=0,
        input_connected=connected,
        reset_requested=reset_requested,
        stop_requested=stop_requested,
        button_pressed=button_pressed,
        running=running,
    )
    status = hardware.snapshot()
    if status.error or status.service_state.value == "FAULT":
        reason = "HARDWARE_FAULT"
        safety.stop(reason)
    # A stale UI sample is unavailable, not automatically a worker fault.
    # The service continues its STOP watchdog independently of rendering.
    state.update_hardware(status, stop_reason=reason)
    return 0, 0


def print_hardware_status(label, status):
    print(f"\n{label}")
    print("-" * 60)
    print(f"Service: {status.service_state.value}")
    print(f"Connection: {status.connection_state.value}")
    print(f"Serial connected: {status.serial_connected}")
    print(f"Link healthy: {status.link_healthy}")
    print(f"Confirmed stopped: {status.confirmed_stopped}")
    print(f"Remote armed: {status.remote_armed}")
    print(f"Status age: {status.status_age_seconds}")
    print(f"Commands sent: {status.commands_sent}")
    print(f"Status messages: {status.status_messages_received}")
    print(f"Malformed messages: {status.malformed_messages}")
    print(f"Unexpected restarts: {status.unexpected_restarts}")
    print(f"Clean shutdown: {status.clean_shutdown}")
    print(f"Final neutral confirmed: {status.final_neutral_confirmed}")
    print(f"Hardware service error: {status.error}")


def shutdown_hardware(hardware):
    """Verify the dedicated terminal result; never treat process exit as STOP."""
    print("\nShutting down independent ESP32 hardware service...")
    try:
        hardware.emergency_stop()
        print_hardware_status("PRE-SHUTDOWN HARDWARE STATUS", hardware.snapshot())
    except Exception as error:
        print(f"Pre-shutdown diagnostic error: {error}")

    try:
        # Use the client's full configured shutdown budget (worker + margin).
        confirmed = hardware.disconnect()
        after = hardware.snapshot()
        print_hardware_status("POST-SHUTDOWN HARDWARE STATUS", after)
        confirmed = bool(
            confirmed
            and not hardware.running
            and not hardware.last_error
            and after.service_state.value == "STOPPED"
            and after.connection_state.value == "DISCONNECTED"
            and not after.serial_connected
            and after.clean_shutdown
            and after.final_neutral_confirmed
            and not after.armed
            and after.emergency_stop
            and not after.drive_enabled
        )
    except Exception as error:
        print(f"ESP32 shutdown error: {error}")
        confirmed = False

    print("ESP32 shutdown: CONFIRMED" if confirmed else "ESP32 shutdown: NOT CONFIRMED")
    return confirmed


# ==========================================
# MAIN APPLICATION
# ==========================================

def main():

    args = parse_args()

    # Windows spawn re-imports this file in the hardware process.
    # GUI, joystick and application imports belong exclusively in main().
    import pygame
    import serial
    from telemetry import TelemetryLogger
    from commands import create_command
    from xbox_controller import steering_command, trigger_value
    from safety import SafetyController
    from dashboard import Dashboard
    from dashboard_state import DashboardState
    from live_charts import LiveCharts
    from session_stats import SessionStats

    input_source = args.input
    port = args.port

    hardware_enabled = args.hardware

    safety = SafetyController()

    arduino = None
    xbox = None
    logger = None
    hardware = None
    hardware_shutdown_confirmed = None

    state = None

    xbox_id = None
    previous_arm = True

    raw_x = (
        CENTER_X
        if input_source == "arduino"
        else 0
    )

    raw_y = (
        CENTER_Y
        if input_source == "arduino"
        else 0
    )

    x = 0
    y = 0

    steering = 0
    throttle = 0

    connected = False
    neutral = False
    button_pressed = False

    last_received = 0
    next_log = None

    buffer = ""
    sample_count = 0

    running = True

    try:

        # ==================================
        # INITIALIZE PYGAME
        # ==================================

        pygame.init()
        pygame.joystick.init()

        screen = pygame.display.set_mode(
            (SCREEN_WIDTH, SCREEN_HEIGHT)
        )

        pygame.display.set_caption(
            f"KartVision AI - {input_source.upper()}"
        )

        clock = pygame.time.Clock()

        # ==================================
        # INITIALIZE DASHBOARD MODULES
        # ==================================

        dashboard = Dashboard(screen)
        state = DashboardState()
        charts = LiveCharts()
        stats = SessionStats()

        state.mode = MODE_MANUAL

        state.update_connection(
            input_source,
            False
        )

        state.update_safety(
            False,
            True,
            False,
            stop_reason="STARTUP"
        )

        # Hardware connections must not be
        # reported as active without verification.

        state.bridge_connected = False
        state.gateway_connected = False
        state.vehicle_connected = False
        state.vision_active = False

        # ==================================
        # CONNECT SELECTED CONTROLLER
        # ==================================

        if input_source == "xbox":

            print("Connecting to Xbox controller...")

            if pygame.joystick.get_count() == 0:

                raise RuntimeError(
                    "No Xbox controller detected."
                )

            xbox = pygame.joystick.Joystick(0)

            if (
                xbox.get_numaxes() < 6
                or xbox.get_numbuttons() < 2
                or "xbox" not in xbox.get_name().lower()
            ):

                raise RuntimeError(
                    "Unsupported Xbox controller mapping."
                )

            xbox_id = xbox.get_instance_id()

            print(
                f"Connected: {xbox.get_name()}"
            )

        else:

            print(
                f"Connecting to Arduino on {port}..."
            )

            arduino = serial.Serial(
                port,
                BAUD_RATE,
                timeout=0
            )

            time.sleep(2)

            arduino.reset_input_buffer()

            print(
                "Arduino serial port opened."
            )

        # ==================================
        # INITIALIZE TELEMETRY
        # ==================================

        logger = TelemetryLogger(
            input_source=input_source
        )

        # Reset session information before
        # registering the new recording file.

        state.reset_session()
        stats.reset()

        # Register the actual recording filename
        # and complete path with the dashboard.

        state.set_telemetry_file(
            filename=logger.filename,
            filepath=logger.recording_path
        )

        state.update_telemetry(
            recording=logger.is_recording,
            sample_count=0,
            telemetry_hz=0.0
        )

        # ==================================
        # DISPLAY SESSION INFORMATION
        # ==================================

        print("=" * 60)
        print("KartVision AI - Phase 5" if hardware_enabled else "KartVision AI - Phase 4E")
        print("Enhanced Dashboard v0.4.5")

        print(
            f"Input source: {input_source}"
        )

        print("Safety module: ENABLED")
        print("Startup state: DISARMED")
        print("Bench mode: Vehicle disconnected")
        print(
            "Hardware monitoring: "
            + (
                "ENABLED - INDEPENDENT PROCESS - STOP ONLY"
                if hardware_enabled
                else "DISABLED"
            )
        )

        if hardware_enabled:

            print(
                "Hardware arming: DISABLED"
            )

            print(
                "Physical vehicle control: DISABLED"
            )

        print(
            f"Dashboard: {SCREEN_WIDTH} x {SCREEN_HEIGHT}"
        )

        print(
            f"Target FPS: {FPS}"
        )

        print(
            f"Target telemetry: {TELEMETRY_HZ} Hz"
        )

        print(
            f"Recording file: {logger.filename}"
        )

        print(
            f"Recording path: {logger.recording_path}"
        )

        print(
            f"Recording active: {logger.is_recording}"
        )

        print("=" * 60)

        if input_source == "xbox":

            print("A or R: Arming blocked (bench only)" if hardware_enabled else "A or R: Arm")
            print("B or SPACE: Emergency stop")

        else:

            print("R: Arming blocked (bench only)" if hardware_enabled else "Center joystick and press R.")
            print("Joystick button or SPACE: Stop")

        print("ESC: Exit")

        # Start the service only after input, telemetry and GUI setup.
        # Do not wait for READY on the rendering thread; status is polled
        # non-blockingly in the normal frame loop.
        if hardware_enabled:
            from hardware_service_client import HardwareServiceClient

            print("Initializing independent ESP32 hardware service (spawn)...")
            print("STOP ONLY - keep physical kart and actuators disconnected.")
            safety.stop("BENCH_ONLY")
            hardware = HardwareServiceClient()
            hardware.start()
            state.update_hardware(hardware.snapshot())

        # ==================================
        # MAIN LOOP
        # ==================================

        while running:

            reset_requested = False
            stop_requested = False

            # ==============================
            # PROCESS EVENTS
            # ==============================

            for event in pygame.event.get():

                if event.type == pygame.QUIT:

                    stop_requested = True
                    running = False

                elif event.type == pygame.KEYDOWN:

                    if event.key == pygame.K_ESCAPE:

                        stop_requested = True
                        running = False

                    elif event.key == pygame.K_SPACE:

                        stop_requested = True

                    elif event.key == pygame.K_r:

                        reset_requested = True

                elif (
                    input_source == "xbox"
                    and event.type == pygame.JOYDEVICEREMOVED
                    and event.instance_id == xbox_id
                ):

                    connected = False
                    stop_requested = True

                    xbox = None

                    print(
                        "Xbox controller disconnected."
                    )

            # Holding SPACE must continue
            # to prevent arming.

            if pygame.key.get_pressed()[pygame.K_SPACE]:

                stop_requested = True

            # ==============================
            # READ XBOX CONTROLLER
            # ==============================

            if input_source == "xbox":

                connected = False

                x = 0
                y = 0

                if xbox is not None:

                    try:

                        raw_x = xbox.get_axis(
                            STEERING_AXIS
                        )

                        raw_lt = xbox.get_axis(
                            LEFT_TRIGGER
                        )

                        raw_rt = xbox.get_axis(
                            RIGHT_TRIGGER
                        )

                        if not all(
                            math.isfinite(value)
                            for value in (
                                raw_x,
                                raw_lt,
                                raw_rt
                            )
                        ):

                            raise ValueError(
                                "Invalid Xbox axis value."
                            )

                        lt = trigger_value(raw_lt)
                        rt = trigger_value(raw_rt)

                        # Preserve existing reverse
                        # priority when both triggers
                        # are pressed.

                        raw_y = (
                            -lt
                            if lt > 0
                            else rt
                        )

                        x = round(
                            steering_command(raw_x)
                            / 127 * 100
                        )

                        y = round(
                            raw_y * 100
                        )

                        arm_pressed = bool(
                            xbox.get_button(ARM_BUTTON)
                        )

                        button_pressed = bool(
                            xbox.get_button(STOP_BUTTON)
                        )

                        connected = True

                        if button_pressed:

                            stop_requested = True

                        # Arm only on a new A press.

                        if (
                            arm_pressed
                            and not previous_arm
                        ):

                            reset_requested = True

                        previous_arm = arm_pressed

                        # Both triggers and steering
                        # must be neutral to arm.

                        neutral = (
                            x == 0
                            and lt == 0
                            and rt == 0
                        )

                    except (
                        pygame.error,
                        OSError,
                        ValueError
                    ) as error:

                        connected = False
                        stop_requested = True

                        xbox = None

                        print(
                            f"Xbox input error: {error}"
                        )

                # Clear input when disconnected.

                if not connected:

                    x = 0
                    y = 0

                    raw_x = 0
                    raw_y = 0

                    neutral = False
                    button_pressed = False

                    previous_arm = True

            # ==============================
            # READ ARDUINO CONTROLLER
            # ==============================

            else:

                try:

                    if arduino.in_waiting:

                        buffer += arduino.read(
                            arduino.in_waiting
                        ).decode(
                            "utf-8",
                            errors="ignore"
                        )

                    while "\n" in buffer:

                        line, buffer = buffer.split(
                            "\n",
                            1
                        )

                        match = SERIAL_PATTERN.fullmatch(
                            line.strip()
                        )

                        if match:

                            new_x = int(
                                match.group(1)
                            )

                            new_y = int(
                                match.group(2)
                            )

                            if not (
                                0 <= new_x <= 1023
                                and 0 <= new_y <= 1023
                            ):

                                stop_requested = True
                                last_received = 0

                                continue

                            raw_x = new_x
                            raw_y = new_y

                            button_pressed = (
                                match.group(3)
                                == "PRESSED"
                            )

                            last_received = (
                                time.monotonic()
                            )

                            if button_pressed:

                                stop_requested = True

                    # Prevent uncontrolled
                    # serial buffer growth.

                    if len(buffer) > 4096:

                        buffer = ""

                        stop_requested = True
                        last_received = 0

                except (
                    serial.SerialException,
                    OSError
                ):

                    stop_requested = True
                    last_received = 0

                # Serial watchdog timeout.

                connected = (
                    last_received > 0
                    and time.monotonic() - last_received
                    < TIMEOUT
                )

                if connected:

                    x = normalize(
                        raw_x,
                        CENTER_X,
                        INVERT_X
                    )

                    y = normalize(
                        raw_y,
                        CENTER_Y,
                        INVERT_Y
                    )

                    neutral = (
                        x == 0
                        and y == 0
                    )

                else:

                    x = 0
                    y = 0

                    neutral = False
                    button_pressed = False

            # ==============================
            # HARDWARE AND SOFTWARE SAFETY
            # ==============================

            if hardware_enabled:

                steering, throttle = update_hardware_frame(
                    hardware, state, safety,
                    connected=connected,
                    reset_requested=reset_requested,
                    stop_requested=stop_requested,
                    button_pressed=button_pressed,
                    running=running,
                )

            else:

                # Preserve existing simulation behavior.

                safety.update(
                    connected=connected,
                    neutral=neutral,
                    reset_requested=reset_requested,
                    stop_requested=stop_requested,
                    button_pressed=button_pressed,
                    running=running
                )

                steering, throttle = (
                    safety.filter_commands(
                        steering=x,
                        throttle=y,
                        connected=connected
                    )
                )

            emergency_stop = safety.emergency_stop
            # ==============================
            # GENERATE VEHICLE COMMAND
            # ==============================

            command = create_command(
                steering,
                throttle,
                emergency_stop,
                connected
            )

            # Bench mode only.
            # No commands are transmitted.

            # ==============================
            # UPDATE DASHBOARD STATE
            # ==============================

            state.update_connection(
                input_source,
                connected
            )

            state.update_safety(
                safety.armed,
                emergency_stop,
                connected,
                stop_reason=safety.stop_reason
            )

            # Show actual controller input even
            # when safety blocks movement.

            state.update_input(
                raw_x,
                raw_y,
                x,
                y
            )

            # Display safety-filtered output.

            state.update_command(command)

            # ==============================
            # TRACK SAFETY TRANSITIONS
            # ==============================

            stats.update_status(
                connected,
                safety.armed,
                emergency_stop
            )

            # Final shutdown telemetry is
            # recorded once in the finally block.

            if not running:

                break

            # ==============================
            # SYNCHRONIZED TELEMETRY
            # ==============================

            now = time.monotonic()

            # Initialize the sampling deadline.

            if next_log is None:

                next_log = now

            if now >= next_log:

                # Record effective movement
                # commands rather than unsafe input.

                logger.log(
                    raw_x,
                    raw_y,
                    steering,
                    throttle,
                    command
                )

                # Update live charts using the
                # actual sample timestamp.

                charts.update(
                    steering,
                    throttle,
                    timestamp=now
                )

                # Update session analytics.

                stats.update(
                    steering,
                    throttle,
                    connected=connected,
                    armed=safety.armed,
                    emergency_stop=emergency_stop,
                    timestamp=now
                )

                sample_count += 1

                # Advance the scheduled deadline.

                next_log += LOG_INTERVAL

                # Skip missed intervals rather
                # than generating artificial samples.

                if next_log <= now:

                    missed_intervals = int(
                        (now - next_log) / LOG_INTERVAL
                    ) + 1

                    next_log += (
                        missed_intervals * LOG_INTERVAL
                    )

            # ==============================
            # UPDATE TELEMETRY STATUS
            # ==============================

            state.update_telemetry(
                recording=logger.is_recording,
                sample_count=sample_count,
                telemetry_hz=stats.sampling_rate,
                filename=logger.filename,
                filepath=logger.recording_path
            )

            # ==============================
            # RENDER ENHANCED DASHBOARD
            # ==============================

            dashboard.draw(
                state,
                charts,
                stats,
                fps=clock.get_fps()
            )

            pygame.display.flip()

            clock.tick(FPS)

    # ======================================
    # ERROR HANDLING
    # ======================================

    except serial.SerialException as error:

        safety.stop()

        print(
            f"Arduino connection error: {error}"
        )

        raise

    except KeyboardInterrupt:

        safety.stop()

        print(
            "\nController stopped by user."
        )

    except Exception as error:

        safety.stop()

        print(
            f"Application error: {error}"
        )

        raise

    # ======================================
    # SAFE SHUTDOWN
    # ======================================

    finally:

        safety.stop("SHUTDOWN")
        # The independent worker owns the serial transport. Always request
        # shutdown through the client, even if a diagnostic snapshot fails.
        if hardware is not None:
            try:
                hardware_shutdown_confirmed = shutdown_hardware(hardware)
            finally:
                if state is not None:
                    state.clear_hardware()

        try:

            if logger is not None:

                try:

                    # Record a final safe command.

                    final_command = create_command(
                        0,
                        0,
                        True,
                        False
                    )

                    logger.log(
                        raw_x,
                        raw_y,
                        0,
                        0,
                        final_command
                    )

                    sample_count += 1

                finally:

                    # Flush and close the recording.

                    logger.close()

                    if state is not None:

                        state.recording = (
                            logger.is_recording
                        )

        finally:

            try:

                if arduino is not None:

                    arduino.close()

            finally:

                pygame.quit()

        # ==================================
        # FINAL SESSION SUMMARY
        # ==================================

        print("=" * 60)
        print("KartVision AI closed.")
        print("Safety state: DISARMED")

        print(
            f"Total telemetry samples: {sample_count}"
        )

        if logger is not None:

            print(
                f"Recording file: {logger.filename}"
            )

            print(
                f"Recording path: {logger.recording_path}"
            )

            print(
                f"Recording active: {logger.is_recording}"
            )

        print("=" * 60)

    # A completed hardware-mode session must not silently succeed if the
    # worker failed to provide a verified final neutral result.
    return 1 if hardware_enabled and not hardware_shutdown_confirmed else 0


# ==========================================
# APPLICATION ENTRY POINT
# ==========================================

if __name__ == "__main__":

    multiprocessing.freeze_support()
    raise SystemExit(main())

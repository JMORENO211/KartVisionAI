
import argparse
import pygame
import serial
import time
import re

from telemetry import TelemetryLogger
from commands import create_command
from xbox_controller import steering_command, trigger_value
from safety import SafetyController


# ==========================================
# CONFIGURATION
# ==========================================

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

args = parser.parse_args()

INPUT_SOURCE = args.input
PORT = args.port

BAUD_RATE = 115200
DEAD_ZONE = 40
TIMEOUT = 0.5
LOG_INTERVAL = 0.1

CENTER_X = 512
CENTER_Y = 512

INVERT_X = False
INVERT_Y = False

STEERING_AXIS = 0
LEFT_TRIGGER = 4
RIGHT_TRIGGER = 5

ARM_BUTTON = 0
STOP_BUTTON = 1


# ==========================================
# INITIALIZE PYGAME
# ==========================================

pygame.init()
pygame.joystick.init()

screen = pygame.display.set_mode((900, 650))

pygame.display.set_caption(
    f"KartVision AI - {INPUT_SOURCE.upper()}"
)

clock = pygame.time.Clock()

font = pygame.font.SysFont("Arial", 24)
small_font = pygame.font.SysFont("Arial", 18)
title_font = pygame.font.SysFont(
    "Arial", 36, bold=True
)


# ==========================================
# COLORS
# ==========================================

BACKGROUND = (17, 24, 32)
PANEL = (30, 41, 59)
WHITE = (240, 240, 240)
GRAY = (100, 116, 139)
GREEN = (74, 222, 128)
BLUE = (96, 165, 250)
RED = (239, 68, 68)
YELLOW = (250, 204, 21)


# ==========================================
# CONTROLLER STATE
# ==========================================

raw_x = CENTER_X
raw_y = CENTER_Y

x = 0
y = 0

steering = 0
throttle = 0

# Shared safety controller
safety = SafetyController()

emergency_stop = safety.emergency_stop

button_pressed = False
connected = False
neutral = False

last_received = 0
last_log = 0

buffer = ""
sample_count = 0

running = True

arduino = None
xbox = None
logger = None

xbox_id = None
previous_arm = True

session_start = time.monotonic()


# ==========================================
# SERIAL DATA PATTERN
# ==========================================

pattern = re.compile(
    r"X:\s*(\d+)\s*\|\s*Y:\s*(\d+)"
    r"\s*\|\s*Button:\s*(PRESSED|RELEASED)"
)


# ==========================================
# NORMALIZE ARDUINO VALUES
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


# ==========================================
# DRAW TEXT
# ==========================================

def draw_text(
    text,
    x,
    y,
    color=WHITE,
    large=False,
    small=False
):

    if large:
        selected_font = title_font

    elif small:
        selected_font = small_font

    else:
        selected_font = font

    surface = selected_font.render(
        text,
        True,
        color
    )

    screen.blit(surface, (x, y))


# ==========================================
# DRAW CONTROL BARS
# ==========================================

def draw_bar(x, y, value, color):

    pygame.draw.rect(
        screen,
        PANEL,
        (x, y, 300, 24),
        border_radius=8
    )

    width = int(abs(value) * 1.5)

    if value >= 0:

        start = x + 150

    else:

        start = x + 150 - width

    if width > 0:

        pygame.draw.rect(
            screen,
            color,
            (start, y, width, 24)
        )

    pygame.draw.line(
        screen,
        WHITE,
        (x + 150, y),
        (x + 150, y + 24),
        2
    )


# ==========================================
# MAIN APPLICATION
# ==========================================

try:

    # ======================================
    # CONNECT SELECTED CONTROLLER
    # ======================================

    if INPUT_SOURCE == "xbox":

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
            f"Connecting to Arduino on {PORT}..."
        )

        arduino = serial.Serial(
            PORT,
            BAUD_RATE,
            timeout=0
        )

        time.sleep(2)

        arduino.reset_input_buffer()

        print(
            "Arduino connected successfully."
        )


    # ======================================
    # INITIALIZE TELEMETRY
    # ======================================

    logger = TelemetryLogger(
        input_source=INPUT_SOURCE
    )

    session_start = time.monotonic()

    print("=" * 50)
    print("KartVision AI started.")
    print(f"Input source: {INPUT_SOURCE}")
    print("Safety module: ENABLED")
    print("Startup state: DISARMED")
    print("Bench mode: Vehicle disconnected.")
    print("=" * 50)

    if INPUT_SOURCE == "xbox":

        print("A: Arm | B: Stop")

    else:

        print("Center joystick and press R.")


    # ======================================
    # MAIN LOOP
    # ======================================

    while running:

        current_time = time.monotonic()

        reset_requested = False
        stop_requested = False


        # ==================================
        # PROCESS EVENTS
        # ==================================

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
                INPUT_SOURCE == "xbox"
                and event.type == pygame.JOYDEVICEREMOVED
                and event.instance_id == xbox_id
            ):

                connected = False
                stop_requested = True

                xbox = None

                print(
                    "Xbox controller disconnected."
                )


        # ==================================
        # READ XBOX CONTROLLER
        # ==================================

        if INPUT_SOURCE == "xbox":

            connected = False

            x = 0
            y = 0

            if xbox is not None:

                try:

                    raw_x = xbox.get_axis(
                        STEERING_AXIS
                    )

                    lt = trigger_value(
                        xbox.get_axis(LEFT_TRIGGER)
                    )

                    rt = trigger_value(
                        xbox.get_axis(RIGHT_TRIGGER)
                    )

                    # Left trigger takes priority
                    # when both triggers are pressed.

                    raw_y = -lt if lt > 0 else rt

                    # Convert signed steering command
                    # into a percentage.

                    x = round(
                        steering_command(raw_x)
                        / 127 * 100
                    )

                    y = round(raw_y * 100)

                    arm_pressed = bool(
                        xbox.get_button(ARM_BUTTON)
                    )

                    button_pressed = bool(
                        xbox.get_button(STOP_BUTTON)
                    )

                    connected = True

                    if button_pressed:

                        stop_requested = True

                    # Arm only on a new A-button press.

                    if (
                        arm_pressed
                        and not previous_arm
                    ):

                        reset_requested = True

                    previous_arm = arm_pressed

                    # Steering and both triggers must
                    # be neutral before arming.

                    neutral = (
                        x == 0
                        and lt == 0
                        and rt == 0
                    )

                except (pygame.error, OSError):

                    connected = False
                    stop_requested = True

                    xbox = None

            if not connected:

                x = 0
                y = 0

                raw_x = 0
                raw_y = 0

                neutral = False
                button_pressed = False

                previous_arm = True


        # ==================================
        # READ ARDUINO CONTROLLER
        # ==================================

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

                    match = pattern.fullmatch(
                        line.strip()
                    )

                    if match:

                        new_x = int(match.group(1))
                        new_y = int(match.group(2))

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
                            match.group(3) == "PRESSED"
                        )

                        last_received = time.monotonic()

                        if button_pressed:

                            stop_requested = True

                # Protect against oversized
                # serial buffers.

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

            # Serial connection timeout protection.

            connected = (
                last_received > 0
                and time.monotonic() - last_received
                < TIMEOUT
            )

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


        # ==================================
        # SHARED SAFETY LOGIC
        # ==================================

        # The dedicated safety module controls
        # arming, emergency stop, disconnection
        # and application shutdown.

        safety.update(
            connected=connected,
            neutral=neutral,
            reset_requested=reset_requested,
            stop_requested=stop_requested,
            button_pressed=button_pressed,
            running=running
        )

        # Block movement commands when unsafe.

        steering, throttle = safety.filter_commands(
            steering=x,
            throttle=y,
            connected=connected
        )

        emergency_stop = safety.emergency_stop


        # ==================================
        # GENERATE VEHICLE COMMAND
        # ==================================

        command = create_command(
            steering,
            throttle,
            emergency_stop,
            connected
        )


        # ==================================
        # RECORD TELEMETRY
        # ==================================

        current_time = time.monotonic()

        if (
            current_time - last_log >= LOG_INTERVAL
            or not running
        ):

            logger.log(
                raw_x,
                raw_y,
                steering,
                throttle,
                command
            )

            sample_count += 1

            last_log = current_time


        # ==================================
        # SESSION TIMER
        # ==================================

        elapsed = int(
            current_time - session_start
        )

        minutes = elapsed // 60
        seconds = elapsed % 60

        session_time = (
            f"{minutes:02d}:{seconds:02d}"
        )


        # ==================================
        # DASHBOARD BACKGROUND
        # ==================================

        screen.fill(BACKGROUND)

        draw_text(
            "KartVision AI",
            30,
            20,
            large=True
        )

        draw_text(
            f"Manual Controller - {INPUT_SOURCE.upper()}",
            30,
            65,
            GRAY
        )


        # ==================================
        # CONNECTION STATUS
        # ==================================

        status = (
            "ONLINE"
            if connected
            else "OFFLINE"
        )

        draw_text(
            status,
            740,
            30,
            GREEN if connected else RED
        )


        # ==================================
        # CONTROLLER VISUALIZATION
        # ==================================

        pygame.draw.rect(
            screen,
            PANEL,
            (30, 120, 400, 330),
            border_radius=15
        )

        center = (230, 285)

        pygame.draw.circle(
            screen,
            GRAY,
            center,
            120,
            2
        )

        pygame.draw.circle(
            screen,
            GRAY,
            center,
            60,
            1
        )

        pygame.draw.line(
            screen,
            GRAY,
            (110, 285),
            (350, 285),
            1
        )

        pygame.draw.line(
            screen,
            GRAY,
            (230, 165),
            (230, 405),
            1
        )

        joystick_position = (
            int(230 + x * 1.05),
            int(285 - y * 1.05)
        )

        pygame.draw.circle(
            screen,
            RED if emergency_stop else GREEN,
            joystick_position,
            18
        )

        draw_text(
            "FORWARD",
            180,
            130
        )

        draw_text(
            "REVERSE",
            180,
            415
        )


        # ==================================
        # STEERING DISPLAY
        # ==================================

        draw_text(
            "Steering",
            480,
            130
        )

        draw_text(
            f"{steering}%",
            480,
            165,
            GREEN
        )

        draw_bar(
            480,
            205,
            steering,
            GREEN
        )


        # ==================================
        # THROTTLE DISPLAY
        # ==================================

        draw_text(
            "Throttle",
            480,
            260
        )

        draw_text(
            f"{throttle}%",
            480,
            295,
            BLUE
        )

        draw_bar(
            480,
            335,
            throttle,
            BLUE
        )


        # ==================================
        # RAW INPUT DISPLAY
        # ==================================

        draw_text(
            f"Raw X: {raw_x:.2f}",
            480,
            385,
            small=True
        )

        draw_text(
            f"Raw Y: {raw_y:.2f}",
            650,
            385,
            small=True
        )


        # ==================================
        # VEHICLE COMMAND DISPLAY
        # ==================================

        draw_text(
            f"Steering CMD: {command['steering']}",
            480,
            420,
            GREEN,
            small=True
        )

        draw_text(
            f"Throttle CMD: {command['throttle']}",
            650,
            420,
            BLUE,
            small=True
        )


        # ==================================
        # EMERGENCY STOP STATUS
        # ==================================

        pygame.draw.rect(
            screen,
            RED if emergency_stop else GREEN,
            (30, 475, 840, 55),
            border_radius=10
        )

        stop_text = (
            "EMERGENCY STOP ACTIVE"
            if emergency_stop
            else "CONTROLLER READY"
        )

        stop_surface = font.render(
            stop_text,
            True,
            BACKGROUND
        )

        stop_rect = stop_surface.get_rect(
            center=(450, 502)
        )

        screen.blit(
            stop_surface,
            stop_rect
        )


        # ==================================
        # TELEMETRY STATUS
        # ==================================

        pygame.draw.circle(
            screen,
            RED,
            (40, 558),
            6
        )

        draw_text(
            "RECORDING",
            55,
            545,
            RED,
            small=True
        )

        draw_text(
            f"Samples: {sample_count}",
            220,
            545,
            WHITE,
            small=True
        )

        draw_text(
            f"Session: {session_time}",
            420,
            545,
            WHITE,
            small=True
        )

        draw_text(
            "Rate: ~10 Hz",
            650,
            545,
            YELLOW,
            small=True
        )


        # ==================================
        # CONTROL INSTRUCTIONS
        # ==================================

        if INPUT_SOURCE == "xbox":

            instructions = (
                "A/R: Arm | B/SPACE: Stop | ESC: Exit"
            )

        else:

            instructions = (
                "SPACE: Stop | R: Reset | ESC: Exit"
            )

        draw_text(
            instructions,
            30,
            585,
            GRAY,
            small=True
        )

        draw_text(
            "Mode: Manual | Vehicle: Disconnected",
            30,
            615,
            GRAY,
            small=True
        )

        draw_text(
            "Safety: ON",
            740,
            615,
            GREEN,
            small=True
        )


        # ==================================
        # REFRESH DISPLAY
        # ==================================

        pygame.display.flip()

        clock.tick(60)


# ==========================================
# ERROR HANDLING
# ==========================================

except serial.SerialException as error:

    safety.stop()

    print(
        f"Arduino connection error: {error}"
    )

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


# ==========================================
# CLEANUP
# ==========================================

finally:

    # Always latch the safety controller
    # before closing the application.

    safety.stop()

    steering = 0
    throttle = 0

    emergency_stop = safety.emergency_stop

    try:

        if logger is not None:

            try:

                final_command = create_command(
                    0,
                    0,
                    emergency_stop,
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

                logger.close()

    finally:

        try:

            if arduino is not None:

                arduino.close()

        finally:

            pygame.quit()

    print("=" * 50)
    print("KartVision AI closed.")
    print("Safety state: DISARMED")
    print(f"Total telemetry samples: {sample_count}")
    print("=" * 50)

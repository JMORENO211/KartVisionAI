
import pygame
import serial
import time
import re

from telemetry import TelemetryLogger
from commands import create_command


# ==========================================
# CONFIGURATION
# ==========================================

PORT = "COM5"
BAUD_RATE = 115200

DEAD_ZONE = 40
TIMEOUT = 0.5
LOG_INTERVAL = 0.1

CENTER_X = 512
CENTER_Y = 512

INVERT_X = False
INVERT_Y = False


# ==========================================
# INITIALIZE PYGAME
# ==========================================

pygame.init()

screen = pygame.display.set_mode((900, 650))
pygame.display.set_caption("KartVision AI - Controller")

clock = pygame.time.Clock()

font = pygame.font.SysFont("Arial", 24)
small_font = pygame.font.SysFont("Arial", 18)
title_font = pygame.font.SysFont("Arial", 36, bold=True)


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

steering = 0
throttle = 0

emergency_stop = True
button_pressed = False

last_received = 0
last_log = 0

buffer = ""
sample_count = 0

running = True

arduino = None
logger = None

session_start = time.monotonic()


# ==========================================
# SERIAL DATA PATTERN
# ==========================================

pattern = re.compile(
    r"X:\s*(\d+)\s*\|\s*Y:\s*(\d+)"
    r"\s*\|\s*Button:\s*(PRESSED|RELEASED)"
)


# ==========================================
# NORMALIZE JOYSTICK VALUES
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

    result = round(adjusted / maximum * 100)

    result = max(-100, min(100, result))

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
        text, True, color
    )

    screen.blit(surface, (x, y))


# ==========================================
# DRAW STEERING AND THROTTLE BARS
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

    # Connect to Arduino

    print("Connecting to Arduino...")

    arduino = serial.Serial(
        PORT,
        BAUD_RATE,
        timeout=0
    )

    time.sleep(2)

    arduino.reset_input_buffer()

    print("Arduino connected successfully.")

    # Initialize telemetry recorder

    logger = TelemetryLogger()

    session_start = time.monotonic()

    print("KartVision AI started.")
    print("Center joystick and press R to activate.")


    # ======================================
    # MAIN LOOP
    # ======================================

    while running:

        current_time = time.monotonic()


        # ==================================
        # READ ARDUINO DATA
        # ==================================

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
                    "\n", 1
                )

                match = pattern.fullmatch(
                    line.strip()
                )

                if match:

                    new_x = int(match.group(1))
                    new_y = int(match.group(2))

                    # Validate incoming readings

                    if not (
                        0 <= new_x <= 1023
                        and 0 <= new_y <= 1023
                    ):

                        emergency_stop = True
                        last_received = 0
                        continue

                    raw_x = new_x
                    raw_y = new_y

                    button_pressed = (
                        match.group(3) == "PRESSED"
                    )

                    last_received = time.monotonic()

                    # Joystick button emergency stop

                    if button_pressed:
                        emergency_stop = True

            # Prevent an unlimited serial buffer

            if len(buffer) > 4096:
                buffer = ""
                emergency_stop = True
                last_received = 0

        except (serial.SerialException, OSError):

            emergency_stop = True
            last_received = 0


        # ==================================
        # CONNECTION MONITORING
        # ==================================

        connected = (
            last_received > 0
            and time.monotonic() - last_received
            < TIMEOUT
        )

        if not connected:
            emergency_stop = True


        # ==================================
        # NORMALIZE JOYSTICK INPUT
        # ==================================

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


        # ==================================
        # KEYBOARD CONTROLS
        # ==================================

        for event in pygame.event.get():

            if event.type == pygame.QUIT:

                emergency_stop = True
                running = False

            if event.type == pygame.KEYDOWN:

                # Exit application

                if event.key == pygame.K_ESCAPE:

                    emergency_stop = True
                    running = False

                # Emergency stop

                if event.key == pygame.K_SPACE:

                    emergency_stop = True

                # Reset emergency stop

                if event.key == pygame.K_r:

                    if (
                        connected
                        and x == 0
                        and y == 0
                        and not button_pressed
                    ):

                        emergency_stop = False

        # ==================================
        # SAFETY LOGIC
        # ==================================

        if emergency_stop or not connected:

            steering = 0
            throttle = 0

        else:

            steering = x
            throttle = y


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
        # RECORD DRIVING TELEMETRY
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
        # DRAW APPLICATION BACKGROUND
        # ==================================

        screen.fill(BACKGROUND)

        draw_text(
            "KartVision AI",
            30, 20,
            large=True
        )

        draw_text(
            "Manual Driving Controller",
            30, 65,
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
            740, 30,
            GREEN if connected else RED
        )


        # ==================================
        # JOYSTICK VISUALIZATION
        # ==================================

        pygame.draw.rect(
            screen,
            PANEL,
            (30, 120, 400, 330),
            border_radius=15
        )

        center = (230, 285)

        pygame.draw.circle(
            screen, GRAY, center, 120, 2
        )

        pygame.draw.circle(
            screen, GRAY, center, 60, 1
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

        draw_text("FORWARD", 180, 130)

        draw_text("REVERSE", 180, 415)


        # ==================================
        # STEERING DISPLAY
        # ==================================

        draw_text("Steering", 480, 130)

        draw_text(
            f"{steering}%",
            480, 165,
            GREEN
        )

        draw_bar(
            480, 205,
            steering,
            GREEN
        )


        # ==================================
        # THROTTLE DISPLAY
        # ==================================

        draw_text("Throttle", 480, 260)

        draw_text(
            f"{throttle}%",
            480, 295,
            BLUE
        )

        draw_bar(
            480, 335,
            throttle,
            BLUE
        )


        # ==================================
        # RAW JOYSTICK READINGS
        # ==================================

        draw_text(
            f"Raw X: {raw_x}",
            480, 385
        )

        draw_text(
            f"Raw Y: {raw_y}",
            650, 385
        )


        # ==================================
        # VEHICLE COMMAND DISPLAY
        # ==================================

        draw_text(
            f"Steering CMD: {command['steering']}",
            480, 420,
            GREEN,
            small=True
        )

        draw_text(
            f"Throttle CMD: {command['throttle']}",
            650, 420,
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
            55, 545,
            RED,
            small=True
        )

        draw_text(
            f"Samples: {sample_count}",
            220, 545,
            WHITE,
            small=True
        )

        draw_text(
            f"Session: {session_time}",
            420, 545,
            WHITE,
            small=True
        )

        draw_text(
            "Rate: ~10 Hz",
            650, 545,
            YELLOW,
            small=True
        )


        # ==================================
        # KEYBOARD INSTRUCTIONS
        # ==================================

        draw_text(
            "SPACE: Stop | R: Reset | ESC: Exit",
            30, 585,
            GRAY,
            small=True
        )

        draw_text(
            "Mode: Manual | Vehicle: Disconnected",
            30, 615,
            GRAY,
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

    print(f"Arduino connection error: {error}")

except KeyboardInterrupt:

    print("\nController stopped by user.")

except Exception as error:

    print(f"Application error: {error}")
    raise


# ==========================================
# CLEANUP
# ==========================================

finally:

    steering = 0
    throttle = 0
    emergency_stop = True

    if logger is not None:
        logger.close()

    if arduino is not None:
        arduino.close()

    pygame.quit()

    print("KartVision AI closed.")
    print(f"Total telemetry samples: {sample_count}")


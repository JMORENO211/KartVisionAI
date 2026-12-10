
import pygame

STEERING_AXIS = 0
LEFT_TRIGGER = 4
RIGHT_TRIGGER = 5

ARM_BUTTON = 0
STOP_BUTTON = 1

STEERING_DEADZONE = 0.08
TRIGGER_DEADZONE = 0.05
MAX_COMMAND = 127


def steering_command(value):
    value = max(-1.0, min(1.0, value))

    if abs(value) <= STEERING_DEADZONE:
        return 0

    magnitude = (
        (abs(value) - STEERING_DEADZONE)
        / (1 - STEERING_DEADZONE)
    )

    direction = 1 if value > 0 else -1

    return round(direction * magnitude * MAX_COMMAND)


def trigger_value(value):
    normalized = max(0.0, min(1.0, (value + 1) / 2))

    if normalized <= TRIGGER_DEADZONE:
        return 0.0

    return (
        (normalized - TRIGGER_DEADZONE)
        / (1 - TRIGGER_DEADZONE)
    )


def main():
    pygame.init()
    pygame.joystick.init()

    if pygame.joystick.get_count() == 0:
        print("No Xbox controller detected.")
        pygame.quit()
        return

    controller = pygame.joystick.Joystick(0)
    instance_id = controller.get_instance_id()

    if controller.get_numaxes() < 6 or controller.get_numbuttons() < 2:
        print("Unsupported controller mapping.")
        pygame.quit()
        return

    clock = pygame.time.Clock()
    armed = False
    running = True
    previous_arm = True

    print("KartVision AI - Xbox Controller")
    print(f"Controller: {controller.get_name()}")
    print("A: ARM | B: STOP")
    print("Startup state: DISARMED")
    print("Bench test only - no kart commands transmitted.")

    try:
        while running:
            for event in pygame.event.get():
                if (
                    event.type == pygame.JOYDEVICEREMOVED
                    and event.instance_id == instance_id
                ):
                    armed = False
                    running = False

            if not running:
                print("\nController disconnected. STOP.")
                break

            steering = steering_command(
                controller.get_axis(STEERING_AXIS)
            )

            lt = trigger_value(
                controller.get_axis(LEFT_TRIGGER)
            )

            rt = trigger_value(
                controller.get_axis(RIGHT_TRIGGER)
            )

            arm_pressed = bool(
                controller.get_button(ARM_BUTTON)
            )

            stop_pressed = bool(
                controller.get_button(STOP_BUTTON)
            )

            neutral = steering == 0 and lt == 0 and rt == 0

            if stop_pressed:
                armed = False

            elif arm_pressed and not previous_arm and neutral:
                armed = True

            previous_arm = arm_pressed

            # Reverse request takes priority over acceleration.
            throttle = round(
                (-lt if lt > 0 else rt) * MAX_COMMAND
            )

            if not armed:
                steering = 0
                throttle = 0

            status = "ARMED" if armed else "STOPPED"

            print(
                f"\rStatus: {status:7} | "
                f"Steering: {steering:+4d} | "
                f"Throttle: {throttle:+4d}",
                end="",
                flush=True
            )

            clock.tick(60)

    except KeyboardInterrupt:
        print("\nTest ended.")

    finally:
        print("\nSTOP | Steering: 0 | Throttle: 0")
        pygame.quit()


if __name__ == "__main__":
    main()

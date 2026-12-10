
import pygame

pygame.init()
pygame.joystick.init()

if pygame.joystick.get_count() == 0:
    print("No controller detected.")
    pygame.quit()
    raise SystemExit(1)

controller = pygame.joystick.Joystick(0)
controller.init()

print("=" * 50)
print("KartVision AI - Xbox Controller Test")
print("=" * 50)
print(f"Controller: {controller.get_name()}")
print(f"Axes: {controller.get_numaxes()}")
print(f"Buttons: {controller.get_numbuttons()}")
print(f"Hats: {controller.get_numhats()}")
print("Move sticks, triggers, and press buttons.")
print("Press CTRL+C to exit.\n")

clock = pygame.time.Clock()
previous_axes = [
    controller.get_axis(i)
    for i in range(controller.get_numaxes())
]

try:
    while True:
        for event in pygame.event.get():

            if event.type == pygame.JOYAXISMOTION:
                axis = event.axis
                value = event.value

                if abs(value - previous_axes[axis]) > 0.05:
                    print(f"Axis {axis}: {value:+.3f}")
                    previous_axes[axis] = value

            elif event.type == pygame.JOYBUTTONDOWN:
                print(f"Button {event.button}: PRESSED")

            elif event.type == pygame.JOYBUTTONUP:
                print(f"Button {event.button}: RELEASED")

            elif event.type == pygame.JOYHATMOTION:
                print(f"D-Pad: {event.value}")

            elif event.type == pygame.JOYDEVICEREMOVED:
                print("Controller disconnected.")
                raise SystemExit(0)

        clock.tick(60)

except KeyboardInterrupt:
    print("\nController test completed.")

finally:
    pygame.quit()

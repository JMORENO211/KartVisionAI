"""
KartVision AI
Phase 5.2.4.6 - Hardware Reconnection Verification

Verifies manual reconnection while preserving
STOP-only bench restrictions.
"""

import time

from hardware_controller import HardwareController


def wait_for_healthy_connection(controller, timeout=15):

    start_time = time.monotonic()

    while time.monotonic() - start_time < timeout:

        steering, throttle = controller.update()
        status = controller.snapshot()

        if steering != 0 or throttle != 0 or status.armed:
            raise RuntimeError(
                "Unexpected unsafe controller state"
            )

        print(
            f"Connection: {status.connection_state} | "
            f"Link: {status.link_healthy} | "
            f"Stopped: {status.confirmed_stopped} | "
            f"Remote armed: {status.remote_armed}"
        )

        if (
            status.connected
            and status.link_healthy
            and status.confirmed_stopped
            and status.remote_armed is False
        ):
            return True

        if status.connection_state == "FAULT":
            return False

        time.sleep(0.1)

    return False


def main():

    controller = HardwareController()

    first_connection = False
    first_shutdown = False
    second_connection = False
    arm_blocked = False
    drive_blocked = False
    gateway_stopped = False
    second_shutdown = False

    print("=" * 65)
    print("KARTVISION AI - HARDWARE RECONNECTION TEST")
    print("=" * 65)

    try:

        print("\nTEST 1 - INITIAL CONNECTION")

        controller.connect()

        first_connection = wait_for_healthy_connection(
            controller
        )

        if not first_connection:
            raise RuntimeError(
                "Initial connection failed"
            )

        print("\nTEST 2 - CONTROLLED DISCONNECTION")

        first_shutdown = controller.disconnect()

        print(f"Clean shutdown: {first_shutdown}")

        if not first_shutdown:
            raise RuntimeError(
                "Initial shutdown not confirmed"
            )

        print("\nWaiting 2 seconds...")

        time.sleep(2)

        print("\nTEST 3 - RECONNECTION")

        controller.connect()

        second_connection = wait_for_healthy_connection(
            controller
        )

        if not second_connection:
            raise RuntimeError(
                "Reconnection failed"
            )

        print("\nTEST 4 - ARMING RESTRICTION")

        arm_result = controller.request_arm()

        arm_blocked = (
            arm_result is False
            and not controller.armed
        )

        print(f"Arming blocked: {arm_blocked}")

        print("\nTEST 5 - DRIVE RESTRICTION")

        steering, throttle = controller.update(
            steering=127,
            throttle=127
        )

        drive_blocked = (
            steering == 0
            and throttle == 0
            and not controller.armed
        )

        print(f"Drive blocked: {drive_blocked}")

        print("\nTEST 6 - VERIFY GATEWAY STOP")

        gateway_stopped = wait_for_healthy_connection(
            controller
        )

    except KeyboardInterrupt:

        print("\nTest interrupted.")

    except Exception as error:

        print(f"\nTEST ERROR: {error}")

    finally:

        try:

            second_shutdown = controller.disconnect()

        except Exception as error:

            print(f"Shutdown error: {error}")

        print("=" * 65)
        print("RECONNECTION TEST SUMMARY")
        print("=" * 65)
        print(f"Initial connection: {first_connection}")
        print(f"Initial clean shutdown: {first_shutdown}")
        print(f"Reconnection successful: {second_connection}")
        print(f"Arming blocked: {arm_blocked}")
        print(f"Drive blocked: {drive_blocked}")
        print(f"Gateway stopped: {gateway_stopped}")
        print(f"Final clean shutdown: {second_shutdown}")
        print(f"Software armed: {controller.armed}")

        passed = all([
            first_connection,
            first_shutdown,
            second_connection,
            arm_blocked,
            drive_blocked,
            gateway_stopped,
            second_shutdown,
            not controller.armed,
        ])

        print(
            "RECONNECTION VERIFICATION: "
            + ("PASS" if passed else "FAIL")
        )

        print("=" * 65)


if __name__ == "__main__":
    main()
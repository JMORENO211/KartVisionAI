"""
KartVision AI
Phase 5.2.4.5 - Hardware Communication Loss Verification

STOP-only bench verification.
"""

import time

from hardware_controller import HardwareController


def main():

    controller = HardwareController()

    healthy_connection = False
    fault_detected = False
    unsafe_state_detected = False
    fault_reason = None
    shutdown_confirmed = False

    print("=" * 65)
    print("KARTVISION AI - HARDWARE FAILSAFE TEST")
    print("=" * 65)
    print("Operating mode: STOP ONLY")
    print("Physical vehicle control: DISABLED")
    print("=" * 65)

    try:

        controller.connect()

        start_time = time.monotonic()

        while time.monotonic() - start_time < 30:

            steering, throttle = controller.update()

            status = controller.snapshot()

            if (
                steering != 0
                or throttle != 0
                or status.armed
            ):

                unsafe_state_detected = True

                controller.emergency_stop(
                    "UNSAFE_STATE_DETECTED"
                )

                break

            if not healthy_connection:

                if (
                    status.connected
                    and status.link_healthy
                    and status.confirmed_stopped
                    and status.remote_armed is False
                ):

                    healthy_connection = True

                    print("\nHEALTHY CONNECTION CONFIRMED")
                    print("=" * 65)
                    print("UNPLUG THE COM7 BRIDGE USB CABLE NOW.")
                    print("LEAVE COM6 GATEWAY CONNECTED.")
                    print("=" * 65)

            elif (
                not status.connected
                or not status.link_healthy
                or status.connection_state == "FAULT"
            ):

                fault_detected = True
                fault_reason = status.stop_reason

                controller.emergency_stop(
                    "COMMUNICATION_LOSS"
                )

                print("\nCOMMUNICATION LOSS DETECTED")
                print(f"Stop reason: {fault_reason}")
                print(f"Software armed: {controller.armed}")

                break

            print(
                f"Connection: {status.connection_state} | "
                f"Link: {status.link_healthy} | "
                f"Stopped: {status.confirmed_stopped} | "
                f"Armed: {status.armed} | "
                f"Steering: {steering} | "
                f"Throttle: {throttle}"
            )

            time.sleep(0.1)

    except KeyboardInterrupt:

        print("\nTest interrupted by user.")

    except Exception as error:

        print(f"\nTest error: {error}")

    finally:

        try:

            shutdown_confirmed = controller.disconnect()

        except Exception as error:

            print(f"Shutdown error: {error}")

        print("=" * 65)
        print("FAILSAFE TEST SUMMARY")
        print("=" * 65)
        print(f"Healthy connection: {healthy_connection}")
        print(f"Communication loss detected: {fault_detected}")
        print(f"Unsafe state detected: {unsafe_state_detected}")
        print(f"Fault reason: {fault_reason}")
        print(f"Software armed: {controller.armed}")
        print(f"Remote shutdown confirmed: {shutdown_confirmed}")

        passed = (
            healthy_connection
            and fault_detected
            and not unsafe_state_detected
            and not controller.armed
        )

        if passed:
            print("HOST DISARM VERIFICATION: PASS")
        else:
            print("HOST DISARM VERIFICATION: INCOMPLETE OR FAIL")

        print("=" * 65)


if __name__ == "__main__":
    main()
    
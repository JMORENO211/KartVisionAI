"""
KartVision AI
Phase 5.2.4.4 - Hardware Controller Bench Demo

Live STOP-only ESP32 communication verification.
Physical vehicle control remains disabled.
"""

import time

from hardware_controller import HardwareController


def main():

    print("=" * 65)
    print("KARTVISION AI - HARDWARE CONTROLLER BENCH TEST")
    print("=" * 65)
    print("Operating mode: STOP ONLY")
    print("Physical vehicle control: DISABLED")
    print("Automatic rearming: DISABLED")
    print("Press CTRL+C to stop.")
    print("=" * 65)

    controller = HardwareController()

    successful_shutdown = False
    healthy_samples = 0
    total_samples = 0

    try:

        print("\nConnecting to ESP32 bridge...")

        controller.connect()

        start_time = time.monotonic()

        while time.monotonic() - start_time < 300:

            steering, throttle = controller.update()

            status = controller.snapshot()

            total_samples += 1

            if (
                status.connected
                and status.link_healthy
                and status.confirmed_stopped
                and status.remote_armed is False
            ):
                healthy_samples += 1

            print(
                f"Connection: {status.connection_state} | "
                f"Link: {status.link_healthy} | "
                f"Stopped: {status.confirmed_stopped} | "
                f"Remote armed: {status.remote_armed} | "
                f"Steering: {steering} | "
                f"Throttle: {throttle} | "
                f"RTT: {status.rtt_ms} ms"
            )

            if status.error:
                print(f"Transport error: {status.error}")

            if status.connection_state == "FAULT":
                print("Transport fault detected.")
                break

            if steering != 0 or throttle != 0:
                raise RuntimeError(
                    "Unexpected nonzero command"
                )

            time.sleep(0.1)

    except KeyboardInterrupt:

        print("\nManual stop requested.")

    except Exception as error:

        print(f"\nBENCH TEST ERROR: {error}")

    finally:

        print("\nRequesting safe shutdown...")

        try:

            successful_shutdown = controller.disconnect(
                timeout=3.0
            )

        except Exception as error:

            print(f"Shutdown error: {error}")

        print("=" * 65)
        print("BENCH TEST SUMMARY")
        print("=" * 65)
        print(f"Total samples: {total_samples}")
        print(f"Healthy stopped samples: {healthy_samples}")
        print(f"Clean shutdown: {successful_shutdown}")
        print(f"Software armed: {controller.armed}")

        if successful_shutdown and healthy_samples > 0:
            print("Result: COMPLETED - REVIEW STATUS OUTPUT")
        else:
            print("Result: VERIFICATION INCOMPLETE")

        print("=" * 65)


if __name__ == "__main__":
    main()
    
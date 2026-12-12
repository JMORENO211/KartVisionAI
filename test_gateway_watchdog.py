"""
KartVision AI
Phase 5.1.6.5.2
Independent Gateway Watchdog Test

BENCH ONLY
No physical vehicle or motor control.
All transmitted axis values are zero.
"""

import time
import serial

BRIDGE_PORT = "COM7"
GATEWAY_PORT = "COM6"
BAUD_RATE = 115200


def main():

    bridge = None
    gateway = None
    watchdog_seen = False
    armed_seen = False
    stopped_seen = False

    print("=" * 65)
    print("KARTVISION AI - GATEWAY WATCHDOG TEST")
    print("BENCH ONLY - ZERO STEERING AND THROTTLE")
    print("=" * 65)

    confirmation = input(
        "Confirm kart is powered off and disconnected (YES): "
    )

    if confirmation != "YES":
        print("Test cancelled.")
        return 1

    try:

        gateway = serial.Serial(
            GATEWAY_PORT,
            BAUD_RATE,
            timeout=0.02
        )

        bridge = serial.Serial(
            BRIDGE_PORT,
            BAUD_RATE,
            timeout=0.02,
            write_timeout=0.1
        )

        print("Waiting for initialization...")

        deadline = time.monotonic() + 10

        healthy = False

        while time.monotonic() < deadline:

            line = bridge.readline().decode(
                "utf-8",
                errors="replace"
            ).strip()

            if line.startswith("STAT,0,1,0,"):
                healthy = True
                break

        if not healthy:
            print("[FAIL] Bridge not ready")
            return 1

        print("[PASS] Bridge connected and disarmed")

        bridge.write(b"S\n")

        time.sleep(0.3)

        gateway.reset_input_buffer()

        bridge.write(b"A\n")

        print("Waiting for confirmed arming...")

        deadline = time.monotonic() + 3

        while time.monotonic() < deadline:

            bridge.write(b"D,0,0\n")

            line = bridge.readline().decode(
                "utf-8",
                errors="replace"
            ).strip()

            if line.startswith("STAT,2,1,1,"):

                fields = line.split(",")

                if len(fields) == 10 and fields[-2:] == ["0", "0"]:
                    armed_seen = True
                    break

            time.sleep(0.03)

        if not armed_seen:

            print("[FAIL] Simulated arming not confirmed")
            return 1

        print("[PASS] Simulated neutral armed state")

        print()
        print("UNPLUG THE COM7 BRIDGE USB CABLE NOW.")
        print("LEAVE COM6 GATEWAY CONNECTED.")

        deadline = time.monotonic() + 15

        next_send = time.monotonic()

        bridge_disconnected = False

        while time.monotonic() < deadline:

            if (
                not bridge_disconnected
                and time.monotonic() >= next_send
            ):

                try:
                    bridge.write(b"D,0,0\n")

                    # Drain status bytes to avoid growing buffers.
                    waiting = bridge.in_waiting

                    if waiting:
                        bridge.read(waiting)

                except (serial.SerialException, OSError):

                    bridge_disconnected = True
                    print("[PASS] Bridge connection interrupted")

                next_send = time.monotonic() + 0.05

            line = gateway.readline().decode(
                "utf-8",
                errors="replace"
            ).strip()

            if line:

                print(line)

                if "WATCHDOG:" in line:

                    if "DISARMED AND NEUTRAL" in line:
                        watchdog_seen = True

                if (
                    watchdog_seen
                    and line ==
                    "GATEWAY | STOPPED | Steering: 0 | Throttle: 0"
                ):
                    stopped_seen = True
                    break

        print()
        print("=" * 65)
        print("GATEWAY WATCHDOG TEST SUMMARY")
        print("=" * 65)

        checks = {
            "simulated_arming_confirmed": armed_seen,
            "bridge_disconnection_detected": bridge_disconnected,
            "gateway_watchdog_triggered": watchdog_seen,
            "gateway_neutral_state": stopped_seen,
        }

        for name, passed in checks.items():

            result = "PASS" if passed else "FAIL"

            print(f"[{result}] {name}")

        passed = sum(checks.values())

        print("-" * 65)
        print(f"Checks: {len(checks)}")
        print(f"Passed: {passed}")
        print(f"Failed: {len(checks) - passed}")

        if all(checks.values()):

            print("RESULT: PASS")
            return 0

        print("RESULT: FAIL")
        return 1

    except KeyboardInterrupt:

        print("Test interrupted.")
        return 1

    except (serial.SerialException, OSError) as error:

        print(f"[FAIL] Serial error: {error}")
        return 1

    finally:

        if bridge is not None:

            try:

                if bridge.is_open:
                    bridge.write(b"S\n")

            except (serial.SerialException, OSError):
                pass

            finally:
                bridge.close()

        if gateway is not None:
            gateway.close()

        print("Serial connections closed.")


if __name__ == "__main__":

    raise SystemExit(main())

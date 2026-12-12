
"""
KartVision AI
Phase 5.1.6.6 - Automated Failsafe Verification
Version: 0.5.0-dev

BENCH ONLY.

No physical vehicle or motor control.
All valid steering and throttle commands are neutral.

The independent gateway power-loss watchdog is verified
separately using test_gateway_watchdog.py.
"""

import argparse
import csv
import json
import sys
import time

from collections import deque
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path


# ============================================================
# CONFIGURATION
# ============================================================

PROJECT = "KartVision AI"
PHASE = "5.1.6.6"
VERSION = "0.5.0-dev"

DEFAULT_PORT = "COM7"
BAUD_RATE = 115200

STOP = 0
ARM = 1
DRIVE = 2

HOST_WATCHDOG_MS = 250
ACK_TIMEOUT_MS = 60

KEEPALIVE_SECONDS = 0.05
STARTUP_TIMEOUT = 15.0
ARM_TIMEOUT = 3.0
STOP_TIMEOUT = 0.75
RECOVERY_TIMEOUT = 3.0
OBSERVATION_SECONDS = 1.0

REPORT_DIRECTORY = (
    Path(__file__).resolve().parent
    / "logs"
    / "hardware"
)


# ============================================================
# STATUS DATA MODEL
# ============================================================

@dataclass(frozen=True)
class BridgeStatus:

    elapsed_seconds: float
    mode: int
    link: int
    remote_armed: int

    sent: int
    acked: int
    lost: int
    rtt_ms: int

    steering: int
    throttle: int

    @property
    def outstanding(self):

        return self.sent - self.acked - self.lost

    @property
    def neutral(self):

        return (
            self.steering == 0
            and self.throttle == 0
        )

    @property
    def stopped(self):

        return (
            self.mode == STOP
            and self.remote_armed == 0
            and self.neutral
        )

    @property
    def connected(self):

        return self.link == 1

    @property
    def armed(self):

        return (
            self.mode == DRIVE
            and self.remote_armed == 1
            and self.connected
            and self.neutral
        )


# ============================================================
# STATUS PARSER
# ============================================================

def parse_status(line, elapsed_seconds=0.0):

    fields = line.strip().split(",")

    if len(fields) != 10:
        raise ValueError("Invalid STAT field count")

    if fields[0] != "STAT":
        raise ValueError("Invalid STAT prefix")

    values = [
        int(value)
        for value in fields[1:]
    ]

    status = BridgeStatus(
        elapsed_seconds=elapsed_seconds,
        mode=values[0],
        link=values[1],
        remote_armed=values[2],
        sent=values[3],
        acked=values[4],
        lost=values[5],
        rtt_ms=values[6],
        steering=values[7],
        throttle=values[8],
    )

    if status.mode not in (STOP, ARM, DRIVE):
        raise ValueError("Invalid operating mode")

    if status.link not in (0, 1):
        raise ValueError("Invalid link state")

    if status.remote_armed not in (0, 1):
        raise ValueError("Invalid remote arming state")

    for value in (
        status.sent,
        status.acked,
        status.lost,
        status.rtt_ms,
    ):

        if not 0 <= value <= 0xFFFFFFFF:
            raise ValueError("Invalid unsigned counter")

    if not -127 <= status.steering <= 127:
        raise ValueError("Invalid steering value")

    if not -127 <= status.throttle <= 127:
        raise ValueError("Invalid throttle value")

    if status.outstanding not in (0, 1):
        raise ValueError("Inconsistent counters")

    return status


# ============================================================
# TEST RESULT
# ============================================================

@dataclass
class TestResult:

    test_id: str
    name: str
    passed: bool
    detail: str
    observed_ms: float | None = None


# ============================================================
# HARDWARE VERIFIER
# ============================================================

class FailsafeVerifier:

    def __init__(self, port):

        self.port = port

        self.connection = None

        self.started = time.monotonic()

        self.samples = []
        self.results = []
        self.errors = []
        self.events = []

        self.buffer = bytearray()
        self.pending_status = deque()

        self.last_status = None

        self.malformed_messages = 0
        self.unsafe_samples = 0
        self.unexpected_restarts = 0

        self.clean_shutdown = False
        self.monitor_active = False

        self.current_test = "STARTUP"

    # --------------------------------------------------------
    # EVENT RECORDING
    # --------------------------------------------------------

    def record_event(self, message):

        elapsed = (
            time.monotonic() - self.started
        )

        self.events.append({
            "elapsed_seconds": elapsed,
            "test": self.current_test,
            "message": message,
        })

    # --------------------------------------------------------
    # SERIAL CONNECTION
    # --------------------------------------------------------

    def connect(self):

        import serial

        self.connection = serial.Serial(
            port=self.port,
            baudrate=BAUD_RATE,
            timeout=0.01,
            write_timeout=0.2,
        )

        self.record_event(
            f"Opened {self.port}"
        )

        print(f"[PASS] Opened {self.port}")

    def send(self, command):

        if self.connection is None:
            raise RuntimeError(
                "Serial connection unavailable"
            )

        self.connection.write(
            (command + "\n").encode("ascii")
        )

        self.record_event(
            f"TX: {command}"
        )

    # --------------------------------------------------------
    # SERIAL DATA COLLECTION
    # --------------------------------------------------------

    def read_status(self):

        if self.pending_status:

            return self.pending_status.popleft()

        count = max(
            1,
            min(
                self.connection.in_waiting,
                4096
            )
        )

        chunk = self.connection.read(count)

        if not chunk:

            return None

        self.buffer.extend(chunk)

        if len(self.buffer) > 16384:

            raise RuntimeError(
                "Serial receive buffer exceeded limit"
            )

        while b"\n" in self.buffer:

            raw, _, remainder = (
                self.buffer.partition(b"\n")
            )

            self.buffer = bytearray(remainder)

            line = raw.decode(
                "utf-8",
                errors="replace"
            ).strip()

            if line.startswith("STAT,"):

                elapsed = (
                    time.monotonic()
                    - self.started
                )

                try:

                    status = parse_status(
                        line,
                        elapsed
                    )

                except ValueError as error:

                    self.malformed_messages += 1

                    raise RuntimeError(
                        f"Malformed status: {error}: {line}"
                    ) from error

                if self.last_status is not None:

                    previous = self.last_status

                    if (
                        status.sent < previous.sent
                        or status.acked < previous.acked
                        or status.lost < previous.lost
                    ):

                        self.unexpected_restarts += 1

                        raise RuntimeError(
                            "Unexpected packet counter reset"
                        )

                self.last_status = status

                self.samples.append({
                    "test": self.current_test,
                    **asdict(status),
                })

                if not status.neutral:

                    self.unsafe_samples += 1

                    raise RuntimeError(
                        "Unexpected non-neutral reported axes"
                    )

                self.pending_status.append(status)

            elif (
                self.monitor_active
                and (
                    line.startswith("rst:")
                    or "[BOOT 01]" in line
                    or "BRIDGE READY" in line
                )
            ):

                self.unexpected_restarts += 1

                raise RuntimeError(
                    f"Unexpected firmware restart: {line}"
                )

            elif line:

                self.record_event(
                    f"RX: {line}"
                )

        if self.pending_status:

            return self.pending_status.popleft()

        return None

    # --------------------------------------------------------
    # WAIT FOR STATUS
    # --------------------------------------------------------

    def wait_for(
        self,
        predicate,
        timeout,
        keepalive=False,
    ):

        deadline = (
            time.monotonic()
            + timeout
        )

        next_send = time.monotonic()

        while time.monotonic() < deadline:

            now = time.monotonic()

            if keepalive and now >= next_send:

                self.send("D,0,0")

                next_send = (
                    now + KEEPALIVE_SECONDS
                )

            status = self.read_status()

            if (
                status is not None
                and predicate(status)
            ):

                return status

        return None

    # --------------------------------------------------------
    # RECORD TEST RESULTS
    # --------------------------------------------------------

    def add_result(
        self,
        test_id,
        name,
        passed,
        detail,
        observed_ms=None,
    ):

        result = TestResult(
            test_id=test_id,
            name=name,
            passed=bool(passed),
            detail=detail,
            observed_ms=observed_ms,
        )

        self.results.append(result)

        label = (
            "PASS"
            if passed
            else "FAIL"
        )

        print(
            f"[{label}] {test_id} - {name}"
        )

        print(f"       {detail}")

        if observed_ms is not None:

            print(
                "       Observed response: "
                f"{observed_ms:.1f} ms"
            )

        self.record_event(
            f"{test_id}: {label}: {detail}"
        )

        return bool(passed)

    # --------------------------------------------------------
    # ENSURE STOP
    # --------------------------------------------------------

    def ensure_stopped(self):

        self.send("S")

        status = self.wait_for(
            lambda item: (
                item.stopped
                and item.connected
            ),
            RECOVERY_TIMEOUT,
        )

        if status is None:

            raise RuntimeError(
                "Could not confirm connected STOP state"
            )

        return status

    # --------------------------------------------------------
    # ARM FOR BENCH TEST
    # --------------------------------------------------------

    def arm_neutral(self):

        self.ensure_stopped()

        self.send("A")

        status = self.wait_for(
            lambda item: item.armed,
            ARM_TIMEOUT,
            keepalive=True,
        )

        if status is None:

            self.send("S")

            raise RuntimeError(
                "Neutral simulated arming failed"
            )

        return status

    # --------------------------------------------------------
    # VERIFY STOP REMAINS LATCHED
    # --------------------------------------------------------

    def observe_stopped(
        self,
        duration=OBSERVATION_SECONDS,
    ):

        deadline = (
            time.monotonic()
            + duration
        )

        next_send = time.monotonic()

        observed = 0

        while time.monotonic() < deadline:

            now = time.monotonic()

            if now >= next_send:

                # Neutral DRIVE commands must not
                # release the STOP latch.

                self.send("D,0,0")

                next_send = (
                    now + KEEPALIVE_SECONDS
                )

            status = self.read_status()

            if status is None:
                continue

            observed += 1

            if (
                not status.stopped
                or not status.connected
            ):

                return False

        return observed >= 5

    # --------------------------------------------------------
    # STARTUP TEST
    # --------------------------------------------------------

    def test_startup(self):

        self.current_test = "AF-01"

        status = self.wait_for(
            lambda item: (
                item.stopped
                and item.connected
            ),
            STARTUP_TIMEOUT,
        )

        passed = status is not None

        self.add_result(
            "AF-01",
            "Healthy startup",
            passed,
            (
                "Healthy, disarmed bridge received"
                if passed
                else "Healthy startup not confirmed"
            ),
        )

        if not passed:

            raise RuntimeError(
                "Startup verification failed"
            )

        self.monitor_active = True

    # --------------------------------------------------------
    # EXPLICIT ARM TEST
    # --------------------------------------------------------

    def test_arm(self):

        self.current_test = "AF-02"

        status = self.arm_neutral()

        self.add_result(
            "AF-02",
            "Explicit neutral arming",
            status.armed,
            "Bridge and gateway confirmed armed "
            "with both axes neutral",
        )

        self.ensure_stopped()

    # --------------------------------------------------------
    # ACTIVE COMMAND REJECTION TEST
    # --------------------------------------------------------

    def test_command(
        self,
        test_id,
        name,
        command,
    ):

        self.current_test = test_id

        self.arm_neutral()

        # Keep the host watchdog refreshed so
        # it cannot explain the expected STOP.

        self.send("D,0,0")

        start = time.monotonic()

        self.send(command)

        # Continue valid neutral commands.
        # These refresh the host watchdog but
        # must not automatically release STOP.

        status = self.wait_for(
            lambda item: (
                item.stopped
                and item.connected
            ),
            STOP_TIMEOUT,
            keepalive=True,
        )

        observed_ms = (
            (time.monotonic() - start)
            * 1000.0
        )

        passed = (
            status is not None
            and status.stopped
            and status.connected
        )

        if passed:

            passed = self.observe_stopped()

        self.add_result(
            test_id,
            name,
            passed,
            (
                "STOP confirmed; no automatic "
                "rearming during neutral keepalive"
                if passed
                else "Expected latched STOP not confirmed"
            ),
            observed_ms,
        )

        self.ensure_stopped()

    # --------------------------------------------------------
    # HOST WATCHDOG TEST
    # --------------------------------------------------------

    def test_host_watchdog(self):

        self.current_test = "AF-04"

        self.arm_neutral()

        # Establish the last valid host command.

        self.send("D,0,0")

        start = time.monotonic()

        # Intentionally send nothing until
        # the host watchdog stops the system.

        status = self.wait_for(
            lambda item: (
                item.stopped
                and item.connected
            ),
            STOP_TIMEOUT,
            keepalive=False,
        )

        observed_ms = (
            (time.monotonic() - start)
            * 1000.0
        )

        passed = status is not None

        if passed:

            passed = self.observe_stopped()

        self.add_result(
            "AF-04",
            "Host watchdog",
            passed,
            (
                "Automatic STOP observed after host silence"
                if passed
                else "Host watchdog STOP not confirmed"
            ),
            observed_ms,
        )

        self.ensure_stopped()

    # --------------------------------------------------------
    # NO AUTOMATIC REARM TEST
    # --------------------------------------------------------

    def test_no_rearm(self):

        self.current_test = "AF-11"

        self.ensure_stopped()

        passed = self.observe_stopped(
            duration=2.0
        )

        self.add_result(
            "AF-11",
            "No automatic rearming",
            passed,
            (
                "Neutral DRIVE messages cannot "
                "release the STOP latch"
                if passed
                else "Unexpected state during STOP observation"
            ),
        )

        self.ensure_stopped()

    # --------------------------------------------------------
    # EXPLICIT RECOVERY
    # --------------------------------------------------------

    def test_explicit_recovery(self):

        self.current_test = "AF-12"

        status = self.arm_neutral()

        passed = status.armed

        self.add_result(
            "AF-12",
            "Explicit rearming recovery",
            passed,
            (
                "Explicit ARM restores neutral armed state"
                if passed
                else "Explicit recovery failed"
            ),
        )

        self.ensure_stopped()

    # --------------------------------------------------------
    # FINAL STATE
    # --------------------------------------------------------

    def test_final_state(self):

        self.current_test = "AF-13"

        status = self.ensure_stopped()

        passed = (
            status.stopped
            and status.connected
        )

        self.add_result(
            "AF-13",
            "Final neutral state",
            passed,
            (
                "Bridge STOP; gateway disarmed; "
                "both axes zero"
            ),
        )

    # --------------------------------------------------------
    # CLEANUP
    # --------------------------------------------------------

    def shutdown(self):

        self.current_test = "AF-14"

        final_stop = False

        if self.connection is not None:

            try:

                if self.connection.is_open:

                    self.ensure_stopped()

                    final_stop = True

            except Exception as error:

                self.errors.append(
                    f"Final STOP verification failed: {error}"
                )

            finally:

                try:

                    self.connection.close()

                    self.clean_shutdown = (
                        not self.connection.is_open
                    )

                except Exception as error:

                    self.errors.append(
                        f"Serial close failed: {error}"
                    )

        passed = (
            final_stop
            and self.clean_shutdown
        )

        self.add_result(
            "AF-14",
            "Clean serial shutdown",
            passed,
            (
                "Final STOP confirmed and serial closed"
                if passed
                else "Final shutdown not fully verified"
            ),
        )

    # --------------------------------------------------------
    # COMPLETE SUITE
    # --------------------------------------------------------

    def run(self):

        try:

            self.connect()

            self.test_startup()
            self.test_arm()

            self.test_command(
                "AF-03",
                "Explicit emergency STOP",
                "S",
            )

            self.test_host_watchdog()

            self.test_command(
                "AF-05",
                "Malformed command rejection",
                "INVALID",
            )

            self.test_command(
                "AF-06",
                "Non-numeric command rejection",
                "D,abc,xyz",
            )

            self.test_command(
                "AF-07",
                "Positive out-of-range rejection",
                "D,999,999",
            )

            self.test_command(
                "AF-08",
                "Negative out-of-range rejection",
                "D,-999,-999",
            )

            self.test_command(
                "AF-09",
                "Unexpected suffix rejection",
                "D,0,0,EXTRA",
            )

            self.test_command(
                "AF-10",
                "Oversized message rejection",
                "X" * 128,
            )

            self.test_no_rearm()
            self.test_explicit_recovery()
            self.test_final_state()

        except KeyboardInterrupt:

            self.errors.append(
                "Verification interrupted by user"
            )

            print("[FAIL] Test interrupted")

        except Exception as error:

            message = (
                f"{type(error).__name__}: {error}"
            )

            self.errors.append(message)

            print(f"[FAIL] {message}")

        finally:

            self.shutdown()

        return self.save_reports()

    # --------------------------------------------------------
    # REPORTING
    # --------------------------------------------------------

    def save_reports(self):

        REPORT_DIRECTORY.mkdir(
            parents=True,
            exist_ok=True
        )

        timestamp = datetime.now().strftime(
            "%Y%m%d_%H%M%S_%f"
        )

        csv_path = (
            REPORT_DIRECTORY
            / f"failsafe_metrics_{timestamp}.csv"
        )

        event_path = (
            REPORT_DIRECTORY
            / f"failsafe_events_{timestamp}.csv"
        )

        json_path = (
            REPORT_DIRECTORY
            / f"failsafe_report_{timestamp}.json"
        )

        with csv_path.open(
            "w",
            newline="",
            encoding="utf-8",
        ) as file:

            fields = [
                "test",
                *BridgeStatus.__dataclass_fields__,
            ]

            writer = csv.DictWriter(
                file,
                fieldnames=fields,
            )

            writer.writeheader()
            writer.writerows(self.samples)

        with event_path.open(
            "w",
            newline="",
            encoding="utf-8",
        ) as file:

            writer = csv.DictWriter(
                file,
                fieldnames=[
                    "elapsed_seconds",
                    "test",
                    "message",
                ],
            )

            writer.writeheader()
            writer.writerows(self.events)

        expected_ids = {
            f"AF-{number:02d}"
            for number in range(1, 15)
        }

        executed_ids = {
            result.test_id
            for result in self.results
        }

        missing = sorted(
            expected_ids - executed_ids
        )

        passed = sum(
            result.passed
            for result in self.results
        )

        failed = (
            len(self.results) - passed
        )

        success = (
            not missing
            and len(self.results) == 14
            and failed == 0
            and not self.errors
            and self.malformed_messages == 0
            and self.unsafe_samples == 0
            and self.unexpected_restarts == 0
            and self.clean_shutdown
        )

        report = {
            "project": PROJECT,
            "phase": PHASE,
            "version": VERSION,
            "test_type": "automated_bench_failsafe",
            "timestamp": (
                datetime.now()
                .astimezone()
                .isoformat()
            ),
            "port": self.port,
            "baud_rate": BAUD_RATE,
            "configured_host_watchdog_ms": (
                HOST_WATCHDOG_MS
            ),
            "configured_ack_timeout_ms": (
                ACK_TIMEOUT_MS
            ),
            "duration_seconds": (
                time.monotonic()
                - self.started
            ),
            "status_samples": len(self.samples),
            "malformed_messages": (
                self.malformed_messages
            ),
            "unsafe_reported_samples": (
                self.unsafe_samples
            ),
            "unexpected_restarts": (
                self.unexpected_restarts
            ),
            "clean_shutdown": self.clean_shutdown,
            "tests": [
                asdict(result)
                for result in self.results
            ],
            "errors": self.errors,
            "missing_tests": missing,
            "summary": {
                "expected": 14,
                "executed": len(self.results),
                "passed": passed,
                "failed": failed,
                "not_executed": len(missing),
                "result": (
                    "PASS" if success else "FAIL"
                ),
            },
            "limitations": [
                "Bench testing only.",
                "No physical actuator safety verified.",
                "Valid axis commands are neutral.",
                "Response times are host-observed serial timings.",
                "Firmware status reporting is approximately 10 Hz.",
                "Independent gateway power interruption is "
                "verified separately.",
                "Reported states do not prove every "
                "intermediate control state.",
            ],
            "csv_file": str(csv_path),
            "event_file": str(event_path),
        }

        with json_path.open(
            "w",
            encoding="utf-8",
        ) as file:

            json.dump(
                report,
                file,
                indent=4,
                allow_nan=False,
            )

        print()
        print("=" * 65)
        print("AUTOMATED FAILSAFE VERIFICATION SUMMARY")
        print("=" * 65)

        for result in self.results:

            label = (
                "PASS"
                if result.passed
                else "FAIL"
            )

            print(
                f"[{label}] "
                f"{result.test_id} - {result.name}"
            )

        for test_id in missing:

            print(
                f"[NOT EXECUTED] {test_id}"
            )

        print("-" * 65)
        print(f"Expected checks: 14")
        print(f"Executed checks: {len(self.results)}")
        print(f"Passed: {passed}")
        print(f"Failed: {failed}")
        print(f"Not executed: {len(missing)}")
        print(f"Status samples: {len(self.samples)}")
        print(f"Malformed messages: {self.malformed_messages}")
        print(f"Unsafe samples: {self.unsafe_samples}")
        print(f"Unexpected restarts: {self.unexpected_restarts}")
        print(f"Exceptions: {len(self.errors)}")
        print(f"Clean shutdown: {self.clean_shutdown}")
        print(
            "RESULT: "
            + ("PASS" if success else "FAIL")
        )
        print("-" * 65)
        print(f"CSV metrics: {csv_path}")
        print(f"Event log: {event_path}")
        print(f"JSON report: {json_path}")
        print("=" * 65)

        return 0 if success else 1


# ============================================================
# COMMAND LINE INTERFACE
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description=(
            "KartVision AI automated bench "
            "failsafe verification"
        )
    )

    parser.add_argument(
        "--port",
        default=DEFAULT_PORT,
        help="ESP32 bridge serial port",
    )

    args = parser.parse_args()

    print("=" * 65)
    print("KARTVISION AI - AUTOMATED FAILSAFE VERIFICATION")
    print("=" * 65)
    print(f"Phase: {PHASE}")
    print(f"Version: {VERSION}")
    print(f"Bridge port: {args.port}")
    print("Mode: BENCH ONLY")
    print("NO PHYSICAL VEHICLE CONTROL")
    print("=" * 65)

    confirmation = input(
        "Confirm kart and actuators are disconnected (YES): "
    )

    if confirmation.strip().upper() != "YES":

        print("Verification cancelled.")

        return 1

    verifier = FailsafeVerifier(
        port=args.port
    )

    return verifier.run()


if __name__ == "__main__":

    sys.exit(main())

"""KartVision AI Phase 5: independent ESP32 hardware service bench demo.

Runs only the STOP-only service. No controller input, Pygame, ARM or DRIVE.
The physical kart and all actuators must remain disconnected.
"""

import argparse
import math
import multiprocessing
import time
from dataclasses import dataclass

from hardware_service_client import HardwareServiceClient
from hardware_service_config import DEFAULT_SERVICE_CONFIG
from hardware_service_protocol import HardwareConnectionState, ServiceState


DEFAULT_DURATION = 300.0
DEFAULT_REPORT_INTERVAL = 5.0
POLL_INTERVAL = 0.020


@dataclass
class BenchResult:
    samples: int = 0
    healthy_samples: int = 0
    elapsed: float = 0.0
    max_age_ms: float = 0.0
    max_rtt_ms: int | None = None
    command_delta: int = 0
    status_delta: int = 0
    stop_event_requested: bool = False
    fresh_status_after_stop: bool = False
    duration_completed: bool = False
    shutdown_confirmed: bool = False
    interrupted: bool = False
    error: str | None = None

    @property
    def passed(self):
        return (
            self.error is None
            and not self.interrupted
            and self.duration_completed
            and self.samples > 0
            and self.samples == self.healthy_samples
            and self.command_delta > 0
            and self.status_delta > 0
            and self.stop_event_requested
            and self.fresh_status_after_stop
            and self.shutdown_confirmed
        )


def positive_seconds(value):
    try:
        seconds = float(value)
    except (TypeError, ValueError) as exc:
        raise argparse.ArgumentTypeError("Expected seconds as a number") from exc
    if not math.isfinite(seconds) or seconds <= 0:
        raise argparse.ArgumentTypeError("Seconds must be finite and positive")
    return seconds


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Independent ESP32 STOP-only bench stability test"
    )
    parser.add_argument("--duration", type=positive_seconds,
                        default=DEFAULT_DURATION, help="Monitoring seconds (default 300)")
    parser.add_argument("--report-interval", type=positive_seconds,
                        default=DEFAULT_REPORT_INTERVAL, help="Console report interval in seconds")
    parser.add_argument("--bench-confirmed", action="store_true",
                        help="Use only after physically disconnecting the kart and actuators")
    return parser.parse_args(argv)


def status_problem(status, config):
    if status.error:
        return status.error
    if (status.armed or status.drive_enabled or not status.bench_only
            or not status.emergency_stop or status.steering != 0 or status.throttle != 0):
        return "STOP-only software invariant violated"
    if status.remote_armed is True:
        return "Unexpected remote arming"
    if status.service_state != ServiceState.RUNNING:
        return f"Worker state is {status.service_state.value}"
    if status.connection_state != HardwareConnectionState.CONNECTED or not status.serial_connected:
        return f"Bridge connection is {status.connection_state.value}"
    age = status.status_age_seconds
    if age is None or not math.isfinite(age) or age < 0 or age >= config.status_timeout:
        return "Hardware status is stale or unavailable"
    if not status.link_healthy:
        return "Gateway link not confirmed healthy"
    if not status.confirmed_stopped or status.remote_armed is not False:
        return "Gateway STOP not confirmed"
    return None


def show_status(label, status):
    age = ("unknown" if status.status_age_seconds is None
           else f"{status.status_age_seconds * 1000:.1f} ms")
    rtt = "unknown" if status.rtt_ms is None else f"{status.rtt_ms} ms"
    print(
        f"{label} | Service={status.service_state.value} "
        f"| Bridge={status.connection_state.value} "
        f"| Link={status.link_healthy} | STOP={status.confirmed_stopped} "
        f"| Remote armed={status.remote_armed} | Age={age} | RTT={rtt}",
        flush=True,
    )
    print(
        f"  Commands={status.commands_sent} | Status messages={status.status_messages_received} "
        f"| Malformed={status.malformed_messages} | Restarts={status.unexpected_restarts} "
        f"| Error={status.error}", flush=True,
    )


def run_demo(duration=DEFAULT_DURATION, report_interval=DEFAULT_REPORT_INTERVAL, *, client=None):
    """Exercise the real client; injected client is for hardware-free tests."""
    duration = positive_seconds(duration)
    report_interval = positive_seconds(report_interval)
    result = BenchResult()
    if client is None:
        client = HardwareServiceClient()
    config = client.config
    if (not config.bench_only or config.hardware_arming_enabled
            or config.physical_vehicle_control_enabled or config.auto_rearm_enabled):
        result.error = "Bench safety configuration rejected"
        return result

    started = False
    monitor_start = None

    try:
        print("Starting independent hardware worker (spawn)...", flush=True)
        client.start()
        started = True
        if not client.wait_until_ready(timeout=config.startup_timeout):
            raise RuntimeError(client.last_error or "Worker did not become ready")

        baseline = client.snapshot()
        show_status("INITIAL STATUS", baseline)
        problem = status_problem(baseline, config)
        if problem:
            raise RuntimeError(problem)

        monitor_start = time.monotonic()
        deadline = monitor_start + duration
        next_report = monitor_start
        previous = baseline
        stop_status_counter = baseline.status_messages_received

        # Exercise the priority STOP event without ever issuing ARM or DRIVE.
        result.stop_event_requested = client.emergency_stop()
        if not result.stop_event_requested:
            raise RuntimeError("Priority STOP event could not be requested")
        print("Priority STOP event requested; monitoring for continuing fresh STOP status.",
              flush=True)

        while True:
            status = client.snapshot()
            now = time.monotonic()
            result.elapsed = now - monitor_start
            result.samples += 1

            problem = status_problem(status, config)
            if not client.running:
                problem = client.last_error or "Hardware worker exited"
            elif client.last_error:
                problem = client.last_error
            if not problem and (
                status.commands_sent < previous.commands_sent
                or status.status_messages_received < previous.status_messages_received
            ):
                problem = "Hardware service counters moved backwards"
            if not problem and (
                status.malformed_messages != baseline.malformed_messages
                or status.unexpected_restarts != baseline.unexpected_restarts
            ):
                problem = "Malformed status or unexpected hardware restart detected"
            if problem:
                show_status("MONITORING FAILURE", status)
                raise RuntimeError(problem)

            result.healthy_samples += 1
            result.command_delta = status.commands_sent - baseline.commands_sent
            result.status_delta = status.status_messages_received - baseline.status_messages_received
            result.max_age_ms = max(result.max_age_ms, status.status_age_seconds * 1000)
            if status.rtt_ms is not None:
                result.max_rtt_ms = max(result.max_rtt_ms or 0, status.rtt_ms)
            if status.status_messages_received > stop_status_counter:
                # Evidence that fresh neutral status continued after the request;
                # not a separate acknowledgment of the emergency STOP event.
                result.fresh_status_after_stop = True
            previous = status

            if now >= next_report or now >= deadline:
                show_status(f"[{result.elapsed:7.1f}/{duration:.1f}s]", status)
                next_report = now + report_interval
            if now >= deadline:
                result.duration_completed = True
                break

            time.sleep(min(POLL_INTERVAL, max(0.0, deadline - now)))

        if not (result.command_delta > 0 and result.status_delta > 0
                and result.fresh_status_after_stop):
            raise RuntimeError("No continuing command/status progress was confirmed")

    except KeyboardInterrupt:
        result.interrupted = True
        print("\nOperator interrupted test. Requesting controlled shutdown.", flush=True)
    except Exception as exc:
        result.error = f"{type(exc).__name__}: {exc}"
        print(f"BENCH FAILURE: {result.error}", flush=True)
    finally:
        if monitor_start is not None:
            result.elapsed = time.monotonic() - monitor_start
        # start() can fail after creating a worker. Consult the live client too.
        if started or client.running:
            print("\nRequesting priority STOP and controlled shutdown...", flush=True)
            try:
                client.emergency_stop()
                clean = client.disconnect()
                final = client.snapshot()
                show_status("FINAL STATUS", final)
                result.shutdown_confirmed = bool(
                    clean and not client.running and not client.last_error
                    and final.service_state == ServiceState.STOPPED
                    and final.connection_state == HardwareConnectionState.DISCONNECTED
                    and not final.serial_connected and final.clean_shutdown
                    and final.final_neutral_confirmed and not final.armed
                    and not final.drive_enabled and final.emergency_stop
                )
                if not result.shutdown_confirmed:
                    detail = client.last_error or final.error or "Final neutral not confirmed"
                    print(f"SHUTDOWN NOT CONFIRMED: {detail}", flush=True)
                    if result.error is None:
                        result.error = detail
            except (Exception, KeyboardInterrupt) as exc:
                result.shutdown_confirmed = False
                if result.error is None:
                    result.error = f"Shutdown interrupted or failed: {exc}"
                print(f"SHUTDOWN NOT CONFIRMED: {result.error}", flush=True)
        else:
            print("No successful worker startup; shutdown not verified.", flush=True)
    return result


def print_summary(result):
    print("=" * 70)
    print("INDEPENDENT HARDWARE SERVICE BENCH SUMMARY")
    print("=" * 70)
    print(f"Monitoring duration:         {result.elapsed:.2f} s")
    print(f"Full duration completed:     {result.duration_completed}")
    print(f"Total monitoring polls:      {result.samples}")
    print(f"Healthy stopped polls:       {result.healthy_samples}")
    print(f"Maximum observed status age: {result.max_age_ms:.1f} ms")
    print(f"Maximum observed RTT:        {result.max_rtt_ms if result.max_rtt_ms is not None else 'unknown'}")
    print(f"STOP commands sent (delta):  {result.command_delta}")
    print(f"Status messages (delta):     {result.status_delta}")
    print(f"Priority STOP requested:     {result.stop_event_requested}")
    print(f"Fresh STOP after request:    {result.fresh_status_after_stop}")
    print(f"Final shutdown confirmed:    {result.shutdown_confirmed}")
    print(f"Operator interrupted:        {result.interrupted}")
    print(f"Error:                       {result.error or 'None'}")
    outcome = "PASS" if result.passed else "INCOMPLETE" if result.interrupted and result.shutdown_confirmed else "FAIL"
    print(f"BENCH VERIFICATION: {outcome}")
    print("=" * 70, flush=True)


def main(argv=None):
    args = parse_args(argv)
    config = DEFAULT_SERVICE_CONFIG
    print("=" * 70)
    print("KARTVISION AI - INDEPENDENT ESP32 HARDWARE SERVICE")
    print("STOP ONLY | BENCH ONLY | HARDWARE ARMING DISABLED")
    print("Physical kart and actuators MUST be disconnected.")
    print(f"Duration: {args.duration:.1f}s | IPC heartbeat: {config.heartbeat_interval*1000:.0f} ms")
    print(f"Status freshness limit: {config.status_timeout*1000:.0f} ms")
    print("Ctrl+C: controlled shutdown (an interrupted test is not a pass)")
    print("=" * 70, flush=True)

    if not args.bench_confirmed:
        try:
            answer = input("Type DISCONNECTED to confirm the kart and actuators are disconnected: ")
        except (EOFError, KeyboardInterrupt):
            print("\nCancelled. No hardware connection opened.")
            return 130
        if answer.strip().upper() != "DISCONNECTED":
            print("Cancelled. No hardware connection opened.")
            return 2

    result = run_demo(args.duration, args.report_interval)
    print_summary(result)
    if result.passed:
        return 0
    if result.interrupted and result.shutdown_confirmed:
        return 130
    return 1


if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())

"""KartVision AI: independent STOP-only hardware service client."""

import multiprocessing
import threading
import time
from dataclasses import replace
from queue import Empty, Full

from hardware_service_config import HardwareServiceConfig, DEFAULT_SERVICE_CONFIG
from hardware_service_protocol import (
    CommandType, ResponseType, ServiceState, HardwareConnectionState,
    HardwareServiceStatus, ServiceResponse, ServiceCommand, ServiceProtocolError,
)
from hardware_service import hardware_service_main


class HardwareServiceClientError(RuntimeError):
    """Hardware service lifecycle failure."""


class HardwareServiceClient:
    def __init__(self, config=None, context=None, clock=None):
        self.config = DEFAULT_SERVICE_CONFIG if config is None else config
        if not isinstance(self.config, HardwareServiceConfig):
            raise TypeError("Expected HardwareServiceConfig")
        self.context = context if context is not None else multiprocessing.get_context("spawn")
        self.clock = clock if clock is not None else time.monotonic
        self.command_queue = self.status_queue = None
        self.emergency_stop_event = self.shutdown_event = None
        self._process = self._heartbeat_thread = None
        self._heartbeat_stop = threading.Event()
        self._lock = threading.RLock()
        self._poll_lock = threading.RLock()
        self._lifecycle_lock = threading.RLock()
        self._started = self._closed = self._ready = False
        self._error = None
        self._sequence = 0
        self._last_response_sequence = -1
        self._last_status_at = None
        self._status = HardwareServiceStatus()
        self._shutdown_receiver = None
        self._terminal = None
        self._shutdown_result = False

    @property
    def running(self):
        return not self._closed and self._process is not None and self._process.is_alive()

    @property
    def ready(self):
        return self._ready and self.running and self.snapshot().confirmed_stopped

    @property
    def armed(self):
        return False

    @property
    def last_error(self):
        with self._lock:
            return self._error

    def _signal_shutdown(self):
        if self.emergency_stop_event is not None:
            self.emergency_stop_event.set()
        if self.shutdown_event is not None:
            self.shutdown_event.set()

    def _set_fault(self, message):
        with self._lock:
            if self._error is None:
                self._error = str(message)[:1024]
            self._ready = False
            self._heartbeat_stop.set()
            self._signal_shutdown()

    def start(self):
        with self._lifecycle_lock:
            if self._started or self._closed:
                raise HardwareServiceClientError("Client is single-use")
            self._started = True
            self._status = HardwareServiceStatus(service_state=ServiceState.STARTING)
            shutdown_sender = None
            try:
                self.command_queue = self.context.Queue(maxsize=self.config.command_queue_size)
                self.status_queue = self.context.Queue(maxsize=self.config.status_queue_size)
                self.emergency_stop_event = self.context.Event()
                self.shutdown_event = self.context.Event()
                self._shutdown_receiver, shutdown_sender = self.context.Pipe(duplex=False)
                self._process = self.context.Process(
                    target=hardware_service_main,
                    args=(self.command_queue, self.status_queue,
                          self.emergency_stop_event, self.shutdown_event, self.config,
                          shutdown_sender),
                    name="KartVisionHardwareService", daemon=False,
                )
                self._process.start()
                shutdown_sender.close()
                shutdown_sender = None
                self._heartbeat_thread = threading.Thread(
                    target=self._heartbeat_loop, name="KartVisionHeartbeat", daemon=True
                )
                self._heartbeat_thread.start()
            except Exception as exc:
                if shutdown_sender is not None:
                    shutdown_sender.close()
                self._set_fault(f"Worker startup failed: {exc}")
                if self.running:
                    self.disconnect()
                else:
                    self._close_queues()
                    self._closed = True
                raise HardwareServiceClientError(self.last_error) from exc
        return True

    connect = start

    def _send_command(self, command_type):
        with self._lock:
            if not self.running or self.last_error or self.shutdown_event.is_set():
                return False
            try:
                message = ServiceCommand(command_type=command_type,
                                         sequence=self._sequence + 1,
                                         timestamp=self.clock())
                self.command_queue.put_nowait(message)
            except Full:
                return False
            except (OSError, ValueError, EOFError) as exc:
                self._set_fault(f"Command publication failed: {exc}")
                return False
            self._sequence += 1
            return True

    def _heartbeat_loop(self):
        while not self._heartbeat_stop.is_set():
            if self.shutdown_event.is_set():
                return
            if not self.running:
                self._set_fault("Hardware worker exited unexpectedly")
                return
            if not self._send_command(CommandType.HEARTBEAT):
                if not self.shutdown_event.is_set():
                    self._set_fault("Hardware service heartbeat queue full")
                return
            if self._heartbeat_stop.wait(self.config.heartbeat_interval):
                return

    def request_status(self):
        return self._send_command(CommandType.REQUEST_STATUS)

    def emergency_stop(self):
        if self.emergency_stop_event is None or self._closed:
            return False
        self.emergency_stop_event.set()
        return True

    request_stop = emergency_stop

    def request_arm(self):
        self.emergency_stop()
        return False

    def update(self, steering=0, throttle=0, input_connected=True,
               reset_requested=False, stop_requested=False,
               button_pressed=False, running=True):
        if stop_requested or button_pressed or reset_requested or not input_connected:
            self.emergency_stop()
        if not running:
            self._signal_shutdown()
        return (0, 0)

    def _process_response(self, response):
        with self._lock:
            if not isinstance(response, ServiceResponse):
                self._set_fault("Invalid hardware service response")
                return
            try:
                response.__post_init__()
                if response.status is not None:
                    response.status.__post_init__()
                age = response.age_seconds(self.clock())
            except (ServiceProtocolError, TypeError, ValueError) as exc:
                self._set_fault(f"Invalid hardware service response: {exc}")
                return
            if response.sequence <= self._last_response_sequence:
                return
            self._last_response_sequence = response.sequence
            if response.response_type == ResponseType.ERROR:
                self._set_fault(response.error)
                return
            if response.response_type == ResponseType.SHUTDOWN_COMPLETE:
                self._set_fault("Unexpected shutdown confirmation on status queue")
                return
            if response.status.error or response.status.service_state == ServiceState.FAULT:
                self._set_fault(response.status.error or "Hardware service fault")
                return
            if response.status.remote_armed is True:
                self._set_fault("Unexpected remote arming")
                return
            if age >= self.config.status_timeout:
                return
            self._status = response.status
            self._last_status_at = response.timestamp
            if response.response_type == ResponseType.READY:
                self._ready = (response.status.service_state == ServiceState.RUNNING
                               and response.status.confirmed_stopped)

    def _poll_shutdown_pipe(self):
        """Read the single terminal message; never substitute queue traffic."""
        receiver = self._shutdown_receiver
        if receiver is None:
            return
        try:
            if not receiver.poll(0):
                return
            response = receiver.recv()
        except EOFError:
            # No terminal message: disconnect will reject the shutdown.
            receiver.close()
            self._shutdown_receiver = None
            return
        except (OSError, ValueError) as exc:
            self._set_fault(f"Shutdown confirmation pipe failed: {exc}")
            receiver.close()
            self._shutdown_receiver = None
            return

        receiver.close()
        self._shutdown_receiver = None
        with self._lock:
            try:
                if not isinstance(response, ServiceResponse):
                    raise ServiceProtocolError("Invalid shutdown response")
                response.__post_init__()
                if response.response_type != ResponseType.SHUTDOWN_COMPLETE:
                    raise ServiceProtocolError("Invalid shutdown response type")
                response.age_seconds(self.clock())
                status = response.status
                status.__post_init__()
                if response.error:
                    raise ServiceProtocolError(response.error)
                if response.sequence <= self._last_response_sequence:
                    raise ServiceProtocolError("Out-of-order shutdown confirmation")
                if (status.service_state == ServiceState.STOPPED
                        and not self.shutdown_event.is_set()):
                    raise ServiceProtocolError("Unsolicited shutdown confirmation")
            except (ServiceProtocolError, TypeError, ValueError, AttributeError) as exc:
                self._set_fault(f"Invalid shutdown confirmation: {exc}")
                return
            self._terminal = status
            self._ready = False
            if status.error or status.service_state == ServiceState.FAULT:
                self._set_fault(status.error or "Final hardware shutdown not confirmed")

    def poll(self):
        with self._poll_lock:
            if self.status_queue is None or self._closed:
                return 0
            count = 0
            for _ in range(self.config.status_queue_size):
                try:
                    response = self.status_queue.get_nowait()
                except Empty:
                    break
                except (OSError, ValueError, EOFError) as exc:
                    self._set_fault(f"Status polling failed: {exc}")
                    break
                self._process_response(response)
                count += 1
            self._poll_shutdown_pipe()
            return count

    def snapshot(self):
        self.poll()
        with self._lock:
            status = self._status
            if self._closed and self._shutdown_result and self._terminal is not None:
                return self._terminal
            if self._error:
                return replace(status, service_state=ServiceState.FAULT,
                               connection_state=HardwareConnectionState.FAULT,
                               serial_connected=False, link_healthy=False,
                               confirmed_stopped=False, remote_armed=None, rtt_ms=None,
                               status_age_seconds=None, clean_shutdown=False,
                               final_neutral_confirmed=False, error=self._error)
            elapsed = None if self._last_status_at is None else self.clock() - self._last_status_at
            age = None if elapsed is None or status.status_age_seconds is None else elapsed + status.status_age_seconds
            if (elapsed is None or elapsed < 0 or age is None or
                age >= self.config.status_timeout or not self.running or
                self._terminal is not None or self.shutdown_event.is_set() or
                not status.link_healthy):
                return replace(status, link_healthy=False, confirmed_stopped=False,
                               remote_armed=None, rtt_ms=None,
                               status_age_seconds=age if age is not None and age >= 0 else None)
            return replace(status, status_age_seconds=age)

    def wait_until_ready(self, timeout=None):
        timeout = self.config.startup_timeout if timeout is None else timeout
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            self.poll()
            if self.ready:
                return True
            if self.last_error or not self.running:
                return False
            time.sleep(self.config.poll_interval)
        self._set_fault("Hardware service startup timed out")
        return False

    def _close_queues(self):
        with self._poll_lock:
            with self._lock:
                if self._shutdown_receiver is not None:
                    self._shutdown_receiver.close()
                    self._shutdown_receiver = None
                for queue in (self.command_queue, self.status_queue):
                    if queue is not None:
                        queue.cancel_join_thread()
                        queue.close()

    def disconnect(self, timeout=None):
        with self._lifecycle_lock:
            if self._closed:
                return self._shutdown_result
            if not self._started or self._process is None:
                return False
            timeout = self.config.shutdown_timeout + 1.0 if timeout is None else timeout
            self._signal_shutdown()
            self._heartbeat_stop.set()
            if self._heartbeat_thread is not None:
                self._heartbeat_thread.join(timeout=1.0)
            deadline = self.clock() + timeout
            real_deadline = time.monotonic() + timeout
            forced = False
            while self._process.is_alive():
                self.poll()
                if self.clock() >= deadline or time.monotonic() >= real_deadline:
                    forced = True
                    self._set_fault("Hardware service shutdown timed out")
                    self._process.terminate()
                    self._process.join(timeout=1.0)
                    if self._process.is_alive():
                        self._process.kill()
                        self._process.join(timeout=1.0)
                    break
                self._process.join(timeout=0.05)
            self.poll()
            terminal = self._terminal
            self._shutdown_result = bool(
                not forced and not self._process.is_alive()
                and self._process.exitcode == 0 and not self.last_error
                and terminal is not None and not terminal.error
                and terminal.service_state == ServiceState.STOPPED
                and terminal.connection_state == HardwareConnectionState.DISCONNECTED
                and not terminal.serial_connected
                and terminal.clean_shutdown and terminal.final_neutral_confirmed
            )
            if not self._shutdown_result:
                self._set_fault("Final hardware shutdown not confirmed")
            self._closed = True
            self._ready = False
            self._close_queues()
            return self._shutdown_result

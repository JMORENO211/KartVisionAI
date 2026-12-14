"""
KartVision AI
Phase 5.2.5.6.27 - Independent Hardware Service
Version 0.5.4

Windows-compatible multiprocessing hardware service.

Responsibilities:
- Independent ESP32 hardware supervision
- Interprocess command processing
- Parent application heartbeat monitoring
- Priority emergency STOP event
- Hardware status publication
- Transport fault detection
- Controlled shutdown

Physical vehicle control remains disabled.
"""

import os
import time

from dataclasses import replace
from queue import Empty, Full

from hardware_controller import HardwareController

from hardware_service_config import (
    DEFAULT_SERVICE_CONFIG,
    HardwareServiceConfig,
)

from hardware_service_protocol import (
    CommandType,
    ResponseType,
    ServiceState,
    HardwareConnectionState,
    HardwareServiceStatus,
    ServiceCommand,
    ServiceProtocolError,
    MAX_ERROR_LENGTH,
    create_response,
    status_from_transport,
)


# ============================================================
# SERVICE EXCEPTIONS
# ============================================================

class HardwareServiceError(RuntimeError):
    """Hardware service execution failure."""


class ParentHeartbeatError(HardwareServiceError):
    """Parent application heartbeat expired."""


# ============================================================
# HARDWARE SERVICE
# ============================================================

class HardwareService:

    def __init__(
        self,
        command_queue,
        status_queue,
        emergency_stop_event,
        shutdown_event,
        config=None,
        controller_factory=None,
        clock=None,
        shutdown_sender=None,
    ):

        self.config = (
            config
            if config is not None
            else DEFAULT_SERVICE_CONFIG
        )

        if not isinstance(
            self.config,
            HardwareServiceConfig
        ):

            raise TypeError(
                "config must be HardwareServiceConfig"
            )

        self.shutdown_sender = shutdown_sender
        self._terminal_published = False

        self.command_queue = command_queue

        self.status_queue = status_queue

        self.emergency_stop_event = (
            emergency_stop_event
        )

        self.shutdown_event = shutdown_event

        self.controller_factory = (
            controller_factory
            if controller_factory is not None
            else HardwareController
        )

        self.clock = (
            clock
            if clock is not None
            else time.monotonic
        )

        self.controller = None

        self.state = ServiceState.CREATED

        self.running = False

        self.error = None

        self.stop_reason = "STARTUP"

        self.last_parent_heartbeat = None

        self.last_command_sequence = -1

        self.response_sequence = 0

        self.next_status_at = None

        self.emergency_event_handled = False

        self.ready_published = False

        self.clean_shutdown = False

        self.final_neutral_confirmed = False

        self.process_id = os.getpid()

    # ========================================================
    # ERROR MESSAGE NORMALIZATION
    # ========================================================

    @staticmethod
    def _normalize_error(message):

        return (
            str(message).strip()[:MAX_ERROR_LENGTH]
            or "Unknown hardware service error"
        )

    # ========================================================
    # STATUS SNAPSHOT
    # ========================================================

    def snapshot(self):

        if self.controller is None:

            return HardwareServiceStatus(
                service_state=self.state,
                emergency_stop=True,
                armed=False,
                bench_only=True,
                drive_enabled=False,
                error=self.error,
            )

        transport_snapshot = (
            self.controller.transport.snapshot()
        )

        status = status_from_transport(
            transport_snapshot,
            service_state=self.state
        )

        if self.error is not None:

            status = replace(
                status,
                error=self.error
            )

        return status

    # ========================================================
    # RESPONSE PUBLICATION
    # ========================================================

    def _publish_response(
        self,
        response_type,
        status=None,
        error=None,
        correlation_id=None,
    ):

        self.response_sequence += 1

        response = create_response(

            response_type=response_type,

            sequence=self.response_sequence,

            status=status,

            error=error,

            correlation_id=correlation_id,
        )

        try:

            self.status_queue.put_nowait(
                response
            )

            return True

        except Full:

            # Status publication must never block
            # the hardware supervision loop.

            return False

    def publish_status(
        self,
        correlation_id=None,
    ):

        return self._publish_response(
            ResponseType.STATUS,
            status=self.snapshot(),
            correlation_id=correlation_id
        )

    def publish_error(self, message):

        message = self._normalize_error(
            message
        )

        try:

            status = self.snapshot()

        except Exception:

            status = HardwareServiceStatus(
                service_state=self.state,
                emergency_stop=True,
                error=message
            )

        return self._publish_response(
            ResponseType.ERROR,
            status=status,
            error=message
        )

    # ========================================================
    # SERVICE FAULT HANDLING
    # ========================================================

    def _set_fault(self, message):

        self.error = self._normalize_error(
            message
        )

        self.state = ServiceState.FAULT

        self.running = False

        self.stop_reason = "SERVICE_FAULT"

        if self.controller is not None:

            try:

                self.controller.emergency_stop(
                    self.stop_reason
                )

            except Exception:

                pass

        self.publish_error(
            self.error
        )

    # ========================================================
    # EMERGENCY STOP
    # ========================================================

    def request_stop(
        self,
        reason="EMERGENCY_STOP"
    ):

        self.stop_reason = reason

        if self.controller is not None:

            self.controller.emergency_stop(
                reason
            )

    def _check_emergency_stop_event(self):

        if self.emergency_stop_event.is_set():

            if not self.emergency_event_handled:

                self.request_stop(
                    "PRIORITY_EMERGENCY_STOP"
                )

                self.emergency_event_handled = True

                self.publish_status()

    # ========================================================
    # SHUTDOWN REQUEST
    # ========================================================

    def request_shutdown(self):

        self.request_stop(
            "SHUTDOWN"
        )

        self.running = False

        if self.state != ServiceState.FAULT:

            self.state = ServiceState.STOPPING

    # ========================================================
    # PARENT HEARTBEAT
    # ========================================================

    def _check_parent_heartbeat(self):

        if self.last_parent_heartbeat is None:

            return

        elapsed = (
            self.clock()
            - self.last_parent_heartbeat
        )

        if (
            elapsed
            >= self.config.parent_heartbeat_timeout
        ):

            raise ParentHeartbeatError(
                "Parent application heartbeat expired"
            )

    # ========================================================
    # COMMAND VALIDATION
    # ========================================================

    def _validate_command(self, command):

        if not isinstance(
            command,
            ServiceCommand
        ):

            raise ServiceProtocolError(
                "Invalid incoming service command"
            )

        # Emergency STOP and SHUTDOWN are accepted
        # even if their sequence is older.
        #
        # A stale STOP must never enable movement.

        if command.command_type in (
            CommandType.EMERGENCY_STOP,
            CommandType.SHUTDOWN,
        ):

            self.last_command_sequence = max(
                self.last_command_sequence,
                command.sequence
            )

            return

        if (
            command.sequence
            <= self.last_command_sequence
        ):

            raise ServiceProtocolError(
                "Repeated or out-of-order command"
            )

        age = command.age_seconds(
            now=self.clock()
        )

        if (
            age
            >= self.config.parent_heartbeat_timeout
        ):

            raise ServiceProtocolError(
                "Expired service command"
            )

        self.last_command_sequence = (
            command.sequence
        )

    # ========================================================
    # COMMAND PROCESSING
    # ========================================================

    def process_command(self, command):

        self._validate_command(
            command
        )

        command_type = command.command_type

        if command_type == CommandType.HEARTBEAT:

            # Use the original command timestamp.
            # Delayed queued heartbeats must not
            # extend the parent's lifetime.

            if self.last_parent_heartbeat is None:

                self.last_parent_heartbeat = (
                    command.timestamp
                )

            else:

                self.last_parent_heartbeat = max(
                    self.last_parent_heartbeat,
                    command.timestamp
                )

        elif (
            command_type
            == CommandType.REQUEST_STATUS
        ):

            self.publish_status(
                correlation_id=command.message_id
            )

        elif (
            command_type
            == CommandType.EMERGENCY_STOP
        ):

            self.request_stop(
                "OPERATOR_EMERGENCY_STOP"
            )

            self.publish_status(
                correlation_id=command.message_id
            )

        elif command_type == CommandType.SHUTDOWN:

            self.request_shutdown()

        else:

            raise ServiceProtocolError(
                "Unsupported hardware service command"
            )

    # ========================================================
    # BOUNDED COMMAND QUEUE PROCESSING
    # ========================================================

    def _process_commands(self):

        for _ in range(
            self.config.command_queue_size
        ):

            # Priority events are checked before
            # processing each queued command.

            self._check_emergency_stop_event()

            if self.shutdown_event.is_set():

                self.request_shutdown()

                return

            try:

                command = (
                    self.command_queue.get_nowait()
                )

            except Empty:

                break

            try:

                self.process_command(
                    command
                )

            except ServiceProtocolError as error:

                self.request_stop(
                    "INVALID_IPC_COMMAND"
                )

                self.publish_error(
                    error
                )

            if not self.running:

                break

    # ========================================================
    # HARDWARE CONNECTION SUPERVISION
    # ========================================================

    def _supervise_hardware(self):

        self.controller.update()

        status = self.snapshot()

        if (
            status.connection_state
            == HardwareConnectionState.FAULT
        ):

            raise HardwareServiceError(
                status.error
                or "ESP32 transport fault"
            )

        if status.remote_armed is True:

            self.request_stop(
                "UNEXPECTED_REMOTE_ARM"
            )

            raise HardwareServiceError(
                "Unexpected remote arming"
            )

        if (
            status.armed
            or status.drive_enabled
            or status.steering != 0
            or status.throttle != 0
        ):

            self.request_stop(
                "UNSAFE_SERVICE_STATE"
            )

            raise HardwareServiceError(
                "STOP-only safety invariant violated"
            )

        if (
            status.connected
            and status.link_healthy
            and status.confirmed_stopped
            and status.remote_armed is False
        ):

            if self.state == ServiceState.STARTING:

                self.state = ServiceState.RUNNING

            if not self.ready_published:

                self.ready_published = (
                    self._publish_response(
                        ResponseType.READY,
                        status=self.snapshot()
                    )
                )

    # ========================================================
    # SERVICE STARTUP
    # ========================================================

    def start(self):

        if self.state != ServiceState.CREATED:

            raise HardwareServiceError(
                "Hardware service already started"
            )

        self.state = ServiceState.STARTING

        self.running = True

        self.last_parent_heartbeat = (
            self.clock()
        )

        self.next_status_at = (
            self.clock()
        )

        self.controller = (
            self.controller_factory()
        )

        self.controller.connect()

        self.request_stop(
            "SERVICE_STARTUP"
        )

        self.publish_status()

    # ========================================================
    # PERIODIC STATUS PUBLICATION
    # ========================================================

    def _publish_periodic_status(self):

        now = self.clock()

        if self.next_status_at is None:

            self.next_status_at = now

        if now >= self.next_status_at:

            self.publish_status()

            self.next_status_at = (
                now
                + self.config.status_interval
            )

    # ========================================================
    # MAIN SERVICE LOOP
    # ========================================================

    def run(self):

        startup_deadline = (
            self.clock()
            + self.config.startup_timeout
        )

        try:

            self.start()

            while self.running:

                self._check_emergency_stop_event()

                if self.shutdown_event.is_set():

                    self.request_shutdown()

                    break

                self._check_parent_heartbeat()

                self._process_commands()

                if not self.running:

                    break

                self._check_parent_heartbeat()

                self._supervise_hardware()

                if (
                    self.state == ServiceState.STARTING
                    and self.clock() >= startup_deadline
                ):

                    raise HardwareServiceError(
                        "Hardware service startup timeout"
                    )

                self._publish_periodic_status()

                self.shutdown_event.wait(
                    self.config.poll_interval
                )

        except KeyboardInterrupt:

            self.request_shutdown()

        except Exception as error:

            self._set_fault(
                f"{type(error).__name__}: {error}"
            )

        finally:

            self.close()

    # ========================================================
    # CONTROLLED SERVICE SHUTDOWN
    # ========================================================

    def close(self):

        previous_fault = (
            self.state == ServiceState.FAULT
        )

        self.running = False

        if not previous_fault:

            self.state = ServiceState.STOPPING

        shutdown_confirmed = False

        if self.controller is not None:

            try:

                shutdown_confirmed = (
                    self.controller.disconnect(
                        timeout=(
                            self.config.shutdown_timeout
                        )
                    )
                )

            except Exception as error:

                self._set_fault(
                    f"Shutdown error: {error}"
                )

        if self.controller is not None:

            try:

                transport_snapshot = (
                    self.controller.transport.snapshot()
                )

                self.clean_shutdown = (
                    transport_snapshot.clean_shutdown
                )

                self.final_neutral_confirmed = bool(

                    shutdown_confirmed

                    and transport_snapshot.clean_shutdown

                    and transport_snapshot
                    .final_neutral_confirmed

                    and transport_snapshot
                    .connection_state.value
                    == "DISCONNECTED"
                )

            except Exception as error:

                self._set_fault(
                    f"Shutdown snapshot error: {error}"
                )

        if (
            previous_fault
            or self.state == ServiceState.FAULT
            or not shutdown_confirmed
            or not self.final_neutral_confirmed
        ):

            self.state = ServiceState.FAULT

            if self.error is None:

                self.error = (
                    "Final hardware shutdown "
                    "not confirmed"
                )

        else:

            self.state = ServiceState.STOPPED

        try:

            final_status = self.snapshot()

            final_status = replace(

                final_status,

                clean_shutdown=self.clean_shutdown,

                final_neutral_confirmed=(
                    self.final_neutral_confirmed
                ),
            )

        except Exception as error:

            self.state = ServiceState.FAULT

            final_status = HardwareServiceStatus(

                service_state=ServiceState.FAULT,

                connection_state=(
                    HardwareConnectionState.FAULT
                ),

                emergency_stop=True,

                clean_shutdown=self.clean_shutdown,

                final_neutral_confirmed=False,

                error=self._normalize_error(error),
            )

        self._publish_shutdown_confirmation(final_status)

    def _publish_shutdown_confirmation(self, status):
        """Send exactly one final response outside the bounded status queue."""
        if self._terminal_published:
            return False
        self._terminal_published = True

        # Preserve standalone worker use and existing worker unit tests.
        # Production clients always supply a dedicated pipe.
        if self.shutdown_sender is None:
            return self._publish_response(
                ResponseType.SHUTDOWN_COMPLETE, status=status
            )

        self.response_sequence += 1
        try:
            response = create_response(
                ResponseType.SHUTDOWN_COMPLETE,
                sequence=self.response_sequence,
                status=status,
            )
            self.shutdown_sender.send(response)
            return True
        except (OSError, ValueError, EOFError) as exc:
            self.state = ServiceState.FAULT
            self.error = self._normalize_error(
                f"Shutdown confirmation delivery failed: {exc}"
            )
            return False
        finally:
            self.shutdown_sender.close()


# ============================================================
# MULTIPROCESSING ENTRY POINT
# ============================================================

def hardware_service_main(
    command_queue,
    status_queue,
    emergency_stop_event,
    shutdown_event,
    config=None,
    shutdown_sender=None,
):

    service = HardwareService(

        command_queue=command_queue,

        status_queue=status_queue,

        emergency_stop_event=emergency_stop_event,

        shutdown_event=shutdown_event,

        config=config,
        shutdown_sender=shutdown_sender,
    )

    try:
        service.run()
    finally:
        if shutdown_sender is not None:
            shutdown_sender.close()


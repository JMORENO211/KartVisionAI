
"""
KartVision AI
Phase 4E - Safety Controller
Version 0.4.5-dev
"""


class SafetyController:

    def __init__(self):
        self.emergency_stop = True
        self.stop_reason = "STARTUP"

    @property
    def armed(self):
        return not self.emergency_stop

    def stop(self, reason="EMERGENCY_STOP"):
        self.emergency_stop = True
        self.stop_reason = reason

    def update(
        self,
        connected,
        neutral,
        reset_requested=False,
        stop_requested=False,
        button_pressed=False,
        running=True
    ):

        # Shutdown always blocks movement.
        if not running:
            self.stop("SHUTDOWN")

        # Connection loss blocks movement.
        elif not connected:
            self.stop("DISCONNECTED")

        # Stop requests take priority over arming.
        elif stop_requested or button_pressed:
            self.stop("EMERGENCY_STOP")

        # Arming requires a deliberate neutral reset.
        elif reset_requested and neutral:
            self.emergency_stop = False
            self.stop_reason = None

        return self.emergency_stop

    def filter_commands(
        self,
        steering,
        throttle,
        connected
    ):

        if not connected:
            self.stop("DISCONNECTED")

        if self.emergency_stop:
            return 0, 0

        return steering, throttle

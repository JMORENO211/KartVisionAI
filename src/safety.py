
class SafetyController:

    def __init__(self):
        self.emergency_stop = True

    @property
    def armed(self):
        return not self.emergency_stop

    def stop(self):
        self.emergency_stop = True

    def update(
        self,
        connected,
        neutral,
        reset_requested=False,
        stop_requested=False,
        button_pressed=False,
        running=True
    ):

        # Safety conditions always take priority.
        if (
            stop_requested
            or not connected
            or button_pressed
            or not running
        ):
            self.stop()

        # Arming requires a deliberate reset
        # while the controller is neutral.
        elif reset_requested and neutral:
            self.emergency_stop = False

        return self.emergency_stop

    def filter_commands(
        self,
        steering,
        throttle,
        connected
    ):

        if not connected:
            self.stop()

        if self.emergency_stop:
            return 0, 0

        return steering, throttle

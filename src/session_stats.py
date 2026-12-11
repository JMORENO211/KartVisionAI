
"""
KartVision AI
Phase 4E - Session Statistics
"""

import math

from time import monotonic


class SessionStats:

    def __init__(self):

        self.reset()

    def reset(self):

        self.start_time = monotonic()
        self.last_sample_time = None
        self.first_sample_time = None

        self.total_samples = 0
        self.connected_samples = 0
        self.armed_samples = 0

        self.active_samples = 0
        self.neutral_samples = 0

        self.forward_samples = 0
        self.reverse_samples = 0

        self.left_samples = 0
        self.right_samples = 0

        self.steering_sum = 0.0
        self.throttle_sum = 0.0

        self.peak_steering = 0.0
        self.peak_throttle = 0.0

        self.emergency_stops = 0
        self.disconnects = 0
        self.arm_events = 0

        self.previous_stop = True
        self.previous_connected = False
        self.previous_armed = False

    @staticmethod
    def clamp(value):

        value = float(value)

        if not math.isfinite(value):
            raise ValueError(
                "Statistic value must be finite"
            )

        return max(
            -100.0,
            min(100.0, value)
        )

    def update_status(
        self,
        connected,
        armed,
        emergency_stop
    ):

        connected = bool(connected)
        emergency_stop = bool(emergency_stop)

        armed = (
            bool(armed)
            and connected
            and not emergency_stop
        )

        # Count emergency stop transitions.

        if (
            emergency_stop
            and not self.previous_stop
        ):

            self.emergency_stops += 1

        # Count connection losses.

        if (
            self.previous_connected
            and not connected
        ):

            self.disconnects += 1

        # Count successful arming transitions.

        if (
            armed
            and not self.previous_armed
        ):

            self.arm_events += 1

        self.previous_stop = emergency_stop
        self.previous_connected = connected
        self.previous_armed = armed

    def update(
        self,
        steering,
        throttle,
        connected=True,
        armed=False,
        emergency_stop=False,
        timestamp=None
    ):

        now = (
            monotonic()
            if timestamp is None
            else float(timestamp)
        )

        if not math.isfinite(now):
            raise ValueError(
                "Invalid sample timestamp"
            )

        if self.last_sample_time is not None:

            if now <= self.last_sample_time:

                raise ValueError(
                    "Sample timestamps must increase"
                )

        steering = self.clamp(steering)
        throttle = self.clamp(throttle)

        connected = bool(connected)
        emergency_stop = bool(emergency_stop)

        armed = (
            bool(armed)
            and connected
            and not emergency_stop
        )

        self.update_status(
            connected,
            armed,
            emergency_stop
        )

        if self.first_sample_time is None:

            self.first_sample_time = now

        self.last_sample_time = now

        self.total_samples += 1

        if connected:

            self.connected_samples += 1

        if armed:

            self.armed_samples += 1

        # Measure effective commands only.

        if not armed:

            steering = 0.0
            throttle = 0.0

        self.steering_sum += abs(steering)
        self.throttle_sum += abs(throttle)

        self.peak_steering = max(
            self.peak_steering,
            abs(steering)
        )

        self.peak_throttle = max(
            self.peak_throttle,
            abs(throttle)
        )

        if steering != 0 or throttle != 0:

            self.active_samples += 1

        else:

            self.neutral_samples += 1

        if throttle > 0:

            self.forward_samples += 1

        elif throttle < 0:

            self.reverse_samples += 1

        if steering < 0:

            self.left_samples += 1

        elif steering > 0:

            self.right_samples += 1

    @property
    def elapsed_seconds(self):

        return max(
            0.0,
            monotonic() - self.start_time
        )

    @property
    def elapsed_formatted(self):

        seconds = int(self.elapsed_seconds)

        hours, remainder = divmod(
            seconds,
            3600
        )

        minutes, seconds = divmod(
            remainder,
            60
        )

        return (
            f"{hours:02d}:"
            f"{minutes:02d}:"
            f"{seconds:02d}"
        )

    @property
    def average_steering(self):

        if self.total_samples == 0:
            return 0.0

        return (
            self.steering_sum
            / self.total_samples
        )

    @property
    def average_throttle(self):

        if self.total_samples == 0:
            return 0.0

        return (
            self.throttle_sum
            / self.total_samples
        )

    @property
    def activity_percentage(self):

        if self.total_samples == 0:
            return 0.0

        return (
            self.active_samples
            / self.total_samples
        ) * 100

    @property
    def connection_percentage(self):

        if self.total_samples == 0:
            return 0.0

        return (
            self.connected_samples
            / self.total_samples
        ) * 100

    @property
    def armed_percentage(self):

        if self.total_samples == 0:
            return 0.0

        return (
            self.armed_samples
            / self.total_samples
        ) * 100

    @property
    def sampling_rate(self):

        if self.total_samples < 2:
            return 0.0

        duration = (
            self.last_sample_time
            - self.first_sample_time
        )

        if duration <= 0:
            return 0.0

        return (
            self.total_samples - 1
        ) / duration

    def summary(self):

        return {

            "elapsed_seconds":
                round(self.elapsed_seconds, 2),

            "elapsed_formatted":
                self.elapsed_formatted,

            "total_samples":
                self.total_samples,

            "connected_samples":
                self.connected_samples,

            "armed_samples":
                self.armed_samples,

            "sampling_rate":
                round(self.sampling_rate, 2),

            "average_steering":
                round(self.average_steering, 2),

            "average_throttle":
                round(self.average_throttle, 2),

            "peak_steering":
                self.peak_steering,

            "peak_throttle":
                self.peak_throttle,

            "activity_percentage":
                round(self.activity_percentage, 2),

            "connection_percentage":
                round(self.connection_percentage, 2),

            "armed_percentage":
                round(self.armed_percentage, 2),

            "active_samples":
                self.active_samples,

            "neutral_samples":
                self.neutral_samples,

            "forward_samples":
                self.forward_samples,

            "reverse_samples":
                self.reverse_samples,

            "left_samples":
                self.left_samples,

            "right_samples":
                self.right_samples,

            "emergency_stops":
                self.emergency_stops,

            "disconnects":
                self.disconnects,

            "arm_events":
                self.arm_events
        }

"""
KartVision AI
Phase 4E - Live Telemetry Charts
"""

import math
import pygame

from collections import deque
from time import monotonic

from dashboard_config import (
    CHART_HISTORY_SECONDS,
    CHART_MAX_SAMPLES,
    TELEMETRY_HZ,
    PANEL,
    BORDER,
    GRID,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    STEERING_COLOR,
    THROTTLE_COLOR,
    BORDER_RADIUS,
    FONT_NAME
)


class LiveCharts:

    def __init__(self):

        self.history_seconds = CHART_HISTORY_SECONDS
        self.max_samples = CHART_MAX_SAMPLES

        self.sample_interval = 1.0 / TELEMETRY_HZ

        self.samples = deque(
            maxlen=self.max_samples
        )

        self.last_sample_time = None

        self.title_font = pygame.font.SysFont(
            FONT_NAME,
            20,
            bold=True
        )

        self.label_font = pygame.font.SysFont(
            FONT_NAME,
            14
        )

        self.value_font = pygame.font.SysFont(
            FONT_NAME,
            24,
            bold=True
        )

    @staticmethod
    def clamp(value):

        value = float(value)

        if not math.isfinite(value):
            raise ValueError(
                "Chart value must be finite"
            )

        return max(
            -100.0,
            min(100.0, value)
        )

    def update(
        self,
        steering,
        throttle,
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

            elapsed = now - self.last_sample_time

            if elapsed < 0:
                raise ValueError(
                    "Timestamps must be monotonic"
                )

            if elapsed < self.sample_interval - 1e-9:
                return False

        steering = self.clamp(steering)
        throttle = self.clamp(throttle)

        self.samples.append(
            (now, steering, throttle)
        )

        self.last_sample_time = now

        self.prune(now)

        return True

    def prune(self, now):

        cutoff = now - self.history_seconds

        while self.samples:

            if self.samples[0][0] >= cutoff:
                break

            self.samples.popleft()

    def clear(self):

        self.samples.clear()
        self.last_sample_time = None

    @property
    def sample_count(self):

        return len(self.samples)

    @property
    def steering_history(self):

        return [
            sample[1]
            for sample in self.samples
        ]

    @property
    def throttle_history(self):

        return [
            sample[2]
            for sample in self.samples
        ]

    def draw_text(
        self,
        surface,
        text,
        font,
        color,
        position
    ):

        rendered = font.render(
            str(text),
            True,
            color
        )

        surface.blit(
            rendered,
            position
        )

    def draw_chart(
        self,
        surface,
        rect,
        title,
        sample_index,
        color,
        now
    ):

        rect = pygame.Rect(rect)

        pygame.draw.rect(
            surface,
            PANEL,
            rect,
            border_radius=BORDER_RADIUS
        )

        pygame.draw.rect(
            surface,
            BORDER,
            rect,
            width=1,
            border_radius=BORDER_RADIUS
        )

        self.draw_text(
            surface,
            title,
            self.title_font,
            TEXT_PRIMARY,
            (rect.x + 16, rect.y + 12)
        )

        latest = (
            self.samples[-1][sample_index]
            if self.samples
            else None
        )

        value_text = (
            f"{latest:+.0f}%"
            if latest is not None
            else "--"
        )

        value_surface = self.value_font.render(
            value_text,
            True,
            color
        )

        surface.blit(
            value_surface,
            (
                rect.right
                - value_surface.get_width()
                - 16,
                rect.y + 10
            )
        )

        plot = pygame.Rect(
            rect.x + 60,
            rect.y + 52,
            rect.width - 80,
            rect.height - 88
        )

        if plot.width <= 0 or plot.height <= 0:
            return

        # Horizontal percentage grid

        for value in (100, 50, 0, -50, -100):

            y = plot.top + (
                (100 - value) / 200
            ) * plot.height

            y = int(y)

            pygame.draw.line(
                surface,
                BORDER if value == 0 else GRID,
                (plot.left, y),
                (plot.right, y),
                2 if value == 0 else 1
            )

            self.draw_text(
                surface,
                f"{value}%",
                self.label_font,
                TEXT_SECONDARY,
                (rect.x + 8, y - 8)
            )

        # Vertical time grid

        for seconds in range(
            0,
            self.history_seconds + 1,
            5
        ):

            x = plot.right - (
                seconds / self.history_seconds
            ) * plot.width

            x = int(x)

            pygame.draw.line(
                surface,
                GRID,
                (x, plot.top),
                (x, plot.bottom),
                1
            )

            label = (
                "Now"
                if seconds == 0
                else f"-{seconds}s"
            )

            label_surface = self.label_font.render(
                label,
                True,
                TEXT_SECONDARY
            )

            surface.blit(
                label_surface,
                (
                    x - label_surface.get_width() // 2,
                    plot.bottom + 8
                )
            )

        # Convert telemetry into chart coordinates

        segments = []
        points = []
        previous_time = None

        for sample in self.samples:

            timestamp = sample[0]
            value = sample[sample_index]

            age = now - timestamp

            if age < 0 or age > self.history_seconds:
                continue

            # Do not connect across missing samples.

            if previous_time is not None:

                if timestamp - previous_time > (
                    self.sample_interval * 2.5
                ):

                    if points:
                        segments.append(points)

                    points = []

            x = plot.right - (
                age / self.history_seconds
            ) * plot.width

            y = plot.top + (
                (100 - value) / 200
            ) * plot.height

            points.append(
                (int(x), int(y))
            )

            previous_time = timestamp

        if points:
            segments.append(points)

        old_clip = surface.get_clip()

        try:

            surface.set_clip(
                plot.inflate(2, 2).clip(old_clip)
            )

            for segment in segments:

                if len(segment) >= 2:

                    pygame.draw.lines(
                        surface,
                        color,
                        False,
                        segment,
                        2
                    )

                elif len(segment) == 1:

                    pygame.draw.circle(
                        surface,
                        color,
                        segment[0],
                        3
                    )

        finally:

            surface.set_clip(old_clip)

    def draw(
        self,
        surface,
        steering_rect,
        throttle_rect,
        timestamp=None
    ):

        now = (
            monotonic()
            if timestamp is None
            else float(timestamp)
        )

        self.prune(now)

        self.draw_chart(
            surface,
            steering_rect,
            "LIVE STEERING",
            1,
            STEERING_COLOR,
            now
        )

        self.draw_chart(
            surface,
            throttle_rect,
            "LIVE THROTTLE",
            2,
            THROTTLE_COLOR,
            now
        )

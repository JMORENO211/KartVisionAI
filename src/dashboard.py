
"""
KartVision AI
Phase 4E - Enhanced Dashboard
Version 0.4.5

Features:
- Xbox and Arduino controller visualization
- Hardware connection indicators
- Safety-state classification
- Live steering and throttle charts
- Session analytics
- Telemetry recording status
- Active telemetry CSV filename
- FPS monitoring

Visualization only.
Safety enforcement remains in safety.py.
"""

import math
import pygame

from dashboard_config import *
from dashboard_state import DashboardState
from live_charts import LiveCharts
from session_stats import SessionStats


class Dashboard:

    # ======================================
    # INITIALIZATION
    # ======================================

    def __init__(self, screen):

        self.screen = screen

        self.font_title = pygame.font.SysFont(
            FONT_NAME, FONT_TITLE, bold=True
        )

        self.font_heading = pygame.font.SysFont(
            FONT_NAME, FONT_HEADING, bold=True
        )

        self.font_body = pygame.font.SysFont(
            FONT_NAME, FONT_BODY
        )

        self.font_small = pygame.font.SysFont(
            FONT_NAME, FONT_SMALL
        )

        self.font_metric = pygame.font.SysFont(
            FONT_NAME, FONT_METRIC, bold=True
        )

        self.font_status = pygame.font.SysFont(
            FONT_NAME, 26, bold=True
        )

    # ======================================
    # TEXT DRAWING UTILITY
    # ======================================

    def text(
        self,
        value,
        position,
        color=TEXT_PRIMARY,
        font=None,
        center=False,
        right=False
    ):

        font = font or self.font_body

        rendered = font.render(
            str(value),
            True,
            color
        )

        rect = rendered.get_rect()

        if center:

            rect.center = position

        elif right:

            rect.topright = position

        else:

            rect.topleft = position

        self.screen.blit(
            rendered,
            rect
        )

    # ======================================
    # TEXT WIDTH MANAGEMENT
    # ======================================

    def fit_text(
        self,
        value,
        max_width,
        font=None
    ):

        font = font or self.font_body

        value = str(value)

        if max_width <= 0:
            return ""

        if font.size(value)[0] <= max_width:
            return value

        # Preserve the end of long filenames,
        # including their timestamp and extension.

        ellipsis = "..."

        if font.size(ellipsis)[0] > max_width:
            return ""

        while value:

            candidate = ellipsis + value

            if font.size(candidate)[0] <= max_width:
                return candidate

            value = value[1:]

        return ellipsis

    # ======================================
    # PANEL DRAWING UTILITY
    # ======================================

    def panel(
        self,
        rect,
        color=PANEL,
        border_color=BORDER
    ):

        rect = pygame.Rect(rect)

        pygame.draw.rect(
            self.screen,
            color,
            rect,
            border_radius=BORDER_RADIUS
        )

        pygame.draw.rect(
            self.screen,
            border_color,
            rect,
            width=1,
            border_radius=BORDER_RADIUS
        )

        return rect

    # ======================================
    # HARDWARE STATUS CARD
    # ======================================

    def status_card(
        self,
        rect,
        label,
        active,
        active_text="ONLINE",
        inactive_text="OFFLINE",
        inactive_color=TEXT_MUTED
    ):

        rect = self.panel(rect)

        color = (
            GREEN
            if active
            else inactive_color
        )

        self.text(
            label,
            (rect.x + 16, rect.y + 12),
            TEXT_SECONDARY,
            self.font_small
        )

        pygame.draw.circle(
            self.screen,
            color,
            (rect.x + 20, rect.y + 51),
            5
        )

        self.text(
            active_text if active else inactive_text,
            (rect.x + 34, rect.y + 40),
            color,
            self.font_body
        )

    # ======================================
    # SESSION METRIC CARD
    # ======================================

    def metric_card(
        self,
        rect,
        label,
        value,
        color=TEXT_PRIMARY
    ):

        rect = self.panel(
            rect,
            PANEL_SECONDARY
        )

        self.text(
            label,
            (rect.x + 12, rect.y + 10),
            TEXT_SECONDARY,
            self.font_small
        )

        self.text(
            value,
            (rect.x + 12, rect.y + 32),
            color,
            self.font_status
        )

    # ======================================
    # APPLICATION HEADER
    # ======================================

    def draw_header(self, state):

        self.text(
            APP_NAME,
            (24, 14),
            WHITE,
            self.font_title
        )

        self.text(
            f"{APP_SUBTITLE} | v{VERSION}",
            (26, 68),
            TEXT_SECONDARY,
            self.font_body
        )

        status = state.safety_status

        if status == "EMERGENCY STOP":

            color = RED
            background = DANGER_BACKGROUND

        elif status == "ARMED":

            color = GREEN
            background = SUCCESS_BACKGROUND

        elif status == "DISCONNECTED":

            color = TEXT_SECONDARY
            background = PANEL_SECONDARY

        else:

            color = YELLOW
            background = WARNING_BACKGROUND

        # Safety status indicator.

        self.panel(
            (1110, 20, 220, 60),
            background,
            color
        )

        self.text(
            status,
            (1220, 50),
            color,
            self.font_heading,
            center=True
        )

        # Bench mode indicator.

        self.panel(
            (1346, 20, 230, 60),
            WARNING_BACKGROUND,
            YELLOW
        )

        self.text(
            "BENCH MODE",
            (1461, 50),
            YELLOW,
            self.font_heading,
            center=True
        )

    # ======================================
    # HARDWARE CONNECTIVITY
    # ======================================

    def draw_hardware(self, state):

        # ======================================
        # INPUT CONTROLLER STATUS
        # ======================================

        xbox_selected = (
            state.input_source == "xbox"
        )

        arduino_selected = (
            state.input_source == "arduino"
        )

        xbox_inactive_text = (
            "OFFLINE" if xbox_selected else "STANDBY"
        )

        xbox_inactive_color = (
            RED if xbox_selected else TEXT_SECONDARY
        )

        arduino_inactive_text = (
            "OFFLINE" if arduino_selected else "STANDBY"
        )

        arduino_inactive_color = (
            RED if arduino_selected else TEXT_SECONDARY
        )

        # ======================================
        # DEFAULT ESP32 DISPLAY
        # ======================================

        bridge_online = False
        bridge_active_text = "ONLINE"
        bridge_inactive_text = "NOT VERIFIED"
        bridge_inactive_color = YELLOW

        gateway_online = False
        gateway_active_text = "STOPPED"
        gateway_inactive_text = "NOT VERIFIED"
        gateway_inactive_color = YELLOW

        # ======================================
        # LIVE ESP32 STATUS
        # ======================================

        if state.hardware_monitoring_active:

            connection = (
                state.hardware_connection_state
            )

            fresh = state.hardware_status_fresh

            if connection == "FAULT":

                bridge_inactive_text = "FAULT"
                bridge_inactive_color = RED

                gateway_inactive_text = "UNCONFIRMED"
                gateway_inactive_color = YELLOW

            elif not fresh:

                bridge_inactive_text = "STALE"
                gateway_inactive_text = "UNKNOWN"

            elif connection == "CONNECTING":

                bridge_inactive_text = "CONNECTING"
                gateway_inactive_text = "WAITING"

            elif connection == "STOPPING":

                bridge_inactive_text = "STOPPING"
                gateway_inactive_text = "UNCONFIRMED"

            elif connection == "CONNECTED":

                bridge_online = bool(
                    state.bridge_connected
                )

                if bridge_online:

                    if (
                        state.hardware_rtt_display
                        != "N/A"
                    ):

                        bridge_active_text = (
                            state.hardware_rtt_display
                        )

                    else:

                        bridge_active_text = "ONLINE"

                else:

                    bridge_inactive_text = "OFFLINE"
                    bridge_inactive_color = RED

                if state.hardware_remote_armed is True:

                    gateway_inactive_text = (
                        "UNEXPECTED ARM"
                    )

                    gateway_inactive_color = RED

                elif not state.hardware_link_healthy:

                    gateway_inactive_text = "LINK LOST"
                    gateway_inactive_color = RED

                elif (
                    state.hardware_gateway_status
                    == "STOPPED"
                ):

                    gateway_online = True
                    gateway_active_text = "STOPPED"

                else:

                    gateway_inactive_text = (
                        "UNCONFIRMED"
                    )

                    gateway_inactive_color = YELLOW

            else:

                bridge_inactive_text = "DISCONNECTED"
                bridge_inactive_color = TEXT_SECONDARY

                gateway_inactive_text = "UNKNOWN"
                gateway_inactive_color = TEXT_SECONDARY

        # ======================================
        # HARDWARE STATUS CARDS
        # ======================================

        devices = [

            (
                "XBOX CONTROLLER",
                state.xbox_connected,
                "ONLINE",
                xbox_inactive_text,
                xbox_inactive_color
            ),

            (
                "ARDUINO UNO",
                state.arduino_connected,
                "ONLINE",
                arduino_inactive_text,
                arduino_inactive_color
            ),

            (
                "ESP32 BRIDGE",
                bridge_online,
                bridge_active_text,
                bridge_inactive_text,
                bridge_inactive_color
            ),

            (
                "ESP32 GATEWAY",
                gateway_online,
                gateway_active_text,
                gateway_inactive_text,
                gateway_inactive_color
            ),

            (
                "MARIO KART",
                state.vehicle_connected,
                "CONNECTED",
                "DISCONNECTED",
                TEXT_SECONDARY
            ),

            (
                "AI VISION",
                state.vision_active,
                "ACTIVE",
                "NOT ENABLED",
                TEXT_SECONDARY
            )
        ]

        for index, device in enumerate(devices):

            x = 24 + index * 260

            self.status_card(
                (x, 112, 252, 84),
                *device
            )

    # ======================================
    # CONTROLLER AXIS BAR
    # ======================================

    def draw_axis_bar(
        self,
        x,
        y,
        width,
        value,
        label,
        color
    ):

        value = float(value)

        if not math.isfinite(value):

            value = 0.0

        value = max(
            -100,
            min(100, value)
        )

        self.text(
            label,
            (x, y),
            TEXT_SECONDARY,
            self.font_body
        )

        self.text(
            f"{value:+.0f}%",
            (x + width, y),
            color,
            self.font_body,
            right=True
        )

        bar = pygame.Rect(
            x,
            y + 28,
            width,
            16
        )

        pygame.draw.rect(
            self.screen,
            GRID,
            bar,
            border_radius=5
        )

        midpoint = bar.centerx

        length = round(
            abs(value) / 100 * width / 2
        )

        if length > 0:

            start = (
                midpoint
                if value >= 0
                else midpoint - length
            )

            pygame.draw.rect(
                self.screen,
                color,
                (
                    start,
                    bar.y,
                    length,
                    bar.height
                ),
                border_radius=3
            )

        pygame.draw.line(
            self.screen,
            WHITE,
            (midpoint, bar.top),
            (midpoint, bar.bottom),
            2
        )

    # ======================================
    # CONTROLLER VISUALIZATION
    # ======================================

    def draw_controller(self, state):

        self.panel(
            (24, 212, 440, 488)
        )

        self.text(
            "CONTROLLER INPUT",
            (42, 228),
            WHITE,
            self.font_heading
        )

        self.text(
            state.input_source.upper(),
            (446, 230),
            BLUE,
            self.font_body,
            right=True
        )

        cx = 244
        cy = 390
        radius = 112

        pygame.draw.circle(
            self.screen,
            BACKGROUND,
            (cx, cy),
            radius
        )

        # Outer and inner guide circles.

        for r in (
            radius,
            radius // 2
        ):

            pygame.draw.circle(
                self.screen,
                GRID,
                (cx, cy),
                r,
                1
            )

        # Horizontal guide line.

        pygame.draw.line(
            self.screen,
            GRID,
            (cx - radius, cy),
            (cx + radius, cy)
        )

        # Vertical guide line.

        pygame.draw.line(
            self.screen,
            GRID,
            (cx, cy - radius),
            (cx, cy + radius)
        )

        # Direction labels.

        self.text(
            "FORWARD",
            (cx, cy - radius - 15),
            TEXT_SECONDARY,
            self.font_small,
            center=True
        )

        self.text(
            "REVERSE",
            (cx, cy + radius + 15),
            TEXT_SECONDARY,
            self.font_small,
            center=True
        )

        self.text(
            "LEFT",
            (cx - radius - 30, cy),
            TEXT_SECONDARY,
            self.font_small,
            center=True
        )

        self.text(
            "RIGHT",
            (cx + radius + 30, cy),
            TEXT_SECONDARY,
            self.font_small,
            center=True
        )

        # Normalize controller position.

        x = state.steering_pct / 100
        y = state.throttle_pct / 100

        if not math.isfinite(x):

            x = 0.0

        if not math.isfinite(y):

            y = 0.0

        magnitude = math.hypot(x, y)

        if magnitude > 1:

            x /= magnitude
            y /= magnitude

        dot_x = int(
            cx + x * radius
        )

        dot_y = int(
            cy - y * radius
        )

        # Green only when safety allows commands.

        color = (
            GREEN
            if state.armed
            and state.controller_connected
            and not state.emergency_stop
            else TEXT_MUTED
        )

        pygame.draw.circle(
            self.screen,
            color,
            (dot_x, dot_y),
            10
        )

        # Steering input bar.

        self.draw_axis_bar(
            44,
            535,
            400,
            state.steering_pct,
            "Steering input",
            STEERING_COLOR
        )

        # Throttle input bar.

        self.draw_axis_bar(
            44,
            595,
            400,
            state.throttle_pct,
            "Throttle input",
            THROTTLE_COLOR
        )

        # Effective safety-filtered commands.

        self.text(
            f"Output: S {state.steering_cmd:+d}"
            f" | T {state.throttle_cmd:+d}",
            (44, 664),
            TEXT_SECONDARY,
            self.font_body
        )

    # ======================================
    # SESSION ANALYTICS
    # ======================================

    def draw_statistics(self, stats):

        self.panel(
            (1056, 212, 520, 488)
        )

        self.text(
            "SESSION ANALYTICS",
            (1074, 228),
            WHITE,
            self.font_heading
        )

        metrics = [

            (
                "Duration",
                stats.elapsed_formatted,
                WHITE
            ),

            (
                "Total samples",
                f"{stats.total_samples:,}",
                BLUE
            ),

            (
                "Sampling rate",
                f"{stats.sampling_rate:.1f} Hz",
                GREEN
            ),

            (
                "Command activity",
                f"{stats.activity_percentage:.1f}%",
                YELLOW
            ),

            (
                "Peak steering",
                f"{stats.peak_steering:.0f}%",
                STEERING_COLOR
            ),

            (
                "Peak throttle",
                f"{stats.peak_throttle:.0f}%",
                THROTTLE_COLOR
            ),

            (
                "Average steering",
                f"{stats.average_steering:.1f}%",
                STEERING_COLOR
            ),

            (
                "Average throttle",
                f"{stats.average_throttle:.1f}%",
                THROTTLE_COLOR
            ),

            (
                "Emergency stops",
                str(stats.emergency_stops),
                RED
            ),

            (
                "Disconnects",
                str(stats.disconnects),
                YELLOW
            )
        ]

        for index, metric in enumerate(metrics):

            column = index % 2
            row = index // 2

            x = 1072 + column * 248
            y = 270 + row * 84

            self.metric_card(
                (x, y, 240, 76),
                *metric
            )

    # ======================================
    # SAFETY STATUS BANNER
    # ======================================

    def draw_safety(self, state):

        status = state.safety_status

        if status == "DISCONNECTED":

            color = TEXT_SECONDARY
            background = PANEL_SECONDARY

            message = (
                "CONTROLLER DISCONNECTED"
                " | OUTPUT BLOCKED"
            )

        elif status == "EMERGENCY STOP":

            color = RED
            background = DANGER_BACKGROUND

            message = (
                "EMERGENCY STOP ACTIVE"
                " | OUTPUT BLOCKED"
            )

        elif status == "DISARMED":

            color = YELLOW
            background = WARNING_BACKGROUND

            message = (
                "SYSTEM DISARMED"
                " | AWAITING OPERATOR ARMING"
            )

        elif status == "ARMED":

            color = GREEN
            background = SUCCESS_BACKGROUND

            message = (
                "SAFETY SYSTEM ARMED"
            )

        else:

            # Unknown status must never
            # be displayed as armed.

            color = RED
            background = DANGER_BACKGROUND

            message = (
                "UNKNOWN SAFETY STATE"
            )

        message += " | BENCH TEST ONLY"

        self.panel(
            (24, 716, 1552, 68),
            background,
            color
        )

        self.text(
            message,
            (800, 750),
            color,
            self.font_status,
            center=True
        )

    # ======================================
    # TELEMETRY RECORDING FILENAME
    # ======================================

    def draw_telemetry_file(self, state):

        # Use the actual filename supplied
        # by the active TelemetryLogger.

        filename = state.telemetry_display_filename

        if state.recording:

            label = "ACTIVE RECORDING FILE:"
            color = BLUE

        elif state.telemetry_filename:

            label = "LAST RECORDING FILE:"
            color = TEXT_SECONDARY

        else:

            label = "RECORDING FILE:"
            color = TEXT_MUTED

        # Dedicated filename row.

        self.panel(
            (24, 862, 1552, 30),
            PANEL_SECONDARY
        )

        label_x = 36
        text_y = 869

        self.text(
            label,
            (label_x, text_y),
            TEXT_SECONDARY,
            self.font_small
        )

        # Calculate the available text width
        # to prevent overlap or clipping.

        label_width = self.font_small.size(
            label
        )[0]

        filename_x = (
            label_x + label_width + 12
        )

        max_width = (
            1564 - filename_x
        )

        filename = self.fit_text(
            filename,
            max_width,
            self.font_small
        )

        self.text(
            filename,
            (filename_x, text_y),
            color,
            self.font_small
        )

    # ======================================
    # DASHBOARD FOOTER
    # ======================================

    def draw_footer(self, state, fps):

        # Controller-specific instructions.

        if state.input_source == "xbox":

            controls = (
                "A or R: Arm | B: Stop | "
                "SPACE: Emergency Stop | ESC: Exit"
            )

        else:

            controls = (
                "R: Arm / Reset | Joystick: Stop | "
                "SPACE: Emergency Stop | ESC: Exit"
            )

        self.text(
            controls,
            (24, 798),
            TEXT_PRIMARY,
            self.font_body
        )

        # Actual telemetry recording status.

        recording = state.telemetry_status

        recording_color = (
            GREEN
            if state.recording
            else TEXT_MUTED
        )

        self.text(
            f"TELEMETRY: {recording}",
            (24, 832),
            recording_color,
            self.font_body
        )

        # Operating mode and vehicle status.

        self.text(
            f"MODE: {state.mode.upper()} | "
            f"VEHICLE: {state.vehicle_status}",
            (440, 832),
            TEXT_SECONDARY,
            self.font_body
        )

        # Rendering performance.

        self.text(
            f"{fps:.1f} FPS",
            (1576, 832),
            GREEN if fps >= 50 else YELLOW,
            self.font_body,
            right=True
        )

        # Active telemetry filename.

        self.draw_telemetry_file(state)

    # ======================================
    # MAIN RENDERING FUNCTION
    # ======================================

    def draw(
        self,
        state: DashboardState,
        charts: LiveCharts,
        stats: SessionStats,
        fps=0.0
    ):

        # Clear the previous frame.

        self.screen.fill(BACKGROUND)

        # Render application header.

        self.draw_header(state)

        # Render hardware connection cards.

        self.draw_hardware(state)

        # Render controller visualization.

        self.draw_controller(state)

        # Render live telemetry charts.

        charts.draw(
            self.screen,
            (480, 212, 560, 236),
            (480, 464, 560, 236)
        )

        # Render session analytics.

        self.draw_statistics(stats)

        # Render safety status.

        self.draw_safety(state)

        # Render footer, performance,
        # and active telemetry filename.

        self.draw_footer(state, fps)

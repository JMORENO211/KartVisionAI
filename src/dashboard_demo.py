
"""
KartVision AI
Phase 4E - Full Dashboard Demonstration

Synthetic telemetry only.
No hardware or vehicle communication.
"""

import math
import pygame

from time import monotonic

from dashboard import Dashboard
from dashboard_state import DashboardState
from live_charts import LiveCharts
from session_stats import SessionStats

from dashboard_config import (
    SCREEN_WIDTH,
    SCREEN_HEIGHT,
    FPS,
    MODE_SIMULATION
)


def main():

    pygame.init()

    screen = pygame.display.set_mode(
        (SCREEN_WIDTH, SCREEN_HEIGHT)
    )

    pygame.display.set_caption(
        "KartVision AI - Dashboard Simulation"
    )

    clock = pygame.time.Clock()

    dashboard = Dashboard(screen)
    state = DashboardState()
    charts = LiveCharts()
    stats = SessionStats()

    state.mode = MODE_SIMULATION

    state.update_connection(
        "xbox", True
    )

    state.update_safety(
        False, False, True
    )

    start = monotonic()
    running = True

    print("KartVision AI Dashboard Demo")
    print("SIMULATION ONLY")
    print("A: Arm")
    print("B or SPACE: Emergency stop")
    print("D: Disconnect / reconnect")
    print("I: Switch simulated input")
    print("R: Reset session")
    print("ESC: Exit")

    try:

        while running:

            for event in pygame.event.get():

                if event.type == pygame.QUIT:

                    running = False

                elif event.type == pygame.KEYDOWN:

                    if event.key == pygame.K_ESCAPE:

                        running = False

                    elif event.key in (
                        pygame.K_b,
                        pygame.K_SPACE
                    ):

                        state.update_safety(
                            False,
                            True,
                            state.controller_connected
                        )

                    elif event.key == pygame.K_a:

                        if state.controller_connected:

                            start = monotonic()

                            state.update_safety(
                                True, False, True
                            )

                    elif event.key == pygame.K_d:

                        connected = (
                            not state.controller_connected
                        )

                        state.update_connection(
                            state.input_source,
                            connected
                        )

                        state.update_safety(
                            False,
                            state.emergency_stop,
                            connected
                        )

                    elif event.key == pygame.K_i:

                        source = (
                            "arduino"
                            if state.input_source == "xbox"
                            else "xbox"
                        )

                        state.update_connection(
                            source, True
                        )

                        state.update_safety(
                            False,
                            state.emergency_stop,
                            True
                        )

                    elif event.key == pygame.K_r:

                        charts.clear()
                        stats.reset()
                        state.reset_session()

                        state.update_safety(
                            False,
                            False,
                            state.controller_connected
                        )

                        start = monotonic()

            if not running:
                break

            now = monotonic()
            elapsed = now - start

            # Generate synthetic controller inputs.

            steering = 0.0
            throttle = 0.0

            if (
                state.armed
                and state.controller_connected
                and not state.emergency_stop
            ):

                steering = (
                    math.sin(elapsed * 1.5) * 100
                )

                throttle = (
                    math.sin(elapsed * 0.8) * 100
                )

            state.update_input(
                0,
                0,
                steering,
                throttle
            )

            state.update_command({

                "steering":
                    round(steering * 1.27),

                "throttle":
                    round(throttle * 1.27)
            })

            # Track safety transitions each frame.

            stats.update_status(
                state.controller_connected,
                state.armed,
                state.emergency_stop
            )

            # Sample charts and statistics together.

            sampled = charts.update(
                steering,
                throttle,
                timestamp=now
            )

            if sampled:

                stats.update(
                    steering,
                    throttle,
                    state.controller_connected,
                    state.armed,
                    state.emergency_stop,
                    timestamp=now
                )

            # No CSV recording in simulation.

            state.update_telemetry(
                False,
                stats.total_samples,
                stats.sampling_rate
            )

            dashboard.draw(
                state,
                charts,
                stats,
                clock.get_fps()
            )

            pygame.display.flip()

            clock.tick(FPS)

    finally:

        pygame.quit()

        print("Dashboard simulation closed.")
        print(
            f"Total samples: {stats.total_samples}"
        )


if __name__ == "__main__":

    main()


"""
KartVision AI
Phase 4E - Live Chart Demonstration

Uses synthetic telemetry only.
No physical vehicle communication.
"""

import math
import pygame

from time import monotonic

from live_charts import LiveCharts

from dashboard_config import (
    BACKGROUND,
    WHITE,
    TEXT_SECONDARY,
    YELLOW,
    FPS
)


def main():

    pygame.init()

    screen = pygame.display.set_mode(
        (1200, 800)
    )

    pygame.display.set_caption(
        "KartVision AI - Live Chart Demo"
    )

    clock = pygame.time.Clock()

    title_font = pygame.font.SysFont(
        "Arial",
        32,
        bold=True
    )

    body_font = pygame.font.SysFont(
        "Arial",
        18
    )

    charts = LiveCharts()

    start_time = monotonic()

    running = True

    try:

        while running:

            for event in pygame.event.get():

                if event.type == pygame.QUIT:
                    running = False

                elif event.type == pygame.KEYDOWN:

                    if event.key == pygame.K_ESCAPE:
                        running = False

                    elif event.key == pygame.K_r:
                        charts.clear()
                        start_time = monotonic()

            if not running:
                break

            now = monotonic()
            elapsed = now - start_time

            # Synthetic controller signals

            steering = (
                math.sin(elapsed * 1.5) * 100
            )

            throttle = (
                math.sin(elapsed * 0.8) * 100
            )

            charts.update(
                steering,
                throttle,
                timestamp=now
            )

            screen.fill(BACKGROUND)

            title = title_font.render(
                "KartVision AI - Live Telemetry",
                True,
                WHITE
            )

            screen.blit(title, (24, 20))

            warning = body_font.render(
                "SIMULATED DATA | VEHICLE DISCONNECTED",
                True,
                YELLOW
            )

            screen.blit(warning, (24, 65))

            charts.draw(
                screen,
                (24, 110, 1152, 290),
                (24, 416, 1152, 290),
                timestamp=now
            )

            status = body_font.render(
                f"Samples: {charts.sample_count}/"
                f"{charts.max_samples} | "
                f"Session: {elapsed:.1f}s | "
                f"FPS: {clock.get_fps():.1f}",
                True,
                WHITE
            )

            screen.blit(status, (24, 730))

            instructions = body_font.render(
                "R: Reset charts | ESC: Exit",
                True,
                TEXT_SECONDARY
            )

            screen.blit(
                instructions,
                (24, 760)
            )

            pygame.display.flip()

            clock.tick(FPS)

    finally:

        pygame.quit()

        print("Live chart demonstration closed.")


if __name__ == "__main__":

    main()
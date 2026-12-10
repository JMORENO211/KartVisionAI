"""KartVision AI Phase 4.3: Windows-only joystick-to-ESP-NOW bench test."""
import argparse
import csv
import time
from pathlib import Path
from datetime import datetime

DEAD_ZONE = 40
WATCHDOG = 0.250
PERIOD = 0.020


def axis(raw, center, invert=False):
    """Scale one 10-bit ADC axis, with dead zone and asymmetric endpoints."""
    delta = raw - center
    if abs(delta) <= DEAD_ZONE:
        return 0
    span = (1023 - center if delta > 0 else center) - DEAD_ZONE
    value = round(127 * (abs(delta) - DEAD_ZONE) / max(1, span))
    value = max(0, min(127, value)) * (1 if delta > 0 else -1)
    return -value if invert else value


def parse_joystick(line, active_high=False):
    try:
        x, y, button = map(int, line.strip().split(","))
    except ValueError:
        return None
    if not (0 <= x <= 1023 and 0 <= y <= 1023 and button in (0, 1)):
        return None
    return x, y, button == (1 if active_high else 0)


def parse_status(line):
    fields = line.split(",")
    if len(fields) != 10 or fields[0] != "STAT":
        return None
    try:
        mode, link, armed, sent, acked, lost, rtt, s, t = map(int, fields[1:])
    except ValueError:
        return None
    if (mode not in (0, 1, 2) or link not in (0, 1) or armed not in (0, 1)
            or min(sent, acked, lost, rtt) < 0 or acked + lost > sent
            or not (-127 <= s <= 127 and -127 <= t <= 127)):
        return None
    return mode, link, armed, sent, acked, lost, rtt, s, t


class Lines:
    """Nonblocking bounded serial line reader; discard overlong lines."""
    def __init__(self):
        self.buf = bytearray()
        self.overflow = False

    def feed(self, data):
        result = []
        for b in data:
            if b == 10:
                if not self.overflow:
                    try:
                        result.append(self.buf.decode("ascii").strip())
                    except UnicodeDecodeError:
                        pass
                self.buf.clear()
                self.overflow = False
            elif not self.overflow:
                if len(self.buf) < 160:
                    self.buf.append(b)
                else:
                    self.buf.clear()
                    self.overflow = True
        return result

    def read(self, port):
        return self.feed(port.read(min(port.in_waiting, 2048)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--uno", default="COM5")
    parser.add_argument("--bridge", default="COM7")
    parser.add_argument("--center-x", type=int, default=512)
    parser.add_argument("--center-y", type=int, default=512)
    parser.add_argument("--invert-x", action="store_true")
    parser.add_argument("--invert-y", action="store_true")
    parser.add_argument("--button-active-high", action="store_true")
    args = parser.parse_args()
    if not all(41 <= v <= 982 for v in (args.center_x, args.center_y)):
        parser.error("centers must be between 41 and 982")
    if args.uno.upper() == args.bridge.upper():
        parser.error("UNO and bridge must be on different ports")

    import serial
    import pygame

    uno = bridge = logfile = None
    pygame.init()
    try:
        uno = serial.Serial(args.uno, 115200, timeout=0, write_timeout=0.10)
        bridge = serial.Serial(args.bridge, 115200, timeout=0, write_timeout=0.10)
        # Opening USB serial can reboot a board. Firmware starts disarmed.
        screen = pygame.display.set_mode((760, 440))
        pygame.display.set_caption("KartVision AI - Phase 4.3 BENCH ONLY")
        font = pygame.font.Font(None, 30)
        small = pygame.font.Font(None, 23)
        clock = pygame.time.Clock()
        root = Path(__file__).resolve().parents[1]
        logdir = root / "data" / "phase43"
        logdir.mkdir(parents=True, exist_ok=True)
        path = logdir / (datetime.now().strftime("%Y%m%d_%H%M%S_%f") + ".csv")
        logfile = path.open("w", newline="", encoding="utf-8")
        writer = csv.writer(logfile)
        writer.writerow(["elapsed_s", "raw_x", "raw_y", "button_pressed",
                         "requested_steer", "requested_throttle", "host_state",
                         "link", "remote_armed", "sent", "acked", "lost",
                         "rtt_ms", "gateway_steer", "gateway_throttle"])

        jr, br = Lines(), Lines()
        sample = status = None
        last_joy = last_stat = float("-inf")
        start = time.monotonic()
        next_send = next_log = start
        state = "STOPPED"
        reason = "Startup: center joystick, release button, press R"
        arm_at = 0.0
        arm_sent = False
        running = True

        def stop(why):
            nonlocal state, reason
            state, reason = "STOPPED", why

        def send(command):
            payload = (command + "\n").encode("ascii")
            if bridge.write(payload) != len(payload):
                raise serial.SerialTimeoutException("partial serial write")

        while running:
            now = time.monotonic()
            for line in jr.read(uno):
                parsed = parse_joystick(line, args.button_active_high)
                if parsed is not None:
                    sample, last_joy = parsed, now
                    # Do not miss a brief button press within a batch.
                    if parsed[2]:
                        stop("Joystick stop pressed")
            for line in br.read(bridge):
                parsed = parse_status(line)
                if parsed is not None:
                    status, last_stat = parsed, now
                    if state == "ARMED" and (parsed[0] != 2 or not parsed[1] or not parsed[2]):
                        stop("Bridge/Gateway disarmed; R required")

            fresh_joy = sample is not None and now - last_joy < WATCHDOG
            fresh_stat = status is not None and now - last_stat < WATCHDOG
            link = fresh_stat and bool(status[1])
            x, y, pressed = sample if sample is not None else (args.center_x, args.center_y, True)
            sx = axis(x, args.center_x, args.invert_x)
            ty = axis(y, args.center_y, args.invert_y)

            if not fresh_joy:
                stop("No fresh UNO CSV data")
            elif pressed:
                stop("Joystick stop pressed")
            elif not link:
                stop("No fresh wireless acknowledgement")
            elif state == "ARMING":
                if sx or ty:
                    stop("Joystick moved during arming")
                elif now - arm_at > 1.0:
                    stop("Arm timeout; press R to retry")
                elif arm_sent and status[0] == 2 and status[2]:
                    state, reason = "ARMED", "Bench command transmission active"
            elif state == "ARMED" and (status[0] != 2 or not status[2]):
                stop("Gateway disarmed; R required")

            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    stop("Window closed")
                    running = False
                elif event.type == pygame.WINDOWFOCUSLOST:
                    stop("Window lost focus")
                elif event.type == pygame.KEYDOWN:
                    if event.key == pygame.K_ESCAPE:
                        stop("Exit requested")
                        running = False
                    elif event.key == pygame.K_SPACE:
                        stop("Space emergency stop")
                    elif event.key == pygame.K_r and state == "STOPPED":
                        if (fresh_joy and not pressed and sx == 0 and ty == 0
                                and link and status[0] == 0 and not status[2]):
                            state, reason = "ARMING", "Waiting for neutral ARM acknowledgement"
                            arm_at, arm_sent = now, False
                        else:
                            reason = "Cannot arm: center, release button, verify healthy stopped link"

            if now >= next_send:
                next_send += PERIOD
                if next_send <= now:
                    next_send = now + PERIOD
                if state == "ARMING" and not arm_sent:
                    send("A")
                    arm_sent = True
                elif state == "ARMING":
                    send("D,0,0")
                elif state == "ARMED":
                    send(f"D,{sx},{ty}")
                else:
                    send("S")

            if now >= next_log:
                next_log = now + 0.1
                stats = status or (0,0,0,0,0,0,0,0,0)
                writer.writerow([round(now-start,3), x, y, int(pressed),
                                 sx if state == "ARMED" else 0,
                                 ty if state == "ARMED" else 0, state,
                                 int(link), *stats[2:]])
                logfile.flush()

            screen.fill((18, 24, 36))
            def draw(text, pos, color=(225, 233, 242), f=font):
                screen.blit(f.render(str(text), True, color), pos)
            draw("KartVision AI | ESP-NOW BENCH TEST", (22, 22))
            draw(state, (22, 65), (90, 220, 145) if state == "ARMED" else (255, 175, 95))
            draw(reason, (22, 101), f=small)
            draw(f"UNO {args.uno}: X={x}  Y={y}  button={'PRESSED' if pressed else 'released'}",
                 (22, 142))
            draw(f"Joystick command: steering {sx:+d}   throttle {ty:+d}", (22, 181))
            draw(f"Bridge {args.bridge}: {'LINK UP' if link else 'LINK DOWN'}", (22, 220))
            if status is not None:
                _, _, remote, sent, acked, lost, rtt, gs, gt = status
                draw(f"Gateway: {'ARMED' if remote else 'STOPPED'} | {gs:+d}, {gt:+d}", (22, 260))
                draw(f"TX {sent}    ACK {acked}    Lost {lost}    RTT {rtt} ms", (22, 299))
            draw("R: arm/reset (centered)  |  SPACE: stop  |  ESC: exit", (22, 367), f=small)
            draw("No motors connected. Gateway values are simulated outputs.", (22, 399), f=small)
            pygame.display.flip()
            clock.tick(200)

    except (serial.SerialException, OSError) as exc:
        print(f"Serial/file error: {exc}")
        print("Close Arduino Serial Monitor and verify COM ports; restart the test.")
    finally:
        if bridge is not None and bridge.is_open:
            try:
                bridge.write(b"S\n")
                bridge.flush()
            except (serial.SerialException, OSError):
                pass
            bridge.close()
        if uno is not None and uno.is_open:
            uno.close()
        if logfile is not None:
            logfile.close()
            print(f"Telemetry saved: {path}")
        pygame.quit()


if __name__ == "__main__":
    main()


import serial
import time

PORT = "COM5"
BAUD_RATE = 115200

with serial.Serial(PORT, BAUD_RATE, timeout=1) as arduino:
    time.sleep(2)

    print("KartVision AI")
    print("Joystick Controller Connected")

    try:
        while True:
            data = arduino.readline().decode(
                "utf-8", errors="replace"
            ).strip()

            if data:
                print(data)

    except KeyboardInterrupt:
        print("\nController disconnected.")

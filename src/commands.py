
import json
import time


def create_command(
    steering,
    throttle,
    emergency_stop,
    connected
):
    # Force neutral commands if unsafe
    if emergency_stop or not connected:
        steering = 0
        throttle = 0

    # Convert percentages to signed command values
    steering_cmd = max(
        -127, min(127, round(steering * 1.27))
    )

    throttle_cmd = max(
        -127, min(127, round(throttle * 1.27))
    )

    return {
        "timestamp": time.time(),
        "mode": "manual",
        "steering": steering_cmd,
        "throttle": throttle_cmd,
        "emergency_stop": emergency_stop,
        "connected": connected
    }


def encode_command(command):
    return json.dumps(command)

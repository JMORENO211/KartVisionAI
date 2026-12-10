
import csv
from pathlib import Path
from datetime import datetime


class TelemetryLogger:

    def __init__(self, input_source="arduino"):

        self.input_source = input_source

        log_dir = (
            Path(__file__).resolve().parent.parent
            / "logs"
        )

        log_dir.mkdir(exist_ok=True)

        session = datetime.now().strftime(
            "%Y%m%d_%H%M%S_%f"
        )

        self.filepath = (
            log_dir / f"driving_{session}.csv"
        )

        self.file = open(
            self.filepath,
            "w",
            newline="",
            encoding="utf-8"
        )

        self.writer = csv.writer(self.file)

        self.writer.writerow([
            "timestamp",
            "raw_x",
            "raw_y",
            "steering_pct",
            "throttle_pct",
            "steering_cmd",
            "throttle_cmd",
            "emergency_stop",
            "connected",
            "input_source"
        ])

        self.file.flush()

        print(f"Recording telemetry: {self.filepath}")
        print(f"Input source: {self.input_source}")

    def log(
        self,
        raw_x,
        raw_y,
        steering,
        throttle,
        command
    ):

        self.writer.writerow([
            datetime.now().isoformat(
                timespec="milliseconds"
            ),
            raw_x,
            raw_y,
            steering,
            throttle,
            command["steering"],
            command["throttle"],
            command["emergency_stop"],
            command["connected"],
            self.input_source
        ])

        self.file.flush()

    def close(self):

        if not self.file.closed:
            self.file.close()
            print("Telemetry recording saved.")

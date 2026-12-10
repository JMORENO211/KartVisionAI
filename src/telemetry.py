
import csv

from pathlib import Path
from datetime import datetime


class TelemetryLogger:

    def __init__(
        self,
        input_source="arduino",
        log_dir=None
    ):

        self.input_source = input_source

        # Use the project logs directory by default.
        # Allow a custom directory for automated tests,
        # simulation and future AI data collection.

        if log_dir is None:

            log_dir = (
                Path(__file__).resolve().parent.parent
                / "logs"
            )

        self.log_dir = Path(log_dir).resolve()

        self.log_dir.mkdir(
            parents=True,
            exist_ok=True
        )

        session = datetime.now().strftime(
            "%Y%m%d_%H%M%S_%f"
        )

        self.filepath = (
            self.log_dir / f"driving_{session}.csv"
        )

        # Prevent an existing session from being overwritten.

        suffix = 1

        while True:

            try:

                self.file = open(
                    self.filepath,
                    "x",
                    newline="",
                    encoding="utf-8"
                )

                break

            except FileExistsError:

                self.filepath = (
                    self.log_dir
                    / f"driving_{session}_{suffix}.csv"
                )

                suffix += 1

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

        print(
            f"Recording telemetry: {self.filepath}"
        )

        print(
            f"Input source: {self.input_source}"
        )

    def log(
        self,
        raw_x,
        raw_y,
        steering,
        throttle,
        command
    ):

        timestamp = datetime.now().isoformat(
            timespec="milliseconds"
        )

        self.writer.writerow([
            timestamp,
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

            self.file.flush()
            self.file.close()

            print("Telemetry recording saved.")

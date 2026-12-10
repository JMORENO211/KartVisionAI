
import sys
import csv
import unittest
import tempfile

from pathlib import Path
from datetime import datetime

sys.path.insert(
    0,
    str(Path(__file__).resolve().parents[1] / "src")
)

from telemetry import TelemetryLogger
from commands import create_command


class TestTelemetryLogger(unittest.TestCase):

    def setUp(self):

        self.temp_directory = tempfile.TemporaryDirectory()

        self.addCleanup(
            self.temp_directory.cleanup
        )

        self.log_dir = (
            Path(self.temp_directory.name)
            / "logs"
        )

    def create_logger(self, source="xbox"):

        logger = TelemetryLogger(
            input_source=source,
            log_dir=self.log_dir
        )

        self.addCleanup(logger.close)

        return logger

    def write_sample(
        self,
        logger,
        raw_x=0,
        raw_y=0,
        steering=0,
        throttle=0,
        emergency_stop=False,
        connected=True
    ):

        command = create_command(
            steering,
            throttle,
            emergency_stop,
            connected
        )

        logger.log(
            raw_x,
            raw_y,
            steering,
            throttle,
            command
        )

        return command

    def get_files(self):

        return list(
            self.log_dir.glob("driving_*.csv")
        )

    def read_rows(self):

        files = self.get_files()

        self.assertEqual(len(files), 1)

        with files[0].open(
            "r",
            newline="",
            encoding="utf-8"
        ) as file:

            return list(csv.DictReader(file))

    def test_logs_directory_created(self):

        self.create_logger()

        self.assertTrue(
            self.log_dir.is_dir()
        )

    def test_csv_file_created(self):

        self.create_logger()

        self.assertEqual(
            len(self.get_files()),
            1
        )

    def test_csv_header(self):

        self.create_logger()

        file = self.get_files()[0]

        with file.open(
            "r",
            newline="",
            encoding="utf-8"
        ) as stream:

            header = next(csv.reader(stream))

        expected = [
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
        ]

        self.assertEqual(header, expected)

    def test_single_sample(self):

        logger = self.create_logger()

        self.write_sample(logger)

        self.assertEqual(
            len(self.read_rows()),
            1
        )

    def test_multiple_samples(self):

        logger = self.create_logger()

        for _ in range(10):

            self.write_sample(logger)

        self.assertEqual(
            len(self.read_rows()),
            10
        )

    def test_xbox_input_source(self):

        logger = self.create_logger("xbox")

        self.write_sample(logger)

        row = self.read_rows()[0]

        self.assertEqual(
            row["input_source"],
            "xbox"
        )

    def test_arduino_input_source(self):

        logger = self.create_logger("arduino")

        self.write_sample(
            logger,
            raw_x=512,
            raw_y=512
        )

        row = self.read_rows()[0]

        self.assertEqual(
            row["input_source"],
            "arduino"
        )

    def test_raw_arduino_values(self):

        logger = self.create_logger("arduino")

        self.write_sample(
            logger,
            raw_x=1023,
            raw_y=512
        )

        row = self.read_rows()[0]

        self.assertEqual(
            float(row["raw_x"]),
            1023
        )

        self.assertEqual(
            float(row["raw_y"]),
            512
        )

    def test_raw_xbox_values(self):

        logger = self.create_logger("xbox")

        self.write_sample(
            logger,
            raw_x=-0.5,
            raw_y=0.75
        )

        row = self.read_rows()[0]

        self.assertAlmostEqual(
            float(row["raw_x"]),
            -0.5
        )

        self.assertAlmostEqual(
            float(row["raw_y"]),
            0.75
        )

    def test_steering_percentage(self):

        logger = self.create_logger()

        self.write_sample(
            logger,
            steering=-50
        )

        row = self.read_rows()[0]

        self.assertEqual(
            float(row["steering_pct"]),
            -50
        )

    def test_throttle_percentage(self):

        logger = self.create_logger()

        self.write_sample(
            logger,
            throttle=75
        )

        row = self.read_rows()[0]

        self.assertEqual(
            float(row["throttle_pct"]),
            75
        )

    def test_steering_command(self):

        logger = self.create_logger()

        self.write_sample(
            logger,
            steering=-100
        )

        row = self.read_rows()[0]

        self.assertEqual(
            int(row["steering_cmd"]),
            -127
        )

    def test_throttle_command(self):

        logger = self.create_logger()

        self.write_sample(
            logger,
            throttle=100
        )

        row = self.read_rows()[0]

        self.assertEqual(
            int(row["throttle_cmd"]),
            127
        )

    def test_emergency_stop_commands(self):

        logger = self.create_logger()

        self.write_sample(
            logger,
            steering=100,
            throttle=100,
            emergency_stop=True
        )

        row = self.read_rows()[0]

        self.assertEqual(
            int(row["steering_cmd"]),
            0
        )

        self.assertEqual(
            int(row["throttle_cmd"]),
            0
        )

    def test_disconnected_commands(self):

        logger = self.create_logger()

        self.write_sample(
            logger,
            steering=100,
            throttle=100,
            connected=False
        )

        row = self.read_rows()[0]

        self.assertEqual(
            int(row["steering_cmd"]),
            0
        )

        self.assertEqual(
            int(row["throttle_cmd"]),
            0
        )

    def test_emergency_stop_flag(self):

        logger = self.create_logger()

        self.write_sample(
            logger,
            emergency_stop=True
        )

        row = self.read_rows()[0]

        self.assertIn(
            row["emergency_stop"].lower(),
            ("true", "1")
        )

    def test_connected_flag(self):

        logger = self.create_logger()

        self.write_sample(
            logger,
            connected=True
        )

        row = self.read_rows()[0]

        self.assertIn(
            row["connected"].lower(),
            ("true", "1")
        )

    def test_disconnected_flag(self):

        logger = self.create_logger()

        self.write_sample(
            logger,
            connected=False
        )

        row = self.read_rows()[0]

        self.assertIn(
            row["connected"].lower(),
            ("false", "0")
        )

    def test_valid_timestamp(self):

        logger = self.create_logger()

        self.write_sample(logger)

        row = self.read_rows()[0]

        timestamp = datetime.fromisoformat(
            row["timestamp"]
        )

        self.assertIsInstance(
            timestamp,
            datetime
        )

    def test_no_missing_fields(self):

        logger = self.create_logger()

        self.write_sample(logger)

        row = self.read_rows()[0]

        self.assertEqual(
            len(row),
            10
        )

        for value in row.values():

            self.assertIsNotNone(value)
            self.assertNotEqual(value, "")

    def test_data_saved_after_close(self):

        logger = self.create_logger()

        self.write_sample(logger)

        logger.close()

        self.assertEqual(
            len(self.read_rows()),
            1
        )

    def test_safe_double_close(self):

        logger = self.create_logger()

        logger.close()
        logger.close()

        self.assertTrue(
            logger.file.closed
        )

    def test_unique_session_files(self):

        first = self.create_logger("xbox")

        self.write_sample(first)

        first.close()

        second = self.create_logger("arduino")

        self.write_sample(second)

        second.close()

        self.assertNotEqual(
            first.filepath,
            second.filepath
        )

        self.assertEqual(
            len(self.get_files()),
            2
        )


if __name__ == "__main__":

    unittest.main(verbosity=2)

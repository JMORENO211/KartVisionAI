"""Dedicated worker-level tests for terminal confirmation delivery."""
import multiprocessing
from pathlib import Path
from queue import Queue
import sys
from threading import Event
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from hardware_service import HardwareService
from hardware_service_protocol import (
    HardwareServiceStatus, HardwareConnectionState, ResponseType, ServiceState,
)


class TestWorkerShutdownPipe(unittest.TestCase):

    def setUp(self):
        self.receiver, self.sender = multiprocessing.Pipe(duplex=False)
        self.addCleanup(self.receiver.close)
        self.addCleanup(self.sender.close)
        self.queue = Queue(maxsize=1)
        self.service = HardwareService(
            Queue(), self.queue, Event(), Event(),
            shutdown_sender=self.sender,
        )
        self.final_status = HardwareServiceStatus(
            service_state=ServiceState.STOPPED,
            connection_state=HardwareConnectionState.DISCONNECTED,
            clean_shutdown=True, final_neutral_confirmed=True,
        )

    def test_send_uses_pipe_not_status_queue(self):
        self.assertTrue(self.service._publish_shutdown_confirmation(self.final_status))
        self.assertTrue(self.receiver.poll(1.0))
        response = self.receiver.recv()
        self.assertEqual(response.response_type, ResponseType.SHUTDOWN_COMPLETE)
        self.assertEqual(response.status, self.final_status)
        self.assertTrue(self.queue.empty())

    def test_full_queue_does_not_lose_terminal_message(self):
        self.queue.put_nowait("occupied")
        self.assertTrue(self.service._publish_shutdown_confirmation(self.final_status))
        self.assertEqual(self.receiver.recv().status, self.final_status)
        self.assertTrue(self.queue.full())

    def test_only_one_terminal_message(self):
        self.assertTrue(self.service._publish_shutdown_confirmation(self.final_status))
        self.assertFalse(self.service._publish_shutdown_confirmation(self.final_status))
        self.receiver.recv()
        with self.assertRaises(EOFError):
            self.receiver.recv()

    def test_closed_receiver_causes_delivery_fault(self):
        self.receiver.close()
        self.assertFalse(self.service._publish_shutdown_confirmation(self.final_status))
        self.assertEqual(self.service.state, ServiceState.FAULT)
        self.assertIn("delivery failed", self.service.error)
        self.assertTrue(self.sender.closed)

    def test_close_without_controller_reports_failure(self):
        self.service.close()
        self.assertTrue(self.receiver.poll(1.0))
        status = self.receiver.recv().status
        self.assertEqual(status.service_state, ServiceState.FAULT)
        self.assertFalse(status.final_neutral_confirmed)


if __name__ == "__main__":
    unittest.main(verbosity=2)

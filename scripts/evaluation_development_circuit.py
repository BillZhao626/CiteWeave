import threading
import time

from citeweave.reliability import CircuitState


class MemoryCircuit:
    """Single-process, finite probe only; no database or cross-process durability claim."""

    def __init__(self):
        self.state = CircuitState()
        self.lock = threading.Lock()

    def change(self, action, permit=None):
        with self.lock:
            if action == "acquire":
                return self.state.acquire(time.monotonic())
            if action == "success":
                return self.state.success(permit)
            if action == "failure":
                return self.state.failure(permit, time.monotonic())
            if action == "abandon":
                return self.state.abandon(permit, time.monotonic())
            raise ValueError("unknown_circuit_action")

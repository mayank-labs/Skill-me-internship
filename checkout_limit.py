from collections import OrderedDict
from math import ceil
from threading import Lock
from time import monotonic


class CheckoutLimiter:
    """One ten-token bucket per client, refilled over sixty seconds."""

    capacity = 10
    refill_seconds = 6

    def __init__(self, clock=monotonic):
        self._clock = clock
        self._clients = OrderedDict()
        self._lock = Lock()

    def retry_after(self, client: str) -> int:
        with self._lock:
            now = self._clock()
            while self._clients:
                _, oldest = next(iter(self._clients.values()))
                if now - oldest < self.capacity * self.refill_seconds:
                    break
                self._clients.popitem(last=False)

            tokens, last = self._clients.pop(client, (self.capacity, now))
            tokens = min(self.capacity, tokens + (now - last) / self.refill_seconds)
            if tokens < 1:
                self._clients[client] = (tokens, now)
                return ceil((1 - tokens) * self.refill_seconds)
            self._clients[client] = (tokens - 1, now)
            return 0

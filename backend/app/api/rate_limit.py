from collections import defaultdict, deque
from threading import Lock
import time


class InMemoryRateLimiter:
    """A bounded, process-local sliding window limiter."""

    def __init__(self, limit: int, window_seconds: int) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._requests: dict[int, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def retry_after(self, customer_id: int, now: float | None = None) -> int | None:
        current_time = time.monotonic() if now is None else now
        cutoff = current_time - self.window_seconds
        with self._lock:
            for key in list(self._requests):
                requests = self._requests[key]
                while requests and requests[0] <= cutoff:
                    requests.popleft()
                if not requests:
                    del self._requests[key]

            requests = self._requests.get(customer_id)
            if requests is None:
                if len(self._requests) >= 10_000:
                    return self.window_seconds
                requests = self._requests[customer_id]
            if len(requests) >= self.limit:
                return max(1, int(requests[0] + self.window_seconds - current_time + 0.999))
            requests.append(current_time)
            return None

    def clear(self) -> None:
        with self._lock:
            self._requests.clear()


chat_rate_limiter = InMemoryRateLimiter(limit=10, window_seconds=60)

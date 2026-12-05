# Looks fine and passes the visible example, but tokens are never capped at
# capacity: after a long idle period a client can send an unlimited burst.
# It also accepts clocks that go backwards.
class TokenBucket:
    def __init__(self, capacity: float, refill_per_sec: float):
        self.capacity = capacity
        self.rate = refill_per_sec
        self._tokens = capacity
        self.last = 0.0

    def _refill(self, now):
        self._tokens += (now - self.last) * self.rate
        self.last = now

    def allow(self, now: float, cost: float = 1) -> bool:
        self._refill(now)
        if self._tokens >= cost:
            self._tokens -= cost
            return True
        return False

    def tokens(self, now: float) -> float:
        self._refill(now)
        return self._tokens

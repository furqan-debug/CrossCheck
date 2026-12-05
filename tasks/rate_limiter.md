# Token-bucket rate limiter

Implement a token-bucket rate limiter, the algorithm APIs use to allow short bursts
while capping the average request rate. Time is passed in explicitly (seconds, as a
float) so behaviour is deterministic.

- `TokenBucket(capacity, refill_per_sec)`: the bucket holds at most `capacity` tokens and starts **full**. Tokens refill continuously at `refill_per_sec` tokens per second. If `capacity` or `refill_per_sec` is not positive, raise `ValueError`.
- `allow(now, cost=1)`: first add the tokens earned since the previous call (or since time 0 for the first call), never exceeding `capacity`. Then, if at least `cost` tokens are available, remove them and return `True`; otherwise remove nothing and return `False`.
- The bucket starts at time `0.0`.
- If `now` is earlier than the previous call's `now`, raise `ValueError` (clocks must not go backwards).
- If `cost` is not positive, raise `ValueError`. A `cost` larger than `capacity` can never succeed and returns `False`.
- `tokens(now)` returns the number of tokens available at time `now` (after refilling) without consuming any.

## Signature
```python
class TokenBucket:
    def __init__(self, capacity: float, refill_per_sec: float): ...
    def allow(self, now: float, cost: float = 1) -> bool: ...
    def tokens(self, now: float) -> float: ...
```

## Examples
```python
b = TokenBucket(capacity=2, refill_per_sec=1)
assert b.allow(0.0) is True
assert b.allow(0.0) is True
assert b.allow(0.0) is False
assert b.allow(1.0) is True
```

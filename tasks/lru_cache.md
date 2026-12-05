# LRU cache

Implement a fixed-capacity cache that evicts the **least recently used** entry when full.

- `LRUCache(capacity)` — `capacity` is the maximum number of entries. If it is less than 1, raise `ValueError`.
- `get(key)` returns the stored value, or `None` if the key is missing. A successful `get` marks the key as most recently used.
- `put(key, value)` inserts or updates. Updating an existing key changes its value **and** marks it most recently used (it does not evict anything).
- Inserting a new key into a full cache first evicts the least recently used key.
- `len(cache)` returns the number of stored entries.
- `key in cache` returns whether the key is stored, and does **not** change recency.
- Both `get` and `put` must be O(1) on average.

## Signature
```python
class LRUCache:
    def __init__(self, capacity: int): ...
    def get(self, key): ...
    def put(self, key, value) -> None: ...
    def __len__(self) -> int: ...
    def __contains__(self, key) -> bool: ...
```

## Examples
```python
c = LRUCache(2)
c.put("a", 1)
c.put("b", 2)
c.get("a")
c.put("c", 3)
assert c.get("b") is None
assert c.get("a") == 1
```

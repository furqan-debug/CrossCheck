# A plausible LRU cache from an AI assistant. It looks reasonable, but:
#   - get() never refreshes recency, so frequently-read keys get evicted
#   - updating an existing key in a full cache evicts another key first
class LRUCache:
    def __init__(self, capacity: int):
        self.capacity = capacity
        self.data = {}

    def get(self, key):
        return self.data.get(key)

    def put(self, key, value) -> None:
        if len(self.data) >= self.capacity:
            oldest = next(iter(self.data))
            del self.data[oldest]
        self.data.pop(key, None)
        self.data[key] = value

    def __len__(self) -> int:
        return len(self.data)

    def __contains__(self, key) -> bool:
        return key in self.data

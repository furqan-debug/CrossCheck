# Merge overlapping intervals

Given a list of closed intervals `[start, end]` (integers, `start <= end`), merge all
intervals that overlap and return the merged list sorted by start.

- The input may be **unsorted**.
- Intervals that only **touch** (e.g. `[1, 3]` and `[3, 5]`) count as overlapping and must be merged.
- An interval fully inside another is absorbed by it.
- An empty input returns an empty list.
- Do not modify the input list.
- Return a list of lists.

## Signature
```python
def merge_intervals(intervals: list[list[int]]) -> list[list[int]]:
```

## Examples
```python
assert merge_intervals([[1, 3], [2, 6], [8, 10]]) == [[1, 6], [8, 10]]
assert merge_intervals([]) == []
```
